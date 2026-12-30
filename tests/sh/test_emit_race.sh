#!/usr/bin/env bash
# 兩個 task 搶著送事件：每一行都要完整，序號要連續。拿掉保護的對照組必須壞掉，才代表測得到。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

run() { # <韌體名稱>
    SIM_FIRMWARE=$ROOT/build/qemu/$1.bin SIM_UNTIL_MS=50 "$ROOT/scripts/sim_test.sh" "$WORK/$1" --min-race 45
}

run emit_race
if run emit_race_nolock >"$WORK/bad.out" 2>&1; then
    fail "拿掉保護之後還是通過，代表這個測試測不到兩行混在一起"
fi
grep -Eq '格式不對|檢查碼不符|序號不連續' "$WORK/bad.out" ||
    { tail -n 5 "$WORK/bad.out" >&2; fail "失敗了，但不是因為兩行混在一起"; }
echo "對照組（沒有保護）：$(grep -Ec '格式不對|檢查碼不符|序號不連續' "$WORK/bad.out") 處錯誤，判定抓得到"
