#!/usr/bin/env bash
# 把 step03 章裡的指令照讀者的起點（全新 clone、只跑過 setup.sh）實跑一次，錄下指令與輸出。
# 用法：docs/_src/step03_record.sh [repo 目錄]    預設是這個 repo；合併後改給 merge commit 的 worktree
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
OUT=$HERE/out/step03
cd "${1:-$HERE/../..}"
rm -rf build/qemu
mkdir -p "$OUT"

# run <名稱> [允許的結束碼]：指令從標準輸入讀進來，原樣存檔，再用乾淨的 bash 執行
run() {
    local code=0
    cat >"$OUT/$1.cmd"
    bash -o pipefail "$OUT/$1.cmd" >"$OUT/$1.txt" 2>&1 || code=$?
    [[ $code == "${2:-0}" ]] || { cat "$OUT/$1.txt"; echo "$1：結束碼 $code" >&2; exit 1; }
    [[ -s $OUT/$1.txt ]] || { echo "$1：沒有任何輸出" >&2; exit 1; }
    echo "錄好 $1"
}

run kernel <<'C'
cmake --preset qemu >/dev/null
cmake --build --preset qemu --target freertos_kernel
C
run beat <<'C'
cmake --build --preset qemu
cmake --preset blackpill >/dev/null && cmake --build --preset blackpill
scripts/rtos_test.sh
C
# 編譯訊息很長，章裡只放判定的部分
sed -n '/^事件/,$p' "$OUT/beat.txt" >"$OUT/beat.tmp" && mv "$OUT/beat.tmp" "$OUT/beat.txt"
run uart <<'C'
head -4 build/sim-rtos/uart.log
C
run tick <<'C'
tests/sh/test_tick_rate.sh
C
run handlers <<'C'
NM=.tools/arm-none-eabi-gcc/bin/arm-none-eabi-nm
for fw in superloop rtos; do
    echo "$fw"
    $NM build/qemu/$fw.elf | grep -E ' (SVC|PendSV|SysTick|Default)_Handler'
done
C
run switches <<'C'
timeout 3 .tools/qemu-arm/bin/qemu-system-arm -M olimex-stm32-h405 \
    -kernel build/qemu/rtos.bin -icount shift=3,align=off,sleep=off \
    -display none -monitor none -serial null \
    -d int -D /tmp/int.log 2>/dev/null
grep -o 'taking pending nonsecure exception 1[145]' /tmp/int.log | uniq -c | sed -n 1,7p
C
run asserts <<'C'
tests/sh/test_rtos_asserts.sh
C
run fpu <<'C'
tests/sh/test_fpu_context.sh
C
run heap <<'C'
NM=.tools/arm-none-eabi-gcc/bin/arm-none-eabi-nm
FREE=0x$($NM build/qemu/rtos.elf | awk '/xFreeBytesRemaining/ {print $1}')
(sleep 1; echo "xp /1wd $FREE"; echo quit) |
    .tools/qemu-arm/bin/qemu-system-arm -M olimex-stm32-h405 \
        -kernel build/qemu/rtos.bin -icount shift=3,align=off,sleep=off \
        -display none -serial null -monitor stdio | grep '^0000'
C
