/* 把 CPU 的中斷全部關掉／打開。只包住兩、三行，而且兩個不能巢狀使用：打開就是真的打開。
 *
 * 平常保護共用的東西用核心的 critical section 就好。這裡連核心擋不住的中斷也要擋，見 event_out_task.c。
 * ESP32-C3 的版本在 board/esp32c3/irq_lock.h。 */
#ifndef IRQ_LOCK_H
#define IRQ_LOCK_H

#include "stm32f4xx.h"

static inline void irq_all_off(void)
{
    __disable_irq();
}

static inline void irq_all_on(void)
{
    __enable_irq();
}

#endif
