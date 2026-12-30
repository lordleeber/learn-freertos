/* 主程式有哪些 task，以及它們的優先權。
 *
 * 每個 xxx_start() 建立自己的 task，在 vTaskStartScheduler() 之前呼叫一次；heap 不夠時停在 assert。 */
#ifndef APP_TASKS_H
#define APP_TASKS_H

#include <stdint.h>

/* 數字越大越急，和中斷優先權的方向相反。能執行的 task 裡，永遠是最高的那個在執行。
 * 原則：每次只做一下子、但必須準時的放高；做很久、晚一點也沒關係的放低。 */
#define PRIO_WORK   1 /* 阻塞工作，一次佔 50 ms。0 是核心自己的 idle task */
#define PRIO_STATUS 1 /* 狀態回報，晚一點沒關係 */
#ifndef PRIO_LOG      /* 測試韌體 emit_race 會調高 */
#define PRIO_LOG    1 /* 把事件送出 UART。和阻塞工作輪流用 CPU，不擋住其他人 */
#endif
#define PRIO_BEAT   2
#define PRIO_BUTTON 2 /* 處理按鍵事件 */
#define PRIO_COMMAND 2 /* PC 送來的命令。要比阻塞工作急，否則 stream buffer 會滿 */
#define PRIO_BLINK  3 /* 兩個 LED */
#define PRIO_TIMER  4 /* 核心的 timer task，要高於 PRIO_BUTTON，原因見 app/button.c */

/* 韌體 inversion 的三個 task，和上面的不會同時出現。都比 PRIO_LOG 急，送 UART 才不會影響實驗 */
#define PRIO_INV_LOW  2
#define PRIO_INV_MID  3
#define PRIO_INV_HIGH 4

void heartbeat_start(void); /* 每 500 ms 送一筆 BEAT */
void blink_start(void);     /* LED 0 每 200 ms、LED 1 每 700 ms 切換一次 */
void button_start(void);    /* 按鍵中斷、去彈跳，每次按下換一次 LED 0 的頻率 */
void status_start(void);    /* 每 5 秒回報 stack 餘裕、CPU 使用率、heap */
void command_start(void);   /* 收 PC 送來的命令，見 docs/protocol.md */
void work_start(void);      /* 每 330 ms 佔住 CPU 50 ms */
void fault_trigger_start(void); /* 平常什麼都不做，見 experiment.h 的 FAULT_TRIGGER 與 FAULT_COMMAND */

/* LED 0 的半週期在 200 與 100 ms 之間切換，並送出 RATE 事件。從下一次等待開始生效。 */
void blink_next_rate(void);
/* LED 0 的半週期改成 half_ms。和原本一樣就什麼都不做，不一樣才送 RATE。 */
void blink_set_rate(uint32_t half_ms);

/* 馬上做一次狀態回報，不等 5 秒。上一次要求還沒處理的話，兩次合併成一次。 */
void status_request(void);
/* 接收的計數有變的話，送一筆 RX。只給狀態回報呼叫。 */
void command_report(void);
/* 故意出事。kind 是 FAULT_xxx。FAULT_COMMAND 是 0 時什麼都不做。 */
void fault_request(uint32_t kind);

#endif
