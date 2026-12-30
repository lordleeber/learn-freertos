/* 把一個 byte 的訊息交給某一個 task。底下是 queue 或 task notification，由 BUTTON_NOTIFY 決定，
 * 用的人不必知道。整個韌體只有一條。 */
#ifndef LINK_H
#define LINK_H

#include <stdbool.h>
#include <stdint.h>

#include "FreeRTOS.h"
#include "task.h"

/* 在 vTaskStartScheduler() 之前呼叫一次。receiver 是唯一會收的 task。 */
void link_init(TaskHandle_t receiver);
/* 不等待。回傳 false 代表放不進去。 */
bool link_send(uint8_t msg);
/* 中斷裡用這個。*woken 變成 pdTRUE 時，結束中斷前要 portYIELD_FROM_ISR()。 */
bool link_send_from_isr(uint8_t msg, BaseType_t *woken);
/* 沒有訊息就一直睡。 */
uint8_t link_receive(void);
/* 還有幾筆沒收。 */
uint32_t link_waiting(void);

#endif
