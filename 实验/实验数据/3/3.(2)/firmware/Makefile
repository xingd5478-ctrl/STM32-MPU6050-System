# =============================================================================
# 编码器静态测试 — STM32F103C8T6 (亚博智能底盘 + AT8236 + MPU6050)
# 实验三替代方案: 手动转弯 + 编码器离线计算真实转角
# =============================================================================
# 使用方法:
#   1. 安装 arm-none-eabi-gcc (ARM GCC toolchain)
#   2. 设置 HAL_PATH (可选, 默认从 ../stm32mpu6050 或 STM32Cube 仓库查找)
#   3. mingw32-make PARAM_SET=3        (编译, PARAM_SET=1~4)
#   4. mingw32-make flash-uart COM=12  (串口烧录, 需先设置 BOOT0=1 再复位)
#      或 mingw32-make flash-stm32     (ST-Link SWD 烧录)
# =============================================================================

TARGET     := encoder_test
MCU        := STM32F103xB
CPU        := -mcpu=cortex-m3

LDSCRIPT   := STM32F103C8T6_FLASH.ld

# HAL 驱动路径 — 按优先级搜索
HAL_SEARCH_PATHS := \
	$(HAL_PATH) \
	$(wildcard C:/Users/*/STM32Cube/Repository/STM32Cube_FW_F1*) \
	$(wildcard C:/STM32Cube/Repository/STM32Cube_FW_F1*) \
	$(wildcard /opt/STM32Cube_FW_F1*) \
	$(wildcard /usr/local/STM32Cube_FW_F1*) \
	$(wildcard ../stm32mpu6050)

HAL_FOUND := $(firstword $(HAL_SEARCH_PATHS))
ifeq ($(HAL_FOUND),)
$(info -----------------------------------------------------------------)
$(info WARNING: 未找到 STM32Cube_FW_F1 HAL 驱动!                      )
$(info 请安装 STM32CubeMX, 或设置环境变量 HAL_PATH, 例如:              )
$(info   export HAL_PATH=/c/Users/xing2/STM32Cube/Repository/STM32Cube_FW_F1_V1.8.5)
$(info -----------------------------------------------------------------)
HAL_DRV_DIR  := Drivers/STM32F1xx_HAL_Driver
HAL_INC_DIR  := Drivers/STM32F1xx_HAL_Driver/Inc
CMSIS_DEV_DIR := Drivers/CMSIS/Device/ST/STM32F1xx/Include
CMSIS_DIR    := Drivers/CMSIS/Include
else
HAL_DRV_DIR  := $(HAL_FOUND)/Drivers/STM32F1xx_HAL_Driver
HAL_INC_DIR  := $(HAL_FOUND)/Drivers/STM32F1xx_HAL_Driver/Inc
CMSIS_DEV_DIR := $(HAL_FOUND)/Drivers/CMSIS/Device/ST/STM32F1xx/Include
CMSIS_DIR    := $(HAL_FOUND)/Drivers/CMSIS/Include
endif

SRC_DIR   := Core/Src
INC_DIR   := Core/Inc
DRV_DIR   := Drivers

SRCS_C := \
	$(SRC_DIR)/main.c \
	$(SRC_DIR)/w25q64.c \
	$(SRC_DIR)/stm32f1xx_it.c \
	$(SRC_DIR)/stm32f1xx_hal_msp.c \
	$(SRC_DIR)/system_stm32f1xx.c \
	$(SRC_DIR)/syscalls.c \
	$(SRC_DIR)/sysmem.c

SRCS_ASM := $(DRV_DIR)/startup_stm32f103xb.s

HAL_SRCS := \
	$(HAL_DRV_DIR)/Src/stm32f1xx_hal.c \
	$(HAL_DRV_DIR)/Src/stm32f1xx_hal_rcc.c \
	$(HAL_DRV_DIR)/Src/stm32f1xx_hal_rcc_ex.c \
	$(HAL_DRV_DIR)/Src/stm32f1xx_hal_gpio.c \
	$(HAL_DRV_DIR)/Src/stm32f1xx_hal_dma.c \
	$(HAL_DRV_DIR)/Src/stm32f1xx_hal_cortex.c \
	$(HAL_DRV_DIR)/Src/stm32f1xx_hal_i2c.c \
	$(HAL_DRV_DIR)/Src/stm32f1xx_hal_spi.c \
	$(HAL_DRV_DIR)/Src/stm32f1xx_hal_uart.c \
	$(HAL_DRV_DIR)/Src/stm32f1xx_hal_flash.c \
	$(HAL_DRV_DIR)/Src/stm32f1xx_hal_flash_ex.c \
	$(HAL_DRV_DIR)/Src/stm32f1xx_hal_exti.c \
	$(HAL_DRV_DIR)/Src/stm32f1xx_hal_pwr.c

INCLUDES := \
	-I$(INC_DIR) \
	-I$(HAL_INC_DIR) \
	-I$(CMSIS_DEV_DIR) \
	-I$(CMSIS_DIR)

MCPU_FLAGS := $(CPU)
PARAM_SET ?= 3
DEFINES := -D$(MCU) -DUSE_HAL_DRIVER -DHSE_VALUE=8000000 -DLSE_VALUE=32768 -DPARAM_SET=$(PARAM_SET)

CFLAGS   := $(MCPU_FLAGS) $(DEFINES) $(INCLUDES) \
            -Wall -Wextra -Wpedantic \
            -Wno-unused-parameter \
            -ffunction-sections -fdata-sections \
            -g3 -O0 -std=c11
LDFLAGS  := $(MCPU_FLAGS) \
            -T$(LDSCRIPT) \
            -Wl,--gc-sections \
            -Wl,--print-memory-usage \
            -Wl,-u,_printf_float \
            --specs=nano.specs

OBJS_C   := $(SRCS_C:%.c=build/%.o)
OBJS_ASM := $(SRCS_ASM:%.s=build/%.o)
HAL_OBJS := $(patsubst $(HAL_DRV_DIR)/Src/%.c,build/HAL/%.o,$(HAL_SRCS))
ALL_OBJS := $(OBJS_C) $(OBJS_ASM) $(HAL_OBJS)

.PHONY: all clean flash

all: build/$(TARGET).elf build/$(TARGET).hex build/$(TARGET).bin

build/$(TARGET).elf: $(ALL_OBJS) $(LDSCRIPT)
	@mkdir -p $(dir $@)
	arm-none-eabi-gcc $(LDFLAGS) $(ALL_OBJS) -lc -lm -o $@

build/$(TARGET).hex: build/$(TARGET).elf
	arm-none-eabi-objcopy -O ihex $< $@

build/$(TARGET).bin: build/$(TARGET).elf
	arm-none-eabi-objcopy -O binary $< $@

build/HAL/%.o: $(HAL_DRV_DIR)/Src/%.c
	@mkdir -p $(dir $@)
	arm-none-eabi-gcc $(CFLAGS) -c $< -o $@

build/%.o: %.s
	@mkdir -p $(dir $@)
	arm-none-eabi-gcc -x assembler-with-cpp $(MCPU_FLAGS) -c $< -o $@

build/%.o: %.c
	@mkdir -p $(dir $@)
	arm-none-eabi-gcc $(CFLAGS) -c $< -o $@

flash: build/$(TARGET).bin
	openocd -f interface/stlink.cfg -f target/stm32f1x.cfg \
		-c "program build/$(TARGET).hex verify reset exit"

flash-stm32: build/$(TARGET).hex
	"/c/ST/STM32CubeCLT_1.21.0/STM32CubeProgrammer/bin/STM32_Programmer_CLI.exe" -c port=SWD -w $< 0x08000000 -rst

# UART 串口烧录: mingw32-make flash-uart COM=12
# 前置步骤: BOOT0=1, BOOT1=0, 按 RESET 进入系统引导加载程序
# 烧录完成后: BOOT0=0, 按 RESET 运行新固件
flash-uart: build/$(TARGET).hex
	"/c/ST/STM32CubeCLT_1.21.0/STM32CubeProgrammer/bin/STM32_Programmer_CLI.exe" -c port=COM$(COM) br=115200 -w $< 0x08000000 -rst

clean:
	rm -rf build

debug:
	@echo "HAL_PATH  : $(HAL_FOUND)"
	@echo "HAL_SRCS  : $(HAL_DRV_DIR)"
	@echo "DEFINES   : $(DEFINES)"
	@echo "CFLAGS    : $(CFLAGS)"
