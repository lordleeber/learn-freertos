/* proto.c 的單元測試。預期字串照 docs/protocol.md 手寫。 */
#include "proto.h"
#include "unity.h"

#include <string.h>

void setUp(void) {}
void tearDown(void) {}

static void test_documented_example(void)
{
    char buf[PROTO_LINE_MAX + 1];
    proto_msg m;

    proto_begin(&m, buf, sizeof buf, 12, 3400, "LED");
    proto_u32(&m, 0);
    proto_u32(&m, 1);
    size_t n = proto_end(&m);

    TEST_ASSERT_EQUAL_STRING("$12,3400,LED,0,1*48\n", buf);
    TEST_ASSERT_EQUAL_size_t(strlen(buf), n);
}

static void test_u32_max_and_zero(void)
{
    char buf[PROTO_LINE_MAX + 1];
    proto_msg m;

    proto_begin(&m, buf, sizeof buf, 4294967295u, 0, "X");
    TEST_ASSERT_NOT_EQUAL(0, proto_end(&m));
    TEST_ASSERT_EQUAL_STRING_LEN("$4294967295,0,X*", buf, 16);
}

static void test_hex_is_always_eight_digits(void)
{
    char buf[PROTO_LINE_MAX + 1];
    proto_msg m;

    proto_begin(&m, buf, sizeof buf, 0, 0, "X");
    proto_hex32(&m, 0x82u);
    proto_hex32(&m, 0xFEDCBA98u);
    TEST_ASSERT_NOT_EQUAL(0, proto_end(&m));
    TEST_ASSERT_EQUAL_STRING_LEN("$0,0,X,00000082,fedcba98*", buf, 25);
}

static void test_string_argument_cannot_break_framing(void)
{
    char buf[PROTO_LINE_MAX + 1];
    proto_msg m;

    proto_begin(&m, buf, sizeof buf, 0, 0, "BOOT");
    proto_str(&m, "a$b,c*d\ne\xE4");
    TEST_ASSERT_NOT_EQUAL(0, proto_end(&m));
    TEST_ASSERT_EQUAL_STRING_LEN("$0,0,BOOT,a_b_c_d_e_*", buf, 21);
}

static void test_longest_line_fits_exactly(void)
{
    char buf[PROTO_LINE_MAX + 1];
    char text[64];
    proto_msg m;

    /* "$0,0,X," 7 個字元，結尾 "*HH\n" 4 個字元 */
    memset(text, 'a', sizeof text);
    text[PROTO_LINE_MAX - 11] = '\0';
    proto_begin(&m, buf, sizeof buf, 0, 0, "X");
    proto_str(&m, text);
    TEST_ASSERT_EQUAL_size_t(PROTO_LINE_MAX, proto_end(&m));
}

static void test_too_long_is_refused_not_truncated(void)
{
    char buf[PROTO_LINE_MAX + 1];
    char text[64];
    proto_msg m;

    memset(text, 'a', sizeof text);
    text[PROTO_LINE_MAX - 10] = '\0';
    proto_begin(&m, buf, sizeof buf, 0, 0, "X");
    proto_str(&m, text);
    TEST_ASSERT_EQUAL_size_t(0, proto_end(&m));
}

static void test_small_buffer_is_never_overrun(void)
{
    char buf[16];
    proto_msg m;

    memset(buf, 0x55, sizeof buf);
    proto_begin(&m, buf, 8, 123456, 789, "LED");
    proto_u32(&m, 1);
    TEST_ASSERT_EQUAL_size_t(0, proto_end(&m));
    for (size_t i = 8; i < sizeof buf; i++) {
        TEST_ASSERT_EQUAL_HEX8(0x55, buf[i]);
    }
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_documented_example);
    RUN_TEST(test_u32_max_and_zero);
    RUN_TEST(test_hex_is_always_eight_digits);
    RUN_TEST(test_string_argument_cannot_break_framing);
    RUN_TEST(test_longest_line_fits_exactly);
    RUN_TEST(test_too_long_is_refused_not_truncated);
    RUN_TEST(test_small_buffer_is_never_overrun);
    return UNITY_END();
}
