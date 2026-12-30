/* Step 3：第一個 FreeRTOS 韌體，只有一個 task，每 500 ms 送一筆心跳。 */
#include "FreeRTOS.h"
#include "task.h"

#include "board.h"
#include "event.h"

#define BEAT_PERIOD_MS 500u

static void heartbeat_task(void *arg)
{
    TickType_t woke = xTaskGetTickCount();

    (void)arg;
    for (uint32_t n = 0;; n++) {
        /* 從上次該醒的時間往後算 500 ms，不受這一圈花多久影響。
         * 等待期間這個 task 不佔 CPU，由 idle task 執行 */
        xTaskDelayUntil(&woke, pdMS_TO_TICKS(BEAT_PERIOD_MS));
        event_emit("BEAT", &n, 1);
    }
}

int main(void)
{
    BaseType_t ok;

    board_init();
    event_boot();

    ok = xTaskCreate(heartbeat_task, "beat", STACK_BYTES(1024), NULL, tskIDLE_PRIORITY + 1, NULL);
    configASSERT(ok == pdPASS); /* heap 不夠時會失敗 */

    vTaskStartScheduler();
    /* 正常情況不會回到這裡。會回來代表 heap 連 idle task 都放不下 */
    configASSERT(pdFALSE);
}
