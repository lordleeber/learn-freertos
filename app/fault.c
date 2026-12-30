/* 所有出事的路都走到這裡：assert、stack 溢位、記憶體不足、CPU 自己發現的錯誤。
 *
 * 這時核心的資料可能已經壞了，所以送事件時不用 queue、不上鎖、不等任何人，
 * 直接一個字一個字寫進 UART。格式見 docs/protocol.md 的 FAULT。 */
#include "fault.h"

#include "FreeRTOS.h"
#include "task.h"

#include "event.h"
#include "stack_guard.h"
#include "stm32f4xx.h"

_Static_assert(__NVIC_PRIO_BITS == 4, "FreeRTOSConfig.h 的 5 << 4 是照 4 位元算的");

/* 用哪一個 stack，就知道是誰在執行：task 用 PSP，main() 和中斷用 MSP。
 * 不能問核心「排程器啟動了沒」：它在第一個 task 真的開始之前，就先記成已經啟動，
 * 那段時間出事會怪罪還沒開始的 task */
static const char *owner(bool uses_psp)
{
    return uses_psp ? pcTaskGetName(NULL) : "main";
}

/* 現在這一刻用的是不是 task 的 stack。在中斷裡一定是 false */
static bool on_task_stack(void)
{
    return (__get_CONTROL() & CONTROL_SPSEL_Msk) != 0u;
}

/* exception 是出事當時的例外編號：0 代表在 task 裡，其他代表在中斷裡。
 * 在中斷裡出事時，「目前的 task」只是剛好被打斷的那一個，所以改報 isr 加編號 */
static const char *who(uint32_t exception, bool uses_psp)
{
    static char name[] = "isr000";

    if (exception == 0u) {
        return owner(uses_psp);
    }
    if (exception < 100u) { /* F411 最大的編號是 16 + 85 = 101，這裡用到的都在兩位數以內 */
        name[3] = (char)('0' + exception / 10u);
        name[4] = (char)('0' + exception % 10u);
        name[5] = '\0';
    } else {
        name[3] = (char)('0' + exception / 100u);
        name[4] = (char)('0' + exception / 10u % 10u);
        name[5] = (char)('0' + exception % 10u);
    }
    return name;
}

static void begin(const char *kind, const char *name)
{
    static bool entered;

    /* 核心的 critical section 只擋優先權 5～15，這裡要連其他中斷都停掉 */
    __disable_irq();
    if (entered) { /* 回報的途中自己又出事，不要無窮遞迴 */
        for (;;) {
        }
    }
    entered = true;
    /* 出事的 task 可能只剩幾十 bytes 的 stack。之後不會再回去執行它，護欄那 128 bytes 就讓給這份報告用 */
    stack_guard_off();
    event_fault(kind, name);
}

static _Noreturn void halt(void)
{
    for (;;) {
    }
}

_Noreturn void fault_assert(const char *file, int line)
{
    begin("ASSERT", who(__get_IPSR(), on_task_stack()));
    event_assert(file, (uint32_t)line);
    halt();
}

/* 名稱與參數由核心規定：pvPortMalloc() 給不出記憶體時呼叫，包括建立 task、queue 的時候。 */
void vApplicationMallocFailedHook(void)
{
    begin("HEAP", owner(on_task_stack()));
    event_heap(xPortGetFreeHeapSize(), xPortGetMinimumEverFreeHeapSize());
    halt();
}

/* 第二道網：換 task 時，核心發現 stack 最末端 16 bytes 被改過。
 * 有護欄的話，寫到那裡之前就會先走 HardFault，所以平常不會到這裡。 */
void vApplicationStackOverflowHook(TaskHandle_t task, char *name)
{
    (void)task;
    begin("STACK", name);
    event_regs(0, 0, 0, 0, 0); /* 已經是事後，不知道是哪一條指令 */
    halt();
}

/* CPU 進 HardFault 前，會把這 8 個暫存器存在當時用的 stack 上 */
struct saved_regs {
    uint32_t r0, r1, r2, r3, r12, lr, pc, xpsr;
};

void fault_from_cpu(const struct saved_regs *regs, uint32_t exc_return);

void fault_from_cpu(const struct saved_regs *regs, uint32_t exc_return)
{
    uint32_t cfsr = SCB->CFSR; /* 原因，每個位元代表一種 */
    uint32_t hfsr = SCB->HFSR;
    uint32_t address = 0; /* 碰了哪個位址，不一定知道 */
    bool guard = false;   /* 是不是撞到護欄 */
    bool uses_psp = (exc_return & 4u) != 0u; /* 第 2 位元：出事時用的是哪一個 stack */
    /* 連存這 8 個暫存器都失敗，代表 stack 已經沒有空間，regs 的內容不能相信 */
    bool saved = (cfsr & (SCB_CFSR_MSTKERR_Msk | SCB_CFSR_STKERR_Msk)) == 0u;
    /* EXC_RETURN 的第 3 位元：1 代表出事時在 task 裡，0 代表在中斷裡 */
    uint32_t exception = (exc_return & 8u) != 0u || !saved ? 0u : regs->xpsr & 0x1FFu;

    if ((cfsr & SCB_CFSR_MMARVALID_Msk) != 0u) {
        address = SCB->MMFAR;
        guard = stack_guard_hit(address);
    } else if ((cfsr & SCB_CFSR_BFARVALID_Msk) != 0u) {
        address = SCB->BFAR;
    }
    if (guard) {
        begin("STACK", owner(true)); /* 護欄永遠屬於目前的 task，就算是核心在中斷裡撞到的 */
    } else if (!saved) {
        begin("STACK", owner(uses_psp));
    } else {
        begin("CPU", who(exception, uses_psp));
    }
    event_regs(saved ? regs->pc : 0u, saved ? regs->lr : 0u, cfsr, hfsr, address);
    halt();
}

/* 名稱由啟動檔的向量表規定。我們沒有另外打開 MemManage、BusFault、UsageFault，所以三種都會變成 HardFault。
 *
 * naked：編譯器不要加任何存取 stack 的指令，因為要先看清楚出事的人用的是哪一個 stack。
 * LR 的第 2 位元是 1，代表用的是 task 的 stack（PSP），否則是中斷的（MSP）。
 * 這個函式本身在 MSP 上執行，所以 task 的 stack 壞了也不影響回報。 */
__attribute__((naked)) void HardFault_Handler(void);

__attribute__((naked)) void HardFault_Handler(void)
{
    __asm__("tst   lr, #4          \n"
            "ite   eq              \n"
            "mrseq r0, msp         \n"
            "mrsne r0, psp         \n"
            "mov   r1, lr          \n"
            "b     fault_from_cpu  \n");
}
