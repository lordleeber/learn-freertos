/* 同 board/common/irq_lock.h，這是 ESP32-C3（RISC-V）的版本。 */
#ifndef IRQ_LOCK_H
#define IRQ_LOCK_H

#include "riscv/rv_utils.h"

static inline void irq_all_off(void)
{
    rv_utils_intr_global_disable();
}

static inline void irq_all_on(void)
{
    rv_utils_intr_global_enable();
}

#endif
