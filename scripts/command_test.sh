#!/usr/bin/env bash
# 命令列的 QEMU 驗收：送 1,000 條命令（對的、錯的、太長的、有怪字的都有），每一條都要有正確的回應。
#
# 用法：scripts/command_test.sh [輸出目錄]        預設 build/sim-cmd
#   CMD_COUNT   幾條命令，預設 1000
#   CMD_SEED    亂數的種子，預設 1
# 結束碼同 sim_test.sh。命令什麼時候送到看的是真實時間，所以每次的毫秒數不同；核對的是內容與順序。
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
OUT=${1:-$ROOT/build/sim-cmd}

mkdir -p "$OUT"
python3 "$ROOT/scripts/commands.py" --seed "${CMD_SEED:-1}" --count "${CMD_COUNT:-1000}" --json "$OUT/commands.json"
SIM_FIRMWARE=${SIM_FIRMWARE:-$ROOT/build/qemu/rtos.bin} SIM_COMMANDS=$OUT/commands.json SIM_UNTIL_MS=0 \
    "$ROOT/scripts/sim_test.sh" "$OUT" --commands "$OUT/commands.json" --led-ms 200,700 --beat-ms 500
