/* 把 UART 收到的字，一個一個湊成一行，再看懂那一行是什麼命令。純邏輯，不碰硬體也不碰核心。
 * 命令與回應的規定見 docs/protocol.md。
 *
 * 從外面進來的東西什麼都可能有：打錯字、少了一半、太長、雜訊。原則是「看不懂就說看不懂」，
 * 絕對不能猜，也不能寫到緩衝區外面。 */
#ifndef CMDLINE_H
#define CMDLINE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* 一行最多幾個字，不含換行。最長的命令是 "fault assert"，留一點餘裕給多打的空白 */
#define CMDLINE_MAX 32u

/* 中間掉了字的地方，由收字的中斷放進這個字。正常的命令不會有它，所以那一行一定會被拒絕 */
#define CMDLINE_GAP '\0'

/* led 命令接受的半週期（毫秒）。每切換一次就送一行事件，太快會把 UART 塞滿 */
#define LED_HALF_MIN_MS 20u
#define LED_HALF_MAX_MS 10000u

enum cmd_id {
    CMD_NONE, /* 看不懂，不知道是哪一個 */
    CMD_HELP,
    CMD_STAT,
    CMD_LED,
    CMD_FAULT,
};

enum cmd_result {
    CMD_OK,
    CMD_UNKNOWN, /* 沒有這個命令 */
    CMD_BAD_ARG, /* 有這個命令，但參數不對、少了或多了 */
    CMD_TOO_LONG,
    CMD_GARBLED, /* 有不該出現的字，或中間掉了字 */
};

struct command {
    enum cmd_result result;
    enum cmd_id id;
    uint32_t value; /* led：毫秒。fault：FAULT_xxx，見 experiment.h。其他是 0 */
};

/* 還沒湊完的一行。全部填 0 就是空的 */
struct cmdline {
    char buf[CMDLINE_MAX + 1u]; /* 多一格放字串結尾的 '\0' */
    size_t len;
    bool too_long;
    bool garbled;
};

/* 餵一個字。湊完一行時回傳 true，結果在 *out。\r 和 \n 都算換行；空的一行不算命令，回傳 false。 */
bool cmdline_feed(struct cmdline *l, char c, struct command *out);

/* 命令的名字，看不懂的是 "-"。 */
const char *cmdline_name(enum cmd_id id);

#endif
