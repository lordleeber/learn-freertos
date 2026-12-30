# 給其他腳本 source 用：ESP-IDF 與它的工具在哪裡。版本要和 scripts/setup_esp32c3.sh 裝的一致。
_tools=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)/.tools

export IDF_PATH=$_tools/esp-idf
export IDF_TOOLS_PATH=$_tools/espressif
export ESP_IDF_VERSION=6.1
export ESP_ROM_ELF_DIR=$IDF_TOOLS_PATH/tools/esp-rom-elfs/20260528/
export IDF_COMPONENT_MANAGER=0       # 我們沒有用到額外的元件，不必連到樂鑫的伺服器
export IDF_SKIP_CHECK_SUBMODULES=1   # 只下載了用得到的 submodule
export PATH=$IDF_TOOLS_PATH/tools/riscv32-esp-elf/esp-15.2.0_20251204/riscv32-esp-elf/bin:$PATH
ESP_QEMU=$IDF_TOOLS_PATH/tools/qemu-riscv32/esp_develop_9.2.2_20260417/qemu/bin/qemu-system-riscv32

ESP_READY=$IDF_TOOLS_PATH/.installed # 全部裝好才會有

# Python 套件：官方方法裝在 python_env/，--github 裝在 github-python/
ESP_PYTHON=$(command -v python3)
for _env in "$IDF_TOOLS_PATH"/python_env/idf6.1_py*_env/bin/python; do
    if [[ -x $_env ]]; then ESP_PYTHON=$_env; fi
done
if [[ -d $_tools/github-python ]]; then
    for _dir in "$_tools"/github-python/*/; do
        for _src in "$_dir" "$_dir/src"; do PYTHONPATH=${PYTHONPATH:+$PYTHONPATH:}$_src; done
    done
    export PYTHONPATH
    export LD_LIBRARY_PATH=$_tools/github-lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
fi
unset _tools _env _dir _src
