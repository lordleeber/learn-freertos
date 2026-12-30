cmake --build --preset qemu
cmake --preset blackpill >/dev/null && cmake --build --preset blackpill
scripts/rtos_test.sh
