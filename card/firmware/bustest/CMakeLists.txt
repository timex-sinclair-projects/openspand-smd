cmake_minimum_required(VERSION 3.13)

set(PICO_BOARD openspand_card)
list(APPEND PICO_BOARD_HEADER_DIRS ${CMAKE_CURRENT_LIST_DIR}/../bringup/boards)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

include($ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake)
project(openspand_bustest C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

add_executable(openspand_bustest main.c server.c sniff.c dvi.c)
# pins.h, the bring-up firmware's hdmi_packet.h, and the ZX81 ROM as upstream carries it
target_include_directories(openspand_bustest PRIVATE
  ${CMAKE_CURRENT_LIST_DIR}/..
  ${CMAKE_CURRENT_LIST_DIR}/../bringup
  ${CMAKE_CURRENT_LIST_DIR}/../../../upstream/OpenSpand/OpenSpand_SW/src/rom)
set_source_files_properties(main.c server.c sniff.c dvi.c PROPERTIES COMPILE_OPTIONS "-Wall;-Wextra;-O3")
target_link_libraries(openspand_bustest
  pico_stdlib pico_multicore hardware_clocks hardware_dma hardware_irq hardware_pio
  hardware_pll hardware_resets hardware_watchdog)

# GPIO0 and 1 are Z80 D0 and D1 on this card: stdio must never go to a UART.
pico_enable_stdio_uart(openspand_bustest 0)
pico_enable_stdio_usb(openspand_bustest 1)
pico_set_program_name(openspand_bustest "OpenSpand Card v0.2 bus timing test")
pico_add_extra_outputs(openspand_bustest)

# The listening image: the same program built so that it can never drive a bus pin. It
# goes on a second card, beside the card that serves the Z80, and records the bus.
add_executable(openspand_bustest_listen main.c server.c sniff.c dvi.c)
target_compile_definitions(openspand_bustest_listen PRIVATE BT_PASSIVE=1)
target_include_directories(openspand_bustest_listen PRIVATE
  ${CMAKE_CURRENT_LIST_DIR}/..
  ${CMAKE_CURRENT_LIST_DIR}/../bringup
  ${CMAKE_CURRENT_LIST_DIR}/../../../upstream/OpenSpand/OpenSpand_SW/src/rom)
target_link_libraries(openspand_bustest_listen
  pico_stdlib pico_multicore hardware_clocks hardware_dma hardware_irq hardware_pio
  hardware_pll hardware_resets hardware_watchdog)
pico_enable_stdio_uart(openspand_bustest_listen 0)
pico_enable_stdio_usb(openspand_bustest_listen 1)
pico_set_program_name(openspand_bustest_listen "OpenSpand Card v0.2 bus listener")
pico_add_extra_outputs(openspand_bustest_listen)
