#include "proto.h"

static void put(proto_msg *m, char c)
{
    if (m->len < m->cap) {
        m->buf[m->len++] = c;
    } else {
        m->overflow = true;
    }
}

static void put_u32(proto_msg *m, uint32_t value)
{
    char digits[10];
    size_t n = 0;

    do {
        digits[n++] = (char)('0' + value % 10u);
        value /= 10u;
    } while (value != 0u);
    while (n > 0u) {
        put(m, digits[--n]);
    }
}

void proto_begin(proto_msg *m, char *buf, size_t cap, uint32_t seq, uint32_t ms, const char *evt)
{
    m->buf = buf;
    /* 留一格給 '\0'，再套上格式規定的上限 */
    m->cap = cap > PROTO_LINE_MAX ? PROTO_LINE_MAX : (cap > 0u ? cap - 1u : 0u);
    m->len = 0;
    m->overflow = false;

    put(m, '$');
    put_u32(m, seq);
    put(m, ',');
    put_u32(m, ms);
    put(m, ',');
    while (*evt != '\0') {
        put(m, *evt++);
    }
}

void proto_u32(proto_msg *m, uint32_t value)
{
    put(m, ',');
    put_u32(m, value);
}

void proto_hex32(proto_msg *m, uint32_t value)
{
    put(m, ',');
    for (int shift = 28; shift >= 0; shift -= 4) {
        put(m, "0123456789abcdef"[(value >> shift) & 0xFu]);
    }
}

void proto_str(proto_msg *m, const char *text)
{
    put(m, ',');
    for (; *text != '\0'; text++) {
        unsigned char c = (unsigned char)*text;
        bool safe = c >= 0x20u && c < 0x7Fu && c != '$' && c != ',' && c != '*';

        put(m, safe ? (char)c : '_');
    }
}

size_t proto_end(proto_msg *m)
{
    static const char hex[] = "0123456789ABCDEF";
    unsigned x = 0;

    for (size_t i = 1; i < m->len; i++) {
        x ^= (unsigned char)m->buf[i];
    }
    put(m, '*');
    put(m, hex[(x >> 4) & 0xFu]);
    put(m, hex[x & 0xFu]);
    put(m, '\n');
    if (m->overflow) {
        return 0;
    }
    m->buf[m->len] = '\0';
    return m->len;
}
