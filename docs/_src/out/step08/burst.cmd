SIM_FIRMWARE=build/qemu/burst_notify.bin SIM_UNTIL_MS=400 \
    scripts/sim_test.sh build/lab/notify --burst newest | tail -2
sed -n 2,5p build/lab/notify/uart.log
SIM_FIRMWARE=build/qemu/burst_queue.bin SIM_UNTIL_MS=400 \
    scripts/sim_test.sh build/lab/queue --burst all | tail -2
sed -n 2,7p build/lab/queue/uart.log
