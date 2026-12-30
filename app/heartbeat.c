/* 心跳 task：每 500 ms 送一筆，PC 端用它確認核心還在排程。 */
#include "FreeRTOS.h"
#include "task.h"

#include "app_tasks.h"
#include "event.h"

#define BEAT_PERIOD_MS 500u

static void heartbeat_task(void *arg)
{
    TickType_t woke = xTaskGetTickCount();

    (void)arg;
    for (uint32_t n = 0;; n++) {
        /* 從上次該醒的時間往後算 500 ms，不受這一圈花多久影響。
         * 等待期間這個 task 不佔 CPU */
        xTaskDelayUntil(&woke, pdMS_TO_TICKS(BEAT_PERIOD_MS));
        event_emit("BEAT", &n, 1);
    }
}

void heartbeat_start(void)
{
    BaseType_t ok = xTaskCreate(heartbeat_task, "beat", STACK_BYTES(1024), NULL, PRIO_BEAT, NULL);

    configASSERT(ok == pdPASS); /* heap 不夠時會失敗 */
}
