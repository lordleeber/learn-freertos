/* 由 startup_stm32f411xe.s 在進 main() 之前呼叫，這時 .data 與 .bss 還沒初始化。 */
#include "stm32f4xx.h"

void SystemInit(void);

void SystemInit(void)
{
    /* 開啟 FPU（CP10、CP11 完全存取）。編譯選項是 -mfloat-abi=hard，不開就會 fault */
    SCB->CPACR |= (3UL << 20) | (3UL << 22);
    __DSB();
    __ISB();
    SCB->VTOR = FLASH_BASE;
}

/* __libc_init_array() 會呼叫它。平常由編譯器的 crti.o 提供，
 * 但我們用 -nostartfiles，不連結那一套為作業系統準備的啟動碼。 */
void _init(void);

void _init(void)
{
}
