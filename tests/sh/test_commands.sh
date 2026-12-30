#!/usr/bin/env bash
# PC 送命令給 rtos 韌體，核對每一個回應。
#   main     1,000 條混合的命令，還沒收到回應的最多 128 bytes：1,000 個回應，內容逐筆相符
#   typed    200 條，每條隔 100 ms，同時從外部按按鍵：命令、LED 換頻率、按鍵三邊都不能少
#   slow     UART 送字和板子一樣慢（87 微秒一個字）：等回應的話，1,000 條一樣全部收到
#   greedy   對照組，同 slow，但不等回應、一次全部送出：韌體來不及回，stream buffer 會滿。
#            丟的只能是命令，而且要數得出來；已經做了的命令，回應一個都不能少（序號連續）
#   flood    stream buffer 只有 16 bytes，又常被阻塞工作擋住，一次全部送出：一定會丟字，
#            但丟了幾個要數得出來，也不能執行到沒有送過的命令
#   nomark   對照組，同 flood，但掉字的地方不做記號：前後兩段會接成別的命令，判定要抓得到
#   fault_*  編進 fault 命令的韌體：先回應，再真的出事，種類與 task 要正確
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
COMMANDS=$ROOT/scripts/commands.py

sim() { # <名稱> <韌體> <判定參數...>；命令放在 $WORK/<名稱>.json，結束碼寫進 $WORK/<名稱>.code
    local name=$1 code=0
    SIM_FIRMWARE=$2 SIM_COMMANDS=$WORK/$name.json SIM_UNTIL_MS=${UNTIL:-0} \
        "$ROOT/scripts/sim_test.sh" "$WORK/$name.sim" "${@:3}" >"$WORK/$name.out" 2>&1 || code=$?
    echo "$code" >"$WORK/$name.code"
}
check() { # <名稱> <預期結束碼>
    [[ $(<"$WORK/$1.code") == "$2" ]] || { cat "$WORK/$1.out" >&2; fail "$1：結束碼 $(<"$WORK/$1.code")，應為 $2"; }
}
says() { # <名稱> <樣式>
    grep -qE "$2" "$WORK/$1.out" || { cat "$WORK/$1.out" >&2; fail "$1：輸出裡沒有「$2」"; }
}
MAIN=$ROOT/build/qemu/rtos.bin
variant() { build_variant "$1" rtos "-DEXTRA_DEFINES=$2"; }

main() { "$ROOT/scripts/command_test.sh" "$WORK/main.sim" >"$WORK/main.out" 2>&1 && echo 0 >"$WORK/main.code" || echo $? >"$WORK/main.code"; }
typed() {
    "$COMMANDS" --seed 2 --count 200 --json "$WORK/typed.json"
    SIM_PACE_MS=100 SIM_INJECT=1 SIM_BOUNCE=1 SIM_PRESSES=60 UNTIL=26000 sim typed "$MAIN" --commands "$WORK/typed.json" \
        --presses "$WORK/typed.sim/presses.json" --edges "$WORK/typed.sim/edges.json" --led-ms 200,700 --beat-ms 500
}
slow() {
    variant slow UART_CHAR_US=87
    "$COMMANDS" --seed 3 --count 1000 --json "$WORK/slow.json"
    cp "$WORK/slow.json" "$WORK/greedy.json"
    sim slow "$WORK/slow/rtos.bin" --commands "$WORK/slow.json" --led-ms 200,700 --beat-ms 500 &
    SIM_WINDOW=0 sim greedy "$WORK/slow/rtos.bin" --commands "$WORK/greedy.json" &
    wait
}
flood() { # <名稱> <多加的編譯選項>
    variant "$1" "RX_BUF_BYTES=16;WORK_PRIO=(PRIO_COMMAND+1)${2:-}"
    "$COMMANDS" --flood --count 2000 --json "$WORK/$1.json"
    SIM_WINDOW=0 sim "$1" "$WORK/$1/rtos.bin" --commands "$WORK/$1.json" --expect-lost
}
KINDS=(stack:STACK heap:HEAP cpu:CPU assert:ASSERT)
faults() {
    local kind
    variant fault FAULT_COMMAND=1
    for kind in "${KINDS[@]}"; do
        "$COMMANDS" --count 1 --text "fault ${kind%:*}" --json "$WORK/fault_${kind%:*}.json"
        sim "fault_${kind%:*}" "$WORK/fault/rtos.bin" --expect-fault "${kind#*:}:culprit"
    done
}
for job in main typed slow 'flood flood' 'flood nomark ;RX_MARK_GAP=0' faults; do
    # shellcheck disable=SC2086
    $job &
done
wait

check main 0
says main '^命令 1000 條，回應 1000 個$'
check typed 0
says typed '^命令 200 條，回應 200 個$'
says typed '^按鍵 60 次，收到 60 次，漏接 0 次$'
check slow 0
says slow '^命令 1000 條，回應 1000 個$'
check greedy 1
says greedy '^不通過：stream buffer 滿了，丟掉 [1-9]'
! grep -q '序號不連續' "$WORK/greedy.out" || fail "greedy：連回應都丟了"
check flood 0
check nomark 1
says nomark '^不通過：執行了沒有送過'
for kind in "${KINDS[@]}"; do
    name=fault_${kind%:*}
    check "$name" 0
    # 回應一定在 FAULT 前面，否則 PC 端不知道是不是自己的命令造成的
    grep -E ',(RSP|FAULT),' "$WORK/$name.sim/uart.log" | head -n 1 | grep -q 'RSP,0,OK,fault' ||
        { cat "$WORK/$name.sim/uart.log" >&2; fail "$name：出事之前沒有先回應"; }
done

for name in main typed slow greedy flood nomark; do
    echo "== $name"
    grep -E '^(按鍵|命令|UART|不通過)' "$WORK/$name.out" | sed -n 1,4p
done
for kind in "${KINDS[@]}"; do echo "fault ${kind%:*}：$(grep -o 'FAULT,[^*]*' "$WORK/fault_${kind%:*}.sim/uart.log")"; done
