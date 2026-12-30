/* QEMU 的 olimex-stm32-h405（STM32F405）。
 *
 * 和 Black Pill 不同的地方只有三個，原因見 ROADMAP 2.3 節：
 * - 時脈固定 168 MHz，PLL 的就緒旗標永遠不會變成 1，所以不碰 RCC。
 * - 計時器的頻率和 CPU 時脈無關。
 * - GPIO 沒有模型，讀取永遠是 0，所以按鍵準位改由 PC 端給的時間表決定。
 */
#include "board.h"
#include "port.h"

/* scripts/presses.py 產生的按鍵時間表，由 QEMU 的 loader 在開機前放進 CCM RAM。
 * F411 沒有 CCM，所以韌體本身不會用到這塊位址。沒有放檔案時內容是 0。 */
#define SCHEDULE_ADDR  0x10000000u
#define SCHEDULE_MAGIC 0x3159454Bu
#define SCHEDULE_MAX   4000u

struct press {
    uint32_t down_ms; /* 含 */
    uint32_t up_ms;   /* 不含 */
};

struct schedule {
    uint32_t magic;
    uint32_t count;
    struct press press[];
};

const char port_name[] = "qemu-h405";

uint32_t port_clock_init(void)
{
    return 168000000u;
}

uint32_t port_timer_hz(void)
{
    return 1000000000u; /* 這個模型的計時器固定 1 GHz，和 CPU 的 168 MHz 無關 */
}

bool port_button_pressed(void)
{
    const volatile struct schedule *s = (const volatile struct schedule *)SCHEDULE_ADDR;
    uint32_t now = board_millis();

    if (s->magic != SCHEDULE_MAGIC || s->count > SCHEDULE_MAX) {
        return false;
    }
    for (uint32_t i = 0; i < s->count; i++) {
        if (now >= s->press[i].down_ms && now < s->press[i].up_ms) {
            return true;
        }
    }
    return false;
}
