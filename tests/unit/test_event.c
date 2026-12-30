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
static int s_unlocked_reads; /* 沒上鎖就讀時間或送字的次數 */
static bool s_assert_mid_line; /* 下一次送事件送到第 5 個字元時，模擬中斷裡發生 assert */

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

void board_uart_write(const char *data, size_t len)
{
    s_unlocked_reads += s_locked == 0;
    for (size_t i = 0; i < len; i++) {
        if (s_assert_mid_line && i == 5u) {
            s_assert_mid_line = false;
            event_fault("ASSERT", "work");
            event_assert("queue.c", 12);
            return; /* 真的韌體在 assert 之後不會再送 */
        }
        s_out[s_len++] = data[i];
    }
    s_out[s_len] = '\0';
}

void setUp(void)
{
    s_len = 0;
    s_out[0] = '\0';
    s_assert_mid_line = false;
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

static void test_assert_in_the_middle_of_a_line_starts_a_new_line(void)
{
    const uint32_t n = 3;
    const char *second;

    s_assert_mid_line = true;
    event_emit("BEAT", &n, 1);
    second = strchr(s_out, '\n') + 1;
    TEST_ASSERT_EQUAL_size_t(6, second - s_out);
    TEST_ASSERT_EQUAL_UINT(first_seq(s_out) + 1u, first_seq(second));
    TEST_ASSERT_NOT_NULL(strstr(second, ",7,FAULT,ASSERT,work*"));
    /* 只有第一行前面要補換行，後面的不能再多出空行 */
    TEST_ASSERT_NULL(strstr(second, "\n\n"));
    TEST_ASSERT_NOT_NULL(strstr(second, ",ASSERT,queue.c,12*"));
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
    RUN_TEST(test_assert_in_the_middle_of_a_line_starts_a_new_line);
    RUN_TEST(test_fault_details_fit_in_the_worst_case);
    RUN_TEST(test_long_file_name_still_gets_out);
    return UNITY_END();
}
