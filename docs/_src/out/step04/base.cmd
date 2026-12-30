for board in qemu blackpill; do
    cmake --preset $board >/dev/null && cmake --build --preset $board
done
scripts/rtos_test.sh
