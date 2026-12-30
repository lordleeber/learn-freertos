#!/usr/bin/env bash
# 兩個 LED 各自一個 task，阻塞工作在低優先權的 task。每一組只改一個地方，其他完全相同：
#   base    主程式
#   nowork  關掉阻塞工作：LED 的切換次數要和 base 一樣
#   high    阻塞工作的優先權調到最高：LED 會晚，而且每一次都要能用阻塞工作解釋
#   until   LED 0 的 task 每圈多花 2 ms（模擬板子送一行 UART 的時間），仍用 xTaskDelayUntil：要準時
#   delay   同上，但改用 vTaskDelay：每圈晚 2 ms，越積越多
#   delay0  vTaskDelay，但不多花那 2 ms：在 QEMU 看不出差別
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

# 每一種只改一個編譯選項；base 直接用已經編好的主程式
declare -A DEFS=(
    [nowork]='WORK_ENABLED=0' [high]='WORK_PRIO=(configMAX_PRIORITIES-1)'
    [until]='LED0_BODY_MS=2' [delay]='LED0_BODY_MS=2;LED0_USE_VTASKDELAY=1' [delay0]='LED0_USE_VTASKDELAY=1'
)
# 收到 61 秒，只算前 60 秒，每一組的次數才能直接比
simulate() { # <名稱>
    local bin=$ROOT/build/qemu/rtos.bin
    if [[ -n ${DEFS[$1]:-} ]]; then
        build_variant "$1" rtos "-DEXTRA_DEFINES=${DEFS[$1]}"
        bin=$WORK/$1/rtos.bin
    fi
    SIM_FIRMWARE=$bin SIM_UNTIL_MS=61000 "$ROOT/scripts/sim_test.sh" "$WORK/$1.sim" >"$WORK/$1.raw" 2>&1 --beat-ms 500 ||
        [[ $? == 1 ]] || { cat "$WORK/$1.raw" >&2; fail "$1：模擬沒有跑完"; } # 1 是判定不通過，下面會用各自的標準再判一次
}
pids=()
for name in base "${!DEFS[@]}"; do simulate "$name" & pids+=($!); done
for pid in "${pids[@]}"; do wait "$pid"; done

judge() { # <名稱> [額外的判定參數...]：結果留在 $WORK/<名稱>.out
    python3 "$ROOT/scripts/check_log.py" "$WORK/$1.sim/uart.log" --gpio-log "$WORK/$1.sim/qemu.log" \
        --led-ms 200,700 --count-ms 60000 "${@:2}" >"$WORK/$1.out"
}
expect_pass() { judge "$@" || { cat "$WORK/$1.out" >&2; fail "$1：應該通過"; }; }
expect_line() { grep -q -- "$2" "$WORK/$1.out" || { cat "$WORK/$1.out" >&2; fail "$1：找不到「$2」"; }; }

expect_pass base --beat-ms 500
expect_line base '^LED 0 應切換 300 次，紀錄 300 次，暫存器寫入 300 次，最多晚 0 ms$'
expect_line base '^LED 1 應切換 85 次，紀錄 85 次，暫存器寫入 85 次，最多晚 0 ms$'
expect_pass nowork --beat-ms 500
grep -q WORK "$WORK/base.sim/uart.log" || fail "base 沒有做阻塞工作"
if grep -q WORK "$WORK/nowork.sim/uart.log"; then fail "nowork 還是做了阻塞工作"; fi
cmp <(grep 應切換 "$WORK/base.out") <(grep 應切換 "$WORK/nowork.out") || fail "阻塞工作開或關，LED 的次數不同"

# 對照組一：優先權。不容許被拖慢時要失敗；容許時要通過，代表每一次晚都對得上阻塞工作
if judge high; then fail "high：阻塞工作優先權最高，LED 卻完全準時"; fi
expect_pass high --late-in-work
# 對照組二：等待的方式
expect_pass until
if judge delay; then fail "delay：用 vTaskDelay 卻沒有漂移"; fi
expect_line delay '^LED 0 半週期 .*最小 202／中位 202／最大 202 ms$'
expect_line delay '^LED 1 應切換 85 次，紀錄 85 次，暫存器寫入 85 次，最多晚 0 ms$' # 沒改到的 LED 不受影響
expect_pass delay0

for name in base nowork high until delay delay0; do
    echo "== $name　${DEFS[$name]:-（主程式）}"
    grep '^LED' "$WORK/$name.out"
done
