cmake --preset qemu >/dev/null && cmake --build --preset qemu >/dev/null
mkdir -p build/lab
scripts/commands.py --text help 'led 100' 'led 5' hepl --json build/lab/try.json
SIM_FIRMWARE=build/qemu/rtos.bin SIM_COMMANDS=build/lab/try.json SIM_UNTIL_MS=0 \
    scripts/sim_test.sh build/lab/try --beat-ms 500 | tail -1
grep -E 'HELP|RSP|RATE|LED,0' build/lab/try/uart.log
