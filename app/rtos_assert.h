/* configASSERT() 不成立時呼叫。FreeRTOSConfig.h 會引用它，所以這裡不能再引用 FreeRTOS 的標頭。 */
#ifndef RTOS_ASSERT_H
#define RTOS_ASSERT_H

/* 關中斷，從 UART 送出 ASSERT 事件，然後永遠停住。 */
_Noreturn void rtos_assert_failed(const char *file, int line);

#endif
