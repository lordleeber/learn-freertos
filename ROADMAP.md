# learn-freertos ROADMAP

在 STM32F411CEU6（Black Pill）上從零學 FreeRTOS：先在 QEMU 裡把邏輯做對，再上板驗證。一個 step 就是一個 branch、一個 PR，每一步都留下可以重跑的驗收證據。

- 規劃方法：[`project-bootstrap`](https://github.com/poyilee1030/mySkills/blob/main/project-bootstrap/SKILL.md)。step-1 合併之後，每一步用 [`step-execution`](https://github.com/poyilee1030/mySkills/blob/main/step-execution/SKILL.md) 執行。
- 本文版本與相容性的查證日期：**2026-12-30**，來源編號 `[n]` 對應文末「查證來源」。
- **目前進度：Step 1、Step 3～8、Step 10a、Step 15a 在雲端的 QEMU 上通過。** Step 2 要用到板子，先跳過，還沒做。使用者的電腦還沒重建過，也沒有任何東西在板子上跑過。
- 2026-12-30 改版：主板由 STM32F103C8T6 換成 Black Pill，模擬器由 Renode 換成 QEMU，並多了一步「上板總驗」（Step 9），理由見第 7 節 D6～D8。
- 2026-12-30 再改：Step 10 與 15 各拆成「QEMU 部分」（10a、15a）與「上板部分」（10b、15b），QEMU 部分不必等板子就能合併，規則見 4.1 節與 D16。

## 1. 專案目標

一條可以驗收的最終鏈路：

```text
按鍵 ──► EXTI ISR ──► queue ──► 處理 task ──► LED 換頻率
                                    │
內部溫度 ─► ADC+DMA ─► 濾波 task ────┼──► UART 事件紀錄 ──► PC 端腳本判定
                                    │
PC 命令 ──► UART RX+DMA ─► 命令 task ┘        （看門狗監看每個 task）
```

**終驗（Step 13）**：在 Black Pill 上連續跑 8 小時、注入至少 10,000 個按鍵事件，由 **PC 端腳本**從 UART 收到的紀錄判定：
事件遺失 0、序號連續、非預期重啟 0、每個 task 的 stack 餘裕都在門檻以上。

不在範圍內：USB 功能、檔案系統、網路、自製電路板、產品化。

## 2. 基準表

### 2.1 硬體

| 角色 | 板子 | 已知 | 來源 |
|---|---|---|---|
| **主板** | STM32F411CEU6 Black Pill | Cortex-M4F、最高 100 MHz、512 KB flash、128 KB SRAM、3 組 USART、有獨立看門狗 | [1] |
| | 板上零件（以 WeAct V2.0 以後為準） | LED 在 PC13、低電位點亮；使用者按鍵 KEY 在 PA0、按下是低電位；石英 25 MHz；有 BOOT0 鍵，**沒有 ST-Link 也能用 USB 燒錄** | [3] |
| 模擬 | QEMU `olimex-stm32-h405` | 晶片是 STM32F405，不是 F411。差異見 2.3 節 | [9] |
| 最後移植 | ESP32-C3-DevKitM-1-N4X | 單核心 RISC-V、4 MB flash；RGB LED（SK68XXMINI-HS）在 GPIO8；BOOT 鍵在 GPIO9、低電位有效；板上有 USB 轉 UART（CP2102N），它的 DTR 可以把 GPIO9 拉低 | [14][19] |
| 備用 | STM32F103C8T6 | Cortex-M3、64 KB flash、20 KB SRAM；用來練習把同一套程式塞進小 RAM | [15] |
| 備用 | ESP32（型號未確認） | 只有雙核心型號才用得到 | 使用者提供 |

F411 的中斷優先權有 4 位元（`__NVIC_PRIO_BITS = 4`）[2]。

### 2.2 軟體（2026-12 時點）

| 元件 | 釘住的版本 | 查到的現況 | 來源 | 何時安裝 |
|---|---|---|---|---|
| 編譯器 | **xPack GNU Arm Embedded GCC 15.2.1-1.1** | 2026-03 發佈。Arm 官方已出到 16.2.rel1，下載點搬到 gitlab.arm.com | [6][7] | Step 1 |
| 模擬器 | **xPack QEMU Arm 9.2.4-1** | xPack 目前最新的一版。上游已到 11.2.0，但兩版對 F405 的支援清單相同 | [8][9] | Step 1 |
| CMSIS Device F4 | **v2.6.12**（`8c79dcf2f1d8`） | 最新 tag，也正是 STM32CubeF4 v1.29.0 收錄的那個 commit | [2][13] | Step 1 |
| CMSIS Core | **v5.6.0_cm4**（`be0e91fb4ba1`） | ST 發佈的 Cortex-M4 版本 | [5] | Step 1 |
| 單元測試 | **Unity v2.7.0**（`b6763fbd9ced`） | 2026-07 發佈 | [10] | Step 1 |
| 燒錄與除錯 | **xPack OpenOCD 0.12.0-7.1** | 上游最後一個正式版仍是 2023-01 的 0.12.0 | [11] | Step 2 |
| FreeRTOS Kernel | **V11.3.4**（`42f31723b1ba`） | 2026-12-30 發佈，與 V11.3.3 的差異在 `ARM_CR82` port，不在我們要用的 `ARM_CM4F` | [4] | Step 3 |
| ESP32-C3 的核心、編譯器、模擬器 | **ESP-IDF v6.1.1**（`051e4c4eb203`），內含 GCC 15.2.0 與 QEMU `esp_develop_9.2.2_20260417` | 2026-12-30 重新查過，仍是最新的正式版 | [12] | Step 15a |
| 建置 | CMake 3.22 以上、Ninja | 用系統套件即可 | [4] | 自行安裝 |

釘住的元件都是正式版，沒有 beta。

### 2.3 模擬器能證明什麼、不能證明什麼

QEMU 沒有 F411，也沒有 F103 [9]。我們用最接近的 `olimex-stm32-h405`。以下是讀 QEMU 9.2.4 原始碼的結果 [9]，標「試過」的另外在雲端跑過（2.4 節）。

| 項目 | QEMU `olimex-stm32-h405` | Black Pill | 對我們的意思 |
|---|---|---|---|
| CPU | Cortex-M4F（試過） | Cortex-M4F | 核心的排程、context switch、FPU 都是真的在跑同一種指令 |
| SRAM | 128 KB，超出就 HardFault（試過） | 128 KB | 記憶體配置可以共用一份連結腳本 |
| Flash | 1 MB | 512 KB | 上限由連結腳本擋 |
| 時脈 | 固定 168 MHz；PLL 就緒旗標永遠不會變成 1 | 最高 100 MHz，要自己設定 PLL | 等 PLL 的迴圈在 QEMU 會卡死，時脈程式只能在板上驗 |
| USART1、EXTI、SYSCFG、TIM2～5 | 位址與 F411 相同，有模型 | 有 | 這些驅動可以共用 |
| USART 接收 | 有「收到一個字」中斷；沒有 idle 中斷，也沒有傳輸時間 | 完整 | 送字在模擬裡是瞬間完成 |
| EXTI | PC 端可以從外部注入邊緣（試過），但**上升與下降都會觸發中斷** | 只有設定的邊緣會觸發 | ISR 一定要檢查 `EXTI->PR` |
| GPIO | **沒有模型**：寫入只留在紀錄檔（試過），讀取永遠是 0 | 完整 | LED 看暫存器寫入紀錄；按鍵準位要由測試端另外提供 |
| DMA、獨立看門狗、PWR、flash 控制器 | 沒有模型 | 完整 | 只能上板驗 |

所以本專案同一份原始碼會編出**兩個韌體**：`qemu` 給模擬器，`blackpill` 給板子。差異只准放在 `board/qemu/` 與 `board/blackpill/`（時脈設定與按鍵讀取），其他檔案完全共用。

**QEMU 通過，只代表共用的邏輯正確。** 它沒有執行過要燒進板子的那個檔案，也證明不了時脈、腳位、電氣特性和任何時間數字。

### 2.4 已經在雲端試過的事

2026-12-30 在一台 Ubuntu 24.04 雲端機器上做的，**不是你的電腦，也沒有碰到板子**。這些是丟棄式的小測試，不在 repo 裡：

- xPack 的 GCC 15.2.1-1.1 與 QEMU 9.2.4-1 都能從 GitHub 下載，checksum 相符，可以執行。
- 核心 V11.3.4 用 `ARM_CM4F` port 編譯、連結後，在 QEMU 上跑起來：週期 task 每 500 ms 醒一次，並正確使用 FPU。
- 從 PC 端注入按鍵邊緣，經過 EXTI 中斷、`xQueueSendFromISR`、queue，處理 task 都收得到。
- 用 QEMU 的指令計數模式（`-icount`）跑兩次，UART 輸出逐字相同，所以模擬結果可以重現。

### 2.5 待盤點（要在你的電腦和桌上做）

不擋 Step 1 的模擬部分，但 Step 2 開工前要補齊。

| 要查什麼 | 怎麼查 | 影響什麼 |
|---|---|---|
| 作業系統 | 已知是 Ubuntu 24.04 | `setup.sh` 就以它為準 |
| 已裝的工具 | `cmake --version`、`ninja --version`、`python3 --version`、`gcc --version`、`git --version` | README 的安裝指令 |
| 除錯器 | 是否有 ST-Link，正版或相容品；接上後看 `lsusb` | 沒有就改用 USB 燒錄，但不能在板上單步除錯 |
| USB 轉 UART | 有沒有 **3.3 V** 的轉接板 | 驗收腳本靠 UART 收資料。沒有時的退路見第 7 節 |
| Black Pill 版本 | 拍正反面，抄下板子版本與晶片印字；看背面有沒有加焊 SPI flash | 按鍵與 LED 腳位、PA6 能不能借來送測試脈波 |
| 零件 | LED 1、約 330 Ω 電阻 1、杜邦線數條 | Step 2 起需要 |
| 量測儀器 | 有沒有邏輯分析儀或示波器 | 沒有也能做，改用板上計時器量（4.4 節） |
| ESP32 型號 | 看模組金屬蓋上的印字 | Step 16 的雙核心練習能不能做 |

## 3. 審查結果

審查對象是上一版 ROADMAP（F103 加 Renode）、先前討論過的學習建議，以及要拿來用的上游檔案。

**同意**

- 先 STM32、後 ESP32。ESP-IDF v6.1.1 內建的核心是 Espressif 改過的 V10.5.1 [12]，先學它會把上游行為和廠商改動混在一起。
- 第一個練習做「兩個不同頻率的 LED，加一個傳按鍵事件的 queue」。這就是 Step 4 和 Step 5。
- 先在 QEMU 上做。Step 3～8 的核心觀念都能模擬，不必等硬體。

**不同意**

- 「用 STM32CubeIDE 勾選 CMSIS-RTOS 就能開始」。換到 F4 之後理由依然成立：STM32CubeF4 v1.29.0 收錄的核心仍是 V10.3.1 [13]。改用上游核心，理由見決策 D1。
- 「在 QEMU 跑過就等於在 Black Pill 跑過」。QEMU 模擬的是另一顆晶片，見 2.3 節。

**缺口**（每一項都已排進 step）

| 編號 | 缺口 | 不處理會怎樣 | 排在 |
|---|---|---|---|
| G1 | QEMU 的 flash 有 1 MB，F411 只有 512 KB [2][9] | 模擬跑得動、板子燒不進去 | Step 1：連結腳本以 F411 為準 |
| G2 | QEMU 的 PLL 就緒旗標不會變、GPIO 讀取永遠是 0 [9]；按鍵又是低電位有效 | 等時脈的迴圈卡死；按鍵被當成一直按著 | Step 1：時脈與按鍵分開實作 |
| G3 | QEMU 的 EXTI 不管設定哪一種邊緣，兩種都觸發中斷 [9] | 每次按鍵算成兩次，或把程式改成只適合模擬器 | Step 5：ISR 檢查 `EXTI->PR` |
| G4 | 核心的範本設定檔把 `configMAX_SYSCALL_INTERRUPT_PRIORITY` 設為 0，Cortex-M port 會直接 assert；這個值還要先左移 4 位元 [4] | 停在啟動，或是 ISR 偶發破壞核心資料 | Step 3、5 |
| G5 | `xTaskCreate` 的 stack 大小在這裡的單位是 word（4 bytes），在 ESP-IDF 是 byte [4][12] | 搬到 ESP32-C3 時 stack 只剩四分之一 | Step 3、15a |
| G6 | 兩個韌體不是同一個檔案，QEMU 又沒有傳輸時間 | 上板才發現時脈、UART 或搶時間的問題 | Step 2、9：同一支判定腳本重跑一遍 |
| G7 | PC13 的 LED 低電位點亮；PA0 的 KEY 焊在板上拆不掉 | 測試把亮滅判反；測試脈波和按鍵互相驅動 | Step 2：PA6 設成開汲極輸出 |
| G8 | GCC 15 預設的 C 標準是 C23（雲端實測 `__STDC_VERSION__` 為 `202311L`） | 同一份程式換編譯器後警告或行為不同 | Step 1：明寫 `-std=c11` |
| G9 | Cortex-M4F 有 FPU，用到 FPU 的 task 切換時要多存暫存器 | stack 估得太小 | Step 3、12 |

## 4. 工作流程規則（每個 Step 都適用）

執行者只需要讀這份 ROADMAP 和 `step-execution`。和 `CLAUDE.md` 衝突時以 `CLAUDE.md` 為準。

### 4.1 分支、PR 與完成定義

- 一個 step＝一個 branch `step-N`＝一個 PR，標題 `step-N: <一句話目標>`。
- **完成定義**：驗收證據貼在 PR 描述；`docs/baseline.md` 追加本 step 的數字與踩坑；本檔的 checklist 打勾；README 進度照實寫。
- 範圍外的問題只記錄，排進後面的 step，不順手修。
- 驗收分兩種：
  - **[PC]**：在電腦上用 QEMU 或單元測試就能重跑，不需要板子。
  - **[板]**：要人在 Black Pill 旁邊。
- Step 1、3～8 只有 [PC] 驗收，過了就能合併。它們的 [板] 驗收集中在 Step 9 一次補齊，**Step 9 通過以前，README 只能寫「在 QEMU 上通過」**。
- **Step 10 與 15 拆成兩個 PR**（D16）：編號帶 `a` 的是 QEMU 部分，只有 [PC] 驗收，自審修正後就能合併；帶 `b` 的是上板部分，收下全部 [板] 驗收。`a` 合併時，`b` 的每一項都要留在本檔、維持沒有打勾，README 也只能寫「在 QEMU 上通過」。branch 名稱是 `step-10a` 這種樣子。
- 有 [板] 驗收的 PR，沒有實機證據就不合併。review 之後的修正若動到韌體，先請使用者重跑 [板] 驗收再合併。
- 教學頁由 `step-execution` 第 6 步處理，從 Step 2 起存成 `docs/stepNN.html`。本檔不規劃教學內容。

### 4.2 測試先行

- 規格已經寫死的（事件格式、命令介面、本檔的驗收數字）一律先寫測試，而且要看它紅過一次。
- 門檻要實測才知道的，先把性質寫成測試，常數留空讓它紅，量完再填。本檔標「實測後回填」的都屬於這一類。
- 純邏輯（去彈跳、命令解析、濾波）和硬體存取分開寫，前者用 Unity 在 PC 上測。
- 兩個韌體每個 step 都要編過，不能只編 `qemu`。

### 4.3 腳本入庫，而且會自己結束

- 測試編排放 `scripts/`，後續 step 只加不換。踩到的坑修進腳本本體，不只寫在文件裡。
- 每支腳本都有 timeout 和 `trap` 清理；背景程序用 `setsid` 起跑、對整個 process group 送訊號；結束前用 `pgrep` 確認 QEMU 和 OpenOCD 沒有殘留，才准 `exit 0`。
- setup 腳本要能重複執行，出錯就停（`set -euo pipefail`），第三方原始碼釘死 commit，不放進 repo。

### 4.4 量下游的輸出端

- 「韌體自己說它有做」不算證據。事件以 **PC 端腳本收到並解析成功**為準；LED 在 QEMU 以**模擬器記下的暫存器寫入**為準，在板上以**腳位實際的波形**為準。
- 測試的輸入由 PC 端產生（按鍵時間表、外部注入的邊緣），不由韌體自己觸發自己。
- UART 固定用 USART1（PA9／PA10）、115200 8N1。每一行都帶遞增序號與 tick，格式定在 `docs/protocol.md`，由 Step 1 建立。
- 沒有邏輯分析儀時，用板上計時器量，全程不經過被測的 task：

| 腳位 | 用途 | 量測方式 |
|---|---|---|
| PA0 | 板上 KEY（EXTI0，要開內部上拉），同時是 TIM2_CH1 | 擷取按鍵邊緣的時間 |
| PA6 | TIM3_CH1 產生測試脈波，**設成開汲極** | 用杜邦線接到 PA0，代替手按；開汲極才不會和 KEY 互相驅動 |
| PB0 | 外接 LED，也是反應輸出 | 用杜邦線接到 PA1 |
| PA1 | TIM2_CH2 | 擷取反應邊緣；和 PA0 的差就是反應時間 |
| PC13 | 板上 LED | 目視確認 |

這些腳位的計時器功能已對過 ST 的腳位資料庫 [16]，實際接線在 Step 2 定案。

### 4.5 基線對照與容差

- `docs/baseline.md` 只能追加，不回頭改舊數字。踩坑要寫「原本以為什麼」。
- 每筆基線都寫明：韌體 commit、跑在 QEMU 還是實機、樣本數、最小／中位／最大值。
- **QEMU 只拿來驗順序與邏輯，不拿來驗時間。** 它的時間是「每個指令固定算幾奈秒」換算出來的，同一份韌體每次都一樣，但和真的晶片無關。時間一律以實機為準，兩邊的數字不互相比較。
- 起始容差：QEMU 重跑要逐字相同；實機 LED 週期 ±1%；事件數與序號 0 容差；反應時間與 stack 餘裕實測後回填。

### 4.6 Review 發現項分流

PR 開出後，由同一個 session 跑一次 `/code-review medium`，每一條都回頭讀 code 判斷：

- 本 step 範圍內的缺陷：當場修、重驗。
- 會改變行為或超出範圍的：排進後面的 step，並更新本檔。
- 不採納的：寫出哪一行、為什麼不會發生。

結果逐條寫進 PR 描述的「自審結果」。

## 5. Step 總覽

「天」指一個約 3 小時的學習時段。需要板子的 step 預估已乘上 1.5～2，因為硬體還沒盤點。

| Step | 內容 | 在哪做 | 預估 | 前置 |
|---|---|---|---|---|
| 1 | 骨架、工具鏈、裸機基線 | QEMU | 2～3 天 | 無 |
| 2 | 上板：燒錄、時脈、UART、實機基線 | 板 | 2～3 天 | 1、硬體到齊 |
| 3 | 放進 FreeRTOS 核心，跑一個心跳 task | QEMU | 1～2 天 | 1 |
| 4 | 兩個 task、兩個 LED | QEMU | 1～2 天 | 3 |
| 5 | 按鍵事件：EXTI → queue → task | QEMU | 2～3 天 | 4 |
| 6 | 讓故障看得見 | QEMU | 2 天 | 5 |
| 7 | 重現並修好優先權反轉 | QEMU | 1～2 天 | 6 |
| 8 | 用 task notification 換掉 queue | QEMU | 1～2 天 | 6 |
| 9 | 上板總驗：Step 3～8 在板子上重跑並量時間 **（兩線匯流、整合風險最高）** | 板 | 3～4 天 | 2、7、8 |
| 10a | UART 命令列：命令解析 ＋ stream buffer | QEMU | 2 天 | 8 |
| 10b | UART 命令列：DMA 接收、板子上的壓力測試 | 板 | 1～2 天 | 9、10a |
| 11 | 溫度取樣管線：ADC ＋ DMA | 板 | 2～3 天 | 10b |
| 12 | 記憶體定案：改成靜態配置 | QEMU＋板 | 2 天 | 11 |
| 13 | 看門狗與 8 小時終驗 | 板 | 2～3 天＋長跑 | 12 |
| 14 | 選做：tickless 省電 | 板 | 2 天 | 13 |
| 15a | 移植到 ESP32-C3：task、queue、UART | 樂鑫的 QEMU | 2～3 天 | 8、10a |
| 15b | 移植到 ESP32-C3：按鍵與 LED | ESP32-C3 | 1 天 | 15a |
| 16 | 選做：F103 小 RAM、ESP32 雙核心 | F103／ESP32 | 各 2～3 天 | 12／15b |

```text
只要電腦：1 ─► 3 ─► 4 ─► 5 ─► 6 ─┬─► 7 ─┬─► 10a ─► 15a
          │                      └─► 8 ─┘
          │
要板子　：└─► 2 ─► 9 ─► 10b ─► 11 ─► 12 ─► 13 ─► 14（選做）
                                     └─► 16a（選做，F103）
要 ESP32：15a ─► 15b ─► 16b（選做，雙核心）
```

9 還需要 7 和 8，10b 還需要 10a。硬體還沒到齊時，「只要電腦」那一排可以全部先做完。
**建議 Step 2 不要拖到最後**：越早知道板子、時脈和 UART 正常，Step 9 出問題時要找的範圍越小。

## 6. 各 Step 詳述

### Step 1：骨架、工具鏈、裸機基線（QEMU）

**目標**：一台新的 Ubuntu 24.04 照著 repo 就能編出兩個韌體，並在 QEMU 上自動跑完裸機基線。這一步不放 FreeRTOS。

- [x] 骨架：README、LICENSE、`.gitignore`、`CLAUDE.md`（build／test 指令、PR 流程）、`docs/baseline.md`、`docs/protocol.md`
- [x] `scripts/setup.sh`：安裝 2.2 節標「Step 1」的版本，核對 checksum，抓第三方原始碼到固定 commit
- [x] CMake 專案，明寫 `-std=c11 -Wall -Wextra -Werror`（G8），一次編出 `qemu` 與 `blackpill`
- [x] 自己寫連結腳本：512 KB flash、128 KB SRAM，兩個韌體共用（G1）
- [x] 硬體層：時脈與按鍵分成 `board/qemu/`、`board/blackpill/` 兩份，其他共用（G2）。`blackpill` 先用開機預設的 16 MHz，PLL 留給 Step 2
- [x] 裸機韌體：主迴圈閃兩個 LED（半週期 200 ms 與 700 ms）、輪詢按鍵、送 UART 事件，並刻意放一段 50 ms 的阻塞工作
- [x] `scripts/sim_test.sh` 與 `scripts/check_log.py`
- [ ] 完成 2.5 節的盤點，把結果填回本檔（使用者）

**驗收**

- [PC] 刪掉工具與 build 目錄後，照 README 能重建成功；`setup.sh` 連跑兩次，第二次不重做也不報錯。
- [PC] 故意把韌體撐到超過 512 KB flash 或 128 KB SRAM，連結都必須失敗。
- [PC] `sim_test.sh` 依固定的時間表按 20 次按鍵，由 `check_log.py` 從 UART 輸出判定收到幾次。裸機漏接是**已知缺陷**，照實記成基線，不修；每一次漏接都要能用阻塞工作解釋。
- [PC] LED 事件要和 QEMU 記下的暫存器寫入一致。
- [PC] 同一個測試跑兩次，UART 輸出逐字相同。
- [PC] 腳本正常結束、逾時、被中斷三種情況之後，都沒有殘留程序。

**現況**：以上 [PC] 驗收在雲端的 Ubuntu 24.04 通過，數字在 [`docs/baseline.md`](docs/baseline.md)。使用者還要做兩件事：在自己的電腦照 README 重建一次、完成 2.5 節的盤點。

### Step 2：上板與實機基線

**目標**：同一份裸機程式在 Black Pill 上跑，量出之後每一步都要對照的數字。

- [ ] 燒錄：有 ST-Link 用 OpenOCD，沒有就按住 BOOT0 用 USB（`dfu-util`）[3]；記錄 IDCODE、flash 大小與晶片印字
- [ ] 時脈：25 MHz 石英經 PLL 到 100 MHz，APB1 除 2、flash 等待 3 個週期、電壓設 Scale 1（數值對照 ST 給 F411 的範例 [13]）；等待迴圈要有上限，失敗要看得出來
- [ ] `scripts/flash.sh`、`scripts/hil_test.sh`（燒錄 → 收 UART → 判定 → 自己結束）
- [ ] 建立 4.4 節的量測接線，確認 LED 極性（G7）
- [ ] 量裸機基線：LED 週期、按鍵反應時間、按鍵遺失率

**驗收**

- [板] `hil_test.sh` 連跑 3 次都能自己結束，並解析到 UART 事件。
- [板] 連續 10 分鐘，韌體 tick 與 PC 時鐘的偏差小於 0.1%。偏差很大代表石英頻率或 PLL 設定錯誤。
- [板] 由 TIM3 送 200 個脈波，記下反應時間的最小／中位／最大值與遺失數，寫進 `docs/baseline.md`。
- [PC] Step 1 的 QEMU 測試仍然通過。

### Step 3：放進 FreeRTOS 核心

**目標**：上游核心在本專案的啟動程式與設定下正常排程一個 task。

- [x] 用核心自帶的 CMake，port 選 `GCC_ARM_CM4F`，heap 選 `heap_4`
- [x] 從核心的範本寫 `FreeRTOSConfig.h`：時脈取自硬體層（QEMU 168 MHz；板子目前是 16 MHz，Step 2 設好 PLL 之後自動變成 100 MHz）、tick 1 kHz、`configMAX_SYSCALL_INTERRUPT_PRIORITY` 設 `5 << 4`（G4）、`configCHECK_FOR_STACK_OVERFLOW` 設 2
- [x] 接上 SVC、PendSV、SysTick 三個 handler，保留 `configCHECK_HANDLER_INSTALLATION`
- [x] `configASSERT` 要印出檔名與行號再停住
- [x] 加一條檢查：stack 大小一律用以 byte 換算的巨集填寫，避免單位搞混（G5）
- [x] idle hook 執行 `WFI`，模擬才跑得快
- [x] 心跳 task：每 500 ms 送一筆事件

**驗收**

- [PC] QEMU 跑 60 秒模擬時間，`check_log.py` 收到 120 ±1 筆心跳，序號連續。
- [PC] 三個負向測試都要停在 assert 並印出位置：優先權設 0、PendSV 沒接、`VTOR` 指錯。
- [PC] 兩個 task 都用 FPU 時，計算結果不互相污染（G9）。
- [PC] 腳本印出 flash 與 SRAM 用量，寫進基線。

**現況**：以上 [PC] 驗收在雲端的 QEMU 通過，數字在 [`docs/baseline.md`](docs/baseline.md)，教學頁是 [`docs/step03.html`](docs/step03.html)。比原訂多做了三件事：

- 負向測試多一種「優先權忘了左移」（填 5 而不是 `5 << 4`）。它和填 0 停在同一行。
- 從模擬器直接讀 SysTick 的重載值。時脈填錯時，UART 的毫秒數會跟著一起錯，光看紀錄看不出來。
- FPU 測試附一個對照組：關掉硬體的自動保存後，判定必須抓到算錯。

### Step 4：兩個 task、兩個 LED

**目標**：把裸機主迴圈拆成獨立的 task，彼此的時間互不影響。

- [x] 兩個 LED task，用 `xTaskDelayUntil` 維持固定週期，半週期沿用 200 ms 與 700 ms
- [x] 把 Step 1 那段 50 ms 的阻塞工作放進另一個低優先權 task
- [x] 對照組：同一個 LED 改用 `vTaskDelay`，量週期漂移
- [x] 對照組：把阻塞工作的優先權調到最高，量 LED 受到的影響

**驗收**

- [PC] 由 QEMU 的暫存器寫入紀錄判定：兩個 LED 的切換次數符合週期，且阻塞工作開或關，次數都不變。
- [PC] 兩個對照組的差異都要出現在紀錄裡，並能說明每一項差異來自哪個改動。

**現況**：以上 [PC] 驗收在雲端的 QEMU 通過，數字在 [`docs/baseline.md`](docs/baseline.md)，教學頁是 [`docs/step04.html`](docs/step04.html)。和原訂不同的地方：

- `vTaskDelay` 的對照組在 QEMU 上原本**看不出漂移**：模擬的 UART 不花時間，task 每圈都在同一個 tick 內做完。所以兩組都讓 LED 0 每圈多花 2 ms（約等於板子送一行 UART），只差在等待的方式。沒加那 2 ms 的結果也一併留下。
- 多個 task 開始同時送事件，所以多做了送出時的保護（D11），並用一支測試韌體 `emit_race` 證明沒有保護時真的會壞。

### Step 5：按鍵事件走 EXTI → queue → task

**目標**：完成第一個完整練習。按鍵由中斷接住，經 queue 交給 task，不再漏接。

- [x] `sim_test.sh` 加上從 QEMU 外部注入按鍵邊緣的功能，走真正的 SYSCFG → EXTI → NVIC 路徑
- [x] EXTI0 ISR 只做一件事：檢查並清除 `EXTI->PR`（G3），用 `xQueueSendFromISR` 送出事件，需要時 `portYIELD_FROM_ISR`
- [x] EXTI0 的優先權數值必須大於或等於 5（G4）
- [x] 去彈跳寫成純邏輯，用 software timer 驅動，先有 Unity 測試
- [x] 處理 task：每次有效按鍵就切換 LED 頻率，並送 UART 事件
- [x] queue 滿的時候要計數並回報，不能默默丟掉

**驗收**

- [PC] 去彈跳的單元測試涵蓋：正常按、抖動、長按、放開時抖動。
- [PC] QEMU 按 100 次，PC 端收到 100 筆，序號連續；與 Step 1 裸機的 12 次漏接並列。
- [PC] 不該觸發的邊緣進到 ISR 時，不會多算一次。
- [PC] 負向測試：把 EXTI0 優先權改成 4，核心的 assert 必須抓到。

**現況**：以上 [PC] 驗收在雲端的 QEMU 通過，數字在 [`docs/baseline.md`](docs/baseline.md)，教學頁是 [`docs/step05.html`](docs/step05.html)。實作時的決定：

- **只接下降邊緣。** 放開由去彈跳取樣時看到，不必多一個中斷來源。QEMU 兩種邊緣都會進中斷，正好用來驗「不該觸發的不會多算」。
- **注入邊緣時先讓模擬器停在指定的時刻**（`scripts/inject_edges.py`）。直接從外部送的話，命令什麼時候到看的是真實時間，結果每次不同。
- **按鍵時間表多了抖動版。** 彈跳最長 4 ms、雜訊最長 4 ms，都是假設值，真的按鍵要到 Step 9 才量得到。

### Step 6：讓故障看得見

**目標**：stack 溢位、記憶體不足、非法存取發生時，PC 端都能收到原因，而不是只看到當機。

- [x] stack 溢位 hook、malloc 失敗 hook、HardFault handler（印出 PC、LR、故障狀態暫存器）。Step 3 已有最簡單的溢位 hook，只會停在 assert，不會說是哪個 task
- [x] 處理溢位檢查的兩個盲點（Step 3 實測）：溢位跳過最末端 16 bytes 時抓不到；第一個建立的 task 緊鄰核心變數，溢位會先弄壞核心，hook 來不及執行
- [x] 故障輸出用輪詢方式直接寫 UART，不依賴核心
- [x] 狀態回報：每個 task 的 stack 餘裕、CPU 使用率、heap 歷史最低剩餘
- [x] 每種故障一個測試用的觸發方式，正式版編譯時關掉

**驗收**

- [PC] 逐一觸發溢位、malloc 失敗、讀取非法位址、assert，`check_log.py` 四次都辨識出正確的種類與 task 名稱。
- [PC] 狀態回報的 CPU 使用率總和為 100% ±1%。這個數字在 QEMU 只驗算法，實際值看 Step 9。

**現況**：以上 [PC] 驗收在雲端的 QEMU 通過，數字在 [`docs/baseline.md`](docs/baseline.md)，教學頁是 [`docs/step06.html`](docs/step06.html)。實作時的決定：

- **兩個盲點用 MPU 護欄處理**（D13）。溢位的第一次寫入就會停下，不必等到換 task。
- 第五種情況也一併處理：在中斷裡出事時，回報的是哪個中斷，不怪罪剛好被打斷的 task。
- stack 溢位時**拿不到是哪一行**，因為連存暫存器的空間都沒有了；只知道是哪個 task。讀取非法位址則可以查到函式。

### Step 7：重現並修好優先權反轉

**目標**：先把問題做出來並看到，再用 mutex 修好。

- [x] 三個優先權的 task 共用一個資源，先用 binary semaphore 保護
- [x] 中優先權 task 的工作量做成可調
- [x] 換成 mutex，其他都不動，重跑一次
- [x] UART 輸出改由單一 task 負責，避免各 task 搶同一個 UART

**驗收**

- [PC] 事件順序：semaphore 版本出現「中優先權先於高優先權完成」，mutex 版本不出現。
- [PC] 中優先權工作量加到 4 倍時，semaphore 版本高優先權的等待跟著變長，mutex 版本不變。只比趨勢，不看絕對數字。

**現況**：以上 [PC] 驗收在雲端的 QEMU 通過，數字在 [`docs/baseline.md`](docs/baseline.md)，教學頁是 [`docs/step07.html`](docs/step07.html)。實作時的決定：

- **反轉的實驗是獨立的韌體 `inversion`**，不混進主程式。鎖的種類與中優先權的工作量用編譯選項切換，預設是修好的 mutex 版。
- **每一輪都記下優先權**，所以看得到 mutex 把低優先權的 task 暫時調高（2 → 4），不只是看結果變好。
- **UART 改由 log task 送**（D14）。另外把 UART 調成和板子一樣慢來驗證，因為 QEMU 送字不花時間，原本的問題在模擬器裡看不出來。

### Step 8：用 task notification 換掉 queue

**目標**：判斷什麼時候不需要 queue。

- [x] 按鍵路徑做成可切換：queue 版與 notification 版
- [x] 量兩個版本的 SRAM 用量
- [x] 做出 notification 不適用的情況：處理太慢、連續多筆事件時，內容被覆蓋
- [x] 把暫時採用哪一種寫進決策記錄，Step 9 量完時間再定案

**驗收**

- [PC] 連續多筆的測試：queue 版內容完整，notification 版如預期遺失內容，兩者都由 PC 端判定。
- [PC] Step 5 的驗收用採用的版本重跑，仍然全過。

**現況**：以上 [PC] 驗收在雲端的 QEMU 通過，數字在 [`docs/baseline.md`](docs/baseline.md)，教學頁是 [`docs/step08.html`](docs/step08.html)。實作時的決定：

- **暫時採用 queue**（D15）。notification 在平常的情況一次都沒漏，但處理一慢就會丟內容，而且沒有人會說。
- **連續多筆的測試用獨立的韌體 `burst_queue`／`burst_notify`**，和主程式用同一份 `app/link.c`。直接拿按鍵比不公平：button task 被擋住時，queue 版也會漏，因為取樣開始得太晚。這是 Step 5 的設計本身的限制，主程式的優先權不會讓它發生。

### Step 9：上板總驗

**目標**：把 Step 3～8 在 QEMU 上通過的東西搬到 Black Pill 重跑，並補上模擬器給不了的時間數字。**這是整合風險最高的一步**：時脈、中斷優先權、核心 API 與實機第一次全部碰在一起。

- [ ] `hil_test.sh` 用同一支 `check_log.py` 重跑 Step 3～8 的情境，一次只開一個，照順序來
- [ ] 每一項 QEMU 與實機的差異都要找到原因，寫進 `docs/baseline.md`
- [ ] 量時間：LED 週期、按鍵反應、優先權反轉的等待、queue 與 notification 的差距

**驗收**

- [板] Step 3：心跳 10 分鐘不中斷，序號連續。
- [板] Step 4：TIM2 擷取 PB0（LED 1），連續 500 個半週期都在 700 ms ±1% 內。
- [板] Step 5：TIM3 送 1,000 個有效脈波，PC 端收到 1,000 筆，遺失 0；與 Step 2 的裸機遺失率並列。
- [板] Step 5：「按鍵邊緣到事件進入處理 task」的最大時間（不含去彈跳）小於 Step 2 裸機的最大值；門檻實測後回填。
- [板] Step 6：四種故障都辨識正確（含 stack 溢位時護欄在真的 CPU 上也會停下，QEMU 只是模型）；連跑 10 分鐘，CPU 使用率總和 100% ±1%。
- [板] Step 7：中優先權工作量加到 4 倍時，mutex 版本的等待時間維持在臨界區長度的固定範圍內；門檻實測後回填。
- [板] Step 8：兩個版本各送 1,000 個脈波，列出反應時間的最小／中位／最大值。

### Step 10a：UART 命令列（QEMU 部分）

**目標**：PC 送命令給韌體，每一條都有回應；掉了字也不會執行到錯的命令。

- [x] 接收用逐字中斷，送進 stream buffer，由一個 task 取出。兩個韌體先共用這一份，10b 再把 `blackpill` 換成 DMA
- [x] 命令：`help`、`stat`、`led <ms>`、`fault <種類>`；回應格式寫進 `docs/protocol.md`
- [x] 解析器是純邏輯，先寫單元測試，包含過長、不完整與亂碼輸入
- [x] 溢位要計數並回報

**驗收**

- [PC] 解析器單元測試全過，亂數輸入 10 萬筆不當機、不越界。
- [PC] QEMU 上送 1,000 條命令，收到 1,000 個回應，內容逐筆相符。這只驗 stream buffer 之後的部分，**不驗 DMA**。

**現況**：以上 [PC] 驗收在雲端的 QEMU 通過，數字在 [`docs/baseline.md`](docs/baseline.md)，教學頁是 [`docs/step10a.html`](docs/step10a.html)。實作時的決定：

- **掉字的地方要做記號**（D17）。只計數不夠：前後兩段會接成一條沒有人送過的合法命令，而且真的被執行。
- **PC 端不能一直送。** 回應比命令長，115200 送不完。規則是還沒收到回應的命令合計不超過 128 bytes，寫在 `docs/protocol.md`。10b 的驗收也照這個規則送。
- **正式的韌體不編進 `fault` 命令**，它會回答 `OFF`。打錯一個字就能讓板子停機的東西，不該留在正式版裡；要用時打開 `FAULT_COMMAND`。

### Step 10b：UART 命令列（上板部分）

**目標**：板子上以 115200 連續輸入也不掉字。

- [ ] `blackpill` 的接收改用 DMA 循環緩衝加 UART idle 中斷，送進同一個 stream buffer；`qemu` 維持逐字中斷，因為 QEMU 沒有 DMA 也沒有 idle 中斷
- [ ] 評估送出是否也改用 DMA（D14）

**驗收**

- [板] PC 以 115200 連續送 10,000 條命令，收到 10,000 個回應，內容逐筆相符。「連續」指一有空位就送，還沒收到回應的命令合計不超過 128 bytes。
- [板] 不等回應、一次全部送出時，丟掉的字數要數得出來，而且沒有執行過沒送過的命令。
- [板] RX 沒接線時，開機 1 分鐘內不會收到不存在的字（PA10 的內部上拉有作用）。
- [板] PC 故意用不合的速度（例如 57600）送一段，韌體回報「收壞」，而且沒有執行任何命令；改回 115200 之後恢復正常。
- [板] 送命令的同時注入按鍵，Step 5 的遺失數仍是 0，反應時間在容差內。

### Step 11：溫度取樣管線

**目標**：週期性資料從硬體一路流到 PC，中間不掉樣本。只用晶片內部的溫度感測器，不需要外接零件。

- [ ] 計時器觸發 ADC1，DMA2 雙半區緩衝，ISR 只通知濾波 task
- [ ] 濾波是純邏輯，先寫單元測試
- [ ] 每批樣本帶序號，漏批要能被發現
- [ ] 用 `led`、`stat` 命令同時施加負載

**驗收**

- [PC] 濾波單元測試與 Python 算出的參考值相符。
- [板] 1 kHz 取樣連跑 10 分鐘，PC 端收到的批次序號連續，總樣本數與 PC 時鐘換算的差距小於 0.1%。
- [板] 用手指輕觸晶片加溫，紀錄看得到溫度上升再回落。內部感測器只看**相對變化**，不當成準確溫度。
- QEMU 沒有 DMA，這一步的硬體路徑不做模擬驗收。

### Step 12：記憶體定案

**目標**：依照實測值決定每個 task 的 stack，長時間執行不再動態配置。

- [ ] 用前面各 step 的最大負載在板上跑一輪，收集每個 task 的 stack 最低餘裕，包含用到 FPU 的情況（G9）
- [ ] task、queue、timer 改成靜態配置，關掉 `configSUPPORT_DYNAMIC_ALLOCATION`
- [ ] 每個 task 的 stack 設成「實測最大用量 × 1.5」，並寫明量測條件
- [ ] SRAM 用量表：每個物件用多少，合計對照 map 檔

**驗收**

- [PC] 最終 ELF 裡沒有 `pvPortMalloc` 與 `malloc`，由腳本檢查 symbol。
- [PC] 用量表合計與 map 檔相符。128 KB 很寬裕，所以另外標出「能不能放進 F103 的 20 KB」，只記錄，不當成失敗。
- [板] Step 9、10、11 的驗收全部重跑，數字在容差內。

### Step 13：看門狗與終驗

**目標**：任何一個 task 卡住都能被發現並復原，然後完成第 1 節的 8 小時終驗。

- [ ] 每個 task 定期報到，監看 task 確認全部到齊才餵獨立看門狗
- [ ] 重啟後回報原因，以及上一次是哪個 task 沒報到
- [ ] `scripts/soak_test.sh`：同時注入按鍵、命令與取樣，每 10 分鐘輸出一次摘要
- [ ] README 更新成最終狀態

**驗收**

- [PC] 報到邏輯的單元測試：少一個 task 報到就不餵狗。QEMU 沒有獨立看門狗，重啟本身只能上板驗。
- [板] 用命令讓每個 task 逐一卡死，每次都會重啟，而且 PC 端收到的 task 名稱正確。
- [板] 只卡住低優先權 task 時也要重啟，證明餵狗不是由計時器中斷代勞。
- [板] 8 小時終驗通過：至少 10,000 個事件、遺失 0、序號連續、非預期重啟 0、stack 餘裕符合 Step 12 的設定。

### Step 14（選做）：tickless 省電

**目標**：閒置時讓 CPU 睡著，而且時間仍然準確。

- [ ] 開啟 `configUSE_TICKLESS_IDLE`，量睡眠比例
- [ ] 比較開啟前後的 tick 偏差與按鍵反應時間

**驗收**

- [板] 閒置 30 分鐘，tick 與 PC 時鐘的偏差不比關閉時多 0.1 個百分點以上。
- [板] Step 5 的按鍵驗收仍然遺失 0。
- 耗電要有電流表才量得到；沒有就只報睡眠比例，不宣稱省了多少電。

### Step 15a：移植到 ESP32-C3（QEMU 部分）

**目標**：同一套應用邏輯在 ESP-IDF 上跑，分清楚哪些是 FreeRTOS、哪些是廠商加的。

- [x] 重新查證 ESP-IDF 版本。2026-12 時點最新正式版是 v6.1.1，內建核心為 V10.5.1 的 Espressif 改版，並附 ESP32-C3 用的 QEMU（`esp_develop_9.2.2_20260417`）[12]
- [x] 共用純邏輯模組，只重寫硬體層；stack 大小改用 byte（G5）。實際上整個 `app/` 都共用，連 `main()` 也是同一個（D18）
- [x] 在樂鑫的 QEMU 上跑
- [x] 列出差異：stack 單位、tick 頻率、`app_main`、內建的看門狗。寫在 `docs/esp32c3.md`

**驗收**

- [PC] 樂鑫的 QEMU 上，同一支 `check_log.py` 判定 task、queue 與 UART 鏈路通過。它支援 UART、計時器與 DMA，**不支援一般 GPIO 腳位** [12]，所以按鍵與 LED 要上板才算數。
- [PC] 60 秒內的事件，時間與內容和 STM32 的韌體逐筆相同；STM32 的韌體沒有因為這一步而改變。（執行時加上的）

### Step 15b：移植到 ESP32-C3（上板部分）

**目標**：同一個韌體燒進 ESP32-C3-DevKitM-1，補上按鍵與 LED。

- [ ] 確認板上 BOOT 鍵接的腳位；接上按鍵中斷與 GPIO8 的 RGB LED
- [ ] 燒進板子，用同一支 `check_log.py` 重跑 15a 的判定
- [ ] 補驗 15a 在模擬器裡走不到的路，見下面標「15a 留下」的驗收

**驗收**

- [ESP32-C3] 按鍵（板上 BOOT 鍵）到 UART 的鏈路，按 100 次遺失 0。
- [ESP32-C3] LED 依事件紀錄亮滅，目視確認。
- [ESP32-C3] 15a 留下：單獨送一個換行、之後什麼都不送，命令也要馬上有回應。晶片的「FIFO 滿」要超過門檻才通知，最後一個字靠逾時通知，QEMU 看不出差別。
- [ESP32-C3] 15a 留下：用不合的速度送一段，韌體回報「收壞」，而且沒有執行任何命令；改回 115200 之後恢復正常。
- [ESP32-C3] 15a 留下：stack 溢位時，晶片內建的護欄會停住，並說出是哪一個 task。QEMU 沒有模擬這個硬體。
- [ESP32-C3] 15a 留下：`BOOT` 回報的 CPU 頻率是 160 MHz。QEMU 永遠回答 80 MHz。
- [PC] 60 秒內的事件仍然和 STM32 逐筆相同；上板腳本本身在 QEMU 與假的板子上跑得過。（執行時加上的）

進度（2027-01-02）：程式、上板腳本與 [PC] 驗收做完，[ESP32-C3] 的每一項都還沒有實機證據，所以上面都沒有打勾。

### Step 16（選做）：小 RAM 與雙核心

兩個互不相關的練習，各自一個 PR。

**16a：F103 小 RAM。** 同一套程式移到 STM32F103C8T6（Cortex-M3、20 KB SRAM、沒有 FPU）。

- [ ] 換 `GCC_ARM_CM3` port、CMSIS Device F1 與連結腳本；GPIO、DMA 的暫存器和 F4 不同，要另寫一份
- [ ] [板] 按鍵鏈路 1,000 次遺失 0，SRAM 至少保留 2 KB

**16b：ESP32 雙核心。** 先確認那塊 ESP32 是雙核心型號，不是就不做。

- [ ] 做一個只靠「關中斷」保護的共享計數器，在雙核上重現錯誤，再改用 spinlock 版的 critical section
- [ ] [ESP32] 兩個核心各加 100 萬次，錯誤版本的總數少於 200 萬，正確版本剛好 200 萬

## 7. 決策記錄與後備方案

### 決策

- **D1 用上游核心，不用 CubeMX 的 CMSIS-RTOS。** ST 給 F4 的核心停在 V10.3.1 [13]。直接用上游核心，學到的 API、設定與除錯訊息和現行文件一致。代價是 handler、連結腳本與 CMake 要自己接，而這正是要學的部分。
- **D2 用 CMSIS 暫存器定義加自己寫的小驅動，不用 HAL。** 需要的周邊只有 GPIO、EXTI、USART、DMA、TIM、ADC、IWDG。另外，HAL 預設用 SysTick 計時，會和核心搶同一個計時器；HAL 的時脈初始化在 QEMU 也會等不到 PLL。代價是周邊要對照參考手冊寫。
- **D3 用 CMake 加命令列工具，不綁 IDE。** 驗收腳本要能無人執行。想用 IDE 除錯仍然可以開同一個 ELF。
- **D4 編譯器用 xPack 15.2.1，不追 16.2.rel1。** xPack 的 GCC、QEMU 和 OpenOCD 有同一套安裝方式，版本能釘死，也不必動到系統套件。
- **D5 核心用 V11.3.4，不用 LTS。** LTS 202604.01 收的是 V11.3.1 [17]，適合要維護多年的產品。這裡是學習用途，選最新的正式版。
- **D6 主板用 Black Pill，不用 F103。** 使用者兩塊都有。Black Pill 的 SRAM 是 6 倍多，板上就有使用者按鍵，沒有 ST-Link 也能燒錄，而且和 QEMU 的 F405 同屬 Cortex-M4F。F103 改當備用，在 Step 16a 練習小 RAM。
- **D7 模擬器用 QEMU，不用 Renode。** 使用者指定先在 QEMU 做。QEMU 已經實際跑通（2.4 節），Renode 還沒有。代價是 QEMU 的 F4 沒有 GPIO、DMA 和看門狗；Renode 1.17.1 的 F4 平台檔列有這些周邊 [18]，所以留作後備。
- **D8 QEMU 與實機分開驗，實機集中在 Step 9。** 這樣核心觀念的學習不會被硬體卡住。代價是實機問題較晚才出現，所以 Step 2 建議早做，Step 9 也標為風險最高。
- **D9 編兩個韌體，不在執行時判斷板子。** 執行時判斷可以讓兩邊跑同一個檔案，但會把模擬器專用的程式帶進實機韌體。改成編譯時二選一，並把差異限制在兩個目錄裡。

- **D10 裸機韌體 `superloop` 留著，和 FreeRTOS 韌體 `rtos` 並存。** Step 2 的實機基線要用裸機版，Step 5 也要拿它對照。代價是每次多編一個韌體，而且毫秒時基要有兩份實作，因為 SysTick 只有一個，FreeRTOS 韌體要讓給核心。

- **D11 多個 task 共用 UART：送一行的期間暫停排程器。**（Step 7 起由 D14 取代） 不關中斷，因為板子送一行約 2 ms，會漏掉 SysTick；也還不用 mutex，那是 Step 7 的主題。代價是要切換 LED 時，得先等別人送完手上那一行；兩個 LED 同時到期時，後做的還要多等先做的那一行。照 115200 計算，板子上最多可能晚約 4 ms，超過 Step 9 的容差。Step 7 改成由單一 task 送之後，這個等待會消失，所以 Step 9 要用 Step 7 之後的韌體量。

- **D12 去彈跳由中斷啟動、software timer 取樣，連續 5 次（5 ms）相同才承認。** 不在中斷裡去彈跳，因為中斷不能等；也不一直輪詢，沒有人按的時候 timer 是停的。代價是按著不放的期間每 1 ms 要醒來取樣一次。timer task 的優先權必須高於按鍵 task，否則「停止取樣」與「開始取樣」兩個命令會排錯順序，`app/button.c` 有編譯期檢查。

- **D13 stack 溢位用 MPU 擋，不只靠核心的檢查。** 核心只在換 task 時看最末端 16 bytes，跳過那一段或先弄壞核心都抓不到（Step 3 實測）。改成每次換 task 時，把新 task 的 stack 最低 128 bytes 設成唯讀。代價是每個 task 少 128～255 bytes 可用，而且每次換 task 多寫一個暫存器。單一函式的區域變數限制在 128 bytes 以內，由編譯選項檢查，否則一個函式就能整個跨過護欄。第三方程式庫不受這個檢查管，之後加入時要另外看。

- **D14 事件先放進緩衝區，由低優先權的 log task 送出；滿了就丟，不等。** 等的話，急的 task 又會被 UART 拖住。丟掉會跳號，PC 端一定看得到，不會默默少一筆。緩衝區 1 KB，一次狀態回報約 300 bytes。log task 和阻塞工作同優先權，低於所有要準時的 task。上鎖仍用暫停排程器，但只剩組一行字與複製的時間。目前是輪詢送出，忙著等 UART 的時間會算在 log task 的 CPU 使用率上；改用 DMA 的話，留到 Step 10b 再評估。

- **D15 按鍵的訊息暫時維持用 queue，不換成 task notification。** 按鍵在乎內容與順序：邊緣、按下、放開都不能少。notification 只有一格，上一筆還沒收走就被蓋掉，而且沒有人會知道（連續送 95 筆只收到 57 筆）。它省下的 SRAM 只有 88 bytes，flash 反而多 664 bytes，因為要多加 notification 的函式，而 queue 的函式大多仍有別人在用。只想「叫醒某個 task」時才適合 notification，例如 log task 的 `s_wake`，目前沒有換。Step 9 在板子上量完兩個版本的反應時間後再定案。

- **D16 Step 10 與 15 拆成 QEMU 部分與上板部分，QEMU 部分先合併。** 原本的規則是「有 [板] 驗收的 PR，沒有實機證據就不合併」，這兩步會因此整個卡在 Step 9 後面，但它們大部分的內容在模擬器裡就驗得到。拆開之後，[板] 驗收一項都沒有少，只是換到 `b` 那個 PR，那裡仍然適用原本的規則。代價是 `main` 上會有「只在模擬器驗過」的程式更久，所以 README 要一直照實寫。

- **D17 接收時掉了字，就在 stream buffer 裡放一個記號，那一行整條拒絕。** 記號是一個正常命令不會有的字。代價是記號後面、下一個換行之前的命令就算完整也會被拒絕。另外，命令與狀態回報不急，做之前（狀態回報是每一行之前）會先等送出的緩衝區空出四分之三；要準時的 task 仍然照 D14，滿了就丟，不等。PC 端的送出量用 bytes 限制而不是用條數，因為限制在 stream buffer 的大小以內，它就不可能滿。

- **D18 ESP32-C3 用 ESP-IDF 內建的核心，`app/` 一行都不為它改。** 寫法不同的地方集中在 `board/esp32c3/compat/`，連 `main()` 都是同一個。另一個選擇是在 `app/` 裡用 `#ifdef` 分兩種寫法，那樣每加一個功能都要想兩次。代價是多了一層轉接，看程式時要知道 `vTaskStartScheduler()` 在這裡被換掉了。出事時的回報不移植，直接用 ESP-IDF 的，因為它已經有暫存器與看門狗；代價是格式不同，PC 端只看得出「不通過」，原因要自己看文字。

- **D19 ESP32-C3 燒進板子的和 QEMU 跑的是同一個檔案。** STM32 是編兩個韌體（D9），因為兩顆晶片的時脈與按鍵不同。這裡 QEMU 模擬的就是同一顆晶片，只是沒有 GPIO，讀到的永遠是 0，看起來像一直按著 BOOT。與其在韌體裡判斷是不是模擬器，不如讓 STM32 那邊也一直按著，再逐筆比。好處是 QEMU 驗過的就是要燒的那個檔案，按鍵「認出按下」的那一段也跟著跑到。代價是放開與中斷在 QEMU 走不到。

- **D20 兩個 LED 事件合成板上的一顆 RGB LED，用 ESP-IDF 的 RMT driver 送。** LED 0 是紅光、1 是藍光，`app/` 不必知道只有一顆。這顆 LED 要用 0.1 µs 為單位的波形，用程式數時間會被中斷打斷。其他硬體都用最底層的函式自己寫，只有這裡用現成的 driver，因為它的 queue 與中斷和我們要學的東西無關，而且 QEMU 驗不到，自己寫的風險比較高。

### 後備方案

| 風險 | 觸發條件 | 退路 | 代價 |
|---|---|---|---|
| QEMU 缺的周邊變成瓶頸 | 某個 step 因為沒有 GPIO、DMA 或看門狗模型，花了 1 天仍做不出有意義的 [PC] 驗收 | 該項改用 Renode 1.17.1 的 F4 平台檔 [18]，或直接改成 [板] 驗收 | 多維護一個模擬器，約 1～2 天；Renode 還沒實測 |
| 核心 V11.3.4 有問題 | 同一個測試在 V11.3.4 失敗、V11.3.1 通過 | 退回 LTS 202604.01 的 V11.3.1 | 改一個 commit，重跑測試 |
| 編譯器有問題 | 最小重現在 xPack 14.2.1-1.1 正常 | 退回 14.2.1-1.1 | 改一個版本號，重量基線 |
| 沒有 ST-Link | 盤點時確認沒有 | 用 BOOT0 加 USB 燒錄；邏輯問題在 QEMU 用 GDB 單步 | 實機不能單步除錯 |
| 沒有 USB 轉 UART | 盤點時確認沒有 | Step 3～8 照做；Step 2 開工前補上 3.3 V 轉接板 | Step 2、9 往後延 |
| 板子與預期不同 | 腳位、石英或晶片印字和 2.1 節不符 | 只改 `board/blackpill/`，並更新 2.1 節 | 半天 |

## 8. 里程碑

| 里程碑 | 完成的 Step | 代表什麼 |
|---|---|---|
| M0 環境可信 | 1 | 新電腦能重建，QEMU 有可以重現的基線 |
| M1 第一個完整練習 | 3、4、5 | 兩個 LED 加按鍵 queue，QEMU 上 100 次不漏 |
| M2 會除錯、會選工具 | 6、7、8 | 故障有原因，同步機制的選擇有依據 |
| M3 實機可信 | 2、9 | 同一套程式在 Black Pill 上通過，並有時間數字 |
| M4 完整系統 | 10a、10b、11、12、13 | 8 小時終驗通過 |
| M5 延伸 | 15a、15b，選做 14、16 | ESP32-C3、省電、小 RAM、雙核心 |

## 9. 查證來源

全部於 2026-12-30 查閱。標「快照」的是搜尋服務保存的副本，括號內是副本日期。

1. [ST：STM32F411CE 產品頁](https://www.st.com/en/microcontrollers-microprocessors/stm32f411ce.html)（快照 2026-12-29）
2. [STMicroelectronics/cmsis-device-f4 v2.6.12](https://github.com/STMicroelectronics/cmsis-device-f4/tree/v2.6.12)：`stm32f411xe.h`、`system_stm32f4xx.c`、`startup_stm32f411xe.s`
3. [STM32-base：WeAct Black Pill V2.0](https://stm32-base.org/boards/STM32F411CEU6-WeAct-Black-Pill-V2.0)（快照 2026-12-29）；[Zephyr：Black Pill F411CE](https://docs.zephyrproject.org/latest/boards/weact/blackpill_f411ce/doc/index.html)（USB 燒錄方式、UART 腳位）；[WeActStudio.MiniSTM32F4x1](https://www.github.com/WeActStudio/WeActStudio.MiniSTM32F4x1)（快照 2026-11-03）
4. [FreeRTOS/FreeRTOS-Kernel V11.3.4](https://github.com/FreeRTOS/FreeRTOS-Kernel/tree/V11.3.4)：`History.txt`、`portable/GCC/ARM_CM4F/`、`examples/`
5. [STMicroelectronics/cmsis-core v5.6.0_cm4](https://github.com/STMicroelectronics/cmsis-core/tree/v5.6.0_cm4)
6. [xPack GNU Arm Embedded GCC v15.2.1-1.1](https://github.com/xpack-dev-tools/arm-none-eabi-gcc-xpack/releases/tag/v15.2.1-1.1)（實際下載並核對 checksum）
7. [Homebrew：gcc-arm-embedded 16.2.rel1](https://formulae.brew.sh/cask/gcc-arm-embedded)（快照 2026-12-29）
8. [xPack QEMU Arm v9.2.4-1](https://github.com/xpack-dev-tools/qemu-arm-xpack/releases/tag/v9.2.4-1)（實際下載並核對 checksum；以 repo 的 tag 確認是最新）
9. [qemu/qemu v9.2.4](https://github.com/qemu/qemu/tree/v9.2.4)：`hw/arm/stm32f405_soc.c`、`hw/misc/stm32_rcc.c`、`hw/misc/stm32f4xx_exti.c`、`hw/char/stm32f2xx_usart.c`、`hw/misc/unimp.c`、`docs/system/arm/stm32.rst`；並與 [v11.2.0](https://github.com/qemu/qemu/tree/v11.2.0) 的支援清單比對
10. [ThrowTheSwitch/Unity v2.7.0](https://github.com/ThrowTheSwitch/Unity/tree/v2.7.0)
11. [openocd-org/openocd v0.12.0](https://github.com/openocd-org/openocd/tree/v0.12.0)、[xpack-dev-tools/openocd-xpack](https://github.com/xpack-dev-tools/openocd-xpack)
12. [espressif/esp-idf v6.1.1](https://github.com/espressif/esp-idf/tree/v6.1.1)：`components/freertos/FreeRTOS-Kernel/include/freertos/task.h`、`tools/tools.json`；[ESP-IDF：ESP32-C3 的 QEMU](https://docs.espressif.com/projects/esp-idf/en/v6.1.1/esp32c3/api-guides/tools/qemu.html)；[樂鑫 QEMU 支援表](https://github.com/espressif/esp-toolchain-docs/blob/main/qemu/README.md)
13. [STMicroelectronics/STM32CubeF4 v1.29.0](https://github.com/STMicroelectronics/STM32CubeF4/tree/v1.29.0)：FreeRTOS submodule 指向 `v10.3.1_20261016`；時脈範例 `Projects/STM32F411E-Discovery/Examples/ADC/ADC_RegularConversion_DMA/Src/main.c`
14. [Espressif：ESP32-C3-DevKitM-1 使用手冊](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c3/esp32-c3-devkitm-1/user_guide.html)（快照 2026-12-29）
15. [ST：STM32F103C8 產品頁](https://www.st.com/en/microcontrollers-microprocessors/stm32f103c8.html)（快照 2026-12-29）
16. [STMicroelectronics/STM32_open_pin_data](https://github.com/STMicroelectronics/STM32_open_pin_data)：`mcu/STM32F411C(C-E)Ux.xml`
17. [FreeRTOS/FreeRTOS-LTS 202604.01-LTS](https://github.com/FreeRTOS/FreeRTOS-LTS/tree/202604.01-LTS)：`manifest.yml`
18. [renode/renode v1.17.1](https://github.com/renode/renode/tree/v1.17.1)：`platforms/cpus/stm32f4.repl`（只讀過檔案，沒有執行）

19. [ESP32-C3-DevKitM-1 電路圖 V1（20200915A）](https://dl.espressif.com/dl/schematics/SCH_ESP32-C3-DEVKITM-1_V1_20200915A.pdf)（快照 2026-12-27，只讀到文字，沒有看到圖）；[Zephyr 的板子定義](https://github.com/zephyrproject-rtos/zephyr/tree/main/boards/espressif/esp32c3_devkitm)（BOOT 鍵是 GPIO9）。2027-01-02 查閱

未附來源、憑一般知識寫下，執行到該 step 時要再確認的：HAL 使用 SysTick（D2）、PA0 是否需要內部上拉與開汲極接法（4.4 節）。ST 的參考手冊 RM0383 當天沒有讀到相關章節，時脈數值以 ST 自己的範例程式代替，Step 2 要再對一次。
