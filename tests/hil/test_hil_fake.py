"""esp32c3_hil.py 的測試。板子用假的：一個執行緒照 docs/protocol.md 送事件、收命令、回應按鍵，人也是假的。

和真的 QEMU 接起來的測試在 tests/sh/test_hil_qemu.sh，那邊沒有 GPIO 與波形，所以按鍵、速度不合、
需要人回答的部分在這裡測。
"""
import contextlib
import io
import os
import pty
import struct
import sys
import tempfile
import termios
import threading
import time
import tty
import unittest
import zipfile
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TESTS.parent / "scripts"), str(TESTS / "py")]
import esp32c3_hil as hil  # noqa: E402
from test_check_log import line  # noqa: E402

FAULT_LOG = {
    "s": ["Guru Meditation Error: Core  0 panic'ed (Stack protection fault). ", "", 'Detected in task "culprit" at 0x42007a3e',
          "Stack pointer: 0x3fc91d20", "", "CPU halted."],
    "h": ["E (5310) task_wdt: Task watchdog got triggered. The following tasks/users did not reset the watchdog in time:",
          "E (5310) task_wdt: CPU 0: culprit", "CPU halted."],
}


class Firmware(threading.Thread):
    """rtos 韌體對外的樣子：LED、心跳、按鍵、led 與 stat 命令。lose：弄丟第幾次按下。"""

    def __init__(self, fd, lose=(), deaf=False, obey_noise=False):
        super().__init__(daemon=True)
        self.fd, self.lose, self.deaf, self.obey_noise = fd, lose, deaf, obey_noise
        self.lock, self.stopped = threading.Lock(), False
        self.baud = 115200
        self.boot()

    def boot(self):
        with self.lock:
            self.zero = time.monotonic()
            self.seq = self.replies = self.received = self.errors = self.downs = self.edges = 0
            self.half, self.led, self.due, self.beat = [200, 700], [0, 0], [200, 700], 0
            self.text, self.gap = b"", False
            os.write(self.fd, b"ESP-ROM:esp32c3-api1-20210207\r\n")
            self.emit(0, "BOOT", "esp32c3", hil.HCLK, 1)

    def now(self):
        return int((time.monotonic() - self.zero) * 1000)

    def emit(self, ms, *event):
        data = line(self.seq, ms, *event) + "\n"
        self.seq += 1
        os.write(self.fd, data.encode() if self.baud == 115200 else b"\xf0\x80" * (len(data) // 12))

    def catch_up(self):
        now = self.now()
        while (next_ms := min(*self.due, 500 * (self.beat + 1))) <= now:
            for i in (0, 1):
                if self.due[i] == next_ms:
                    self.led[i] ^= 1
                    self.emit(next_ms, "LED", i, self.led[i])
                    self.due[i] += self.half[i]
            if 500 * (self.beat + 1) == next_ms:
                self.emit(next_ms, "BEAT", self.beat)
                self.beat += 1
        return now

    def rate(self, now, half):
        if half != self.half[0]:
            self.half[0] = half
            self.emit(now, "RATE", 0, half)

    def press(self, down):
        with self.lock:
            now = self.catch_up()
            if down:
                self.downs += 1
            if self.downs in self.lose:
                return
            if down:
                self.edges += 2  # 彈跳
                self.emit(now, "BTN", 1)
                self.rate(now, 100 if self.half[0] == 200 else 200)
            else:
                self.emit(now, "BTN", 0)
                self.emit(now, "EXTI", self.edges, 0, 0, self.edges, 0)

    def command(self, now, text):
        if self.gap:
            reply = ("GARBLED", "-", 0)
        elif text.startswith(b"led "):
            self.rate(now, int(text[4:]))
            reply = ("OK", "led", int(text[4:]))
        else:
            reply = ("OK", "stat", 0)
        self.gap = False
        self.emit(now, "RSP", self.replies, *reply)
        self.replies += 1
        if reply[1] == "stat":
            self.emit(now, "STAT", 1000 * now, 1, 9000, 9000)
            self.emit(now, "TASK", "IDLE", 300, 1000 * now)
            self.emit(now, "RX", self.received, 0, self.errors)

    def run(self):
        while not self.stopped:
            with self.lock:
                now = self.catch_up()
                with contextlib.suppress(BlockingIOError):
                    for c in os.read(self.fd, 4096):
                        if self.baud != 115200:
                            self.errors += 1
                            self.gap = True
                            if self.obey_noise:
                                self.half[0] = 250
                            continue
                        self.received += 1
                        if c != 10:
                            self.text += bytes([c])
                        elif (self.text or self.gap) and not self.deaf:
                            self.command(now, self.text)
                            self.text = b""
            time.sleep(0.001)


class FakeBoard(hil.SerialBoard):
    def __init__(self, test, **kw):
        self.master, slave = pty.openpty()
        tty.setraw(slave)
        os.set_blocking(self.master, False)
        super().__init__(os.ttyname(slave))
        self.slave, self.firmware, self.kw = slave, None, kw
        test.addCleanup(self.stop)
        self.open()

    def flash(self, name):
        return ""

    def unplug(self):
        """USB 線掉了：兩端都關掉，之後讀寫都是 EIO。"""
        self.firmware.stopped = True
        self.firmware.join()
        os.close(self.slave)
        os.close(self.master)

    def stop(self):
        if self.firmware:
            self.firmware.stopped = True
            self.firmware.join()
        self.close()

    def lines(self, dtr, rts):
        """和板上的電路一樣：只有 RTS 是重置，只有 DTR 是按鍵。"""
        if rts and not dtr:
            if self.firmware:
                self.firmware.stopped = True
                self.firmware.join()
            self.firmware = None
        elif self.firmware is None:
            self.firmware = Firmware(self.master, **self.kw)
            self.firmware.start()
            self.down = False
        elif dtr != self.down:
            self.down = dtr
            self.firmware.press(dtr)

    def baud(self, rate):
        super().baud(rate)
        if getattr(self, "firmware", None):
            self.firmware.baud = rate


class Person:
    """假的人：readline() 時才動手，像真的人一樣先做完再按 Enter。"""

    def __init__(self, board, answers):
        self.board, self.answers = board, list(answers)
        self.r, w = os.pipe()
        os.write(w, b"x")  # 讓 select 一直覺得有字可以讀
        self.w = w

    def fileno(self):
        return self.r

    def readline(self):
        answer = self.answers.pop(0)
        if callable(answer):
            answer = answer(self.board)
        return answer + "\n"


def push(times):
    def go(board):
        for _ in range(times):
            board.press(True)
            time.sleep(0.01)
            board.press(False)
            time.sleep(0.01)
        return ""
    return go


THREE = mock.patch.object(hil, "GROUPS", 3)  # 不必每次都按滿 100 下


class WithBoard(unittest.TestCase):
    def run_(self, step, answers=(), presses=20, **firmware):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        board = FakeBoard(self, **firmware)
        person = Person(board, answers)
        h = hil.Hil(board, Path(tmp.name), keyboard=person, auto_presses=presses)
        with contextlib.redirect_stdout(io.StringIO()) as said:
            getattr(h, step)()
        self.said, self.left = said.getvalue(), person.answers
        (name, ok, told, errors), = h.results
        return ok, told, errors

    def test_newline(self):
        ok, told, errors = self.run_("newline")
        self.assertTrue(ok, errors)
        self.assertIn("20/20", told)

    def test_newline_without_any_reply(self):
        with mock.patch.object(hil, "NEWLINE_ROUNDS", 1):
            ok, _, errors = self.run_("newline", deaf=True)
        self.assertFalse(ok)
        self.assertTrue(any("卡住" in e for e in errors), errors)

    def test_wrong_baud(self):
        ok, told, errors = self.run_("baud")
        self.assertTrue(ok, errors)
        self.assertIn("收壞 80 次", told)

    def test_wrong_baud_that_ran_a_command(self):
        ok, _, errors = self.run_("baud", obey_noise=True)
        self.assertFalse(ok)
        self.assertTrue(any("半週期" in e for e in errors), errors)

    def test_auto_press(self):
        ok, told, errors = self.run_("auto_press")
        self.assertTrue(ok, errors)
        self.assertIn("按鍵 20 次，收到 20 次", told)

    def test_auto_press_loses_one(self):
        ok, _, errors = self.run_("auto_press", lose=(7,))
        self.assertFalse(ok)
        self.assertTrue(any("按了 20 次，韌體說 19 次" in e for e in errors), errors)

    def test_person_presses_100_times(self):
        ok, told, errors = self.run_("presses", [push(10)] * 10 + ["y"])
        self.assertTrue(ok, errors)
        self.assertIn("10 組 × 10 下", told)

    def test_person_who_miscounted_repeats_the_group(self):
        with THREE:
            ok, told, errors = self.run_("presses", [push(10), push(9), "n", push(10), push(10), "y"])
        self.assertTrue(ok, errors)
        self.assertIn("1 組自己數錯", told)
        self.assertEqual(self.left, [])

    def test_presses_outside_the_groups_do_not_fail(self):
        # 問「紅光有沒有跟著切換」的時候，很自然會再按幾下看看
        def look(board):
            push(2)(board)
            return "y"
        with THREE:
            ok, _, errors = self.run_("presses", [push(10)] * 3 + [look])
        self.assertTrue(ok, errors)

    def test_lost_press_fails_when_the_person_is_sure(self):
        with THREE:
            ok, _, errors = self.run_("presses", [push(10), "y"] + [push(10)] * 3 + ["y"], lose=(4,))
        self.assertFalse(ok)
        self.assertTrue(any("收到 9 下" in e for e in errors), errors)

    def test_count_is_not_shown_before_the_person_is_done(self):
        # 邊按邊顯示的話，人會按到畫面上出現 10 為止，漏掉的就看不出來了
        with THREE:
            self.run_("presses", [push(10)] * 3 + ["y"])
        before = self.said[:self.said.index("第 1 組")] + self.said.split("第 1 組")[1].split("：")[1]
        self.assertNotIn("收到", before)

    def test_pressing_rst_is_noticed(self):
        def rst(board):
            board.lines(dtr=False, rts=True)
            board.lines(dtr=False, rts=False)
            return ""
        with self.assertRaises(hil.Rebooted):
            self.run_("presses", [rst])

    def test_led(self):
        def look(_):
            time.sleep(1.2)
            return "y"
        ok, _, errors = self.run_("led", ["?", look])
        self.assertTrue(ok, errors)

    def test_led_different(self):
        ok, _, errors = self.run_("led", ["n", "紅的變成綠的"])
        self.assertFalse(ok)
        self.assertIn("人看到的：紅的變成綠的", errors)


class WholeRun(unittest.TestCase):
    """從 main() 進去：不管怎麼結束，都要留下 summary.txt 與 zip。"""

    def run_main(self, board, *argv, answers=(), **kw):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out = Path(tmp.name) / "v1.2"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = hil.main([*argv, "--out", str(out)], board, build=False, keyboard=Person(board, answers), **kw)
        with zipfile.ZipFile(f"{out}.zip") as z:
            return code, z.read("v1.2/summary.txt").decode()

    def test_hands(self):
        with THREE:
            code, text = self.run_main(FakeBoard(self), "--hands", answers=["y", push(10), push(10), push(10), "y"])
        self.assertEqual(code, 0, text)
        self.assertIn("2 項通過，0 項不通過", text)

    def test_unplugged_while_the_pc_is_pressing(self):
        board = FakeBoard(self)
        press, count = board.press, iter(range(100))

        def falls_out(down):
            if next(count) == 9:
                board.unplug()
            press(down)
        board.press = falls_out
        code, text = self.run_main(board, "--auto", skip=("queue", "faults", "task", "uart", "newline", "baud"))
        self.assertEqual(code, 2)
        self.assertIn("沒有測完：序列埠斷了", text)

    def test_reboot_instead_of_halt_is_a_failure_and_the_rest_goes_on(self):
        board = FakeBoard(self)

        class Reboots(Firmware):
            def command(self, now, text):
                pass

            def run(self):
                time.sleep(0.8)
                self.boot()
        with mock.patch(f"{__name__}.Firmware", Reboots):
            code, text = self.run_main(board, "--auto", skip=("queue", "fault_a", "task", "uart", "newline", "baud", "auto_press"))
        self.assertEqual(code, 1)
        self.assertEqual(text.count("重新開機"), 2, text)  # 兩種都做了，都不通過

    def test_existing_directory_is_refused_before_touching_the_board(self):
        with tempfile.TemporaryDirectory() as out, contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(hil.main(["--out", out], mock.Mock(**{"open.side_effect": AssertionError})), 2)
        self.assertIn("已經有", said.getvalue())


class Judges(unittest.TestCase):
    def test_newline_must_not_be_late_early_or_wrong(self):
        good = [(False, 3.0, True)] * hil.NEWLINE_ROUNDS
        self.assertEqual(hil.judge_newline(good)[1], [])
        for bad in ((True, 3.0, True), (False, None, False), (False, 101.0, True), (False, 3.0, False)):
            self.assertEqual(len(hil.judge_newline(good[1:] + [bad])[1]), 1, bad)
        self.assertTrue(hil.judge_newline(good[1:])[1])

    def after(self, rx=3, replies=(("GARBLED", "-", 0), ("OK", "led", 400), ("OK", "stat", 0)), gap=300, seq=40):
        events = [(5000, "LED", 0, 1), (5000 + gap, "LED", 0, 0)]
        events += [(6000, "RSP", i + 1, *r) for i, r in enumerate(replies)] + [(6000, "RX", 90, 0, rx)]
        events.insert(3, (6000, "RATE", 0, 400))
        return [line(seq + i, *e) for i, e in enumerate(events)]

    def test_baud(self):
        self.assertEqual(hil.judge_baud(self.after(), 300)[1], [])
        self.assertTrue(any("沒有回報收壞" in e for e in hil.judge_baud(self.after(rx=0), 300)[1]))
        self.assertTrue(any("半週期" in e for e in hil.judge_baud(self.after(gap=250), 300)[1]))
        self.assertTrue(any("依序" in e for e in hil.judge_baud(self.after(replies=(("OK", "led", 250),)), 300)[1]))
        self.assertTrue(any("壞的" in e for e in hil.judge_baud([*self.after(), "$1,2,xx"], 300)[1]))
        self.assertTrue(any("沒有收到 RX" in e for e in hil.judge_baud(self.after()[:-1], 300)[1]))

    def test_fault_must_say_why_and_who_and_stop(self):
        for kind, lines in FAULT_LOG.items():
            self.assertEqual(hil.judge_fault(kind, lines)[1], [], kind)
            self.assertIn("culprit", hil.judge_fault(kind, lines)[0])
            self.assertTrue(hil.judge_fault(kind, lines[:-1])[1])
            self.assertTrue(hil.judge_fault(kind, [*lines, "ESP-ROM:esp32c3-api1-20210207"])[1])
        # QEMU 沒有護欄，停機的原因是別的，不能算過
        self.assertTrue(hil.judge_fault("s", ["Guru Meditation Error: Core  0 panic'ed (Load access fault).", "CPU halted."])[1])

    def test_groups(self):
        good = [(10, True)] * 10
        self.assertEqual(hil.judge_groups(good)[1], [])
        self.assertEqual(hil.judge_groups([*good, (11, False)])[1], [])
        self.assertTrue(hil.judge_groups([*good, (11, True)])[1])
        self.assertTrue(hil.judge_groups(good[1:])[1])


class Lines(unittest.TestCase):
    """DTR 與 RTS 的順序。只有 DTR 動作而晶片正好重置的話，會進入燒錄模式而不是執行韌體。"""

    def sets(self, action):
        board = hil.SerialBoard("/dev/null")
        master, board.fd = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, board.fd)
        other, seen = termios.TIOCM_CTS, []

        def ioctl(_, request, data):
            if request == termios.TIOCMGET:
                return struct.pack("I", other | termios.TIOCM_DTR | termios.TIOCM_RTS)
            self.assertEqual(request, termios.TIOCMSET)
            bits = struct.unpack("I", data)[0]
            self.assertTrue(bits & other)
            seen.append((bool(bits & termios.TIOCM_DTR), bool(bits & termios.TIOCM_RTS)))

        with mock.patch.object(hil.fcntl, "ioctl", ioctl):
            action(board)
        return seen

    def test_reset_never_holds_the_button(self):
        self.assertEqual(self.sets(lambda b: b.reset()), [(False, True), (False, False)])

    def test_press_never_touches_reset(self):
        self.assertEqual(self.sets(lambda b: (b.press(True), b.press(False))), [(True, False), (False, False)])


    def test_close_gives_up_exclusive_use(self):
        # 不放棄的話，另一端還開著的時候（QEMU 的 pty），esptool 會打不開。root 不受限制，所以看有沒有呼叫
        board = hil.SerialBoard(os.devnull)
        board.fd = os.open(os.devnull, os.O_RDWR)
        with mock.patch.object(hil.fcntl, "ioctl") as ioctl:
            board.close()
        self.assertEqual([c.args[1] for c in ioctl.call_args_list], [termios.TIOCNXCL])


if __name__ == "__main__":
    unittest.main()
