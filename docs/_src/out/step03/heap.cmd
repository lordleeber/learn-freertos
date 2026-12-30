NM=.tools/arm-none-eabi-gcc/bin/arm-none-eabi-nm
FREE=0x$($NM build/qemu/rtos.elf | awk '/xFreeBytesRemaining/ {print $1}')
(sleep 1; echo "xp /1wd $FREE"; echo quit) |
    .tools/qemu-arm/bin/qemu-system-arm -M olimex-stm32-h405 \
        -kernel build/qemu/rtos.bin -icount shift=3,align=off,sleep=off \
        -display none -serial null -monitor stdio | grep '^0000'
