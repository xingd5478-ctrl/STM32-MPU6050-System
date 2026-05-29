/**
 * MPU6050 Raw 6-Axis Data Sender (Arduino)
 *
 * 协议: FRAME_RAW_6AXIS (0xAADD), 20字节, CRC16-CCITT
 * 完全兼容现有 STM32-MPU6050 Python/MATLAB 上位机工具链
 *
 * 接线:
 *   MPU6050 (GY-521) -> Arduino
 *   VCC  -> 3.3V / 5V (视模块)
 *   GND  -> GND
 *   SCL  -> SCL (Uno/Nano: A5, Mega: 21, ESP32: 22)
 *   SDA  -> SDA (Uno/Nano: A4, Mega: 20, ESP32: 21)
 *
 * 传感器配置: ±2g 加速度, ±250dps 陀螺仪, 94Hz DLPF, 100Hz 采样
 */

#include <Wire.h>

// ====== MPU6050 寄存器 ======
enum {
    MPU_ADDR             = 0x68,   // AD0=0; 若 AD0 接高则为 0x69
    REG_WHO_AM_I         = 0x75,
    REG_SIGNAL_PATH_RST  = 0x68,
    REG_PWR_MGMT_1       = 0x6B,
    REG_PWR_MGMT_2       = 0x6C,
    REG_SMPLRT_DIV       = 0x19,
    REG_CONFIG           = 0x1A,
    REG_GYRO_CONFIG      = 0x1B,
    REG_ACCEL_CONFIG     = 0x1C,
    REG_ACCEL_XOUT_H     = 0x3B,
    WHO_AM_I_VAL         = 0x68,
};

// ====== 协议常量 (与 python/config.py 一致) ======
enum {
    FRAME_TYPE    = 0xAADD,
    FRAME_SIZE    = 20,
    PAYLOAD_LEN   = 18,      // CRC 覆盖的字节数
    SAMPLE_PERIOD = 10000,   // us, 100Hz
};

// ====== CRC16-CCITT (poly=0x1021, init=0xFFFF) ======
static uint16_t crc16(const uint8_t *buf, uint16_t len) {
    uint16_t crc = 0xFFFF;
    for (uint16_t i = 0; i < len; ++i) {
        crc ^= (uint16_t)buf[i] << 8;
        for (uint8_t b = 0; b < 8; ++b)
            crc = (crc & 0x8000) ? ((crc << 1) ^ 0x1021) : (crc << 1);
    }
    return crc;
}

// ====== I2C 辅助函数 ======
static void mpuWrite(uint8_t reg, uint8_t val) {
    Wire.beginTransmission(MPU_ADDR);
    Wire.write(reg);
    Wire.write(val);
    Wire.endTransmission();
}

static uint8_t mpuRead(uint8_t reg) {
    Wire.beginTransmission(MPU_ADDR);
    Wire.write(reg);
    Wire.endTransmission(false);
    Wire.requestFrom(MPU_ADDR, (uint8_t)1);
    return (uint8_t)Wire.read();
}

static void mpuReadBurst(uint8_t reg, uint8_t *buf, uint8_t n) {
    Wire.beginTransmission(MPU_ADDR);
    Wire.write(reg);
    Wire.endTransmission(false);
    Wire.requestFrom(MPU_ADDR, n);
    for (uint8_t i = 0; i < n; ++i)
        buf[i] = (uint8_t)Wire.read();
}

// ====== 初始化 MPU6050 (与 STM32 bsp_mpu6050.c 完全一致的配置序列) ======
static bool initMPU6050() {
    // 1. 检查 WHO_AM_I
    uint8_t whoami = mpuRead(REG_WHO_AM_I);
    if (whoami != WHO_AM_I_VAL) {
        Serial.print("MPU6050 not found! WHO_AM_I=0x");
        Serial.println(whoami, HEX);
        return false;
    }

    // 2. 复位信号路径
    mpuWrite(REG_SIGNAL_PATH_RST, 0x07);
    delay(10);

    // 3. 唤醒 (清除睡眠位)
    mpuWrite(REG_PWR_MGMT_1, 0x00);
    delay(10);

    // 4. 解除所有轴待机模式
    mpuWrite(REG_PWR_MGMT_2, 0x00);

    // 5. DLPF: 94Hz 加速度 / 98Hz 陀螺仪 (DLPF_CFG=2)
    mpuWrite(REG_CONFIG, 0x02);

    // 6. 采样率: 1000 / (1+9) = 100Hz
    mpuWrite(REG_SMPLRT_DIV, 9);

    // 7. 加速度: ±2g (FS_SEL=0)
    mpuWrite(REG_ACCEL_CONFIG, 0x00);

    // 8. 陀螺仪: ±250dps (FS_SEL=0)
    mpuWrite(REG_GYRO_CONFIG, 0x00);

    // 9. 时钟源: PLL with X 轴陀螺参考
    mpuWrite(REG_PWR_MGMT_1, 0x01);

    return true;
}

// ====== 全局帧序列号 ======
static uint16_t g_seq = 0;

// ====== 构建并发送一帧 FRAME_RAW_6AXIS ======
static void sendFrame(int16_t ax, int16_t ay, int16_t az,
                      int16_t gx, int16_t gy, int16_t gz) {
    uint8_t buf[FRAME_SIZE];

    // Header: type (big-endian 0xAADD) + payload_len + seq + extra
    buf[0] = 0xAA;
    buf[1] = 0xDD;
    buf[2] = PAYLOAD_LEN;
    buf[3] = g_seq & 0xFF;          // seq low
    buf[4] = (g_seq >> 8) & 0x7F;   // seq high (15-bit)
    buf[5] = 0;                      // extra

    // Accel (little-endian int16 x3)
    buf[6]  = ax & 0xFF;  buf[7]  = (ax >> 8) & 0xFF;
    buf[8]  = ay & 0xFF;  buf[9]  = (ay >> 8) & 0xFF;
    buf[10] = az & 0xFF;  buf[11] = (az >> 8) & 0xFF;

    // Gyro (little-endian int16 x3)
    buf[12] = gx & 0xFF;  buf[13] = (gx >> 8) & 0xFF;
    buf[14] = gy & 0xFF;  buf[15] = (gy >> 8) & 0xFF;
    buf[16] = gz & 0xFF;  buf[17] = (gz >> 8) & 0xFF;

    // CRC16 over bytes 0..17, stored little-endian
    uint16_t crc = crc16(buf, PAYLOAD_LEN);
    buf[18] = crc & 0xFF;
    buf[19] = (crc >> 8) & 0xFF;

    Serial.write(buf, FRAME_SIZE);
    g_seq = (g_seq + 1) & 0x7FFF;
}

// ====== Arduino 入口 ======
void setup() {
    Serial.begin(115200);
    Wire.begin();
    Wire.setClock(400000);  // 400kHz I2C

    Serial.println("Arduino MPU6050 sender starting...");
    Serial.flush();  // Force output before I2C ops

    Serial.print("Checking MPU6050 at 0x");
    Serial.print(MPU_ADDR, HEX);
    Serial.println("...");
    Serial.flush();

    if (!initMPU6050()) {
        Serial.println("FATAL: MPU6050 init failed. Check wiring.");
        pinMode(LED_BUILTIN, OUTPUT);
        for (;;) {
            digitalWrite(LED_BUILTIN, !digitalRead(LED_BUILTIN));
            delay(200);
        }
    }

    Serial.println("MPU6050 OK. Streaming raw 6-axis data @ 100Hz...");
}

void loop() {
    unsigned long t0 = micros();

    // 突发读取 14 字节: Accel(6) + Temp(2) + Gyro(6)
    uint8_t raw[14];
    mpuReadBurst(REG_ACCEL_XOUT_H, raw, 14);

    int16_t ax = ((int16_t)raw[0] << 8) | raw[1];
    int16_t ay = ((int16_t)raw[2] << 8) | raw[3];
    int16_t az = ((int16_t)raw[4] << 8) | raw[5];
    int16_t gx = ((int16_t)raw[8] << 8) | raw[9];
    int16_t gy = ((int16_t)raw[10] << 8) | raw[11];
    int16_t gz = ((int16_t)raw[12] << 8) | raw[13];

    sendFrame(ax, ay, az, gx, gy, gz);

    // 恒速控制
    unsigned long elapsed = micros() - t0;
    if (elapsed < SAMPLE_PERIOD)
        delayMicroseconds(SAMPLE_PERIOD - elapsed);
}
