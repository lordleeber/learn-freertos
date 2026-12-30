/* 測試韌體：兩個 task 搶著送事件，看 event_emit() 會不會把兩行混在一起，或給出相同的序號。
 *
 * 低優先權的 task 一直送，高優先權的 task 每 1 ms 醒來送一筆，所以幾乎每次都打斷在別人送到一半的時候。
 * log task 夾在兩者中間（編譯時設成 2）：一直送的那個塞不滿緩衝區，另一個則隨時可以插隊。
 * 主程式的事件太少，60 秒內剛好都沒有撞在一起，看不出有沒有保護，才需要這一支。 */
#include "FreeRTOS.h"
#include "task.h"

#include "app_tasks.h"
#include "board.h"
#include "event.h"

static void flood_task(void *arg)
{
    (void)arg;
    for (uint32_t n = 0;; n++) {
        event_emit("RACE", (const uint32_t[]){0, n}, 2);
    }
}

static void interrupt_task(void *arg)
{
    TickType_t woke = xTaskGetTickCount();

    (void)arg;
    for (uint32_t n = 0;; n++) {
        xTaskDelayUntil(&woke, 1);
        event_emit("RACE", (const uint32_t[]){1, n}, 2);
    }
}

_Static_assert(PRIO_LOG == 2, "見最上面的說明");

int main(void)
{
    BaseType_t ok;

    board_init();
    event_boot();
    log_start();
    ok = xTaskCreate(flood_task, "flood", STACK_BYTES(1024), NULL, 1, NULL);
    configASSERT(ok == pdPASS);
    ok = xTaskCreate(interrupt_task, "interrupt", STACK_BYTES(1024), NULL, 3, NULL);
    configASSERT(ok == pdPASS);
    vTaskStartScheduler();
    configASSERT(pdFALSE);
}
