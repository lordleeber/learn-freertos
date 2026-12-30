#!/usr/bin/env bash
# 兩個 task 同時把 32 個 FPU 暫存器用滿，互相搶佔，算出來的總和都要正確。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

run() { # <韌體> <輸出目錄>
    SIM_FIRMWARE=$1 SIM_UNTIL_MS=2000 "$ROOT/scripts/sim_test.sh" "$2" --min-fpu 20
}

run "$ROOT/build/qemu/fpu_test.bin" "$WORK/good"

# 對照組：關掉 CPU 自動保存 FPU 暫存器的功能，同一個判定必須抓得到算錯
build_variant broken fpu_test -DEXTRA_DEFINES=FPU_BREAK_CONTEXT
if run "$WORK/broken/fpu_test.bin" "$WORK/bad" >"$WORK/bad.out" 2>&1; then
    fail "關掉 FPU 自動保存之後還是通過，代表這個測試測不到互相污染"
fi
grep -q '浮點總和不對' "$WORK/bad.out" || { cat "$WORK/bad.out" >&2; fail "失敗了，但不是因為算錯"; }
echo "對照組（關掉自動保存）：有 $(grep -c '浮點總和不對' "$WORK/bad.out") 筆算錯，判定抓得到"
