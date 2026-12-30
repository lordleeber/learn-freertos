/* FreeRTOS 韌體用的版本：送一行的期間不准換 task。
 *
 * vTaskSuspendAll() 只停止換 task，中斷照常執行。不用關中斷，是因為板子送一行約 2 ms，
 * 關那麼久會漏掉 SysTick，時間就不準了。暫停期間到期的 tick 由核心記著，恢復時補上。
 *
 * 代價：低優先權的 task 正在送的時候，高優先權的也要等它送完。兩個 LED 同時到期時，
 * 後做的還要再等先做的那一行，照 115200 計算，在板子上最多可能晚約 4 ms。QEMU 看不出來。
 * Step 7 會改成由一個專門的 task 送，那時就不必等了。 */
#include "FreeRTOS.h"
#include "task.h"

#include "event.h"

void event_lock(void)
{
    vTaskSuspendAll();
}

void event_unlock(void)
{
    /* 回傳值說的是「有沒有順便換了 task」，這裡用不到 */
    (void)xTaskResumeAll();
}
