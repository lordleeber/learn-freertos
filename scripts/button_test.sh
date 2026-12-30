#!/usr/bin/env bash
# FreeRTOS 韌體的按鍵驗收：從模擬器外部按 100 次（含抖動與雜訊），一次都不能漏，也不能多。
# 同一份按鍵時間表，裸機版漏 12 次：SIM_PRESSES=100 scripts/sim_test.sh build/sim100
#
# 用法：scripts/button_test.sh [輸出目錄]        預設 build/sim-btn
# SIM_BOUNCE=0 可以關掉抖動。結束碼同 sim_test.sh。
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
OUT=${1:-$ROOT/build/sim-btn}

SIM_FIRMWARE=$ROOT/build/qemu/rtos.bin SIM_INJECT=1 SIM_BOUNCE=${SIM_BOUNCE:-1} SIM_PRESSES=${SIM_PRESSES:-100} \
    "$ROOT/scripts/sim_test.sh" "$OUT" --presses "$OUT/presses.json" --edges "$OUT/edges.json" \
    --led-ms 200,700 --beat-ms 500
