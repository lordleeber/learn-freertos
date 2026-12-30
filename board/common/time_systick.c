#include "board.h"
#include "stm32f4xx.h"
#include "time_base.h"

static volatile uint32_t s_millis;

void SysTick_Handler(void);

void SysTick_Handler(void)
{
    s_millis++;
}

void time_base_init(uint32_t hclk_hz)
{
    SysTick_Config(hclk_hz / 1000u);
}

uint32_t board_millis(void)
{
    return s_millis;
}
