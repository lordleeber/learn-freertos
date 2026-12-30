/* 同一件事的兩種做法。queue 版平常在用，notification 版拿來比較。 */
#include "link.h"

#include "experiment.h"
#include "queue.h"

/* 沒有打開它的話，portMAX_DELAY 只是「等 49.7 天」，時間到了會拿到沒有人送的東西 */
_Static_assert(INCLUDE_vTaskSuspend == 1, "下面都假設 portMAX_DELAY 是永遠等下去");

#if !BUTTON_NOTIFY

/* queue：另外建立一個物件，裡面有 BUTTON_QUEUE_LEN 個格子。每一筆都留著，照順序收 */
static QueueHandle_t s_queue;

void link_init(TaskHandle_t receiver)
{
    (void)receiver; /* 誰都可以來收 */
    s_queue = xQueueCreate(BUTTON_QUEUE_LEN, sizeof(uint8_t));
    configASSERT(s_queue != NULL);
}

bool link_send(uint8_t msg)
{
    return xQueueSend(s_queue, &msg, 0) == pdPASS;
}

bool link_send_from_isr(uint8_t msg, BaseType_t *woken)
{
    return xQueueSendFromISR(s_queue, &msg, woken) == pdPASS;
}

uint8_t link_receive(void)
{
    uint8_t msg;

    (void)xQueueReceive(s_queue, &msg, portMAX_DELAY);
    return msg;
}

uint32_t link_waiting(void)
{
    return uxQueueMessagesWaiting(s_queue);
}

#else

/* notification：每個 task 自己身上就有一個 32 位元的格子，不必另外建立東西。
 * 只有一格，所以上一筆還沒收走時，新的會直接蓋掉它，而且兩邊都不會知道 */
static TaskHandle_t s_receiver;

/* 核心沒有辦法只看不收，所以自己記：訊息只有 8 個位元，把「第幾筆」一起放進同一格，
 * 收到的編號和送出的不同，就是還有一筆在等 */
static volatile uint32_t s_sent;
static volatile uint32_t s_received;

static uint32_t pack(uint8_t msg)
{
    s_sent = (s_sent + 1u) & 0xFFFFFFu;
    return s_sent << 8 | msg;
}

void link_init(TaskHandle_t receiver)
{
    s_receiver = receiver; /* 要指名給誰，也只有它能收 */
}

bool link_send(uint8_t msg)
{
    BaseType_t ok;

    taskENTER_CRITICAL(); /* 編號和送出之間不能被按鍵中斷插進來 */
    ok = xTaskNotify(s_receiver, pack(msg), eSetValueWithOverwrite); /* 一定成功 */
    taskEXIT_CRITICAL();
    return ok == pdPASS;
}

bool link_send_from_isr(uint8_t msg, BaseType_t *woken)
{
    return xTaskNotifyFromISR(s_receiver, pack(msg), eSetValueWithOverwrite, woken) == pdPASS;
}

uint8_t link_receive(void)
{
    uint32_t value;

    (void)xTaskNotifyWait(0, 0, &value, portMAX_DELAY);
    s_received = value >> 8;
    return (uint8_t)value;
}

uint32_t link_waiting(void)
{
    return s_sent != s_received; /* 最多就是一筆 */
}

#endif
