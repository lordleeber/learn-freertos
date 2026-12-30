#!/usr/bin/env bash
# 故意把核心接錯，每一種都必須停在該停的那一行 assert，而且 PC 端收得到檔名與行號。
# 這時排程器還沒把 CPU 交給任何 task，所以出事的要報 main。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
PORT_C=$ROOT/third_party/freertos-kernel/portable/GCC/ARM_CM4F/port.c

# 行號從核心原始碼找，不寫死；找不到或找到兩行以上都算錯
assert_line() {
    local n
    n=$(grep -nF -- "$1" "$PORT_C" | cut -d: -f1)
    [[ $n =~ ^[0-9]+$ ]] || fail "在 port.c 找不到唯一的一行：$1"
    echo "port.c:$n"
}

# expect_halt <名稱> <應該停在哪個 assert> [cmake 參數...]
expect_halt() {
    local name=$1 where
    where=$(assert_line "$2")
    shift 2
    build_variant "$name" rtos "$@"
    SIM_FIRMWARE=$WORK/$name/rtos.bin SIM_UNTIL_MS=2000 SIM_LIMIT_S=20 \
        "$ROOT/scripts/sim_test.sh" "$WORK/$name.sim" --expect-assert "$where" --expect-fault ASSERT:main >"$WORK/$name.out" 2>&1 ||
        { cat "$WORK/$name.out" "$WORK/$name.sim/uart.log" >&2; fail "$name：沒有停在 $where"; }
    echo "$name：停在 $where"
}

# config_with <名稱> <#undef/#define ...>：真的設定檔加上一處修改
config_with() {
    mkdir -p "$WORK/$1.cfg"
    printf '#include "%s"\n%s\n' "$ROOT/config/FreeRTOSConfig.h" "$2" >"$WORK/$1.cfg/FreeRTOSConfig.h"
}

PRIO='configASSERT( ucMaxSysCallPriority );'
config_with prio_zero $'#undef configMAX_SYSCALL_INTERRUPT_PRIORITY\n#define configMAX_SYSCALL_INTERRUPT_PRIORITY 0'
expect_halt prio_zero "$PRIO" -DRTOS_CONFIG_DIR="$WORK/prio_zero.cfg"

# 忘了左移：5 的有效位元全在硬體沒有實作的低 4 位，效果和 0 一樣
config_with prio_unshifted $'#undef configMAX_SYSCALL_INTERRUPT_PRIORITY\n#define configMAX_SYSCALL_INTERRUPT_PRIORITY 5'
expect_halt prio_unshifted "$PRIO" -DRTOS_CONFIG_DIR="$WORK/prio_unshifted.cfg"

config_with no_pendsv '#undef xPortPendSVHandler'
expect_halt no_pendsv 'configASSERT( pxVectorTable[ portVECTOR_INDEX_PENDSV ] == xPortPendSVHandler );' \
    -DRTOS_CONFIG_DIR="$WORK/no_pendsv.cfg"

# constructor 在 main() 之前執行，把 VTOR 改指到韌體後面的空白 flash
cat >"$WORK/bad_vtor.c" <<'C'
#include "stm32f4xx.h"
__attribute__((constructor)) static void bad_vtor(void) { SCB->VTOR = 0x08040000u; }
C
expect_halt bad_vtor 'configASSERT( pxVectorTable[ portVECTOR_INDEX_SVC ] == vPortSVCHandler );' \
    -DEXTRA_SOURCE="$WORK/bad_vtor.c"
