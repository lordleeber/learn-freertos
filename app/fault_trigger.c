/* 故意出事，給 tests/sh/test_faults.sh 用。FAULT_TRIGGER 是 FAULT_NONE 時，這個檔案什麼都不會編進去。 */
#include "FreeRTOS.h"
#include "task.h"

#include "app_tasks.h"
#include "experiment.h"

#if FAULT_TRIGGER == FAULT_NONE

void fault_trigger_start(void)
{
}

#else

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

static void culprit_task(void *arg)
{
    (void)arg;
    vTaskDelay(pdMS_TO_TICKS(1000));
    switch (FAULT_TRIGGER) {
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
        configASSERT(FAULT_TRIGGER == FAULT_NONE);
        break;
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
    BaseType_t ok = xTaskCreate(culprit_task, "culprit", STACK_BYTES(1024), NULL, PRIO_BEAT, NULL);

    configASSERT(ok == pdPASS);
}

#endif
