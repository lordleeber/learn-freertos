/* 環狀緩衝區：一行要嘛整行放進去，要嘛完全不放。 */
#include <string.h>

#include "ring.h"
#include "unity.h"

static char s_buf[16];
static struct ring_pos s_pos;
static const struct ring s_ring = {.buf = s_buf, .size = sizeof s_buf, .pos = &s_pos};

void setUp(void)
{
    memset(s_buf, '#', sizeof s_buf);
    s_pos = (struct ring_pos){0, 0};
}

void tearDown(void)
{
}

static const char *drain(void)
{
    static char out[64];
    size_t n = 0;

    while (ring_used(&s_ring) > 0u) {
        out[n++] = ring_pop(&s_ring);
    }
    out[n] = '\0';
    return out;
}

static void test_comes_out_in_the_order_it_went_in(void)
{
    TEST_ASSERT_TRUE(ring_put(&s_ring, "abc", 3));
    TEST_ASSERT_TRUE(ring_put(&s_ring, "de", 2));
    TEST_ASSERT_EQUAL_STRING("abcde", drain());
    TEST_ASSERT_EQUAL_size_t(0, ring_used(&s_ring));
}

static void test_wraps_around_the_end(void)
{
    for (int i = 0; i < 20; i++) {
        TEST_ASSERT_TRUE(ring_put(&s_ring, "0123456", 7));
        TEST_ASSERT_EQUAL_STRING("0123456", drain());
    }
}

static void test_can_be_filled_to_the_last_byte(void)
{
    TEST_ASSERT_TRUE(ring_put(&s_ring, "0123456789abcdef", 16));
    TEST_ASSERT_FALSE(ring_put(&s_ring, "x", 1));
    TEST_ASSERT_EQUAL_STRING("0123456789abcdef", drain());
}

static void test_a_line_that_does_not_fit_is_not_cut(void)
{
    TEST_ASSERT_TRUE(ring_put(&s_ring, "0123456789", 10));
    TEST_ASSERT_FALSE(ring_put(&s_ring, "ABCDEFG", 7));
    TEST_ASSERT_TRUE(ring_put(&s_ring, "ABCDEF", 6));
    TEST_ASSERT_EQUAL_STRING("0123456789ABCDEF", drain());
}

/* 兩個計數一直往上加，超過 32 位元歸零之後也不能錯 */
static void test_counters_may_overflow(void)
{
    s_pos.head = s_pos.tail = 0xFFFFFFFBu;
    TEST_ASSERT_TRUE(ring_put(&s_ring, "0123456789", 10));
    TEST_ASSERT_EQUAL_size_t(10, ring_used(&s_ring));
    TEST_ASSERT_EQUAL_STRING("0123456789", drain());
}

/* 停機時要先確認它沒有被寫壞，否則會送出幾十億個字 */
static void test_corruption_is_noticed(void)
{
    TEST_ASSERT_TRUE(ring_sane(&s_ring));
    s_pos.head = 17;
    TEST_ASSERT_FALSE(ring_sane(&s_ring));
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_comes_out_in_the_order_it_went_in);
    RUN_TEST(test_wraps_around_the_end);
    RUN_TEST(test_can_be_filled_to_the_last_byte);
    RUN_TEST(test_a_line_that_does_not_fit_is_not_cut);
    RUN_TEST(test_counters_may_overflow);
    RUN_TEST(test_corruption_is_noticed);
    return UNITY_END();
}
