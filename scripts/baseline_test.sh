#!/usr/bin/env bash
# 同時跑三份基線：裸機、FreeRTOS 韌體、FreeRTOS 按鍵，再照順序印出結果。
#
# 用法：scripts/baseline_test.sh [放紀錄的目錄]        預設 build，底下是 sim、sim-rtos、sim-btn
# 結束碼：0 全部通過；1 有一項沒通過；130／143 被 Ctrl-C／SIGTERM 中斷
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
OUT=${1:-build}

LOG=$(mktemp -d)
declare -A name=([sim]=裸機基線 [rtos]="FreeRTOS 韌體" [button]="FreeRTOS 按鍵") pid=()
declare -A dir=([sim]=sim [rtos]=sim-rtos [button]=sim-btn)
# 中途結束時，等背景的模擬自己收乾淨才走。背景工作收不到 Ctrl-C，所以每一項自成一組，整組送 SIGTERM
stop() {
    local code=$? p
    trap - EXIT INT TERM
    for p in "${pid[@]}"; do kill -TERM -- "-$p" 2>/dev/null || true; done
    wait || true
    for p in "${pid[@]}"; do
        for _ in {1..60}; do kill -0 -- "-$p" 2>/dev/null || break; sleep 0.1; done
    done
    rm -rf -- "$LOG"
    exit "$code"
}
trap stop EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

for t in sim rtos button; do
    setsid "scripts/${t}_test.sh" "$OUT/${dir[$t]}" >"$LOG/$t" 2>&1 &
    pid[$t]=$!
done
code=0
for t in sim rtos button; do
    wait "${pid[$t]}" || code=1
    unset "pid[$t]"
    echo "== ${name[$t]}"
    cat "$LOG/$t"
done
((code == 0)) || echo "baseline_test: 基線沒有通過"
exit "$code"
