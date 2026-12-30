#!/usr/bin/env bash
# 每種故障各編一個會自己出事的韌體，由名叫 culprit 的 task 在第 1 秒觸發。
# PC 端要收到正確的種類與 task 名稱，而且韌體之後真的停住。
#   stack       遞迴，把 stack 整段寫滿；culprit 是第一個建立的 task，旁邊就是核心的變數
#   stack_skip  遞迴，但每一層只寫一小部分，跳過最末端的 16 bytes（核心自己的檢查看不到）
#   heap        要一塊 heap 給不起的記憶體
#   cpu         讀一個不存在的位址
#   assert      configASSERT 不成立
#   low_stack   stack 只剩幾十 bytes 時 assert：剩下的空間不夠，也要把話說完
#   cpu_main    排程器啟動之前 main() 就出事：不能說成 stack 溢位，也不能怪罪還沒開始的 task
#   isr         中斷裡發生 assert：要說是哪個中斷，不能怪罪剛好被打斷的 task
# 對照組（拿掉護欄）：
#   stack_bare、stack_skip_bare：說不出是誰，或根本沒發現
#   stack_hook  拿掉護欄，但 culprit 最後才建立：核心自己的檢查（第二道網）抓得到
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
A2L=$ROOT/.tools/arm-none-eabi-gcc/bin/arm-none-eabi-addr2line
NM=$ROOT/.tools/arm-none-eabi-gcc/bin/arm-none-eabi-nm

run() { # <名稱> <編譯選項> <判定參數...>；結束碼寫進 $WORK/<名稱>.code
    local name=$1 code=0
    build_variant "$name" rtos "-DEXTRA_DEFINES=$2"
    SIM_FIRMWARE=$WORK/$name/rtos.bin SIM_UNTIL_MS=2000 SIM_LIMIT_S=${LIMIT:-20} \
        "$ROOT/scripts/sim_test.sh" "$WORK/$name.sim" "${@:3}" >"$WORK/$name.out" 2>&1 || code=$?
    echo "$code" >"$WORK/$name.code"
}
expect_code() { # <名稱> <結束碼>
    [[ $(<"$WORK/$1.code") == "$2" ]] ||
        { cat "$WORK/$1.out" "$WORK/$1.sim/uart.log" >&2; fail "$1：結束碼 $(<"$WORK/$1.code")，應為 $2"; }
}

run stack 'FAULT_TRIGGER=FAULT_STACK_FILL' --expect-fault STACK:culprit &
run stack_skip 'FAULT_TRIGGER=FAULT_STACK_SKIP' --expect-fault STACK:culprit &
run heap 'FAULT_TRIGGER=FAULT_HEAP' --expect-fault HEAP:culprit &
run cpu 'FAULT_TRIGGER=FAULT_CPU' --expect-fault CPU:culprit &
run cpu_main 'FAULT_TRIGGER=FAULT_CPU_MAIN' --expect-fault CPU:main &
wait
run low_stack 'FAULT_TRIGGER=FAULT_LOW_STACK' --expect-fault ASSERT:culprit &
run assert 'FAULT_TRIGGER=FAULT_ASSERT' --expect-fault ASSERT:culprit &
run isr 'FAULT_TRIGGER=FAULT_ISR;BUTTON_IRQ_PRIO=4;BUTTON_IRQ_CHECK_PENDING=0' --expect-fault ASSERT:isr22 &
LIMIT=8 run stack_bare 'FAULT_TRIGGER=FAULT_STACK_FILL;STACK_GUARD=0' --expect-fault STACK:culprit &
run stack_hook 'FAULT_TRIGGER=FAULT_STACK_FILL;STACK_GUARD=0;FAULT_TASK_FIRST=0' --expect-fault STACK:culprit &
run stack_skip_bare 'FAULT_TRIGGER=FAULT_STACK_SKIP;STACK_GUARD=0' --expect-fault STACK:culprit &
wait

for name in stack stack_skip heap cpu assert low_stack cpu_main isr stack_hook; do
    expect_code "$name" 0
    echo "$name：$(grep -o 'FAULT,[^*]*' "$WORK/$name.sim/uart.log")"
done
# 沒有護欄時要真的「說不出是誰」，而不是編不過或沒跑起來。
# 2 是逾時：韌體停住了，卻什麼都沒說；1 是判定不通過：沒有人發現，或很晚才在別的地方出事
expect_code stack_bare 2
expect_code stack_skip_bare 1
for name in stack_bare stack_skip_bare; do
    log=$WORK/$name.sim/uart.log
    ! grep -q 'FAULT,STACK,culprit' "$log" || fail "$name：沒有護欄也抓得到，代表護欄沒有作用"
    (($(tail -n 1 "$log" | cut -d, -f2) >= 1000)) || fail "$name：還沒到出事的時間就停了"
    if late=$(grep FAULT "$log"); then
        IFS=, read -r _ ms _ kind who <<<"${late%\**}"
        echo "$name（沒有護欄）：$((ms - 1000)) ms 之後才出事，而且報成 $kind,$who"
    else
        echo "$name（沒有護欄）：沒有任何訊息，最後一行是 $(tail -n 1 "$log")"
    fi
done

# 回報的 PC 要真的指到出事的那個函式
pc=$(grep -o 'REGS,[0-9a-f]*' "$WORK/cpu.sim/uart.log" | cut -d, -f2)
where=$("$A2L" -f -e "$WORK/cpu/rtos.elf" "0x$pc" | head -n 1)
[[ $where == culprit_task ]] || fail "cpu：PC $pc 指到 $where，應該是 culprit_task"
echo "cpu：PC $pc 在 $where()"
for name in stack stack_skip cpu heap; do echo "== $name"; grep -A3 FAULT "$WORK/$name.sim/uart.log"; done

# 正式版不能留著觸發故障的程式
"$NM" "$ROOT/build/qemu/rtos.elf" >"$WORK/symbols" || fail "讀不到 rtos.elf 的符號"
grep -q fault_trigger_start "$WORK/symbols" || fail "符號表不完整"
! grep culprit "$WORK/symbols" || fail "主程式裡還有觸發故障的程式"

# 一個函式的區域變數比護欄還大，就可能整個跨過去，所以編譯時要擋下來
printf '%s\n' '#include <stdint.h>' 'void big_frame(void);' \
    'void big_frame(void) { volatile uint8_t a[400]; a[0] = 1; }' >"$WORK/big.c"
if (build_variant big rtos "-DEXTRA_SOURCE=$WORK/big.c") >"$WORK/big.out" 2>&1; then fail "區域變數 400 bytes 的函式應該編不過"; fi
grep -q 'frame-larger-than' "$WORK/big.out" || { tail "$WORK/big.out" >&2; fail "編不過，但不是因為區域變數太大"; }
echo "區域變數 400 bytes 的函式：編譯時就擋下"
