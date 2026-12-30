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
/* 睡到下一次中斷。SysTick 每 1 ms 會叫醒一次。 */
void board_idle(void);

void board_led_set(enum board_led led, bool on);
bool board_button_pressed(void);

/* 輪詢送出，送完最後一個字元進資料暫存器才返回。 */
void board_uart_write(const char *data, size_t len);

#endif
