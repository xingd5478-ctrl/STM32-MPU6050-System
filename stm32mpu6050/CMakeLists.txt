cmake_minimum_required(VERSION 3.22)

# 设置 C 标准
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS ON)

# 构建类型
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE "Debug")
endif()

# 项目名称
set(CMAKE_PROJECT_NAME stm32mpu6050)
project(${CMAKE_PROJECT_NAME})
message("Build type: " ${CMAKE_BUILD_TYPE})

# 启用 C 和 ASM 语言
enable_language(C ASM)

# 生成编译命令数据库（方便 clangd 等工具）
set(CMAKE_EXPORT_COMPILE_COMMANDS TRUE)

# =============================================
# 1. 添加用户自定义的源文件（关键！）
# =============================================
add_executable(${CMAKE_PROJECT_NAME}
        Core/Src/main.c
        Core/Src/stm32f1xx_it.c
        Core/Src/stm32f1xx_hal_msp.c
        Core/Src/sysmem.c
        Core/Src/syscalls.c
        Core/Src/bsp_mpu6050.c
        Core/Src/sensor_fusion.c
        Core/Src/data_protocol.c
        Core/Src/flash_config.c      # 如果暂时不用 Flash 存储，可注释掉
)

# =============================================
# 2. 包含 CubeMX 生成的子目录（驱动库）
# =============================================
add_subdirectory(cmake/stm32cubemx)

# =============================================
# 3. 添加头文件搜索路径
# =============================================
target_include_directories(${CMAKE_PROJECT_NAME} PRIVATE
        Core/Inc
        Drivers/STM32F1xx_HAL_Driver/Inc
        Drivers/CMSIS/Device/ST/STM32F1xx/Include
        Drivers/CMSIS/Include
)

# =============================================
# 4. 添加预定义宏
# =============================================
target_compile_definitions(${CMAKE_PROJECT_NAME} PRIVATE
        USE_HAL_DRIVER
        STM32F103xB
)

# =============================================
# 5. 链接库（CubeMX 生成的接口库 + 数学库）
# =============================================
target_link_libraries(${CMAKE_PROJECT_NAME}
        stm32cubemx
        m          # 数学库，提供 sqrtf、atan2f 等函数
)

# =============================================
# 6. 移除自动添加的 libob.a 依赖（避免警告）
# =============================================
list(REMOVE_ITEM CMAKE_C_IMPLICIT_LINK_LIBRARIES ob)

# 生成 map 文件并加入 clean 列表
set_target_properties(${CMAKE_PROJECT_NAME} PROPERTIES
        ADDITIONAL_CLEAN_FILES ${CMAKE_PROJECT_NAME}.map
)
