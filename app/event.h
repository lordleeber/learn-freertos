/* 把事件編號、組成一行、交給 UART。格式見 docs/protocol.md。
 *
 * event_emit() 可以從任何 task 呼叫，中斷裡不行。它用 event_lock() 保證一次只有一個人在編號。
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
/* 優先權反轉的實驗：哪個 task 做到哪一步、當時的優先權。 */
void event_step(const char *task, const char *stage, uint32_t priority);
/* 第 n 條命令的回應。 */
void event_reply(uint32_t n, const char *result, const char *command, uint32_t value);
/* 只有一段文字的事件。 */
void event_text(const char *evt, const char *text);

/* 以下給停機用，關掉中斷之後才能呼叫。先送 event_fault()，再送那一種的細節。
 * 還在排隊的事件會先送完，才輪到 FAULT；FAULT 一定自成一行。 */
void event_fault(const char *kind, const char *task);
void event_assert(const char *file, uint32_t line);
void event_regs(uint32_t pc, uint32_t lr, uint32_t cfsr, uint32_t hfsr, uint32_t address);
void event_heap(uint32_t free_now, uint32_t free_min);

/* ---- 以下四個由輸出端實作，每個韌體連結一份 ----
 *   event_out_direct.c  裸機：當場一個字一個字送完
 *   event_out_task.c    FreeRTOS：放進緩衝區，由 log task 送 */

/* 編號、讀時間、交出去這三件事要一口氣做完，中間不能換人。可以巢狀呼叫。 */
void event_lock(void);
void event_unlock(void);
/* 交出完整的一行（含換行）。放不下就整行丟掉，PC 端會看到序號少一號。 */
void event_write(const char *line, size_t len);
/* 要停機了：把還在排隊的送完，之後 event_write() 改成直接送出。關掉中斷之後才能呼叫。 */
void event_halt(void);

/* 建立 log task。只有 event_out_task.c 有，下面那個也是。 */
void log_start(void);
/* 等到緩衝區至少空出四分之三。一次要送好幾行、但晚一點沒關係的 task 用；要準時的 task 不能用。 */
void log_wait_room(void);
/* 故意把緩衝區的記錄寫壞，只有 FAULT_TRIGGER 是 FAULT_LOG_BROKEN 時才編進來。 */
void log_break(void);

#endif
