cmake --preset qemu -B build/lab -DEXTRA_DEFINES='SHARE_USE_MUTEX=0' >/dev/null
cmake --build build/lab --target inversion >/dev/null
SIM_FIRMWARE=build/lab/inversion.bin SIM_UNTIL_MS=1000 \
    scripts/sim_test.sh build/lab/sim --inversion yes | tail -4
sed -n 2,9p build/lab/sim/uart.log
