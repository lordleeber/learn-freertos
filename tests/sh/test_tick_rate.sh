#!/usr/bin/env bash
# SysTick 的重載值要等於 HCLK / 1000 - 1。
# 韌體的毫秒數就是 tick，時脈填錯時整份紀錄會一起變快或變慢，光看 UART 看不出來，
# 所以從 QEMU 的監控介面直接讀暫存器，和模擬器固定的 168 MHz 比。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

# read_reload <韌體> <開機後等幾秒>
read_reload() {
    { sleep "$2"; echo 'xp /1wx 0xe000e014'; echo quit; } |
        timeout -k 2 20 "$ROOT/.tools/qemu-arm/bin/qemu-system-arm" -M olimex-stm32-h405 \
            -kernel "$ROOT/build/qemu/$1.bin" -icount shift=3,align=off,sleep=off \
            -display none -serial null -monitor stdio 2>&1 |
        sed -n 's/.*e000e014: *\(0x[0-9a-f]*\).*/\1/p'
}

for fw in superloop rtos; do
    # 電腦忙的時候，QEMU 可能還沒跑到設定 SysTick 的地方，這時讀到 0，等久一點再試
    for wait_s in 0.5 2 8; do
        value=$(read_reload "$fw" "$wait_s")
        ((value == 0)) || break
    done
    [[ -n $value ]] || fail "$fw：讀不到 SysTick 的重載值"
    ((value == 168000000 / 1000 - 1)) || fail "$fw：重載值是 $((value))，應為 $((168000000 / 1000 - 1))"
    echo "$fw：SysTick 重載值 $((value))，每 1 ms 一次 tick"
done
