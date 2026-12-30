#!/usr/bin/env bash
# 錄第 10a 步教學頁的指令與輸出，用法見 record_lib.sh。
# 命令什麼時候送到看的是真實時間，所以重錄之後毫秒數與丟掉的字數會不同，章裡引用的數字要跟著改。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/record_lib.sh"

run try <<'C'
cmake --preset qemu >/dev/null && cmake --build --preset qemu >/dev/null
mkdir -p build/lab
scripts/commands.py --text help 'led 100' 'led 5' hepl --json build/lab/try.json
SIM_FIRMWARE=build/qemu/rtos.bin SIM_COMMANDS=build/lab/try.json SIM_UNTIL_MS=0 \
    scripts/sim_test.sh build/lab/try --beat-ms 500 | tail -1
grep -E 'HELP|RSP|RATE|LED,0' build/lab/try/uart.log
C
run thousand <<'C'
scripts/command_test.sh | tail -3
C
run fuzz <<'C'
cmake --preset host >/dev/null && cmake --build --preset host >/dev/null
build/host/tests/test_cmdline | grep -E '亂數|random'
C
run glue <<'C'
cmake -S . -B build/lab/nomark -G Ninja -DBOARD=qemu -DCMAKE_TOOLCHAIN_FILE=$PWD/cmake/arm-none-eabi.cmake \
    '-DEXTRA_DEFINES=RX_MARK_GAP=0;RX_BUF_BYTES=16;WORK_PRIO=(PRIO_COMMAND+1)' >/dev/null
cmake --build build/lab/nomark --target rtos >/dev/null
scripts/commands.py --flood --count 2000 --json build/lab/flood.json
SIM_FIRMWARE=build/lab/nomark/rtos.bin SIM_COMMANDS=build/lab/flood.json SIM_WINDOW=0 SIM_UNTIL_MS=0 \
    scripts/sim_test.sh build/lab/glue --beat-ms 500 | grep '^UART'
grep -E 'RSP,[0-9]+,OK,led,[0-9]{1,3}\*' build/lab/glue/uart.log | sed -n 1,3p
C
run scenarios <<'C'
tests/sh/test_commands.sh
C
sed -i "s#^.*/tests/unit/#tests/unit/#" "$OUT/fuzz.txt" # 前面是這台機器的路徑，讀者看到的會不同
