/* FreeRTOS 韌體的進入點：初始化硬體、建立所有 task、把 CPU 交給核心。 */
#include "FreeRTOS.h"
#include "task.h"

#include "app_tasks.h"
#include "board.h"
#include "event.h"
#include "experiment.h"

int main(void)
{
    board_init();
    event_boot();

    /* 這時排程器還沒啟動，建立的順序不影響誰先執行，啟動後由優先權決定 */
    if (FAULT_TASK_FIRST) {
        fault_trigger_start(); /* 平常什麼都不做，見 experiment.h */
    }
    log_start();
    heartbeat_start();
    blink_start();
    button_start();
    work_start();
    status_start();
    command_start();
    if (!FAULT_TASK_FIRST) {
        fault_trigger_start();
    }

    vTaskStartScheduler();
    /* 正常情況不會回到這裡。會回來代表 heap 連 idle task 都放不下 */
    configASSERT(pdFALSE);
}
