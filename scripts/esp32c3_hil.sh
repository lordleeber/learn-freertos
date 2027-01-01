#!/usr/bin/env bash
# 把韌體燒進 ESP32-C3-DevKitM-1，跑 Step 15b 的驗收。先執行過 scripts/setup_esp32c3.sh，再插上板子。
#
# 用法：scripts/esp32c3_hil.sh [--auto | --hands] [--port /dev/ttyUSB0]        說明見 esp32c3_hil.py
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
. "$ROOT/scripts/esp32c3_env.sh"
[[ -f $ESP_READY ]] || { echo "esp32c3_hil: 還沒有安裝完，請先執行 scripts/setup_esp32c3.sh" >&2; exit 2; }

echo "編譯三個韌體，第一次大約要幾分鐘 …"
"$ROOT/scripts/esp32c3_build.sh" rtos burst trouble
exec "$ESP_PYTHON" "$ROOT/scripts/esp32c3_hil.py" "$@"
