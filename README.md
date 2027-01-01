# learn-freertos

在 STM32F411CEU6（Black Pill）上從零學 FreeRTOS。先在 QEMU 裡把邏輯做對，再上板驗證。
完整規劃在 [ROADMAP.md](ROADMAP.md)。

## 目前進度

| 項目 | 狀態 |
|---|---|
| Step 1：骨架、工具鏈、裸機基線 | 在一台雲端 Ubuntu 24.04 上通過（QEMU）。使用者的電腦還沒重建過 |
| Step 2：上板 | **還沒做**，需要 Black Pill 與 USB 轉 UART，先跳過 |
| Step 3：FreeRTOS 核心與心跳 task | 在 QEMU 上通過，同一台雲端機器 |
| Step 4：兩個 LED、心跳、阻塞工作各自一個 task | 在 QEMU 上通過，同一台雲端機器。阻塞工作不再拖慢 LED |
| Step 5：按鍵走中斷、queue、task | 在 QEMU 上通過，同一台雲端機器。按 100 次收到 100 次，裸機是 88 次。抖動是假設值，還沒碰過真的按鍵 |
| Step 6：故障回報與狀態回報 | 在 QEMU 上通過，同一台雲端機器。stack 護欄靠 CPU 的 MPU，還沒在真的晶片上驗過 |
| Step 7：優先權反轉、UART 改由單一 task 送 | 在 QEMU 上通過，同一台雲端機器。只比趨勢，毫秒數不代表板子 |
| Step 8：比較 queue 與 task notification | 在 QEMU 上通過，同一台雲端機器。按鍵暫時維持用 queue，等 Step 9 量完時間再定案 |
| Step 10a：UART 命令列 | 在 QEMU 上通過，同一台雲端機器。送 1,000 條命令，1,000 個回應都正確。DMA 接收與板子上的壓力測試是 Step 10b，**還沒做** |
| Step 15a：移植到 ESP32-C3 | 在樂鑫的 QEMU 上通過，同一台雲端機器。60 秒的事件和 STM32 逐筆相同。按鍵、LED 與實機是 Step 15b |
| Step 15b：ESP32-C3 上板 | **還沒驗收。** 按鍵、RGB LED 與上板腳本寫好了，只在 QEMU 和假的板子上跑過，等使用者在 ESP32-C3-DevKitM-1 上跑 |
| 在 Black Pill 上執行 | **還沒有。** `blackpill` 的韌體只編譯過，沒有燒進任何板子。ESP32-C3 也一樣 |

每個板子都有三個韌體，數字都在 [docs/baseline.md](docs/baseline.md)：

- `superloop`：沒有 FreeRTOS 的裸機版本，會漏接按鍵。這是故意留著的對照組。
- `rtos`：有 FreeRTOS，目前有兩個 LED、心跳、按鍵、阻塞工作、狀態回報、收命令與送 UART 八個 task。按鍵由中斷接住，出事時會自己報出種類與 task。後面的 step 都加在它上面。
- `inversion`：優先權反轉的實驗，只有三個 task 搶同一個鎖。

教學頁在 [docs/index.html](docs/index.html)。GitHub 只會顯示原始碼，請 clone 之後用瀏覽器打開。

## 從零重建（Ubuntu 24.04，x86_64）

系統套件：

```bash
sudo apt install build-essential cmake ninja-build git curl python3 procps
```

其他工具都裝在 repo 目錄裡，不動系統。下載約 330 MB，解開後約 2 GB：

```bash
scripts/setup.sh      # ARM GCC、QEMU、CMSIS、FreeRTOS 核心、Unity，版本都釘死；可以重複執行
scripts/test_all.sh   # 編兩種板子的韌體，跑完所有不需要板子的測試
```

最後一行出現 `test_all: 全部通過` 就是成功。ESP32-C3 要另外安裝，見 [docs/esp32c3.md](docs/esp32c3.md)；沒裝的話，`test_all.sh` 會略過那一項並說出來。

## 常用指令

```bash
cmake --preset qemu && cmake --build --preset qemu            # 模擬器用的韌體
cmake --preset blackpill && cmake --build --preset blackpill  # 板子用的韌體
scripts/sim_test.sh                                           # 只跑裸機基線
scripts/rtos_test.sh                                          # 只跑 FreeRTOS 韌體，並列出韌體大小
tests/sh/test_inversion.sh                                    # 優先權反轉：semaphore 與 mutex 各跑兩次
scripts/button_test.sh                                        # 從模擬器外部按 100 次按鍵
scripts/command_test.sh                                       # 送 1,000 條命令，逐筆核對回應
scripts/esp32c3_build.sh && scripts/esp32c3_test.sh           # ESP32-C3 的韌體與三項驗收
scripts/esp32c3_hil.sh                                        # 接上 ESP32-C3 板子：燒錄與上板驗收
```

紀錄分別放在 `build/sim/`、`build/sim-rtos/`、`build/sim-btn/` 與 `build/sim-cmd/`：`uart.log` 是韌體送出的事件，`qemu.log` 是模擬器記下的暫存器存取。

## 兩種板子

QEMU 沒有 F411，用的是相近的 STM32F405。同一份原始碼替模擬器和板子各編一次，差異只在 `board/qemu/` 和 `board/blackpill/`。

**QEMU 通過只代表共用的邏輯正確**，證明不了時脈、腳位和任何時間數字。詳細對照見 ROADMAP 2.3 節。

## 目錄

| 目錄 | 內容 |
|---|---|
| `app/` | 應用程式。`proto.c`、`ring.c`、`debounce.c`、`cmdline.c` 是純邏輯，可以在 PC 上測 |
| `config/` | FreeRTOS 核心的設定 |
| `board/` | 硬體層與連結腳本 |
| `esp32c3/` | ESP32-C3 的 ESP-IDF 專案設定，程式仍然在 `app/` 與 `board/esp32c3/` |
| `scripts/` | 安裝、模擬、判定 |
| `tests/` | 單元測試與腳本測試 |
| `docs/` | [教學頁](docs/index.html)、[UART 事件與命令的格式](docs/protocol.md)、[基線與踩坑](docs/baseline.md)、[ESP32-C3 的差異](docs/esp32c3.md) |

## 授權

[MIT](LICENSE)。`scripts/setup.sh` 下載的第三方工具與原始碼各有自己的授權，不包含在這個 repo 裡。
