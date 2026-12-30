/* 兩個 LED，各自一個 task。
 *
 * 裸機版（superloop.c）要自己記住「下一次該切換是什麼時候」，每一圈都去比對，還會被別的工作拖慢。
 * 這裡每個 LED 只管自己：切換，然後睡到下一次。兩個 task 執行的是同一個函式，差別只有傳進去的參數。 */
#include "FreeRTOS.h"
#include "task.h"

#include "app_tasks.h"
#include "board.h"
#include "event.h"
#include "experiment.h"

struct blinker {
    enum board_led led;
    volatile uint32_t half_ms; /* 多久切換一次，也就是閃爍週期的一半。別的 task 會改它 */
    uint32_t body_ms;          /* 對照組用：每一圈多花的時間 */
    bool use_delay;            /* 對照組用：改用 vTaskDelay() */
};

/* static：task 會一直讀它，不能放在 main() 的 stack 上。排程器啟動後，那塊記憶體就給中斷用了 */
static struct blinker s_leds[] = {
    {BOARD_LED_0, 200, LED0_BODY_MS, LED0_USE_VTASKDELAY},
    {BOARD_LED_1, 700, 0, false},
};

static void blink_task(void *arg)
{
    const struct blinker *b = arg;
    TickType_t woke = xTaskGetTickCount(); /* 上一次「該醒」的時間，之後由 xTaskDelayUntil() 更新 */
    bool on = false;

    for (;;) {
        if (b->use_delay) {
            /* 從「現在」起算。這一圈前面花掉的時間會加進週期裡，每圈都多一點 */
            vTaskDelay(pdMS_TO_TICKS(b->half_ms));
        } else {
            /* 從「上一次該醒的時間」起算。這一圈花多久、中間被誰打斷，都不會累積 */
            xTaskDelayUntil(&woke, pdMS_TO_TICKS(b->half_ms));
        }
        on = !on;
        board_led_set(b->led, on);
        event_emit("LED", (const uint32_t[]){(uint32_t)b->led, on}, 2);

        for (uint32_t start = board_millis(); board_millis() - start < b->body_ms;) {
        }
    }
}

void blink_set_rate(uint32_t half_ms)
{
    struct blinker *b = &s_leds[0];

    /* 32 位元一次寫完，LED task 不會讀到一半新一半舊。
     * 上鎖是為了讓「改掉」和「送出 RATE」之間沒有人插進來，紀錄的順序才等於實際發生的順序 */
    event_lock();
    if (b->half_ms != half_ms) {
        b->half_ms = half_ms;
        event_emit("RATE", (const uint32_t[]){(uint32_t)b->led, half_ms}, 2);
    }
    event_unlock();
}

void blink_next_rate(void)
{
    event_lock(); /* 看一眼和改掉之間，command task 不能插進來。這個鎖可以巢狀 */
    blink_set_rate(s_leds[0].half_ms == 200u ? 100u : 200u);
    event_unlock();
}

void blink_start(void)
{
    static const char *const names[] = {"led0", "led1"};

    for (size_t i = 0; i < 2; i++) {
        BaseType_t ok = xTaskCreate(blink_task, names[i], STACK_BYTES(1024), &s_leds[i], PRIO_BLINK, NULL);

        configASSERT(ok == pdPASS);
    }
}
