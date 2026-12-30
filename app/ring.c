#include "ring.h"

size_t ring_used(const struct ring *r)
{
    return r->pos->head - r->pos->tail; /* 無號數相減，計數歸零過也不會錯 */
}

bool ring_put(const struct ring *r, const char *data, size_t len)
{
    uint32_t head = r->pos->head;

    if (len > r->size - ring_used(r)) {
        return false;
    }
    for (size_t i = 0; i < len; i++) {
        r->buf[(head + i) & (r->size - 1u)] = data[i];
    }
    __asm__ volatile("" ::: "memory"); /* 編譯器不准把下一行提前：內容都放好了，才讓對方看到 */
    r->pos->head = head + (uint32_t)len;
    return true;
}

char ring_pop(const struct ring *r)
{
    uint32_t tail = r->pos->tail;
    char c = r->buf[tail & (r->size - 1u)];

    __asm__ volatile("" ::: "memory"); /* 先讀走，才把位置讓出來 */
    r->pos->tail = tail + 1u;
    return c;
}

bool ring_sane(const struct ring *r)
{
    return ring_used(r) <= r->size;
}
