# learn-freertos ROADMAP

在 STM32F103C8T6 上從零學 FreeRTOS：一個 step 就是一個 branch、一個 PR，每一步都留下可以重跑的驗收證據。

- 規劃方法：[`project-bootstrap`](https://github.com/poyilee1030/mySkills/blob/main/project-bootstrap/SKILL.md)。step-1 合併之後，每一步用 [`step-execution`](https://github.com/poyilee1030/mySkills/blob/main/step-execution/SKILL.md) 執行。
- 本文版本與相容性的查證日期：**2026-12-30**，來源編號 `[n]` 對應文末「查證來源」。
- **目前進度：只有這份規劃。** 還沒有任何程式碼，也沒有任何東西在板子上跑過。

## 1. 專案目標

一條可以驗收的最終鏈路：

```text
按鍵 ──► EXTI ISR ──► queue ──► 處理 task ──► LED 換頻率
                                    │
內部溫度 ─► ADC+DMA ─► 濾波 task ────┼──► UART 事件紀錄 ──► PC 端腳本判定
                                    │
PC 命令 ──► UART RX+DMA ─► 命令 task ┘        （看門狗監看每個 task）
```

**終驗（Step 12）**：連續跑 8 小時、注入至少 10,000 個按鍵事件，由 **PC 端腳本**從 UART 收到的紀錄判定：
事件遺失 0、序號連續、非預期重啟 0、每個 task 的 stack 餘裕都在門檻以上。

不在範圍內：USB、檔案系統、網路、自製電路板、產品化。

## 2. 基準表

### 2.1 硬體

| 項目 | 已知 | 來源 |
|---|---|---|
| MCU | STM32F103C8T6：Cortex-M3、最高 72 MHz、64 KB flash、20 KB SRAM、最多 3 組 USART | [1] |
| 中斷優先權位元 | 4 位元（`__NVIC_PRIO_BITS = 4`） | [2] |
| 板子 | 型號未確認。若是常見的 Blue Pill：LED 在 PC13、低電位點亮；只有 reset 鍵，**沒有使用者按鍵** | [3] |
| 第二塊板 | ESP32，型號未確認（決定是雙核還是單核），只在選做的 Step 14 用到 | 使用者提供 |

### 2.2 軟體（2026-12 時點）

| 元件 | 釘住的版本 | 查到的現況 | 來源 |
|---|---|---|---|
| FreeRTOS Kernel | **V11.3.4**（`42f31723b1ba`） | 2026-12-30 發佈。與 V11.3.3 比對，`ARM_CM3` port、`queue.c`、`timers.c`、heap 都沒有程式差異 | [4] |
| CMSIS Device F1 | **v4.3.5**（`8a76309ed125`） | 最新 tag | [2] |
| CMSIS Core | **v5.6.0_cm3**（`f37cfcee997e`） | ST 發佈的 Cortex-M3 版本。ST 的對照表只列到 device v4.3.3 配 v5.4.0，這個組合由我們自己驗 | [5] |
| 編譯器 | **xPack GNU Arm Embedded GCC 15.2.1-1.1** | 2026-03 發佈。Arm 官方已出到 16.2.rel1，下載點搬到 gitlab.arm.com | [6][7] |
| 燒錄與除錯 | **xPack OpenOCD 0.12.0-7.1** | 上游最後一個正式版仍是 2023-01 的 0.12.0 | [8] |
| 模擬器 | **Renode 1.17.1** | 2026-11-23 發佈，內建 `stm32f103.repl` | [9] |
| 單元測試 | **Unity v2.7.0** | 2026-07 發佈 | [10] |
| 建置 | CMake 3.22 以上、Ninja | CMake 最新 4.5.2；核心自帶的 CMake 範例要求 3.15 以上 | [4][11] |

釘住的元件都是正式版，沒有 beta。

### 2.3 已經在雲端試過的事

這三項是 2026-12-30 在一台 Ubuntu 24.04 雲端機器上做的，**不是你的電腦，也沒有碰到板子**：

- 核心 V11.3.4 用 `GCC_POSIX` port 編得過，也跑得起來：兩個 task 加一個 queue，每 100 ms 收到一筆，順序正確。
- 核心 V11.3.4、CMSIS Device v4.3.5、CMSIS Core v5.6.0_cm3 用 clang 18 對 `cortex-m3` 編譯，零警告。**只編譯，沒有連結，也沒有執行**，編譯器也不是上表的 GCC。
- 同一次編譯量到：一個 task 的 TCB 佔 80 bytes，一個 queue 的控制結構佔 72 bytes（不含資料區）。

Renode 還沒有實際跑過，見第 3 節缺口 G6。

### 2.4 待盤點（step-1 的第一件事，要在你的電腦和桌上做）

| 要查什麼 | 怎麼查 | 影響什麼 |
|---|---|---|
| 作業系統與版本 | Windows：`winver`；Linux：`cat /etc/os-release` | setup 腳本怎麼寫。Windows 上跑 Renode 的 Robot 測試需要 Cygwin [9]，用 WSL2 可能比較省事，step-1 實測後定案 |
| 已裝的工具 | `arm-none-eabi-gcc --version`、`cmake --version`、`ninja --version`、`openocd --version`、`python3 --version`、`git --version` | 沿用還是另外安裝 |
| 除錯器 | 是否有 ST-Link，正版或相容品；Linux 用 `lsusb`，Windows 看裝置管理員 | 沒有就不能單步除錯，Step 2 會卡住 |
| USB 轉 UART | 有沒有 **3.3 V** 的轉接板 | 驗收腳本靠 UART 收資料。沒有時的退路見第 7 節 |
| 板子與晶片 | 拍板子正反面，抄下晶片印字、石英振盪器頻率 | 相容晶片與時脈設定（缺口 G3） |
| 零件 | 按鍵 1、LED 1、約 330 Ω 電阻 1、杜邦線數條 | Step 2 起需要 |
| 量測儀器 | 有沒有邏輯分析儀或示波器 | 沒有也能做，改用板上計時器量（4.4 節） |
| ESP32 型號 | 看模組金屬蓋上的印字 | Step 14 要不要做 |

## 3. 審查結果

目前 repo 是空的，所以審查對象是先前討論過的學習建議，以及要拿來用的上游檔案。

**同意**

- 先 STM32F103、後 ESP32。ESP-IDF v6.1.1 內建的核心是 Espressif 改過的 V10.5.1 [12]，先學它會把上游行為和廠商改動混在一起。
- 第一個練習做「兩個不同頻率的 LED，加一個傳按鍵事件的 queue」。這就是 Step 4 和 Step 5。

**不同意**

- 「用 STM32CubeIDE 勾選 CMSIS-RTOS 就能開始」。STM32CubeF1 v1.8.7 附的核心仍是 V10.3.1，ST 在 2026-10-20 回覆目前沒有升級計畫 [13]。改用上游核心，理由見決策 D1。

**缺口**（每一項都已排進 step）

| 編號 | 缺口 | 不處理會怎樣 | 排在 |
|---|---|---|---|
| G1 | 官方範例連結腳本 `STM32F103XB_FLASH.ld` 寫 128 KB flash，而 C8 是 64 KB；`_estack` 是 `0x20004FFF`，沒有對齊 [2] | 程式超過 64 KB 時連結器不會擋；stack 起點不符合 8-byte 對齊 | Step 1 |
| G2 | CMSIS 的 `SystemInit()` 預設不設 `VTOR` [2]，而 V11 啟動排程器時會讀 `VTOR` 檢查 SVC 和 PendSV 有沒有接對 [4] | 模擬器與實機可能一邊過、一邊停在 assert | Step 1、3 |
| G3 | 相容晶片的 SWD IDCODE 可能是 `0x2ba01477`，OpenOCD 預期 `0x1ba01477` [14] | 燒錄被拒絕，容易誤判成接線問題 | Step 2 |
| G4 | 核心的範本設定檔把 `configMAX_SYSCALL_INTERRUPT_PRIORITY` 設為 0，Cortex-M3 port 會直接 assert；這個值還要先左移 4 位元 [4] | 停在啟動，或是 ISR 偶發破壞核心資料 | Step 3、5 |
| G5 | `xTaskCreate` 的 stack 大小在這裡的單位是 word（4 bytes），在 ESP-IDF 是 byte [4][12] | 20 KB SRAM 很快用完，或搬到 ESP32 時 stack 只剩四分之一 | Step 3、14 |
| G6 | Renode 的 F103 模型和實機有落差：SRAM 設成 256 MB、一般計時器頻率寫 10 MHz、沒有 ADC、DWT 和獨立看門狗，RCC 只有一個假的暫存器值；它自己的 F103 按鍵測試也標成 `skipped` [9] | 記憶體爆掉測不出來；等 PLL 就緒的迴圈可能永遠出不來 | Step 1 |
| G7 | 板上沒有使用者按鍵，PC13 的 LED 又是低電位點亮 | 測試把亮滅判反；手按按鍵無法重複 | Step 2 |
| G8 | GCC 15 預設的 C 標準改成 C23 | 同一份程式換編譯器後警告或行為不同 | Step 1：明寫 `-std=c11` |

## 4. 工作流程規則（每個 Step 都適用）

執行者只需要讀這份 ROADMAP 和 `step-execution`。和 `CLAUDE.md` 衝突時以 `CLAUDE.md` 為準。

### 4.1 分支、PR 與完成定義

- 一個 step＝一個 branch `step-N`＝一個 PR，標題 `step-N: <一句話目標>`。
- **完成定義**：驗收證據貼在 PR 描述；`docs/baseline.md` 追加本 step 的數字與踩坑；本檔的 checklist 打勾；README 進度照實寫。
- 範圍外的問題只記錄，排進後面的 step，不順手修。
- 驗收標 **[PC]** 的，在電腦或 CI 上就能重跑；標 **[板]** 的，要人在板子旁邊。
- 有 [板] 驗收的 PR，沒有實機證據就不合併。review 之後的修正若動到韌體，先請使用者重跑 [板] 驗收再合併。
- 教學頁由 `step-execution` 第 6 步處理，從 Step 2 起存成 `docs/stepNN.html`。本檔不規劃教學內容。

### 4.2 測試先行

- 規格已經寫死的（事件格式、命令介面、本檔的驗收數字）一律先寫測試，而且要看它紅過一次。
- 門檻要實測才知道的，先把性質寫成測試，常數留空讓它紅，量完再填。本檔標「實測後回填」的都屬於這一類。
- 純邏輯（去彈跳、命令解析、濾波）和硬體存取分開寫，前者用 Unity 在 PC 上測。

### 4.3 腳本入庫，而且會自己結束

- 測試編排放 `scripts/`，後續 step 只加不換。踩到的坑修進腳本本體，不只寫在文件裡。
- 每支腳本都有 timeout 和 `trap` 清理；背景程序用 `setsid` 起跑、對整個 process group 送訊號；結束前用 `pgrep` 確認 Renode 和 OpenOCD 沒有殘留，才准 `exit 0`。
- setup 腳本要能重複執行，出錯就停（`set -euo pipefail`），第三方原始碼釘死 commit，不放進 repo。

### 4.4 量下游的輸出端

- 「韌體自己說它有做」不算證據。事件以 **PC 端腳本收到並解析成功**為準，LED 以**腳位實際的波形**為準。
- UART 固定用 USART1（PA9／PA10）、115200 8N1。每一行都帶遞增序號與 tick，格式定在 `docs/protocol.md`，由 Step 1 建立。
- 沒有邏輯分析儀時，用板上計時器量，全程不經過被測的 task：

| 腳位 | 用途 | 量測方式 |
|---|---|---|
| PA0 | 按鍵輸入（EXTI0），同時是 TIM2_CH1 | 擷取按鍵邊緣的時間 |
| PA6 | TIM3_CH1 產生測試脈波 | 用杜邦線接到 PA0，代替手按 |
| PB0 | 外接 LED，也是反應輸出 | 用杜邦線接到 PA1 |
| PA1 | TIM2_CH2 | 擷取反應邊緣；和 PA0 的差就是反應時間 |
| PC13 | 板上 LED | 目視確認 |

腳位是規劃值，Step 2 對照實際的板子後定案。自動測試時按鍵要拆下，避免和 PA6 互相驅動。

### 4.5 基線對照與容差

- `docs/baseline.md` 只能追加，不回頭改舊數字。踩坑要寫「原本以為什麼」。
- 每筆基線都寫明：韌體 commit、跑在 Renode 還是實機、樣本數、最小／中位／最大值。
- Renode 只拿來驗**順序與邏輯**，不拿來驗時間。時間一律以實機為準，兩邊的數字不互相比較。
- 起始容差：LED 週期 ±1%，事件數與序號 0 容差，反應時間與 stack 餘裕實測後回填。

### 4.6 Review 發現項分流

PR 開出後，由同一個 session 跑一次 `/code-review medium`，每一條都回頭讀 code 判斷：

- 本 step 範圍內的缺陷：當場修、重驗。
- 會改變行為或超出範圍的：排進後面的 step，並更新本檔。
- 不採納的：寫出哪一行、為什麼不會發生。

結果逐條寫進 PR 描述的「自審結果」。

## 5. Step 總覽

「天」指一個約 3 小時的學習時段。預估已乘上 1.5～2，因為環境、板子與除錯器都還沒盤點，Renode 也還沒實測。

| Step | 內容 | 在哪做 | 預估 | 前置 |
|---|---|---|---|---|
| 1 | 骨架、工具鏈、裸機基線（模擬） | PC | 3～4 天 | 無 |
| 2 | 上板：燒錄、UART、實機基線 | 板 | 2～3 天 | 1、硬體到齊 |
| 3 | 放進 FreeRTOS 核心，跑一個心跳 task | PC | 2 天 | 1 |
| 4 | 兩個 task、兩個 LED | PC | 1～2 天 | 3 |
| 5 | 按鍵事件：EXTI → queue → task **（兩線匯流、整合風險最高）** | PC＋板 | 3～4 天 | 2、4 |
| 6 | 讓故障看得見 | PC＋板 | 2～3 天 | 5 |
| 7 | 重現並修好優先權反轉 | PC＋板 | 2 天 | 6 |
| 8 | 用 task notification 換掉 queue，量差多少 | PC＋板 | 1～2 天 | 6 |
| 9 | UART 命令列：DMA ＋ stream buffer | PC＋板 | 3～4 天 | 6 |
| 10 | 溫度取樣管線：ADC ＋ DMA | 板 | 2～3 天 | 9 |
| 11 | 記憶體定案：改成靜態配置 | PC＋板 | 2 天 | 7、8、10 |
| 12 | 看門狗與 8 小時終驗 | 板 | 2～3 天＋長跑 | 11 |
| 13 | 選做：tickless 省電 | 板 | 2 天 | 12 |
| 14 | 選做：搬到 ESP32 | ESP32 | 3～4 天 | 6 |

```text
線 A（只要電腦）：1 ─► 3 ─► 4 ─┐
線 B（要板子）  ：1 ─► 2 ──────┴─► 5 ─► 6 ─┬─► 7 ──────────┐
                                           ├─► 8 ──────────┼─► 11 ─► 12 ─► 13（選做）
                                           ├─► 9 ─► 10 ────┘
                                           └─► 14（選做）
```

硬體還沒到齊時，可以先走線 A。兩條線在 Step 5 匯流。

## 6. 各 Step 詳述

### Step 1：骨架、工具鏈、裸機基線（模擬）

**目標**：一台新電腦照著 repo 就能編出韌體，並在 Renode 上自動跑完裸機基線。這一步不放 FreeRTOS。

- [ ] 完成 2.4 節的盤點，把結果填回本檔
- [ ] 骨架：README、LICENSE、`.gitignore`、`CLAUDE.md`（build／test 指令、PR 流程）、`docs/baseline.md`、`docs/protocol.md`
- [ ] `scripts/setup.sh`：安裝 2.2 節釘住的版本，核對 checksum，抓第三方原始碼到固定 commit
- [ ] CMake 專案，明寫 `-std=c11 -Wall -Wextra -Werror`（G8）
- [ ] 自己寫連結腳本：64 KB flash、20 KB SRAM、`_estack = 0x20005000`（G1）；啟動時明確設定 `VTOR`（G2）
- [ ] 裸機韌體：主迴圈輪流閃兩個 LED（半週期 200 ms 與 700 ms）、輪詢按鍵、送 UART 事件，並刻意放一段 50 ms 的阻塞工作
- [ ] Renode 平台檔：以內建 F103 模型為底，把記憶體改成 64 KB／20 KB，補上時脈就緒的回應、按鍵與 LED（G6）
- [ ] `scripts/sim_test.sh` 與 `scripts/check_log.py`

**驗收**

- [PC] 刪掉工具與 build 目錄後，照 README 能重建成功；`setup.sh` 連跑兩次，第二次不重做也不報錯。
- [PC] 故意把韌體撐到超過 64 KB，連結必須失敗。
- [PC] `sim_test.sh` 在 Renode 按 20 次按鍵，由 `check_log.py` 從 UART 輸出判定收到幾次。裸機漏接是**已知缺陷**，照實記成基線，不修。
- [PC] 腳本正常結束、逾時、被中斷三種情況之後，都沒有殘留程序。

**風險**：Renode 是本專案唯一還沒實測的關鍵工具，所以放第一步。退路與觸發條件見第 7 節。

### Step 2：上板與實機基線

**目標**：同一份裸機韌體在真的板子上跑，量出之後每一步都要對照的數字。

- [ ] 接線、OpenOCD 設定；讀出 IDCODE、flash 大小，與晶片印字一起記錄（G3）
- [ ] `scripts/flash.sh`、`scripts/hil_test.sh`（燒錄 → 收 UART → 判定 → 自己結束）
- [ ] 建立 4.4 節的量測接線，確認 LED 極性（G7）
- [ ] 確認石英振盪器頻率與 72 MHz 設定一致
- [ ] 量裸機基線：LED 週期、按鍵反應時間、按鍵遺失率

**驗收**

- [板] `hil_test.sh` 連跑 3 次都能自己結束，並解析到 UART 事件。
- [板] 連續 10 分鐘，韌體 tick 與 PC 時鐘的偏差小於 0.1%。偏差很大代表時脈設定錯誤。
- [板] 由 TIM3 送 200 個脈波，記下反應時間的最小／中位／最大值與遺失數，寫進 `docs/baseline.md`。
- 燒錄若需要改 IDCODE，要寫進設定檔與 README，不能只靠手動參數。

### Step 3：放進 FreeRTOS 核心

**目標**：上游核心在本專案的啟動程式與設定下正常排程一個 task。

- [ ] 用核心自帶的 CMake，port 選 `GCC_ARM_CM3`，heap 選 `heap_4`
- [ ] 從核心的範本寫 `FreeRTOSConfig.h`：72 MHz、tick 1 kHz、`configMAX_SYSCALL_INTERRUPT_PRIORITY` 設 `5 << 4`（G4）、`configCHECK_FOR_STACK_OVERFLOW` 設 2
- [ ] 接上 SVC、PendSV、SysTick 三個 handler，保留 `configCHECK_HANDLER_INSTALLATION`（G2）
- [ ] `configASSERT` 要印出檔名與行號再停住
- [ ] 加一條檢查：stack 大小一律用以 byte 換算的巨集填寫，避免單位搞混（G5）
- [ ] 心跳 task：每 500 ms 送一筆事件

**驗收**

- [PC] Renode 跑 60 秒模擬時間，`check_log.py` 收到 120 ±1 筆心跳，序號連續。
- [PC] 三個負向測試都要停在 assert 並印出位置：優先權設 0、PendSV 沒接、`VTOR` 指錯。
- [PC] CI 或腳本印出 flash 與 SRAM 用量，超過 64 KB／20 KB 就失敗；數字寫進基線。
- 板上驗收延到 Step 5 開工時補跑，因為這一步可以先在沒有板子時完成。

### Step 4：兩個 task、兩個 LED

**目標**：把裸機主迴圈拆成獨立的 task，彼此的時間互不影響。

- [ ] 兩個 LED task，用 `xTaskDelayUntil` 維持固定週期，半週期沿用 200 ms 與 700 ms
- [ ] 把 Step 1 那段 50 ms 的阻塞工作放進另一個低優先權 task
- [ ] 對照組：同一個 LED 改用 `vTaskDelay`，量週期漂移
- [ ] 對照組：把阻塞工作的優先權調到最高，量 LED 受到的影響

**驗收**

- [PC] Renode 直接看 LED 腳位：兩個 LED 的切換次數符合週期，且阻塞工作開或關，次數都不變。
- [PC] 兩個對照組的差異都要出現在紀錄裡，並能說明每一項差異來自哪個改動。
- [板]（於 Step 5 補跑）TIM2 擷取 PB0，連續 500 個半週期都在 200 ms ±1% 內。

### Step 5：按鍵事件走 EXTI → queue → task

**目標**：完成第一個完整練習。按鍵由中斷接住，經 queue 交給 task，不再漏接。**這是整合風險最高的一步**：中斷優先權、核心 API 與實機第一次碰在一起。

- [ ] 先在板上補跑 Step 3、4 的 [板] 驗收，過了才開始寫新功能
- [ ] EXTI0 ISR 只做一件事：用 `xQueueSendFromISR` 送出事件，並在需要時 `portYIELD_FROM_ISR`
- [ ] EXTI0 的優先權數值必須大於或等於 5（G4）
- [ ] 去彈跳寫成純邏輯，用 software timer 驅動，先有 Unity 測試
- [ ] 處理 task：每次有效按鍵就切換 LED 頻率，並送 UART 事件
- [ ] queue 滿的時候要計數並回報，不能默默丟掉

**驗收**

- [PC] 去彈跳的單元測試涵蓋：正常按、抖動、長按、放開時抖動。
- [PC] Renode 按 100 次，PC 端收到 100 筆，序號連續。
- [板] TIM3 送 1,000 個有效脈波，PC 端收到 1,000 筆，遺失 0；與 Step 2 的裸機遺失率並列。
- [板] 量「按鍵邊緣到事件進入處理 task」的時間（不含去彈跳），最大值要小於 Step 2 裸機的最大值；門檻實測後回填。
- [PC] 負向測試：把 EXTI0 優先權改成 4，核心的 assert 必須抓到。

### Step 6：讓故障看得見

**目標**：stack 溢位、記憶體不足、非法存取發生時，PC 端都能收到原因，而不是只看到當機。

- [ ] stack 溢位 hook、malloc 失敗 hook、HardFault handler（印出 PC、LR、故障狀態暫存器）
- [ ] 故障輸出用輪詢方式直接寫 UART，不依賴核心
- [ ] 狀態回報：每個 task 的 stack 餘裕、CPU 使用率、heap 歷史最低剩餘
- [ ] 每種故障一個測試用的觸發命令，正式版編譯時關掉

**驗收**

- [PC][板] 逐一觸發溢位、malloc 失敗、讀取非法位址、assert，`check_log.py` 四次都辨識出正確的種類與 task 名稱。
- [板] 連跑 10 分鐘，狀態回報的 CPU 使用率總和為 100% ±1%。
- [板] 加入回報功能後，重跑 Step 5 的反應時間，差異要能歸因。

### Step 7：重現並修好優先權反轉

**目標**：先把問題做出來並量到，再用 mutex 修好。

- [ ] 三個優先權的 task 共用一個資源，先用 binary semaphore 保護
- [ ] 量高優先權 task 的等待時間，隨著中優先權 task 的工作量增加
- [ ] 換成 mutex，其他都不動，重量一次
- [ ] UART 輸出改由單一 task 負責，避免各 task 搶同一個 UART

**驗收**

- [PC] 事件順序：semaphore 版本出現「中優先權先於高優先權完成」，mutex 版本不出現。
- [板] 中優先權工作量加到 4 倍時，semaphore 版本的等待時間跟著增加，mutex 版本維持在臨界區長度的固定範圍內；門檻實測後回填。

### Step 8：用 task notification 換掉 queue

**目標**：用數字判斷什麼時候不需要 queue。

- [ ] 按鍵路徑做成可切換：queue 版與 notification 版
- [ ] 量兩個版本的反應時間與 SRAM 用量
- [ ] 做出 notification 不適用的情況：處理太慢、連續多筆事件時，內容被覆蓋
- [ ] 把最後採用哪一種寫進決策記錄

**驗收**

- [板] 兩個版本各送 1,000 個脈波，表格列出反應時間的最小／中位／最大值與 SRAM 差異。
- [PC] 連續多筆的測試：queue 版內容完整，notification 版如預期遺失內容，兩者都由 PC 端判定。
- [PC] Step 5 的驗收用最後採用的版本重跑，仍然全過。

### Step 9：UART 命令列

**目標**：PC 送命令給板子，高速連續輸入也不掉字。

- [ ] 接收：DMA 循環緩衝加 UART idle 中斷，經 stream buffer 交給命令 task
- [ ] 命令：`help`、`stat`、`led <ms>`、`fault <種類>`；回應格式寫進 `docs/protocol.md`
- [ ] 解析器是純邏輯，先寫單元測試，包含過長、不完整與亂碼輸入
- [ ] 溢位要計數並回報

**驗收**

- [PC] 解析器單元測試全過，亂數輸入 10 萬筆不當機、不越界。
- [板] PC 以 115200 連續送 10,000 條命令，收到 10,000 個回應，內容逐筆相符。
- [板] 送命令的同時注入按鍵，Step 5 的遺失數仍是 0，反應時間在容差內。
- [PC] Renode 的 F103 用的是 G0 系列的 DMA 模型 [9]。若 idle 中斷或 DMA 行為不符，記錄下來並改以 [板] 驗收為準，不為了模擬器改韌體。

### Step 10：溫度取樣管線

**目標**：週期性資料從硬體一路流到 PC，中間不掉樣本。只用晶片內部的溫度感測器，不需要外接零件。

- [ ] 計時器觸發 ADC，DMA 雙半區緩衝，ISR 只通知濾波 task
- [ ] 濾波是純邏輯，先寫單元測試
- [ ] 每批樣本帶序號，漏批要能被發現
- [ ] 用 `led`、`stat` 命令同時施加負載

**驗收**

- [PC] 濾波單元測試與 Python 算出的參考值相符。
- [板] 1 kHz 取樣連跑 10 分鐘，PC 端收到的批次序號連續，總樣本數與 PC 時鐘換算的差距小於 0.1%。
- [板] 用手指輕觸晶片加溫，紀錄看得到溫度上升再回落。內部感測器只看**相對變化**，不當成準確溫度。
- Renode 的 F103 沒有 ADC [9]，這一步的硬體路徑不做模擬驗收。

### Step 11：記憶體定案

**目標**：依照實測值決定每個 task 的 stack，長時間執行不再動態配置。

- [ ] 用前面各 step 的最大負載跑一輪，收集每個 task 的 stack 最低餘裕
- [ ] task、queue、timer 改成靜態配置，關掉 `configSUPPORT_DYNAMIC_ALLOCATION`
- [ ] 每個 task 的 stack 設成「實測最大用量 × 1.5」，並寫明量測條件
- [ ] SRAM 用量表：每個物件用多少，合計對照 map 檔

**驗收**

- [PC] 最終 ELF 裡沒有 `pvPortMalloc` 與 `malloc`，由腳本檢查 symbol。
- [PC] 用量表合計與 map 檔相符，SRAM 至少保留 2 KB。
- [板] Step 5、9、10 的驗收全部重跑，數字在容差內。

### Step 12：看門狗與終驗

**目標**：任何一個 task 卡住都能被發現並復原，然後完成第 1 節的 8 小時終驗。

- [ ] 每個 task 定期報到，監看 task 確認全部到齊才餵獨立看門狗
- [ ] 重啟後回報原因，以及上一次是哪個 task 沒報到
- [ ] `scripts/soak_test.sh`：同時注入按鍵、命令與取樣，每 10 分鐘輸出一次摘要
- [ ] README 更新成最終狀態

**驗收**

- [板] 用命令讓每個 task 逐一卡死，每次都會重啟，而且 PC 端收到的 task 名稱正確。
- [板] 只卡住低優先權 task 時也要重啟，證明餵狗不是由計時器中斷代勞。
- [板] 8 小時終驗通過：至少 10,000 個事件、遺失 0、序號連續、非預期重啟 0、stack 餘裕符合 Step 11 的設定。

### Step 13（選做）：tickless 省電

**目標**：閒置時讓 CPU 睡著，而且時間仍然準確。

- [ ] 開啟 `configUSE_TICKLESS_IDLE`，量睡眠比例
- [ ] 比較開啟前後的 tick 偏差與按鍵反應時間

**驗收**

- [板] 閒置 30 分鐘，tick 與 PC 時鐘的偏差不比關閉時多 0.1 個百分點以上。
- [板] Step 5 的按鍵驗收仍然遺失 0。
- 耗電要有電流表才量得到；沒有就只報睡眠比例，不宣稱省了多少電。

### Step 14（選做）：搬到 ESP32

**目標**：同一套應用邏輯在 ESP-IDF 上跑，找出單核心時看不出來的問題。

- [ ] 確認 ESP32 型號。單核心型號沒有這一步想看的雙核行為，先問使用者要不要做
- [ ] 重新查證 ESP-IDF 版本。2026-12 時點最新正式版是 v6.1.1，內建核心為 V10.5.1 的 Espressif 改版 [12]
- [ ] 共用純邏輯模組，只重寫硬體層；stack 大小改用 byte（G5）
- [ ] 做一個只靠「關中斷」保護的共享計數器，在雙核上重現錯誤，再改用 spinlock 版的 critical section

**驗收**

- [ESP32] 兩個核心各加 100 萬次，錯誤版本的總數少於 200 萬，正確版本剛好 200 萬。
- [ESP32] 按鍵到 UART 的鏈路用同一支 `check_log.py` 判定，遺失 0。

## 7. 決策記錄與後備方案

### 決策

- **D1 用上游核心，不用 CubeMX 的 CMSIS-RTOS。** ST 給 F1 的核心停在 V10.3.1 而且目前不升級 [13]。直接用上游核心，學到的 API、設定與除錯訊息和現行文件一致。代價是 handler、連結腳本與 CMake 要自己接，而這正是要學的部分。日後若改用 CubeMX，task 與 queue 的程式可以沿用，要重做的是啟動、建置與 HAL 初始化。
- **D2 用 CMSIS 暫存器定義加自己寫的小驅動，不用 HAL。** 需要的周邊只有 GPIO、EXTI、USART、DMA、TIM、ADC、IWDG。另外，HAL 預設用 SysTick 計時，會和核心搶同一個計時器。代價是周邊要對照參考手冊寫。
- **D3 用 CMake 加命令列工具，不綁 IDE。** 驗收腳本和 CI 要能無人執行。STM32CubeIDE 自 2.0.0 起也不再內建 CubeMX [15]，原本「在一個 IDE 裡勾選就好」的優勢變小了。想用 IDE 除錯仍然可以開同一個 ELF。
- **D4 編譯器用 xPack 15.2.1，不追 16.2.rel1。** xPack 的 GCC 和 OpenOCD 有同一套安裝方式，版本能釘死。16.2.rel1 太新，這個專案也用不到它的新功能。
- **D5 核心用 V11.3.4，不用 LTS。** LTS 202604.01 收的是 V11.3.1 [16]，適合要維護多年的產品。這裡是學習用途，選最新的正式版。V11.3.4 在本文查證當天才發佈，但和 V11.3.3 的差異不在 Cortex-M3。

### 後備方案

| 風險 | 觸發條件 | 退路 | 代價 |
|---|---|---|---|
| Renode 的 F103 模型不堪用 | Step 1 花了 2 天仍跑不完裸機測試 | 核心邏輯改在 QEMU `mps2-an385`（Cortex-M3，FreeRTOS 有官方範例 [17]）測，周邊只做 [板] 驗收 | 多維護一份硬體層，約 1～2 天 |
| 核心 V11.3.4 有問題 | 同一個測試在 V11.3.4 失敗、V11.3.1 通過 | 退回 LTS 202604.01 的 V11.3.1 | 改一個 commit，重跑測試 |
| 編譯器有問題 | 最小重現在 xPack 14.2.1-1.1 正常 | 退回 14.2.1-1.1 | 改一個版本號，重量基線 |
| 相容晶片行為不同 | 同一韌體在 Renode 通過、實機周邊異常，且印字或 IDCODE 不符 | 換一塊確認來源的板子 | 買板子的時間與費用 |
| 沒有 USB 轉 UART | 盤點時確認沒有 | 先用 OpenOCD 的 RTT 收紀錄，做到 Step 8；Step 9 之前要補上轉接板 | `check_log.py` 多一個輸入來源 |

## 8. 里程碑

| 里程碑 | 完成的 Step | 代表什麼 |
|---|---|---|
| M0 環境可信 | 1、2 | 新電腦能重建，實機有基線可以對照 |
| M1 第一個完整練習 | 3、4、5 | 兩個 LED 加按鍵 queue，實機 1,000 次不漏 |
| M2 會除錯、會選工具 | 6、7、8 | 故障有原因，同步機制的選擇有數字支持 |
| M3 完整系統 | 9、10、11、12 | 8 小時終驗通過 |
| M4 延伸（選做） | 13、14 | 省電與雙核心 |

## 9. 查證來源

全部於 2026-12-30 查閱。標「快照」的是搜尋服務保存的副本，括號內是副本日期。

1. [ST：STM32F103C8 產品頁](https://www.st.com/en/microcontrollers-microprocessors/stm32f103c8.html)（快照 2026-12-29）
2. [STMicroelectronics/cmsis-device-f1 v4.3.5](https://github.com/STMicroelectronics/cmsis-device-f1/tree/v4.3.5)：`stm32f103xb.h`、`STM32F103XB_FLASH.ld`、`system_stm32f1xx.c`
3. [STM32-base：Blue Pill](https://stm32-base.org/boards/STM32F103C8T6-Blue-Pill)（快照 2026-12-29）
4. [FreeRTOS/FreeRTOS-Kernel V11.3.4](https://github.com/FreeRTOS/FreeRTOS-Kernel/tree/V11.3.4)：`History.txt`、`portable/GCC/ARM_CM3/port.c`、`examples/`，並與 V11.3.3 比對
5. [STMicroelectronics/cmsis-core v5.6.0_cm3](https://github.com/STMicroelectronics/cmsis-core/tree/v5.6.0_cm3)；對照表在 [2] 的 README
6. [xPack GNU Arm Embedded GCC v15.2.1-1.1 發佈公告](https://xpack-dev-tools.github.io/arm-none-eabi-gcc-xpack/blog/2026/03/03/arm-none-eabi-gcc-v15-2-1-1-1-released/)（只看到搜尋結果的標題與日期），版本另以 repo 的 tag 核對
7. [Homebrew：gcc-arm-embedded 16.2.rel1](https://formulae.brew.sh/cask/gcc-arm-embedded)（快照 2026-12-29）；[Scoop PR #19869：下載點搬到 gitlab.arm.com](https://github.com/ScoopInstaller/Extras/pull/19869)。Arm 的 GitLab 頁面當天讀不到
8. [openocd-org/openocd v0.12.0](https://github.com/openocd-org/openocd/tree/v0.12.0)、[xpack-dev-tools/openocd-xpack](https://github.com/xpack-dev-tools/openocd-xpack)（以 tag 與 commit 日期核對）
9. [renode/renode v1.17.1](https://github.com/renode/renode/tree/v1.17.1)：`CHANGELOG.rst`、`README.md`、`platforms/cpus/stm32f103.repl`、`tests/platforms/STM32F103.robot`
10. [ThrowTheSwitch/Unity v2.7.0](https://github.com/ThrowTheSwitch/Unity/tree/v2.7.0)
11. [Kitware/CMake v4.5.2](https://github.com/Kitware/CMake/tree/v4.5.2)
12. [espressif/esp-idf v6.1.1](https://github.com/espressif/esp-idf/tree/v6.1.1)：`components/freertos/FreeRTOS-Kernel/include/freertos/task.h`；[ESP-IDF v6.1 FreeRTOS 說明](https://docs.espressif.com/projects/esp-idf/en/v6.1/api-reference/system/freertos.html)
13. [STMicroelectronics/STM32CubeF1 v1.8.7](https://github.com/STMicroelectronics/STM32CubeF1/tree/v1.8.7)（FreeRTOS submodule 指向 `v10.3.1_20230818`）；[ST 社群回覆](https://community.st.com/stm32-mcus-embedded-software-32/stm32cubemx-for-stm32f1-series-pulls-in-freertos-kernel-v10-3-1-together-with-cmsis-rtos-v1-wrapper-168228)（快照 2026-10-31）
14. [EEVblog：Blue Pill 相容晶片的 IDCODE](https://eevblog.com/forum/beginners/unexpected-idcode-flashing-bluepill-clone)（快照 2026-12-25，論壇討論，非官方文件）
15. [ST：STM32CubeIDE v2.2.0 發行說明 RN0114](https://www.st.com/resource/en/release_note/rn0114-stm32cubeide-release-v220-stmicroelectronics.pdf)
16. [FreeRTOS/FreeRTOS-LTS 202604.01-LTS](https://github.com/FreeRTOS/FreeRTOS-LTS/tree/202604.01-LTS)：`manifest.yml`
17. [FreeRTOS：MPS2 QEMU Demo（Cortex-M3）](https://avww.freertos.org/freertos-on-qemu-mps2-an385-model.html)（只看到搜尋結果），範例目錄以 [FreeRTOS/FreeRTOS](https://github.com/FreeRTOS/FreeRTOS/tree/main/FreeRTOS/Demo) 核對

未附來源、憑一般知識寫下，執行到該 step 時要再確認的：GCC 15 的預設 C 標準（G8）、HAL 使用 SysTick（D2）、OpenOCD 的 RTT 支援（第 7 節）。4.4 節的計時器腳位和 Renode 的 F103 模型一致，但還沒有對過資料手冊。
