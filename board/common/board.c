#include "board.h"
#include "port.h"
#include "stm32f4xx.h"

#define UART_BAUD 115200u

static volatile uint32_t s_millis;
static uint32_t s_hclk_hz;

void SysTick_Handler(void);

void SysTick_Handler(void)
{
    s_millis++;
}

static void gpio_mode(GPIO_TypeDef *port, unsigned pin, uint32_t mode)
{
    port->MODER = (port->MODER & ~(3UL << (pin * 2u))) | (mode << (pin * 2u));
}

static void gpio_init(void)
{
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN | RCC_AHB1ENR_GPIOBEN | RCC_AHB1ENR_GPIOCEN;
    (void)RCC->AHB1ENR; /* 時脈打開後要隔一下才能存取周邊 */

    /* 先決定準位再切成輸出，LED 才不會在開機時閃一下 */
    board_led_set(BOARD_LED_0, false);
    board_led_set(BOARD_LED_1, false);
    gpio_mode(GPIOC, 13, 1);
    gpio_mode(GPIOB, 0, 1);

    /* PA0：按鍵，輸入加上拉 */
    GPIOA->PUPDR = (GPIOA->PUPDR & ~(3UL << 0)) | (1UL << 0);
    gpio_mode(GPIOA, 0, 0);

    /* PA9 TX、PA10 RX：AF7 */
    GPIOA->AFR[1] = (GPIOA->AFR[1] & ~(0xFFUL << 4)) | (0x77UL << 4);
    gpio_mode(GPIOA, 9, 2);
    gpio_mode(GPIOA, 10, 2);
}

static void uart_init(void)
{
    RCC->APB2ENR |= RCC_APB2ENR_USART1EN;
    (void)RCC->APB2ENR;
    USART1->BRR = (s_hclk_hz + UART_BAUD / 2u) / UART_BAUD;
    USART1->CR1 = USART_CR1_UE | USART_CR1_TE;
}

void board_init(void)
{
    s_hclk_hz = port_clock_init();
    gpio_init();
    uart_init();
    SysTick_Config(s_hclk_hz / 1000u);
}

const char *board_name(void)
{
    return port_name;
}

uint32_t board_hclk_hz(void)
{
    return s_hclk_hz;
}

uint32_t board_millis(void)
{
    return s_millis;
}

void board_idle(void)
{
    __WFI();
}

void board_led_set(enum board_led led, bool on)
{
    if (led == BOARD_LED_0) {
        GPIOC->BSRR = on ? GPIO_BSRR_BR13 : GPIO_BSRR_BS13;
    } else {
        GPIOB->BSRR = on ? GPIO_BSRR_BS0 : GPIO_BSRR_BR0;
    }
}

bool board_button_pressed(void)
{
    return port_button_pressed();
}

void board_uart_write(const char *data, size_t len)
{
    for (size_t i = 0; i < len; i++) {
        while ((USART1->SR & USART_SR_TXE) == 0u) {
        }
        USART1->DR = (uint8_t)data[i];
    }
}
