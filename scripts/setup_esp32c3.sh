#!/usr/bin/env bash
# 安裝 ESP32-C3 要用的東西：ESP-IDF v6.1.1、RISC-V GCC、樂鑫的 QEMU，全部放在 .tools/，不動系統。
# 只做 STM32 的話不需要；只做 ESP32-C3 的話，不必先跑 scripts/setup.sh。要下載約 700 MB，裝好約 3.9 GB。
#
# 用法：scripts/setup_esp32c3.sh              Python 套件用 ESP-IDF 官方的方法裝（從 PyPI）
#       scripts/setup_esp32c3.sh --github     連不到 PyPI 時：全部從 GitHub 抓，見 esp32c3_from_github.sh
# 可以重複執行。
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
# shellcheck source=scripts/esp32c3_env.sh
. "$ROOT/scripts/esp32c3_env.sh"
VERSION=v6.1.1
COMMIT=051e4c4eb20346e043cdd47bc388fde75ff8af63

die() { echo "setup_esp32c3: 錯誤：$*" >&2; exit 1; }

[[ ${1:-} == "" || ${1:-} == --github ]] || die "不認得的參數：$1"
rm -f -- "$ESP_READY" # 中途失敗的話，就當作沒有安裝
for cmd in git python3 cmake ninja; do
    command -v "$cmd" >/dev/null || die "找不到 $cmd，請先照 README 的「系統套件」安裝"
done

# 樂鑫的 QEMU 要用這個函式庫，而且 ESP-IDF 裝 QEMU 時會試著執行它，所以要先準備好
if [[ ${1:-} == --github ]]; then
    "$ROOT/scripts/esp32c3_from_github.sh"
    . "$ROOT/scripts/esp32c3_env.sh" # 現在才有 github-lib/ 可以加進搜尋路徑
else
    /sbin/ldconfig -p | grep 'libslirp\.so\.0' >/dev/null || die "少了 libslirp，請先執行 sudo apt install libslirp0"
fi

if [[ ! -e $IDF_PATH ]]; then
    echo "setup_esp32c3: 下載 ESP-IDF $VERSION"
    mkdir -p "$ROOT/.tools"
    tmp=$(mktemp -d "$ROOT/.tools/esp-idf.tmp.XXXXXX")
    git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$VERSION" https://github.com/espressif/esp-idf "$tmp"
    # 它有二十幾個 submodule（藍牙、Wi-Fi……），我們只用到這三個
    git -C "$tmp" submodule --quiet update --init --recursive --depth 1 \
        components/heap/tlsf components/mbedtls/mbedtls components/bootloader/subproject/components/micro-ecc/micro-ecc
    mv "$tmp" "$IDF_PATH"
fi
[[ $(git -C "$IDF_PATH" rev-parse HEAD) == "$COMMIT" ]] ||
    die "$IDF_PATH 應該是 $COMMIT。確認不需要後刪掉它再重跑"

# 版本與 checksum 寫在 ESP-IDF 的 tools/tools.json，由它自己核對。cmake 與 ninja 用系統的
python3 "$IDF_PATH/tools/idf_tools.py" --non-interactive install riscv32-esp-elf qemu-riscv32 esp-rom-elfs

if [[ ${1:-} != --github ]]; then
    python3 "$IDF_PATH/tools/idf_tools.py" --non-interactive install-python-env ||
        die "Python 套件裝不起來。連不到 PyPI 的話，改用 scripts/setup_esp32c3.sh --github"
fi

. "$ROOT/scripts/esp32c3_env.sh"
"$ESP_PYTHON" -c 'import esptool, kconfgen' || die "Python 套件不完整"
"$ESP_QEMU" --version >/dev/null || die "樂鑫的 QEMU 不能執行"
touch "$ESP_READY" # test_all.sh 看這個檔案決定要不要測 ESP32-C3
echo "setup_esp32c3: 完成"
