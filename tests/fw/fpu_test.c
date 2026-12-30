/* 測試韌體：兩個 task 同時把 FPU 的 32 個暫存器用滿，看切換 task 時有沒有互相污染。
 *
 * 每個 task 讓 s1～s31 從 1～31 開始，每一圈各加一次 s0，最後全部加起來。
 * 只要有一個暫存器在切換時沒存好，總和就會錯。數值都是小於 2^24 的整數，float 可以精確表示，
 * 所以 PC 端能算出唯一的正確答案（見 docs/protocol.md 的 FPU）。 */
#include "FreeRTOS.h"
#include "task.h"

#include "board.h"
#include "event.h"
#include "stm32f4xx.h"

#define ROUNDS 20000u /* 在 QEMU 約 5 ms，一次計算會被 tick 打斷好幾次 */

struct job {
    uint32_t id;
    uint32_t step;
};

static uint32_t sum_with_all_registers(uint32_t step, uint32_t rounds)
{
    static const float start[31] = {1,  2,  3,  4,  5,  6,  7,  8,  9,  10, 11, 12, 13, 14, 15, 16,
                                    17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31};
    const float *from = start;
    uint32_t sum;

    /* 用組合語言才能保證真的用到每一個暫存器，C 編譯器會自己決定用幾個 */
    __asm__ volatile(
        "vmov s0, %[step]        \n"
        "vcvt.f32.u32 s0, s0     \n"
        "vldmia %[from]!, {s1-s31} \n"
        "1:                      \n"
        ".irp n, 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31 \n"
        "vadd.f32 s\\n, s\\n, s0 \n"
        ".endr                   \n"
        "subs %[rounds], #1      \n"
        "bne 1b                  \n"
        ".irp n, 2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31 \n"
        "vadd.f32 s1, s1, s\\n   \n"
        ".endr                   \n"
        "vcvt.u32.f32 s1, s1     \n"
        "vmov %[sum], s1         \n"
        : [sum] "=r"(sum), [rounds] "+r"(rounds), [from] "+r"(from)
        : [step] "r"(step), "m"(start)
        : "cc", "s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9", "s10", "s11", "s12", "s13",
          "s14", "s15", "s16", "s17", "s18", "s19", "s20", "s21", "s22", "s23", "s24", "s25", "s26", "s27",
          "s28", "s29", "s30", "s31");
    return sum;
}

static void fpu_task(void *arg)
{
    const struct job *job = arg;

#ifdef FPU_BREAK_CONTEXT
    /* 對照組：核心啟動時打開了「進中斷時自動保存 FPU 暫存器」，這裡把它關掉 */
    FPU->FPCCR &= ~(FPU_FPCCR_ASPEN_Msk | FPU_FPCCR_LSPEN_Msk);
#endif
    for (;;) {
        uint32_t sum = sum_with_all_registers(job->step, ROUNDS);

        /* 兩個 task 都要送事件，送的時候先不准換 task */
        vTaskSuspendAll();
        event_emit("FPU", (const uint32_t[]){job->id, job->step, ROUNDS, sum}, 4);
        (void)xTaskResumeAll();
    }
}

int main(void)
{
    static const struct job jobs[] = {{0, 1}, {1, 2}};

    board_init();
    event_boot();
    /* 優先權相同，每個 tick 輪流一次 */
    for (size_t i = 0; i < 2; i++) {
        BaseType_t ok = xTaskCreate(fpu_task, "fpu", STACK_BYTES(1024), (void *)&jobs[i], tskIDLE_PRIORITY + 1, NULL);

        configASSERT(ok == pdPASS);
    }
    vTaskStartScheduler();
    configASSERT(pdFALSE);
}
