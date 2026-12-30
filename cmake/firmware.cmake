set(BOARD "" CACHE STRING "qemu 或 blackpill")
set_property(CACHE BOARD PROPERTY STRINGS qemu blackpill)
if(NOT BOARD MATCHES "^(qemu|blackpill)$")
    message(FATAL_ERROR "BOARD 要是 qemu 或 blackpill，目前是「${BOARD}」")
endif()
# 這三個只給 tests/sh/ 用，拿來編出故意做錯的韌體
set(EXTRA_SOURCE "" CACHE FILEPATH "額外連結的原始檔")
set(EXTRA_DEFINES "" CACHE STRING "額外的巨集定義")
set(RTOS_CONFIG_DIR "${CMAKE_SOURCE_DIR}/config" CACHE PATH "FreeRTOSConfig.h 所在的目錄")

set(CPU_FLAGS -mcpu=cortex-m4 -mthumb -mfloat-abi=hard -mfpu=fpv4-sp-d16)
set(CODEGEN_FLAGS ${CPU_FLAGS} -g3 -O2 -ffunction-sections -fdata-sections)
set(LINKER_SCRIPT "${CMAKE_SOURCE_DIR}/board/stm32f411ce.ld")
set(STARTUP "${THIRD_PARTY}/cmsis-device-f4/Source/Templates/gcc/startup_stm32f411xe.s")

# ---- FreeRTOS 核心：用它自帶的 CMakeLists，我們只負責給設定 ----
# 核心規定要有這個 target，用來找 FreeRTOSConfig.h 與它引用的標頭
add_library(freertos_config INTERFACE)
target_include_directories(freertos_config INTERFACE "${RTOS_CONFIG_DIR}" app board)
target_compile_options(freertos_config INTERFACE ${CODEGEN_FLAGS})
set(FREERTOS_PORT GCC_ARM_CM4F CACHE STRING "")
set(FREERTOS_HEAP 4 CACHE STRING "")
add_subdirectory("${THIRD_PARTY}/freertos-kernel" freertos-kernel EXCLUDE_FROM_ALL)
# 核心的標頭當成系統標頭，我們的嚴格警告才不會管到它
set(KERNEL_INCLUDES "${THIRD_PARTY}/freertos-kernel/include"
                    "${THIRD_PARTY}/freertos-kernel/portable/GCC/ARM_CM4F")

# ---- 韌體 ----
function(add_firmware name)
    add_executable(${name}
        ${ARGN}
        app/event.c
        app/proto.c
        board/common/board.c
        board/common/system.c
        board/${BOARD}/port.c
        ${STARTUP}
        ${EXTRA_SOURCE}
    )
    set_target_properties(${name} PROPERTIES SUFFIX .elf LINK_DEPENDS "${LINKER_SCRIPT}")
    target_include_directories(${name} PRIVATE app board board/common)
    target_include_directories(${name} SYSTEM PRIVATE
        "${THIRD_PARTY}/cmsis-device-f4/Include"
        "${THIRD_PARTY}/cmsis-core/Include"
    )
    target_compile_definitions(${name} PRIVATE STM32F411xE ${EXTRA_DEFINES})
    target_compile_options(${name} PRIVATE ${CODEGEN_FLAGS} "$<$<COMPILE_LANGUAGE:C>:${WARNINGS}>")
    target_link_options(${name} PRIVATE
        ${CPU_FLAGS} -nostartfiles --specs=nano.specs
        "-T${LINKER_SCRIPT}"
        -Wl,--gc-sections -Wl,--fatal-warnings -Wl,--print-memory-usage
        "-Wl,-Map=$<TARGET_FILE_DIR:${name}>/${name}.map"
    )
    add_custom_command(TARGET ${name} POST_BUILD
        COMMAND ${CMAKE_OBJCOPY} -O binary $<TARGET_FILE:${name}> $<TARGET_FILE_DIR:${name}>/${name}.bin
        BYPRODUCTS ${name}.bin
    )
endfunction()

function(add_rtos_firmware name)
    add_firmware(${name} ${ARGN} app/fault.c app/idle_hook.c app/event_out_task.c app/ring.c board/common/stack_guard.c board/common/time_freertos.c)
    # 區域變數不能超過 stack 護欄的大小（board/stack_guard.h），否則一個函式就能整個跨過護欄
    target_compile_options(${name} PRIVATE "$<$<COMPILE_LANGUAGE:C>:-Wframe-larger-than=128;-Wvla;-Walloca>")
    target_include_directories(${name} SYSTEM PRIVATE ${KERNEL_INCLUDES})
    target_link_libraries(${name} PRIVATE freertos_kernel)
endfunction()

# 裸機對照組，不含 FreeRTOS。Step 2 的實機基線也用它，所以要一直編得過
add_firmware(superloop app/superloop.c app/event_out_direct.c board/common/time_systick.c)
# 主角：後面的 step 都加在這個韌體上
add_rtos_firmware(rtos app/rtos_main.c app/heartbeat.c app/blink.c app/button.c app/link.c app/debounce.c app/work.c
                  app/status.c app/fault_trigger.c app/command.c app/cmdline.c)
# 優先權反轉的實驗，和主角分開，才不會被別的 task 干擾。板子上也要跑，所以不放在 tests/
add_rtos_firmware(inversion app/inversion.c)
# 以下只給測試用
add_rtos_firmware(fpu_test tests/fw/fpu_test.c)
add_rtos_firmware(emit_race tests/fw/emit_race.c)
target_compile_definitions(emit_race PRIVATE PRIO_LOG=2)
add_rtos_firmware(emit_race_nolock tests/fw/emit_race.c)
target_compile_definitions(emit_race_nolock PRIVATE PRIO_LOG=2 EVENT_LOCK=0) # 對照組：沒有保護
# 連續送好幾筆：兩個韌體只差 app/link.c 用哪一種做法
list(FILTER EXTRA_DEFINES EXCLUDE REGEX "^BUTTON_NOTIFY=") # 做法由下面各自決定
add_rtos_firmware(burst_queue tests/fw/burst.c app/link.c)
add_rtos_firmware(burst_notify tests/fw/burst.c app/link.c)
target_compile_definitions(burst_notify PRIVATE BUTTON_NOTIFY=1)
