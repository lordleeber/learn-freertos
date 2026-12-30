#include "stack_guard.h"

#include "stm32f4xx.h"

#include "experiment.h"

/* MPU 有 8 個區域，編號大的優先。用最後一個，以後要加別的區域也不會蓋過它 */
#define GUARD_REGION 7u

_Static_assert((STACK_GUARD_BYTES & (STACK_GUARD_BYTES - 1u)) == 0u && STACK_GUARD_BYTES >= 32u, "MPU 的規定");

static uint32_t s_guard; /* 目前護欄的起點 */

static uint32_t guard_start(const void *stack_base)
{
    /* 往上對齊，護欄才會整個落在這個 task 自己的 stack 裡，不會碰到隔壁 */
    return ((uint32_t)stack_base + STACK_GUARD_BYTES - 1u) & ~(STACK_GUARD_BYTES - 1u);
}

void stack_guard_init(void)
{
    if (!STACK_GUARD) {
        return;
    }
    MPU->RNR = GUARD_REGION;
    /* AP = 5：特權模式只能讀，寫入就是錯誤。我們的 task 都在特權模式執行。
     * 要留著讀取，因為核心量 stack 餘裕時會從最低處一路讀上來。
     * SIZE 的定義是 2^(SIZE+1) bytes；XN 是不准拿來當程式執行 */
    MPU->RASR = MPU_RASR_XN_Msk | (5UL << MPU_RASR_AP_Pos) | MPU_RASR_C_Msk | MPU_RASR_S_Msk |
                ((uint32_t)(__builtin_ctz(STACK_GUARD_BYTES) - 1) << MPU_RASR_SIZE_Pos) | MPU_RASR_ENABLE_Msk;
    /* PRIVDEFENA：沒有設定到的位址照平常的規則，否則其他記憶體全部不能用 */
    MPU->CTRL = MPU_CTRL_PRIVDEFENA_Msk | MPU_CTRL_ENABLE_Msk;
    __DSB();
    __ISB(); /* 確定之後的指令都照新的規則 */
}

void stack_guard_set(const void *stack_base)
{
    if (!STACK_GUARD) {
        return;
    }
    s_guard = guard_start(stack_base);
    /* VALID 加上區域編號，一次寫入就同時選好區域、改好位址，換 task 時只多幾條指令。
     * 這裡在 PendSV 中斷裡執行，離開中斷時 CPU 會自己同步，不必再下 __ISB() */
    MPU->RBAR = s_guard | MPU_RBAR_VALID_Msk | GUARD_REGION;
}

void stack_guard_off(void)
{
    MPU->CTRL = 0;
    __DSB();
    __ISB();
}

uint32_t stack_guard_cost(const void *stack_base)
{
    return STACK_GUARD ? guard_start(stack_base) + STACK_GUARD_BYTES - (uint32_t)stack_base : 0u;
}

bool stack_guard_hit(uint32_t address)
{
    return STACK_GUARD && address - s_guard < STACK_GUARD_BYTES;
}
