/* 環狀緩衝區：一個人放、另一個人拿。純邏輯，不碰硬體也不碰核心。
 *
 * head 與 tail 只會往上加，用到時才換算成陣列的位置，所以「滿」和「空」不會分不清楚。
 * 放的人只改 head，拿的人只改 tail。有好幾個人要放時，由呼叫端自己排隊。 */
#ifndef RING_H
#define RING_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

struct ring_pos {
    volatile uint32_t head; /* 到目前為止放過幾個字 */
    volatile uint32_t tail; /* 到目前為止拿走幾個字 */
};

/* 不會變的和會變的分開。宣告成 const 時，這一份會放進 flash，就算 RAM 被寫壞，也不會指到別的地方去 */
struct ring {
    char *buf;
    uint32_t size; /* 必須是 2 的次方 */
    struct ring_pos *pos;
};

size_t ring_used(const struct ring *r);
/* 整段放進去才算數；放不下就完全不放，回傳 false。 */
bool ring_put(const struct ring *r, const char *data, size_t len);
/* 拿一個字。呼叫前要先確認 ring_used() 不是 0。 */
char ring_pop(const struct ring *r);
/* head 與 tail 的關係合不合理。不合理代表這塊記憶體被別人寫壞了。 */
bool ring_sane(const struct ring *r);

#endif
