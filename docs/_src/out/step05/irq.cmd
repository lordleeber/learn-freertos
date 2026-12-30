SIM_BOUNCE=0 SIM_PRESSES=10 SIM_TRACE=int scripts/button_test.sh build/sim-trace | grep '^EXTI'
echo "進入 EXTI0 中斷的次數：$(grep -c 'taking pending nonsecure exception 22$' build/sim-trace/qemu.log)"
