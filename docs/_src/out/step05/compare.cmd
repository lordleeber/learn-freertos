cmake --preset qemu >/dev/null && cmake --build --preset qemu >/dev/null
SIM_PRESSES=100 scripts/sim_test.sh build/sim100 | grep '^按鍵' | cut -c1-60
SIM_BOUNCE=0 scripts/button_test.sh | grep -E '^(按鍵|EXTI)'
