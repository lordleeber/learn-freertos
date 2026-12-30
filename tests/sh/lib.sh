# 給 tests/sh/ 的腳本 source 用：編一份設定不同的韌體，放在各自的暫存目錄。
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
WORK=$(mktemp -d)

# 在背景跑的編譯與模擬，指令裡都有 $WORK。中途失敗時要先收掉它們再刪目錄，
# 否則 QEMU 會繼續佔著 CPU，拖慢同時在跑的其他測試。
cleanup() {
    local code=$?
    trap - EXIT
    pkill -TERM -f -- "$WORK/" || true
    for _ in {1..50}; do
        pgrep -f -- "$WORK/" >/dev/null || break
        sleep 0.1
    done
    rm -rf -- "$WORK"
    exit "$code"
}
trap cleanup EXIT

fail() { echo "$*" >&2; exit 1; }

# same_uart <紀錄> <紀錄>：兩份要逐字相同。偶爾會差在 IDLE 的 CPU 微秒數，原因還不知道（docs/baseline.md），
# 所以不同的時候把兩份都留下來
same_uart() {
    local keep=$ROOT/build/different/$(date +%Y%m%d-%H%M%S)-$$
    if ! diff "$1" "$2" >"$WORK/diff"; then
        mkdir -p "$keep"
        cp "$1" "$keep/a.log"
        cp "$2" "$keep/b.log"
        head -n 20 "$WORK/diff" >&2
        fail "兩次的 UART 輸出不同，紀錄留在 $keep"
    fi
}

# build_variant <名稱> <target> [cmake 參數...]：編好後 .bin 在 $WORK/<名稱>/<target>.bin
build_variant() {
    local name=$1 target=$2
    shift 2
    cmake -S "$ROOT" -B "$WORK/$name" -G Ninja -DBOARD=qemu \
        -DCMAKE_TOOLCHAIN_FILE="$ROOT/cmake/arm-none-eabi.cmake" "$@" >"$WORK/$name.log" 2>&1 &&
        cmake --build "$WORK/$name" --target "$target" >>"$WORK/$name.log" 2>&1 ||
        { cat "$WORK/$name.log" >&2; fail "$name：編不過"; }
}
