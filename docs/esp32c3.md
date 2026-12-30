# 在 ESP32-C3 上跑：怎麼裝、怎麼共用、哪裡不同

`rtos` 韌體的 ESP32-C3 版。**目前只在樂鑫的 QEMU 上跑過，沒有燒進任何板子。** 按鍵與 LED 是 Step 15b。

## 安裝與測試

```bash
sudo apt install libslirp0 python3-venv    # 樂鑫的 QEMU 與 ESP-IDF 要用
scripts/setup_esp32c3.sh                   # 全部放在 .tools/，下載約 700 MB，裝好約 3.9 GB
scripts/esp32c3_build.sh                   # 編四個韌體，後三個只給測試用
scripts/esp32c3_test.sh                    # 三項驗收
```

連不到 PyPI 的環境改用 `scripts/setup_esp32c3.sh --github`，Python 套件與 libslirp 從 GitHub 抓原始碼。**雲端驗過的只有 `--github` 這條路**；上面那一條用的是 ESP-IDF 官方的安裝程式，還沒有人跑過。

版本：ESP-IDF v6.1.1，它的工具清單指定 RISC-V GCC 15.2.0（`esp-15.2.0_20251204`）與 QEMU `esp_develop_9.2.2_20260417`。

## 程式怎麼共用

| 部分 | STM32 | ESP32-C3 |
|---|---|---|
| 應用程式 `app/` | 共用，一份 | 同左。`fault.c`、`idle_hook.c` 不編，那兩件事 ESP-IDF 自己做 |
| 硬體層 | `board/common/`、`board/qemu/`、`board/blackpill/` | `board/esp32c3/` |
| 進入點 | `main()` | ESP-IDF 呼叫 `app_main()`，它再呼叫同一個 `main()` |
| 核心的設定 | `config/FreeRTOSConfig.h` | `esp32c3/sdkconfig.defaults` |
| 核心 | 上游 V11.3.4 | ESP-IDF 內建，V10.5.1 的改版 |
| 標頭寫法 | `"FreeRTOS.h"` | `"freertos/FreeRTOS.h"`，由 `board/esp32c3/compat/` 轉接 |

## 哪些是 FreeRTOS，哪些是廠商加的

| 項目 | 上游 FreeRTOS（STM32 這邊） | ESP-IDF | 我們怎麼處理 |
|---|---|---|---|
| stack 大小的單位 | word，4 bytes | **byte** | 一律寫 `STACK_BYTES(byte 數)` |
| tick | 自己設，我們用 1,000 Hz | 預設 **100 Hz** | 設成 1,000，編譯時檢查 |
| 誰啟動排程器 | 我們，在 `main()` 最後 | **進 `app_main()` 之前就啟動了** | 先把自己調到最急，全部建立完再離開 |
| critical section | `taskENTER_CRITICAL()` | 要多給一個 **spinlock**，因為也要支援雙核心 | 單核心不需要，`compat/task.h` 補上原版的寫法 |
| 優先權有幾級 | 自己設，我們用 6 | 固定 25 | 只用 1～4，不受影響 |
| timer task 的優先權 | 自己設，我們用 4 | 預設 1 | 設成 4，編譯時檢查 |
| heap | `heap_4`，16 KB 的陣列 | 自己的配置器，管理剩下的全部 SRAM | 只用 `pvPortMalloc()` 這一層，不受影響 |
| CPU 使用率的計時 | 自己接計時器（TIM5） | 內建，從晶片開機就開始數 | 第一次回報會多約 17 ms，判定時容許 |
| 中斷 | 函式取對名字就會被呼叫；優先權 0 最急 | 執行時登記；**1～7，越大越急** | 由硬體層登記，再呼叫同一個處理函式 |
| stack 溢位 | 我們用 MPU 做的護欄 | 晶片內建的 stack 指標比對 | 用它的。**QEMU 沒有模擬**，要上板驗 |
| 一個 task 佔住 CPU | 還沒有，Step 13 才做 | 內建**看門狗**，idle 5 秒沒輪到就出聲 | 打開，並改成停機 |
| 出事時 | 自己寫的 `FAULT` 事件 | 印出一大段文字，預設**重新開機** | 改成印完停住。不是我們的格式，判定會不通過 |

最下面兩列是廠商加的，上游 FreeRTOS 沒有這些東西。

## 模擬器的限制

- `BOOT` 回報的 CPU 頻率是 80 MHz，但設定的是 160 MHz。樂鑫的 QEMU 不理會切換頻率的寫入，永遠回答 80 MHz（`hw/riscv/esp32c3_clk.c`）。
- UART 送字不花時間，也不會漏字或收壞。
- 沒有一般的 GPIO，所以沒有按鍵與 LED。`LED` 事件照送，但沒有接到任何腳位。
- 看門狗預設是關的，和官方的 `idf.py qemu` 一樣；設 `SIM_WATCHDOG=1` 才打開。
- 標準輸入不能接 `/dev/null`，否則 UART 不會有任何輸出。`sim_test.sh` 已經處理。
