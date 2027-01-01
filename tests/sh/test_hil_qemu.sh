#!/usr/bin/env bash
# 把樂鑫的 QEMU 當成板子，跑一次上板腳本的自動部分，說明見 tests/hil/qemu_board.py。
# 沒有安裝 ESP-IDF 的話回傳 77，CTest 會記成略過。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
. "$ROOT/scripts/esp32c3_env.sh"
[[ -f $ESP_READY ]] || { echo "沒有安裝 ESP-IDF，略過。要跑的話先執行 scripts/setup_esp32c3.sh"; exit 77; }

TMPDIR=$WORK "$ESP_PYTHON" "$ROOT/tests/hil/qemu_board.py" "$ESP_QEMU" "$WORK/hil" || fail "上板腳本沒有全部通過"
[[ -s $WORK/hil.zip ]] || fail "沒有打包結果"
(($(grep -c '^通過' "$WORK/hil/summary.txt") == 6)) || fail "應該有 6 項"
[[ $(grep -c 'Hash of data verified' "$WORK"/hil/flash-*.txt | grep -c ':3$') == 3 ]] || fail "三個韌體各有三段要燒"
! grep -q MAC "$WORK"/hil/* || fail "紀錄裡留著晶片的編號"
