#include "cmdline.h"

#include <string.h>

#include "experiment.h" /* FAULT_xxx 的編號 */

#define WORDS_MAX 3u /* 命令、參數，再多留一格，才看得出「多了一個」 */

static const struct {
    const char *name;
    enum cmd_id id;
} s_commands[] = {
    {"help", CMD_HELP},
    {"stat", CMD_STAT},
    {"led", CMD_LED},
    {"fault", CMD_FAULT},
};

static const struct {
    const char *name;
    uint32_t value;
} s_faults[] = {
    {"stack", FAULT_STACK_FILL},
    {"heap", FAULT_HEAP},
    {"cpu", FAULT_CPU},
    {"assert", FAULT_ASSERT},
};

#define COUNT(array) (sizeof(array) / sizeof((array)[0]))

/* 把一行切成用空白隔開的字，直接在原地放 '\0'。回傳有幾個字，超過 WORDS_MAX 的不管 */
static size_t split(char *line, char *words[WORDS_MAX])
{
    size_t n = 0;

    while (n < WORDS_MAX) {
        while (*line == ' ') {
            line++;
        }
        if (*line == '\0') {
            break;
        }
        words[n++] = line;
        while (*line != ' ' && *line != '\0') {
            line++;
        }
        if (*line == '\0') {
            break;
        }
        *line++ = '\0';
    }
    return n;
}

/* 只收十進位數字，而且要在 lowest～highest 之間。不用 strtoul()：它會接受 "-5"、" 5" 和 "5x" */
static bool parse_number(const char *text, uint32_t lowest, uint32_t highest, uint32_t *value)
{
    uint32_t v = 0;

    for (; *text != '\0'; text++) {
        if (*text < '0' || *text > '9') {
            return false;
        }
        v = v * 10u + (uint32_t)(*text - '0');
        if (v > highest) { /* 每加一位就檢查，所以 v 不可能大到繞回 0 */
            return false;
        }
    }
    *value = v;
    return v >= lowest;
}

static bool parse_fault(const char *text, uint32_t *value)
{
    for (size_t i = 0; i < COUNT(s_faults); i++) {
        if (strcmp(text, s_faults[i].name) == 0) {
            *value = s_faults[i].value;
            return true;
        }
    }
    return false;
}

static struct command parse(char *line)
{
    struct command c = {CMD_UNKNOWN, CMD_NONE, 0};
    char *words[WORDS_MAX];
    size_t n = split(line, words); /* 呼叫的人保證至少有一個字 */
    bool ok = false;

    for (size_t i = 0; i < COUNT(s_commands); i++) {
        if (strcmp(words[0], s_commands[i].name) == 0) {
            c.id = s_commands[i].id;
        }
    }
    switch (c.id) {
    case CMD_NONE:
        return c;
    case CMD_HELP:
    case CMD_STAT:
        ok = n == 1u;
        break;
    case CMD_LED:
        ok = n == 2u && parse_number(words[1], LED_HALF_MIN_MS, LED_HALF_MAX_MS, &c.value);
        break;
    case CMD_FAULT:
        ok = n == 2u && parse_fault(words[1], &c.value);
        break;
    }
    if (!ok) {
        c.value = 0;
    }
    c.result = ok ? CMD_OK : CMD_BAD_ARG;
    return c;
}

static bool only_spaces(const char *text)
{
    return text[strspn(text, " ")] == '\0';
}

bool cmdline_feed(struct cmdline *l, char c, struct command *out)
{
    bool complete = false;

    if (c != '\n' && c != '\r') {
        if (c < ' ' || c > '~') { /* 不管 char 有沒有正負號，0x80 以上的字都不在這個範圍裡 */
            l->garbled = true;
        } else if (l->len == CMDLINE_MAX) {
            l->too_long = true; /* 後面的字都丟掉，等到換行再一次回報 */
        } else {
            l->buf[l->len++] = c;
        }
        return false;
    }

    l->buf[l->len] = '\0';
    if (l->garbled || l->too_long) {
        *out = (struct command){l->garbled ? CMD_GARBLED : CMD_TOO_LONG, CMD_NONE, 0};
        complete = true;
    } else if (!only_spaces(l->buf)) {
        *out = parse(l->buf);
        complete = true;
    }
    l->len = 0;
    l->garbled = l->too_long = false;
    return complete;
}

const char *cmdline_name(enum cmd_id id)
{
    for (size_t i = 0; i < COUNT(s_commands); i++) {
        if (s_commands[i].id == id) {
            return s_commands[i].name;
        }
    }
    return "-";
}
