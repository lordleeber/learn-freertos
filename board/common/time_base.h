/* 毫秒時基。裸機與 FreeRTOS 的韌體各連結一份實作，因為 SysTick 只有一個：
 *   time_systick.c  裸機，自己寫 SysTick_Handler 數毫秒
 *   time_freertos.c SysTick 交給核心，毫秒數向核心要
 * board_millis() 宣告在 board.h。 */
#ifndef TIME_BASE_H
#define TIME_BASE_H

#include <stdint.h>

void time_base_init(uint32_t hclk_hz);

#endif
