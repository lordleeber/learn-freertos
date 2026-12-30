/* 同一件事的兩種做法。queue 版平常在用，notification 版拿來比較。 */
#include "link.h"

#include "experiment.h"
#include "queue.h"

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

void link_init(TaskHandle_t receiver)
{
    s_receiver = receiver; /* 要指名給誰，也只有它能收 */
}

bool link_send(uint8_t msg)
{
    return xTaskNotify(s_receiver, msg, eSetValueWithOverwrite) == pdPASS; /* 一定成功 */
}

bool link_send_from_isr(uint8_t msg, BaseType_t *woken)
{
    return xTaskNotifyFromISR(s_receiver, msg, eSetValueWithOverwrite, woken) == pdPASS;
}

uint8_t link_receive(void)
{
    uint32_t value;

    (void)xTaskNotifyWait(0, 0, &value, portMAX_DELAY);
    return (uint8_t)value;
}

uint32_t link_waiting(void)
{
    return 0; /* 核心沒有提供「有沒有還沒收的」。真的有的話，PC 端會覺得數字對不起來，不會默默放過 */
}

#endif
