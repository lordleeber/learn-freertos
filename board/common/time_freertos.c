#include "FreeRTOS.h"
#include "task.h"

#include "board.h"
#include "time_base.h"

_Static_assert(configTICK_RATE_HZ == 1000, "board_millis() 直接回傳 tick 數");

void time_base_init(uint32_t hclk_hz)
{
    /* 不必做事：vTaskStartScheduler() 會照 configCPU_CLOCK_HZ 設好 SysTick。
     * 在那之前 tick 不會走，board_millis() 一直是 0。 */
    (void)hclk_hz;
}

uint32_t board_millis(void)
{
    /* 照規定 ISR 裡要用 xTaskGetTickCountFromISR()，但那一版會檢查中斷優先權並可能 assert，
     * 而 assert 送事件時也要讀時間，會變成遞迴。
     * 這個 port 的 tick 是 32 位元，讀一次就完整，所以兩種情況都用這一個。 */
    return xTaskGetTickCount();
}
