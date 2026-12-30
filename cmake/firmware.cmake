set(BOARD "" CACHE STRING "qemu 或 blackpill")
set_property(CACHE BOARD PROPERTY STRINGS qemu blackpill)
if(NOT BOARD MATCHES "^(qemu|blackpill)$")
    message(FATAL_ERROR "BOARD 要是 qemu 或 blackpill，目前是「${BOARD}」")
endif()
# 給 tests/sh/test_link_limit.sh 用：多連結一個檔案，把記憶體撐爆
set(EXTRA_SOURCE "" CACHE FILEPATH "額外連結的原始檔（測試用）")

set(CPU_FLAGS -mcpu=cortex-m4 -mthumb -mfloat-abi=hard -mfpu=fpv4-sp-d16)
set(LINKER_SCRIPT "${CMAKE_SOURCE_DIR}/board/stm32f411ce.ld")
set(STARTUP "${THIRD_PARTY}/cmsis-device-f4/Source/Templates/gcc/startup_stm32f411xe.s")

add_executable(firmware
    app/superloop.c
    app/proto.c
    board/common/board.c
    board/common/system.c
    board/${BOARD}/port.c
    ${STARTUP}
    ${EXTRA_SOURCE}
)
set_target_properties(firmware PROPERTIES SUFFIX .elf LINK_DEPENDS "${LINKER_SCRIPT}")
target_include_directories(firmware PRIVATE app board)
target_include_directories(firmware SYSTEM PRIVATE
    "${THIRD_PARTY}/cmsis-device-f4/Include"
    "${THIRD_PARTY}/cmsis-core/Include"
)
target_compile_definitions(firmware PRIVATE STM32F411xE)
target_compile_options(firmware PRIVATE
    ${CPU_FLAGS} -g3 -O2 -ffunction-sections -fdata-sections
    "$<$<COMPILE_LANGUAGE:C>:${WARNINGS}>"
)
target_link_options(firmware PRIVATE
    ${CPU_FLAGS} -nostartfiles --specs=nano.specs
    "-T${LINKER_SCRIPT}"
    -Wl,--gc-sections -Wl,--fatal-warnings -Wl,--print-memory-usage
    "-Wl,-Map=$<TARGET_FILE_DIR:firmware>/firmware.map"
)
add_custom_command(TARGET firmware POST_BUILD
    COMMAND ${CMAKE_OBJCOPY} -O binary $<TARGET_FILE:firmware> $<TARGET_FILE_DIR:firmware>/firmware.bin
    BYPRODUCTS firmware.bin
)
