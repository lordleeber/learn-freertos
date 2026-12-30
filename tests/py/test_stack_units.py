"""stack 大小一律用 STACK_BYTES() 以 byte 填寫。

這個 port 的 xTaskCreate() 收的是 word（4 bytes），ESP-IDF 收的是 byte。
直接寫數字，搬過去時 stack 會少掉四分之三，而且編譯不會有任何警告。
"""
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GCC = ROOT / ".tools/arm-none-eabi-gcc/bin/arm-none-eabi-gcc"
CREATE_RE = re.compile(r"\bxTask(?:Create\w*|GenericCreate)\s*\(")


def code_only(text):
    """註解與字串換成空白，長度與換行不變，行號才對得上。"""
    blank = lambda m: re.sub(r"[^\n]", " ", m[0])  # noqa: E731
    return re.sub(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"', blank, text, flags=re.S)


def call_args(text, start):
    """從左括號後面開始，切出這次呼叫的每個參數。"""
    args, depth, cur = [], 1, start
    for i in range(start, len(text)):
        depth += {"(": 1, "[": 1, "{": 1, ")": -1, "]": -1, "}": -1}.get(text[i], 0)
        if depth == 0 or (depth == 1 and text[i] == ","):
            args.append(text[cur:i].strip())
            cur = i + 1
        if depth == 0:
            break
    return args


def violations(text):
    code = code_only(text)
    return [(code.count("\n", 0, m.start()) + 1, args[2] if len(args) > 2 else "?")
            for m in CREATE_RE.finditer(code)
            for args in [call_args(code, m.end())]
            if len(args) < 3 or not re.fullmatch(r"STACK_BYTES\(.*\)", args[2], re.S)]


class Lint(unittest.TestCase):
    def test_lint_catches_plain_numbers(self):
        bad = 'x();\nxTaskCreate(f, "a,b", 128, NULL, 1, NULL);\n'
        self.assertEqual(violations(bad), [(2, "128")])
        self.assertTrue(violations("xTaskCreateStatic(f, n, configMINIMAL_STACK_SIZE, 0, 1, s, t);"))
        self.assertTrue(violations("xTaskCreate(f, n, 4 * STACK_BYTES(512), 0, 1, 0);"))

    def test_lint_accepts_stack_bytes_and_ignores_comments(self):
        self.assertEqual(violations("/* xTaskCreate(f, n, 1) */ xTaskCreate(f, g(1, 2), STACK_BYTES(8 * 64), 0, 1, 0);"), [])

    def test_repo_uses_stack_bytes_everywhere(self):
        files = [p for d in ("app", "board", "tests/fw") for p in (ROOT / d).rglob("*.c")]
        calls = sum(len(CREATE_RE.findall(code_only(p.read_text()))) for p in files)
        self.assertGreater(calls, 0, "一個 xTaskCreate 都沒找到，代表這項檢查沒有在檢查東西")
        found = [(str(p.relative_to(ROOT)), *v) for p in files for v in violations(p.read_text())]
        self.assertEqual(found, [])


class Macro(unittest.TestCase):
    def compiles(self, expr):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "t.c"
            src.write_text("#include <stdint.h>\ntypedef uint32_t StackType_t;\n#define configSTACK_DEPTH_TYPE uint32_t\n"
                           f'#include "stack_bytes.h"\n_Static_assert({expr}, "value");\n')
            r = subprocess.run([GCC, "-std=c11", "-Wall", "-Wextra", "-Werror", "-fsyntax-only",
                                "-I", ROOT / "app", src], capture_output=True, text=True)
            return r.returncode == 0

    def test_converts_bytes_to_words(self):
        self.assertTrue(self.compiles("STACK_BYTES(1024) == 256"))

    def test_rejects_sizes_that_look_like_words_or_break_alignment(self):
        self.assertFalse(self.compiles("STACK_BYTES(128) == 32"))
        self.assertFalse(self.compiles("STACK_BYTES(1028) == 257"))


if __name__ == "__main__":
    unittest.main()
