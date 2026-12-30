#!/usr/bin/env bash
# 錄第 7 步教學頁的指令與輸出，用法見 record_lib.sh。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/record_lib.sh"

run inversion <<'C'
tests/sh/test_inversion.sh
C
run round_sem <<'C'
cmake --preset qemu -B build/lab -DEXTRA_DEFINES='SHARE_USE_MUTEX=0' >/dev/null
cmake --build build/lab --target inversion >/dev/null
SIM_FIRMWARE=build/lab/inversion.bin SIM_UNTIL_MS=1000 \
    scripts/sim_test.sh build/lab/sim --inversion yes | tail -4
sed -n 2,9p build/lab/sim/uart.log
C
run round_mutex <<'C'
cmake --preset qemu >/dev/null && cmake --build --preset qemu >/dev/null
SIM_FIRMWARE=build/qemu/inversion.bin SIM_UNTIL_MS=1000 \
    scripts/sim_test.sh build/lab/sim2 --inversion no | tail -4
sed -n 2,9p build/lab/sim2/uart.log
C
run uart <<'C'
tests/sh/test_uart_blocking.sh
C
