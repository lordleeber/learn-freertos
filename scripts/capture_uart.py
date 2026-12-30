#!/usr/bin/env python3
"""從 --input（FIFO 或檔案）收 UART 輸出，寫出完整的行，直到事件時間到達 --until-ms 為止。

收到 FAULT 或 ASSERT 也會停：韌體停住之後時間不再走，等下去只會逾時。停之前多收半秒，
如果韌體其實沒有停住，後面的事件會留在紀錄裡給 check_log.py 判定。

只決定何時停，不判斷對錯；對錯由 check_log.py 負責。
結束碼：0 收到指定時間或韌體停機；3 對方先斷線。
"""
import argparse
import os
import select
import sys

AFTER_HALT_S = 0.5


def fields(line):
    return line.split(b",")


def tick(line):
    try:
        return int(fields(line)[1])
    except (IndexError, ValueError):
        return -1


def is_halt(line):
    return fields(line)[2:3] in ([b"FAULT"], [b"ASSERT"])


def capture(fd, out, until_ms):
    """回傳結束碼。直接讀 fd 而不用檔案物件，因為 select 看不到檔案物件裡的緩衝。"""
    pending, halted = b"", False
    while True:
        if halted and not select.select([fd], [], [], AFTER_HALT_S)[0]:
            return 0
        chunk = os.read(fd, 65536)
        if not chunk:
            return 0 if halted else 3
        *lines, pending = (pending + chunk).split(b"\n")
        for line in lines:
            out.write(line + b"\n")
            if tick(line) >= until_ms:
                return 0
            halted = halted or is_halt(line)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--until-ms", type=int, required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    # 輸出不緩衝：逾時會被 SIGTERM 結束，已經收到的事件要留下來給人判斷
    with open(a.input, "rb", buffering=0) as uart, open(a.out, "wb", buffering=0) as out:
        code = capture(uart.fileno(), out, a.until_ms)
    if code:
        print("capture: UART 在指定時間之前就斷了", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
