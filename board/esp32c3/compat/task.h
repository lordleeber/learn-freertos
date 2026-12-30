/* 說明見同目錄的 FreeRTOS.h。這裡還要補上兩個和原版不同的地方。 */
#pragma once
#include "FreeRTOS.h"
#include "freertos/task.h"

/* ESP-IDF 的核心也要能跑在雙核心的晶片上。另一個核心不受「關中斷」影響，所以它的 critical section
 * 一定要指定用哪一個 spinlock，寫成 taskENTER_CRITICAL(&lock)。ESP32-C3 只有一個核心，不需要 lock，
 * 直接用它底下的單核心版本，寫法就和原版一樣，不必給參數。 */
#if !CONFIG_FREERTOS_UNICORE
#error "雙核心的晶片不能這樣做，要改用 spinlock"
#endif
#undef taskENTER_CRITICAL
#undef taskEXIT_CRITICAL
#define taskENTER_CRITICAL() vPortEnterCritical()
#define taskEXIT_CRITICAL()  vPortExitCritical()

/* ESP-IDF 在呼叫我們的程式之前，就已經啟動排程器了，見 board/esp32c3/app_main.c。 */
#define vTaskStartScheduler() app_main_tasks_ready()
void app_main_tasks_ready(void);
