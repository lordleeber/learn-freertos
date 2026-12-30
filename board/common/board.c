#include "board.h"
#include "experiment.h"
#include "port.h"
#include "stm32f4xx.h"
#include "time_base.h"

#define UART_BAUD 115200u

static uint32_t s_hclk_hz;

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
    time_base_init(s_hclk_hz);
}

const char *board_name(void)
{
    return port_name;
}

uint32_t board_hclk_hz(void)
{
    return s_hclk_hz;
}

static uint32_t s_us_last;
static uint64_t s_us_total;

void board_us_init(void)
{
    RCC->APB1ENR |= RCC_APB1ENR_TIM5EN;
    (void)RCC->APB1ENR;
    TIM5->PSC = port_timer_hz() / 1000000u - 1u; /* 除頻之後每 1 微秒加 1 */
    TIM5->ARR = 0xFFFFFFFFu;                     /* TIM5 是 32 位元的，數到底才歸零 */
    TIM5->EGR = TIM_EGR_UG;                      /* 讓上面的除頻馬上生效，計數也從 0 開始 */
    TIM5->CNT = US_COUNTER_START;
    s_us_last = US_COUNTER_START;
    TIM5->CR1 = TIM_CR1_CEN;
}

uint64_t board_us(void)
{
    uint32_t now = TIM5->CNT;

    s_us_total += now - s_us_last; /* 無號數相減，中間歸零過一次也還是對的 */
    s_us_last = now;
    return s_us_total;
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

void board_button_irq_init(uint32_t priority)
{
    /* SYSCFG 決定 EXTI0 接到哪一個 port 的第 0 腳。0 是 port A */
    RCC->APB2ENR |= RCC_APB2ENR_SYSCFGEN;
    (void)RCC->APB2ENR;
    SYSCFG->EXTICR[0] &= ~SYSCFG_EXTICR1_EXTI0;

    /* 只要從高變低（falling）。放開不必靠中斷，去彈跳取樣時自己會看到 */
    EXTI->RTSR &= ~EXTI_RTSR_TR0;
    EXTI->FTSR |= EXTI_FTSR_TR0;
    EXTI->PR = EXTI_PR_PR0; /* 開機到現在可能已經記了一筆，先清掉 */
    EXTI->IMR |= EXTI_IMR_MR0;

    NVIC_SetPriority(EXTI0_IRQn, priority);
    NVIC_EnableIRQ(EXTI0_IRQn);
}

bool board_button_irq_ack(void)
{
    /* PR 記著哪幾條線發生了「設定要的那種」邊緣。QEMU 的模型兩種邊緣都會進中斷，但只有
     * 設定的那種才會記在 PR，所以一定要看它。真的晶片不會因為上升邊緣進來，檢查也沒有壞處。 */
    if ((EXTI->PR & EXTI_PR_PR0) == 0u) {
        return false;
    }
    EXTI->PR = EXTI_PR_PR0; /* 寫 1 才是清除。不清的話，中斷一結束又會馬上再進來 */
    return true;
}

#if UART_CHAR_US > 0
static uint32_t s_uart_put_us; /* 上一個字是什麼時候寫的，只有對照組用到 */
#endif

bool board_uart_ready(void)
{
    /* QEMU 的 UART 送字不花時間。對照組用 TIM5 補上，不到時間就當作還沒送完 */
#if UART_CHAR_US > 0
    if ((TIM5->CR1 & TIM_CR1_CEN) != 0u && TIM5->CNT - s_uart_put_us < UART_CHAR_US) {
        return false;
    }
#endif
    return (USART1->SR & USART_SR_TXE) != 0u;
}

void board_uart_put(char c)
{
#if UART_CHAR_US > 0
    s_uart_put_us = TIM5->CNT;
#endif
    USART1->DR = (uint8_t)c;
}

void board_uart_rx_init(uint32_t priority)
{
    /* PA10 加上拉：UART 沒有人送的時候是高電位。沒接線時若讓它飄著，會收到一堆不存在的字 */
    GPIOA->PUPDR = (GPIOA->PUPDR & ~(3UL << 20)) | (1UL << 20);
    USART1->CR1 |= USART_CR1_RE | USART_CR1_RXNEIE;
    NVIC_SetPriority(USART1_IRQn, priority);
    NVIC_EnableIRQ(USART1_IRQn);
}

bool board_uart_get(char *c, bool *error)
{
    uint32_t sr = USART1->SR;
    /* FE：該是停止位元的地方不是高電位。NE：取樣時忽高忽低。多半是雜訊或速度不合，讀到的字不能信。
     * QEMU 不會設定這三個旗標，所以這幾行只在板子上才會走到 */
    bool damaged = (sr & (USART_SR_FE | USART_SR_NE)) != 0u;

    *error = damaged || (sr & USART_SR_ORE) != 0u;
    if ((sr & USART_SR_RXNE) == 0u && !*error) {
        return false;
    }
    /* 先讀 SR 再讀 DR，硬體才會把這些旗標清掉。不清的話，中斷一結束又會馬上再進來 */
    *c = (char)(USART1->DR & 0xFFu);
    return (sr & USART_SR_RXNE) != 0u && !damaged;
}

void board_uart_write(const char *data, size_t len)
{
    for (size_t i = 0; i < len; i++) {
        while (!board_uart_ready()) {
        }
        board_uart_put(data[i]);
    }
}
