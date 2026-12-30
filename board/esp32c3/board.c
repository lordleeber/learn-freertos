/* ESP32-C3 的硬體層，介面和 STM32 共用 board/board.h。
 *
 * 用 ESP-IDF 最底層的函式（名稱有 _ll_，一個函式就是讀寫一兩個暫存器），不用它現成的 UART driver，
 * 因為那個 driver 自己就有 queue 和緩衝區，會取代掉 app/ 裡要學的東西。
 *
 * 按鍵與 LED 屬於 Step 15b，要有板子才能驗證，這裡先不做事。 */
#include "board.h"

#include "FreeRTOS.h"
#include "task.h"

#include "driver/uart.h"
#include "esp_clk_tree.h"
#include "esp_err.h"
#include "esp_intr_alloc.h"
#include "esp_timer.h"
#include "experiment.h"
#include "hal/uart_ll.h"
#include "soc/interrupts.h"
#include "soc/soc_caps.h"
#include "stack_guard.h"

#define UART_BAUD 115200

static uart_dev_t *const s_uart = UART_LL_GET_HW(UART_NUM_0);

void board_init(void)
{
    /* 腳位用晶片開機時的預設：GPIO21 送、GPIO20 收，接到板上的 USB 轉 UART */
    const uart_config_t config = {
        .baud_rate = UART_BAUD,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };

    ESP_ERROR_CHECK(uart_param_config(UART_NUM_0, &config));
}

const char *board_name(void)
{
    return "esp32c3";
}

uint32_t board_hclk_hz(void)
{
    uint32_t hz = 0;

    ESP_ERROR_CHECK(esp_clk_tree_src_get_freq_hz(SOC_MOD_CLK_CPU, ESP_CLK_TREE_SRC_FREQ_PRECISION_CACHED, &hz));
    return hz;
}

uint32_t board_millis(void)
{
    return xTaskGetTickCount();
}

/* ---- UART 送出 ---- */

/* tx_room()：還能放幾個字。STM32 只有一格，這裡是一個 128 bytes 的硬體 FIFO */
#if UART_CHAR_US > 0
/* QEMU 的 UART 送字不花時間。對照組在這裡補上：記著 FIFO 裡的字什麼時候會全部送完 */
static int64_t s_tx_done_us;

static uint32_t tx_room(void)
{
    int64_t left = s_tx_done_us - esp_timer_get_time();
    uint32_t used = left > 0 ? (uint32_t)(left / UART_CHAR_US) + 1u : 0u;

    return used < SOC_UART_FIFO_LEN ? SOC_UART_FIFO_LEN - used : 0u;
}
#else
static uint32_t tx_room(void)
{
    return uart_ll_get_txfifo_len(s_uart);
}
#endif

bool board_uart_ready(void)
{
    if (tx_room() > 0u) {
        return true;
    }
    /* 滿了就先睡 1 ms，不要讓 log task 一直問：它的優先權比 idle 高，連續送超過 5 秒的話，
     * idle 一次都輪不到，看門狗會以為出事。1 ms 只送得出 11.5 個字，FIFO 不會因此空下來 */
    vTaskDelay(1);
    return false;
}

void board_uart_put(char c)
{
#if UART_CHAR_US > 0
    int64_t now = esp_timer_get_time();

    s_tx_done_us = (s_tx_done_us > now ? s_tx_done_us : now) + UART_CHAR_US;
#endif
    uart_ll_write_txfifo(s_uart, (const uint8_t *)&c, 1);
}

void board_uart_write(const char *data, size_t len)
{
    for (size_t i = 0; i < len; i++) {
        while (!board_uart_ready()) {
        }
        board_uart_put(data[i]);
    }
}

/* ---- UART 接收 ---- */

/* 晶片的說明寫著：FULL 是 FIFO 裡「超過」門檻才通知。門檻是 1，所以單獨一個字不會觸發，
 * 要靠 TOUT：FIFO 有字，但過了一陣子都沒有新的。QEMU 剛好「等於」門檻也會通知，看不出這個差別 */
#define RX_ARRIVED (UART_INTR_RXFIFO_FULL | UART_INTR_RXFIFO_TOUT)
#define RX_IDLE_BITS 20 /* 兩個字的時間，115200 是 0.17 ms */
#define RX_ERRORS (UART_INTR_RXFIFO_OVF | UART_INTR_FRAM_ERR | UART_INTR_PARITY_ERR)

void USART1_IRQHandler(void); /* app/command.c。名稱來自 STM32 的向量表，這裡只是照名字呼叫 */

/* STM32 每個中斷有自己的向量，函式取對名字就會被呼叫。ESP32-C3 要執行時登記，
 * 而且一次可能累積好幾個字在 FIFO 裡，所以叫到沒有為止 */
static void on_uart(void *arg)
{
    (void)arg;
    /* 先清旗標再拿字。反過來的話，拿完之後、清掉之前才到的字，通知會一起被清掉，那個字就卡在 FIFO 裡 */
    uart_ll_clr_intsts_mask(s_uart, RX_ARRIVED);
    do {
        USART1_IRQHandler();
    } while (uart_ll_get_rxfifo_len(s_uart) > 0u);
}

void board_uart_rx_init(uint32_t priority)
{
    /* STM32 的 0～15 是越小越急，這裡的 1～7 是越大越急，不能直接換算。
     * 可以呼叫 FreeRTOS 的只有 1～3，用 C 寫的處理函式也只能用這三個，所以固定用最不急的 1 */
    (void)priority;
    uart_ll_set_rxfifo_full_thr(s_uart, 1);
    uart_ll_set_rx_tout(s_uart, RX_IDLE_BITS);
    uart_ll_clr_intsts_mask(s_uart, RX_ARRIVED | RX_ERRORS);
    ESP_ERROR_CHECK(esp_intr_alloc(ETS_UART0_INTR_SOURCE, ESP_INTR_FLAG_LEVEL1, on_uart, NULL, NULL));
    uart_ll_ena_intr_mask(s_uart, RX_ARRIVED | RX_ERRORS);
}

bool board_uart_get(char *c, bool *error)
{
    /* 旗標只說「發生過」，不知道是 FIFO 裡的哪一個字，也不知道掉在哪兩個字之間。
     * 所以整個 FIFO 都不要，讓 command.c 做記號。QEMU 不會產生這些錯誤，這一段要到板子上才會走到 */
    *error = (uart_ll_get_intraw_mask(s_uart) & RX_ERRORS) != 0u;
    if (*error) {
        uart_ll_rxfifo_rst(s_uart);
        uart_ll_clr_intsts_mask(s_uart, RX_ERRORS);
        return false;
    }
    if (uart_ll_get_rxfifo_len(s_uart) == 0u) {
        return false;
    }
    uart_ll_read_rxfifo(s_uart, (uint8_t *)c, 1);
    return true;
}

/* ---- 狀態回報用的 ---- */

uint32_t stack_guard_cost(const void *stack_base)
{
    /* STM32 的護欄要佔掉 stack 最低處一段。ESP32-C3 有專門的硬體比對 stack 指標，不佔空間 */
    (void)stack_base;
    return 0;
}

/* ---- 按鍵與 LED：Step 15b ---- */

void board_led_set(enum board_led led, bool on)
{
    (void)led;
    (void)on;
}

bool board_button_pressed(void)
{
    return false;
}

void board_button_irq_init(uint32_t priority)
{
    (void)priority;
}

bool board_button_irq_ack(void)
{
    return false;
}
