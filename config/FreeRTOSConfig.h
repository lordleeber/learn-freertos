/* FreeRTOS 核心 V11.3.4 的設定，兩個韌體共用。
 *
 * 只寫三種項目：核心規定一定要給的、我們不用預設值的，以及預設值容易讓人誤會的。
 * 沒寫的都用核心的預設值，完整清單在
 * third_party/freertos-kernel/examples/template_configuration/FreeRTOSConfig.h。 */
#ifndef FREERTOS_CONFIG_H
#define FREERTOS_CONFIG_H

#include "app_tasks.h"
#include "board.h"
#include "fault.h"
#include "stack_bytes.h"
#include "stack_guard.h"

/* ---- 時間 ---- */

/* SysTick 的重載值由它換算。用函式問硬體層，QEMU 的 168 MHz、板子現在的 16 MHz、
 * Step 2 之後的 100 MHz 都不必改這裡。核心在啟動排程器時才讀，那時 board_init() 已經跑過。 */
#define configCPU_CLOCK_HZ    (board_hclk_hz())
#define configTICK_RATE_HZ    1000 /* 一個 tick 剛好 1 ms，board_millis() 靠這一點 */
#define configTICK_TYPE_WIDTH_IN_BITS TICK_TYPE_WIDTH_32_BITS

/* ---- 排程 ---- */

#define configUSE_PREEMPTION 1 /* 高優先權的 task 一就緒就立刻換上去 */
#define configUSE_TIME_SLICING 1 /* 同優先權的 task 每個 tick 輪流 */
#define configMAX_PRIORITIES 6 /* 0（idle）～5。平常最高用到 4，5 留給對照組 */
#define configMINIMAL_STACK_SIZE STACK_BYTES(512) /* idle task 用的就是這個大小 */
#define configMAX_TASK_NAME_LEN 16

/* ---- software timer：由核心自己的一個 task 依時間呼叫我們的函式 ---- */

#define configUSE_TIMERS 1 /* 按鍵去彈跳用 */
#define configTIMER_TASK_PRIORITY PRIO_TIMER /* 和其他 task 的優先權放在一起，見 app_tasks.h */
#define configTIMER_QUEUE_LENGTH 8 /* 開始、停止這些命令也是用 queue 傳給 timer task 的 */
#define configTIMER_TASK_STACK_DEPTH STACK_BYTES(1024) /* 我們的 on_sample() 就在這個 stack 上執行 */

/* ---- task 之間的合作 ---- */

#define configUSE_MUTEXES 1 /* binary semaphore 不必打開，mutex 要 */

#define configUSE_STREAM_BUFFERS 1 /* 收 PC 送來的命令，見 app/command.c */

/* ---- 記憶體 ---- */

#define configSUPPORT_STATIC_ALLOCATION 0 /* Step 12 才改成靜態配置 */
#define configSUPPORT_DYNAMIC_ALLOCATION 1
#define configTOTAL_HEAP_SIZE (16u * 1024u) /* heap_4 的陣列，直接算進 .bss */

/* ---- 中斷優先權：數字越小越優先 ---- */

/* F4 只實作優先權暫存器 8 位元裡的高 4 位（__NVIC_PRIO_BITS = 4），所以優先權 5 在暫存器裡
 * 是 5 << 4 = 0x50。忘了左移時，5 只落在沒有實作的低 4 位，讀回來是 0。
 * 核心進入 critical section 時會把這個值寫進 BASEPRI，擋下優先權 5～15 的中斷。
 * 填 0 代表「一個都不擋」，核心會停在 assert。
 * 之後要在 ISR 裡呼叫 FreeRTOS 的 ...FromISR()，那個中斷的優先權數字必須 >= 5。 */
#define configMAX_SYSCALL_INTERRUPT_PRIORITY (5 << 4)

/* 把核心的三個 handler 改成向量表裡的名字，連結時就會取代啟動檔裡的空殼。
 * SVC 啟動第一個 task，PendSV 切換 task，SysTick 產生 tick。 */
#define vPortSVCHandler SVC_Handler
#define xPortPendSVHandler PendSV_Handler
#define xPortSysTickHandler SysTick_Handler
/* 啟動排程器前，核對向量表的 SVC 與 PendSV 兩格真的指到核心。SysTick 不在核對範圍內 */
#define configCHECK_HANDLER_INSTALLATION 1

/* ---- 出錯時停下來 ---- */

/* __FILE_NAME__ 是 GCC 內建的，只有檔名，沒有路徑 */
#define configASSERT(x)                                   \
    do {                                                  \
        if (!(x)) {                                       \
            fault_assert(__FILE_NAME__, __LINE__);        \
        }                                                 \
    } while (0)
/* stack 護欄：每次換 task，把新 task 的 stack 最低處設成唯讀。
 * 這兩個是核心留給人掛東西的巨集：一個在啟動第一個 task 之前，一個在每次選好新 task 之後 */
#define traceSTARTING_SCHEDULER(idle_handles) stack_guard_init()
#define traceTASK_SWITCHED_IN() stack_guard_set(pxCurrentTCB->pxStack)
/* 第二道網。2：切換 task 時，除了檢查 stack 指標，也檢查 stack 最末端的 16 bytes 有沒有被改過 */
#define configCHECK_FOR_STACK_OVERFLOW 2
#define configUSE_MALLOC_FAILED_HOOK 1

/* ---- 量測 ---- */

#define configUSE_TRACE_FACILITY 1 /* 有這個才能用 uxTaskGetSystemState() 一次讀出所有 task 的狀態 */
/* 核心每次換 task 時讀一次微秒計數，累加到剛剛離開的 task 身上 */
#define configGENERATE_RUN_TIME_STATS 1
/* 核心只在「新的計數比舊的大」時才累加，所以計數不能歸零。32 位元的微秒 71.6 分鐘就歸零一次 */
#define configRUN_TIME_COUNTER_TYPE uint64_t
#define portCONFIGURE_TIMER_FOR_RUN_TIME_STATS() board_us_init()
#define portGET_RUN_TIME_COUNTER_VALUE() board_us()

/* ---- hook ---- */

#define configUSE_IDLE_HOOK 1 /* 沒事做時執行 WFI，見 app/idle_hook.c */
#define configUSE_TICK_HOOK 0

/* ---- 目前用不到的功能 ---- */

#define configUSE_EVENT_GROUPS 0
#define configUSE_CO_ROUTINES 0

/* ---- API 開關：1 才會編進來 ---- */

#define INCLUDE_uxTaskPriorityGet 1 /* 看得到 mutex 暫時把優先權調高 */
#define INCLUDE_vTaskDelay 1
#define INCLUDE_xTaskDelayUntil 1
#define INCLUDE_vTaskSuspend 1 /* 有它，portMAX_DELAY 才是「永遠等」。預設只是等 49.7 天 */

#endif
