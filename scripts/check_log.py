#!/usr/bin/env python3
"""判定 UART 事件紀錄對不對。格式見 docs/protocol.md。

結束碼：0 通過；1 不通過；2 用法錯誤（argparse）。
"""
import argparse
import json
import re
import statistics
import sys
from dataclasses import dataclass, field
from pathlib import Path

PROTOCOL_VERSION = "1"
LINE_MAX = 64  # 含換行
ARG_COUNT = {"BOOT": 3, "LED": 2, "BTN": 1, "WORK": 1}

LINE_RE = re.compile(r"\$(\d+),(\d+),([A-Z]+)((?:,[^$,*]*)*)\*([0-9A-F]{2})", re.ASCII)
BSRR_RE = re.compile(r"(GPIO[A-Z]): unimplemented device write \(size 4, offset 0x018, value 0x([0-9a-f]{8})\)")
# (port, BSRR 值) -> (LED 編號, 亮不亮)。PC13 低電位點亮，PB0 高電位點亮
LED_WRITES = {
    ("GPIOC", 1 << 13): (0, 0), ("GPIOC", 1 << 29): (0, 1),
    ("GPIOB", 1 << 16): (1, 0), ("GPIOB", 1 << 0): (1, 1),
}
LED_INIT = [(0, 0), (1, 0)]


class BadLine(ValueError):
    pass


@dataclass(frozen=True)
class Record:
    seq: int
    ms: int
    evt: str
    args: tuple


@dataclass
class Result:
    errors: list = field(default_factory=list)
    records: list = field(default_factory=list)
    pressed: int = 0
    received: int = 0
    missed: list = field(default_factory=list)
    led_intervals: dict = field(default_factory=dict)


def parse_line(line):
    if len(line) + 1 > LINE_MAX:
        raise BadLine(f"超過 {LINE_MAX} 個字元")
    m = LINE_RE.fullmatch(line)
    if not m:
        raise BadLine("格式不對")
    x = 0
    for b in line[1:line.rindex("*")].encode("ascii", "replace"):
        x ^= b
    if x != int(m[5], 16):
        raise BadLine(f"檢查碼不符，應為 {x:02X}")
    return Record(int(m[1]), int(m[2]), m[3], tuple(m[4].split(",")[1:]))


def _check_stream(lines, res):
    for n, line in enumerate(lines, 1):
        try:
            res.records.append(parse_line(line))
        except BadLine as e:
            res.errors.append(f"第 {n} 行{e}：{line!r}")
    recs = res.records
    if not recs:
        res.errors.append("沒有任何有效事件")
        return
    if recs[0].evt != "BOOT" or recs[0].seq != 0:
        res.errors.append("第一筆不是序號 0 的 BOOT")
    prev = None
    for r in recs:
        if r.evt not in ARG_COUNT:
            res.errors.append(f"不認得的事件：{r}")
        elif len(r.args) != ARG_COUNT[r.evt]:
            res.errors.append(f"參數個數不對：{r}")
        elif r.evt == "BOOT" and r.args[2] != PROTOCOL_VERSION:
            res.errors.append(f"格式版本是 {r.args[2]}，這支腳本只認得 {PROTOCOL_VERSION}")
        elif r.evt != "BOOT" and r.args[-1] not in ("0", "1"):
            res.errors.append(f"最後一個參數要是 0 或 1：{r}")
        if prev is not None:
            if r.evt == "BOOT":
                res.errors.append(f"執行中途重啟（{prev.ms} ms 之後）")
            else:
                if r.seq != prev.seq + 1:
                    res.errors.append(f"序號不連續：{prev.seq} 之後是 {r.seq}")
                if r.ms < prev.ms:
                    res.errors.append(f"時間倒退：{prev.ms} ms 之後是 {r.ms} ms")
        prev = r


def _check_leds(res):
    last = {}
    for r in res.records:
        if r.evt != "LED" or len(r.args) != 2:
            continue
        led, on = int(r.args[0]), r.args[1]
        if led in last:
            if last[led][1] == on:
                res.errors.append(f"LED {led} 沒有交替亮滅：{r}")
            res.led_intervals.setdefault(led, []).append(r.ms - last[led][0])
        last[led] = (r.ms, on)


def _work_windows(records):
    out, start = [], None
    for r in records:
        if r.evt == "WORK" and r.args == ("1",):
            start = r.ms
        elif r.evt == "WORK" and r.args == ("0",) and start is not None:
            out.append((start, r.ms))
            start = None
    return out


def _check_buttons(res, presses, allow_missed_in_work):
    downs = [r.ms for r in res.records if r.evt == "BTN" and r.args == ("1",)]
    if presses and res.records[-1].ms < presses[-1][1]:
        res.errors.append(f"紀錄在 {res.records[-1].ms} ms 提早結束，最後一次按鍵還沒按完")
    windows = _work_windows(res.records)
    res.pressed = len(presses)
    used = set()
    for a, b in presses:
        # 韌體讀按鍵與記時間之間可能剛好跨過 1 ms，所以上限多容許 1 ms
        hit = next((i for i, t in enumerate(downs) if i not in used and a <= t <= b + 1), None)
        if hit is not None:
            used.add(hit)
            continue
        res.missed.append((a, b))
        explained = any(s <= a and b <= e for s, e in windows)
        if not explained:
            res.errors.append(f"漏接 {a}～{b} ms 的按鍵，而且無法用阻塞工作解釋")
        elif not allow_missed_in_work:
            res.errors.append(f"漏接 {a}～{b} ms 的按鍵（當時在做阻塞工作）")
    res.received = len(used)
    for i, t in enumerate(downs):
        if i not in used:
            res.errors.append(f"多出一次按鍵事件：{t} ms")


def _check_gpio(res, gpio):
    writes = []
    for line in gpio:
        m = BSRR_RE.search(line)
        if not m:
            continue
        key = (m[1], int(m[2], 16))
        if key not in LED_WRITES:
            res.errors.append(f"寫到不是 LED 的腳位：{line.strip()}")
            continue
        writes.append(LED_WRITES[key])
    if writes[:len(LED_INIT)] != LED_INIT:
        res.errors.append("開機時沒有先把兩個 LED 寫成滅")
        return
    writes = writes[len(LED_INIT):]
    claimed = [tuple(map(int, r.args)) for r in res.records if r.evt == "LED" and len(r.args) == 2]
    # 模擬器停下來之前可能多跑一小段，所以只比到 UART 紀錄結束為止
    if writes[:len(claimed)] != claimed:
        n = next((i for i, c in enumerate(claimed) if i >= len(writes) or writes[i] != c), 0)
        res.errors.append(f"第 {n + 1} 筆 LED 事件和實際寫入暫存器的內容不一致")


def check(lines, presses=None, gpio=None, allow_missed_in_work=False):
    res = Result()
    _check_stream(lines, res)
    if not res.records:
        return res
    _check_leds(res)
    if presses is not None:
        _check_buttons(res, presses, allow_missed_in_work)
    if gpio is not None:
        _check_gpio(res, gpio)
    return res


def summary(res):
    out = []
    if res.records:
        out.append(f"事件 {len(res.records)} 筆，最後時間 {res.records[-1].ms} ms")
    for led, iv in sorted(res.led_intervals.items()):
        out.append(f"LED {led} 半週期 {len(iv)} 個：最小 {min(iv)}／中位 {statistics.median(iv):g}／最大 {max(iv)} ms")
    if res.pressed:
        out.append(f"按鍵 {res.pressed} 次，收到 {res.received} 次，漏接 {len(res.missed)} 次 {res.missed or ''}".rstrip())
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log", type=Path)
    ap.add_argument("--presses", type=Path, help="presses.py 產生的 JSON")
    ap.add_argument("--gpio-log", type=Path, help="QEMU -d unimp 的輸出")
    ap.add_argument("--allow-missed-in-work", action="store_true",
                    help="漏接若完全落在阻塞工作期間，視為已知缺陷（只給裸機基線用）")
    a = ap.parse_args()
    lines = a.log.read_text("ascii", "replace").splitlines()
    presses = [tuple(p) for p in json.loads(a.presses.read_text())] if a.presses else None
    gpio = a.gpio_log.read_text("utf-8", "replace").splitlines() if a.gpio_log else None
    res = check(lines, presses, gpio, a.allow_missed_in_work)
    print("\n".join(summary(res)))
    for e in res.errors:
        print(f"不通過：{e}")
    print("結果：" + ("不通過" if res.errors else "通過"))
    return 1 if res.errors else 0


if __name__ == "__main__":
    sys.exit(main())
