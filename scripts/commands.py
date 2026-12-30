#!/usr/bin/env python3
"""產生要送給韌體的命令，以及每一條應得的回應。同一個 seed 永遠得到同一份。

輸出 JSON：[[送出的字, [結果, 命令, 數值] 或 null], ...]，null 是空行，不會有回應。
規定見 docs/protocol.md 的「PC 送給韌體的命令」。這裡刻意不和韌體共用程式，兩邊各自照文件寫，才對得出錯。

最後一定是空行加 stat，讓韌體回報收到幾個 bytes。
"""
import argparse
import json
import random
import string
from pathlib import Path

LED_MIN, LED_MAX, LINE_MAX = 20, 10000, 32
FAULTS = {"stack": 1, "heap": 3, "cpu": 4, "assert": 5}
# 結尾先送一個空行：前面剛掉過字的話，記號會落在這一行，stat 才不會被拖累
CLOSE = [["\n", None], ["stat\n", ["OK", "stat", 0]]]


def ok_led(rng):
    v = rng.randint(LED_MIN, 1000)  # 再慢的話，測試時間內看不到它切換
    return f"{' ' * rng.choice((0, 0, 0, 2))}led{' ' * rng.choice((1, 1, 1, 3))}{v}", ["OK", "led", v]


def unknown(rng):
    word = "".join(rng.choices(string.ascii_letters + string.digits + "$,*!", k=rng.randint(1, 10)))
    return (word, ["UNKNOWN", "-", 0]) if word not in ("help", "stat", "led", "fault") else ok_led(rng)


def bad_argument(rng):
    return rng.choice((
        ("led", ["ARG", "led", 0]), (f"led {LED_MIN - 1}", ["ARG", "led", 0]), (f"led {LED_MAX + 1}", ["ARG", "led", 0]),
        ("led 2x", ["ARG", "led", 0]), (f"led {2**32 + 250}", ["ARG", "led", 0]), ("stat now", ["ARG", "stat", 0]),
        ("help led", ["ARG", "help", 0]), ("fault", ["ARG", "fault", 0]), ("fault disk", ["ARG", "fault", 0])))


def too_long(rng):
    return "led 250" + " " * rng.randint(LINE_MAX - 6, 90), ["LONG", "-", 0]


def garbled(rng):
    text = "led 250"
    at = rng.randrange(len(text) + 1)
    return text[:at] + chr(rng.choice((0, 1, 8, 9, 27, 127, 128, 255))) + text[at:], ["GARBLED", "-", 0]


def fault_off(rng):
    """正式的韌體沒有把觸發故障編進來，要回答 OFF 而不是真的當掉。"""
    kind = rng.choice(list(FAULTS))
    return f"fault {kind}", ["OFF", "fault", FAULTS[kind]]


KINDS = ((ok_led, 66), (unknown, 8), (bad_argument, 8), (too_long, 4), (garbled, 4), (fault_off, 4),
         (lambda _: ("help", ["OK", "help", 0]), 3), (lambda _: ("stat", ["OK", "stat", 0]), 3))


def mixed(rng, count):
    out = []
    makers, weights = zip(*KINDS)
    for make in rng.choices(makers, weights, k=count - 1):
        text, reply = make(rng)
        out.append([text + rng.choice(("\n", "\n", "\r\n", "\r")), reply])
        if rng.random() < 0.03:
            out.append([rng.choice(("\n", "  \n")), None])
    return out + CLOSE


def flood(count):
    """數值都不一樣，丟掉任何一段之後才看得出剩下的是不是真的送過。"""
    if count - 1 > LED_MAX - 1000:
        raise SystemExit("commands: 數值不夠用，--flood 最多 9001 條")
    return [[f"led {1000 + i}\n", ["OK", "led", 1000 + i]] for i in range(count - 1)] + CLOSE


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--count", type=int, default=1000, help="有回應的命令一共幾條，含最後的 stat，預設 1000")
    ap.add_argument("--flood", action="store_true", help="只有 led，拿來送到韌體來不及收")
    ap.add_argument("--text", nargs="+", metavar="命令", help="不用亂數，改送這幾條，例如 --text help 'led 100'；不核對回應時用")
    ap.add_argument("--json", type=Path, required=True)
    a = ap.parse_args()
    if a.text:
        out = [[text + "\n", ["?", "?", 0]] for text in a.text]
    else:
        out = flood(a.count) if a.flood else mixed(random.Random(a.seed), a.count)
    a.json.write_text(json.dumps(out))


if __name__ == "__main__":
    main()
