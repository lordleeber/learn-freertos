#!/usr/bin/env bash
# 編譯所有板子的韌體並跑完所有不需要板子的測試。ESP32-C3 有安裝 ESP-IDF 才做。任何一項失敗就停。
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

for preset in host qemu blackpill; do
    echo "== 編譯 $preset"
    cmake --preset "$preset" >/dev/null
    cmake --build --preset "$preset"
done
esp32c3="ESP32-C3 沒有測：scripts/setup_esp32c3.sh 還沒執行，或沒有做完"
if [[ -f .tools/espressif/.installed ]]; then
    echo "== 編譯 esp32c3"
    scripts/esp32c3_build.sh
    esp32c3="含 ESP32-C3"
fi
echo "== 測試"
# 各項測試都用自己的暫存目錄，可以同時跑
ctest --test-dir build/host --output-on-failure --parallel 4
scripts/baseline_test.sh
echo "test_all: 全部通過（$esp32c3。只在電腦上，沒有碰到板子）"
