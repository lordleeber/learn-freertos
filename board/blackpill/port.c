/* STM32F411CEU6 Black Pill。
 * 只編譯過，還沒有在板子上跑過；25 MHz 石英與 PLL 到 100 MHz 留給 Step 2。 */
#include "port.h"
#include "stm32f4xx.h"

const char port_name[] = "blackpill-f411";

uint32_t port_clock_init(void)
{
    /* 重置後預設就是內部 16 MHz RC 振盪器，各匯流排都不分頻 */
    return 16000000u;
}

bool port_button_pressed(void)
{
    return (GPIOA->IDR & GPIO_IDR_ID0) == 0u; /* 低電位有效 */
}
