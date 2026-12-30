#!/usr/bin/env bash
# 編譯兩種板子的韌體並跑完所有不需要板子的測試。任何一項失敗就停。
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

for preset in host qemu blackpill; do
    echo "== 編譯 $preset"
    cmake --preset "$preset" >/dev/null
    cmake --build --preset "$preset"
done
echo "== 測試"
# 各項測試都用自己的暫存目錄，可以同時跑
ctest --test-dir build/host --output-on-failure --parallel 4
# 三份基線紀錄各寫各的目錄，同時跑，再照順序印出來
LOG=$(mktemp -d)
trap 'rm -rf -- "$LOG"' EXIT
declare -A name=([sim]=裸機基線 [rtos]="FreeRTOS 韌體" [button]="FreeRTOS 按鍵") pid=()
for t in sim rtos button; do scripts/${t}_test.sh >"$LOG/$t" 2>&1 & pid[$t]=$!; done
code=0
for t in sim rtos button; do
    wait "${pid[$t]}" || code=1
    echo "== ${name[$t]}"
    cat "$LOG/$t"
done
((code == 0)) || { echo "test_all: 基線沒有通過"; exit 1; }
echo "test_all: 全部通過（只在電腦上，沒有碰到板子）"
