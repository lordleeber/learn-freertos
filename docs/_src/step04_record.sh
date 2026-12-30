#!/usr/bin/env bash
# 錄第 4 步教學頁的指令與輸出，用法見 record_lib.sh。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/record_lib.sh"

run base <<'C'
for board in qemu blackpill; do
    cmake --preset $board >/dev/null && cmake --build --preset $board
done
scripts/rtos_test.sh
C
keep_from base '^事件'
run compare <<'C'
scripts/sim_test.sh >/dev/null
for dir in build/sim build/sim-rtos; do
    echo "== $dir"
    grep -E '^\$[0-9]+,(99[0-9]|10[0-4][0-9]),' $dir/uart.log
done
C
run waits <<'C'
tests/sh/test_led_tasks.sh | grep -A4 -E '^== (until|delay|delay0)　' | grep -v 'LED 1'
C
run high <<'C'
cmake --preset qemu -B build/lab -DEXTRA_DEFINES='WORK_PRIO=(configMAX_PRIORITIES-1)' >/dev/null
cmake --build build/lab --target rtos >/dev/null
SIM_FIRMWARE=build/lab/rtos.bin SIM_UNTIL_MS=61000 \
    scripts/sim_test.sh build/lab/sim --led-ms 200,700 --count-ms 60000 --late-in-work
grep -E '^\$[0-9]+,(99[0-9]|1[0-2][0-9][0-9]),' build/lab/sim/uart.log
C
run race <<'C'
for fw in emit_race_nolock emit_race; do
    echo "== $fw"
    SIM_FIRMWARE=build/qemu/$fw.bin SIM_UNTIL_MS=5 \
        scripts/sim_test.sh build/lab/$fw --min-race 1 >/dev/null
    grep -B1 -A1 'RACE,1,2\*' build/lab/$fw/uart.log
done
C
