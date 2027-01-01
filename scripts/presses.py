#!/usr/bin/env python3
"""產生按鍵時間表。同一個 seed 永遠得到同一份，測試才能重現。

輸出三種格式：
  --json   真正按了幾次：[[按下毫秒, 放開毫秒], ...]，給 check_log.py 對答案
  --hex    準位什麼時候是「按著」（含抖動與雜訊），由 QEMU 的 loader 放進記憶體，
           board/qemu/port.c 照它回答「現在有沒有按著」
  --edges  同一份準位換成邊緣：[[微秒, 準位], ...]，給 inject_edges.py 觸發中斷

--bounce 在每次按下與放開的地方加上彈跳，並在兩次按鍵之間偶爾加一個短脈波。
它只加料，不改 --json 的內容，所以和沒有抖動的紀錄可以直接比。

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
MAX_PULSES = 4000

# 邊緣放在那 1 ms 的後段。韌體的 tick 比模擬時間晚約 0.4 ms（開機到啟動排程器的時間），
# 放太前面的話，中斷進來時韌體的時鐘還停在上一毫秒，準位也還沒變
EDGE_OFFSET_US = 800


def schedule(seed, count, width=(10, 40), gap=(150, 600), start=500):
    """回傳 [(按下毫秒, 放開毫秒)]，按下算在內、放開不算。"""
    rng = random.Random(seed)
    out, t = [], start
    for _ in range(count):
        w = rng.randint(*width)
        out.append((t, t + w))
        t += w + rng.randint(*gap)
    return out


def hold(start):
    """從 start 起一直按著，到模擬結束都不放。"""
    return [(start, 2**31)]


def pulses(presses, seed, bounce):
    """回傳準位為「按著」的每一段。去彈跳要認的那一段仍然結束在原本的放開時間。"""
    if not bounce:
        return list(presses)
    rng = random.Random(f"bounce {seed}")  # 和 schedule() 分開，加不加抖動都不影響按鍵的時間
    out = []
    for i, (a, b) in enumerate(presses):
        for _ in range(rng.randint(0, 2)):  # 接點剛碰到：通 1 ms、斷 1 ms
            out.append((a, a + 1))
            a += 2
        out.append((a, b))
        for _ in range(rng.randint(0, 2)):  # 接點剛分開
            out.append((b + 1, b + 2))
            b += 2
        if i + 1 < len(presses) and rng.random() < 0.3:  # 兩次按鍵中間的雜訊，比去彈跳的 5 ms 短
            mid = (b + presses[i + 1][0]) // 2
            out.append((mid, mid + rng.randint(1, 4)))
    return out


def edges(pulses_):
    """按鍵接地，所以按下是低電位（0），放開是高電位（1）。"""
    return [(ms * 1000 + EDGE_OFFSET_US, level) for a, b in pulses_ for ms, level in ((a, 0), (b, 1))]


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
    ap.add_argument("--start", type=int, default=500, help="第一次按下在第幾毫秒")
    ap.add_argument("--json", type=Path, required=True)
    ap.add_argument("--hex", type=Path, required=True)
    ap.add_argument("--edges", type=Path)
    ap.add_argument("--bounce", action="store_true")
    ap.add_argument("--hold", action="store_true", help="從 --start 起一直按著不放，不看 --count")
    a = ap.parse_args()
    if a.count < 1:
        ap.error("--count 至少要 1")
    p = hold(a.start) if a.hold else schedule(a.seed, a.count, start=a.start)
    q = pulses(p, a.seed, a.bounce)
    if len(q) > MAX_PULSES:
        ap.error(f"一共 {len(q)} 段，超過 board/qemu/port.c 的上限 {MAX_PULSES}，請減少 --count")
    a.json.write_text(json.dumps(p) + "\n")
    a.hex.write_text(to_ihex(ADDRESS, to_binary(q)))
    if a.edges:
        a.edges.write_text(json.dumps(edges(q)) + "\n")


if __name__ == "__main__":
    main()
