#!/usr/bin/env bash
# 編譯 ESP32-C3 的韌體，再把 bootloader、分割表、韌體合成一整顆 flash 的內容，給 QEMU 用。
#
# 用法：scripts/esp32c3_build.sh [rtos|slow|burst|trouble ...]        預設全部都編
# 產物：build/esp32c3/<名稱>.bin（flash 內容）、<名稱>.elf、efuse.bin，以及燒進板子用的 <名稱>/
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
. "$ROOT/scripts/esp32c3_env.sh"
OUT=$ROOT/build/esp32c3
BUILD=$OUT/idf

[[ -x $ESP_QEMU ]] || { echo "esp32c3_build: 還沒有安裝，請先執行 scripts/setup_esp32c3.sh" >&2; exit 1; }
mkdir -p "$BUILD"

# 這幾個韌體只差 main/ 裡的幾個檔案，共用同一個編譯目錄，ESP-IDF 本身的四百多個檔案只要編一次
for firmware in "${@:-rtos slow burst trouble}"; do
    for name in $firmware; do
        # sdkconfig 是 ESP-IDF 由 sdkconfig.defaults 展開的完整設定。每次重新產生，才不會用到舊的
        rm -f -- "$OUT/idf/sdkconfig"
        if ! { cmake -S "$ROOT/esp32c3" -B "$BUILD" -G Ninja -DIDF_TARGET=esp32c3 -DFIRMWARE="$name" \
            -DSDKCONFIG="$BUILD/sdkconfig" -DPYTHON="$ESP_PYTHON" -DPYTHON_DEPS_CHECKED=1 &&
            cmake --build "$BUILD"; } >"$OUT/$name.log" 2>&1; then
            cat "$OUT/$name.log" >&2
            exit 1
        fi
        cp "$BUILD/learn_freertos_esp32c3.elf" "$OUT/$name.elf"
        "$ESP_PYTHON" "$ROOT/scripts/esp32c3_flash_image.py" "$BUILD" "$OUT/$name.bin"
        # 燒板子用同樣的三個檔案，只是分開燒，不必連空白的部分都寫一遍。flash_args 記著位址
        rm -rf -- "${OUT:?}/$name"
        mkdir "$OUT/$name"
        (cd "$BUILD" && cp --parents flash_args $(sed -nE 's/^0x[0-9a-f]+ //p' flash_args) "$OUT/$name/")
        echo "esp32c3_build: $name 完成"
    done
done
"$ESP_PYTHON" "$ROOT/scripts/esp32c3_flash_image.py" --efuse "$IDF_PATH" "$OUT/efuse.bin"
