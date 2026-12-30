#!/usr/bin/env python3
"""在指定的模擬時間，從 QEMU 外部改變 PA0 的準位，讓韌體收到真正的 EXTI 中斷。

QEMU 的 -qtest 介面可以改變腳位，但命令什麼時候送到，看的是真實時間；模擬時間卻可能一瞬間跳過好幾秒。
要準、又要每次結果相同，就得先讓模擬器停在那個時刻，改好準位，再讓它繼續：

  1. 用 qtest 設定模擬晶片的 TIM4，到了指定的微秒就發出中斷。韌體沒有用到 TIM4。
  2. 用 GDB 介面在 TIM4 的 handler 下中斷點。CPU 一進去，整個模擬器連同時間一起停住。
  3. 趁停住時用 qtest 改 PA0 的準位，並設定下一個時刻。
  4. 把 PC 移到一條 bx lr，等於讓 TIM4 的 handler 立刻返回，再繼續執行。

韌體完全不知道這件事，也不必為測試改程式。唯一的副作用：如果當時 CPU 正在睡，QEMU 恢復執行時會直接
跳到下一次 SysTick，所以處理按鍵的 task 可能晚 1 ms 才輪到。每次都一樣，不影響重現。

--edges 是 JSON：[[微秒, 準位], ...]，照時間排好。微秒從開機起算。
結束碼：0 全部送完，或模擬器先結束；1 出錯。
"""
import argparse
import json
import re
import socket
import struct
import sys
import time
from pathlib import Path

FLASH = 0x08000000
TIM4 = 0x40000800
CR1, DIER, SR, CNT, PSC, ARR = (TIM4 + o for o in (0x00, 0x0C, 0x10, 0x24, 0x28, 0x2C))
TIM4_IRQ = 30
NVIC_ISER0 = 0xE000E100
REG_PC, REG_XPSR = 15, 25
# QEMU 9.2.4 的 stm32f405_soc 沒有設定計時器頻率，用的是模型的預設值 1 GHz
TIMER_HZ = 1_000_000_000
PA0 = "/machine/soc/syscfg unnamed-gpio-in 0"


def connect(path, seconds=10):
    end = time.monotonic() + seconds
    while True:
        try:
            s = socket.socket(socket.AF_UNIX)
            s.connect(path)
            return s
        except OSError:
            if time.monotonic() > end:
                raise
            time.sleep(0.01)


class Qtest:
    """一行一個命令，一行一個回應。"""

    def __init__(self, path):
        self.f = connect(path).makefile("rwb", buffering=0)

    def __call__(self, command):
        self.f.write(command.encode() + b"\n")
        reply = self.f.readline().decode().strip()
        if not reply.startswith("OK"):
            raise RuntimeError(f"qtest 不接受「{command}」：{reply}") if reply else EOFError()
        return reply[2:].strip()

    def writel(self, address, value):
        self(f"writel {address:#x} {value:#x}")


class Gdb:
    """GDB 遠端協定只用到幾個命令：Z0 下中斷點、c 繼續、p／P 讀寫暫存器、D 放手。"""

    def __init__(self, path):
        self.s, self.buf = connect(path), b""
        self("QStartNoAckMode")

    def __call__(self, command):
        data = command.encode()
        self.s.sendall(b"$%s#%02x" % (data, sum(data) & 0xFF))
        while True:
            m = re.search(rb"\$([^#]*)#..", self.buf)
            if m:
                self.buf = self.buf[m.end():]
                return m[1].decode()
            chunk = self.s.recv(4096)
            if not chunk:
                raise EOFError
            self.buf += chunk

    def expect_ok(self, command):
        reply = self(command)
        if reply != "OK":
            raise RuntimeError(f"GDB 介面不接受「{command}」：{reply!r}")


def inject(edges, firmware, qtest, gdb):
    image = firmware.read_bytes()
    handler = struct.unpack_from("<I", image, 4 * (16 + TIM4_IRQ))[0] & ~1  # 向量表裡 TIM4 那一格
    returns = next(i for i in range(0, len(image) - 1, 2) if image[i:i + 2] == b"\x70\x47")  # bx lr

    qtest(f"set_irq_in {PA0} 1")  # 沒有按的時候，上拉電阻讓 PA0 是高電位
    if not edges:
        gdb("D")
        return
    gdb.expect_ok(f"Z0,{handler:x},2")
    qtest.writel(PSC, TIMER_HZ // 1_000_000 - 1)
    qtest.writel(CNT, 0)

    def wake_at(us):
        # 這個模型和真的晶片不同：CNT 一直往上數，不會在 ARR 歸零，所以讀到的就是開機後的微秒數；
        # 寫 ARR 則是「從現在起再過這麼多」。每次都從絕對時間換算，誤差才不會累積
        now = int(qtest(f"readl {CNT:#x}"), 16)
        qtest.writel(ARR, max(1, us - now))

    wake_at(edges[0][0])
    qtest.writel(DIER, 1)
    qtest.writel(CR1, 1)
    qtest.writel(NVIC_ISER0 + 4 * (TIM4_IRQ // 32), 1 << (TIM4_IRQ % 32))

    for i, (_, level) in enumerate(edges):
        gdb("c")
        exception = struct.unpack("<I", bytes.fromhex(gdb(f"p{REG_XPSR:x}")))[0] & 0x1FF
        if exception != 16 + TIM4_IRQ:
            raise RuntimeError(f"韌體自己掉進沒有人處理的中斷（例外編號 {exception}）")
        qtest(f"set_irq_in {PA0} {level}")
        qtest.writel(SR, 0)
        if i + 1 < len(edges):
            wake_at(edges[i + 1][0])
        else:
            qtest.writel(CR1, 0)
        gdb.expect_ok(f"P{REG_PC:x}={struct.pack('<I', FLASH + returns).hex()}")
    gdb.expect_ok(f"z0,{handler:x},2")
    gdb("D")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--edges", type=Path, required=True)
    ap.add_argument("--firmware", type=Path, required=True, help="正在跑的 .bin")
    ap.add_argument("--qtest", required=True, help="QEMU -qtest 的 socket")
    ap.add_argument("--gdb", required=True, help="QEMU -gdb 的 socket，QEMU 要用 -S 啟動")
    a = ap.parse_args()
    try:
        inject(json.loads(a.edges.read_text()), a.firmware, Qtest(a.qtest), Gdb(a.gdb))
    except (EOFError, ConnectionError, BrokenPipeError):
        return 0  # 收夠了 UART，模擬器被關掉
    except (RuntimeError, OSError) as e:
        print(f"inject: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
