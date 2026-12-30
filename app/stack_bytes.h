/* stack 大小一律用 STACK_BYTES() 填，單位是 byte。
 *
 * xTaskCreate() 的 stack 參數，單位是「一個 StackType_t」。ARM_CM4F port 的 StackType_t 是
 * 4 bytes，所以填 256 會拿到 1024 bytes；ESP-IDF 的是 1 byte，同樣填 256 只有 256 bytes。
 * 用 byte 寫再除以 sizeof(StackType_t)，兩邊都會得到同樣大小。
 *
 * 最後那個 sizeof 是編譯期檢查，條件成立時等於 1，不影響結果；不成立時陣列大小是 -1，
 * 編譯就會失敗。小於 256 多半是把 word 數當成 byte 填，而且光是切換 task 時存一次含 FPU 的
 * 暫存器就要 51 個 word（204 bytes）。不是 8 的倍數沒有意義，因為 stack 要對齊 8 bytes。 */
#ifndef STACK_BYTES_H
#define STACK_BYTES_H

#define STACK_BYTES(n)                                                                      \
    ((configSTACK_DEPTH_TYPE)((n) / sizeof(StackType_t) /                                   \
                              sizeof(char[((n) >= 256 && (n) % 8 == 0) ? 1 : -1])))

#endif
