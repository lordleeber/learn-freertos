/* 命令列的規定，照 docs/protocol.md 的「PC 送給韌體的命令」。 */
#include <stdio.h>
#include <string.h>

#include "cmdline.h"
#include "experiment.h"
#include "unity.h"

static struct cmdline s_line;
static struct command s_last;
static int s_count; /* 到目前為止湊完幾行 */

void setUp(void)
{
    s_line = (struct cmdline){0};
    s_last = (struct command){0};
    s_count = 0;
}

void tearDown(void)
{
}

static void feed_bytes(const char *bytes, size_t n)
{
    for (size_t i = 0; i < n; i++) {
        struct command c;

        if (cmdline_feed(&s_line, bytes[i], &c)) {
            s_last = c;
            s_count++;
        }
    }
}

static void feed(const char *text)
{
    feed_bytes(text, strlen(text));
}

/* 送一行，核對剛好得到一個結果 */
static void expect(const char *text, enum cmd_result result, enum cmd_id id, uint32_t value)
{
    int before = s_count;

    feed(text);
    feed("\n");
    TEST_ASSERT_EQUAL_INT_MESSAGE(before + 1, s_count, text);
    TEST_ASSERT_EQUAL_INT_MESSAGE(result, s_last.result, text);
    TEST_ASSERT_EQUAL_INT_MESSAGE(id, s_last.id, text);
    TEST_ASSERT_EQUAL_UINT32_MESSAGE(value, s_last.value, text);
}

static void test_every_command(void)
{
    expect("help", CMD_OK, CMD_HELP, 0);
    expect("stat", CMD_OK, CMD_STAT, 0);
    expect("led 250", CMD_OK, CMD_LED, 250);
    expect("fault stack", CMD_OK, CMD_FAULT, FAULT_STACK_FILL);
    expect("fault heap", CMD_OK, CMD_FAULT, FAULT_HEAP);
    expect("fault cpu", CMD_OK, CMD_FAULT, FAULT_CPU);
    expect("fault assert", CMD_OK, CMD_FAULT, FAULT_ASSERT);
}

static void test_unknown_commands(void)
{
    /* 只有前幾個字對、大小寫不同、後面黏著別的字，都不算 */
    static const char *const bad[] = {"hel", "helpp", "HELP", "led250", "x", "stat,", "250 led"};

    for (size_t i = 0; i < sizeof bad / sizeof bad[0]; i++) {
        expect(bad[i], CMD_UNKNOWN, CMD_NONE, 0);
    }
}

static void test_wrong_arguments(void)
{
    static const char *const led[] = {"led", "led ", "led x", "led 25x", "led -5", "led +5", "led 2 5", "led 1.5",
                                      "led 0", "led 19", "led 10001", "led 4294967296", "led 4294967546"};

    for (size_t i = 0; i < sizeof led / sizeof led[0]; i++) {
        expect(led[i], CMD_BAD_ARG, CMD_LED, 0);
    }
    expect("help me", CMD_BAD_ARG, CMD_HELP, 0);
    expect("stat 1", CMD_BAD_ARG, CMD_STAT, 0);
    expect("fault", CMD_BAD_ARG, CMD_FAULT, 0);
    expect("fault stac", CMD_BAD_ARG, CMD_FAULT, 0);
    expect("fault stack heap", CMD_BAD_ARG, CMD_FAULT, 0);
}

static void test_limits_are_accepted(void)
{
    expect("led 20", CMD_OK, CMD_LED, LED_HALF_MIN_MS);
    expect("led 10000", CMD_OK, CMD_LED, LED_HALF_MAX_MS);
}

static void test_extra_spaces_are_fine(void)
{
    expect("  led   250  ", CMD_OK, CMD_LED, 250);
    expect("help ", CMD_OK, CMD_HELP, 0);
}

static void test_any_line_ending_and_empty_lines(void)
{
    feed("\n\r\n   \n");
    TEST_ASSERT_EQUAL_INT(0, s_count);
    feed("help\r\n"); /* \r 已經結束那一行，後面的 \n 是空的一行 */
    TEST_ASSERT_EQUAL_INT(1, s_count);
    feed("stat\r");
    TEST_ASSERT_EQUAL_INT(2, s_count);
    TEST_ASSERT_EQUAL_INT(CMD_STAT, s_last.id);
}

static void test_incomplete_line_waits(void)
{
    feed("led 2");
    TEST_ASSERT_EQUAL_INT(0, s_count);
    expect("50", CMD_OK, CMD_LED, 250);
}

static void test_too_long_is_one_error_and_the_next_line_works(void)
{
    char text[CMDLINE_MAX + 2u];

    memset(text, ' ', sizeof text);
    memcpy(text, "help", 4);
    text[CMDLINE_MAX] = '\0'; /* 剛好放得下 */
    expect(text, CMD_OK, CMD_HELP, 0);
    text[CMDLINE_MAX] = ' '; /* 多一個字，就算是空白也算太長 */
    text[CMDLINE_MAX + 1u] = '\0';
    expect(text, CMD_TOO_LONG, CMD_NONE, 0);
    for (int i = 0; i < 1000; i++) {
        feed("help ");
    }
    expect("", CMD_TOO_LONG, CMD_NONE, 0);
    expect("led 250", CMD_OK, CMD_LED, 250);
}

static void test_garbage_rejects_the_whole_line(void)
{
    static const char bad[] = {CMDLINE_GAP, '\t', '\b', 0x1B, 0x7F, (char)0x80, (char)0xFF};

    for (size_t i = 0; i < sizeof bad; i++) {
        feed_bytes("led 2", 5);
        feed_bytes(&bad[i], 1);
        expect("50", CMD_GARBLED, CMD_NONE, 0);
        expect("led 250", CMD_OK, CMD_LED, 250);
    }
}

/* 兩條命令中間掉了換行，剩下的部分剛好拼成一條合法的命令。不能執行它 */
static void test_two_commands_glued_by_a_gap_are_not_executed(void)
{
    feed("led 2");
    feed_bytes((const char[]){CMDLINE_GAP}, 1); /* 掉了 "00\nled 3" */
    expect("00", CMD_GARBLED, CMD_NONE, 0);
}

/* 掉字比太長重要：太長的行是 PC 端送錯，掉字是我們沒收好 */
static void test_garbled_wins_over_too_long(void)
{
    for (size_t i = 0; i < CMDLINE_MAX * 2u; i++) {
        feed("x");
    }
    feed_bytes((const char[]){CMDLINE_GAP}, 1);
    expect("", CMD_GARBLED, CMD_NONE, 0);
}

static uint32_t next_random(void)
{
    static uint32_t x = 2463534242u; /* xorshift：同樣的起點，每次跑都一樣 */

    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    return x;
}

/* 四分之一完全亂填，四分之一只填看得見的字（才會太長而不是有怪字），一半拿真的命令改掉幾個字，
 * 這樣才走得進解析的深處 */
static size_t random_line(char *out, size_t cap)
{
    static const char *const real[] = {"help", "stat", "led 250", "led 10000", "fault stack", "fault assert"};
    size_t n;

    uint32_t kind = next_random() % 4u;

    if (kind < 2u) {
        n = next_random() % cap;
        for (size_t i = 0; i < n; i++) {
            out[i] = (char)(kind == 0u ? next_random() : ' ' + next_random() % 95u);
        }
        return n;
    }
    const char *base = real[next_random() % (sizeof real / sizeof real[0])];

    n = strlen(base);
    memcpy(out, base, n);
    for (uint32_t edits = next_random() % 3u; edits > 0u; edits--) {
        out[next_random() % n] = (char)(' ' + next_random() % 95u);
    }
    return n;
}

/* 十萬筆亂數輸入。記憶體越界由 AddressSanitizer 抓；這裡核對的是：
 * 每個非空的行都剛好有一個結果，被接受的一定是範圍內的值，而且不管前面是什麼，下一條正確的命令都收得到 */
static void test_100000_random_inputs(void)
{
    int results[CMD_GARBLED + 1] = {0};

    for (int round = 0; round < 100000; round++) {
        char text[2u * CMDLINE_MAX];
        size_t n = random_line(text, sizeof text);
        bool pending = false; /* 目前這一行有沒有空白以外的字 */

        for (size_t i = 0; i < n; i++) {
            struct command c;
            bool end = text[i] == '\n' || text[i] == '\r';
            bool done = cmdline_feed(&s_line, text[i], &c);

            TEST_ASSERT_LESS_OR_EQUAL_size_t(CMDLINE_MAX, s_line.len);
            if (!end) {
                TEST_ASSERT_FALSE(done);
                pending = pending || text[i] != ' ';
                continue;
            }
            if (pending) {
                TEST_ASSERT_TRUE(done);
            }
            pending = false;
        }
        feed("\n");
        if (s_count > 0) {
            TEST_ASSERT_TRUE((unsigned)s_last.result <= CMD_GARBLED);
            results[s_last.result]++;
            if (s_last.result == CMD_OK) {
                TEST_ASSERT_NOT_EQUAL(CMD_NONE, s_last.id);
                if (s_last.id == CMD_LED) {
                    TEST_ASSERT_TRUE(s_last.value >= LED_HALF_MIN_MS && s_last.value <= LED_HALF_MAX_MS);
                }
            } else {
                TEST_ASSERT_EQUAL_UINT32(0, s_last.value);
            }
        }
        expect("led 777", CMD_OK, CMD_LED, 777);
        s_count = 0;
    }
    /* 每一種結果都要出現過，否則等於沒測到 */
    for (int i = 0; i <= CMD_GARBLED; i++) {
        TEST_ASSERT_GREATER_THAN_INT(100, results[i]);
    }
    printf("100000 筆亂數：接受 %d，沒有這個命令 %d，參數不對 %d，太長 %d，有怪字 %d\n", results[CMD_OK],
           results[CMD_UNKNOWN], results[CMD_BAD_ARG], results[CMD_TOO_LONG], results[CMD_GARBLED]);
}

static void test_names(void)
{
    TEST_ASSERT_EQUAL_STRING("-", cmdline_name(CMD_NONE));
    TEST_ASSERT_EQUAL_STRING("help", cmdline_name(CMD_HELP));
    TEST_ASSERT_EQUAL_STRING("stat", cmdline_name(CMD_STAT));
    TEST_ASSERT_EQUAL_STRING("led", cmdline_name(CMD_LED));
    TEST_ASSERT_EQUAL_STRING("fault", cmdline_name(CMD_FAULT));
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_every_command);
    RUN_TEST(test_unknown_commands);
    RUN_TEST(test_wrong_arguments);
    RUN_TEST(test_limits_are_accepted);
    RUN_TEST(test_extra_spaces_are_fine);
    RUN_TEST(test_any_line_ending_and_empty_lines);
    RUN_TEST(test_incomplete_line_waits);
    RUN_TEST(test_too_long_is_one_error_and_the_next_line_works);
    RUN_TEST(test_garbage_rejects_the_whole_line);
    RUN_TEST(test_two_commands_glued_by_a_gap_are_not_executed);
    RUN_TEST(test_garbled_wins_over_too_long);
    RUN_TEST(test_100000_random_inputs);
    RUN_TEST(test_names);
    return UNITY_END();
}
