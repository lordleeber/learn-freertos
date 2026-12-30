/* ESP-IDF 的進入點。
 *
 * STM32：main() 開始時只有它自己，建立好所有 task，最後呼叫 vTaskStartScheduler()。
 * ESP-IDF：排程器先啟動，再由一個叫 main 的 task 呼叫 app_main()。這時建立一個比較急的 task，它會馬上
 * 開始執行，後面的東西都還沒準備好。
 *
 * 所以先把自己調到最急，再執行和 STM32 同一份 main()。新的 task 都得等它做完，效果就和排程器還沒啟動一樣。
 * 不能改用 vTaskSuspendAll()：ESP-IDF 設定 UART 時會用到 mutex，而暫停換 task 的期間不准等待，核心會 assert。 */
#include "FreeRTOS.h"
#include "task.h"

#include "app_tasks.h"

/* 這些在 STM32 是 config/FreeRTOSConfig.h 管的，在這裡是 esp32c3/sdkconfig.defaults。app/ 靠它們才正確 */
_Static_assert(configTICK_RATE_HZ == 1000, "board_millis() 直接回傳 tick 數");
_Static_assert(configTIMER_TASK_PRIORITY == PRIO_TIMER, "要和 app_tasks.h 一致");
_Static_assert(sizeof(configRUN_TIME_COUNTER_TYPE) == 8, "32 位元的微秒 71.6 分鐘就歸零");

int main(void); /* app/rtos_main.c 或測試韌體的 */

void app_main(void)
{
    vTaskPrioritySet(NULL, configMAX_PRIORITIES - 1);
    (void)main(); /* 不會回來，見下面 */
}

/* main() 最後呼叫的 vTaskStartScheduler() 會變成這個，見 compat/task.h */
void app_main_tasks_ready(void)
{
    vTaskDelete(NULL); /* 名叫 main 的 task 做完了。它一消失，其他 task 就依優先權開始執行 */
}
