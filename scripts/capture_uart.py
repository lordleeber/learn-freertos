#!/usr/bin/env python3
"""從 --input（FIFO、序列埠或檔案）收 UART 輸出，寫出完整的行，直到事件時間到達 --until-ms 為止。
有 --send 時，同時把命令送進 --to，全部收到回應之後再收 500 ms 才停。

收到 FAULT、ASSERT（ESP32-C3 是 CPU halted.）也會停：韌體停住之後時間不再走，等下去只會逾時。停之前多收半秒，
如果韌體其實沒有停住，後面的事件會留在紀錄裡給 check_log.py 判定。

--window N：送出去、還沒收到回應的命令，合計最多 N bytes。填韌體 stream buffer 的大小，它就不可能滿。
--pace-ms T：每一條之間至少隔韌體時間 T 毫秒，像人在打字。模擬器收字不花時間，不隔開的話
1,000 條命令只要零點幾秒就送完，看不到命令造成的結果。
--window 0：故意不等，一次全部送出，只留最後一條，等到一陣子都沒有新的回應才送。

只決定何時送、何時停，不判斷對錯；對錯由 check_log.py 負責。
結束碼：0 收到指定時間、韌體停機，或等不到回應；3 對方先斷線。
"""
import argparse
import json
import os
import select
import sys
import time
from pathlib import Path

AFTER_HALT_S = 0.5
AFTER_REPLIES_MS = 500  # 最後一個回應之後再收多久（韌體的時間），才看得到命令造成的結果
QUIET_S = 0.5  # --window 0：多久沒有新的回應，就當作韌體已經處理完


def fields(line):
    return line.split(b",")


def tick(line):
    try:
        return int(fields(line)[1])
    except (IndexError, ValueError):
        return -1


def is_halt(line):
    if line.strip() == b"CPU halted.":  # ESP-IDF 出事時不用我們的格式，最後一行是這個
        return True
    return fields(line)[2:3] in ([b"FAULT"], [b"ASSERT"])


class Sender:
    """照 window 的規定，決定什麼時候送下一條命令。"""

    def __init__(self, fd, commands, window, patience, pace_ms):
        self.fd, self.window, self.patience, self.pace_ms = fd, window, patience, pace_ms
        self.now_ms = self.sent_ms = 0  # 韌體的時間：現在、上一次送的時候
        self.queue, blank = [], b""
        for text, reply in commands:  # 空行不會有回應，併進下一條命令裡一起算
            blank += text.encode("latin-1")
            if reply is not None:
                self.queue.append(blank)
                blank = b""
        self.out = b""  # 決定要送，但還沒寫進去的
        self.booted = False
        self.waiting = []  # 送了、還沒收到回應的，各是幾 bytes
        self.last = time.monotonic()  # 上一次有進展的時間
        self.done_ms = None  # 最後一個回應的時間

    def on_line(self, line):
        event = fields(line)[2:3]
        self.now_ms = max(self.now_ms, tick(line))
        if event == [b"BOOT"]:
            self.booted = True  # 更早的話，韌體還沒打開接收，送了會不見
        elif event == [b"RSP"]:
            self.waiting = self.waiting[1:]
            self.last = time.monotonic()
            if not self.queue and (not self.waiting or self.window == 0):
                self.done_ms = tick(line)

    def fill(self):
        if not self.booted:
            return
        while self.queue:
            text = self.queue[0]
            if self.now_ms - self.sent_ms < self.pace_ms:
                return
            if self.window:
                if self.waiting and sum(self.waiting) + len(text) > self.window:
                    return
            elif len(self.queue) == 1 and time.monotonic() - self.last < QUIET_S:
                return
            self.queue.pop(0)
            self.out += text
            self.waiting.append(len(text))
            self.sent_ms = self.now_ms
            self.last = time.monotonic()

    def gave_up(self):
        """已經送出去，卻等太久沒有回應。"""
        return bool(self.waiting) and self.done_ms is None and time.monotonic() - self.last > self.patience

    def write(self):
        n = os.write(self.fd, self.out[:select.PIPE_BUF])  # select 只保證寫得進這麼多
        self.out = self.out[n:]


def capture(fd, out, until_ms, sender=None):
    """回傳結束碼。直接讀 fd 而不用檔案物件，因為 select 看不到檔案物件裡的緩衝。"""
    pending, halted = b"", False
    while True:
        if sender:
            sender.fill()
        ready = select.select([fd], [sender.fd] if sender and sender.out else [], [],
                              AFTER_HALT_S if halted else 0.05 if sender else None)
        if ready[1]:
            sender.write()
        if sender and sender.gave_up():  # 少了回應，LED 和心跳還是會一直來，所以每一圈都要看
            return 0
        if not ready[0]:
            if halted:
                return 0
            continue
        chunk = os.read(fd, 65536)
        if not chunk:
            return 0 if halted else 3
        *lines, pending = (pending + chunk).split(b"\n")
        for line in lines:
            out.write(line + b"\n")
            if sender:
                sender.on_line(line)
            answered = not sender or (sender.done_ms is not None and tick(line) >= sender.done_ms + AFTER_REPLIES_MS)
            if tick(line) >= until_ms and answered:
                return 0
            halted = halted or is_halt(line)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--until-ms", type=int, required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--send", type=Path, help="commands.py 產生的 JSON")
    ap.add_argument("--to", help="命令要寫到哪裡")
    ap.add_argument("--window", type=int, default=128, metavar="N", help="還沒收到回應的命令最多幾 bytes，0 是不等，預設 128")
    ap.add_argument("--pace-ms", type=int, default=0, metavar="T", help="每一條之間至少隔幾毫秒（韌體的時間），預設 0")
    ap.add_argument("--patience", type=float, default=5, metavar="秒", help="多久沒有回應就放棄，預設 5")
    a = ap.parse_args()
    if a.send and not a.to:
        ap.error("--send 要搭配 --to")
    # 輸出不緩衝：逾時會被 SIGTERM 結束，已經收到的事件要留下來給人判斷
    with open(a.input, "rb", buffering=0) as uart, open(a.out, "wb", buffering=0) as out:
        sender = None
        if a.send:
            to = os.open(a.to, os.O_WRONLY | os.O_NONBLOCK)
            sender = Sender(to, json.loads(a.send.read_text()), a.window, a.patience, a.pace_ms)
        code = capture(uart.fileno(), out, a.until_ms, sender)
    if code:
        print("capture: UART 在指定時間之前就斷了", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
