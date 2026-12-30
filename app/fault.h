/* 出事時的最後一站：關中斷，從 UART 直接送出「哪一種、是誰、細節」，然後永遠停住。
 *
 * FreeRTOSConfig.h 會引用這個檔案，所以這裡不能再引用 FreeRTOS 的標頭。 */
#ifndef FAULT_H
#define FAULT_H

/* configASSERT() 不成立時呼叫。 */
_Noreturn void fault_assert(const char *file, int line);

#endif
