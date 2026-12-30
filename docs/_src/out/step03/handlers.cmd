NM=.tools/arm-none-eabi-gcc/bin/arm-none-eabi-nm
for fw in superloop rtos; do
    echo "$fw"
    $NM build/qemu/$fw.elf | grep -E ' (SVC|PendSV|SysTick|Default)_Handler'
done
