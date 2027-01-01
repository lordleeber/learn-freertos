#!/usr/bin/env python3
"""把樂鑫的 QEMU 當成板子，執行 scripts/esp32c3_hil.py 的自動部分。由 tests/sh/test_hil_qemu.sh 執行。

燒錄是真的：QEMU 先用下載模式開機，esptool 對著晶片內建的下載程式把韌體寫進去，再用平常的模式開機。
QEMU 沒有 GPIO、沒有波形、沒有 stack 護欄、CPU 頻率固定回答 80 MHz，這幾項跳過，只能在板子上驗。
"""
import os
import pty
import shutil
import subprocess
import sys
import tempfile
import termios
import time
import tty
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import esp32c3_hil as hil  # noqa: E402


class QemuBoard(hil.SerialBoard):
    def __init__(self, qemu, work):
        self.master, self.slave = pty.openpty()  # 兩端都留著，QEMU 重開時才不會斷線
        tty.setraw(self.slave)
        super().__init__(os.ttyname(self.slave))
        self.qemu, self.work, self.process = qemu, work, None
        (work / "flash.bin").write_bytes(b"\xff" * (4 << 20))
        shutil.copy(hil.BINARIES / "efuse.bin", work / "efuse.bin")

    def start(self, *extra):
        self.stop()
        termios.tcflush(self.slave, termios.TCIOFLUSH)
        self.process = subprocess.Popen(
            [self.qemu, "-M", "esp32c3", "-nic", "none", "-display", "none", "-monitor", "none", "-serial", "stdio",
             "-drive", f"file={self.work}/flash.bin,if=mtd,format=raw",
             "-drive", f"file={self.work}/efuse.bin,if=none,format=raw,id=efuse",
             "-global", "driver=nvram.esp32c3.efuse,property=drive,value=efuse", *extra],
            stdin=self.master, stdout=self.master, stderr=subprocess.DEVNULL)

    def stop(self):
        if self.process:
            self.process.terminate()
            self.process.wait(10)
            self.process = None

    def reset(self):
        self.start("-icount", "shift=3,align=off,sleep=off",
                   "-global", "driver=timer.esp32c3.timg,property=wdt_disable,value=false")

    def flash_resets(self):
        return ["--before", "no-reset", "--after", "no-reset"]

    def flash(self, name):
        self.start("-global", "driver=esp32c3.gpio,property=strap_mode,value=0x02",
                   "-global", "driver=timer.esp32c3.timg,property=wdt_disable,value=true")
        time.sleep(1)
        text = super().flash(name)
        self.stop()
        return text


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
        board = QemuBoard(sys.argv[1], Path(tmp))
        try:
            sys.exit(hil.main(["--auto", "--out", sys.argv[2]], board, build=False,
                              skip=("hclk", "baud", "auto_press", "fault_s")))
        finally:
            board.stop()
