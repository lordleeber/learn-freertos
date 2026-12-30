/* 主程式有哪些 task，以及它們的優先權。
 *
 * 每個 xxx_start() 建立自己的 task，在 vTaskStartScheduler() 之前呼叫一次；heap 不夠時停在 assert。 */
#ifndef APP_TASKS_H
#define APP_TASKS_H

/* 數字越大越急，和中斷優先權的方向相反。能執行的 task 裡，永遠是最高的那個在執行。
 * 原則：每次只做一下子、但必須準時的放高；做很久、晚一點也沒關係的放低。 */
#define PRIO_WORK  1 /* 阻塞工作，一次佔 50 ms。0 是核心自己的 idle task */
#define PRIO_BEAT  2
#define PRIO_BLINK 3 /* 兩個 LED */

void heartbeat_start(void); /* 每 500 ms 送一筆 BEAT */
void blink_start(void);     /* LED 0 每 200 ms、LED 1 每 700 ms 切換一次 */
void work_start(void);      /* 每 330 ms 佔住 CPU 50 ms */

#endif
