#!/usr/bin/env bash
# ESP32-C3 的韌體在樂鑫的 QEMU 上：
#   驗收     scripts/esp32c3_test.sh 的三項都要通過
#   repeat   同一個韌體再跑一次 60 秒，UART 要逐字相同
#   stm32    STM32 的韌體也跑 60 秒：兩顆晶片送出的事件，時間與內容都要相同
#   assert、stack、hog  故意出事：ESP-IDF 會停住並印出原因，判定一定要不通過
#   nodog    對照組，同 hog 但關掉看門狗：沒有人發現
# 沒有安裝 ESP-IDF 的話回傳 77，CTest 會記成略過。
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
[[ -d $ROOT/.tools/esp-idf ]] || { echo "沒有安裝 ESP-IDF，略過。要跑的話先執行 scripts/setup_esp32c3.sh"; exit 77; }
export SIM_BOARD=esp32c3

trouble() { # <名稱> <送給韌體的字> <看門狗>；結束碼寫進 $WORK/<名稱>.code
    local code=0
    echo "[[\"$2\", [\"-\"]]]" >"$WORK/$1.json"
    SIM_WATCHDOG=$3 SIM_COMMANDS=$WORK/$1.json SIM_FIRMWARE=$ROOT/build/esp32c3/trouble.bin SIM_UNTIL_MS=7100 \
        "$ROOT/scripts/sim_test.sh" "$WORK/$1.sim" --esp-idf --beat-ms 500 >"$WORK/$1.out" 2>&1 || code=$?
    echo "$code" >"$WORK/$1.code"
}
says() { # <名稱> <預期結束碼> <UART 裡要有的字>
    [[ $(<"$WORK/$1.code") == "$2" ]] || { cat "$WORK/$1.out" >&2; fail "$1：結束碼 $(<"$WORK/$1.code")，應為 $2"; }
    grep -qE "$3" "$WORK/$1.sim/uart.log" || { cat "$WORK/$1.sim/uart.log" >&2; fail "$1：UART 裡沒有「$3」"; }
}
accept() { "$ROOT/scripts/esp32c3_test.sh" "$WORK/accept" >"$WORK/accept.out" 2>&1 && echo 0 >"$WORK/accept.code" || echo $? >"$WORK/accept.code"; }
repeat() {
    SIM_FIRMWARE=$ROOT/build/esp32c3/rtos.bin SIM_UNTIL_MS=60050 \
        "$ROOT/scripts/sim_test.sh" "$WORK/repeat.sim" --esp-idf >"$WORK/repeat.out" 2>&1 || true
}

stm32() {
    SIM_BOARD=qemu SIM_FIRMWARE=$ROOT/build/qemu/rtos.bin SIM_UNTIL_MS=60050 \
        "$ROOT/scripts/sim_test.sh" "$WORK/stm32.sim" --beat-ms 500 >"$WORK/stm32.out" 2>&1 || true
}
# 只留事件的時間與內容。拿掉序號與檢查碼；BOOT 是板子名稱，STAT 與 TASK 是記憶體和微秒，本來就不同
events() { sed -nE '/^\$[0-9]+,([0-9]{1,4}|[0-5][0-9]{4}),/{/,(BOOT|STAT|TASK),/d; s/^\$[0-9]+,(.*)\*..$/\1/p}' "$1"; }

accept &
repeat &
stm32 &
trouble assert a 0 &
trouble stack s 0 &
trouble hog h 1 &
trouble nodog h 0 &
wait

cat "$WORK/accept.out"
[[ $(<"$WORK/accept.code") == 0 ]] || fail "驗收沒有通過"
# 模擬器停下來之前可能多跑一小段，所以只比到第一份的結尾
n=$(wc -l <"$WORK/accept/task/uart.log")
same_uart "$WORK/accept/task/uart.log" <(head -n "$n" "$WORK/repeat.sim/uart.log")
echo "再跑一次：$n 行逐字相同"

events "$WORK/stm32.sim/uart.log" >"$WORK/stm32.events"
events "$WORK/accept/task/uart.log" >"$WORK/c3.events"
(($(wc -l <"$WORK/stm32.events") > 800)) || fail "STM32 的事件太少"
diff "$WORK/stm32.events" "$WORK/c3.events" | head -n 20 || true
cmp "$WORK/stm32.events" "$WORK/c3.events" || fail "兩顆晶片的事件不同"
echo "和 STM32 比：60 秒內 $(wc -l <"$WORK/c3.events") 筆事件，時間與內容都相同"

says assert 1 'assert failed: culprit_task trouble\.c'
says stack 1 'CPU halted\.' # QEMU 沒有模擬 ESP32-C3 的 stack 護欄，所以這裡只要求它有停住
says hog 1 'CPU 0: culprit'
says nodog 0 ',BEAT,13\*'
echo "出事時會停住，而且判定抓得到；關掉看門狗就抓不到佔著 CPU 的 task"
