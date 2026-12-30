scripts/sim_test.sh >/dev/null
for dir in build/sim build/sim-rtos; do
    echo "== $dir"
    grep -E '^\$[0-9]+,(99[0-9]|10[0-4][0-9]),' $dir/uart.log
done
