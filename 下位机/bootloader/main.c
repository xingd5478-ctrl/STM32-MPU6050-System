/*
 * STM32 MPU6050 系统 - Bootloader
 *
 * 功能: 串口固件升级 + 应用校验跳转
 * 占用: Flash 0x08000000-0x08001FFF (8KB)
 * 应用: Flash 0x08002000-0x0800F7FF
 *
 * 协议:
 *   0x01 'C'  -> 连接请求
 *   0x02 'R'  -> 就绪应答
 *   0x03 'S'  -> 开始传输 [4B总大小][2B CRC]
 *   0x04 'A'  -> 确认
 *   0x05 'N'  -> 否认
 *   0x06 'D'  -> 完成
 *   0x07 'O'  -> 成功
 *   0x08 'F'  -> 失败
 *   数据: 每次 256 字节, 最后包可短于 256
 */

#include <stdint.h>
#include <string.h>

/* ========== 硬件地址 ========== */
#define FLASH_BASE_ADDR     0x08000000
#define APP_ADDR            (FLASH_BASE_ADDR + 0x2000)
#define APP_SIZE_MAX        (56 * 1024)

/* ========== 外设寄存器 ========== */
#define RCC_BASE            0x40021000
#define RCC_APB2ENR         (*(volatile uint32_t*)(RCC_BASE + 0x18))
#define RCC_APB1ENR         (*(volatile uint32_t*)(RCC_BASE + 0x1C))

#define GPIOA_BASE          0x40010800
#define GPIOA_CRL           (*(volatile uint32_t*)(GPIOA_BASE + 0x00))
#define GPIOA_CRH           (*(volatile uint32_t*)(GPIOA_BASE + 0x04))

#define USART1_BASE         0x40013800
#define USART1_SR           (*(volatile uint32_t*)(USART1_BASE + 0x00))
#define USART1_DR           (*(volatile uint32_t*)(USART1_BASE + 0x04))
#define USART1_BRR          (*(volatile uint32_t*)(USART1_BASE + 0x08))
#define USART1_CR1          (*(volatile uint32_t*)(USART1_BASE + 0x0C))
#define USART1_CR2          (*(volatile uint32_t*)(USART1_BASE + 0x10))
#define USART1_CR3          (*(volatile uint32_t*)(USART1_BASE + 0x14))

#define FLASH_ACR           (*(volatile uint32_t*)(0x40022000))

/* FLASH 寄存器 */
#define FLASH_KEYR          (*(volatile uint32_t*)(0x40022004))
#define FLASH_SR            (*(volatile uint32_t*)(0x4002200C))
#define FLASH_CR            (*(volatile uint32_t*)(0x40022010))
#define FLASH_AR            (*(volatile uint32_t*)(0x40022014))

#define FLASH_KEY1          0x45670123UL
#define FLASH_KEY2          0xCDEF89ABUL

/* NVIC */
#define NVIC_VTOR           (*(volatile uint32_t*)0xE000ED08)

/* ========== 应用头部结构 ========== */
typedef struct {
    uint32_t stack_top;         /* 主栈指针 */
    uint32_t reset_handler;     /* 复位处理函数 */
} AppHeader_t;

/* ========== 协议常量 ========== */
#define PKT_CONNECT  0x43    /* 'C' */
#define PKT_READY    0x52    /* 'R' */
#define PKT_START    0x53    /* 'S' */
#define PKT_ACK      0x41    /* 'A' */
#define PKT_NAK      0x4E    /* 'N' */
#define PKT_DONE     0x44    /* 'D' */
#define PKT_SUCCESS  0x4F    /* 'O' */
#define PKT_FAIL     0x46    /* 'F' */

#define DATA_SIZE    256
#define TIMEOUT_MS   3000

/* ========== 简易延时 ========== */
static void delay_ms(uint32_t ms)
{
    for (uint32_t i = 0; i < ms * 1000; i++) {
        __asm__("nop");
    }
}

/* ========== UART ========== */
static void uart_init(void)
{
    /* 使能 GPIOA + USART1 时钟 */
    RCC_APB2ENR |= (1 << 2) | (1 << 14);  /* IOPAEN, USART1EN */

    /* PA9 = TX (推挽复用, 50MHz), PA10 = RX (浮空输入) */
    GPIOA_CRH &= ~(0xFF << 4);   /* 清除 CNF9, MODE9, CNF10, MODE10 */
    GPIOA_CRH |=  (0x0B << 4);   /* PA9: 1011 = 推挽复用输出50MHz */
    /* PA10 默认 0x04 = 浮空输入, 保持不变 */

    /* 115200 baud @ 72MHz: USARTDIV = 72000000/16/115200 = 39.0625 */
    /* USART_BRR = (mantissa << 4) | fraction = (39 << 4) | 1 = 625 */
    USART1_BRR = 625;
    USART1_CR1 = (1 << 13) | (1 << 3) | (1 << 2);  /* UE, TE, RE */
    USART1_CR2 = 0;
    USART1_CR3 = 0;
}

static void uart_putc(uint8_t c)
{
    while (!(USART1_SR & (1 << 7)));  /* 等待 TXE */
    USART1_DR = c;
}

static void uart_write(const uint8_t *buf, uint32_t len)
{
    for (uint32_t i = 0; i < len; i++)
        uart_putc(buf[i]);
}

static int uart_getc(uint8_t *c, uint32_t timeout_ms)
{
    for (uint32_t i = 0; i < timeout_ms * 10000; i++) {
        if (USART1_SR & (1 << 5)) {  /* RXNE */
            *c = (uint8_t)(USART1_DR & 0xFF);
            return 0;
        }
    }
    return -1;  /* 超时 */
}

static void uart_flush(void)
{
    uint8_t dummy;
    while (USART1_SR & (1 << 5))
        dummy = (uint8_t)(USART1_DR & 0xFF);
    (void)dummy;
}

/* ========== 系统时钟 ========== */
static void system_clock_init(void)
{
    /* HSE: 8MHz, PLL x9 = 72MHz */
    RCC_APB2ENR |= (1 << 0);              /* AFIOEN */

    /* 启动 HSE */
    volatile uint32_t *rcc_cr  = (uint32_t*)(RCC_BASE + 0x00);
    volatile uint32_t *rcc_cfgr = (uint32_t*)(RCC_BASE + 0x04);

    *rcc_cr |= (1 << 16);                 /* HSEON */
    while (!(*rcc_cr & (1 << 17)));       /* HSERDY */

    /* 配置 PLL: HSE x9 = 72MHz */
    *rcc_cfgr = (*rcc_cfgr & ~0xF) | 0x02;  /* PPRE2= /2 (APB2=72MHz? No, APB2=72, APB1=36) */
    /* Actually simpler: */
    *rcc_cfgr = (4 << 8) |  /* ADCPRE = /6 */
                (4 << 11) |  /* PPRE2 = /2 => APB2 = 72/2 = 36MHz... */
                (7 << 13);   /* PPRE1 not used, HCLK = SYSCLK */

    /* We need: SYSCLK=72MHz, AHB=72MHz, APB1=36MHz(max), APB2=72MHz */
    /* HSE=8MHz, PLLMUL=x9 => 72MHz */
    /* Set PPRE2 = /1 (bits 11-13 = 000), PPRE1 = /2 (bits 8-10 = 100) */
    *rcc_cfgr = (4 << 8) |  /* PPRE1 = /2 => APB1 = 36MHz */
                (0 << 11);  /* PPRE2 = /1 => APB2 = 72MHz */

    /* PLL source = HSE, PLLMUL = x9 */
    *rcc_cfgr = (*rcc_cfgr & ~(0xF << 18)) | (7 << 18);  /* PLLMUL = x9 */
    *rcc_cfgr |= (1 << 16);                                /* PLLSRC = HSE */

    /* Enable PLL */
    *rcc_cr |= (1 << 24);
    while (!(*rcc_cr & (1 << 25)));       /* PLLRDY */

    /* Switch to PLL */
    *rcc_cfgr = (*rcc_cfgr & ~3) | 2;     /* SW = PLL */
    while ((*rcc_cfgr & 0xC) != 0x08);

    /* Flash: 2 wait states for 72MHz */
    FLASH_ACR = (FLASH_ACR & ~3) | 2;
}

/* ========== Flash 操作 ========== */
static void flash_unlock(void)
{
    if (!(FLASH_CR & (1 << 6))) /* 检查 LOCK 位 (FLASH_CR bit6): 已解锁则直接返回 */
        return;
    FLASH_KEYR = FLASH_KEY1;
    FLASH_KEYR = FLASH_KEY2;
}

static int flash_erase_page(uint32_t addr)
{
    /* 等待 BSY 位 */
    while (FLASH_SR & (1 << 0));

    FLASH_CR = (1 << 1);   /* PER (Page Erase) */
    FLASH_AR = addr;        /* 先设置页地址 (STM32F1 需要先写 FLASH_AR) */
    FLASH_CR |= (1 << 5);   /* STRT (bit5, 不是 bit7)，启动擦除 */

    while (FLASH_SR & (1 << 0));

    if (FLASH_SR & (1 << 5)) {  /* EOP */
        FLASH_SR |= (1 << 5);
        FLASH_CR = 0;
        return 0;
    }
    FLASH_CR = 0;
    return -1;
}

static int flash_write_word(uint32_t addr, uint32_t data)
{
    while (FLASH_SR & (1 << 0));

    FLASH_CR = (1 << 0);   /* PG (Programming) */
    *(volatile uint32_t*)addr = data;

    while (FLASH_SR & (1 << 0));

    if (FLASH_SR & (1 << 5)) {  /* EOP */
        FLASH_SR |= (1 << 5);
        FLASH_CR = 0;
        return 0;
    }
    FLASH_CR = 0;
    return -1;
}

static int flash_write_buffer(uint32_t addr, const uint8_t *data, uint32_t len)
{
    /* 按 32-bit 对齐写入 */
    for (uint32_t i = 0; i < len; i += 4) {
        uint32_t w = 0;
        memcpy(&w, &data[i], (len - i) >= 4 ? 4 : (len - i));
        if (flash_write_word(addr + i, w) != 0)
            return -1;
    }
    return 0;
}

static int flash_erase_app_area(void)
{
    /* 擦除应用区: 从 APP_ADDR 到 APP_ADDR + APP_SIZE_MAX */
    flash_unlock();
    for (uint32_t addr = APP_ADDR; addr < APP_ADDR + APP_SIZE_MAX; addr += 1024) {
        if (flash_erase_page(addr) != 0)
            return -1;
    }
    FLASH_CR = 0;
    return 0;
}

/* ========== 应用验证 ========== */
static int app_is_valid(void)
{
    const AppHeader_t *hdr = (const AppHeader_t*)APP_ADDR;

    /* 栈指针必须在 RAM 范围内 */
    if (hdr->stack_top < 0x20000000 || hdr->stack_top > 0x20005000)
        return 0;

    /* 复位向量必须在应用 Flash 范围内 */
    if (hdr->reset_handler < APP_ADDR || hdr->reset_handler >= APP_ADDR + APP_SIZE_MAX)
        return 0;

    return 1;
}

/* ========== 跳转到应用 ========== */
static void jump_to_app(void)
{
    AppHeader_t *hdr = (AppHeader_t*)APP_ADDR;

    /* 禁止全局中断 */
    __asm__("cpsid i");

    /* 设置主栈指针 */
    __asm__ volatile("msr msp, %0" : : "r"(hdr->stack_top));

    /* 设置 VTOR */
    NVIC_VTOR = APP_ADDR;

    /* 跳转到 Reset_Handler */
    void (*app_entry)(void) = (void (*)(void))hdr->reset_handler;
    app_entry();

    /* 不应返回 */
    for (;;);
}

/* ========== 接收协议 ========== */

/* CRC16-CCITT */
static uint16_t crc16(const uint8_t *data, uint32_t len)
{
    uint16_t crc = 0xFFFF;
    for (uint32_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (int j = 0; j < 8; j++) {
            if (crc & 0x8000)
                crc = (crc << 1) ^ 0x1021;
            else
                crc <<= 1;
        }
    }
    return crc;
}

static int receive_firmware(void)
{
    uint8_t buf[DATA_SIZE];
    uint8_t cmd;
    uint32_t expected_size = 0;
    uint16_t expected_crc = 0;
    uint32_t total_received = 0;
    uint32_t pkt_count = 0;

    uart_putc(PKT_READY);
    delay_ms(10);

    /* 等待 START 命令 */
    while (1) {
        if (uart_getc(&cmd, TIMEOUT_MS) != 0) {
            uart_putc(PKT_NAK);
            return -1;
        }
        if (cmd == PKT_START) {
            /* 读取总大小 (4B) + CRC (2B) */
            uint8_t hdr[6];
            for (int i = 0; i < 6; ) {
                uint8_t b;
                if (uart_getc(&b, TIMEOUT_MS) != 0) return -1;
                hdr[i++] = b;
            }
            expected_size = (uint32_t)hdr[0] | ((uint32_t)hdr[1] << 8) |
                            ((uint32_t)hdr[2] << 16) | ((uint32_t)hdr[3] << 24);
            expected_crc  = (uint16_t)hdr[4] | ((uint16_t)hdr[5] << 8);

            if (expected_size == 0 || expected_size > APP_SIZE_MAX) {
                uart_putc(PKT_NAK);
                return -1;
            }

            uart_putc(PKT_ACK);

            /* 擦除应用区 */
            if (flash_erase_app_area() != 0) {
                uart_write((uint8_t*)"\r\nERASE FAIL\r\n", 14);
                uart_putc(PKT_FAIL);
                return -1;
            }
            uart_putc(PKT_ACK);
            break;
        }
        if (cmd == PKT_DONE) {
            return -1;  /* 用户取消 */
        }
    }

    /* 接收数据 */
    while (total_received < expected_size) {
        uint32_t remaining = expected_size - total_received;
        uint32_t chunk = (remaining > DATA_SIZE) ? DATA_SIZE : remaining;

        /* 接收数据 */
        for (uint32_t i = 0; i < chunk; ) {
            uint8_t b;
            if (uart_getc(&b, 5000) != 0) {
                uart_putc(PKT_NAK);
                return -1;
            }
            buf[i++] = b;
        }

        /* 写入 Flash */
        if (flash_write_buffer(APP_ADDR + total_received, buf, chunk) != 0) {
            uart_putc(PKT_FAIL);
            uart_write((uint8_t*)"\r\nFLASH WRITE FAIL\r\n", 19);
            return -1;
        }

        total_received += chunk;
        pkt_count++;

        /* 每 4KB 确认一次 */
        if (pkt_count % 16 == 0) {
            uart_putc(PKT_ACK);
        }
    }

    /* 验证 CRC */
    uart_putc(PKT_ACK);
    delay_ms(50);

    uint16_t calc = crc16((const uint8_t*)APP_ADDR, expected_size);
    if (calc != expected_crc) {
        uart_write((uint8_t*)"\r\nCRC FAIL: calc=", 17);
        /* output hex digits */
        uart_putc("0123456789ABCDEF"[(calc >> 12) & 0xF]);
        uart_putc("0123456789ABCDEF"[(calc >> 8) & 0xF]);
        uart_putc("0123456789ABCDEF"[(calc >> 4) & 0xF]);
        uart_putc("0123456789ABCDEF"[calc & 0xF]);
        uart_write((uint8_t*)" exp=", 5);
        uart_putc("0123456789ABCDEF"[(expected_crc >> 12) & 0xF]);
        uart_putc("0123456789ABCDEF"[(expected_crc >> 8) & 0xF]);
        uart_putc("0123456789ABCDEF"[(expected_crc >> 4) & 0xF]);
        uart_putc("0123456789ABCDEF"[expected_crc & 0xF]);
        uart_write((uint8_t*)"\r\n", 2);
        uart_putc(PKT_FAIL);
        return -1;
    }

    uart_putc(PKT_SUCCESS);
    delay_ms(50);
    uart_write((uint8_t*)"\r\nUPDATE OK!\r\n", 14);
    return 0;
}

/* ========== Main ========== */
int main(void)
{
    system_clock_init();
    uart_init();

    /* 小延时等待 UART 稳定 */
    delay_ms(50);

    uart_write((uint8_t*)"\r\n=== MPU6050 Bootloader v2.0 ===\r\n", 35);

    /* 检查连接请求 (短超时) */
    uint8_t cmd = 0;
    int has_request = 0;
    for (int i = 0; i < 5; i++) {
        if (uart_getc(&cmd, 200) == 0 && cmd == PKT_CONNECT) {
            has_request = 1;
            break;
        }
    }
    uart_flush();

    if (has_request) {
        uart_write((uint8_t*)":: Firmware Update Mode ::\r\n", 28);

        if (receive_firmware() == 0) {
            uart_write((uint8_t*)":: Update Complete. Booting... ::\r\n", 34);
        } else {
            uart_write((uint8_t*)":: Update FAILED. Booting existing... ::\r\n", 41);
        }
    }

    /* 检查应用有效性并跳转 */
    if (app_is_valid()) {
        uart_write((uint8_t*)":: Booting Application... ::\r\n", 31);
        delay_ms(50);
        jump_to_app();
    }

    /* 没有有效应用, 进入烧录等待 */
    uart_write((uint8_t*)":: NO VALID APP. Waiting for firmware... ::\r\n", 45);

    while (1) {
        if (uart_getc(&cmd, 5000) == 0 && cmd == PKT_CONNECT) {
            uart_flush();
            if (receive_firmware() == 0 && app_is_valid()) {
                uart_write((uint8_t*)":: Booting... ::\r\n", 18);
                delay_ms(50);
                jump_to_app();
            }
        }
        uart_write((uint8_t*)"Send 'C' to start update\r\n", 26);
    }

    return 0;
}

/* ========== 中断向量表 (基于 startup_stm32f103xb.s 最小版) ========== */
/* 在单独汇编文件 startup_bl.s 中提供 */
