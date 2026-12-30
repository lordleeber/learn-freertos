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
echo "== 裸機基線"
scripts/sim_test.sh
echo "== FreeRTOS 韌體"
scripts/rtos_test.sh
echo "== FreeRTOS 按鍵"
scripts/button_test.sh
echo "test_all: 全部通過（只在電腦上，沒有碰到板子）"
