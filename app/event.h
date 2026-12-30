/* 把事件編號、組成一行、從 UART 送出。格式見 docs/protocol.md。
 *
 * event_emit() 可以從任何 task 呼叫，中斷裡不行。它用 event_lock() 保證一次只有一個人在送。
 * 停機用的那幾個不等鎖，可以打斷任何人。 */
#ifndef EVENT_H
#define EVENT_H

#include <stddef.h>
#include <stdint.h>

/* 開機後的第一筆。排程器啟動前呼叫，那時還沒有別人，所以不上鎖。 */
void event_boot(void);
/* evt 只能是大寫英文字母；args 有 n 個。 */
void event_emit(const char *evt, const uint32_t *args, size_t n);
/* 一個 task 的 stack 餘裕（bytes）與這段時間用掉的 CPU（微秒）。 */
void event_task(const char *name, uint32_t stack_left, uint32_t cpu_us);

/* 以下給停機用，關掉中斷之後才能呼叫。先送 event_fault()，再送那一種的細節。
 * 前一行若送到一半，會先補一個換行。 */
void event_fault(const char *kind, const char *task);
void event_assert(const char *file, uint32_t line);
void event_regs(uint32_t pc, uint32_t lr, uint32_t cfsr, uint32_t hfsr, uint32_t address);
void event_heap(uint32_t free_now, uint32_t free_min);

/* 編號、讀時間、送出這三件事要一口氣做完，中間不能換人。做法看韌體，各連結一份：
 *   event_lock_none.c  裸機
 *   event_lock_rtos.c  FreeRTOS
 * 可以巢狀呼叫。 */
void event_lock(void);
void event_unlock(void);

#endif
