/* 狀態回報：每 5 秒送一次「每個 task 的 stack 還剩多少、這段時間用了多少 CPU，heap 還剩多少」。 */
#include "FreeRTOS.h"
#include "task.h"

#include "app_tasks.h"
#include "event.h"
#include "stack_guard.h"

#define STATUS_PERIOD_MS 5000u
#define MAX_TASKS        12u

static TaskHandle_t s_task;

/* 每 5 秒回傳一次，中途有人呼叫 status_request() 就提早回傳。只是「叫醒」，內容和次數都不重要，
 * 所以用 task notification：一個格子就夠，也不必另外建立東西（D15）。 */
static void wait_for_turn(TickType_t *due)
{
    int32_t left = (int32_t)(*due - xTaskGetTickCount());

    if (left > 0 && ulTaskNotifyTake(pdTRUE, (TickType_t)left) != 0u) {
        return; /* 被叫醒的。5 秒那一次的時間不變 */
    }
    *due += pdMS_TO_TICKS(STATUS_PERIOD_MS);
}

static void status_task(void *arg)
{
    /* static：這兩個陣列放在 stack 上的話，要多給這個 task 半 KB */
    static TaskStatus_t tasks[MAX_TASKS];
    static uint32_t before[MAX_TASKS + 1u]; /* 64 位元的累計值只留低 32 位元，相減仍然正確。用核心給的 task 編號當索引，從 1 開始 */
    uint32_t started = 0;
    TickType_t due = xTaskGetTickCount() + pdMS_TO_TICKS(STATUS_PERIOD_MS);

    (void)arg;
    for (;;) {
        uint64_t total;
        uint32_t now;
        UBaseType_t n;

        wait_for_turn(&due);
        log_wait_room();
        event_lock(); /* 抄狀態和記下時間要一起做完，否則中間換過 task，兩個時間就對不上 */
        /* 把所有 task 的狀態一次抄下來，期間核心不換 task，所以數字是同一個時刻的 */
        n = uxTaskGetSystemState(tasks, MAX_TASKS, &total);
        now = (uint32_t)total;
        configASSERT(n > 0u); /* 0 代表 task 比 MAX_TASKS 還多 */

        event_emit("STAT", (const uint32_t[]){now - started, n, xPortGetFreeHeapSize(),
                                              xPortGetMinimumEverFreeHeapSize()}, 4);
        event_unlock();
        started = now;
        for (UBaseType_t i = 0; i < n; i++) {
            const TaskStatus_t *t = &tasks[i];
            /* 核心數的是「從最低處起，還有幾格是當初填的值」，護欄那一段永遠不會被寫，要扣掉 */
            uint32_t untouched = t->usStackHighWaterMark * sizeof(StackType_t);
            uint32_t cost = stack_guard_cost(t->pxStackBase);
            uint32_t used = (uint32_t)t->ulRunTimeCounter;

            configASSERT(t->xTaskNumber <= MAX_TASKS);
            /* 每一行都等，不是只在開頭等一次：回報有三、四百 bytes，做到一半可能插進一條 help。
             * 數字早就抄好了，晚一點送也不會變 */
            log_wait_room();
            event_task(t->pcTaskName, untouched > cost ? untouched - cost : 0u,
                       used - before[t->xTaskNumber]);
            before[t->xTaskNumber] = used;
        }
        command_report();
    }
}

void status_start(void)
{
    BaseType_t ok = xTaskCreate(status_task, "status", STACK_BYTES(1024), NULL, PRIO_STATUS, &s_task);

    configASSERT(ok == pdPASS);
}

void status_request(void)
{
    (void)xTaskNotifyGive(s_task);
}
