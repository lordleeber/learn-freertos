/* PC 送來的命令：中斷接住 → stream buffer → task。
 *
 *   USART1 中斷 ──一個字──► stream buffer ──一段──► command task ──► 湊成一行、看懂、去做、回應
 *
 * queue 一次交一筆固定大小的東西；UART 進來的是一串長短不一的字，用 stream buffer 比較合適：
 * 放進去幾個就是幾個，拿的人一次可以拿走一整段。代價是只准一個人放、一個人拿。
 *
 * 命令與回應的規定見 docs/protocol.md。 */
#include "FreeRTOS.h"
#include "stream_buffer.h"
#include "task.h"

#include "app_tasks.h"
#include "board.h"
#include "cmdline.h"
#include "event.h"
#include "experiment.h"

/* 比按鍵的 5 不急。兩個都要呼叫 FreeRTOS，所以不能小於 5 */
#define RX_IRQ_PRIO 6u

static StreamBufferHandle_t s_rx;

/* 只有中斷會寫 */
static volatile uint32_t s_received; /* 從 UART 拿到幾個字，含丟掉的 */
static volatile uint32_t s_dropped;  /* 其中幾個放不進 stream buffer */
static volatile uint32_t s_overruns; /* 硬體說它自己漏掉過幾次 */

/* 名稱由啟動檔的向量表規定。每收到一個字進來一次 */
void USART1_IRQHandler(void);

void USART1_IRQHandler(void)
{
    static bool gap; /* 前面掉過字，還沒在 stream buffer 裡做記號 */
    BaseType_t woken = pdFALSE;
    bool overrun;
    char pair[2] = {CMDLINE_GAP, 0};

    if (board_uart_get(&pair[1], &overrun)) {
        /* 掉過字的話，記號要排在這個字前面。沒有記號，"led 2" 和後面的 "50" 會接成一條沒有人送過的命令 */
        size_t first = gap && RX_MARK_GAP ? 0u : 1u;
        size_t n = sizeof pair - first;

        s_received++;
        if (xStreamBufferSendFromISR(s_rx, &pair[first], n, &woken) == n) {
            gap = false;
        } else {
            /* 中斷裡不能等。只放得下記號時，字還是丟了；下次再放一個記號，多一個沒有害處 */
            s_dropped++;
            gap = true;
        }
    }
    if (overrun) { /* 漏掉的字排在剛剛那個字的後面 */
        s_overruns++;
        gap = true;
    }
    portYIELD_FROM_ISR(woken);
}

static void reply(uint32_t n, const struct command *c, bool done)
{
    static const char *const names[] = {
        [CMD_OK] = "OK", [CMD_UNKNOWN] = "UNKNOWN", [CMD_BAD_ARG] = "ARG",
        [CMD_TOO_LONG] = "LONG", [CMD_GARBLED] = "GARBLED",
    };

    event_reply(n, done ? names[c->result] : "OFF", cmdline_name(c->id), c->value);
}


static void execute(uint32_t n, const struct command *c)
{
    static const char *const usage[] = {
        "help",
        "stat",
        "led <20-10000>",
        "fault <stack|heap|cpu|assert>",
    };
    _Static_assert(LED_HALF_MIN_MS == 20u && LED_HALF_MAX_MS == 10000u, "上面的說明也要改");

    if (c->result != CMD_OK) {
        reply(n, c, true);
        return;
    }
    switch (c->id) {
    case CMD_HELP:
        reply(n, c, true);
        for (size_t i = 0; i < sizeof usage / sizeof usage[0]; i++) {
            event_text("HELP", usage[i]);
        }
        break;
    case CMD_STAT:
        reply(n, c, true);
        status_request();
        break;
    case CMD_LED:
        /* 上鎖是為了讓 RATE 和回應緊鄰，PC 端才知道這次換頻率是命令造成的，不是按鍵 */
        event_lock();
        blink_set_rate(c->value);
        reply(n, c, true);
        event_unlock();
        break;
    case CMD_FAULT:
        /* 先回應再出事，否則永遠等不到回應 */
        reply(n, c, FAULT_COMMAND);
        fault_request(c->value);
        break;
    case CMD_NONE:
        break;
    }
}

static void command_task(void *arg)
{
    static struct cmdline line; /* 放在 stack 上也可以，static 是為了少佔這個 task 的 stack */
    uint32_t n = 0;

    (void)arg;
    for (;;) {
        char chunk[16];
        struct command c;
        /* 沒有字就一直睡。有了就全部拿走，最多 16 個，不會等到湊滿 */
        size_t got = xStreamBufferReceive(s_rx, chunk, sizeof chunk, portMAX_DELAY);

        for (size_t i = 0; i < got; i++) {
            if (cmdline_feed(&line, chunk[i], &c)) {
                /* 回應比命令長，一直做下去會把送出的緩衝區塞滿、丟掉回應。寧可晚一點做 */
                log_wait_room();
                execute(n++, &c);
            }
        }
    }
}

void command_report(void)
{
    static uint32_t last[3];
    uint32_t now[3];

    taskENTER_CRITICAL(); /* 三個數字要是同一個時刻的 */
    now[0] = s_received;
    now[1] = s_dropped;
    now[2] = s_overruns;
    taskEXIT_CRITICAL();
    if (now[0] != last[0] || now[1] != last[1] || now[2] != last[2]) {
        event_emit("RX", now, 3);
        for (size_t i = 0; i < 3; i++) {
            last[i] = now[i];
        }
    }
}

void command_start(void)
{
    BaseType_t ok;

    /* 1：只要有一個字就叫醒 command task */
    s_rx = xStreamBufferCreate(RX_BUF_BYTES, 1);
    configASSERT(s_rx != NULL);
    ok = xTaskCreate(command_task, "command", STACK_BYTES(1024), NULL, PRIO_COMMAND, NULL);
    configASSERT(ok == pdPASS);
    /* 最後才打開中斷，它一進來就會用到 stream buffer */
    board_uart_rx_init(RX_IRQ_PRIO);
}
