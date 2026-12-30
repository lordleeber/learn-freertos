/* 故意出事，給 tests/sh/test_faults.sh 用。兩種觸發方式：開機 1 秒後自己來（FAULT_TRIGGER），
 * 或等 fault 命令（FAULT_COMMAND）。兩個都沒有打開時，這個檔案什麼都不會編進去。 */
#include "FreeRTOS.h"
#include "task.h"

#include "app_tasks.h"
#include "event.h"
#include "experiment.h"

#if FAULT_TRIGGER == FAULT_NONE && !FAULT_COMMAND

void fault_trigger_start(void)
{
}

void fault_request(uint32_t kind)
{
    (void)kind;
}

#else

#include "stack_guard.h"
#include "stm32f4xx.h"

/* 每一層都把自己的區域變數寫滿 */
static __attribute__((noinline)) uint32_t culprit_fill(uint32_t depth)
{
    volatile uint32_t local[16];

    for (size_t i = 0; i < 16; i++) {
        local[i] = depth;
    }
    return (depth == 0u ? 0u : culprit_fill(depth - 1u)) + local[0];
}

/* 每一層要了 96 bytes，卻只寫其中 4 bytes */
static __attribute__((noinline)) uint32_t culprit_skip(uint32_t depth)
{
    volatile uint32_t local[24];

    local[23] = depth;
    return (depth == 0u ? 0u : culprit_skip(depth - 1u)) + local[23];
}

/* 一直往下呼叫，直到護欄以上只剩幾十 bytes 才出事 */
static __attribute__((noinline)) uint32_t culprit_low(uint32_t usable_from)
{
    volatile uint32_t local[4] = {0};

    if ((uint32_t)local > usable_from + 100u) {
        return culprit_low(usable_from) + local[0];
    }
    configASSERT(local[0] != 0u);
    return local[0];
}

static TaskHandle_t s_culprit;

static void culprit_task(void *arg)
{
    uint32_t kind = FAULT_TRIGGER;

    (void)arg;
    if (FAULT_COMMAND) {
        (void)xTaskNotifyWait(0, 0, &kind, portMAX_DELAY);
    } else {
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
    switch (kind) {
    case FAULT_STACK_FILL:
        (void)culprit_fill(20);
        break;
    case FAULT_STACK_SKIP:
        (void)culprit_skip(12);
        break;
    case FAULT_HEAP:
        (void)pvPortMalloc(configTOTAL_HEAP_SIZE);
        break;
    case FAULT_CPU:
        (void)*(volatile uint32_t *)0x30000000u; /* 這塊晶片在這個位址沒有任何東西 */
        break;
    case FAULT_ASSERT:
        configASSERT(kind == FAULT_NONE);
        break;
    case FAULT_LOW_STACK: {
        static TaskStatus_t me; /* 放在 stack 上會佔掉不少，影響剩下的量 */

        vTaskGetInfo(NULL, &me, pdFALSE, eRunning);
        (void)culprit_low((uint32_t)me.pxStackBase + stack_guard_cost(me.pxStackBase));
        break;
    }
#if FAULT_TRIGGER == FAULT_LOG_BROKEN
    case FAULT_LOG_BROKEN:
        vTaskDelay(1); /* LED 剛在這個時候送出一行。UART 夠慢的話，現在正好送到一半 */
        log_break();
        configASSERT(FAULT_TRIGGER == FAULT_NONE);
        break;
#endif
    case FAULT_ISR:
        NVIC_SetPendingIRQ(EXTI0_IRQn); /* 不必真的按，直接讓按鍵的中斷進來 */
        break;
    default:
        break;
    }
    for (;;) { /* 沒被抓到就繼續活著，讓 PC 端看得出來 */
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}

void fault_trigger_start(void)
{
    if (FAULT_TRIGGER == FAULT_CPU_MAIN) {
        __asm__("udf #0"); /* 保留給「一定是錯的」指令 */
    }

    BaseType_t ok = xTaskCreate(culprit_task, "culprit", STACK_BYTES(1024), NULL, PRIO_BEAT, &s_culprit);

    configASSERT(ok == pdPASS);
}

/* 由 culprit 出事而不是當場出事，回報的 task 名稱才和 FAULT_TRIGGER 一樣 */
void fault_request(uint32_t kind)
{
    (void)xTaskNotify(s_culprit, kind, eSetValueWithOverwrite);
}

#endif
