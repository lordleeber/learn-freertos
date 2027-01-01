#!/usr/bin/env bash
# 在 QEMU 跑一次韌體：依固定的時間表按按鍵、收 UART、交給 check_log.py 判定。
#
# 用法：scripts/sim_test.sh [輸出目錄 [check_log.py 的參數...]]        預設 build/sim
#   沒有給判定參數時，跑的是裸機基線：核對按鍵，並容許阻塞工作造成的漏接。
#   有給時就照給的判定，不核對按鍵。LED 的暫存器寫入每次都核對。
#
# 環境變數（平常不必設）：
#   SIM_BOARD     qemu（預設，STM32）或 esp32c3。esp32c3 一定要給 SIM_FIRMWARE、SIM_UNTIL_MS 與判定參數，
#                 而且它沒有模擬 GPIO：按鍵讀起來永遠是按著，也不核對 LED 的暫存器寫入
#   SIM_WATCHDOG  1：打開 ESP32-C3 的看門狗。預設關掉，和官方的 idf.py qemu 一樣
#   SIM_FIRMWARE  要跑哪個 .bin，預設是裸機的 build/qemu/superloop.bin
#   SIM_PRESSES   按幾次按鍵，預設 20
#   SIM_FIRST_MS  第一次按下在第幾毫秒，預設 500。0 代表開機前就按著
#   SIM_HOLD      1：從開機起一直按著不放，要搭配 SIM_UNTIL_MS。ESP32-C3 的 QEMU 本來就是這樣
#   SIM_BOUNCE    1：按鍵加上抖動與雜訊
#   SIM_INJECT    1：每個邊緣都從外部送進 PA0，觸發真正的中斷（superloop 用輪詢，不需要）
#   SIM_COMMANDS  commands.py 產生的 JSON：把裡面的命令送進 UART，全部收到回應之後才結束
#   SIM_WINDOW    還沒收到回應的命令最多幾 bytes，預設 128；0 是不等，一次全部送出
#   SIM_PACE_MS   每一條命令之間至少隔幾毫秒（模擬時間），預設 0
#   SIM_TRACE     額外記進 qemu.log 的項目（QEMU -d 的名稱），例如 int 是每一次進中斷
#   SIM_LIMIT_S   最多跑幾秒（真實時間），預設 60
#   SIM_UNTIL_MS  跑到模擬時間的第幾毫秒，預設是最後一次按鍵之後 1 秒
#
# 結束碼：0 通過；1 判定不通過或環境不對；2 逾時或 QEMU 中途結束；
#         3 結束後還有殘留程序；130／143 被 Ctrl-C／SIGTERM 中斷
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
BOARD=${SIM_BOARD:-qemu}
QEMU=$ROOT/.tools/qemu-arm/bin/qemu-system-arm
FIRMWARE=${SIM_FIRMWARE:-$ROOT/build/qemu/superloop.bin}
LIMIT=${SIM_LIMIT_S:-60}

if [[ $BOARD == esp32c3 ]]; then
    . "$ROOT/scripts/esp32c3_env.sh"
    QEMU=$ESP_QEMU
    [[ -n ${SIM_FIRMWARE:-} && -n ${SIM_UNTIL_MS:-} && $# -ge 2 && ${SIM_INJECT:-0} == 0 ]] ||
        { echo "sim: esp32c3 要給 SIM_FIRMWARE、SIM_UNTIL_MS 與判定參數，而且不能注入按鍵" >&2; exit 1; }
elif [[ $BOARD != qemu ]]; then
    echo "sim: SIM_BOARD 要是 qemu 或 esp32c3，目前是「$BOARD」" >&2
    exit 1
fi

# 少了 pgrep，下面的殘留檢查會變成永遠通過
command -v pgrep >/dev/null || { echo "sim: 找不到 pgrep，請安裝 procps" >&2; exit 1; }
[[ -x $QEMU ]] || { echo "sim: 找不到 QEMU，請先執行 scripts/setup.sh（ESP32-C3 是 scripts/setup_esp32c3.sh）" >&2; exit 1; }
[[ -f $FIRMWARE ]] || { echo "sim: 找不到 $FIRMWARE，請先編譯 $BOARD 韌體" >&2; exit 1; }

mkdir -p "${1:-$ROOT/build/sim}"
OUT=$(cd "${1:-$ROOT/build/sim}" && pwd)
JUDGE=("${@:2}")
((${#JUDGE[@]})) || JUDGE=(--presses "$OUT/presses.json" --allow-missed-in-work)
RUN=$(mktemp -d "${TMPDIR:-/tmp}/sim.XXXXXXXX") # 名稱唯一，pgrep 靠它認出這一次的程序
pids=()

cleanup() {
    local code=$? pid
    trap - EXIT INT TERM
    # 平常殺整個 process group；若剛好在 setsid 生效之前被中斷，就只殺那個程序
    for pid in "${pids[@]}"; do
        kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
    done
    for _ in {1..30}; do
        pgrep -f -- "$RUN" >/dev/null || break
        sleep 0.1
    done
    if pgrep -f -- "$RUN" >/dev/null; then
        for pid in "${pids[@]}"; do kill -KILL -- "-$pid" 2>/dev/null || true; done
        sleep 0.2
    fi
    if pgrep -af -- "$RUN" >&2; then
        echo "sim: 上面的程序沒有清掉" >&2
        code=3
    fi
    rm -rf -- "$RUN"
    exit "$code"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

presses=(--seed 1 --count "${SIM_PRESSES:-20}" --start "${SIM_FIRST_MS:-500}" --json "$OUT/presses.json" --edges "$OUT/edges.json" --hex "$RUN/presses.hex")
[[ ${SIM_BOUNCE:-0} == 0 ]] || presses+=(--bounce)
if [[ ${SIM_HOLD:-0} != 0 ]]; then
    [[ -n ${SIM_UNTIL_MS:-} ]] || { echo "sim: SIM_HOLD 要搭配 SIM_UNTIL_MS" >&2; exit 1; }
    presses+=(--hold --start 0)
fi
python3 "$ROOT/scripts/presses.py" "${presses[@]}"
UNTIL=${SIM_UNTIL_MS:-$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[-1][1] + 1000)' "$OUT/presses.json")}
rm -f "$OUT/uart.log" "$OUT/qemu.log"
mkfifo "$RUN/uart" "$RUN/tx"
control=() send=()
[[ -z ${SIM_COMMANDS:-} ]] || send=(--send "$SIM_COMMANDS" --to "$RUN/tx" --window "${SIM_WINDOW:-128}" --pace-ms "${SIM_PACE_MS:-0}")
# -S：先停在開機的那一刻，等 inject_edges.py 接上才開始跑
[[ ${SIM_INJECT:-0} == 0 ]] ||
    control=(-S -gdb "unix:$RUN/gdb,server=on,wait=off" -qtest "unix:$RUN/qtest,server=on,wait=off" -qtest-log /dev/null)

if [[ $BOARD == esp32c3 ]]; then
    # 晶片從 flash 開機，所以給它一整顆 flash 的內容。efuse 是晶片出廠時燒好的資料。
    # 兩個 QEMU 都會寫回去，用複本才不會改到原檔
    cp "$FIRMWARE" "$RUN/flash.bin"
    cp "${FIRMWARE%/*}/efuse.bin" "$RUN/efuse.bin"
    watchdog=true
    [[ ${SIM_WATCHDOG:-0} == 0 ]] || watchdog=false
    machine=(-M esp32c3 -nic none
        -drive "file=$RUN/flash.bin,if=mtd,format=raw"
        -drive "file=$RUN/efuse.bin,if=none,format=raw,id=efuse"
        -global driver=nvram.esp32c3.efuse,property=drive,value=efuse
        -global "driver=timer.esp32c3.timg,property=wdt_disable,value=$watchdog")
    gpio=() format=(--esp-idf)
else
    machine=(-M olimex-stm32-h405 -kernel "$FIRMWARE" -device loader,file="$RUN/presses.hex")
    gpio=(--gpio-log "$OUT/qemu.log") format=()
fi

# -icount：時間由執行的指令數換算，每次結果相同；sleep=off：閒置時直接跳到下一個中斷
# 輸入用 <> 開（可讀也可寫），沒有人要送命令時才不會停在這裡等，也不會收到「輸入結束」
# 外面包一層 timeout，就算這支腳本被 SIGKILL，QEMU 也會自己結束
setsid timeout -k 2 "$((LIMIT + 5))" "$QEMU" \
    "${machine[@]}" \
    -icount shift=3,align=off,sleep=off \
    -display none -monitor none -serial stdio \
    -d "unimp,guest_errors${SIM_TRACE:+,$SIM_TRACE}" -D "$OUT/qemu.log" "${control[@]}" \
    <>"$RUN/tx" >"$RUN/uart" 2>"$OUT/qemu.stderr" &
pids+=($!)
setsid timeout -k 2 "$LIMIT" python3 "$ROOT/scripts/capture_uart.py" \
    --until-ms "$UNTIL" --input "$RUN/uart" --out "$OUT/uart.log" "${send[@]}" &
capture=$!
pids+=("$capture")
if ((${#control[@]})); then
    # 注入出錯時模擬器會一直停著，所以把 capture 也停掉，不要等到逾時
    setsid bash -c 'python3 -I "$1" "${@:3}" || kill -TERM -- "-$2"' _ "$ROOT/scripts/inject_edges.py" "$capture" \
        --edges "$OUT/edges.json" --firmware "$FIRMWARE" --qtest "$RUN/qtest" --gdb "$RUN/gdb" &
    pids+=($!)
fi

# 放到背景再 wait，收到訊號時 trap 才會馬上執行
code=0
wait "$capture" || code=$?
if ((code != 0)); then
    if ((code == 124)); then
        echo "sim: 逾時，$LIMIT 秒內沒有跑到 $UNTIL ms。已收到的部分判定如下：" >&2
        { python3 "$ROOT/scripts/check_log.py" "$OUT/uart.log" "${format[@]}" || true; } | tail -n 10 >&2
    else
        echo "sim: UART 紀錄沒有收完（capture 結束碼 $code）" >&2
        cat "$OUT/qemu.stderr" >&2
    fi
    exit 2
fi

python3 "$ROOT/scripts/check_log.py" "$OUT/uart.log" "${format[@]}" "${gpio[@]}" "${JUDGE[@]}"
