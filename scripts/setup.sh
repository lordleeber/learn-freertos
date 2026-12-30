#!/usr/bin/env bash
# 安裝釘住版本的工具與第三方原始碼，全部放在 repo 目錄裡，不動系統。
#   .tools/       ARM GCC、QEMU
#   third_party/  CMSIS、FreeRTOS 核心、Unity
# 可以重複執行：已經裝好而且版本正確的會跳過，其他任何狀況都停下來報錯。
set -euo pipefail

# -P：git 回報的是實際路徑，repo 放在符號連結底下時才比得起來
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
TOOLS=$ROOT/.tools
THIRD=$ROOT/third_party

die() { echo "setup: 錯誤：$*" >&2; exit 1; }

for cmd in curl git tar sha256sum cmake ninja python3 gcc pgrep setsid timeout; do
    command -v "$cmd" >/dev/null || die "找不到 $cmd，請先照 README 的「系統套件」安裝"
done
[[ $(uname -s)-$(uname -m) == Linux-x86_64 ]] ||
    die "只準備了 Linux x86_64 的下載點，目前是 $(uname -s)-$(uname -m)"

mkdir -p "$TOOLS/download" "$THIRD"

# install_tool <名稱> <版本> <網址> <sha256> <驗證用的執行檔>
install_tool() {
    local name=$1 version=$2 url=$3 sha=$4 exe=$5
    local dir=$TOOLS/$name stamp="$2 $4"

    if [[ -f $dir/.installed ]]; then
        [[ $(<"$dir/.installed") == "$stamp" ]] ||
            die "$dir 是別的版本（$(<"$dir/.installed")）。確認不需要後刪掉它再重跑"
        "$dir/bin/$exe" --version >/dev/null || die "$dir 標示已安裝，但 $exe 不能執行"
        echo "setup: $name $version 已安裝，跳過"
        return
    fi
    [[ ! -e $dir ]] || die "$dir 存在但沒有安裝完成的標記。確認不需要後刪掉它再重跑"

    local tarball=$TOOLS/download/${url##*/}
    if [[ ! -f $tarball ]]; then
        echo "setup: 下載 $name $version"
        curl -fSL --retry 3 --no-progress-meter -o "$tarball.part" "$url"
        mv "$tarball.part" "$tarball"
    fi
    echo "$sha  $tarball" | sha256sum --check --status ||
        die "$tarball 的 checksum 不符，刪掉它再重跑"

    # 先解到暫存目錄，全部成功才改名，中斷時不會留下半套
    local tmp
    tmp=$(mktemp -d "$TOOLS/$name.tmp.XXXXXX")
    tar -xzf "$tarball" -C "$tmp" --strip-components=1
    "$tmp/bin/$exe" --version >/dev/null || die "$name 解壓縮後不能執行"
    echo "$stamp" >"$tmp/.installed"
    mv "$tmp" "$dir"
    echo "setup: $name $version 安裝完成"
}

# fetch_source <目錄名> <網址> <tag> <commit>
fetch_source() {
    local name=$1 url=$2 tag=$3 commit=$4
    local dir=$THIRD/$name head

    if [[ ! -e $dir ]]; then
        local tmp
        tmp=$(mktemp -d "$THIRD/$name.tmp.XXXXXX")
        git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$tag" "$url" "$tmp"
        mv "$tmp" "$dir"
    fi
    head=$(git -C "$dir" rev-parse HEAD) || die "$dir 不是完整的 git 目錄"
    # 沒有自己的 .git 時，git 會往上找到本 repo，所以要確認是它自己的
    [[ $(git -C "$dir" rev-parse --show-toplevel) == "$dir" ]] || die "$dir 不是獨立的 git 目錄"
    [[ $head == "$commit" ]] || die "$name 應該是 $commit，實際是 $head"
    [[ -z $(git -C "$dir" status --porcelain) ]] || die "$dir 有本地修改，請先處理"
    echo "setup: $name $tag 正確"
}

XPACK=https://github.com/xpack-dev-tools
install_tool arm-none-eabi-gcc 15.2.1-1.1 \
    $XPACK/arm-none-eabi-gcc-xpack/releases/download/v15.2.1-1.1/xpack-arm-none-eabi-gcc-15.2.1-1.1-linux-x64.tar.gz \
    da6a49ad4003944b823c6c93702a8787c922ab34bd7e918ec0eaf6933a9b1ff6 arm-none-eabi-gcc
install_tool qemu-arm 9.2.4-1 \
    $XPACK/qemu-arm-xpack/releases/download/v9.2.4-1/xpack-qemu-arm-9.2.4-1-linux-x64.tar.gz \
    203dc2c71e25fcf97b95181328e9b888cc8092ff404bffd4d267b9defabcb698 qemu-system-arm

fetch_source cmsis-device-f4 https://github.com/STMicroelectronics/cmsis-device-f4 \
    v2.6.12 8c79dcf2f1d866d139a5d66240083ae6194b6dd1
fetch_source cmsis-core https://github.com/STMicroelectronics/cmsis-core \
    v5.6.0_cm4 be0e91fb4ba19a2ee427ba8b6b75b43eb02b2810
fetch_source freertos-kernel https://github.com/FreeRTOS/FreeRTOS-Kernel \
    V11.3.4 42f31723b1badb1cf23dbf05934d3d0d8ad65435
fetch_source unity https://github.com/ThrowTheSwitch/Unity \
    v2.7.0 b6763fbd9cedfacaa89e2ad9fd00d615a234e355

echo "setup: 完成"
