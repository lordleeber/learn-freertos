cmake --preset qemu -B build/lab -DEXTRA_DEFINES='WORK_PRIO=(configMAX_PRIORITIES-1)' >/dev/null
cmake --build build/lab --target rtos >/dev/null
SIM_FIRMWARE=build/lab/rtos.bin SIM_UNTIL_MS=61000 \
    scripts/sim_test.sh build/lab/sim --led-ms 200,700 --count-ms 60000 --late-in-work
grep -E '^\$[0-9]+,(99[0-9]|1[0-2][0-9][0-9]),' build/lab/sim/uart.log
