#!/usr/bin/env bash
# 韌體超過 512 KB flash 或 128 KB SRAM 時，連結必須失敗，而且要是因為放不下才失敗。
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
WORK=$(mktemp -d)
trap 'rm -rf -- "$WORK"' EXIT

# 陣列刻意開在上限邊緣，才測得到上限本身，而不是「大得離譜才會擋」
case_() { # <名稱> <C 宣告> <預期：fail:區域名稱 或 ok>
    local name=$1 want=$3
    printf '%s\n' "$2" >"$WORK/$name.c"
    cmake -S "$ROOT" -B "$WORK/$name" -G Ninja -DBOARD=qemu -DEXTRA_SOURCE="$WORK/$name.c" \
        -DCMAKE_TOOLCHAIN_FILE="$ROOT/cmake/arm-none-eabi.cmake" >/dev/null
    if cmake --build "$WORK/$name" --target superloop >"$WORK/$name.log" 2>&1; then
        [[ $want == ok ]] || { echo "$name：應該連結失敗，卻成功了"; exit 1; }
        grep -Eq "(9[0-9]|100)\.[0-9]+%" "$WORK/$name.log" ||
            { cat "$WORK/$name.log"; echo "$name：陣列沒有真的放進韌體"; exit 1; }
    else
        [[ $want == fail:* ]] || { cat "$WORK/$name.log"; echo "$name：應該成功"; exit 1; }
        grep -q "region .${want#fail:}. overflowed" "$WORK/$name.log" ||
            { cat "$WORK/$name.log"; echo "$name：失敗了，但不是因為 ${want#fail:} 放不下"; exit 1; }
    fi
    echo "$name：符合預期（$want）"
}

# constructor 會被連結腳本保留，它用到的陣列就不會被 --gc-sections 清掉
USE='__attribute__((constructor)) static void use(void) { __asm__ volatile("" : : "r"(big)); }'
case_ flash_over "static const char big[512 * 1024 - 1024] = {1}; $USE" fail:FLASH
case_ flash_fits "static const char big[500 * 1024] = {1}; $USE" ok
case_ ram_over "static char big[127 * 1024]; $USE" fail:RAM
case_ ram_fits "static char big[120 * 1024]; $USE" ok
