#!/usr/bin/env python3
"""產生按鍵時間表。同一個 seed 永遠得到同一份，測試才能重現。

輸出兩種格式：JSON 給 check_log.py 對答案，Intel HEX 給 QEMU 放進記憶體，
由 board/qemu/port.c 依時間表決定按鍵準位。

用 HEX 而不用二進位檔，是因為這塊 QEMU 板子把 ram_size 設成 0，
loader 會以為沒有空間而拒絕載入二進位檔。
"""
import argparse
import json
import random
import struct
from pathlib import Path

# 這三個值和 board/qemu/port.c 必須一致
ADDRESS = 0x10000000
MAGIC = 0x3159454B  # "KEY1"，little-endian
MAX_PRESSES = 1000


def schedule(seed, count, width=(10, 40), gap=(150, 600), start=500):
    """回傳 [(按下毫秒, 放開毫秒)]，按下算在內、放開不算。"""
    rng = random.Random(seed)
    out, t = [], start
    for _ in range(count):
        w = rng.randint(*width)
        out.append((t, t + w))
        t += w + rng.randint(*gap)
    return out


def to_binary(presses):
    data = struct.pack("<II", MAGIC, len(presses))
    return data + b"".join(struct.pack("<II", a, b) for a, b in presses)


def to_ihex(address, data):
    def record(kind, offset, payload=b""):
        raw = struct.pack(">BHB", len(payload), offset, kind) + payload
        return ":" + (raw + bytes([-sum(raw) & 0xFF])).hex().upper() + "\n"

    assert address & 0xFFFF == 0 and len(data) <= 0x10000
    out = record(4, 0, struct.pack(">H", address >> 16))
    out += "".join(record(0, i, data[i:i + 16]) for i in range(0, len(data), 16))
    return out + record(1, 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--count", type=int, default=20)
    ap.add_argument("--json", type=Path, required=True)
    ap.add_argument("--hex", type=Path, required=True)
    a = ap.parse_args()
    if not 0 < a.count <= MAX_PRESSES:
        ap.error(f"--count 要在 1～{MAX_PRESSES} 之間")
    p = schedule(a.seed, a.count)
    a.json.write_text(json.dumps(p) + "\n")
    a.hex.write_text(to_ihex(ADDRESS, to_binary(p)))


if __name__ == "__main__":
    main()
