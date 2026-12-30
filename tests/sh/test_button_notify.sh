#!/usr/bin/env bash
# 按鍵的訊息改走 task notification：什麼時候夠用，什麼時候會丟內容。同一份程式，只切換 BUTTON_NOTIFY。
#   burst_queue／burst_notify   每批連續送 5 筆，處理的人很慢：queue 一筆不少，notification 只留得住最新的
#   notify_idle   真的按鍵路徑，處理得很快：按 100 次（含抖動），看不出和 queue 的差別
#   queue_slow    阻塞工作比 button task 急，每次擋住它 50 ms：中斷收下的邊緣，每一個都有處理到
#   notify_slow   同上，改用 notification：有些邊緣被蓋掉，沒有人處理
# 最後比較兩個版本用掉的記憶體。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
SIZE=$ROOT/.tools/arm-none-eabi-gcc/bin/arm-none-eabi-size

run() { # <名稱> <編譯選項> <按幾次> [判定參數...]；結束碼寫進 $WORK/<名稱>.code
    local name=$1 presses=$3 code=0
    build_variant "$name" rtos "-DEXTRA_DEFINES=$2"
    SIM_FIRMWARE=$WORK/$name/rtos.bin SIM_INJECT=1 SIM_BOUNCE=1 SIM_PRESSES=$presses \
        "$ROOT/scripts/sim_test.sh" "$WORK/$name.sim" --edges "$WORK/$name.sim/edges.json" "${@:4}" >"$WORK/$name.out" 2>&1 || code=$?
    echo "$code" >"$WORK/$name.code"
}
SLOW='WORK_PRIO=(PRIO_BUTTON+1)'
run notify_idle 'BUTTON_NOTIFY=1' 100 --presses "$WORK/notify_idle.sim/presses.json" --led-ms 200,700 --beat-ms 500 &
run queue_slow "BUTTON_NOTIFY=0;$SLOW" 100 &
run notify_slow "BUTTON_NOTIFY=1;$SLOW" 100 &
burst() { # <名稱> <all|newest>
    SIM_FIRMWARE=$ROOT/build/qemu/$1.bin SIM_UNTIL_MS=2010 "$ROOT/scripts/sim_test.sh" "$WORK/$1.sim" --burst "$2" >"$WORK/$1.out" 2>&1 ||
        { cat "$WORK/$1.out" >&2; fail "$1：不通過"; }
}
wait
for kind in 'burst_queue all' 'burst_notify newest'; do
    burst $kind
    echo "== ${kind% *}"
    grep '^連續' "$WORK/${kind% *}.out"
done

show() { sed -n 's/^\(按鍵 [^[]*次\).*/\1/p; /^EXTI/p' "$WORK/$1.out"; }
for name in notify_idle queue_slow notify_slow; do
    echo "== $name"
    show "$name"
    echo "韌體認定按下 $(grep -c ',BTN,1' "$WORK/$name.sim/uart.log") 次、放開 $(grep -c ',BTN,0' "$WORK/$name.sim/uart.log") 次"
done
for name in notify_idle queue_slow; do
    [[ $(<"$WORK/$name.code") == 0 ]] || { tail -n 20 "$WORK/$name.out" >&2; fail "$name：應該通過"; }
done
grep -q '^按鍵 100 次，收到 100 次，漏接 0 次$' "$WORK/notify_idle.out" || fail "notify_idle：沒有全部收到"
[[ $(<"$WORK/notify_slow.code") == 1 ]] || { cat "$WORK/notify_slow.out" >&2; fail "notify_slow：應該有邊緣沒人處理"; }
# 看最後一次回報：差一個可能只是還沒輪到，差兩個以上才是真的被蓋掉
IFS=, read -r _ _ _ accepted _ _ handled _ < <(grep ',EXTI,' "$WORK/notify_slow.sim/uart.log" | tail -n 1)
((accepted - handled >= 2)) || fail "notify_slow：收下 $accepted 個邊緣，處理了 $handled 個，看不出有被蓋掉"

echo "== 記憶體（bytes）"
memory() { # <名稱>：flash、靜態 SRAM、heap 用掉多少
    local heap
    heap=$(sed -n 's/^狀態回報.*heap 最少剩過 \([0-9]*\) bytes.*/\1/p' "$WORK/$1.out")
    "$SIZE" "$WORK/$1/rtos.elf" | awk -v h="$heap" 'NR == 2 { print $1 + $2, $2 + $3, 16384 - h }'
}
read -r qf qs qh < <(memory queue_slow)
read -r nf ns nh < <(memory notify_slow)
echo "queue：       flash $qf，靜態 SRAM $qs，heap 用掉 $qh"
echo "notification：flash $nf，靜態 SRAM $ns，heap 用掉 $nh"
((nh + ns < qh + qs)) || fail "notification 應該比較省 SRAM"
echo "notification 的 SRAM 少 $((qh + qs - nh - ns))，flash 多 $((nf - qf))"
