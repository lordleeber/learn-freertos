#!/usr/bin/env bash
# 錄第 15a 步教學頁的指令與輸出，用法見 record_lib.sh。要先執行過 scripts/setup_esp32c3.sh。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/record_lib.sh"

run accept <<'C'
scripts/esp32c3_build.sh
scripts/esp32c3_test.sh | grep -E '==|心跳|LED . 應|遺失|回應|結果'
C
run same <<'C'
cmake --preset qemu >/dev/null && cmake --build --preset qemu >/dev/null
tests/sh/test_esp32c3.sh | tail -3
C
run boot <<'C'
sed -n '1,15p' build/sim-esp32c3/task/uart.log
C
run hog <<'C'
mkdir -p build/lab
echo '[["h", ["-"]]]' >build/lab/hog.json
SIM_BOARD=esp32c3 SIM_WATCHDOG=1 SIM_FIRMWARE=build/esp32c3/trouble.bin \
    SIM_COMMANDS=build/lab/hog.json SIM_UNTIL_MS=7100 \
    scripts/sim_test.sh build/lab/hog --esp-idf --beat-ms 500 | tail -1
sed -n '/RSP/,$p' build/lab/hog/uart.log | tr -d '\r' | grep -vE '0x|^$'
C
