# CLAUDE.md

給 agent 與新 session 的入口。規劃與規則在 `ROADMAP.md`，衝突時以本檔為準。

## 指令

```bash
scripts/setup.sh       # 第一次，或換了釘住的版本之後
scripts/test_all.sh    # 編 host、qemu、blackpill，跑全部 [PC] 測試；送 PR 前一定要過
scripts/sim_test.sh    # 只跑裸機基線，紀錄在 build/sim/
scripts/rtos_test.sh   # 只跑 FreeRTOS 韌體，紀錄在 build/sim-rtos/
scripts/build_book.py  # 改了 docs/_src/ 之後重建教學頁；--check 只核對
ctest --test-dir build/host -R unit --output-on-failure   # 只跑單元測試
```

不需要設環境變數。工具在 `.tools/`，第三方原始碼在 `third_party/`，兩者都不進 git，也不要手改。

## 慣例

- 文件、註解、commit 訊息用繁體中文（台灣）；識別字用英文。
- 板子差異只放在 `board/qemu/port.c` 與 `board/blackpill/port.c`，其他檔案不准用 `#ifdef` 分辨板子。
- `superloop` 是裸機對照組，只修到編得過，不加功能；新功能加在 `rtos`。
- `config/FreeRTOSConfig.h` 是唯一的核心設定。負向測試用 `RTOS_CONFIG_DIR` 換掉它，不在裡面加測試用的開關。
- stack 大小一律寫 `STACK_BYTES(byte 數)`，`tests/py/test_stack_units.py` 會檢查。
- `event_emit()` 可以從任何 task 呼叫，不能在中斷裡呼叫。
- task 的優先權集中在 `app/app_tasks.h`；對照組的開關集中在 `app/experiment.h`，預設值就是主程式，測試用 `EXTRA_DEFINES` 一次改一個。
- 改 UART 格式時，先改 `docs/protocol.md` 和測試，再改 `app/proto.c` 與 `scripts/check_log.py`。
- 測試先寫，而且要看它紅過一次。
- `docs/baseline.md` 只能往後加，不改舊數字。
- 沒有在板子上跑過的東西，不能寫成「在板子上可用」。QEMU 的時間數字不能拿來和實機比。
- 警告視為錯誤，第三方標頭除外。

## 流程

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
- 按鍵邊緣可以從外部注入：開 `-qtest`，送 `set_irq_in /machine/soc/syscfg unnamed-gpio-in <腳位> <0|1>`。Step 5 會用到；EXTI 兩種邊緣都會觸發，ISR 要檢查 `EXTI->PR`。
- 核心有沒有真的在切換 task，看 `-d int`：例外 11 是 SVC、14 是 PendSV、15 是 SysTick。
- 監控介面的 `xp /1wx 位址` 讀得到 SysTick、NVIC 這些 CPU 內部暫存器，不必改韌體。
