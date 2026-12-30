timeout 3 .tools/qemu-arm/bin/qemu-system-arm -M olimex-stm32-h405 \
    -kernel build/qemu/rtos.bin -icount shift=3,align=off,sleep=off \
    -display none -monitor none -serial null \
    -d int -D /tmp/int.log 2>/dev/null
grep -o 'taking pending nonsecure exception 1[145]' /tmp/int.log | uniq -c | sed -n 1,7p
