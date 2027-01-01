# CLAUDE.md

給 agent 與新 session 的入口。規劃與規則在 `ROADMAP.md`，衝突時以本檔為準。

## 指令

```bash
scripts/setup.sh       # 第一次，或換了釘住的版本之後
scripts/test_all.sh    # 編 host、qemu、blackpill，跑全部 [PC] 測試；送 PR 前一定要過
scripts/sim_test.sh    # 只跑裸機基線，紀錄在 build/sim/
scripts/rtos_test.sh   # 只跑 FreeRTOS 韌體，紀錄在 build/sim-rtos/
scripts/baseline_test.sh  # 三份基線（裸機、FreeRTOS、按鍵）同時跑
scripts/button_test.sh # 從模擬器外部按 100 次（含抖動），紀錄在 build/sim-btn/
scripts/command_test.sh # 送 1,000 條命令，逐筆核對回應，紀錄在 build/sim-cmd/
scripts/setup_esp32c3.sh # ESP-IDF 與樂鑫的 QEMU（約 3.9 GB）。連不到 PyPI 的環境加 --github
scripts/esp32c3_build.sh # 編 ESP32-C3 的韌體到 build/esp32c3/
scripts/esp32c3_test.sh  # ESP32-C3 的三項驗收，紀錄在 build/sim-esp32c3/
scripts/esp32c3_hil.sh   # 要有板子：燒進 ESP32-C3-DevKitM-1 驗收，結果打包成 build/esp32c3-hil/*.zip
scripts/build_book.py  # 改了 docs/_src/ 之後重建教學頁；--check 只核對
ctest --test-dir build/host -R unit --output-on-failure   # 只跑單元測試
```

不需要設環境變數。工具在 `.tools/`，第三方原始碼在 `third_party/`，兩者都不進 git，也不要手改。

## 慣例

- 文件、註解、commit 訊息用繁體中文（台灣）；識別字用英文。
- 板子差異只放在 `board/qemu/port.c` 與 `board/blackpill/port.c`，ESP32-C3 的在 `board/esp32c3/`，其他檔案不准用 `#ifdef` 分辨板子。
- `superloop` 是裸機對照組，只修到編得過，不加功能；新功能加在 `rtos`。
- `config/FreeRTOSConfig.h` 是唯一的核心設定。負向測試用 `RTOS_CONFIG_DIR` 換掉它，不在裡面加測試用的開關。
- stack 大小一律寫 `STACK_BYTES(byte 數)`，`tests/py/test_stack_units.py` 會檢查。
- `event_emit()` 可以從任何 task 呼叫，不能在中斷裡呼叫。它只把一行放進緩衝區，由 log task 送；緩衝區滿了就丟掉並跳號，不等待。
- 按鍵的訊息經過 `app/link.c`，`BUTTON_NOTIFY` 切換 queue（預設）與 task notification。只有「叫醒」、不在乎內容與次數時才考慮 notification（D15）。
- 一次要送好幾行、但不急的 task（命令、狀態回報），送之前先呼叫 `log_wait_room()`；要準時的 task 不能用。
- 收命令走 USART1 中斷 → stream buffer → `app/command.c`，解析在純邏輯的 `app/cmdline.c`。掉字的地方要放記號（D17）。stream buffer 只准一個人放、一個人拿。
- `scripts/commands.py` 照 `docs/protocol.md` 自己算應得的回應，不和韌體共用程式；改命令時兩邊都要改。
- 有送命令的測試，毫秒數每次不同，只比內容與順序；沒有送命令的仍然要逐字相同。
- 保護共用的東西用 mutex，不用 binary semaphore；binary semaphore 只用來通知。
- 韌體 `inversion`（`app/inversion.c`）是優先權反轉的實驗，和 `rtos` 分開，Step 9 要在板子上跑。
- task 的優先權集中在 `app/app_tasks.h`；對照組的開關集中在 `app/experiment.h`，預設值就是主程式，測試用 `EXTRA_DEFINES` 改。要比較的兩組之間只能差一個；兩組共同的壓力條件（例如把 queue 縮小、把處理的人擋住）可以有好幾個。
- ESP32-C3 燒進板子的和 QEMU 跑的是同一個檔案，韌體裡不分辨是不是模擬器（D19）。它的 QEMU 讀腳位永遠是 0，等於一直按著 BOOT。
- 板上的 DTR／RTS 一次要兩條一起改（`SerialBoard.lines()`），分兩次會變成重置或按鍵。
- 改了 `scripts/esp32c3_hil.py`，跑 `tests/hil/`（假的板子和人）與 `tests/sh/test_hil_qemu.sh`（QEMU 當板子，真的用 esptool 燒錄）。
- 出事一律走 `app/fault.c`，直接輪詢 UART，不能用 queue、不能等鎖。`app/fault_trigger.c` 只給測試用。
- 一個函式的區域變數不能超過 128 bytes（`board/stack_guard.h` 的護欄大小），編譯時會擋。大的陣列用 `static`。
- `app/` 同時給 STM32 與 ESP32-C3 用，不能直接引用 `stm32f4xx.h`（`fault.c`、`fault_trigger.c` 除外，前者只編進 STM32，後者平常不編那一段）。ESP-IDF 寫法不同的地方改在 `board/esp32c3/compat/`，差異表在 `docs/esp32c3.md`（D18）。
- 在 `rtos` 加新的 `app/*.c` 時，`cmake/firmware.cmake` 與 `esp32c3/main/CMakeLists.txt` 都要加；改核心設定時，也要看 `esp32c3/sdkconfig.defaults`。
- 改 UART 格式時，先改 `docs/protocol.md` 和測試，再改 `app/proto.c` 與 `scripts/check_log.py`。
- 測試先寫，而且要看它紅過一次。
- `docs/baseline.md` 只能往後加，不改舊數字。
- 沒有在板子上跑過的東西，不能寫成「在板子上可用」。QEMU 的時間數字不能拿來和實機比。
- 警告視為錯誤，第三方標頭除外。

## 流程

- Step 10 與 15 拆成 `a`（QEMU）與 `b`（上板）兩個 PR，規則在 ROADMAP 4.1 節。
- 一個 step＝branch `step-N`＝一個 PR，標題 `step-N: <一句話目標>`。合併照 `step-execution`：自審修正後直接用 merge commit 合併；要板子才能驗的，先問使用者。
- 執行 step 用 `step-execution` skill：<https://github.com/poyilee1030/mySkills>。
- PR 描述要有驗收證據與「自審結果」。

## 教學頁

- 模板在 `docs/_src/`，`docs/*.html` 由 `scripts/build_book.py` 產生，不要手改。
- 節錄用內容定位，建置時逐字從原始檔取出。每章開頭的 `rev` 在 PR 期間是 `WORK`，合併後改成 merge commit，之後那一章就不再跟著程式變。
- 終端輸出由 `docs/_src/stepNN_record.sh` 實跑錄下，不手寫。
- 讀者假設：會 C，沒用過 FreeRTOS，不熟 Cortex-M 的中斷與暫存器。這是推測，使用者還沒回答過。

## QEMU 的坑

- 這塊板子的 loader 不收二進位檔（QEMU 把 `ram_size` 設成 0），要用 Intel HEX。
- 載入 `.elf` 會在紀錄裡留下一堆 `rejected` 的 flash 寫入，改載 `.bin`。
- 按鍵邊緣從外部注入：`sim_test.sh` 設 `SIM_INJECT=1`，由 `scripts/inject_edges.py` 做。它借用 TIM4 當鬧鐘，所以韌體不能用 TIM4；TIM5 是量 CPU 使用率的微秒計數。EXTI 兩種邊緣都會進中斷，ISR 要檢查 `EXTI->PR`。
- 想看每一次進中斷，設 `SIM_TRACE=int`，紀錄在該次輸出目錄的 `qemu.log`。輸出很大，要先過濾再看。
- 計時器模型和真的晶片不同：`CNT` 不會在 `ARR` 歸零，計數頻率固定 1 GHz。
- UART 收字不花時間，也不會漏：上一個字還沒拿走，下一個就在外面等。所以硬體溢位（ORE）在這裡測不到。
- 核心有沒有真的在切換 task，看 `-d int`：例外 11 是 SVC、14 是 PendSV、15 是 SysTick。
- 監控介面的 `xp /1wx 位址` 讀得到 SysTick、NVIC 這些 CPU 內部暫存器，不必改韌體。
- ESP32-C3：設 `SIM_BOARD=esp32c3` 用同一支 `sim_test.sh`，它會替判定加上 `--esp-idf`。它沒有模擬 GPIO、stack 護欄與切換 CPU 頻率，看門狗預設關掉（`SIM_WATCHDOG=1` 打開）。
