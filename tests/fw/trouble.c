/* 測試韌體，只給 ESP32-C3 用：故意出事，看 ESP-IDF 內建的機制會怎麼說。
 *
 * PC 送一個字來決定是哪一種，這樣三種情況只要編一次：
 *   a  configASSERT 不成立    s  stack 溢位    h  一個 task 一直佔著 CPU */
#include "FreeRTOS.h"
#include "task.h"

#include "app_tasks.h"
#include "board.h"
#include "event.h"

static volatile char s_kind;

void USART1_IRQHandler(void);

void USART1_IRQHandler(void)
{
    char c;
    bool error;

    if (board_uart_get(&c, &error)) {
        s_kind = c;
    }
}

/* 每一層都把自己的區域變數寫滿，一直往下，直到有人阻止 */
static __attribute__((noinline)) uint32_t fill(uint32_t depth)
{
    volatile uint32_t local[16];

    for (size_t i = 0; i < 16; i++) {
        local[i] = depth;
    }
    return (depth == 0u ? 0u : fill(depth - 1u)) + local[0];
}

static void culprit_task(void *arg)
{
    (void)arg;
    while (s_kind != 'a' && s_kind != 's' && s_kind != 'h') {
        vTaskDelay(pdMS_TO_TICKS(100));
    }
    event_reply(0, "OK", "fault", 0); /* 先回應再出事，收紀錄的程式才知道命令到了 */
    vTaskDelay(pdMS_TO_TICKS(10));    /* 讓 log task 送出去 */
    if (s_kind == 's') {
        (void)fill(20);
    }
    configASSERT(s_kind != 'a');
    for (;;) { /* h：優先權比 idle 高，又從不等待，idle 就永遠輪不到 */
    }
}

int main(void)
{
    BaseType_t ok;

    board_init();
    event_boot();
    log_start();
    heartbeat_start();
    ok = xTaskCreate(culprit_task, "culprit", STACK_BYTES(1024), NULL, PRIO_WORK, NULL);
    configASSERT(ok == pdPASS);
    board_uart_rx_init(6);
    vTaskStartScheduler();
    configASSERT(pdFALSE);
}
