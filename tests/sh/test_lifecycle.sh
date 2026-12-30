#!/usr/bin/env bash
# sim_test.sh 在正常結束、逾時、Ctrl-C、SIGTERM 之後，結束碼要正確，而且不能留下程序或暫存檔。
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
WORK=$(mktemp -d)
trap 'rm -rf -- "$WORK"' EXIT
export TMPDIR=$WORK/tmp # 只看這次測試自己開的程序，不受其他 QEMU 影響
mkdir "$TMPDIR"

expect() { # <名稱> <預期結束碼> <實際結束碼>
    [[ $2 == "$3" ]] || { echo "$1：結束碼應為 $2，實際是 $3"; cat "$WORK/log"; exit 1; }
    if pgrep -af -- "$TMPDIR/"; then echo "$1：留下了上面的程序"; exit 1; fi
    [[ -z $(ls -A "$TMPDIR") ]] || { echo "$1：留下了暫存檔"; exit 1; }
    echo "$1：結束碼 $3，沒有殘留"
}

code=0
"$ROOT/scripts/sim_test.sh" "$WORK/out" >"$WORK/log" 2>&1 || code=$?
expect 正常結束 0 "$code"

code=0
SIM_LIMIT_S=1 SIM_UNTIL_MS=999999999 "$ROOT/scripts/sim_test.sh" "$WORK/out" >"$WORK/log" 2>&1 || code=$?
expect 逾時 2 "$code"

interrupt() { # <SIG> <要執行的腳本> <輸出目錄>
    local sig=$1 pid want
    # 背景工作預設會忽略 SIGINT，用 python 還原成預設行為再執行
    SIM_UNTIL_MS=999999999 python3 -c '
import os, signal, sys
signal.signal(signal.SIGINT, signal.SIG_DFL)
os.execv(sys.argv[1], sys.argv[1:])' "$ROOT/scripts/$2" "$3" >"$WORK/log" 2>&1 &
    pid=$!
    # 等 QEMU 真的起來才中斷，否則測不到清理
    for _ in {1..100}; do pgrep -f -- "qemu-system-arm.*$TMPDIR/" >/dev/null && break; sleep 0.1; done
    pgrep -f -- "qemu-system-arm.*$TMPDIR/" >/dev/null || { echo "QEMU 沒有啟動"; cat "$WORK/log"; exit 1; }
    kill "-$sig" "$pid"
    code=0
    wait "$pid" || code=$?
    [[ $sig == INT ]] && want=130 || want=143
    expect "$2 收到 SIG$sig" "$want" "$code"
}
for sig in INT TERM; do interrupt "$sig" sim_test.sh "$WORK/out"; done
# 三個模擬同時在背景跑的時候按 Ctrl-C，也要全部收掉
interrupt INT baseline_test.sh "$WORK/base"

# 測試腳本自己在背景跑模擬、又中途失敗時，lib.sh 要把背景的模擬收乾淨才結束
cat >"$WORK/failing_test.sh" <<'S'
. "$1/tests/sh/lib.sh"
SIM_UNTIL_MS=999999999 "$ROOT/scripts/sim_test.sh" "$WORK/bg" &
for _ in {1..100}; do pgrep -f -- "qemu-system-arm.*$TMPDIR/" >/dev/null && break; sleep 0.1; done
fail "故意失敗"
S
code=0
bash "$WORK/failing_test.sh" "$ROOT" >"$WORK/log" 2>&1 || code=$?
expect 測試中途失敗 1 "$code"
