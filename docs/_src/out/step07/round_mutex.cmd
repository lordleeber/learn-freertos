cmake --preset qemu >/dev/null && cmake --build --preset qemu >/dev/null
SIM_FIRMWARE=build/qemu/inversion.bin SIM_UNTIL_MS=1000 \
    scripts/sim_test.sh build/lab/sim2 --inversion no | tail -4
sed -n 2,9p build/lab/sim2/uart.log
