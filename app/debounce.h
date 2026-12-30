/* 去彈跳：把抖動的準位變成「按下一次、放開一次」。純邏輯，不碰硬體，也不知道時間。
 *
 * 機械按鍵的接點碰到或分開時會彈跳，幾毫秒內通斷好幾次。做法是每隔固定時間取樣一次，
 * 連續 DEBOUNCE_SAMPLES 次都和目前狀態不同，才承認狀態真的變了；中間只要有一次相同就重新數。 */
#ifndef DEBOUNCE_H
#define DEBOUNCE_H

#include <stdbool.h>

/* 每 1 ms 取樣一次，所以是 5 ms。要比彈跳久，又要比最短的按鍵短：
 * 這裡的彈跳最長 4 ms，最短的按鍵 10 ms。真的按鍵彈多久，要到 Step 9 上板才知道。 */
#define DEBOUNCE_SAMPLES 5

struct debounce {
    bool pressed; /* 目前承認的狀態。全部填 0 就是「放開」 */
    int differ;   /* 已經連續幾次和 pressed 不同 */
};

/* 餵一次取樣。回傳 true 代表狀態剛剛改變，新狀態在 d->pressed。 */
bool debounce_sample(struct debounce *d, bool level_pressed);

/* 已經放開，也沒有正在數的變化，可以停止取樣，等下一次中斷再說。 */
bool debounce_idle(const struct debounce *d);

#endif
