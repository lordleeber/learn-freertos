set(ROOT "${CMAKE_CURRENT_LIST_DIR}/../..")

if(FIRMWARE STREQUAL "rtos" OR FIRMWARE STREQUAL "slow")
    # 和 cmake/firmware.cmake 的 rtos 相同，只少了 fault.c 與 idle_hook.c，因為那兩件事 ESP-IDF 自己會做
    set(SOURCES app/rtos_main.c app/heartbeat.c app/blink.c app/button.c app/link.c app/debounce.c app/work.c
                app/status.c app/fault_trigger.c app/command.c app/cmdline.c)
elseif(FIRMWARE STREQUAL "burst")
    set(SOURCES tests/fw/burst.c app/link.c)
elseif(FIRMWARE STREQUAL "trouble")
    set(SOURCES tests/fw/trouble.c app/heartbeat.c)
elseif(NOT CMAKE_BUILD_EARLY_EXPANSION) # ESP-IDF 會先空跑一次這個檔案來找相依元件，那時還沒有 FIRMWARE
    message(FATAL_ERROR "FIRMWARE 要是 rtos、slow、burst 或 trouble，目前是「${FIRMWARE}」")
endif()
list(APPEND SOURCES app/event.c app/proto.c app/event_out_task.c app/ring.c
                    board/esp32c3/board.c board/esp32c3/app_main.c)
list(TRANSFORM SOURCES PREPEND "${ROOT}/")

idf_component_register(
    SRCS ${SOURCES}
    PRIV_INCLUDE_DIRS "${ROOT}/board/esp32c3" "${ROOT}/board/esp32c3/compat" "${ROOT}/app" "${ROOT}/board"
    PRIV_REQUIRES esp_driver_gpio esp_driver_rmt esp_driver_uart esp_hal_gpio esp_hal_uart esp_timer riscv
)
# app/ 在 STM32 那邊已經用更嚴格的警告編過。這裡少了 -Wconversion，因為 ESP-IDF 自己的標頭過不了
target_compile_options(${COMPONENT_LIB} PRIVATE -Wall -Wextra -Werror -Wshadow -Wframe-larger-than=128 -Wvla -Walloca)
if(FIRMWARE STREQUAL "slow") # 同 rtos，但 UART 送字和 115200 一樣慢
    target_compile_definitions(${COMPONENT_LIB} PRIVATE UART_CHAR_US=87)
endif()
