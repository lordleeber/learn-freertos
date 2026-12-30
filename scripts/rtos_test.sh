#!/usr/bin/env bash
# FreeRTOS 韌體的 QEMU 驗收：跑 60 秒模擬時間，判定心跳與兩個 LED，再列出每個韌體的大小。
#
# 用法：scripts/rtos_test.sh [輸出目錄]        預設 build/sim-rtos
# 結束碼同 sim_test.sh，逾時與清理都由它負責。
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
SIZE=$ROOT/.tools/arm-none-eabi-gcc/bin/arm-none-eabi-size

# 先檢查，免得模擬跑完才說少了檔案
for elf in "$ROOT"/build/{qemu,blackpill}/{superloop,rtos}.elf; do
    [[ -f $elf ]] || { echo "rtos_test: 找不到 $elf，請先編譯那塊板子的韌體" >&2; exit 1; }
done

SIM_FIRMWARE=$ROOT/build/qemu/rtos.bin SIM_UNTIL_MS=60001 \
    "$ROOT/scripts/sim_test.sh" "${1:-$ROOT/build/sim-rtos}" --beat-ms 500 --led-ms 200,700 --count-ms 60000 --min-status 12

# text 含常數與向量表；data 在 flash 存初值、在 SRAM 執行，所以兩邊都要算；bss 含保留給中斷的 2 KB stack
for board in qemu blackpill; do
    for name in superloop rtos; do
        elf=$ROOT/build/$board/$name.elf
        "$SIZE" "$elf" | awk -v n="$board/$name" 'NR == 2 { printf "%-20s flash %6d bytes，SRAM %6d bytes\n", n, $1 + $2, $2 + $3 }'
    done
done
