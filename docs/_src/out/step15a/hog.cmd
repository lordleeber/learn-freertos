mkdir -p build/lab
echo '[["h", ["-"]]]' >build/lab/hog.json
SIM_BOARD=esp32c3 SIM_WATCHDOG=1 SIM_FIRMWARE=build/esp32c3/trouble.bin \
    SIM_COMMANDS=build/lab/hog.json SIM_UNTIL_MS=7100 \
    scripts/sim_test.sh build/lab/hog --esp-idf --beat-ms 500 | tail -1
sed -n '/RSP/,$p' build/lab/hog/uart.log | tr -d '\r' | grep -vE '0x|^$'
