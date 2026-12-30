/* 按鍵：中斷接住 → queue → task。
 *
 *   EXTI0 中斷 ──EDGE──► queue ──► button task ──► 開始取樣（software timer，每 1 ms）
 *                          ▲            │                      │
 *                          └─PRESS／RELEASE── 去彈跳 ◄──────────┘
 *                                       └──► 換 LED 頻率、送 UART 事件
 *
 * 裸機版每 1 ms 問一次「有沒有按著」，主迴圈一忙就錯過。這裡反過來，由硬體通知我們。 */
#include "FreeRTOS.h"
#include "queue.h"
#include "task.h"
#include "timers.h"

#include "app_tasks.h"
#include "board.h"
#include "debounce.h"
#include "event.h"
#include "experiment.h"

#define SAMPLE_PERIOD_MS 1u

/* 取樣停止與開始的命令要照順序排：timer task 一決定停，就要馬上排進去，不能被 button task 插隊。
 * 否則「開始」排在「停止」前面，新的按鍵就沒有人取樣了。所以 timer task 一定要比較急。 */
_Static_assert(configTIMER_TASK_PRIORITY > PRIO_BUTTON, "見上面的說明");

enum button_msg {
    MSG_EDGE,    /* 中斷：PA0 剛從高變低，不知道是真的按下還是彈跳 */
    MSG_PRESS,   /* 去彈跳之後：真的按下了 */
    MSG_RELEASE, /* 去彈跳之後：真的放開了 */
};

static QueueHandle_t s_queue;
static TimerHandle_t s_sampler;

/* 只有中斷會寫，button task 在 report_counts() 裡讀 */
static volatile uint32_t s_accepted; /* 收下的邊緣 */
static volatile uint32_t s_ignored;  /* 進了中斷，但不是我們要的邊緣 */
static volatile uint32_t s_dropped;  /* 收下了，但 queue 滿了放不進去 */

/* 名稱由啟動檔的向量表規定。中斷裡要快：只收下事件，其他都交給 task。 */
void EXTI0_IRQHandler(void);

void EXTI0_IRQHandler(void)
{
    const uint8_t msg = MSG_EDGE;
    BaseType_t woken = pdFALSE; /* 這次有沒有叫醒比被中斷者更急的 task */

    if (!board_button_irq_ack() && BUTTON_IRQ_CHECK_PENDING) {
        s_ignored++;
        return;
    }
    s_accepted++;
    /* 中斷裡不能等，放不進去就是丟掉，所以一定要數下來 */
    if (xQueueSendFromISR(s_queue, &msg, &woken) != pdTRUE) {
        s_dropped++;
    }
    /* 有的話，中斷一結束就換成它，不必等到下一個 tick */
    portYIELD_FROM_ISR(woken);
}

/* 由核心的 timer task 每 1 ms 呼叫一次。所有 software timer 共用那一個 task，所以這裡不能等待。 */
static void on_sample(TimerHandle_t timer)
{
    static struct debounce deb;
    static bool unsent; /* 狀態變了，但上次 queue 滿了送不進去 */

    if (!unsent) {
        unsent = debounce_sample(&deb, board_button_pressed());
    }
    if (unsent) {
        const uint8_t msg = deb.pressed ? MSG_PRESS : MSG_RELEASE;

        unsent = xQueueSend(s_queue, &msg, 0) != pdPASS; /* 失敗就下一毫秒再送，不會弄丟 */
    }
    if (!unsent && debounce_idle(&deb)) {
        (void)xTimerStop(timer, 0); /* 排不進去也沒關係，下一毫秒會再試一次 */
    }
}

static void report_counts(uint32_t handled)
{
    uint32_t counts[5];

    /* 五個數字要是同一個時刻的，否則讀到一半又來一個邊緣，就會看起來像弄丟了一個。
     * critical section 會擋住 EXTI0，因為它的優先權數字是 5 */
    taskENTER_CRITICAL();
    counts[0] = s_accepted;
    counts[1] = s_ignored;
    counts[2] = s_dropped;
    counts[3] = handled;
    counts[4] = uxQueueMessagesWaiting(s_queue); /* 收下了，還沒輪到處理 */
    taskEXIT_CRITICAL();
    event_emit("EXTI", counts, 5);
}

static void button_task(void *arg)
{
    uint32_t handled = 0; /* 處理掉幾個邊緣。加上丟掉的，要等於收下的 */

    (void)arg;
    for (;;) {
        uint8_t msg;

        (void)xQueueReceive(s_queue, &msg, portMAX_DELAY); /* 沒有事就一直睡，不佔 CPU */
        switch (msg) {
        case MSG_EDGE:
            handled++;
            /* 已經在取樣的話，這會讓下一次取樣重新等 1 ms，沒有害處 */
            (void)xTimerStart(s_sampler, portMAX_DELAY);
            break;
        case MSG_PRESS:
            event_emit("BTN", (const uint32_t[]){1}, 1);
            blink_next_rate();
            break;
        case MSG_RELEASE:
            event_emit("BTN", (const uint32_t[]){0}, 1);
            report_counts(handled);
            break;
        default:
            configASSERT(pdFALSE);
        }
    }
}

void button_start(void)
{
    BaseType_t ok;

    s_queue = xQueueCreate(BUTTON_QUEUE_LEN, sizeof(uint8_t));
    configASSERT(s_queue != NULL);
    s_sampler = xTimerCreate("sample", pdMS_TO_TICKS(SAMPLE_PERIOD_MS), pdTRUE, NULL, on_sample);
    configASSERT(s_sampler != NULL);
    ok = xTaskCreate(button_task, "button", STACK_BYTES(1024), NULL, PRIO_BUTTON, NULL);
    configASSERT(ok == pdPASS);

    /* 開機時可能已經按著了。那個邊緣早就過去，不會有中斷來通知，所以先取樣一次看看；
     * 沒有按的話，timer 取樣一次就會自己停。命令先排著，排程器啟動後才執行 */
    ok = xTimerStart(s_sampler, 0);
    configASSERT(ok == pdPASS);

    /* 最後才打開中斷：它一進來就會用到上面的 queue。
     * 建立 task 之後、排程器啟動之前，核心擋著優先權數字 5 以上的中斷，所以這時還不會真的進來 */
    board_button_irq_init(BUTTON_IRQ_PRIO);
}
