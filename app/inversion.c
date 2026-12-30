/* 優先權反轉的實驗，一個獨立的韌體。
 *
 * low 和 high 共用一樣東西，同一時間只能有一個人用。mid 不用它，但比 low 急。每 200 ms 一輪：
 *
 *   0 ms   low 拿到鎖，要用 10 ms
 *   2 ms   high 也要用，只好等 low
 *   4 ms   mid 醒來，要算 20 ms（MID_SCALE 倍）
 *
 * 用 binary semaphore 時，mid 會插在 low 前面。low 停住，等 low 的 high 也跟著停住，
 * 所以最急的 high 反而要等 mid。用 mutex 時，核心發現 high 在等 low，就暫時把 low 調成和 high 一樣急。 */
#include "FreeRTOS.h"
#include "semphr.h"
#include "task.h"

#include "app_tasks.h"
#include "board.h"
#include "event.h"
#include "experiment.h"

#define PERIOD_MS 200u
#define LOW_MS    10u
#define MID_MS    (20u * (MID_SCALE))
#define HIGH_MS   1u
/* 每一輪要留一點空檔給 log task，否則紀錄送不出來 */
_Static_assert(LOW_MS + MID_MS + HIGH_MS <= PERIOD_MS - 20u, "MID_SCALE 太大，一輪做不完");

struct job {
    const char *name;
    uint32_t start_ms; /* 每一輪的第幾毫秒醒來 */
    uint32_t busy_ms;  /* 要用掉多少 CPU 時間 */
    UBaseType_t priority;
    bool shares; /* 要不要先拿到鎖 */
};

static const struct job s_jobs[] = {
    {"low", 0, LOW_MS, PRIO_INV_LOW, true},
    {"mid", 4, MID_MS, PRIO_INV_MID, false},
    {"high", 2, HIGH_MS, PRIO_INV_HIGH, true},
};

static SemaphoreHandle_t s_share;

/* 用掉 ms 毫秒的 CPU 時間。被別人插隊的時間不算，所以不能看時鐘，要問核心「我自己用了多少」 */
static void compute(uint32_t ms)
{
    const uint64_t end = ulTaskGetRunTimeCounter(NULL) + ms * 1000u;

    while (ulTaskGetRunTimeCounter(NULL) < end) {
    }
}

/* 第三個參數是這個 task 現在的優先權，看得到 mutex 有沒有把它調高 */
static void step(const struct job *job, const char *stage)
{
    event_step(job->name, stage, uxTaskPriorityGet(NULL));
}

static void job_task(void *arg)
{
    const struct job *job = arg;
    TickType_t woke = 0; /* 三個 task 都從同一個時刻起算，才對得齊 */

    /* woke 只能是過去的時間。直接填 start_ms 的話，核心會以為計數歸零過，每次都不等 */
    xTaskDelayUntil(&woke, pdMS_TO_TICKS(job->start_ms + 1u));
    for (;;) {
        xTaskDelayUntil(&woke, pdMS_TO_TICKS(PERIOD_MS));
        if (job->shares) {
            step(job, "WANT");
            (void)xSemaphoreTake(s_share, portMAX_DELAY);
        }
        step(job, job->shares ? "HOLD" : "RUN");
        compute(job->busy_ms);
        step(job, "DONE"); /* 放開之前就先記下來，放開的那一刻 high 會馬上插進來 */
        if (job->shares) {
            (void)xSemaphoreGive(s_share);
        }
    }
}

int main(void)
{
    board_init();
    event_boot();
    log_start();

    /* 兩個版本只差這裡，拿和放的程式完全相同 */
#if SHARE_USE_MUTEX
    s_share = xSemaphoreCreateMutex();
    configASSERT(s_share != NULL);
#else
    s_share = xSemaphoreCreateBinary(); /* 剛建立時是「已經被拿走」，要先放一次 */
    configASSERT(s_share != NULL);
    (void)xSemaphoreGive(s_share);
#endif
    for (size_t i = 0; i < sizeof s_jobs / sizeof s_jobs[0]; i++) {
        BaseType_t ok = xTaskCreate(job_task, s_jobs[i].name, STACK_BYTES(1024), (void *)&s_jobs[i],
                                    s_jobs[i].priority, NULL);

        configASSERT(ok == pdPASS);
    }
    vTaskStartScheduler();
    configASSERT(pdFALSE);
}
