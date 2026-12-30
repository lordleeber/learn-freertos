cmake --preset host >/dev/null && cmake --build --preset host >/dev/null
build/host/tests/test_cmdline | grep -E '亂數|random'
