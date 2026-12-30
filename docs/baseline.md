# 基線與踩坑

只往後加，不回頭改舊數字。QEMU 的數字只能和 QEMU 比，不能和實機比。

## Step 1：裸機基線（QEMU）

- 日期：2026-12-30
- 韌體：commit `b501094828b3`，`qemu` 版，GCC 15.2.1、`-O2`
- 環境：雲端 Ubuntu 24.04，QEMU 9.2.4 `olimex-stm32-h405`，`-icount shift=3`（每個指令算 8 ns）
- 重跑方法：`scripts/sim_test.sh`；100 次的版本是 `SIM_PRESSES=100 scripts/sim_test.sh build/sim100`

韌體是一個主迴圈：閃兩個 LED、輪詢按鍵，每 330 ms 做一次 50 ms 的阻塞工作。按鍵寬度 10～40 ms，時間表由 `scripts/presses.py` 固定產生。

| 指標 | 20 次按鍵 | 100 次按鍵 |
|---|---|---|
| 收到 | 14 | 88 |
| **漏接** | **6** | **12** |
| 漏接時正在做阻塞工作 | 6／6 | 12／12 |
| 多出來的按鍵事件 | 0 | 0 |
| LED 0 半週期，最小／中位／最大（應為 200 ms） | 159／200／241 ms（43 個） | 159／200／241 ms（213 個） |
| LED 1 半週期，最小／中位／最大（應為 700 ms） | 679／700／721 ms（11 個） | 660／700／741 ms（60 個） |

| 韌體大小 | flash | SRAM |
|---|---|---|
| `qemu` | 2,228 bytes | 2,064 bytes（含保留給 stack 的 2,048） |
| `blackpill`（只編譯，沒有執行） | 2,168 bytes | 2,064 bytes |

同一個韌體按 1,000 次（`SIM_PRESSES=1000 SIM_LIMIT_S=110`）：收到 916、漏接 84，84 次都在阻塞工作期間，多出來的事件 0。

**怎麼看這些數字**

- 漏接是裸機寫法的已知缺陷，不修。Step 5 改用中斷加 queue 之後，同樣 100 次要變成 0。
- LED 半週期會偏掉最多 41 ms，也是被阻塞工作拖慢。Step 4 拆成 task 之後要消失。
- 漏接的比例會隨時間表改變，20 次的 30% 只是樣本太少，1,000 次是 8.4%。

**對照方法與容差**

- 同一個韌體、同一份時間表重跑，`uart.log` 要逐字相同（`tests/sh/test_repeatable.sh`）。
- 改了韌體之後，指令數會變，事件時間可能差 1 ms；次數類的指標容差是 0。

**踩坑**

- 原本以為按鍵時間表可以用二進位檔交給 QEMU 的 loader。這塊板子的 `ram_size` 是 0，loader 會拒絕，錯誤訊息只說不能載入。改用 Intel HEX。
- 原本以為載入 ELF 和載入 BIN 一樣。`.bss` 和 `.data` 放在同一個 segment 時，QEMU 會對 flash 的位址補 0，在紀錄裡留下幾千行 `rejected`。改載 BIN，和將來燒進板子的格式也一致。
- 原本把阻塞工作的週期設成 250 ms。它和 200 ms 的 LED 幾乎不重疊，LED 看起來完全不受影響，差點留下誤導人的基線。改成 330 ms。
- 原本以為韌體不斷重啟時，測試會說「重啟」。實際上模擬時間每次從 0 開始，永遠到不了終點，只看得到逾時。現在逾時也會把已收到的部分拿去判定。
- 拿掉 `-icount` 之後，在閒置的雲端機器上輸出剛好也一樣。所以「兩次相同」不能證明有開 `-icount`，它只能抓到真的出現的差異。
- 原本以為按鍵要完全落在 `WORK` 的開始與結束之間，才算被阻塞工作蓋掉。按 1,000 次時有 2 次剛好晚 1 ms 放開而被判成「無法解釋」：主迴圈做完工作會先睡到下一個 1 ms 才讀按鍵。判定改成多容許這 1 ms。
- 原本以為逾時後 `uart.log` 會有已收到的事件。Python 的輸出緩衝在被 SIGTERM 結束時會整個丟掉，檔案是空的。改成不緩衝。

## Step 3：FreeRTOS 核心與心跳 task（QEMU）

- 日期：2026-12-30
- 韌體：commit `2c649b63`，`qemu` 版，GCC 15.2.1、`-O2`，核心 V11.3.4、`ARM_CM4F` port、`heap_4`
- 環境：和 Step 1 相同（雲端 Ubuntu 24.04，QEMU 9.2.4，`-icount shift=3`）
- 重跑方法：`scripts/rtos_test.sh`；負向測試與 FPU 在 `tests/sh/`，`scripts/test_all.sh` 會全部跑到

| 指標 | 結果 | 驗收標準 |
|---|---|---|
| 60 秒模擬時間的心跳 | 120 筆，序號與編號連續 | 120 ±1 |
| 心跳間隔，最小／中位／最大 | 500／500／500 ms | 500 ±1 |
| 同一個韌體跑兩次 | UART 輸出逐字相同（121 行） | 相同 |
| SysTick 重載值 | 167,999 | 168 MHz ÷ 1000 − 1 |
| 兩個 task 同時用滿 32 個 FPU 暫存器，跑 2 秒 | 188 次與 189 次計算全對 | 全對，各至少 20 次 |
| 同上，但關掉硬體自動保存 | 188 次算錯，判定抓得到 | 抓得到 |

| 故意接錯 | 停在 |
|---|---|
| `configMAX_SYSCALL_INTERRUPT_PRIORITY` 填 0 | `port.c:378` |
| 同上，填 5（忘了左移） | `port.c:378` |
| PendSV 沒接 | `port.c:343` |
| `VTOR` 指到空白的 flash | `port.c:342` |

| 韌體大小 | flash | SRAM |
|---|---|---|
| `qemu` 的 `superloop`（裸機） | 2,180 bytes | 2,072 bytes |
| `qemu` 的 `rtos` | 5,840 bytes | 18,704 bytes |
| `blackpill` 的 `superloop`（只編譯，沒有執行） | 2,120 bytes | 2,072 bytes |
| `blackpill` 的 `rtos`（只編譯，沒有執行） | 5,844 bytes | 18,704 bytes |

`rtos` 的 SRAM 裡，16,384 bytes 是 FreeRTOS 的 heap，2,048 bytes 是保留給中斷的 stack，其餘 272 bytes 是核心與應用程式的變數。heap 目前只用掉 1,744 bytes（心跳與 idle 兩個 task），剩 14,640 bytes。

**和 Step 1 的差異**

- `superloop` 的 UART 輸出和 Step 1 **逐字相同**，20 次與 100 次的漏接數也不變。
- `superloop` 的大小變了（flash 少 48 bytes，SRAM 多 8 bytes），因為組事件的程式搬到 `app/event.c`，兩個韌體共用。Step 1 的數字不改。

**對照方法與容差**

- 心跳筆數 ±1、間隔 ±1 ms；重跑要逐字相同；大小只記錄，不設上限（上限由連結腳本擋）。

**踩坑**

- 原本以為 UART 紀錄正常就代表時脈對。故意把 `configCPU_CLOCK_HZ` 寫成 16 MHz，心跳判定照樣通過：韌體的毫秒數就是 tick，整份紀錄一起變快，自己和自己比永遠一致。所以加了 `tests/sh/test_tick_rate.sh`，從模擬器讀 SysTick 的重載值。
- 原本以為沒接 PendSV 會有錯誤訊息。關掉 `configCHECK_HANDLER_INSTALLATION` 再試，只送出 `BOOT` 就再也沒有聲音，逾時才知道有問題。這就是要保留那項檢查的原因。
- 原本以為 `configCHECK_FOR_STACK_OVERFLOW` 設 2 就抓得到所有溢位。實測有兩個盲點：陣列只寫了其中幾格、剛好跳過最末端的 16 bytes 時，完全沒有反應；溢位的是第一個建立的 task 時，它的 stack 下方緊鄰核心自己的變數，核心先壞掉，hook 沒機會執行。兩個都排進 Step 6。
- 原本以為 idle hook 裡的 `WFI` 只是省電。拿掉之後，模擬 60 秒要跑 47 秒，有它只要 4 秒，因為 QEMU 會直接跳到下一次中斷。
- 判定腳本原本對「BOOT 以外的每一種事件」都檢查 0／1 交替，加入 `BEAT` 後第一次跑就誤判。改成只檢查最後一個參數是 0／1 的事件。
