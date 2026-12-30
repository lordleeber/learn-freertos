cmake --preset blackpill >/dev/null && cmake --build --preset blackpill >/dev/null
scripts/rtos_test.sh | sed -n '/^狀態回報/,/^結果/p'
