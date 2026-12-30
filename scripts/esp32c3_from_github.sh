#!/usr/bin/env bash
# 連不到 PyPI 與 apt 的環境（例如雲端的沙箱）用：ESP-IDF 要的 Python 套件和 QEMU 要的 libslirp，
# 都改成從 GitHub 抓原始碼，釘住 commit。由 scripts/setup_esp32c3.sh --github 呼叫。
# 一般的電腦不需要這支。編 libslirp 要有 glib 的標頭檔（libglib2.0-dev）。
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
PY=$ROOT/.tools/github-python
LIB=$ROOT/.tools/github-lib
mkdir -p "$PY" "$LIB"

die() { echo "esp32c3_from_github: 錯誤：$*" >&2; exit 1; }

# fetch <放在哪裡> <GitHub 的 owner/repo> <tag> <commit>
fetch() {
    local dir=$1 tmp
    if [[ ! -e $dir ]]; then
        tmp=$(mktemp -d "$ROOT/.tools/fetch.XXXXXX")
        git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$3" "https://github.com/$2" "$tmp" ||
            die "抓不到 $2 $3"
        mv "$tmp" "$dir"
    fi
    [[ $(git -C "$dir" rev-parse HEAD) == "$4" ]] || die "$dir 應該是 $4。確認不需要後刪掉它再重跑"
}

while read -r repo tag commit; do
    fetch "$PY/${repo#*/}" "$repo" "$tag" "$commit"
done <<'LIST'
espressif/esp-idf-kconfig v3.15.0 3ce06d595d01518ce9930fa3f8b7b8b449d1dba8
espressif/esptool v5.7.0 9873d4ea12a887fdbe9e769b43c5a121401ba3c4
espressif/esp-pylib v1.2.1 53dda09223aeeb97d4db8cec615609386114215b
pyserial/pyserial v3.5 0e7634747568547b8a7f9fd0c48ed74f16af4b23
tomerfiliba-org/reedsolomon v1.7.0 9d27c91770608e470c2667fb1a5c5159d3c6b214
python-intelhex/intelhex 2.3.0 26c930ea613437f0d754583c910d4e780216d0c1
Textualize/rich v15.0.0 6ac483cbea39cab124dfd3483bba70ffafb71050
Textualize/textual v8.2.8 1d99508b928a771b51e1a527319c6b87dcff9e05
ewels/rich-click v1.9.9 30ac1778e60975b00d52ac8a565499fd4c30ea0d
executablebooks/markdown-it-py v4.4.0 08b742a244a729969f627d749039567b9f5789ed
executablebooks/mdurl 0.1.2 596bf1c8752de45fa576a52c315d6d8cc5bb1a4e
LIST
# 其餘的（click、cryptography、PyYAML、pyparsing、Pygments、typing_extensions、packaging）用系統的
python3 -c 'import click, cryptography, yaml, pyparsing, pygments, typing_extensions, packaging' ||
    die "系統的 Python 少了上面這個套件"

if [[ ! -e $LIB/libslirp.so.0 ]]; then
    fetch "$ROOT/.tools/libslirp-src" qemu/libslirp v4.9.9 822342ad49160b59d73de802f2b93cb9d6ed0acc
    src=$ROOT/.tools/libslirp-src/src
    build=$(mktemp -d "$ROOT/.tools/fetch.XXXXXX")
    # 平常由 meson 產生。版本字串只用來顯示
    sed 's/@SLIRP_MAJOR_VERSION@/4/; s/@SLIRP_MINOR_VERSION@/9/; s/@SLIRP_MICRO_VERSION@/9/; s/@SLIRP_VERSION_STRING@/"4.9.9"/' \
        "$src/libslirp-version.h.in" >"$build/libslirp-version.h"
    # shellcheck disable=SC2046
    gcc -shared -fPIC -O2 -w -DG_LOG_DOMAIN='"Slirp"' -DBUILDING_LIBSLIRP -I"$build" -I"$src" $(pkg-config --cflags glib-2.0) \
        -Wl,--version-script="$src/libslirp.map" -Wl,-soname,libslirp.so.0 \
        "$src"/*.c -o "$build/libslirp.so.0" $(pkg-config --libs glib-2.0)
    mv "$build/libslirp.so.0" "$LIB/"
    rm -- "$build/libslirp-version.h"
    rmdir -- "$build"
fi
echo "esp32c3_from_github: 完成"
