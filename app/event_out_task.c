/* FreeRTOS 韌體用的輸出端：大家把整行放進緩衝區就走，由一個 log task 慢慢送。
 *
 * 板子送一行約 2 ms。以前是誰要送誰就自己等，而且等的時候不准別人插進來，急的 task 也會被拖住。
 * 現在上鎖的時間只剩下組一行字和複製幾十 bytes。
 *
 * log task 的優先權很低，所以事件會晚一點才送到，但時間在編號的那一刻就寫進去了，不受影響。 */
#include "FreeRTOS.h"
#include "semphr.h"
#include "task.h"

#include "app_tasks.h"
#include "board.h"
#include "event.h"
#include "experiment.h"
#include "ring.h"
#include "stm32f4xx.h"

static char s_buf[LOG_BUF_BYTES];
static struct ring_pos s_pos;
static const struct ring s_ring = {.buf = s_buf, .size = sizeof s_buf, .pos = &s_pos};
static char s_last = '\n'; /* 最後送出的一個字，停機時用它判斷是不是剛好停在一行的中間 */
static SemaphoreHandle_t s_wake; /* 有新的一行。當成通知用，不是當成鎖 */
static bool s_halted;

_Static_assert((LOG_BUF_BYTES & (LOG_BUF_BYTES - 1)) == 0, "ring.h 的規定");

/* vTaskSuspendAll() 只停止換 task，中斷照常執行，所以按鍵中斷不會被它拖慢 */
void event_lock(void)
{
    if (EVENT_LOCK) {
        vTaskSuspendAll();
    }
}

void event_unlock(void)
{
    if (EVENT_LOCK) {
        /* 回傳值說的是「有沒有順便換了 task」，這裡用不到 */
        (void)xTaskResumeAll();
    }
}

void event_write(const char *line, size_t len)
{
    if (s_halted) {
        board_uart_write(line, len);
        return;
    }
    /* 滿了就整行丟掉，不等。等的話，急的 task 又會被 UART 拖住 */
    (void)ring_put(&s_ring, line, len);
    if (s_wake != NULL) { /* BOOT 比 log task 早，它啟動時會自己先看一次 */
        (void)xSemaphoreGive(s_wake); /* 已經通知過、還沒處理也沒關係 */
    }
}

void event_halt(void)
{
    s_halted = true;
    /* 不靠核心，也不靠 log task。緩衝區自己被寫壞的話就放棄它，至少把 FAULT 送出去 */
    while (ring_sane(&s_ring) && ring_used(&s_ring) > 0u) {
        s_last = ring_pop(&s_ring);
        board_uart_write(&s_last, 1);
    }
    if (s_last != '\n') { /* 只有緩衝區壞掉時才會這樣。先換行，FAULT 才不會接在別人的半行後面 */
        board_uart_write("\n", 1);
    }
}

static void log_task(void *arg)
{
    (void)arg;
    for (;;) {
        while (ring_used(&s_ring) > 0u) {
            if (!board_uart_ready()) {
                continue; /* 上一個字還沒送完。別人要用 CPU 時，隨時可以從這裡插進來 */
            }
            /* 「拿走」和「送出」要一起做完，否則剛好在中間出事停機，那個字就會不見。
             * 用 __disable_irq() 是因為優先權 0～4 的中斷也可能出事，核心的 critical section 擋不住 */
            __disable_irq();
            s_last = ring_pop(&s_ring);
            board_uart_put(s_last);
            __enable_irq();
        }
        (void)xSemaphoreTake(s_wake, portMAX_DELAY);
    }
}

void log_wait_room(void)
{
    /* 1 ms 看一次就好：板子 1 ms 送 11.5 個字，剩下的四分之一夠 log task 忙 20 ms，不會讓 UART 空下來 */
    while (ring_used(&s_ring) > sizeof s_buf / 4u) {
        vTaskDelay(1);
    }
}

void log_start(void)
{
    BaseType_t ok;

    s_wake = xSemaphoreCreateBinary();
    configASSERT(s_wake != NULL);
    ok = xTaskCreate(log_task, "log", STACK_BYTES(1024), NULL, PRIO_LOG, NULL);
    configASSERT(ok == pdPASS);
}

#if FAULT_TRIGGER == FAULT_LOG_BROKEN
void log_break(void)
{
    s_pos.head += 100000u;
}
#endif
