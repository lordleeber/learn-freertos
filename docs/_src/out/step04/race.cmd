for fw in emit_race_nolock emit_race; do
    echo "== $fw"
    SIM_FIRMWARE=build/qemu/$fw.bin SIM_UNTIL_MS=5 \
        scripts/sim_test.sh build/lab/$fw --min-race 1 >/dev/null
    grep -B1 -A1 'RACE,1,2\*' build/lab/$fw/uart.log
done
