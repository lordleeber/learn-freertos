#!/usr/bin/env bash
# ESP32-C3 韌體在樂鑫 QEMU 的驗收，用的是和 STM32 同一支 check_log.py。先執行 scripts/esp32c3_build.sh。
#   task   60 秒：心跳、兩個 LED、阻塞工作、狀態回報，規定和 scripts/rtos_test.sh 相同
#   queue  連續送好幾筆而且處理得慢，一筆都不能少
#   uart   1,000 條命令，1,000 個回應逐筆相符
#
# 用法：scripts/esp32c3_test.sh [輸出目錄]        預設 build/sim-esp32c3，底下各有一個子目錄
# 結束碼：0 三項都通過；1 有一項沒通過；130／143 被 Ctrl-C／SIGTERM 中斷
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
OUT=${1:-$ROOT/build/sim-esp32c3}
BIN=$ROOT/build/esp32c3
mkdir -p "$OUT"
export SIM_BOARD=esp32c3

"$ROOT/scripts/commands.py" --seed 1 --count 1000 --json "$OUT/commands.json"
pid=()
# 中途結束時，等背景的模擬自己收乾淨才走，做法同 baseline_test.sh
stop() {
    local code=$? p
    trap - EXIT INT TERM
    for p in "${pid[@]}"; do kill -TERM -- "-$p" 2>/dev/null || true; done
    wait || true
    for p in "${pid[@]}"; do
        for _ in {1..60}; do kill -0 -- "-$p" 2>/dev/null || break; sleep 0.1; done
    done
    exit "$code"
}
trap stop EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

sim() { # <名稱> <韌體> <跑到第幾毫秒> <判定參數...>
    SIM_FIRMWARE=$BIN/$2.bin SIM_UNTIL_MS=$3 setsid "$ROOT/scripts/sim_test.sh" "$OUT/$1" "${@:4}" >"$OUT/$1.out" 2>&1 &
    pid+=($!)
}
sim task rtos 60050 --beat-ms 500 --led-ms 200,700 --count-ms 60000 --min-status 12
sim queue burst 5000 --burst all
SIM_COMMANDS=$OUT/commands.json sim uart rtos 0 --commands "$OUT/commands.json" --led-ms 200,700 --beat-ms 500

code=0
for name in task queue uart; do
    wait "${pid[0]}" || code=1
    pid=("${pid[@]:1}")
    echo "== $name"
    cat "$OUT/$name.out"
done
exit "$code"
