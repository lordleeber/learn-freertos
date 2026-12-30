/* 兩個韌體不同的部分，各自在 board/qemu/port.c 與 board/blackpill/port.c 實作。
 * 其他檔案不准用 #ifdef 分辨板子。 */
#ifndef PORT_H
#define PORT_H

#include <stdbool.h>
#include <stdint.h>

extern const char port_name[];

/* 設定系統時脈，回傳 HCLK（Hz）。APB1、APB2 都不分頻。 */
uint32_t port_clock_init(void);
/* TIM5 每秒數幾下（還沒除頻之前）。 */
uint32_t port_timer_hz(void);
/* PA0 的模式已經由共用程式設好，這裡只負責讀。 */
bool port_button_pressed(void);

#endif
