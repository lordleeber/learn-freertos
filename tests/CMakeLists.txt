# 在 PC 上跑的測試，用系統的 gcc 編譯。
add_library(unity STATIC "${THIRD_PARTY}/unity/src/unity.c")
target_include_directories(unity SYSTEM PUBLIC "${THIRD_PARTY}/unity/src")

add_executable(test_proto unit/test_proto.c "${CMAKE_SOURCE_DIR}/app/proto.c")
target_include_directories(test_proto PRIVATE "${CMAKE_SOURCE_DIR}/app")
target_compile_options(test_proto PRIVATE ${WARNINGS} -fsanitize=address,undefined)
target_link_options(test_proto PRIVATE -fsanitize=address,undefined)
target_link_libraries(test_proto PRIVATE unity)
add_test(NAME unit_proto COMMAND test_proto)

find_package(Python3 REQUIRED COMPONENTS Interpreter)
add_test(NAME py_check_log
    COMMAND Python3::Interpreter -m unittest discover -s "${CMAKE_CURRENT_SOURCE_DIR}/py")

# 這幾項要先編好 qemu 韌體，scripts/test_all.sh 會照順序做
foreach(name link_limit lifecycle repeatable)
    add_test(NAME sh_${name} COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/sh/test_${name}.sh")
    set_tests_properties(sh_${name} PROPERTIES TIMEOUT 120)
endforeach()
