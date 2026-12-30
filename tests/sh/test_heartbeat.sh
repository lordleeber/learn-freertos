#!/usr/bin/env bash
# 心跳韌體在 QEMU 跑 60 秒模擬時間：120 ±1 筆，間隔 500 ms，序號連續；兩次輸出逐字相同。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

"$ROOT/scripts/rtos_test.sh" "$WORK/b" >"$WORK/report_b" 2>&1 &
again=$!
"$ROOT/scripts/rtos_test.sh" "$WORK/a" | tee "$WORK/report"
grep -q '^心跳 1\(19\|20\|21\) 筆' "$WORK/report" || fail "心跳不是 120 ±1 筆"
wait "$again" || { cat "$WORK/report_b" >&2; fail "第二次沒有通過"; }
diff "$WORK/a/uart.log" "$WORK/b/uart.log" >"$WORK/diff" || { head -n 20 "$WORK/diff" >&2; fail "兩次的 UART 輸出不同"; }
echo "兩次的 UART 輸出相同（$(wc -l <"$WORK/a/uart.log") 行）"
