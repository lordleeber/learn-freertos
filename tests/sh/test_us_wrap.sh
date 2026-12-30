#!/usr/bin/env bash
# 量 CPU 使用率的微秒計數只有 32 位元，約 71.6 分鐘歸零一次。歸零時不能把正在執行的那一段弄丟。
# 讓它從離歸零還有 260 ms 的地方開始：那時是 IDLE 從 200 ms 連續執行到 330 ms 的中間，
# 弄丟的話，第一次回報的那段時間會比時間戳記少 2.6%。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

build_variant wrap rtos -DEXTRA_DEFINES="US_COUNTER_START=$((2 ** 32 - 260000))u"
SIM_FIRMWARE=$WORK/wrap/rtos.bin SIM_UNTIL_MS=10500 SIM_LIMIT_S=20 \
    "$ROOT/scripts/sim_test.sh" "$WORK/sim" --beat-ms 500 --min-status 2 >"$WORK/out" 2>&1 ||
    { cat "$WORK/out" >&2; fail "計數歸零時，CPU 使用率算錯了"; }
echo "計數歸零前後，微秒計數都沒有少算"
