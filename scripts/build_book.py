#!/usr/bin/env python3
"""由 docs/_src/ 的模板產生 docs/*.html。

用法：scripts/build_book.py          重建
      scripts/build_book.py --check  只核對 docs/*.html 和模板產生的結果一樣

模板第一行是 <!-- rev: WORK --> 或 <!-- rev: <commit> -->，決定節錄讀哪一版的程式：
WORK 讀工作目錄（PR 進行中），commit 讀 git 裡那一版（合併後，章就停在當時）。

模板裡的佔位：
  @@CSS@@                           全書共用的樣式
  @@REV@@                           讀者要切到的版本：commit，PR 期間是 branch 名稱
  @@CODE 路徑 | 頭 | 尾 | 說明@@    節錄：從含「頭」的那一行，到之後第一個含「尾」的那一行
                                    （尾可以省略，代表只取一行；尾只寫 } 代表函式結尾）。
                                    頭在檔案裡必須只出現一次
  @@CODE 路徑 | 頭 | 尾 | 說明 | 強調1 ; 強調2@@   含這些文字的行加底色
  @@AT 路徑 | 內容@@                換成「檔名:行號」，內容必須只出現在一行
  @@LN 路徑 | 內容@@                只換成行號數字，給 SVG 圖用（圖裡不能有 HTML 標籤）
  @@CMD 名稱@@                      _src/out/<章>/ 裡錄下的指令
  @@OUT 名稱 | 1 2 5@@              錄下的輸出，在第 1、2、5 行的行尾依序加上 ①②③
  @@OUT 名稱 | 甲 ; 乙@@            同上，但用內容找行。順序每次不同的輸出（例如編譯訊息）要用這種

結束碼：0 正常；1 --check 發現不一致；2 模板或環境有問題。
"""
import argparse
import html
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "_src"
TOKEN_RE = re.compile(r"@@(CSS|REV|CODE|AT|LN|CMD|OUT)\b\s*(.*?)@@", re.S)

C_RE = re.compile(
    r"(?P<cmt>/\*.*?\*/|//[^\n]*)|(?P<str>\"(?:\\.|[^\"\\\n])*\")|(?P<pre>^[ \t]*#[ \t]*\w+)"
    r"|(?P<num>\b(?:0x[0-9a-fA-F]+|\d+)[uUlL]*\b)"
    r"|(?P<kw>\b(?:static|const|volatile|struct|void|return|for|if|else|while|do|sizeof|char|int|bool|_Noreturn|_Static_assert)\b)"
    r"|(?P<type>\b\w+_t\b)", re.S | re.M)
SCRIPT_RE = re.compile(r"(?P<cmt>(?:^|(?<=\s))#[^\n]*)|(?P<str>\"[^\"\n]*\")", re.M)


class BookError(Exception):
    pass


def read_source(rev, path):
    if rev == "WORK":
        return (ROOT / path).read_text(encoding="utf-8")
    r = subprocess.run(["git", "-C", ROOT, "show", f"{rev}:{path}"], capture_output=True)
    if r.returncode:
        raise BookError(f"git 裡找不到 {rev}:{path}（只 clone 了部分歷史時也會這樣）")
    return r.stdout.decode("utf-8")


def find_line(lines, text, where, start=0, unique=True):
    hits = [i for i in range(start, len(lines)) if text in lines[i]]
    if not hits or (unique and len(hits) > 1):
        raise BookError(f"{where}：「{text}」出現 {len(hits)} 次，應該剛好 1 次")
    return hits[0]


def colour(code, path):
    """上色後逐行切開。跨行的註解在每一行都補上標籤，行才能各自包起來。"""
    rx = C_RE if path.endswith((".c", ".h")) else SCRIPT_RE
    out, pos = [], 0
    for m in rx.finditer(code):
        out.append(html.escape(code[pos:m.start()], quote=False))
        cls = m.lastgroup
        out.append("\n".join(f'<i class="{cls}">{html.escape(part, quote=False)}</i>' if part else ""
                             for part in m[0].split("\n")))
        pos = m.end()
    out.append(html.escape(code[pos:], quote=False))
    return "".join(out).split("\n")


def code_block(rev, spec):
    parts = [p.strip() for p in spec.split("|")]
    path, head, tail, note = parts[:4]
    marks = [m.strip() for m in parts[4].split(";")] if len(parts) > 4 else []
    lines = read_source(rev, path).split("\n")
    a = find_line(lines, head, path)
    if tail == "}":  # 函式結尾：整行只有一個右大括號
        b = next((i for i in range(a, len(lines)) if lines[i] == "}"), None)
        if b is None:
            raise BookError(f"{path}：從「{head}」往後找不到單獨一行的 }}")
    else:
        b = find_line(lines, tail, path, a, unique=False) if tail else a
    picked = lines[a:b + 1]
    for m in marks:
        if not any(m in ln for ln in picked):
            raise BookError(f"{path}：要強調的「{m}」不在節錄裡")
    rows = []
    for i, (raw, shown) in enumerate(zip(picked, colour("\n".join(picked), path))):
        hl = " hl" if any(m in raw for m in marks) else ""
        rows.append(f'<span class="ln{hl}" data-n="{a + 1 + i}">{shown}</span>')
    where = f"{path}:{a + 1}" + (f"–{b + 1}" if b > a else "")
    return (f'<figure class="code" data-rev="{rev}"><p class="cap"><b>{where}</b> {note}</p>'
            f'<pre>{"".join(rows)}</pre></figure>')


def recorded(chapter, kind, spec):
    name, _, marks = (p.strip() for p in spec.partition("|"))
    path = SRC / "out" / chapter / f"{name}.{'cmd' if kind == 'CMD' else 'txt'}"
    if not path.is_file():
        raise BookError(f"沒有錄過 {path.relative_to(ROOT)}，先跑 docs/_src/{chapter}_record.sh")
    text = html.escape(path.read_text(encoding="utf-8").rstrip("\n"), quote=False)
    if kind == "CMD":
        return f'<div class="cmd"><p>在 repo 根目錄執行</p><pre>{text}</pre></div>'
    lines = text.split("\n")
    if marks and not re.fullmatch(r"[\d\s]+", marks):
        where = [find_line(lines, m.strip(), name) + 1 for m in marks.split(";")]
    else:
        where = [int(n) for n in marks.split()]
    for i, n in enumerate(where):
        if not 1 <= n <= len(lines):
            raise BookError(f"{name} 只有 {len(lines)} 行，不能在第 {n} 行加編號")
        lines[n - 1] += f' <b class="mk">{chr(0x2460 + i)}</b>'
    return f'<div class="out"><p>實際輸出</p><pre>{chr(10).join(lines)}</pre></div>'


def build(template):
    text = template.read_text(encoding="utf-8")
    m = re.match(r"<!-- rev: (WORK|[0-9a-f]{40}) -->\n", text)
    if not m:
        raise BookError(f"{template.name}：第一行要是 <!-- rev: WORK --> 或完整的 commit hash")
    rev, chapter = m[1], template.stem

    def expand(t):
        kind, spec = t[1], t[2].strip()
        if kind == "CSS":
            return (SRC / "book.css").read_text(encoding="utf-8").rstrip("\n")
        if kind == "REV":
            return rev if rev != "WORK" else re.sub(r"step0*", "step-", chapter)
        if kind == "CODE":
            return code_block(rev, spec)
        if kind in ("AT", "LN"):
            path, needle = (p.strip() for p in spec.split("|", 1))
            n = find_line(read_source(rev, path).split("\n"), needle, path) + 1
            return str(n) if kind == "LN" else f'<code class="at">{path}:{n}</code>'
        return recorded(chapter, kind, spec)

    try:
        return TOKEN_RE.sub(expand, text[m.end():])
    except (BookError, OSError) as e:
        raise BookError(f"{template.name}：{e}") from e


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    templates = sorted(SRC.glob("*.html"))
    if not templates:
        raise BookError(f"{SRC} 裡沒有模板")
    stale = []
    for t in templates:
        out, page = ROOT / "docs" / t.name, build(t)
        if not a.check:
            out.write_text(page, encoding="utf-8")
        elif not out.is_file() or out.read_text(encoding="utf-8") != page:
            stale.append(t.name)
    if stale:
        print(f"和模板不一致，請重跑 scripts/build_book.py：{'、'.join(stale)}")
        return 1
    print(f"{'一致' if a.check else '已重建'}：{'、'.join(t.name for t in templates)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BookError as e:
        print(f"build_book: {e}", file=sys.stderr)
        sys.exit(2)
