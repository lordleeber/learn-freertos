#include "event.h"

#include <stdbool.h>
#include <string.h>

#include "board.h"
#include "proto.h"

/* ASSERT 一行裡留給檔名的空間：64 減掉其他欄位在最長情況下的長度 */
#define ASSERT_FILE_MAX 24u

static uint32_t s_seq;
static volatile bool s_writing; /* 正在送一行，assert 用它判斷要不要先補換行 */

static void send(proto_msg *m)
{
    size_t len = proto_end(m);

    /* 放不下時不送半行，但序號照樣用掉，PC 端會看到跳號 */
    s_seq++;
    if (len == 0u) {
        return;
    }
    s_writing = true;
    board_uart_write(m->buf, len);
    s_writing = false;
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

void event_assert(const char *file, uint32_t line)
{
    char buf[PROTO_LINE_MAX + 1u];
    proto_msg m;
    size_t len = strlen(file);

    if (s_writing) {
        board_uart_write("\n", 1);
    }
    if (len > ASSERT_FILE_MAX) {
        file += len - ASSERT_FILE_MAX; /* 太長就留尾巴，至少送得出去 */
    }
    proto_begin(&m, buf, sizeof buf, s_seq, board_millis(), "ASSERT");
    proto_str(&m, file);
    proto_u32(&m, line);
    send(&m);
}
