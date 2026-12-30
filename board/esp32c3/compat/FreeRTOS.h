/* 讓 app/ 的 #include "FreeRTOS.h" 找得到 ESP-IDF 內建的核心。
 *
 * ESP-IDF 規定要寫 "freertos/FreeRTOS.h"，app/ 寫的是原版 FreeRTOS 的 "FreeRTOS.h"。這個目錄只在編
 * ESP32-C3 時才會放進搜尋路徑，兩邊的寫法不同的地方都集中在這裡和 task.h，app/ 就不必改。 */
#pragma once
#include "freertos/FreeRTOS.h"

#include "stack_bytes.h" /* STM32 那邊是由 config/FreeRTOSConfig.h 引用的 */
