#!/usr/bin/env python3
"""在 ESP32-C3-DevKitM-1 上跑 Step 15b 的驗收。由 scripts/esp32c3_hil.sh 執行，它會準備好 ESP-IDF 的環境。

  （都不加）  全部：先燒錄、自動測試，再請人看 LED、按 BOOT 鍵
  --auto      只做自動的部分，不需要人
  --hands     只做需要人的部分
  --port      序列埠，只有一個時不必給

怎麼「重新開機」和「按鍵」：板上的 USB 轉 UART 晶片有兩條控制線，DTR 與 RTS，esptool 就是靠它們進入燒錄模式。
  只有 RTS 動作 → 晶片重置；只有 DTR 動作 → GPIO9 拉低，和按下 BOOT 鍵一樣；兩條相同 → 都放開。
所以 PC 也能自己按鍵，而且知道按了幾次。它沒有真的接點，不會彈跳，所以另外還要人按 100 次。

紀錄和結果放在 build/esp32c3-hil/，最後打包成一個 .zip。事件一律由 check_log.py 判定；
它管不到的三件事（單獨的換行、速度不合、ESP-IDF 自己印的停機原因）由這支的 judge_*() 判定。

結束碼：0 全部通過；1 有一項沒通過；2 環境不對，沒有測完；130 被 Ctrl-C 中斷
"""
import argparse
import contextlib
import fcntl
import json
import os
import platform
import random
import re
import select
import signal
import struct
import subprocess
import sys
import termios
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import capture_uart  # noqa: E402
import check_log  # noqa: E402
import commands  # noqa: E402

BINARIES = ROOT / "build/esp32c3"
CP210X = ("10c4", "ea60")  # 板上的 CP2102N
HCLK = 160000000
FLASH_BAUD = "460800"

NEWLINE_ROUNDS = 20
NEWLINE_MAX_MS = 100  # 換行送出去到收到回應。卡住的話要等到下一個字才會來，也就是永遠
WRONG_BAUD = 9600  # 一個位元有 115200 的 12 個那麼長，每個字一定有該是高電位的地方是低的
AUTO_PRESSES = 500
GROUPS, PER_GROUP = 10, 10


class HilError(Exception):
    """環境不對，測不下去。訊息直接給人看。"""


class Rebooted(Exception):
    """不該重新開機的時候又收到 BOOT。"""


# ---- 板子 ----


def find_port():
    """回傳唯一的候選。找不到或分不出來就說明要怎麼辦。"""
    ports = []
    for tty in sorted(Path("/sys/class/tty").glob("tty[UA][SC][BM]*")):
        usb = (tty / "device").resolve()
        while usb != usb.parent and not (usb / "idVendor").exists():
            usb = usb.parent
        ids = tuple((usb / f).read_text().strip() if (usb / f).exists() else "" for f in ("idVendor", "idProduct"))
        ports.append((f"/dev/{tty.name}", ids))
    best = [p for p, ids in ports if ids == CP210X] or [p for p, _ in ports]
    if len(best) == 1:
        return best[0]
    if best:
        raise HilError(f"有好幾個序列埠：{'、'.join(best)}。拔掉其他的，或用 --port 指定")
    for vendor in Path("/sys/bus/usb/devices").glob("*/idVendor"):
        if (vendor.read_text().strip(), (vendor.parent / "idProduct").read_text().strip()) == CP210X:
            raise HilError("看得到板子的 USB 晶片，卻沒有序列埠。多半是點字機的程式 brltty 把它搶走了：\n"
                           "  sudo apt remove brltty\n之後重新插拔 USB")
    raise HilError("找不到板子。確認 USB 線接好，而且不是只能充電的那種線；換一條線或換一個 USB 孔再試")


class SerialBoard:
    def __init__(self, port):
        self.port, self.fd = port, None

    def open(self):
        try:
            self.fd = os.open(self.port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        except PermissionError:
            raise HilError(f"沒有權限開 {self.port}。執行下面這行，登出再登入（或重新開機）之後再試：\n"
                           "  sudo usermod -aG dialout $USER") from None
        except OSError as e:
            raise HilError(f"開不了 {self.port}：{e.strerror}") from None
        with contextlib.suppress(OSError):
            fcntl.ioctl(self.fd, termios.TIOCEXCL)  # 別的程式（例如 screen）不能同時開
        self.baud(115200)

    def close(self):
        if self.fd is not None:
            with contextlib.suppress(OSError):
                fcntl.ioctl(self.fd, termios.TIOCNXCL)  # 不放棄獨占的話，另一端還開著時 esptool 會打不開
            os.close(self.fd)
            self.fd = None

    def baud(self, rate):
        """raw 模式、8N1、沒有流量控制。等已經寫進去的字都送完才換。"""
        speed = getattr(termios, f"B{rate}")
        cflag = termios.CS8 | termios.CREAD | termios.CLOCAL
        cc = termios.tcgetattr(self.fd)[6]
        cc[termios.VMIN], cc[termios.VTIME] = 1, 0
        termios.tcsetattr(self.fd, termios.TCSADRAIN, [0, 0, cflag, 0, speed, speed, cc])

    def lines(self, dtr, rts):
        """兩條一起改。分兩次改的話，中間會多出一個狀態，可能變成重置或按鍵。"""
        bits = struct.unpack("I", fcntl.ioctl(self.fd, termios.TIOCMGET, b"\0" * 4))[0]
        bits &= ~(termios.TIOCM_DTR | termios.TIOCM_RTS)
        bits |= (termios.TIOCM_DTR if dtr else 0) | (termios.TIOCM_RTS if rts else 0)
        fcntl.ioctl(self.fd, termios.TIOCMSET, struct.pack("I", bits))

    def press(self, down):
        self.lines(dtr=down, rts=False)

    def reset(self):
        self.baud(115200)
        self.lines(dtr=False, rts=True)
        time.sleep(0.15)  # 還在 USB 上的舊資料也要等它進來，才丟得乾淨
        termios.tcflush(self.fd, termios.TCIOFLUSH)
        self.lines(dtr=False, rts=False)

    def flash_command(self, name):
        args = (BINARIES / name / "flash_args").read_text().split()
        return [sys.executable, "-m", "esptool", "--chip", "esp32c3", "--port", self.port, "--baud", FLASH_BAUD,
                *self.flash_resets(), "write-flash", "--no-progress", *args]

    def flash_resets(self):
        return ["--before", "default-reset", "--after", "hard-reset"]

    def flash(self, name):
        """回傳 esptool 的輸出。燒完它會自己讀回來核對。"""
        self.close()
        p = subprocess.run(self.flash_command(name), cwd=BINARIES / name, text=True, errors="replace",
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
        # MAC 是每塊板子的編號，不需要留在紀錄裡
        text = "".join(x for x in p.stdout.splitlines(True) if "MAC" not in x)
        if p.returncode:
            raise HilError(f"燒不進去：\n{text}\n"
                           "按住 BOOT、按一下 RST、放開 BOOT，再重跑一次；還是不行就把上面的訊息貼給我")
        self.open()
        return text


# ---- 收發 ----


class Session:
    """一次開機到下一次之間的收發。收到的每一行都寫進檔案，也留在 lines 裡。"""

    def __init__(self, fd, path, keyboard=None):
        self.fd, self.out, self.lines, self.pending = fd, open(path, "wb", buffering=0), [], b""
        self.keyboard, self.booted = keyboard, False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.out.close()

    def _read(self, timeout, extra=()):
        ready = select.select([self.fd, *extra], [], [], max(timeout, 0))[0]
        new = []
        if self.fd in ready:
            try:
                chunk = os.read(self.fd, 65536)
            except BlockingIOError:
                chunk = None
            except OSError as e:
                raise HilError(f"序列埠斷了（{e.strerror}）。USB 線是不是鬆了？") from None
            if chunk == b"":
                raise HilError("序列埠斷了。USB 線是不是鬆了？")
            self.out.write(chunk or b"")
            *done, self.pending = (self.pending + (chunk or b"")).split(b"\n")
            new = [line.decode("ascii", "replace").rstrip("\r") for line in done]
            self.lines += new
            for line in new:
                if re.match(r"\$0,\d+,BOOT,", line):
                    if self.booted:
                        raise Rebooted
                    self.booted = True
        return new, [x for x in ready if x != self.fd]

    def wait(self, pattern, timeout):
        """等到某一行符合 pattern（regex），回傳 (那一行, 花了幾秒)；等不到回傳 (None, timeout)。"""
        start, regex = time.monotonic(), re.compile(pattern)
        while (left := start + timeout - time.monotonic()) > 0:
            for line in self._read(left)[0]:
                if regex.search(line):
                    return line, time.monotonic() - start
        return None, timeout

    def boot(self):
        if not self.wait(r"^\$0,\d+,BOOT,", 10)[0]:
            raise HilError("重新開機之後 10 秒內沒有收到 BOOT。收到的內容在 " + self.out.name)

    def idle(self, seconds):
        """繼續收，直到時間到。回傳這段時間收到的行。"""
        end, got = time.monotonic() + seconds, []
        while (left := end - time.monotonic()) > 0:
            got += self._read(left)[0]
        return got

    def write(self, data):
        while data:
            select.select([], [self.fd], [], 5)
            data = data[os.write(self.fd, data):]

    def ask(self, prompt, on_line=None):
        """問一句，等人按 Enter。等的時候繼續收，否則 PC 的緩衝區會滿。"""
        print(prompt, end="", flush=True)
        keyboard = self.keyboard or sys.stdin
        while True:
            lines, keys = self._read(60, [keyboard])
            for line in lines:
                if on_line:
                    on_line(line)
            if keys:
                text = keyboard.readline()
                if not text:
                    raise HilError("沒有人可以回答（標準輸入已經關了）。沒有人在旁邊時用 --auto")
                return text.strip()

    def yes(self, prompt, on_line=None):
        while True:
            answer = self.ask(prompt, on_line).lower()
            if answer in ("y", "yes", "n", "no"):
                return answer[0] == "y"
            prompt = "請輸入 y 或 n，再按 Enter："


# ---- 判定：check_log.py 管不到的 ----


def records(lines):
    out = []
    for line in lines:
        with contextlib.suppress(check_log.BadLine):
            out.append(check_log.parse_line(line))
    return out


def judge_newline(rounds):
    """rounds 是 [(換行之前有沒有偷跑的回應, 換行之後幾 ms 收到回應或 None, 回應對不對)]。"""
    errors = []
    for i, (early, ms, right) in enumerate(rounds, 1):
        if early:
            errors.append(f"第 {i} 次：還沒送換行就有回應")
        if ms is None:
            errors.append(f"第 {i} 次：換行之後一直沒有回應，卡住了")
        elif ms > NEWLINE_MAX_MS:
            errors.append(f"第 {i} 次：換行之後 {ms:.0f} ms 才有回應，上限 {NEWLINE_MAX_MS} ms")
        if ms is not None and not right:
            errors.append(f"第 {i} 次：回應的內容不對")
    if len(rounds) < NEWLINE_ROUNDS:
        errors.append(f"只做了 {len(rounds)} 次，要 {NEWLINE_ROUNDS} 次")
    got = [ms for _, ms, _ in rounds if ms is not None]
    told = f"{len(got)}/{len(rounds)} 次有回應" + (f"，最慢 {max(got):.0f} ms" if got else "")
    return told, errors


def judge_baud(after, half_ms):
    """after 是速度改回來之後收到的行（第一行可能不完整，已經拿掉）；half_ms 是送錯速度之前設定的 LED 半週期。

    錯的速度送的是 led 250。真的被執行的話，LED 0 會變成 250。
    """
    rec = records(after)
    replies = [r.args for r in rec if r.evt == "RSP"]
    errors = []
    if len(rec) != len(after) or any(b.seq != a.seq + 1 for a, b in zip(rec, rec[1:])):
        errors.append("改回 115200 之後，收到的事件還是壞的")
    if [r[1:3] for r in replies] != [("GARBLED", "-"), ("OK", "led"), ("OK", "stat")]:
        errors.append(f"改回來之後應該依序回答 GARBLED、OK led、OK stat，收到 {[','.join(r) for r in replies]}")
    switched = next((i for i, r in enumerate(rec) if r.evt == "RATE"), len(rec))
    led = [r.ms for r in rec[:switched] if r.evt == "LED" and r.args[0] == "0"]
    gaps = {b - a for a, b in zip(led, led[1:])}
    if not gaps or any(abs(g - half_ms) > 1 for g in gaps):
        errors.append(f"LED 0 的半週期應該還是 {half_ms} ms，實際是 {sorted(gaps) or '沒有看到'}")
    hw = next((int(r.args[2]) for r in reversed(rec) if r.evt == "RX"), None)
    if not hw:
        errors.append("韌體沒有回報收壞" if hw == 0 else "沒有收到 RX 回報")
    return f"韌體回報收壞 {hw or 0} 次，LED 沒有被改掉：{'是' if gaps == {half_ms} else '見下面'}", errors


FAULTS = {  # 送給 trouble 韌體的字 -> (叫什麼, UART 裡一定要有的)
    "s": ("stack 溢位", [r"Stack protection fault", r'Detected in task "culprit"']),
    "a": ("assert", [r"assert failed: culprit_task trouble\.c"]),
    "h": ("佔住 CPU", [r"Task watchdog got triggered", r"CPU 0: culprit"]),
}


def judge_fault(kind, lines):
    errors = [f"UART 裡沒有「{p}」" for p in FAULTS[kind][1] if not any(re.search(p, x) for x in lines)]
    at = next((i for i, x in enumerate(lines) if x.strip() == "CPU halted."), None)
    if at is None:
        errors.append("沒有停住（沒有 CPU halted.）")
    elif any(x.strip() for x in lines[at + 1:]):
        errors.append(f"停住之後又送了 {lines[at + 1:][:3]}")
    said = next((x for x in lines if re.search(FAULTS[kind][1][-1], x)), "沒有說出原因")
    return said.strip(), errors


def judge_groups(groups):
    """groups 是 [(韌體收到幾下, 人確不確定自己按了 10 下)]。"""
    errors = [f"有一組確定按了 {PER_GROUP} 下，韌體收到 {got} 下" for got, sure in groups if sure and got != PER_GROUP]
    good = sum(got == PER_GROUP for got, _ in groups)
    if good < GROUPS:
        errors.append(f"{PER_GROUP} 下一組，剛好對上的只有 {good} 組，要 {GROUPS} 組")
    void = sum(not sure for _, sure in groups)
    return f"{good} 組 × {PER_GROUP} 下都收到" + (f"，另有 {void} 組自己數錯，重按" if void else ""), errors


# ---- 各項測試 ----


class Hil:
    def __init__(self, board, out, skip=(), keyboard=None, auto_presses=AUTO_PRESSES):
        self.board, self.out, self.skip, self.keyboard = board, out, skip, keyboard
        self.auto_presses = auto_presses
        self.results = []  # [(名稱, 通過, 一行說明, [錯誤])]

    def report(self, name, told, errors):
        self.results.append((name, not errors, told, errors))
        print(f"  {'通過  ' if not errors else '不通過'} {name}：{told}", flush=True)
        for e in errors:
            print(f"           {e}", flush=True)

    def wanted(self, name):
        return name not in self.skip

    def session(self, name):
        path = self.out / f"{name}.log"
        self.board.reset()
        return Session(self.board.fd, path, self.keyboard)

    def check(self, name, *args):
        """交給 check_log.py。回傳 (輸出的每一行, 錯誤)。"""
        p = subprocess.run([sys.executable, str(ROOT / "scripts/check_log.py"), str(self.out / f"{name}.log"), "--esp-idf",
                            *map(str, args)], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (self.out / f"{name}.txt").write_text(p.stdout)
        lines = p.stdout.splitlines()
        errors = [x.removeprefix("不通過：") for x in lines if x.startswith("不通過：")]
        if p.returncode and not errors:
            errors = ["check_log.py 沒有跑完"] + lines[-3:]
        return lines, errors

    def capture(self, name, until_ms, limit_s, send=None):
        """和模擬器用同一支 capture_uart.py 收，所以送命令的規定也一樣。"""
        def late(*_):
            raise TimeoutError
        self.board.reset()
        fd = self.board.fd
        sender = capture_uart.Sender(fd, send, 128, 5, 0) if send else None
        old = signal.signal(signal.SIGALRM, late)
        signal.alarm(limit_s)
        try:
            with open(self.out / f"{name}.log", "wb", buffering=0) as out:
                if capture_uart.capture(fd, out, until_ms, sender):
                    raise HilError("序列埠斷了。USB 線是不是鬆了？")
        except TimeoutError:
            pass  # 收到多少算多少，少的部分 check_log.py 會說
        except OSError as e:
            raise HilError(f"序列埠斷了（{e.strerror}）。USB 線是不是鬆了？") from None
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)

    def flash(self, name):
        print(f"燒錄 {name} …", flush=True)
        (self.out / f"flash-{name}.txt").write_text(self.board.flash(name))

    def pick(self, lines, *words):
        return "；".join(x.strip() for w in words for x in lines if w in x)

    def task(self):
        print("  60 秒的紀錄，請等一下 …", flush=True)
        self.capture("task", 60050, 90)
        lines, errors = self.check("task", "--beat-ms", 500, "--led-ms", "200,700", "--count-ms", 60000, "--min-status", 12,
                                   *(["--hclk", HCLK] if self.wanted("hclk") else []))
        boot = next((r for r in records((self.out / "task.log").read_text("ascii", "replace").splitlines())), None)
        self.report("task", self.pick(lines, "事件 ") + f"；CPU {int(boot.args[1]) // 10**6 if boot else '?'} MHz", errors)

    def queue(self):
        self.capture("queue", 5000, 20)
        lines, errors = self.check("queue", "--burst", "all")
        self.report("queue", self.pick(lines, "連續送出"), errors)

    def uart(self):
        print("  1,000 條命令，請等一下 …", flush=True)
        sent = commands.mixed(random.Random(1), 1000)
        (self.out / "uart.json").write_text(json.dumps(sent))
        self.capture("uart", 0, 300, sent)
        lines, errors = self.check("uart", "--commands", self.out / "uart.json", "--led-ms", "200,700", "--beat-ms", 500)
        self.report("uart", self.pick(lines, "命令 ", "UART 收到"), errors)

    def newline(self):
        sent, rounds = [], []
        with self.session("newline") as s:
            s.boot()
            s.idle(0.5)
            for i in range(NEWLINE_ROUNDS):
                value = 300 + 10 * i
                s.write(f"led {value}".encode())
                early = [x for x in s.idle(0.1 + 0.007 * i) if ",RSP," in x]  # 每次隔的時間不同
                s.write(b"\n")
                line, took = s.wait(r",RSP,", 2)
                rounds.append((bool(early), took * 1000 if line else None, bool(line) and f",OK,led,{value}*" in line))
                sent.append([f"led {value}\n", ["OK", "led", value]])
            s.write(b"\nstat\n")
            sent += commands.CLOSE
            s.wait(r",RX,", 3)
            s.idle(0.1)
        (self.out / "newline.json").write_text(json.dumps(sent))
        told, errors = judge_newline(rounds)
        errors += self.check("newline", "--commands", self.out / "newline.json", "--beat-ms", 500)[1]
        self.report("newline", told, errors)

    def baud(self):
        half = 300
        with self.session("baud") as s:
            s.boot()
            s.idle(0.3)
            s.write(f"led {half}\n".encode())
            s.wait(r",RSP,", 2)
            s.idle(0.5)
            self.board.baud(WRONG_BAUD)
            s.write(b"led 250\n" * 10)
            termios.tcdrain(self.board.fd)
            s.idle(0.05)  # 最後一個字可能還在 USB 轉 UART 晶片裡。韌體這段時間送的字，PC 這邊也是亂碼
            self.board.baud(115200)
            s.idle(0.3)
            termios.tcflush(self.board.fd, termios.TCIFLUSH)
            s.pending = b""
            s.wait(r"", 2)  # 第一行可能少了開頭
            start = len(s.lines)
            s.idle(2)  # 看 LED 有沒有被改掉
            for text, what in ((b"\n", r",RSP,"), (b"led 400\n", r",RSP,"), (b"stat\n", r",RX,")):
                s.write(text)
                s.wait(what, 3)
            s.idle(0.3)
        self.report("baud", *judge_baud(s.lines[start:], half))

    def auto_press(self):
        """PC 用 DTR 按。寬度至少 20 ms，USB 慢個幾毫秒也不會短於去彈跳的 5 ms。"""
        rng = random.Random(1)
        print(f"  PC 自己按 {self.auto_presses} 次，請不要碰板子 …", flush=True)
        with self.session("auto_press") as s:
            s.boot()
            s.idle(0.5)
            try:
                for _ in range(self.auto_presses):
                    self.board.press(True)
                    s.idle(rng.uniform(0.020, 0.050))
                    self.board.press(False)
                    s.idle(rng.uniform(0.030, 0.080))
            finally:
                with contextlib.suppress(OSError):  # 線掉了的話，讓原本的錯誤傳出去
                    self.board.press(False)
            s.idle(0.5)
        lines, errors = self.check("auto_press", "--pressed", self.auto_presses, "--led-ms", "200,700", "--beat-ms", 500)
        self.report("auto_press", self.pick(lines, "按鍵 ", "EXTI"), errors)

    def faults(self):
        for kind, (title, _) in FAULTS.items():
            if not self.wanted(f"fault_{kind}"):
                continue
            with self.session(f"fault_{kind}") as s:
                s.boot()
                try:
                    s.idle(0.5)
                    s.write(kind.encode())
                    s.wait(r"CPU halted\.", 15)
                    s.idle(1.5)  # 應該什麼都不會再來
                except Rebooted:
                    self.report(f"fault_{kind}（{title}）", "沒有停住", ["板子重新開機了，應該要停住才對"])
                    continue
            told, errors = judge_fault(kind, s.lines)
            self.report(f"fault_{kind}（{title}）", told, errors)

    def led(self):
        """把紀錄裡的狀態畫出來，讓人和板子比。LED 0 放慢成一秒換一次，才看得清楚。"""
        names = {(0, 0): ("40", "不亮"), (1, 0): ("41", "紅"), (0, 1): ("44", "藍"), (1, 1): ("45", "紫")}
        lit = [0, 0]

        def draw(line):
            for r in records([line]):
                if r.evt == "LED":
                    lit[int(r.args[0])] = int(r.args[1])
                    color, name = names[tuple(lit)]
                    print(f"\r\033[K  \033[{color}m        \033[0m {name}\t一樣按 y、不一樣按 n，再按 Enter：", end="", flush=True)

        with self.session("led") as s:
            s.boot()
            s.write(b"led 1000\n")
            print("\n【看 LED】下面的色塊是紀錄裡的狀態，板子上的 RGB LED 應該同時變成一樣的顏色。看十幾秒再回答。")
            same = s.yes("", draw)
            note = "" if same else s.ask("哪裡不一樣？簡單寫一句，再按 Enter：")
        errors = self.check("led", "--beat-ms", 500)[1]
        self.report("led", "和紀錄一致" if same else "和紀錄不一致", errors + ([f"人看到的：{note}"] if not same else []))

    def presses(self):
        groups = []
        with self.session("presses") as s:
            s.boot()
            print(f"\n【按 BOOT 鍵】一共 {GROUPS} 組，每組 {PER_GROUP} 下。兩顆鍵裡標 BOOT 的那一顆，不要按到 RST。\n"
                  "快慢隨意，像平常按按鈕就好。每一下紅光會在快閃、慢閃之間切換。")
            while sum(got == PER_GROUP for got, _ in groups) < GROUPS and len(groups) < 2 * GROUPS:
                start = len(s.lines)
                done = sum(got == PER_GROUP for got, _ in groups)
                s.ask(f"第 {done + 1} 組：按 {PER_GROUP} 下，按完再按 Enter：")
                s.idle(0.3)
                got = sum(",BTN,1*" in x for x in s.lines[start:])
                sure = got == PER_GROUP or s.yes(
                    f"  韌體收到 {got} 下。你確定剛剛按了剛好 {PER_GROUP} 下嗎？確定按 y；可能數錯了按 n，這一組重按：")
                groups.append((got, sure))
                if got == PER_GROUP:
                    print(f"  收到 {got} 下")
            rate = s.yes("按的時候，紅光有沒有跟著在快閃、慢閃之間切換？有按 y、沒有按 n，再按 Enter：")
            s.idle(0.3)
        (self.out / "presses.json").write_text(json.dumps(groups))
        told, errors = judge_groups(groups)
        # 一組一組的次數上面判過了。這裡用全部的次數，因為回答問題時也可能多按幾下
        total = sum(",BTN,1*" in x for x in s.lines)
        lines, more = self.check("presses", "--pressed", total, "--led-ms", "200,700", "--beat-ms", 500)
        if not rate:
            errors.append("人看到的：紅光沒有跟著切換")
        self.report("presses", told + "；" + self.pick(lines, "EXTI"), errors + more)

    def auto(self):
        if self.wanted("queue"):
            self.flash("burst")
            self.queue()
        if self.wanted("faults"):
            self.flash("trouble")
            self.faults()
        self.flash("rtos")
        for name in ("task", "uart", "newline", "baud", "auto_press"):
            if self.wanted(name):
                try:
                    getattr(self, name)()
                except Rebooted:
                    self.report(name, "沒有做完", ["板子中途自己重新開機了。測試時如果有按到 RST，重跑一次"])

    def hands(self):
        for step in (self.led, self.presses):
            for _ in range(3):
                try:
                    step()
                    break
                except Rebooted:
                    print("\n板子重新開機了，可能是按到 RST。這一項重來。")
            else:
                raise HilError("板子一直重新開機。沒有按 RST 的話，把這次的結果傳給我")


def machine():
    try:
        system = dict(x.split("=", 1) for x in Path("/etc/os-release").read_text().splitlines() if "=" in x)["PRETTY_NAME"]
    except (OSError, KeyError):
        system = "?"
    git = subprocess.run(["git", "describe", "--always", "--dirty"], cwd=ROOT, text=True, capture_output=True).stdout.strip()
    return f"{system.strip(chr(34))}，Linux {platform.release()}，Python {platform.python_version()}，commit {git or '?'}"


def finish(hil, stopped):
    """寫 summary.txt，打包成 zip。中途停掉也要留下已經有的。"""
    good = sum(ok for _, ok, _, _ in hil.results)
    bad = len(hil.results) - good
    last = stopped or ("全部通過" if not bad else f"{bad} 項不通過")
    text = [f"ESP32-C3 上板驗收，{time.strftime('%Y-%m-%d %H:%M')}，{machine()}"]
    for name, ok, told, errors in hil.results:
        text += [f"{'通過　' if ok else '不通過'} {name}：{told}", *(f"         {e}" for e in errors)]
    text.append(f"結果：{good} 項通過，{bad} 項不通過" + (f"，沒有測完：{stopped}" if stopped else ""))
    (hil.out / "summary.txt").write_text("\n".join(text) + "\n")
    path = hil.out.with_name(hil.out.name + ".zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(hil.out.iterdir()):
            z.write(f, f"{hil.out.name}/{f.name}")
    print(f"\n結果：{last}（{good} 項通過，{bad} 項不通過）\n紀錄：{path}")


def main(argv=None, board=None, build=True, **kw):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port")
    ap.add_argument("--out", type=Path, help="預設 build/esp32c3-hil/<日期時間>")
    which = ap.add_mutually_exclusive_group()
    which.add_argument("--auto", action="store_true")
    which.add_argument("--hands", action="store_true")
    a = ap.parse_args(argv)
    out = a.out or ROOT / "build/esp32c3-hil" / time.strftime("%Y%m%d-%H%M%S")
    hil, stopped, code = None, None, 2
    try:
        if out.exists():
            raise HilError(f"已經有 {out} 了，換一個名稱，紀錄才不會混在一起")
        board = board or SerialBoard(a.port or find_port())
        print(f"板子在 {board.port}")
        board.open()  # 權限不對的話，現在就說，不要等到燒錄
        if build:  # 找到板子之後才編譯，線沒接好的話馬上就知道
            print("編譯三個韌體，第一次要等一下 …", flush=True)
            if subprocess.run([ROOT / "scripts/esp32c3_build.sh", "rtos", "burst", "trouble"]).returncode:
                raise HilError("編譯失敗，把上面的訊息貼給我")
        out.mkdir(parents=True)
        hil = Hil(board, out, **kw)
        if not a.hands:
            hil.auto()
        else:
            hil.flash("rtos")
        if not a.auto:
            hil.hands()
        code = 0 if all(ok for _, ok, _, _ in hil.results) else 1
    except HilError as e:
        stopped = str(e)
        print(f"\nesp32c3_hil: {e}", file=sys.stderr)
    except subprocess.TimeoutExpired:
        stopped = "燒錄太久沒有結束。重新插拔 USB 再試"
        print(f"\nesp32c3_hil: {stopped}", file=sys.stderr)
    except (OSError, termios.error) as e:  # 讀寫到一半線掉了，會從任何一個地方冒出來
        stopped = f"序列埠斷了，USB 線是不是鬆了？（{e}）"
        print(f"\nesp32c3_hil: {stopped}", file=sys.stderr)
    except KeyboardInterrupt:
        stopped, code = "按了 Ctrl-C", 130
    finally:
        if board:
            board.close()
    if hil:
        finish(hil, stopped.splitlines()[0] if stopped else None)
    return code


if __name__ == "__main__":
    sys.exit(main())
