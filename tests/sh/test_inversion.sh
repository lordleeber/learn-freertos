#!/usr/bin/env bash
# 優先權反轉：同一個實驗跑四次，只改鎖的種類與中優先權 task 的工作量。每次 10 秒、49 輪。
#   semaphore：mid 每一輪都先於 high 完成；mid 的工作變 4 倍，high 就等得更久
#   mutex：    一輪都不會；mid 的工作變 4 倍，high 等的時間不變
# 只比趨勢。QEMU 的毫秒數不代表板子。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

run() { # <名稱> <SHARE_USE_MUTEX> <MID_SCALE> <yes|no>
    build_variant "$1" inversion "-DEXTRA_DEFINES=SHARE_USE_MUTEX=$2;MID_SCALE=$3"
    SIM_FIRMWARE=$WORK/$1/inversion.bin SIM_UNTIL_MS=10000 SIM_LIMIT_S=90 \
        "$ROOT/scripts/sim_test.sh" "$WORK/$1.sim" --inversion "$4" --min-rounds 48 >"$WORK/$1.out" 2>&1 ||
        { cat "$WORK/$1.out" >&2; fail "$1：不通過"; }
}
pids=()
run semaphore_x1 0 1 yes & pids+=($!)
run semaphore_x4 0 4 yes & pids+=($!)
run mutex_x1 1 1 no & pids+=($!)
run mutex_x4 1 4 no & pids+=($!)
for pid in "${pids[@]}"; do wait "$pid"; done

for name in semaphore_x1 semaphore_x4 mutex_x1 mutex_x4; do
    echo "== $name"
    grep -E '^(共|高優先權|低優先權)' "$WORK/$name.out"
done
longest() { sed -n 's/^高優先權等鎖：.*最長 \([0-9]*\) ms$/\1/p' "$WORK/$1.out"; }
prio() { sed -n 's/^低優先權放開鎖之前的優先權：//p' "$WORK/$1.out"; }
s1=$(longest semaphore_x1) s4=$(longest semaphore_x4) m1=$(longest mutex_x1) m4=$(longest mutex_x4)
((s4 > 2 * s1)) || fail "semaphore：mid 的工作變 4 倍，high 的等待卻沒有明顯變長（$s1 → $s4 ms）"
((m4 - m1 <= 1 && m1 - m4 <= 1)) || fail "mutex：mid 的工作變 4 倍，high 的等待跟著變了（$m1 → $m4 ms）"
[[ $(prio semaphore_x1) == 2 && $(prio mutex_x1) == 4 ]] || fail "只有 mutex 應該把 low 的優先權調高"
echo "mid 的工作變 4 倍時，high 最長的等待：semaphore $s1 → $s4 ms，mutex $m1 → $m4 ms"
