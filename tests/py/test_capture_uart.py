"""capture_uart.py 的測試：逾時被殺掉時，已經收到的事件不能不見。"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "capture_uart.py"


class Capture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fifo, self.out = Path(tmp.name) / "uart", Path(tmp.name) / "uart.log"
        os.mkfifo(self.fifo)

    def start(self, until):
        p = subprocess.Popen([sys.executable, SCRIPT, "--until-ms", str(until), "--input", self.fifo,
                              "--out", self.out], stderr=subprocess.DEVNULL)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p

    def test_received_lines_survive_being_killed(self):
        p = self.start(1000)
        with open(self.fifo, "wb", buffering=0) as w:
            w.write(b"$0,0,BOOT*00\n$1,5,LED*00\n")
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not (self.out.exists() and self.out.stat().st_size):
                time.sleep(0.02)
            p.terminate()
            p.wait()
        self.assertEqual(self.out.read_bytes(), b"$0,0,BOOT*00\n$1,5,LED*00\n")

    def test_stops_at_requested_time(self):
        p = self.start(5)
        with open(self.fifo, "wb", buffering=0) as w:
            w.write(b"$0,0,A*00\n$1,5,B*00\n$2,6,C*00\n")
            self.assertEqual(p.wait(5), 0)
        self.assertEqual(self.out.read_bytes(), b"$0,0,A*00\n$1,5,B*00\n")

    def test_early_disconnect_is_an_error_and_drops_half_line(self):
        p = self.start(5)
        with open(self.fifo, "wb", buffering=0) as w:
            w.write(b"$0,0,A*00\n$1,1,")
        self.assertEqual(p.wait(5), 3)
        self.assertEqual(self.out.read_bytes(), b"$0,0,A*00\n")

    def test_assert_ends_the_capture_without_waiting_for_the_deadline(self):
        # 韌體停住之後時間不會再走，等 --until-ms 只會等到逾時
        p = self.start(60000)
        with open(self.fifo, "wb", buffering=0) as w:
            w.write(b"$0,0,BOOT*00\n$1,0,ASSERT,port.c,343*00\n")
            self.assertEqual(p.wait(5), 0)
        self.assertTrue(self.out.read_bytes().endswith(b"ASSERT,port.c,343*00\n"))

    def test_any_fault_ends_the_capture_and_its_details_are_kept(self):
        p = self.start(60000)
        with open(self.fifo, "wb", buffering=0) as w:
            w.write(b"$0,0,FAULT,STACK,work*00\n$1,0,REGS,08000000,08000000*00\n")
            self.assertEqual(p.wait(5), 0)
        self.assertIn(b"REGS", self.out.read_bytes())

    def test_esp_idf_panic_ends_the_capture(self):
        p = self.start(60000)
        with open(self.fifo, "wb", buffering=0) as w:
            w.write(b"$0,0,BOOT*00\nassert failed: x\r\nCPU halted.\r\n")
            self.assertEqual(p.wait(5), 0)
        self.assertIn(b"assert failed", self.out.read_bytes())

    def test_lines_after_an_assert_are_kept_so_they_can_be_judged(self):
        p = self.start(60000)
        with open(self.fifo, "wb", buffering=0) as w:
            w.write(b"$0,0,ASSERT,port.c,343*00\n")
            time.sleep(0.1)
            w.write(b"$1,500,BEAT,0*00\n")
            self.assertEqual(p.wait(5), 0)
        self.assertIn(b"BEAT", self.out.read_bytes())


class Send(unittest.TestCase):
    """--send：一邊收、一邊照規定的節奏送命令。測試自己扮演韌體。"""

    COMMANDS = [["led 250\n", ["OK", "led", 250]], ["\n", None], ["x\n", ["UNKNOWN", "-", 0]], ["stat\n", ["OK", "stat", 0]]]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        self.rx, self.tx, self.out, self.json = d / "uart", d / "tx", d / "uart.log", d / "commands.json"
        os.mkfifo(self.rx)
        os.mkfifo(self.tx)
        self.json.write_text(json.dumps(self.COMMANDS))

    def start(self, *extra):
        # 和 sim_test.sh 一樣用讀寫模式開，兩邊才不會互相等
        self.tx_fd = os.open(self.tx, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, self.tx_fd)
        p = subprocess.Popen([sys.executable, SCRIPT, "--until-ms", "0", "--input", self.rx, "--out", self.out,
                              "--send", self.json, "--to", self.tx, *extra], stderr=subprocess.DEVNULL)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.uart = os.fdopen(os.open(self.rx, os.O_RDWR), "wb", buffering=0)  # 對方沒起來時才不會卡在這裡
        self.addCleanup(self.uart.close)
        return p

    def sent(self, want, seconds=5):
        got, end = b"", time.monotonic() + seconds
        while time.monotonic() < end and len(got) < len(want):
            try:
                got += os.read(self.tx_fd, 4096)
            except BlockingIOError:
                time.sleep(0.01)
        self.assertEqual(got, want)

    def nothing_sent(self):
        time.sleep(0.15)
        with self.assertRaises(BlockingIOError):
            os.read(self.tx_fd, 1)

    def test_waits_for_boot_then_keeps_to_the_window(self):
        p = self.start("--window", "8")
        self.nothing_sent()  # 韌體還沒開始收，送了會不見
        self.uart.write(b"$0,0,BOOT,x,1,1*00\n")
        self.sent(b"led 250\n")  # 8 bytes，剛好滿了
        self.nothing_sent()
        self.uart.write(b"$1,5,RSP,0,OK,led,250*00\n")
        self.sent(b"\nx\nstat\n")  # 空行沒有回應，算在下一條命令裡。3 + 5 bytes 又剛好滿
        self.uart.write(b"$2,6,RSP,1,UNKNOWN,-,0*00\n")
        self.uart.write(b"$3,7,RSP,2,OK,stat,0*00\n$4,506,BEAT,0*00\n")
        self.assertIsNone(p.poll())  # 最後一個回應之後還要再收 500 ms，才看得到命令造成的結果
        self.uart.write(b"$5,507,BEAT,1*00\n")
        self.assertEqual(p.wait(5), 0)

    def test_window_zero_sends_everything_but_the_last_at_once(self):
        p = self.start("--window", "0")
        self.uart.write(b"$0,0,BOOT,x,1,1*00\n")
        self.sent(b"led 250\n\nx\n")
        self.nothing_sent()
        self.sent(b"stat\n")  # 一陣子都沒有新的回應，才送最後一條
        self.uart.write(b"$1,5,RSP,0,OK,stat,0*00\n$2,505,BEAT,0*00\n")
        self.assertEqual(p.wait(5), 0)

    def test_pace_waits_for_the_firmware_clock(self):
        self.start("--pace-ms", "50")
        self.uart.write(b"$0,0,BOOT,x,1,1*00\n")
        self.nothing_sent()
        self.uart.write(b"$1,50,LED,0,1*00\n")
        self.sent(b"led 250\n")
        self.uart.write(b"$2,51,RSP,0,OK,led,250*00\n$3,99,LED,0,0*00\n")
        self.nothing_sent()  # 回應已經到了，但離上一次送還不到 50 ms
        self.uart.write(b"$4,100,LED,0,1*00\n")
        self.sent(b"\nx\n")

    def test_no_answer_ends_the_capture_even_if_other_events_keep_coming(self):
        # 真的韌體不會安靜：少了一個回應，LED 和心跳還是一直送
        p = self.start("--patience", "0.3")
        self.uart.write(b"$0,0,BOOT,x,1,1*00\n")
        end = time.monotonic() + 3
        while p.poll() is None and time.monotonic() < end:
            self.uart.write(b"$1,5,LED,0,1*00\n")
            time.sleep(0.01)
        self.assertEqual(p.poll(), 0)

    def test_waiting_for_the_pace_is_not_giving_up(self):
        p = self.start("--patience", "0.2", "--pace-ms", "50")
        self.uart.write(b"$0,0,BOOT,x,1,1*00\n$1,50,LED,0,1*00\n")
        self.sent(b"led 250\n")
        self.uart.write(b"$2,51,RSP,0,OK,led,250*00\n")
        time.sleep(0.5)  # 該回的都回了，只是韌體的時間還沒走到下一條
        self.assertIsNone(p.poll())
        self.uart.write(b"$3,100,LED,0,0*00\n")
        self.sent(b"\nx\n")

    def test_no_answer_ends_the_capture_so_it_can_be_judged(self):
        p = self.start("--window", "1", "--patience", "0.3")  # 一條命令就超過也要送得出去
        self.uart.write(b"$0,0,BOOT,x,1,1*00\n")
        self.sent(b"led 250\n")
        self.assertEqual(p.wait(5), 0)
        self.assertIn(b"BOOT", self.out.read_bytes())


if __name__ == "__main__":
    unittest.main()
