#!/usr/bin/env python3
"""產生 QEMU 開機要的兩個檔案。官方的 idf.py qemu 也是這樣做，只是它不能搭配我們的收發與判定。

用法：esp32c3_flash_image.py <編譯目錄> <輸出>          把各部分照 flash_args 的位址放進 4 MB 的 flash
      esp32c3_flash_image.py --efuse <ESP-IDF 目錄> <輸出>  晶片出廠時燒好的資料（版本、MAC），取自 ESP-IDF
"""
import re
import sys
from pathlib import Path

FLASH_SIZE = 4 << 20


def flash(build):
    image = bytearray(b"\xff" * FLASH_SIZE)  # 沒寫過的 flash 全是 1
    # 第一行是燒錄的選項，之後每行是「位址 檔名」
    for entry in (build / "flash_args").read_text().splitlines()[1:]:
        address, name = entry.split()
        data = (build / name).read_bytes()
        image[int(address, 16):int(address, 16) + len(data)] = data
    if len(image) != FLASH_SIZE:
        sys.exit("esp32c3_flash_image: 韌體超過 4 MB")
    return image


def efuse(idf):
    text = (idf / "tools/idf_py_actions/qemu_ext.py").read_text()
    target = text[text.index("'esp32c3': QemuTarget("):]
    literal = target[target.index("unhexlify("):target.index("),\n")]
    return bytes.fromhex("".join(re.findall(r"'([0-9a-f]+)'", literal)))


def main():
    args = sys.argv[1:]
    if len(args) == 2:
        data = flash(Path(args[0]))
    elif len(args) == 3 and args[0] == "--efuse":
        data = efuse(Path(args[1]))
    else:
        sys.exit(__doc__)
    Path(args[-1]).write_bytes(data)


if __name__ == "__main__":
    main()
