# ESP32-C3 的韌體。ESP-IDF 要求自己管整個專案，所以和上一層的 CMakeLists.txt 分開，兩邊共用的是 app/。
# 不要直接執行，用 scripts/esp32c3_build.sh。
cmake_minimum_required(VERSION 3.22)

set(FIRMWARE rtos CACHE STRING "rtos，或只給測試用的 slow、burst、trouble")
set_property(CACHE FIRMWARE PROPERTY STRINGS rtos slow burst trouble)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
idf_build_set_property(MINIMAL_BUILD ON) # 只編用得到的元件
project(learn_freertos_esp32c3)
