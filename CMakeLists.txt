cmake_minimum_required(VERSION 3.22)
project(learn_freertos LANGUAGES C ASM)

# GCC 15 預設是 C23，明寫才不會因為換編譯器而改變行為
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)

set(THIRD_PARTY "${CMAKE_SOURCE_DIR}/third_party")
set(WARNINGS -Wall -Wextra -Werror -Wshadow -Wconversion -Wundef -Wstrict-prototypes)

if(CMAKE_CROSSCOMPILING)
    include(cmake/firmware.cmake)
else()
    enable_testing()
    add_subdirectory(tests)
endif()
