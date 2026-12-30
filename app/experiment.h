/* 對照組的開關。主程式一律用這裡的預設值；tests/sh/ 用編譯選項改掉其中一個，
 * 編出「只差一個地方」的韌體，量到的差異才知道是誰造成的。
 * 例如 cmake -DEXTRA_DEFINES=WORK_ENABLED=0。 */
#ifndef EXPERIMENT_H
#define EXPERIMENT_H

/* 0：不建立阻塞工作的 task */
#ifndef WORK_ENABLED
#define WORK_ENABLED 1
#endif

/* 阻塞工作的優先權。調到最高（configMAX_PRIORITIES - 1）時，它會擋住所有 task */
#ifndef WORK_PRIO
#define WORK_PRIO PRIO_WORK
#endif

/* LED 0 的 task 每一圈多花幾毫秒。QEMU 送一行 UART 不花時間，板子用 115200 送一行
 * 約 20 個字要 20 × 10 位元 ÷ 115200 ≈ 1.7 ms。填 2 就是在模擬器裡把這段時間補回來。 */
#ifndef LED0_BODY_MS
#define LED0_BODY_MS 0
#endif

/* 1：LED 0 改用 vTaskDelay() 等待，其他不變 */
#ifndef LED0_USE_VTASKDELAY
#define LED0_USE_VTASKDELAY 0
#endif

/* 按鍵中斷的優先權（0 最急）。小於 5 就不能呼叫 FreeRTOS，核心會停在 assert */
#ifndef BUTTON_IRQ_PRIO
#define BUTTON_IRQ_PRIO 5
#endif

/* 0：中斷不管是哪一種邊緣都收下 */
#ifndef BUTTON_IRQ_CHECK_PENDING
#define BUTTON_IRQ_CHECK_PENDING 1
#endif

/* 按鍵的 queue 有幾格。平常只會用到 1～2 格 */
#ifndef BUTTON_QUEUE_LEN
#define BUTTON_QUEUE_LEN 8
#endif

/* 故意讓名叫 culprit 的 task 在第 1 秒出事，見 app/fault_trigger.c。正式版一律是 FAULT_NONE */
#define FAULT_NONE       0
#define FAULT_STACK_FILL 1 /* stack 溢位，一路寫滿 */
#define FAULT_STACK_SKIP 2 /* stack 溢位，但大部分沒有寫到 */
#define FAULT_HEAP       3 /* 要一塊給不起的記憶體 */
#define FAULT_CPU        4 /* 讀一個不存在的位址 */
#define FAULT_ASSERT     5
#define FAULT_ISR        6 /* 觸發按鍵中斷。要搭配 BUTTON_IRQ_PRIO=4 才會在中斷裡 assert */
#define FAULT_LOW_STACK  7 /* stack 只剩幾十 bytes 時 assert 不成立 */
#define FAULT_CPU_MAIN   8 /* 排程器還沒啟動，main() 就執行到不存在的指令 */
#ifndef FAULT_TRIGGER
#define FAULT_TRIGGER FAULT_NONE
#endif

/* 1：culprit 第一個建立，stack 旁邊就是核心的變數。0：最後才建立，旁邊是別的 task */
#ifndef FAULT_TASK_FIRST
#define FAULT_TASK_FIRST 1
#endif

/* 0：不設 stack 護欄，只剩核心自己的檢查 */
#ifndef STACK_GUARD
#define STACK_GUARD 1
#endif

/* 微秒計數從多少開始。填接近 2^32 的值，不用等 71 分鐘就能看到它歸零 */
#ifndef US_COUNTER_START
#define US_COUNTER_START 0u
#endif

#endif
