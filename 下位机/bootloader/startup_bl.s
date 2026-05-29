/* Minimal startup file for STM32F103C8 Bootloader */
.syntax unified
.cpu cortex-m3
.fpu softvfp
.thumb

.section .isr_vector, "a"
.global  g_pfnVectors
.global  Default_Handler

.word  _estack
.word  Reset_Handler
.word  NMI_Handler
.word  HardFault_Handler
.word  MemManage_Handler
.word  BusFault_Handler
.word  UsageFault_Handler
.word  0
.word  0
.word  0
.word  0
.word  SVC_Handler
.word  DebugMon_Handler
.word  0
.word  PendSV_Handler
.word  SysTick_Handler

/* 后续异常 (弱定义, 全部指向 Default_Handler) */
.weak  NMI_Handler
.weak  HardFault_Handler
.weak  MemManage_Handler
.weak  BusFault_Handler
.weak  UsageFault_Handler
.weak  SVC_Handler
.weak  DebugMon_Handler
.weak  PendSV_Handler
.weak  SysTick_Handler

/* 所有 IRQ 默认为 Default_Handler */
.weak  WWDG_IRQHandler
.weak  PVD_IRQHandler
.weak  TAMPER_IRQHandler
.weak  RTC_IRQHandler
.weak  FLASH_IRQHandler
.weak  RCC_IRQHandler
.weak  EXTI0_IRQHandler
.weak  EXTI1_IRQHandler
.weak  EXTI2_IRQHandler
.weak  EXTI3_IRQHandler
.weak  EXTI4_IRQHandler
.weak  DMA1_Channel1_IRQHandler
.weak  DMA1_Channel2_IRQHandler
.weak  DMA1_Channel3_IRQHandler
.weak  DMA1_Channel4_IRQHandler
.weak  DMA1_Channel5_IRQHandler
.weak  DMA1_Channel6_IRQHandler
.weak  DMA1_Channel7_IRQHandler
.weak  ADC1_2_IRQHandler
.weak  USB_HP_CAN1_TX_IRQHandler
.weak  USB_LP_CAN1_RX0_IRQHandler
.weak  CAN1_RX1_IRQHandler
.weak  CAN1_SCE_IRQHandler
.weak  EXTI9_5_IRQHandler
.weak  TIM1_BRK_IRQHandler
.weak  TIM1_UP_IRQHandler
.weak  TIM1_TRG_COM_IRQHandler
.weak  TIM1_CC_IRQHandler
.weak  TIM2_IRQHandler
.weak  TIM3_IRQHandler
.weak  TIM4_IRQHandler
.weak  I2C1_EV_IRQHandler
.weak  I2C1_ER_IRQHandler
.weak  I2C2_EV_IRQHandler
.weak  I2C2_ER_IRQHandler
.weak  SPI1_IRQHandler
.weak  SPI2_IRQHandler
.weak  USART1_IRQHandler
.weak  USART2_IRQHandler
.weak  USART3_IRQHandler
.weak  EXTI15_10_IRQHandler
.weak  RTC_Alarm_IRQHandler
.weak  USBWakeUp_IRQHandler

.align 4
g_pfnVectors:
  .word  _estack
  .word  Reset_Handler
  .word  NMI_Handler
  .word  HardFault_Handler
  .word  MemManage_Handler
  .word  BusFault_Handler
  .word  UsageFault_Handler
  .word  0
  .word  0
  .word  0
  .word  0
  .word  SVC_Handler
  .word  DebugMon_Handler
  .word  0
  .word  PendSV_Handler
  .word  SysTick_Handler
  /* IRQ 向量 (16-67) */
  .word  WWDG_IRQHandler
  .word  PVD_IRQHandler
  .word  TAMPER_IRQHandler
  .word  RTC_IRQHandler
  .word  FLASH_IRQHandler
  .word  RCC_IRQHandler
  .word  EXTI0_IRQHandler
  .word  EXTI1_IRQHandler
  .word  EXTI2_IRQHandler
  .word  EXTI3_IRQHandler
  .word  EXTI4_IRQHandler
  .word  DMA1_Channel1_IRQHandler
  .word  DMA1_Channel2_IRQHandler
  .word  DMA1_Channel3_IRQHandler
  .word  DMA1_Channel4_IRQHandler
  .word  DMA1_Channel5_IRQHandler
  .word  DMA1_Channel6_IRQHandler
  .word  DMA1_Channel7_IRQHandler
  .word  ADC1_2_IRQHandler
  .word  USB_HP_CAN1_TX_IRQHandler
  .word  USB_LP_CAN1_RX0_IRQHandler
  .word  CAN1_RX1_IRQHandler
  .word  CAN1_SCE_IRQHandler
  .word  EXTI9_5_IRQHandler
  .word  TIM1_BRK_IRQHandler
  .word  TIM1_UP_IRQHandler
  .word  TIM1_TRG_COM_IRQHandler
  .word  TIM1_CC_IRQHandler
  .word  TIM2_IRQHandler
  .word  TIM3_IRQHandler
  .word  TIM4_IRQHandler
  .word  I2C1_EV_IRQHandler
  .word  I2C1_ER_IRQHandler
  .word  I2C2_EV_IRQHandler
  .word  I2C2_ER_IRQHandler
  .word  SPI1_IRQHandler
  .word  SPI2_IRQHandler
  .word  USART1_IRQHandler
  .word  USART2_IRQHandler
  .word  USART3_IRQHandler
  .word  EXTI15_10_IRQHandler
  .word  RTC_Alarm_IRQHandler
  .word  USBWakeUp_IRQHandler

.section .text
.thumb_func
Reset_Handler:
  ldr   r0, =_estack
  msr   msp, r0

  /* 清零 BSS */
  ldr   r0, =_sbss
  ldr   r1, =_ebss
  movs  r2, #0
  b     bss_loop_test
bss_loop:
  stmia r0!, {r2}
bss_loop_test:
  cmp   r0, r1
  bcc   bss_loop

  /* 复制 DATA */
  ldr   r0, =_sdata
  ldr   r1, =_edata
  ldr   r2, =_sidata
  b     data_loop_test
data_loop:
  ldmia r2!, {r3}
  stmia r0!, {r3}
data_loop_test:
  cmp   r0, r1
  bcc   data_loop

  /* 调用 main */
  bl    main

  /* main 返回后死循环 */
LoopForever:
  b     LoopForever

/* ========== Default Handler (无限循环) ========== */
.thumb_func
Default_Handler:
  b  Default_Handler

/* ========== 弱别名 ========== */
.thumb_func
NMI_Handler:            b  Default_Handler
.thumb_func
HardFault_Handler:      b  Default_Handler
.thumb_func
MemManage_Handler:      b  Default_Handler
.thumb_func
BusFault_Handler:       b  Default_Handler
.thumb_func
UsageFault_Handler:     b  Default_Handler
.thumb_func
SVC_Handler:            b  Default_Handler
.thumb_func
DebugMon_Handler:       b  Default_Handler
.thumb_func
PendSV_Handler:         b  Default_Handler
.thumb_func
SysTick_Handler:        b  Default_Handler

/* IRQ 弱别名 (使用宏避免重复 .thumb_func) */
.macro irq_alias name
.thumb_func
\name: b Default_Handler
.endm

irq_alias WWDG_IRQHandler
irq_alias PVD_IRQHandler
irq_alias TAMPER_IRQHandler
irq_alias RTC_IRQHandler
irq_alias FLASH_IRQHandler
irq_alias RCC_IRQHandler
irq_alias EXTI0_IRQHandler
irq_alias EXTI1_IRQHandler
irq_alias EXTI2_IRQHandler
irq_alias EXTI3_IRQHandler
irq_alias EXTI4_IRQHandler
irq_alias DMA1_Channel1_IRQHandler
irq_alias DMA1_Channel2_IRQHandler
irq_alias DMA1_Channel3_IRQHandler
irq_alias DMA1_Channel4_IRQHandler
irq_alias DMA1_Channel5_IRQHandler
irq_alias DMA1_Channel6_IRQHandler
irq_alias DMA1_Channel7_IRQHandler
irq_alias ADC1_2_IRQHandler
irq_alias USB_HP_CAN1_TX_IRQHandler
irq_alias USB_LP_CAN1_RX0_IRQHandler
irq_alias CAN1_RX1_IRQHandler
irq_alias CAN1_SCE_IRQHandler
irq_alias EXTI9_5_IRQHandler
irq_alias TIM1_BRK_IRQHandler
irq_alias TIM1_UP_IRQHandler
irq_alias TIM1_TRG_COM_IRQHandler
irq_alias TIM1_CC_IRQHandler
irq_alias TIM2_IRQHandler
irq_alias TIM3_IRQHandler
irq_alias TIM4_IRQHandler
irq_alias I2C1_EV_IRQHandler
irq_alias I2C1_ER_IRQHandler
irq_alias I2C2_EV_IRQHandler
irq_alias I2C2_ER_IRQHandler
irq_alias SPI1_IRQHandler
irq_alias SPI2_IRQHandler
irq_alias USART1_IRQHandler
irq_alias USART2_IRQHandler
irq_alias USART3_IRQHandler
irq_alias EXTI15_10_IRQHandler
irq_alias RTC_Alarm_IRQHandler
irq_alias USBWakeUp_IRQHandler
