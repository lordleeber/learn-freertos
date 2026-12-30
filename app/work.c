/* 阻塞工作：和裸機基線一樣，每 330 ms 佔住 CPU 50 ms。
 *
 * 內容沒有意義，只代表「要算很久的事」。放在低優先權的 task 裡，別人要用 CPU 時隨時可以打斷它。 */
#include "FreeRTOS.h"
#include "task.h"

#include "app_tasks.h"
#include "board.h"
#include "event.h"
#include "experiment.h"

#define WORK_PERIOD_MS 330u /* 和 superloop.c 相同，才能和基線比 */
#define WORK_BUSY_MS   50u

static void work_task(void *arg)
{
    TickType_t woke = xTaskGetTickCount();

    (void)arg;
    for (;;) {
        uint32_t start;

        xTaskDelayUntil(&woke, pdMS_TO_TICKS(WORK_PERIOD_MS));
        event_emit("WORK", (const uint32_t[]){1}, 1);
        /* 真的空轉，不是等待：核心認為這個 task 一直在忙，比它低的 task 都輪不到 */
        start = board_millis();
        while (board_millis() - start < WORK_BUSY_MS) {
        }
        event_emit("WORK", (const uint32_t[]){0}, 1);
    }
}

void work_start(void)
{
    if (WORK_ENABLED) {
        BaseType_t ok = xTaskCreate(work_task, "work", STACK_BYTES(1024), NULL, WORK_PRIO, NULL);

        configASSERT(ok == pdPASS);
    }
}
