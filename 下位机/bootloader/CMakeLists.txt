cmake_minimum_required(VERSION 3.22)
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)

if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE "MinSizeRel")
endif()

project(stm32mpu6050_bootloader)
enable_language(C ASM)

# 源文件
add_executable(stm32mpu6050_bootloader
    main.c
    startup_bl.s
)

# 链接脚本
target_link_options(stm32mpu6050_bootloader PRIVATE
    -Wl,-T${CMAKE_SOURCE_DIR}/STM32F103XX_FLASH_BL.ld
    -Wl,--gc-sections
)

# 编译选项
target_compile_options(stm32mpu6050_bootloader PRIVATE
    -mcpu=cortex-m3
    -mthumb
    -Os
    -ffunction-sections
    -fdata-sections
    -Wall
    -Wextra
)

target_link_options(stm32mpu6050_bootloader PRIVATE
    -mcpu=cortex-m3
    -mthumb
    -nostartfiles
)

# 输出 .bin 和 .hex
set_target_properties(stm32mpu6050_bootloader PROPERTIES
    ADDITIONAL_CLEAN_FILES
        "${CMAKE_PROJECT_NAME}.hex;${CMAKE_PROJECT_NAME}.bin"
)

add_custom_command(TARGET stm32mpu6050_bootloader POST_BUILD
    COMMAND ${CMAKE_OBJCOPY} -O ihex ${CMAKE_PROJECT_NAME}.elf
            ${CMAKE_PROJECT_NAME}.hex
    COMMAND ${CMAKE_OBJCOPY} -O binary ${CMAKE_PROJECT_NAME}.elf
            ${CMAKE_PROJECT_NAME}.bin
    WORKING_DIRECTORY ${CMAKE_BINARY_DIR}
    COMMENT "Generating .hex and .bin output files"
)
