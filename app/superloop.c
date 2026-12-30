/* Step 1 的裸機基線：一個主迴圈做所有事。
 *
 * 這裡的漏接是故意留著的。阻塞工作進行時，主迴圈讀不到按鍵，短按就會不見。
 * 後面的 step 用 FreeRTOS 解決，這裡只負責把現況量下來，不要修。 */
#include "board.h"
#include "proto.h"

#define LED0_HALF_MS   200u
#define LED1_HALF_MS   700u
#define WORK_PERIOD_MS 330u /* 不和 LED 的 200、700 ms 對齊，才看得出 LED 被拖慢 */
#define WORK_BUSY_MS   50u

struct blinker {
    enum board_led led;
    uint32_t half_ms;
    uint32_t next_ms;
    bool on;
};

static uint32_t s_seq;

static void emit(proto_msg *m)
{
    size_t len = proto_end(m);

    if (len == 0u) {
        /* 不送半行。序號照樣用掉，PC 端會看到跳號 */
        s_seq++;
        return;
    }
    board_uart_write(m->buf, len);
    s_seq++;
}

static void emit_event(const char *evt, const uint32_t *args, size_t n)
{
    char buf[PROTO_LINE_MAX + 1u];
    proto_msg m;

    proto_begin(&m, buf, sizeof buf, s_seq, board_millis(), evt);
    for (size_t i = 0; i < n; i++) {
        proto_u32(&m, args[i]);
    }
    emit(&m);
}

static void emit_boot(void)
{
    char buf[PROTO_LINE_MAX + 1u];
    proto_msg m;

    proto_begin(&m, buf, sizeof buf, s_seq, board_millis(), "BOOT");
    proto_str(&m, board_name());
    proto_u32(&m, board_hclk_hz());
    proto_u32(&m, PROTO_VERSION);
    emit(&m);
}

/* 時間到了沒。用相減比較，毫秒繞回 0 也不會錯。 */
static bool due(uint32_t next_ms)
{
    return (int32_t)(board_millis() - next_ms) >= 0;
}

static void blink(struct blinker *b)
{
    if (!due(b->next_ms)) {
        return;
    }
    b->next_ms += b->half_ms;
    b->on = !b->on;
    board_led_set(b->led, b->on);
    emit_event("LED", (const uint32_t[]){(uint32_t)b->led, b->on}, 2);
}

static void poll_button(void)
{
    static bool was_pressed;
    bool pressed = board_button_pressed();

    if (pressed != was_pressed) {
        was_pressed = pressed;
        emit_event("BTN", (const uint32_t[]){pressed}, 1);
    }
}

static void blocking_work(void)
{
    uint32_t start;

    emit_event("WORK", (const uint32_t[]){1}, 1);
    start = board_millis();
    while (board_millis() - start < WORK_BUSY_MS) {
    }
    emit_event("WORK", (const uint32_t[]){0}, 1);
}

int main(void)
{
    struct blinker led0 = {BOARD_LED_0, LED0_HALF_MS, LED0_HALF_MS, false};
    struct blinker led1 = {BOARD_LED_1, LED1_HALF_MS, LED1_HALF_MS, false};
    uint32_t next_work_ms = WORK_PERIOD_MS;

    board_init();
    emit_boot();
    for (;;) {
        blink(&led0);
        blink(&led1);
        poll_button();
        if (due(next_work_ms)) {
            next_work_ms += WORK_PERIOD_MS;
            blocking_work();
        }
        board_idle();
    }
}
