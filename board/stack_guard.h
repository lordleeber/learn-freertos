/* stack 護欄：用 Cortex-M4 內建的 MPU（記憶體保護單元），把目前這個 task 的 stack 最低處
 * 一小段設成唯讀。溢位時第一次寫進去，CPU 當場就停下來，不必等到換 task 才檢查。
 *
 * 只有 FreeRTOS 韌體用到，由 FreeRTOSConfig.h 的 trace 巨集在每次換 task 時呼叫。 */
#ifndef STACK_GUARD_H
#define STACK_GUARD_H

#include <stdbool.h>
#include <stdint.h>

/* 護欄的大小。MPU 規定要是 2 的次方，而且起點要對齊自己的大小。
 * 越大越難被跨過去，但每個 task 都要多付這些 stack。我們的函式用 -Wframe-larger-than 限制
 * 區域變數不能超過它，所以沒有一個函式能從護欄上面一步跨到下面。 */
#define STACK_GUARD_BYTES 128u

/* 排程器啟動前呼叫一次。 */
void stack_guard_init(void);
/* 換 task 時呼叫。stack_base 是新 task 的 stack 最低的位址。 */
void stack_guard_set(const void *stack_base);
/* 關掉護欄。出事之後要在同一個 stack 上送報告時用。 */
void stack_guard_off(void);
/* 護欄吃掉幾 bytes：從 stack 最低處到護欄上緣，這段 task 不能用。 */
uint32_t stack_guard_cost(const void *stack_base);
/* 這個位址是不是落在目前的護欄裡。 */
bool stack_guard_hit(uint32_t address);

#endif
