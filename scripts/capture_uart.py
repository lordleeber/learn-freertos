#!/usr/bin/env python3
"""從 --input（FIFO 或檔案）收 UART 輸出，寫出完整的行，直到事件時間到達 --until-ms 為止。

只看時間欄位決定何時停，不判斷對錯；對錯由 check_log.py 負責。
結束碼：0 收到指定時間；3 對方先斷線。
"""
import argparse
import sys


def tick(line):
    parts = line.split(b",", 2)
    try:
        return int(parts[1])
    except (IndexError, ValueError):
        return -1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--until-ms", type=int, required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    # 輸出不緩衝：逾時會被 SIGTERM 結束，已經收到的事件要留下來給人判斷
    with open(a.input, "rb") as uart, open(a.out, "wb", buffering=0) as out:
        for line in uart:
            if not line.endswith(b"\n"):
                break
            out.write(line)
            if tick(line) >= a.until_ms:
                return 0
    print("capture: UART 在指定時間之前就斷了", file=sys.stderr)
    return 3


if __name__ == "__main__":
    sys.exit(main())
