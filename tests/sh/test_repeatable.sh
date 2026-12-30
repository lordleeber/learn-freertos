#!/usr/bin/env bash
# 同一個韌體跑兩次，UART 輸出必須逐字相同。不同代表模擬裡混進了真實時間，基線就不能拿來比。
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
WORK=$(mktemp -d)
trap 'rm -rf -- "$WORK"' EXIT

"$ROOT/scripts/sim_test.sh" "$WORK/a" >/dev/null
"$ROOT/scripts/sim_test.sh" "$WORK/b" >/dev/null
[[ -s $WORK/a/uart.log ]]
cmp "$WORK/a/uart.log" "$WORK/b/uart.log"
echo "兩次的 UART 輸出相同（$(wc -l <"$WORK/a/uart.log") 行）"
