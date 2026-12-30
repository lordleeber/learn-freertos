/* 應用程式看到的硬體介面。兩個韌體共用同一份。 */
#ifndef BOARD_H
#define BOARD_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum board_led {
    BOARD_LED_0, /* PC13，板上 LED，低電位點亮 */
    BOARD_LED_1, /* PB0，外接 LED，高電位點亮 */
};

void board_init(void);
const char *board_name(void);
uint32_t board_hclk_hz(void);

/* 開機後經過的毫秒數，約 49.7 天繞回 0。 */
uint32_t board_millis(void);
/* 微秒計數，用另一個計時器（TIM5），不靠 SysTick。約 71 分鐘繞回 0，相減時用無號數就不會錯。
 * 用之前要先呼叫一次 board_us_init()。 */
void board_us_init(void);
uint32_t board_us(void);
/* 睡到下一次中斷。SysTick 每 1 ms 會叫醒一次。 */
void board_idle(void);

void board_led_set(enum board_led led, bool on);
bool board_button_pressed(void);

/* 打開 PA0 的中斷：從高變低（按下的方向）時進 EXTI0_IRQHandler()。
 * priority 是 0～15，要在中斷裡呼叫 FreeRTOS 的話必須 >= 5。 */
void board_button_irq_init(uint32_t priority);
/* 只在 EXTI0_IRQHandler() 裡呼叫：清除中斷，回傳「這次真的是 PA0 從高變低」。 */
bool board_button_irq_ack(void);

/* 輪詢送出，送完最後一個字元進資料暫存器才返回。 */
void board_uart_write(const char *data, size_t len);

#endif
