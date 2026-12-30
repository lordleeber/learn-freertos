cmake -S . -B build/lab/nomark -G Ninja -DBOARD=qemu -DCMAKE_TOOLCHAIN_FILE=$PWD/cmake/arm-none-eabi.cmake \
    '-DEXTRA_DEFINES=RX_MARK_GAP=0;RX_BUF_BYTES=16;WORK_PRIO=(PRIO_COMMAND+1)' >/dev/null
cmake --build build/lab/nomark --target rtos >/dev/null
scripts/commands.py --flood --count 2000 --json build/lab/flood.json
SIM_FIRMWARE=build/lab/nomark/rtos.bin SIM_COMMANDS=build/lab/flood.json SIM_WINDOW=0 SIM_UNTIL_MS=0 \
    scripts/sim_test.sh build/lab/glue --beat-ms 500 | grep '^UART'
grep -E 'RSP,[0-9]+,OK,led,[0-9]{1,3}\*' build/lab/glue/uart.log | sed -n 1,3p
