/* 事件編號與 ASSERT 的規定，照 docs/protocol.md。硬體層換成假的。 */
#include <stdlib.h>
#include <string.h>

#include "board.h"
#include "event.h"
#include "unity.h"

static char s_out[1024];
static size_t s_len;
static uint32_t s_now;  /* board_millis() 回傳的時間 */
static int s_locked;   /* 現在鎖了幾層 */
static int s_unlocked_reads; /* 沒上鎖就讀時間或交出一行的次數 */
static bool s_fault_mid_write; /* 下一次交出一行的途中，模擬中斷裡發生 assert */
static int s_halts;
static size_t s_halted_at;      /* event_halt() 被呼叫時，已經交出多少字元；0 代表沒有呼叫過 */

const char *board_name(void)
{
    return "fake";
}

uint32_t board_hclk_hz(void)
{
    return 1000;
}

void event_lock(void)
{
    s_locked++;
}

void event_unlock(void)
{
    s_locked--;
}

uint32_t board_millis(void)
{
    s_unlocked_reads += s_locked == 0;
    return s_now;
}

void event_write(const char *line, size_t len)
{
    s_unlocked_reads += s_locked == 0;
    if (s_fault_mid_write) {
        s_fault_mid_write = false;
        event_fault("ASSERT", "work");
        event_assert("queue.c", 12);
        return; /* 真的韌體在 assert 之後不會再送 */
    }
    memcpy(&s_out[s_len], line, len);
    s_len += len;
    s_out[s_len] = '\0';
}

void event_halt(void)
{
    s_halts++;
    s_halted_at = s_len;
}

void setUp(void)
{
    s_len = 0;
    s_out[0] = '\0';
    s_fault_mid_write = false;
    s_halts = 0;
    s_halted_at = 0;
    s_locked = 0;
    s_now = 7;
    s_unlocked_reads = 0;
}

void tearDown(void)
{
}

/* 序號是整支程式共用的，所以測試只看相對關係 */
static unsigned first_seq(const char *line)
{
    return (unsigned)strtoul(line + 1, NULL, 10);
}

static void test_sequence_increases_by_one(void)
{
    const uint32_t n = 3;
    const char *second;

    event_boot();
    event_emit("BEAT", &n, 1);
    second = strchr(s_out, '\n') + 1;
    TEST_ASSERT_EQUAL_UINT(first_seq(s_out) + 1u, first_seq(second));
    TEST_ASSERT_NOT_NULL(strstr(second, ",7,BEAT,3*"));
}

/* 序號、時間、送出要在同一次上鎖裡完成，否則兩個 task 會拿到同一個序號，或是兩行混在一起 */
static void test_emit_holds_the_lock_from_numbering_to_sending(void)
{
    const uint32_t n = 3;

    event_emit("BEAT", &n, 1);
    TEST_ASSERT_EQUAL_INT(0, s_unlocked_reads);
    TEST_ASSERT_EQUAL_INT(0, s_locked);
}

/* assert 可能就是在別人拿著鎖的時候發生的，它去等鎖會永遠等不到 */
static void test_assert_does_not_take_the_lock(void)
{
    event_assert("port.c", 1);
    TEST_ASSERT_GREATER_THAN_INT(0, s_unlocked_reads);
}

static void test_event_too_long_leaves_a_gap_and_no_half_line(void)
{
    static const uint32_t big[8] = {4000000000u, 4000000000u, 4000000000u, 4000000000u,
                                    4000000000u, 4000000000u, 4000000000u, 4000000000u};
    unsigned before;

    event_emit("A", NULL, 0);
    before = first_seq(s_out);
    setUp();
    event_emit("B", big, 8);
    TEST_ASSERT_EQUAL_STRING("", s_out);
    event_emit("C", NULL, 0);
    TEST_ASSERT_EQUAL_UINT(before + 2u, first_seq(s_out));
}

static void test_assert_line(void)
{
    event_assert("port.c", 343);
    TEST_ASSERT_EQUAL_CHAR('$', s_out[0]); /* 沒有打斷別人時，前面不能多出空行 */
    TEST_ASSERT_NOT_NULL(strstr(s_out, ",7,ASSERT,port.c,343*"));
}

/* 一行只交到一半就出事：那一行不見了，序號要跳過它，PC 端才知道少了一筆 */
static void test_fault_while_handing_over_a_line_leaves_a_gap(void)
{
    const uint32_t n = 3;
    unsigned before;

    event_emit("A", NULL, 0);
    before = first_seq(s_out);
    setUp();
    s_fault_mid_write = true;
    event_emit("BEAT", &n, 1);
    TEST_ASSERT_EQUAL_UINT(before + 2u, first_seq(s_out));
    TEST_ASSERT_NOT_NULL(strstr(s_out, ",7,FAULT,ASSERT,work*"));
    TEST_ASSERT_NOT_NULL(strstr(s_out, ",ASSERT,queue.c,12*"));
}

/* 之前排隊的要先送完，而且只叫一次，之後的細節才能直接送 */
static void test_fault_flushes_what_is_waiting_first(void)
{
    event_emit("A", NULL, 0);
    s_halted_at = 0;
    event_fault("HEAP", "work");
    event_heap(1, 2);
    TEST_ASSERT_EQUAL_INT(1, s_halts);
    TEST_ASSERT_EQUAL_PTR(strstr(s_out, "FAULT"), strchr(s_out + s_halted_at, 'F'));
}

/* 每一種故障的細節，在序號與時間都最長的時候還是要放得下一行 */
static void test_fault_details_fit_in_the_worst_case(void)
{
    s_now = 4294967295u;
    event_fault("ASSERT", "sixteen_chars_xx");
    event_regs(0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu);
    event_heap(4294967295u, 4294967295u);
    TEST_ASSERT_NOT_NULL(strstr(s_out, "FAULT,ASSERT,sixteen_chars_xx*"));
    TEST_ASSERT_NOT_NULL(strstr(s_out, "REGS,ffffffff,ffffffff*"));
    TEST_ASSERT_NOT_NULL(strstr(s_out, "FSR,ffffffff,ffffffff,ffffffff*"));
    TEST_ASSERT_NOT_NULL(strstr(s_out, "HEAP,4294967295,4294967295*"));
    for (const char *line = s_out; *line != '\0'; line = strchr(line, '\n') + 1) {
        size_t seq_digits = strcspn(line + 1, ",");
        size_t len = strcspn(line, "\n") + 1u;

        /* 測試裡的序號只有一兩位數，換算成 10 位數時的長度 */
        TEST_ASSERT_LESS_OR_EQUAL_size_t(64, len + 10u - seq_digits);
    }
}

/* 命令的回應與說明，在最長的時候也要放得下一行 */
static void test_replies_fit_in_the_worst_case(void)
{
    s_now = 4294967295u;
    event_reply(4294967295u, "GARBLED", "-", 0);
    event_reply(4294967295u, "UNKNOWN", "-", 0);
    event_reply(4294967295u, "OK", "led", 10000);
    event_text("HELP", "fault <stack|heap|cpu|assert>");
    TEST_ASSERT_NOT_NULL(strstr(s_out, ",RSP,4294967295,GARBLED,-,0*"));
    TEST_ASSERT_NOT_NULL(strstr(s_out, ",RSP,4294967295,UNKNOWN,-,0*"));
    TEST_ASSERT_NOT_NULL(strstr(s_out, ",RSP,4294967295,OK,led,10000*"));
    TEST_ASSERT_NOT_NULL(strstr(s_out, ",HELP,fault <stack|heap|cpu|assert>*"));
    TEST_ASSERT_EQUAL_INT(0, s_unlocked_reads);
    for (const char *line = s_out; *line != '\0'; line = strchr(line, '\n') + 1) {
        TEST_ASSERT_LESS_OR_EQUAL_size_t(64, strcspn(line, "\n") + 1u + 10u - strcspn(line + 1, ","));
    }
}

static void test_long_file_name_still_gets_out(void)
{
    event_assert("a_really_long_file_name_that_does_not_fit_in_one_line.c", 4294967295u);
    TEST_ASSERT_NOT_NULL(strstr(s_out, "fit_in_one_line.c,4294967295*"));
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_sequence_increases_by_one);
    RUN_TEST(test_emit_holds_the_lock_from_numbering_to_sending);
    RUN_TEST(test_assert_does_not_take_the_lock);
    RUN_TEST(test_event_too_long_leaves_a_gap_and_no_half_line);
    RUN_TEST(test_assert_line);
    RUN_TEST(test_fault_while_handing_over_a_line_leaves_a_gap);
    RUN_TEST(test_fault_flushes_what_is_waiting_first);
    RUN_TEST(test_fault_details_fit_in_the_worst_case);
    RUN_TEST(test_replies_fit_in_the_worst_case);
    RUN_TEST(test_long_file_name_still_gets_out);
    return UNITY_END();
}
