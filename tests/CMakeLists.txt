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
add_unit_test(event app/event.c app/proto.c)

find_package(Python3 REQUIRED COMPONENTS Interpreter)
add_test(NAME py_check_log
    COMMAND Python3::Interpreter -m unittest discover -s "${CMAKE_CURRENT_SOURCE_DIR}/py")

# 這幾項要先編好 qemu 韌體，scripts/test_all.sh 會照順序做
foreach(name link_limit lifecycle repeatable heartbeat rtos_asserts fpu_context tick_rate)
    add_test(NAME sh_${name} COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/sh/test_${name}.sh")
    set_tests_properties(sh_${name} PROPERTIES TIMEOUT 180)
endforeach()
