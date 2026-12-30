/* UART 事件的組字串。格式見 docs/protocol.md。純邏輯，不碰硬體。 */
#ifndef PROTO_H
#define PROTO_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define PROTO_VERSION  1u
#define PROTO_LINE_MAX 64u /* 含換行，不含字串結尾的 '\0' */

typedef struct {
    char *buf;
    size_t cap;
    size_t len;
    bool overflow;
} proto_msg;

/* evt 只能是大寫英文字母，由呼叫端保證。 */
void proto_begin(proto_msg *m, char *buf, size_t cap, uint32_t seq, uint32_t ms, const char *evt);
void proto_u32(proto_msg *m, uint32_t value);
/* 8 位小寫十六進位，不加 0x，不足補 0。給位址與暫存器用。 */
void proto_hex32(proto_msg *m, uint32_t value);
void proto_str(proto_msg *m, const char *text);

/* 補上檢查碼與換行，回傳整行長度。放不下就回傳 0，內容不可使用。 */
size_t proto_end(proto_msg *m);

#endif
