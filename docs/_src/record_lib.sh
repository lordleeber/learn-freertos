# 給 stepNN_record.sh 用（從第 4 步起）。把章裡的指令照讀者的起點（全新 clone、只跑過 setup.sh）
# 實跑一次，錄下指令與輸出。
#   docs/_src/stepNN_record.sh [repo 目錄]    預設是這個 repo；合併後改給 merge commit 的 worktree
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
CHAPTER=$(basename "$0" _record.sh)
OUT=$HERE/out/$CHAPTER
cd "${1:-$HERE/../..}"
rm -rf build/qemu build/lab
mkdir -p "$OUT"

# run <名稱> [允許的結束碼]：指令從標準輸入讀進來，原樣存檔，再用乾淨的 bash 執行
run() {
    local code=0
    cat >"$OUT/$1.cmd"
    bash -o pipefail "$OUT/$1.cmd" >"$OUT/$1.txt" 2>&1 || code=$?
    [[ $code == "${2:-0}" ]] || { cat "$OUT/$1.txt"; echo "$1：結束碼 $code" >&2; exit 1; }
    [[ -s $OUT/$1.txt ]] || { echo "$1：沒有任何輸出" >&2; exit 1; }
    echo "錄好 $1"
}

# keep_from <名稱> <樣式>：只留下從符合樣式那一行開始的輸出，用來略過很長的編譯訊息
keep_from() {
    sed -n "/$2/,\$p" "$OUT/$1.txt" >"$OUT/$1.tmp" && mv "$OUT/$1.tmp" "$OUT/$1.txt"
}
