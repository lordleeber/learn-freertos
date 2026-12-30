cmake --preset qemu -B build/lab -DEXTRA_DEFINES='FAULT_TRIGGER=FAULT_CPU' >/dev/null
cmake --build build/lab --target rtos >/dev/null
SIM_FIRMWARE=build/lab/rtos.bin SIM_UNTIL_MS=2000 \
    scripts/sim_test.sh build/lab/sim --expect-fault CPU:culprit | tail -1
tail -3 build/lab/sim/uart.log
PC=$(grep -o 'REGS,[0-9a-f]*' build/lab/sim/uart.log | cut -d, -f2)
.tools/arm-none-eabi-gcc/bin/arm-none-eabi-addr2line -f -s -e build/lab/rtos.elf 0x$PC
