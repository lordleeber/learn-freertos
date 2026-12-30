/* 名稱由核心規定，configUSE_IDLE_HOOK 為 1 時 idle task 每一圈都會呼叫。
 * 這裡睡到下一次中斷。不能在裡面等待任何東西，因為 idle 之後已經沒有別的 task 可以換。 */
#include "FreeRTOS.h"
#include "task.h"

#include "board.h"

void vApplicationIdleHook(void)
{
    board_idle();
}
