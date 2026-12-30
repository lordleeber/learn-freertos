#!/usr/bin/env bash
# 送 UART 不能拖慢別人。QEMU 送字不花時間，所以讓每個字都花 87 微秒，和板子的 115200 一樣慢。
# 以前「誰要送誰就自己等」的做法，在這裡 LED 會晚 1 ms、心跳的間隔會差到 3 ms。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

run() { # <名稱> <編譯選項>；結束碼寫進 $WORK/<名稱>.code
    local code=0
    build_variant "$1" rtos "-DEXTRA_DEFINES=UART_CHAR_US=87;$2"
    SIM_FIRMWARE=$WORK/$1/rtos.bin SIM_UNTIL_MS=61000 "$ROOT/scripts/sim_test.sh" "$WORK/$1.sim" \
        --led-ms 200,700 --count-ms 60000 --beat-ms 500 --min-status 12 >"$WORK/$1.out" 2>&1 || code=$?
    echo "$code" >"$WORK/$1.code"
}
run slow '' &
run tiny 'LOG_BUF_BYTES=64' &
wait

(($(<"$WORK/slow.code") == 0)) || { cat "$WORK/slow.out" >&2; fail "UART 變慢之後不通過"; }
grep -E '^(LED . 應|心跳|  log)' "$WORK/slow.out"
(($(grep -c '最多晚 0 ms' "$WORK/slow.out") == 2)) || fail "LED 被 UART 拖慢了"

# 對照組：緩衝區只放得下兩三行，好幾個 task 同時送就會滿（狀態回報會等，不是它造成的）。放不下的整行丟掉，PC 端看得到少了幾號，而且沒有一行是壞的
(($(<"$WORK/tiny.code") == 1)) || { cat "$WORK/tiny.out" >&2; fail "tiny：應該判定不通過"; }
grep -q '序號不連續' "$WORK/tiny.out" || fail "tiny：丟了事件，卻沒有發現"
! grep -E '格式不對|檢查碼不符' "$WORK/tiny.out" || fail "tiny：有一行被切斷"
# 直接數模擬器記下的暫存器寫入，不看 UART 紀錄，因為 LED 的事件自己也可能是被丟掉的那一筆
led_writes() { grep -c 'GPIO[BC]: unimplemented device write (size 4, offset 0x018' "$WORK/$1.sim/qemu.log"; }
# 60 秒內至少要有：開機各寫一次，再加 300 與 85 次切換
(($(led_writes tiny) >= 2 + 300 + 85)) || fail "tiny：LED 只寫了 $(led_writes tiny) 次，緩衝區滿了，LED 不應該跟著停"
echo "緩衝區只有 64 bytes 時：$(grep -c '序號不連續' "$WORK/tiny.out") 處跳號，沒有半行，LED 照常切換"
