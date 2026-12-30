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
/* 微秒計數，用另一個計時器（TIM5），不靠 SysTick。計時器本身約 71.6 分鐘歸零一次，
 * 這裡會接起來，所以至少每 71 分鐘要呼叫一次。用之前要先呼叫一次 board_us_init()。
 * 不能同時從兩個地方呼叫。目前只有核心會用：換 task 的時候，和暫停換 task 的期間。 */
void board_us_init(void);
uint64_t board_us(void);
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
/* 上面那個拆成兩半：能不能再放一個字、放一個字。不能放時，ESP32-C3 會先睡 1 ms 才回答，所以只能在 task 裡問。 */
bool board_uart_ready(void);
void board_uart_put(char c);

/* 開始接收：每收到一個字就進一次 USART1_IRQHandler()。priority 的規定同 board_button_irq_init()。 */
void board_uart_rx_init(uint32_t priority);
/* 只在 USART1_IRQHandler() 裡呼叫。有收到可以相信的字就放進 *c 並回傳 true。
 * *error 變成 true 代表這個字之後至少少了一個字：上一個還沒拿走、後面的又到了（漏掉），
 * 或是硬體覺得波形不對（收壞）。收壞的那個字不會交出來。 */
bool board_uart_get(char *c, bool *error);

#endif
