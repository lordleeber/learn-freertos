/* 對照組的開關。主程式一律用這裡的預設值；tests/sh/ 用編譯選項改掉其中一個，
 * 編出「只差一個地方」的韌體，量到的差異才知道是誰造成的。
 * 例如 cmake -DEXTRA_DEFINES=WORK_ENABLED=0。 */
#ifndef EXPERIMENT_H
#define EXPERIMENT_H

/* 以下兩個只有 inversion 韌體用到，見 app/inversion.c。
 * 1：共用的東西用 mutex 保護。0：用 binary semaphore，會發生優先權反轉 */
#ifndef SHARE_USE_MUTEX
#define SHARE_USE_MUTEX 1
#endif

/* 中優先權 task 的工作量是幾倍 */
#ifndef MID_SCALE
#define MID_SCALE 1
#endif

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

/* 按鍵的訊息怎麼從中斷和 timer 交給 button task，見 app/link.c。
 * 0：queue，每一筆都留著。1：task notification，只記得最新的一筆 */
#ifndef BUTTON_NOTIFY
#define BUTTON_NOTIFY 0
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
#define FAULT_LOG_BROKEN 9 /* 一行送到一半時，事件的緩衝區被寫壞，接著 assert 不成立 */
#ifndef FAULT_TRIGGER
#define FAULT_TRIGGER FAULT_NONE
#endif

/* 1：fault 命令真的會讓 culprit 出事。正式版是 0，命令只會回答 OFF */
#ifndef FAULT_COMMAND
#define FAULT_COMMAND 0
#endif

/* 1：culprit 第一個建立，stack 旁邊就是核心的變數。0：最後才建立，旁邊是別的 task */
#ifndef FAULT_TASK_FIRST
#define FAULT_TASK_FIRST 1
#endif

/* 0：不設 stack 護欄，只剩核心自己的檢查 */
#ifndef STACK_GUARD
#define STACK_GUARD 1
#endif

/* 收命令的 stream buffer 有幾 bytes。115200 一毫秒進來 11.5 個字，128 可以撐 11 ms 沒有人來拿 */
#ifndef RX_BUF_BYTES
#define RX_BUF_BYTES 128
#endif

/* 0：掉了字也不在 stream buffer 裡做記號 */
#ifndef RX_MARK_GAP
#define RX_MARK_GAP 1
#endif

/* 事件的緩衝區，要是 2 的次方。不急的人只用前四分之一（log_wait_room()），其餘留給要準時的 task */
#ifndef LOG_BUF_BYTES
#define LOG_BUF_BYTES 1024
#endif

/* 0：送事件時不上鎖 */
#ifndef EVENT_LOCK
#define EVENT_LOCK 1
#endif

/* UART 每個字最少花幾微秒。QEMU 送字不花時間，填 87 就是板子 115200 的速度（10 個位元） */
#ifndef UART_CHAR_US
#define UART_CHAR_US 0
#endif

/* 微秒計數從多少開始。填接近 2^32 的值，不用等 71 分鐘就能看到它歸零 */
#ifndef US_COUNTER_START
#define US_COUNTER_START 0u
#endif

#endif
