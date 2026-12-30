#!/usr/bin/env bash
# 按鍵走 EXTI → queue → task，PC 端從模擬器外部送出每一個邊緣。
#   clean     和裸機基線同一份時間表，按 100 次：要收到 100 次
#   bounce    同樣 100 次，加上抖動與雜訊：還是 100 次
#   again     bounce 再跑一次：UART 要逐字相同
#   nocheck   對照組：ISR 不檢查 EXTI->PR，上升的邊緣也被算進去，判定要抓得到
#   prio4     負向測試：EXTI0 的優先權改成 4，核心要停在 assert
#   busy      阻塞工作比 button task 急，處理的 task 常常被擋住：queue 有 8 格，撐得過去
#   tiny      同 busy，再把 queue 縮成 1 格：會丟，但一定要回報
#   held      開機前就按著：沒有邊緣、不會進中斷，還是要認得出來
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
PORT_C=$ROOT/third_party/freertos-kernel/portable/GCC/ARM_CM4F/port.c

variant() { # <名稱> <編譯選項>
    build_variant "$1" rtos "-DEXTRA_DEFINES=$2"
}
sim() { # <輸出名稱> <韌體> <判定參數...>；結束碼寫進 $WORK/<名稱>.code
    local name=$1 bin=$2 code=0
    SIM_FIRMWARE=$bin SIM_INJECT=${INJECT:-1} SIM_FIRST_MS=${START:-500} SIM_BOUNCE=${BOUNCE:-1} SIM_PRESSES=${PRESSES:-100} \
        "$ROOT/scripts/sim_test.sh" "$WORK/$name.sim" "${@:3}" >"$WORK/$name.out" 2>&1 || code=$?
    echo "$code" >"$WORK/$name.code"
}
check() { # <名稱> <預期結束碼>
    [[ $(<"$WORK/$1.code") == "$2" ]] || { cat "$WORK/$1.out" >&2; fail "$1：結束碼 $(<"$WORK/$1.code")，應為 $2"; }
}
judge_args() { echo --presses "$WORK/$1.sim/presses.json" --edges "$WORK/$1.sim/edges.json"; }

MAIN=$ROOT/build/qemu/rtos.bin
line=$(grep -nF 'configASSERT( ucCurrentPriority >= ucMaxSysCallPriority );' "$PORT_C" | cut -d: -f1)
[[ $line =~ ^[0-9]+$ ]] || fail "在 port.c 找不到檢查中斷優先權的那一行"

# shellcheck disable=SC2046
{
    BOUNCE=0 sim clean "$MAIN" $(judge_args clean) --led-ms 200,700 --beat-ms 500 &
    sim bounce "$MAIN" $(judge_args bounce) --led-ms 200,700 --beat-ms 500 &
    sim again "$MAIN" $(judge_args again) &
    { variant nocheck BUTTON_IRQ_CHECK_PENDING=0 && PRESSES=10 sim nocheck "$WORK/nocheck/rtos.bin" $(judge_args nocheck); } &
    { variant prio4 BUTTON_IRQ_PRIO=4 && PRESSES=5 sim prio4 "$WORK/prio4/rtos.bin" --expect-assert "port.c:$line"; } &
    { variant busy 'WORK_PRIO=(PRIO_BUTTON+1)' &&
        PRESSES=60 sim busy "$WORK/busy/rtos.bin" --edges "$WORK/busy.sim/edges.json"; } &
    INJECT=0 START=0 BOUNCE=0 PRESSES=1 sim held "$MAIN" --presses "$WORK/held.sim/presses.json" &
    { variant tiny 'BUTTON_QUEUE_LEN=1;WORK_PRIO=(PRIO_BUTTON+1)' &&
        PRESSES=60 sim tiny "$WORK/tiny/rtos.bin" --edges "$WORK/tiny.sim/edges.json" --expect-drops; } &
    wait
}

for name in clean bounce again; do
    check "$name" 0
    grep -q '^按鍵 100 次，收到 100 次，漏接 0 次$' "$WORK/$name.out" || { cat "$WORK/$name.out" >&2; fail "$name：沒有全部收到"; }
done
cmp "$WORK/clean.sim/presses.json" <(python3 "$ROOT/scripts/presses.py" --seed 1 --count 100 --json /dev/stdout --hex /dev/null) ||
    fail "clean 的時間表和裸機基線不同"
cmp "$WORK/bounce.sim/uart.log" "$WORK/again.sim/uart.log" || fail "兩次的 UART 輸出不同"
check nocheck 1
grep -q '^不通過：.*實際送出的是' "$WORK/nocheck.out" || { cat "$WORK/nocheck.out" >&2; fail "nocheck 失敗了，但不是因為多算邊緣"; }
check prio4 0
check busy 0
check tiny 0
check held 0

for name in clean bounce nocheck busy tiny held; do echo "== $name"; grep -E '^(按鍵|EXTI)|邊緣' "$WORK/$name.out" | head -n 3; done
echo "== prio4"; tail -n 1 "$WORK/prio4.sim/uart.log"
echo "兩次的 UART 輸出相同（$(wc -l <"$WORK/bounce.sim/uart.log") 行）"
