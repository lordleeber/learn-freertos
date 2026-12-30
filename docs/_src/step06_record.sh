#!/usr/bin/env bash
# 錄第 6 步教學頁的指令與輸出，用法見 record_lib.sh。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/record_lib.sh"

for board in qemu blackpill; do
    cmake --preset $board >/dev/null && cmake --build --preset $board >/dev/null
done
run faults <<'C'
cmake --preset qemu >/dev/null && cmake --build --preset qemu >/dev/null
tests/sh/test_faults.sh
C
run cpu <<'C'
cmake --preset qemu -B build/lab -DEXTRA_DEFINES='FAULT_TRIGGER=FAULT_CPU' >/dev/null
cmake --build build/lab --target rtos >/dev/null
SIM_FIRMWARE=build/lab/rtos.bin SIM_UNTIL_MS=2000 \
    scripts/sim_test.sh build/lab/sim --expect-fault CPU:culprit | tail -1
tail -3 build/lab/sim/uart.log
PC=$(grep -o 'REGS,[0-9a-f]*' build/lab/sim/uart.log | cut -d, -f2)
.tools/arm-none-eabi-gcc/bin/arm-none-eabi-addr2line -f -s -e build/lab/rtos.elf 0x$PC
C
run status <<'C'
cmake --preset blackpill >/dev/null && cmake --build --preset blackpill >/dev/null
scripts/rtos_test.sh | sed -n '/^狀態回報/,/^結果/p'
C
run lines <<'C'
grep -m 3 -E 'STAT|TASK' build/sim-rtos/uart.log
C
