# 在 ESP32-C3 上跑：怎麼裝、怎麼共用、哪裡不同

`rtos` 韌體的 ESP32-C3 版。**目前只在樂鑫的 QEMU 上跑過，沒有燒進任何板子。** 按鍵與 LED 的程式寫好了，上板驗收（Step 15b）還沒做。

## 安裝與測試

```bash
sudo apt install build-essential cmake ninja-build git curl python3 python3-venv procps libslirp0
scripts/setup_esp32c3.sh                   # 全部放在 .tools/，下載約 700 MB，裝好約 3.9 GB。不必先跑 setup.sh
scripts/esp32c3_build.sh                   # 編四個韌體，後三個只給測試用
scripts/esp32c3_test.sh                    # 三項驗收
```

連不到 PyPI 的環境改用 `scripts/setup_esp32c3.sh --github`，Python 套件與 libslirp 從 GitHub 抓原始碼。**雲端驗過的只有 `--github` 這條路**；上面那一條用的是 ESP-IDF 官方的安裝程式，還沒有人跑過。

版本：ESP-IDF v6.1.1，它的工具清單指定 RISC-V GCC 15.2.0（`esp-15.2.0_20251204`）與 QEMU `esp_develop_9.2.2_20260417`。

## 在板子上跑

板子是 ESP32-C3-DevKitM-1，用它的 Micro-USB 孔接到電腦。板上有 USB 轉 UART 晶片（CP2102N），不必另外接線。

```bash
sudo usermod -aG dialout $USER   # 只要一次。做完登出再登入，才有權限開序列埠
scripts/esp32c3_hil.sh           # 編譯、燒錄、自動測試，最後請你看 LED、按 BOOT 鍵
```

結果打包成 `build/esp32c3-hil/<日期時間>.zip`。`--auto` 只做不需要人的部分，`--hands` 只做需要人的部分。

| 用到的 | 腳位 | 說明 |
|---|---|---|
| UART0 | GPIO21 送、GPIO20 收 | 接到 CP2102N，電腦上是 `/dev/ttyUSB0` 這種名稱 |
| BOOT 鍵 | GPIO9 | 按下是低電位。重新開機的那一刻按著，晶片會進入燒錄模式，不執行韌體 |
| RGB LED | GPIO8 | LED 0 是紅光、LED 1 是藍光，都亮是紫色 |

**電腦也能自己按 BOOT 鍵。** CP2102N 有兩條控制線：只有 RTS 動作是重置，只有 DTR 動作是把 GPIO9 拉低，和按鍵按下一樣。燒錄工具靠它們進入燒錄模式，上板腳本借來按鍵。它不會彈跳，所以仍然要人按 100 次。

遇到問題時：

| 看到 | 原因與做法 |
|---|---|
| 沒有權限開 `/dev/ttyUSB0` | 還沒加入 `dialout` 群組，或加了之後還沒重新登入 |
| 找不到板子 | 多半是只能充電的 USB 線。換線或換孔 |
| 看得到 USB 晶片，沒有序列埠 | 點字機的程式 `brltty` 搶走了。`sudo apt remove brltty` 之後重新插拔 |
| 燒不進去 | 按住 BOOT、按一下 RST、放開 BOOT，再重跑 |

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
- 沒有一般的 GPIO：寫入沒有作用，讀到的永遠是 0。BOOT 鍵是低電位有效，所以看起來像從開機起一直按著，第 5 ms 會有一筆 `BTN,1`。和 STM32 比較時，STM32 那邊也模擬成一直按著（`SIM_HOLD=1`）。燒進板子的是同一個檔案，韌體裡沒有替模擬器寫特例。
- 沒有送波形的 RMT，所以看不出 LED 的顏色對不對。程式送了 4 次都等不到「送完了」，就不再送。
- 看門狗預設是關的，和官方的 `idf.py qemu` 一樣；設 `SIM_WATCHDOG=1` 才打開。
- 標準輸入不能接 `/dev/null`，否則 UART 不會有任何輸出。`sim_test.sh` 已經處理。
