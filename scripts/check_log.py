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
# 每個事件的參數允許哪些值；None 代表不限制內容，NUMBER 代表十進位數字
ON_OFF = ("0", "1")
NUMBER = object()
HEX32 = object()  # 剛好 8 位小寫十六進位
ARGS = {
    "BOOT": (None, None, None), "LED": (("0", "1"), ON_OFF), "BTN": (ON_OFF,), "WORK": (ON_OFF,),
    "BEAT": (NUMBER,), "ASSERT": (None, NUMBER), "FPU": (("0", "1"), NUMBER, NUMBER, NUMBER),
    "RACE": (("0", "1"), NUMBER), "RATE": (("0",), NUMBER), "EXTI": (NUMBER, NUMBER, NUMBER, NUMBER, NUMBER),
    "STAT": (NUMBER, NUMBER, NUMBER, NUMBER), "TASK": (None, NUMBER, NUMBER),
    "FAULT": (("ASSERT", "STACK", "HEAP", "CPU"), None), "REGS": (HEX32, HEX32), "FSR": (HEX32, HEX32, HEX32),
    "HEAP": (NUMBER, NUMBER), "BURST": (NUMBER, NUMBER), "ITEM": (NUMBER,), "STEP": (("low", "mid", "high"), ("WANT", "HOLD", "RUN", "DONE"), NUMBER),
    "RSP": (NUMBER, ("OK", "UNKNOWN", "ARG", "LONG", "GARBLED", "OFF"), ("help", "stat", "led", "fault", "-"), NUMBER),
    "HELP": (None,), "RX": (NUMBER, NUMBER, NUMBER),
}
# ESP-IDF 的微秒計數從晶片開機就開始，毫秒數（tick）等排程器啟動才開始，QEMU 上差 17 ms。
# 板子要等 flash 與時脈，會更久，還沒量過，先放寬到 200。
# 排程器啟動後，建立 task 的那個 task 做完就消失了，它用掉的時間也不在回報裡
ESP_IDF_EARLY_MS = 200
HELP_LINES = 4  # help 命令列出幾條命令

# 每一種 FAULT 後面一定要跟著哪些細節
FAULT_DETAILS = {"ASSERT": ["ASSERT"], "STACK": ["REGS", "FSR"], "CPU": ["REGS", "FSR"], "HEAP": ["HEAP"]}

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
    beats: int = 0
    beat_intervals: list = field(default_factory=list)
    fpu: dict = field(default_factory=dict)
    race: dict = field(default_factory=dict)
    tasks: dict = field(default_factory=dict)  # 名稱 -> (stack 最小餘裕, CPU 最低 %, CPU 最高 %)
    status: int = 0  # 完整的狀態回報有幾次
    early: float = 0.0  # 第一次狀態回報比時間戳記多算幾 ms
    heap_min: int = None
    rounds: int = 0  # 優先權反轉的實驗跑了幾輪
    inverted: int = 0  # 其中幾輪 mid 先於 high 完成
    waits: list = field(default_factory=list)  # 每一輪 high 從要鎖到拿到鎖等了幾 ms
    low_prio: set = field(default_factory=set)  # low 放開鎖之前的優先權
    sent: int = 0  # 連續送好幾筆的實驗：送出、收到幾筆
    got: int = 0
    commands: int = 0  # PC 送了幾條命令（空行不算）
    replies: int = 0  # 收到幾個回應
    rx: tuple = None  # 最後一次回報的（收到, 丟掉, 硬體漏掉或收壞）
    exti: tuple = None  # 最後一次回報的（收下, 略過, 丟掉, 處理, 還在排隊）
    led_writes: list = None  # 模擬器記下的 LED 暫存器寫入 [(編號, 亮不亮)]，不含開機那兩次
    led_expected: dict = field(default_factory=dict)  # 編號 -> 應該切換幾次
    led_counts: dict = field(default_factory=dict)  # 編號 -> (紀錄裡的切換次數, 暫存器寫入次數, 最多晚幾 ms)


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


def _arg_ok(arg, allowed):
    if allowed is None:
        return True
    if allowed is HEX32:
        return bool(re.fullmatch(r"[0-9a-f]{8}", arg))
    return bool(re.fullmatch(r"[0-9]+", arg)) if allowed is NUMBER else arg in allowed


def _args_ok(r):
    allowed = ARGS[r.evt]
    return len(r.args) == len(allowed) and all(map(_arg_ok, r.args, allowed))


def _check_stream(lines, res, esp_idf):
    """檢查每一行與前後關係。只有內容合法的事件會放進 res.records，給後面的檢查用。

    ESP32-C3 的晶片內建程式會先印幾行字，韌體關不掉。只略過第一行事件之前的，之後的雜訊仍然是錯誤。
    """
    first = next((i for i, line in enumerate(lines) if line.startswith("$")), 0) if esp_idf else 0
    prev = None
    for n, line in enumerate(lines[first:], first + 1):  # 行號照檔案裡的算
        try:
            r = parse_line(line)
        except BadLine as e:
            res.errors.append(f"第 {n} 行{e}：{line!r}")
            continue
        if prev is None:
            if r.evt != "BOOT" or r.seq != 0:
                res.errors.append("第一筆不是序號 0 的 BOOT")
        elif r.evt == "BOOT":
            res.errors.append(f"執行中途重啟（{prev.ms} ms 之後）")
        else:
            if r.seq != prev.seq + 1:
                res.errors.append(f"序號不連續：{prev.seq} 之後是 {r.seq}")
            if r.ms < prev.ms:
                res.errors.append(f"時間倒退：{prev.ms} ms 之後是 {r.ms} ms")
        prev = r

        if r.evt not in ARGS:
            res.errors.append(f"不認得的事件：{r}")
        elif not _args_ok(r):
            res.errors.append(f"參數不對：{r}")
        else:
            if r.evt == "BOOT" and r.args[2] != PROTOCOL_VERSION:
                res.errors.append(f"格式版本是 {r.args[2]}，這支腳本只認得 {PROTOCOL_VERSION}")
            res.records.append(r)
    if not res.records:
        res.errors.append("沒有任何有效事件")


def _check_alternates(res):
    """最後一個參數是 0／1 的事件（LED、BTN、WORK）都從 0 開始，每一筆一定是變化。"""
    state = {}
    for r in res.records:
        if ARGS[r.evt][-1] is not ON_OFF:
            continue
        key = (r.evt, *r.args[:-1])
        if state.get(key, "0") == r.args[-1]:
            res.errors.append(f"{' '.join(key)} 沒有交替：{r}")
        state[key] = r.args[-1]


def _led_intervals(res):
    last = {}
    for r in res.records:
        if r.evt != "LED":
            continue
        led = int(r.args[0])
        if led in last:
            res.led_intervals.setdefault(led, []).append(r.ms - last[led])
        last[led] = r.ms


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
    ups = [r.ms for r in res.records if r.evt == "BTN" and r.args == ("0",)]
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
            up = next((t for t in ups if t >= downs[hit]), None)
            if up is None:
                res.errors.append(f"{a}～{b} ms 的按鍵沒有回報放開")
            elif up < b:
                res.errors.append(f"{a}～{b} ms 的按鍵太早回報放開：{up} ms")
            continue
        res.missed.append((a, b))
        # 阻塞工作在 e 結束後，主迴圈先睡到 e+1 才讀按鍵；b 是放開的時間，不算按著
        explained = any(s <= a and b <= e + 1 for s, e in windows)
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
    res.led_writes = writes = writes[len(LED_INIT):]
    claimed = [tuple(map(int, r.args)) for r in res.records if r.evt == "LED"]
    # 模擬器停下來之前可能多跑一小段，所以只比到 UART 紀錄結束為止
    if writes[:len(claimed)] != claimed:
        n = next((i for i, c in enumerate(claimed) if i >= len(writes) or writes[i] != c), 0)
        res.errors.append(f"第 {n + 1} 筆 LED 事件和實際寫入暫存器的內容不一致")


def _check_led_schedule(res, half_ms, late_in_work, count_ms):
    """每個 LED 的切換時刻要準到 ±1 ms。該在什麼時候，從開機起一路加半週期算出來，不看實際的上一次，
    每圈只差一點的漂移才藏不住。沒有換過頻率時，第 n 次就是 n × 半週期。

    只看「應該在 count_ms 以前（含）切換」的那幾次，不同韌體的紀錄才能比次數。
    沒給就看到紀錄結束的前 2 ms，因為最後一刻的切換可能來不及收到。
    """
    end = res.records[-1].ms - 2 if count_ms is None else count_ms
    windows = _work_windows(res.records)

    def on_time(due, t):
        # 工作從 s 做到 e：該切換的時刻落在裡面，而且工作一結束就切換，才算是被它拖到
        return abs(t - due) <= 1 or (
            late_in_work and any(s <= due <= e and e <= t <= e + 1 for s, e in windows))

    for led, first_half in enumerate(half_ms):
        half = due = first_half
        toggles = []  # (第幾次, 應該的時刻, 實際的時刻)
        for r in res.records:
            if r.evt == "RATE" and r.args[0] == str(led):
                half = int(r.args[1])
            elif r.evt == "LED" and r.args[0] == str(led):
                # 早於 end 就出現的，不管輪不輪得到它都要看，才抓得到太多次
                if due <= end or r.ms < end:
                    toggles.append((len(toggles) + 1, due, r.ms))
                # LED 切換完馬上決定要等多久，所以之後才來的 RATE 要到再下一次才生效
                due += half
        expected = len([t for t in toggles if t[1] <= end])
        while due <= end:  # 紀錄裡沒有、但時間已經到了的
            expected += 1
            due += half
        res.led_expected[led] = expected
        # 在期限內完成的次數：到 end 為止，或是稍晚但有正當理由
        done = [(d, t) for _, d, t in toggles if t <= end or on_time(d, t)]
        count = len(done)
        # 暫存器寫入沒有時間，只有順序；順序已經由 _check_gpio 逐筆對過，這裡只看數量夠不夠
        writes = min(count, sum(w[0] == led for w in res.led_writes or []))
        res.led_counts[led] = (count, writes, max((t - d for d, t in done), default=0))
        for name, n in (("紀錄", count), ("暫存器寫入", writes)):
            if n < expected and (name == "紀錄" or res.led_writes is not None):
                res.errors.append(f"LED {led} 的切換次數不對：到 {end} ms 為止應有 {expected} 次，{name}只有 {n} 次")
        bad = [x for x in toggles if not on_time(*x[1:])]
        if bad:
            n, d, t = bad[0]
            res.errors.append(f"LED {led} 有 {len(bad)} 次沒有準時{'，而且無法用阻塞工作解釋' if late_in_work else ''}。"
                              f"第一次是第 {n} 次：應在 {d} ms，實際 {t} ms（晚 {t - d} ms）")


def _check_rates(res, first_half):
    """每次有效按下，LED 0 都要換一次頻率。沒按就不能換，除非是 led 命令：它的回應一定緊接在 RATE 後面。"""
    waiting, half = False, str(first_half)
    shared = False  # 上一次的 RATE 算在按鍵頭上，但也可能其實是命令造成的
    for r, after in zip(res.records, [*res.records[1:], None]):
        if r.evt == "RSP" and r.args[1:3] == ("OK", "led") and r.args[3] != half:
            res.errors.append(f"led 命令說換好了，LED 頻率卻還是 {half}：{r}")
        if r.evt == "RATE" and after and after.evt == "RSP" and after.args[1:] == ("OK", "led", r.args[1]):
            # 按下剛好也要換成這個值的話，分不出是誰換的：命令要的值和目前一樣時，它不會送 RATE
            shared = waiting and r.args[1] == ("100" if half == "200" else "200")
            waiting, half = waiting and not shared, r.args[1]
            continue
        if r.evt == "BTN" and r.args == ("1",):
            if waiting:
                res.errors.append(f"按下之後沒有換 LED 頻率（{r.ms} ms 之前那一次）")
            waiting, shared = True, False
        elif r.evt == "RATE":
            if not waiting and not shared:
                res.errors.append(f"沒有按下卻換了 LED 頻率：{r}")
            elif r.args[1] == half:
                res.errors.append(f"LED 頻率沒有真的改變：{r}")
            waiting, shared, half = False, False, r.args[1]
    if waiting:
        res.errors.append("最後一次按下之後沒有換 LED 頻率")


def _check_exti(res, edges, expect_drops):
    """ISR 的計數要和 PC 端實際送出的邊緣一致，而且收下的每一個都要有下落。"""
    reports = [r for r in res.records if r.evt == "EXTI"]
    if not reports:
        res.errors.append("沒有收到任何 EXTI 回報")
        return
    for r in reports:
        accepted, ignored, dropped, handled, waiting = map(int, r.args)
        sent = [level for us, level in edges if us < r.ms * 1000]
        if (accepted, ignored) != (sent.count(0), sent.count(1)):
            res.errors.append(f"{r.ms} ms 時，ISR 說收下 {accepted} 個、略過 {ignored} 個邊緣，"
                              f"實際送出的是下降 {sent.count(0)} 個、上升 {sent.count(1)} 個")
        # 排隊中的也可能是 PRESS／RELEASE，所以它只是上限
        if not 0 <= accepted - handled - dropped <= waiting:
            res.errors.append(f"{r.ms} ms 時對不起來：收下 {accepted} 個，處理 {handled} 個，"
                              f"丟掉 {dropped} 個，還在排隊的最多 {waiting} 個")
    res.exti = tuple(map(int, reports[-1].args))
    if res.exti[2] and not expect_drops:
        res.errors.append(f"queue 滿了，丟掉 {res.exti[2]} 個邊緣")
    if expect_drops and not res.exti[2]:
        res.errors.append("這次應該要把 queue 塞滿，卻一個都沒丟")


def _check_pressed(res, count):
    """在板子上按鍵：沒有時間表可以對，只知道按了幾次。次數要剛好，ISR 收下的每個邊緣也要有下落。"""
    got = [r.args[0] for r in res.records if r.evt == "BTN"]
    res.pressed, res.received = count, got.count("1")
    if res.received != count:
        res.errors.append(f"按了 {count} 次，韌體說 {res.received} 次")
    if got and got[-1] == "1":
        res.errors.append("最後一次按下之後沒有放開")
    reports = [r for r in res.records if r.evt == "EXTI"]
    if not reports:
        res.errors.append("沒有收到任何 EXTI 回報")
        return
    for r in reports:
        accepted, _, dropped, handled, waiting = map(int, r.args)
        if not 0 <= accepted - handled - dropped <= waiting:
            res.errors.append(f"{r.ms} ms 時對不起來：收下 {accepted} 個，處理 {handled} 個，"
                              f"丟掉 {dropped} 個，還在排隊的最多 {waiting} 個")
    res.exti = tuple(map(int, reports[-1].args))
    if res.exti[2]:
        res.errors.append(f"queue 滿了，丟掉 {res.exti[2]} 個邊緣")
    if res.exti[0] < count:
        res.errors.append(f"按了 {count} 次，中斷卻只收下 {res.exti[0]} 個邊緣")


def _check_hclk(res, hclk):
    boot = res.records[0]
    if boot.evt == "BOOT" and boot.args[1] != str(hclk):
        res.errors.append(f"CPU 頻率應該是 {hclk}，BOOT 說是 {boot.args[1]}")


def _check_commands(res, sent, expect_lost):
    """sent 是 [[送出的字, 應得的回應或 None], ...]。每一條都要有回應，而且內容要對。

    expect_lost：故意送太快。字可以丟，但要數得出來；掉了命令的地方要有 GARBLED，不能執行到沒送過的命令。
    """
    expected = [(text, tuple(map(str, reply))) for text, reply in sent if reply]
    replies = [r for r in res.records if r.evt == "RSP"]
    res.commands, res.replies = len(expected), len(replies)
    bad = next((i for i, r in enumerate(replies) if int(r.args[0]) != i), None)
    if bad is not None:
        res.errors.append(f"回應的編號不連續：應為 {bad}，收到 {replies[bad]}")

    if expect_lost:
        at, garbled = 0, False  # 對到第幾條命令了；上一個對到的之後有沒有出現過 GARBLED
        for r in replies:
            if r.args[1] == "GARBLED":
                garbled = True
                continue
            hit = next((i for i in range(at, len(expected)) if expected[i][1] == r.args[1:]), None)
            if hit is None:
                res.errors.append(f"執行了沒有送過（或順序不對）的命令：{r}")
                continue
            if hit > at and not garbled:
                res.errors.append(f"{r.ms} ms 之前少了 {hit - at} 條命令，卻沒有回報 GARBLED")
            at, garbled = hit + 1, False
    else:
        for (text, want), r in zip(expected, replies):
            if r.args[1:] != want:
                res.errors.append(f"命令 {text!r} 的回應應該是 {','.join(want)}，收到 {','.join(r.args[1:])}（{r.ms} ms）")
                break  # 錯開一個，後面就全部都不對，只說第一個
        if len(replies) != len(expected):
            res.errors.append(f"送了 {len(expected)} 條命令，收到 {len(replies)} 個回應")

    asked = [r for r in replies if r.args[1:3] == ("OK", "stat")]
    if asked and not any(r.evt == "STAT" and r.seq > asked[-1].seq for r in res.records):
        res.errors.append("stat 命令之後沒有狀態回報")
    usage = sum(r.evt == "HELP" for r in res.records)
    helps = sum(r.args[1:3] == ("OK", "help") for r in replies)
    if usage != helps * HELP_LINES:
        res.errors.append(f"{helps} 次 help 應該列出 {helps * HELP_LINES} 行，實際 {usage} 行")

    if not res.rx:
        res.errors.append("沒有收到任何 RX 回報")
        return
    received, dropped, hw_errors = res.rx
    total = sum(len(text.encode("latin-1")) for text, _ in sent)
    if received != total and not hw_errors:  # 硬體漏掉的字，韌體不知道有幾個
        res.errors.append(f"PC 送了 {total} bytes，韌體說收到 {received} bytes")
    if hw_errors and not expect_lost:
        res.errors.append(f"硬體漏掉或收壞過 {hw_errors} 次")
    if dropped and not expect_lost:
        res.errors.append(f"stream buffer 滿了，丟掉 {dropped} bytes")
    if expect_lost and not dropped + hw_errors:
        res.errors.append("這次應該要送到來不及收，卻一個字都沒丟，等於沒測到")


def _check_race(res, minimum):
    """兩個 task 搶著送事件：各自的編號要從 0 開始，一筆都不能少。"""
    for r in res.records:
        if r.evt == "RACE":
            who, n = map(int, r.args)
            if n != res.race.get(who, 0):
                res.errors.append(f"task {who} 的事件不連續：第 {res.race.get(who, 0)} 筆收到的是 {n}")
            res.race[who] = n + 1
    for who in (0, 1):
        if minimum is not None and res.race.get(who, 0) < minimum:
            res.errors.append(f"task {who} 只送了 {res.race.get(who, 0)} 筆，至少要 {minimum} 筆")


def _check_halt(res, expect_assert, expect_fault):
    """韌體停機是錯誤，除非這次就是要它停。停機時要先說種類與 task，再給那一種的細節，之後不能再有事件。"""
    n = next((i for i, r in enumerate(res.records) if r.evt in ("FAULT", "ASSERT")), None)
    halt = res.records[n:] if n is not None else []
    fault = ":".join(halt[0].args) if halt and halt[0].evt == "FAULT" else None
    where = next((":".join(r.args) for r in halt if r.evt == "ASSERT"), None)

    if fault and expect_fault is None and expect_assert is None:
        res.errors.append(f"韌體停機：{fault}")
    if expect_fault and fault != expect_fault:
        res.errors.append(f"應該停機並回報 {expect_fault}，實際是 {fault or '沒有停機'}")
    if halt and not fault:
        res.errors.append("停機時沒有先說種類與 task（FAULT）")
    if where != expect_assert and (expect_assert or not expect_fault):
        res.errors.append(f"韌體停在 assert：{where}" if where else "韌體沒有停在 assert")
        if expect_assert and where:
            res.errors.append(f"應該停在 {expect_assert}")
    if fault:
        details = FAULT_DETAILS[halt[0].args[0]]
        if [r.evt for r in halt[1:len(details) + 1]] != details:
            res.errors.append(f"{fault} 後面應該有細節 {'、'.join(details)}")
        last = len(details)
    else:
        last = 0
    if len(halt) > last + 1:
        res.errors.append(f"停機之後沒有停住，又送了 {halt[last + 1]}")


def _check_status(res, minimum, early_ms):
    """每次 STAT 後面跟著每個 task 一行。CPU 時間加起來要等於這段時間，stack 不能用完。"""
    current, reports = None, []
    for r in res.records:
        if r.evt == "STAT":
            if current and len(current[1]) < int(current[0].args[1]):
                res.errors.append(f"{current[0].ms} ms 的狀態回報少了幾個 task：應有 {current[0].args[1]} 個，"
                                  f"只有 {len(current[1])} 個")
            current = (r, [])
            reports.append(current)
        elif r.evt == "TASK":
            if current is None or len(current[1]) >= int(current[0].args[1]):
                res.errors.append(f"多出一行 TASK：{r}")
            else:
                current[1].append(r)
    # 紀錄可能停在最後一次回報的中間，那一次不算
    complete = [(s, t) for s, t in reports if len(t) == int(s.args[1])]
    res.status = len(complete)
    for i, (stat, tasks) in enumerate(complete):
        window = int(stat.args[0])
        # 微秒來自 TIM5，毫秒來自 SysTick，兩個計時器要走得一樣快
        early = early_ms if i == 0 else 0  # 只有第一次會多算
        elapsed = stat.ms - (complete[i - 1][0].ms if i else 0)
        # 時間戳記只到毫秒，頭尾各差不到 1 ms，所以很短的一段（連續兩次 stat 命令）至少容許 1.5 ms
        allowed = max(elapsed * 0.01, 1.5)
        if i == 0:
            res.early = window / 1000 - elapsed
        if not -allowed <= window / 1000 - elapsed <= allowed + early:
            res.errors.append(f"{stat.ms} ms 的狀態回報說這段是 {window} 微秒，時間戳記卻過了 {elapsed} ms")
        total = sum(int(t.args[2]) for t in tasks)
        res.heap_min = int(stat.args[3])
        # 核心在換 task 時才記帳，所以正在回報的這個 task，從醒來到讀計數的零點幾毫秒還沒記到它身上。
        # 平常一段是 5 秒，看不出來；stat 命令緊接著來時，一段可能只有幾毫秒
        allowed = max(window * 0.01, 500)
        if not window or not -allowed <= window - total <= allowed + early * 1000:
            res.errors.append(f"{stat.ms} ms 時 CPU 使用率加起來是 {100 * total / max(window, 1):.1f}%，應為 100 ±1%")
        for t in tasks:
            name, left, us = t.args[0], int(t.args[1]), int(t.args[2])
            pct = round(100 * us / max(window, 1), 1)
            old = res.tasks.get(name, (left, pct, pct))
            res.tasks[name] = (min(left, old[0]), min(pct, old[1]), max(pct, old[2]))
            if left == 0:
                res.errors.append(f"{stat.ms} ms 時 task {name} 的 stack 已經用完")
    if minimum is not None and res.status < minimum:
        res.errors.append(f"完整的狀態回報只有 {res.status} 次，至少要 {minimum} 次")


def _check_inversion(res, inversion, minimum):
    """每一輪從 low 要鎖開始。反轉＝不用鎖、又比 high 不急的 mid，竟然比 high 先做完。"""
    rounds = []
    for r in res.records:
        if r.evt == "STEP":
            if r.args[:2] == ("low", "WANT"):
                rounds.append({})
            if rounds:
                rounds[-1][r.args[:2]] = r
    steps = {(t, s) for t in ("low", "high") for s in ("WANT", "HOLD", "DONE")} | {("mid", "RUN"), ("mid", "DONE")}
    for i, rnd in enumerate(rounds):
        if set(rnd) != steps:
            if i < len(rounds) - 1:  # 最後一輪可能被紀錄的結尾切斷，不算
                res.errors.append(f"{rnd['low', 'WANT'].ms} ms 那一輪少了步驟：{sorted(steps - set(rnd))}")
            continue
        res.rounds += 1
        if not rnd["low", "HOLD"].seq < rnd["high", "WANT"].seq < rnd["low", "DONE"].seq:
            res.errors.append(f"{rnd['low', 'WANT'].ms} ms 那一輪，high 和 low 沒有撞在一起，什麼都沒測到")
        res.inverted += rnd["mid", "DONE"].seq < rnd["high", "DONE"].seq
        res.waits.append(rnd["high", "HOLD"].ms - rnd["high", "WANT"].ms)
        res.low_prio.add(int(rnd["low", "DONE"].args[2]))
    if inversion and res.inverted != (res.rounds if inversion == "yes" else 0):
        res.errors.append(f"{res.rounds} 輪裡有 {res.inverted} 輪優先權反轉，應該{'每一輪都有' if inversion == 'yes' else '一輪都沒有'}")
    if inversion and res.rounds < (minimum or 1):
        res.errors.append(f"只跑了 {res.rounds} 輪，至少要 {minimum or 1} 輪")


def _check_burst(res, burst):
    """送的人每一批連續送好幾筆，送完用 BURST 說編號從幾到幾。收的人每處理一筆送一次 ITEM。"""
    if not burst:
        return
    batches, items = [], []
    for r in res.records:
        if r.evt == "BURST":
            first, last = map(int, r.args)
            batches.append((range(first, last + 1), r))
        elif r.evt == "ITEM":
            items.append(int(r.args[0]))
    due = 0
    for numbers, r in batches:
        if numbers.start != due:
            res.errors.append(f"{r.ms} ms 那一批從 {numbers.start} 開始，和前面接不上，應為 {due}")
        due = numbers.stop
    batches = batches[:-1]  # 最後一批可能還沒處理完，紀錄就結束了
    if not batches:
        res.errors.append("沒有任何一批完整的紀錄")
        return
    end = batches[-1][0][-1]
    items = [n for n in items if n <= end]
    if items != sorted(set(items)):
        res.errors.append("收到的順序不對，或同一筆收到兩次")
    for numbers, r in batches:
        got = [n for n in numbers if n in items]
        res.sent += len(numbers)
        res.got += len(got)
        lost = [n for n in numbers if n not in got]
        if burst == "all" and lost:
            res.errors.append(f"{r.ms} ms 那一批遺失 {lost}")
        if burst == "newest" and not lost:
            res.errors.append(f"{r.ms} ms 那一批沒有遺失，等於沒測到")
        if burst == "newest" and numbers[-1] in lost:
            res.errors.append(f"{r.ms} ms 那一批連最新的 {numbers[-1]} 都不見了")


def _check_beats(res, period):
    beats = [r for r in res.records if r.evt == "BEAT"]
    res.beats = len(beats)
    # 第一筆在開機後一個週期，所以從 0 開始算間隔
    res.beat_intervals = [b.ms - a for a, b in zip([0] + [r.ms for r in beats], beats)]
    expected = res.records[-1].ms // period
    if abs(res.beats - expected) > 1:
        res.errors.append(f"到 {res.records[-1].ms} ms 為止，心跳應有 {expected} ±1 筆，實際 {res.beats} 筆")
    bad = [(r.ms, iv) for r, iv in zip(beats, res.beat_intervals) if abs(iv - period) > 1]
    if bad:
        res.errors.append(f"心跳間隔應為 {period} ±1 ms，有 {len(bad)} 筆不對，第一筆在 {bad[0][0]} ms，間隔 {bad[0][1]} ms")
    skipped = next((r for i, r in enumerate(beats) if int(r.args[0]) != i), None)
    if skipped:
        res.errors.append(f"心跳編號不連續：{skipped}")


def _check_fpu(res, minimum):
    for r in res.records:
        if r.evt != "FPU":
            continue
        task, step, rounds, total = map(int, r.args)
        res.fpu[task] = res.fpu.get(task, 0) + 1
        want = 496 + 31 * step * rounds
        if total != want:
            res.errors.append(f"浮點總和不對：task {task} 在 {r.ms} ms 算出 {total}，應為 {want}")
    for task in (0, 1):
        if minimum is not None and res.fpu.get(task, 0) < minimum:
            res.errors.append(f"task {task} 只回報 {res.fpu.get(task, 0)} 次浮點計算，至少要 {minimum} 次")


def check(lines, presses=None, gpio=None, allow_missed_in_work=False, beat_ms=None, expect_assert=None, min_fpu=None,
          led_ms=None, late_in_work=False, count_ms=None, min_race=None,
          edges=None, expect_drops=False, expect_fault=None, min_status=None, inversion=None,
          min_rounds=None, burst=None, commands=None, expect_lost=False, esp_idf=False,
          pressed=None, hclk=None):
    res = Result()
    _check_stream(lines, res, esp_idf)
    if not res.records:
        return res
    _check_alternates(res)
    _led_intervals(res)
    _check_halt(res, expect_assert, expect_fault)
    _check_status(res, min_status, ESP_IDF_EARLY_MS if esp_idf else 0)
    _check_fpu(res, min_fpu)
    _check_race(res, min_race)
    _check_inversion(res, inversion, min_rounds)
    _check_burst(res, burst)
    res.rx = next((tuple(map(int, r.args)) for r in reversed(res.records) if r.evt == "RX"), None)
    if commands is not None:
        _check_commands(res, commands, expect_lost)
    if beat_ms is not None:
        _check_beats(res, beat_ms)
    if presses is not None:
        _check_buttons(res, presses, allow_missed_in_work)
    if edges is not None:
        _check_exti(res, edges, expect_drops)
    if pressed is not None:
        _check_pressed(res, pressed)
    if hclk is not None:
        _check_hclk(res, hclk)
    if gpio is not None:
        _check_gpio(res, gpio)
    if led_ms is not None:  # 裸機版的按鍵不會換頻率，它也不用這一項
        _check_rates(res, led_ms[0])
        _check_led_schedule(res, led_ms, late_in_work, count_ms)
    return res


def summary(res):
    out = []
    if res.records:
        out.append(f"事件 {len(res.records)} 筆，最後時間 {res.records[-1].ms} ms")
    for led, iv in sorted(res.led_intervals.items()):
        out.append(f"LED {led} 半週期 {len(iv)} 個：最小 {min(iv)}／中位 {statistics.median(iv):g}／最大 {max(iv)} ms")
    for led, (n, writes, late) in sorted(res.led_counts.items()):
        out.append(f"LED {led} 應切換 {res.led_expected[led]} 次，紀錄 {n} 次，"
                   + (f"暫存器寫入 {writes} 次，" if res.led_writes is not None else "") + f"最多晚 {late} ms")
    if res.beat_intervals:
        iv = res.beat_intervals
        out.append(f"心跳 {res.beats} 筆，間隔最小 {min(iv)}／中位 {statistics.median(iv):g}／最大 {max(iv)} ms")
    for task, n in sorted(res.fpu.items()):
        out.append(f"浮點計算 task {task}：{n} 次")
    for who, n in sorted(res.race.items()):
        out.append(f"搶送事件 task {who}：{n} 筆")
    if res.pressed:
        out.append(f"按鍵 {res.pressed} 次，收到 {res.received} 次，漏接 {max(res.pressed - res.received, 0)} 次 {res.missed or ''}".rstrip())
    if res.status:
        out.append(f"狀態回報 {res.status} 次，heap 最少剩過 {res.heap_min} bytes。各 task 的 stack 最小餘裕與 CPU 使用率：")
        if res.early >= 2:
            out.append(f"  第一次多算了排程器啟動前的 {res.early:.0f} ms")
        for name, (left, lo, hi) in sorted(res.tasks.items(), key=lambda kv: -kv[1][2]):
            out.append(f"  {name:<8} 剩 {left:>4} bytes，CPU {lo:.1f}～{hi:.1f}%")
    if res.waits:
        out.append(f"共 {res.rounds} 輪，中優先權先於高優先權完成 {res.inverted} 輪")
        out.append(f"高優先權等鎖：最短 {min(res.waits)}／中位 {statistics.median(res.waits):g}／最長 {max(res.waits)} ms")
        out.append(f"低優先權放開鎖之前的優先權：{'、'.join(map(str, sorted(res.low_prio)))}")
    if res.sent:
        out.append(f"連續送出 {res.sent} 筆，收到 {res.got} 筆，遺失 {res.sent - res.got} 筆")
    if res.commands:
        out.append(f"命令 {res.commands} 條，回應 {res.replies} 個")
    if res.rx:
        out.append("UART 收到 {} bytes，stream buffer 滿丟掉 {} bytes，硬體漏掉或收壞 {} 次".format(*res.rx))
    if res.exti:
        out.append("EXTI：收下 {} 個邊緣，略過 {} 個，queue 滿丟掉 {} 個，處理 {} 個".format(*res.exti)
                   + (f"，還在排隊 {res.exti[4]} 個" if res.exti[4] else ""))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log", type=Path)
    ap.add_argument("--presses", type=Path, help="presses.py 產生的 JSON")
    ap.add_argument("--gpio-log", type=Path, help="QEMU -d unimp 的輸出")
    ap.add_argument("--allow-missed-in-work", action="store_true",
                    help="漏接若完全落在阻塞工作期間，視為已知缺陷（只給裸機基線用）")
    ap.add_argument("--beat-ms", type=int, help="檢查心跳，週期是幾毫秒")
    ap.add_argument("--expect-assert", metavar="檔名:行號", help="韌體必須停在這個 assert（負向測試用）")
    ap.add_argument("--min-fpu", type=int, metavar="N", help="兩個 FPU task 各要回報至少 N 次")
    ap.add_argument("--led-ms", type=lambda s: [int(x) for x in s.split(",")], metavar="A,B",
                    help="LED 0、1 的半週期，核對每一次切換的時刻與次數")
    ap.add_argument("--count-ms", type=int, metavar="T", help="LED 的次數與時刻只看到第 T 毫秒為止（含）")
    ap.add_argument("--late-in-work", action="store_true", help="LED 晚切換若剛好是被阻塞工作拖到，不算錯（對照組用）")
    ap.add_argument("--min-race", type=int, metavar="N", help="搶著送事件的兩個 task 各要送至少 N 筆")
    ap.add_argument("--edges", type=Path, help="presses.py 產生的邊緣 JSON，拿來核對 ISR 的計數")
    ap.add_argument("--expect-drops", action="store_true", help="queue 必須滿過（對照組用）")
    ap.add_argument("--expect-fault", metavar="種類:task", help="韌體必須停機，並回報這個種類與 task（負向測試用）")
    ap.add_argument("--min-status", type=int, metavar="N", help="至少要有 N 次完整的狀態回報")
    ap.add_argument("--burst", choices=("all", "newest"), help="連續送好幾筆的實驗：一筆都不能少，或每一批都有遺失、但最新的一定在")
    ap.add_argument("--commands", type=Path, help="commands.py 產生的 JSON，逐筆核對回應")
    ap.add_argument("--expect-lost", action="store_true", help="命令故意送太快，一定要丟字，但不能執行錯的命令")
    ap.add_argument("--inversion", choices=("yes", "no"), help="優先權反轉的實驗：每一輪都要發生，或一輪都不能發生")
    ap.add_argument("--min-rounds", type=int, metavar="N", help="至少要有 N 輪")
    ap.add_argument("--esp-idf", action="store_true",
                    help="ESP32-C3 的韌體：BOOT 之前可以有晶片印的開機訊息，第一次狀態回報可以多算開機那一小段")
    ap.add_argument("--pressed", type=int, metavar="N", help="在板子上剛好按了 N 次，一次都不能少或多")
    ap.add_argument("--hclk", type=int, metavar="HZ", help="BOOT 回報的 CPU 頻率要是這個值")
    a = ap.parse_args()
    lines = a.log.read_text("ascii", "replace").splitlines()
    presses = [tuple(p) for p in json.loads(a.presses.read_text())] if a.presses else None
    gpio = a.gpio_log.read_text("utf-8", "replace").splitlines() if a.gpio_log else None
    res = check(lines, presses, gpio, a.allow_missed_in_work, a.beat_ms, a.expect_assert, a.min_fpu,
                a.led_ms, a.late_in_work, a.count_ms, a.min_race,
                json.loads(a.edges.read_text()) if a.edges else None, a.expect_drops, a.expect_fault, a.min_status,
                a.inversion, a.min_rounds, a.burst,
                json.loads(a.commands.read_text()) if a.commands else None, a.expect_lost, a.esp_idf, a.pressed, a.hclk)
    print("\n".join(summary(res)))
    for e in res.errors:
        print(f"不通過：{e}")
    print("結果：" + ("不通過" if res.errors else "通過"))
    return 1 if res.errors else 0


if __name__ == "__main__":
    sys.exit(main())
