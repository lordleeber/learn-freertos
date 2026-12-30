/* 把事件編號、組成一行、從 UART 送出。格式見 docs/protocol.md。
 *
 * 不能重入：同一時間只能有一個執行者在送。裸機只有主迴圈；FreeRTOS 韌體目前規定只有一個 task 送，
 * 有第二個 task 要送時要自己保護。只有 event_assert() 例外，它可以打斷任何人。 */
#ifndef EVENT_H
#define EVENT_H

#include <stddef.h>
#include <stdint.h>

void event_boot(void);
/* evt 只能是大寫英文字母；args 有 n 個。 */
void event_emit(const char *evt, const uint32_t *args, size_t n);
/* 關掉中斷之後才能呼叫。前一行若送到一半，會先補一個換行。 */
void event_assert(const char *file, uint32_t line);

#endif
