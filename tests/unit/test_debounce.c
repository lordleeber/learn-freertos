/* 去彈跳的規定：連續 DEBOUNCE_SAMPLES 次取樣都和目前狀態不同，才算真的改變。
 *
 * 每個測試用一個字串描述按鍵的準位，一個字元是 1 ms：# 是按著，. 是放開。 */
#include <string.h>

#include "debounce.h"
#include "unity.h"

static struct debounce s_d;
static int s_presses;
static int s_releases;
static int s_first_change; /* 第一次改變發生在第幾次取樣，從 1 起算；0 代表沒有 */

void setUp(void)
{
    s_d = (struct debounce){0};
    s_presses = s_releases = s_first_change = 0;
}

void tearDown(void)
{
}

static void feed(const char *levels)
{
    for (int i = 0; levels[i] != '\0'; i++) {
        if (debounce_sample(&s_d, levels[i] == '#')) {
            *(s_d.pressed ? &s_presses : &s_releases) += 1;
            s_first_change = s_first_change ? s_first_change : i + 1;
        }
    }
}

static void expect(int presses, int releases)
{
    TEST_ASSERT_EQUAL_INT_MESSAGE(presses, s_presses, "按下次數");
    TEST_ASSERT_EQUAL_INT_MESSAGE(releases, s_releases, "放開次數");
}

static void test_clean_press_counts_once(void)
{
    feed("############..........");
    expect(1, 1);
    TEST_ASSERT_EQUAL_INT(DEBOUNCE_SAMPLES, s_first_change);
}

static void test_bounce_while_pressing_counts_once(void)
{
    feed("#.#.##.#########..........");
    expect(1, 1);
}

static void test_bounce_while_releasing_counts_once(void)
{
    feed("############.#..#.#..........");
    expect(1, 1);
}

static void test_long_press_counts_once(void)
{
    char held[3001];

    memset(held, '#', sizeof held - 1);
    held[sizeof held - 1] = '\0';
    feed(held);
    expect(1, 0);
    feed("..........");
    expect(1, 1);
}

static void test_glitch_shorter_than_the_limit_is_ignored(void)
{
    feed("####....#...###......");
    expect(0, 0);
}

static void test_exactly_enough_samples_counts(void)
{
    _Static_assert(DEBOUNCE_SAMPLES == 5, "下面的字串照 5 次寫的");
    feed("####.");
    expect(0, 0);
    feed("#####");
    expect(1, 0);
}

static void test_two_presses_count_twice(void)
{
    feed("########........########........");
    expect(2, 2);
}

/* 取樣可以停的條件：已經放開，而且這一次取樣也是放開。按著的時候不能停，否則會漏掉放開 */
static void test_idle_only_when_released_and_quiet(void)
{
    TEST_ASSERT_TRUE(debounce_idle(&s_d));
    feed("#");
    TEST_ASSERT_FALSE(debounce_idle(&s_d));
    feed(".");
    TEST_ASSERT_TRUE(debounce_idle(&s_d));
    feed("#####");
    TEST_ASSERT_FALSE(debounce_idle(&s_d));
    feed("....");
    TEST_ASSERT_FALSE(debounce_idle(&s_d));
    feed(".");
    TEST_ASSERT_TRUE(debounce_idle(&s_d));
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_clean_press_counts_once);
    RUN_TEST(test_bounce_while_pressing_counts_once);
    RUN_TEST(test_bounce_while_releasing_counts_once);
    RUN_TEST(test_long_press_counts_once);
    RUN_TEST(test_glitch_shorter_than_the_limit_is_ignored);
    RUN_TEST(test_exactly_enough_samples_counts);
    RUN_TEST(test_two_presses_count_twice);
    RUN_TEST(test_idle_only_when_released_and_quiet);
    return UNITY_END();
}
