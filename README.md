# learn-freertos

在 STM32F411CEU6（Black Pill）上從零學 FreeRTOS。先在 QEMU 裡把邏輯做對，再上板驗證。
完整規劃在 [ROADMAP.md](ROADMAP.md)。

## 目前進度

| 項目 | 狀態 |
|---|---|
| Step 1：骨架、工具鏈、裸機基線 | 在一台雲端 Ubuntu 24.04 上通過（QEMU）。使用者的電腦還沒重建過 |
| 在 Black Pill 上執行 | **還沒有。** `blackpill` 韌體只編譯過，沒有燒進任何板子 |
| FreeRTOS | 還沒放進來，Step 3 才開始 |

目前的韌體是**沒有 FreeRTOS 的裸機版本**，會漏接按鍵。這是故意留著的對照組，數字在 [docs/baseline.md](docs/baseline.md)。

## 從零重建（Ubuntu 24.04，x86_64）

系統套件：

```bash
sudo apt install build-essential cmake ninja-build git curl python3 procps
```

其他工具都裝在 repo 目錄裡，不動系統。下載約 330 MB，解開後約 2 GB：

```bash
scripts/setup.sh      # ARM GCC、QEMU、CMSIS、Unity，版本都釘死；可以重複執行
scripts/test_all.sh   # 編兩個韌體，跑完所有不需要板子的測試
```

最後一行出現 `test_all: 全部通過` 就是成功。

## 常用指令

```bash
cmake --preset qemu && cmake --build --preset qemu            # 模擬器用的韌體
cmake --preset blackpill && cmake --build --preset blackpill  # 板子用的韌體
scripts/sim_test.sh                                           # 只跑裸機基線
```

`sim_test.sh` 的紀錄放在 `build/sim/`：`uart.log` 是韌體送出的事件，`qemu.log` 是模擬器記下的暫存器存取。

## 兩個韌體

QEMU 沒有 F411，用的是相近的 STM32F405。同一份原始碼編出兩個韌體，差異只在 `board/qemu/` 和 `board/blackpill/`。

**QEMU 通過只代表共用的邏輯正確**，證明不了時脈、腳位和任何時間數字。詳細對照見 ROADMAP 2.3 節。

## 目錄

| 目錄 | 內容 |
|---|---|
| `app/` | 應用程式。`proto.c` 是純邏輯，可以在 PC 上測 |
| `board/` | 硬體層與連結腳本 |
| `scripts/` | 安裝、模擬、判定 |
| `tests/` | 單元測試與腳本測試 |
| `docs/` | [UART 事件格式](docs/protocol.md)、[基線與踩坑](docs/baseline.md) |

## 授權

[MIT](LICENSE)。`scripts/setup.sh` 下載的第三方工具與原始碼各有自己的授權，不包含在這個 repo 裡。
