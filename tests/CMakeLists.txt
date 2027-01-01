# 在 PC 上跑的測試，用系統的 gcc 編譯。
add_library(unity STATIC "${THIRD_PARTY}/unity/src/unity.c")
target_include_directories(unity SYSTEM PUBLIC "${THIRD_PARTY}/unity/src")

# add_unit_test(<名稱> <app/ 裡要測的檔案...>)：原始檔是 unit/test_<名稱>.c
function(add_unit_test name)
    list(TRANSFORM ARGN PREPEND "${CMAKE_SOURCE_DIR}/")
    add_executable(test_${name} unit/test_${name}.c ${ARGN})
    target_include_directories(test_${name} PRIVATE "${CMAKE_SOURCE_DIR}/app" "${CMAKE_SOURCE_DIR}/board")
    target_compile_options(test_${name} PRIVATE ${WARNINGS} -fsanitize=address,undefined)
    target_link_options(test_${name} PRIVATE -fsanitize=address,undefined)
    target_link_libraries(test_${name} PRIVATE unity)
    add_test(NAME unit_${name} COMMAND test_${name})
endfunction()

add_unit_test(proto app/proto.c)
add_unit_test(debounce app/debounce.c)
add_unit_test(event app/event.c app/proto.c)
add_unit_test(ring app/ring.c)
add_unit_test(cmdline app/cmdline.c)

find_package(Python3 REQUIRED COMPONENTS Interpreter)
add_test(NAME py_check_log
    COMMAND Python3::Interpreter -m unittest discover -s "${CMAKE_CURRENT_SOURCE_DIR}/py")

# 教學頁：docs/*.html 要和模板一致（節錄因此和程式逐字相同），連結與圖的結構也要對
add_test(NAME book_in_sync COMMAND "${CMAKE_SOURCE_DIR}/scripts/build_book.py" --check)
add_test(NAME book_structure
    COMMAND Python3::Interpreter "${CMAKE_SOURCE_DIR}/scripts/check_book.py" "${CMAKE_SOURCE_DIR}/docs")

# 這幾項要先編好 qemu 韌體，heartbeat 還要 blackpill 的（列大小用），scripts/test_all.sh 會照順序做
foreach(name link_limit lifecycle repeatable heartbeat inversion uart_blocking button_notify rtos_asserts fpu_context tick_rate emit_race led_tasks button commands faults us_wrap)
    add_test(NAME sh_${name} COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/sh/test_${name}.sh")
    set_tests_properties(sh_${name} PROPERTIES TIMEOUT 180)
endforeach()
# 這幾項自己就會同時跑好幾個模擬，不要再和別人疊在一起，否則會慢到逾時
set_tests_properties(sh_led_tasks sh_button sh_button_notify sh_commands sh_faults sh_inversion PROPERTIES PROCESSORS 3)
set_tests_properties(sh_uart_blocking PROPERTIES PROCESSORS 2)
# 另外要 ESP-IDF，沒有安裝就略過
add_test(NAME sh_esp32c3 COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/sh/test_esp32c3.sh")
set_tests_properties(sh_esp32c3 PROPERTIES TIMEOUT 180 PROCESSORS 3 SKIP_RETURN_CODE 77)
# 上板用的腳本：一個對著假的板子和假的人，一個對著樂鑫的 QEMU（真的用 esptool 燒錄）
add_test(NAME py_hil_fake
    COMMAND Python3::Interpreter -m unittest discover -s "${CMAKE_CURRENT_SOURCE_DIR}/hil")
add_test(NAME sh_hil_qemu COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/sh/test_hil_qemu.sh")
set_tests_properties(sh_hil_qemu PROPERTIES TIMEOUT 180 SKIP_RETURN_CODE 77)
