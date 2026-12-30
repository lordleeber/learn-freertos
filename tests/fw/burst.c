/* 測試韌體：連續送好幾筆、處理又慢的時候，內容會不會不見。用的就是主程式的 app/link.c。
 *
 * 每 100 ms 一批，每批 5 筆，間隔 1 ms，內容是編號。收的人處理一筆要 3 ms，所以一定會累積。 */
#include "FreeRTOS.h"
#include "task.h"

#include "app_tasks.h"
#include "board.h"
#include "event.h"
#include "link.h"

#define BATCH      5u
#define HANDLE_MS  3u
#define MAX_NUMBER 250u /* 編號是一個 byte，不要用到歸零 */

static void send_task(void *arg)
{
    TickType_t woke = xTaskGetTickCount();

    (void)arg;
    for (uint32_t first = 0; first + BATCH <= MAX_NUMBER; first += BATCH) {
        const uint32_t range[] = {first, first + BATCH - 1u};

        xTaskDelayUntil(&woke, pdMS_TO_TICKS(100));
        for (uint32_t i = 0; i < BATCH; i++) {
            (void)link_send((uint8_t)(first + i));
            vTaskDelay(1);
        }
        event_emit("BURST", range, 2);
    }
    for (;;) { /* task 的函式不能結束 */
        vTaskDelay(portMAX_DELAY);
    }
}

static void receive_task(void *arg)
{
    (void)arg;
    for (;;) {
        const uint32_t number = link_receive();

        event_emit("ITEM", &number, 1);
        vTaskDelay(pdMS_TO_TICKS(HANDLE_MS));
    }
}

int main(void)
{
    TaskHandle_t receiver;
    BaseType_t ok;

    board_init();
    event_boot();
    log_start();
    ok = xTaskCreate(receive_task, "receive", STACK_BYTES(1024), NULL, PRIO_LOG + 1, &receiver);
    configASSERT(ok == pdPASS);
    link_init(receiver);
    ok = xTaskCreate(send_task, "send", STACK_BYTES(1024), NULL, PRIO_LOG + 2, NULL);
    configASSERT(ok == pdPASS);
    vTaskStartScheduler();
    configASSERT(pdFALSE);
}
