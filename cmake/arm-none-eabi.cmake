# 使用 scripts/setup.sh 裝在 .tools/ 的編譯器，不找系統的。
set(CMAKE_SYSTEM_NAME Generic)
set(CMAKE_SYSTEM_PROCESSOR arm)

set(ARM_GCC_BIN "${CMAKE_CURRENT_LIST_DIR}/../.tools/arm-none-eabi-gcc/bin")
if(NOT EXISTS "${ARM_GCC_BIN}/arm-none-eabi-gcc")
    message(FATAL_ERROR "找不到 ARM GCC，請先執行 scripts/setup.sh")
endif()

set(CMAKE_C_COMPILER "${ARM_GCC_BIN}/arm-none-eabi-gcc")
set(CMAKE_ASM_COMPILER "${ARM_GCC_BIN}/arm-none-eabi-gcc")
set(CMAKE_OBJCOPY "${ARM_GCC_BIN}/arm-none-eabi-objcopy" CACHE FILEPATH "")

# CMake 檢查編譯器時不要嘗試連結成執行檔，那時還沒有連結腳本
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)

set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
