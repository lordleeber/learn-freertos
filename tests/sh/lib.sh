# 給 tests/sh/ 的腳本 source 用：編一份設定不同的韌體，放在各自的暫存目錄。
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
WORK=$(mktemp -d)
trap 'rm -rf -- "$WORK"' EXIT

fail() { echo "$*" >&2; exit 1; }

# build_variant <名稱> <target> [cmake 參數...]：編好後 .bin 在 $WORK/<名稱>/<target>.bin
build_variant() {
    local name=$1 target=$2
    shift 2
    cmake -S "$ROOT" -B "$WORK/$name" -G Ninja -DBOARD=qemu \
        -DCMAKE_TOOLCHAIN_FILE="$ROOT/cmake/arm-none-eabi.cmake" "$@" >"$WORK/$name.log" 2>&1 &&
        cmake --build "$WORK/$name" --target "$target" >>"$WORK/$name.log" 2>&1 ||
        { cat "$WORK/$name.log" >&2; fail "$name：編不過"; }
}
