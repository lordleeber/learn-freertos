#!/usr/bin/env bash
# 錄第 5 步教學頁的指令與輸出，用法見 record_lib.sh。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/record_lib.sh"

cmake --preset qemu >/dev/null && cmake --build --preset qemu >/dev/null
run compare <<'C'
cmake --preset qemu >/dev/null && cmake --build --preset qemu >/dev/null
SIM_PRESSES=100 scripts/sim_test.sh build/sim100 | grep '^按鍵' | cut -c1-60
SIM_BOUNCE=0 scripts/button_test.sh | grep -E '^(按鍵|EXTI)'
C
run missed <<'C'
for dir in build/sim100 build/sim-btn; do
    echo "== $dir"
    grep -E '^\$[0-9]+,(19[89][0-9]|20[0-3][0-9]),' $dir/uart.log
done
C
run irq <<'C'
SIM_BOUNCE=0 SIM_PRESSES=10 SIM_TRACE=int scripts/button_test.sh build/sim-trace | grep '^EXTI'
echo "進入 EXTI0 中斷的次數：$(grep -c 'taking pending nonsecure exception 22$' build/sim-trace/qemu.log)"
C
run bounce <<'C'
scripts/button_test.sh
C
run checks <<'C'
tests/sh/test_button.sh
C
