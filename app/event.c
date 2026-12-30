#include "event.h"

#include <string.h>

#include "board.h"
#include "proto.h"

/* ASSERT 一行裡留給檔名的空間：64 減掉其他欄位在最長情況下的長度 */
#define ASSERT_FILE_MAX 24u

static uint32_t s_seq;

static void send(proto_msg *m)
{
    size_t len = proto_end(m);

    /* 放不下時不送半行，但序號照樣用掉，PC 端會看到跳號 */
    s_seq++;
    if (len > 0u) {
        event_write(m->buf, len);
    }
}

void event_emit(const char *evt, const uint32_t *args, size_t n)
{
    char buf[PROTO_LINE_MAX + 1u];
    proto_msg m;

    event_lock();
    proto_begin(&m, buf, sizeof buf, s_seq, board_millis(), evt);
    for (size_t i = 0; i < n; i++) {
        proto_u32(&m, args[i]);
    }
    send(&m);
    event_unlock();
}

void event_boot(void)
{
    char buf[PROTO_LINE_MAX + 1u];
    proto_msg m;

    proto_begin(&m, buf, sizeof buf, s_seq, board_millis(), "BOOT");
    proto_str(&m, board_name());
    proto_u32(&m, board_hclk_hz());
    proto_u32(&m, PROTO_VERSION);
    send(&m);
}

void event_task(const char *name, uint32_t stack_left, uint32_t cpu_us)
{
    char buf[PROTO_LINE_MAX + 1u];
    proto_msg m;

    event_lock();
    proto_begin(&m, buf, sizeof buf, s_seq, board_millis(), "TASK");
    proto_str(&m, name);
    proto_u32(&m, stack_left);
    proto_u32(&m, cpu_us);
    send(&m);
    event_unlock();
}

void event_step(const char *task, const char *stage, uint32_t priority)
{
    char buf[PROTO_LINE_MAX + 1u];
    proto_msg m;

    event_lock();
    proto_begin(&m, buf, sizeof buf, s_seq, board_millis(), "STEP");
    proto_str(&m, task);
    proto_str(&m, stage);
    proto_u32(&m, priority);
    send(&m);
    event_unlock();
}

void event_reply(uint32_t n, const char *result, const char *command, uint32_t value)
{
    char buf[PROTO_LINE_MAX + 1u];
    proto_msg m;

    event_lock();
    proto_begin(&m, buf, sizeof buf, s_seq, board_millis(), "RSP");
    proto_u32(&m, n);
    proto_str(&m, result);
    proto_str(&m, command);
    proto_u32(&m, value);
    send(&m);
    event_unlock();
}

void event_text(const char *evt, const char *text)
{
    char buf[PROTO_LINE_MAX + 1u];
    proto_msg m;

    event_lock();
    proto_begin(&m, buf, sizeof buf, s_seq, board_millis(), evt);
    proto_str(&m, text);
    send(&m);
    event_unlock();
}

void event_fault(const char *kind, const char *task)
{
    char buf[PROTO_LINE_MAX + 1u];
    proto_msg m;

    event_halt(); /* 排隊中的先送完，之後的直接送出 */
    proto_begin(&m, buf, sizeof buf, s_seq, board_millis(), "FAULT");
    proto_str(&m, kind);
    proto_str(&m, task);
    send(&m);
}

void event_assert(const char *file, uint32_t line)
{
    char buf[PROTO_LINE_MAX + 1u];
    proto_msg m;
    size_t len = strlen(file);

    if (len > ASSERT_FILE_MAX) {
        file += len - ASSERT_FILE_MAX; /* 太長就留尾巴，至少送得出去 */
    }
    proto_begin(&m, buf, sizeof buf, s_seq, board_millis(), "ASSERT");
    proto_str(&m, file);
    proto_u32(&m, line);
    send(&m);
}

void event_regs(uint32_t pc, uint32_t lr, uint32_t cfsr, uint32_t hfsr, uint32_t address)
{
    char buf[PROTO_LINE_MAX + 1u];
    proto_msg m;

    /* 五個暫存器放不進一行 64 個字元，所以分兩行 */
    proto_begin(&m, buf, sizeof buf, s_seq, board_millis(), "REGS");
    proto_hex32(&m, pc);
    proto_hex32(&m, lr);
    send(&m);
    proto_begin(&m, buf, sizeof buf, s_seq, board_millis(), "FSR");
    proto_hex32(&m, cfsr);
    proto_hex32(&m, hfsr);
    proto_hex32(&m, address);
    send(&m);
}

void event_heap(uint32_t free_now, uint32_t free_min)
{
    char buf[PROTO_LINE_MAX + 1u];
    proto_msg m;

    proto_begin(&m, buf, sizeof buf, s_seq, board_millis(), "HEAP");
    proto_u32(&m, free_now);
    proto_u32(&m, free_min);
    send(&m);
}
