#!/usr/bin/env bash
# 錄第 8 步教學頁的指令與輸出，用法見 record_lib.sh。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/record_lib.sh"

run compare <<'C'
cmake --preset qemu >/dev/null && cmake --build --preset qemu >/dev/null
tests/sh/test_button_notify.sh
C
run burst <<'C'
SIM_FIRMWARE=build/qemu/burst_notify.bin SIM_UNTIL_MS=400 \
    scripts/sim_test.sh build/lab/notify --burst newest | tail -2
sed -n 2,5p build/lab/notify/uart.log
SIM_FIRMWARE=build/qemu/burst_queue.bin SIM_UNTIL_MS=400 \
    scripts/sim_test.sh build/lab/queue --burst all | tail -2
sed -n 2,7p build/lab/queue/uart.log
C
