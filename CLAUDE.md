# CLAUDE.md

給 agent 與新 session 的入口。規劃與規則在 `ROADMAP.md`，衝突時以本檔為準。

## 指令

```bash
scripts/setup.sh       # 第一次，或換了釘住的版本之後
scripts/test_all.sh    # 編 host、qemu、blackpill，跑全部 [PC] 測試；送 PR 前一定要過
scripts/sim_test.sh    # 只跑 QEMU 基線，紀錄在 build/sim/
ctest --test-dir build/host -R unit --output-on-failure   # 只跑單元測試
```

不需要設環境變數。工具在 `.tools/`，第三方原始碼在 `third_party/`，兩者都不進 git，也不要手改。

## 慣例

- 文件、註解、commit 訊息用繁體中文（台灣）；識別字用英文。
- 板子差異只放在 `board/qemu/port.c` 與 `board/blackpill/port.c`，其他檔案不准用 `#ifdef` 分辨板子。
- 改 UART 格式時，先改 `docs/protocol.md` 和測試，再改 `app/proto.c` 與 `scripts/check_log.py`。
- 測試先寫，而且要看它紅過一次。
- `docs/baseline.md` 只能往後加，不改舊數字。
- 沒有在板子上跑過的東西，不能寫成「在板子上可用」。QEMU 的時間數字不能拿來和實機比。
- 警告視為錯誤，第三方標頭除外。

## 流程

- 一個 step＝branch `step-N`＝一個 PR，標題 `step-N: <一句話目標>`。合併照 `step-execution`；Step 1 由使用者自己合併。
- 執行 step 用 `step-execution` skill：<https://github.com/poyilee1030/mySkills>。
- PR 描述要有驗收證據與「自審結果」。

## QEMU 的坑

- 這塊板子的 loader 不收二進位檔（QEMU 把 `ram_size` 設成 0），要用 Intel HEX。
- 載入 `.elf` 會在紀錄裡留下一堆 `rejected` 的 flash 寫入，改載 `.bin`。
- 按鍵邊緣可以從外部注入：開 `-qtest`，送 `set_irq_in /machine/soc/syscfg unnamed-gpio-in <腳位> <0|1>`。Step 5 會用到；EXTI 兩種邊緣都會觸發，ISR 要檢查 `EXTI->PR`。
