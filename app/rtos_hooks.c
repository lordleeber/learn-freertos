/* 核心在特定時機呼叫的函式。所有 FreeRTOS 韌體共用。 */
#include "FreeRTOS.h"
#include "task.h"

#include "board.h"
#include "event.h"
#include "stm32f4xx.h"

_Static_assert(__NVIC_PRIO_BITS == 4, "FreeRTOSConfig.h 的 5 << 4 是照 4 位元算的");

/* 名稱與參數由核心規定，configUSE_IDLE_HOOK 為 1 時 idle task 每一圈都會呼叫。
 * 這裡睡到下一次中斷。不能在裡面等待任何東西，因為 idle 之後已經沒有別的 task 可以換。 */
void vApplicationIdleHook(void)
{
    board_idle();
}

/* 核心切換 task 時發現 stack 已經溢位。Step 6 會改成回報是哪一個 task。 */
void vApplicationStackOverflowHook(TaskHandle_t task, char *name)
{
    (void)task;
    (void)name;
    configASSERT(pdFALSE);
}

_Noreturn void rtos_assert_failed(const char *file, int line)
{
    static bool entered;

    /* 核心的 critical section 只擋優先權 5～15，這裡要連其他中斷都停掉 */
    __disable_irq();
    if (!entered) { /* 送事件的途中又 assert 時，不要無窮遞迴 */
        entered = true;
        event_assert(file, (uint32_t)line);
    }
    for (;;) {
    }
}
