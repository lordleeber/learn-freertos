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

#endif
