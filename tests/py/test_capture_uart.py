"""capture_uart.py 的測試：逾時被殺掉時，已經收到的事件不能不見。"""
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


if __name__ == "__main__":
    unittest.main()
