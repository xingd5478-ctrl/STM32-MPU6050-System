/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Main program body
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */
/* Includes ------------------------------------------------------------------*/
#include "main.h"
#include <math.h>

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */

/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
/* USER CODE BEGIN PTD */

/* USER CODE END PTD */

/* Private define ------------------------------------------------------------*/
/* USER CODE BEGIN PD */
#ifndef M_PI
#define M_PI 3.14159265358979323846f
#endif

// MPU6050 地址和寄存器
#define MPU6050_ADDR       0x68 << 1
#define MPU6050_PWR_MGMT_1 0x6B
#define MPU6050_ACCEL_XOUT 0x3B
#define MPU6050_GYRO_XOUT  0x43

/* USER CODE END PD */

/* Private macro -------------------------------------------------------------*/
/* USER CODE BEGIN PM */

/* USER CODE END PM */

/* Private variables ---------------------------------------------------------*/
I2C_HandleTypeDef hi2c1;
TIM_HandleTypeDef htim2;
UART_HandleTypeDef huart1;

/* USER CODE BEGIN PV */

// 全局变量：传感器数据（单位：加速度：mg，角度：0.1°）
int16_t accel_x_mg = 0;
int16_t accel_y_mg = 0;
int16_t accel_z_mg = 0;
int16_t pitch_deg10 = 0;
int16_t roll_deg10  = 0;
int16_t yaw_deg10   = 0;

// 用于角度融合
static float pitch_angle = 0.0f;
static float roll_angle  = 0.0f;
static float yaw_angle   = 0.0f;
static uint32_t last_tick = 0;

// 采样率控制
volatile uint16_t g_sampling_rate = 25;

// 串口接收缓冲区
static uint8_t rx_buffer[32];
static uint8_t rx_len = 0;

/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_I2C1_Init(void);
static void MX_TIM2_Init(void);
static void MX_USART1_UART_Init(void);
/* USER CODE BEGIN PFP */
void MPU6050_Init(void);
void MPU6050_ReadAccel(int16_t *ax, int16_t *ay, int16_t *az);
void MPU6050_ReadGyro(int16_t *gx, int16_t *gy, int16_t *gz);
void CalcAnglesFromAccel(int16_t ax, int16_t ay, int16_t az, float *pitch, float *roll);
void UpdateAngleWithGyro(float gx_deg_s, float gy_deg_s, float gz_deg_s, float dt);
void SendSensorData(void);
void ParseCommand(uint8_t *buffer, uint16_t len);
void SetSamplingRate(uint16_t rate_hz);
uint16_t crc16(uint8_t *data, uint16_t len);
/* USER CODE END PFP */

/* Private user code ---------------------------------------------------------*/
/* USER CODE BEGIN 0 */

// ==================== MPU6050 驱动函数 ====================
void MPU6050_Init(void)
{
    uint8_t data = 0x00;
    // 唤醒MPU6050 (退出睡眠模式)
    if (HAL_I2C_Mem_Write(&hi2c1, MPU6050_ADDR, MPU6050_PWR_MGMT_1, I2C_MEMADD_SIZE_8BIT, &data, 1, 100) != HAL_OK)
    {
        // 初始化失败，可在此处加入错误处理
        Error_Handler();
    }
    HAL_Delay(10);
}

void MPU6050_ReadAccel(int16_t *ax, int16_t *ay, int16_t *az)
{
    uint8_t buf[6];
    HAL_I2C_Mem_Read(&hi2c1, MPU6050_ADDR, MPU6050_ACCEL_XOUT, I2C_MEMADD_SIZE_8BIT, buf, 6, 100);
    *ax = (int16_t)((buf[0] << 8) | buf[1]);
    *ay = (int16_t)((buf[2] << 8) | buf[3]);
    *az = (int16_t)((buf[4] << 8) | buf[5]);
}

void MPU6050_ReadGyro(int16_t *gx, int16_t *gy, int16_t *gz)
{
    uint8_t buf[6];
    HAL_I2C_Mem_Read(&hi2c1, MPU6050_ADDR, MPU6050_GYRO_XOUT, I2C_MEMADD_SIZE_8BIT, buf, 6, 100);
    *gx = (int16_t)((buf[0] << 8) | buf[1]);
    *gy = (int16_t)((buf[2] << 8) | buf[3]);
    *gz = (int16_t)((buf[4] << 8) | buf[5]);
}

// 从加速度计计算俯仰角和横滚角（单位：度）
void CalcAnglesFromAccel(int16_t ax, int16_t ay, int16_t az, float *pitch, float *roll)
{
    // 原始值转换为g（量程±2g，分辨率16384 LSB/g）
    float ax_g = ax / 16384.0f;
    float ay_g = ay / 16384.0f;
    float az_g = az / 16384.0f;

    *pitch = atan2f(-ax_g, sqrtf(ay_g*ay_g + az_g*az_g)) * 180.0f / M_PI;
    *roll  = atan2f(ay_g, az_g) * 180.0f / M_PI;
}

// 用陀螺仪更新角度（简单积分）
void UpdateAngleWithGyro(float gx_deg_s, float gy_deg_s, float gz_deg_s, float dt)
{
    pitch_angle += gy_deg_s * dt;   // 注意陀螺仪轴向与加速度计对应
    roll_angle  += gx_deg_s * dt;
    yaw_angle   += gz_deg_s * dt;

    // 限幅（避免数值漂移过大）
    if (pitch_angle > 90.0f) pitch_angle = 90.0f;
    if (pitch_angle < -90.0f) pitch_angle = -90.0f;
    if (roll_angle > 90.0f) roll_angle = 90.0f;
    if (roll_angle < -90.0f) roll_angle = -90.0f;
}

// ==================== 数据打包与发送 ====================
uint16_t crc16(uint8_t *data, uint16_t len)
{
    uint16_t crc = 0xFFFF;
    for (uint16_t i = 0; i < len; i++)
    {
        crc ^= (uint16_t)data[i] << 8;
        for (uint8_t j = 0; j < 8; j++)
        {
            if (crc & 0x8000)
                crc = (crc << 1) ^ 0x1021;
            else
                crc <<= 1;
        }
    }
    return crc;
}

void SendSensorData(void)
{
    uint8_t tx_buffer[21];

    // 帧头
    tx_buffer[0] = 0xAA;
    tx_buffer[1] = 0x55;
    tx_buffer[2] = 0x10;  // 数据长度16字节

    // 数据部分：加速度X,Y,Z (int16, 小端)
    tx_buffer[3]  = (uint8_t)(accel_x_mg & 0xFF);
    tx_buffer[4]  = (uint8_t)((accel_x_mg >> 8) & 0xFF);
    tx_buffer[5]  = (uint8_t)(accel_y_mg & 0xFF);
    tx_buffer[6]  = (uint8_t)((accel_y_mg >> 8) & 0xFF);
    tx_buffer[7]  = (uint8_t)(accel_z_mg & 0xFF);
    tx_buffer[8]  = (uint8_t)((accel_z_mg >> 8) & 0xFF);

    // 角度：pitch, roll, yaw (0.1°单位)
    tx_buffer[9]  = (uint8_t)(pitch_deg10 & 0xFF);
    tx_buffer[10] = (uint8_t)((pitch_deg10 >> 8) & 0xFF);
    tx_buffer[11] = (uint8_t)(roll_deg10 & 0xFF);
    tx_buffer[12] = (uint8_t)((roll_deg10 >> 8) & 0xFF);
    tx_buffer[13] = (uint8_t)(yaw_deg10 & 0xFF);
    tx_buffer[14] = (uint8_t)((yaw_deg10 >> 8) & 0xFF);

    // 保留4字节填充0
    tx_buffer[15] = 0;
    tx_buffer[16] = 0;
    tx_buffer[17] = 0;
    tx_buffer[18] = 0;

    // CRC16（可选，上位机未校验，此处直接填0以减少计算）
    uint16_t crc = crc16(tx_buffer, 19);
    tx_buffer[19] = (uint8_t)(crc & 0xFF);
    tx_buffer[20] = (uint8_t)((crc >> 8) & 0xFF);

    // 发送（阻塞方式，注意在中断中调用可能影响实时性，可改用DMA）
    HAL_UART_Transmit(&huart1, tx_buffer, 21, 100);
}

// ==================== 命令解析 ====================
void ParseCommand(uint8_t *buffer, uint16_t len)
{
    for (uint16_t i = 0; i < len; i++)
    {
        if (buffer[i] == 'S')
        {
            uint16_t rate = 0;
            i++;
            while (i < len && buffer[i] >= '0' && buffer[i] <= '9')
            {
                rate = rate * 10 + (buffer[i] - '0');
                i++;
            }
            if (i < len && buffer[i] == 'L')
            {
                SetSamplingRate(rate);
            }
            break;
        }
    }
}

void SetSamplingRate(uint16_t rate_hz)
{
    if (rate_hz < 1) rate_hz = 1;
    if (rate_hz > 200) rate_hz = 200;
    g_sampling_rate = rate_hz;

    // 计算定时器参数（使用TIM2，时钟72MHz，预分频7200得10kHz计数频率）
    uint16_t prescaler = 7200 - 1;
    uint32_t period = 10000 / rate_hz;  // 计数值
    if (period < 1) period = 1;
    if (period > 0xFFFF) period = 0xFFFF;

    // 修改定时器参数
    __HAL_TIM_SET_PRESCALER(&htim2, prescaler);
    __HAL_TIM_SET_AUTORELOAD(&htim2, period - 1);

    // 重新启动定时器（如果正在运行）
    HAL_TIM_Base_Stop_IT(&htim2);
    HAL_TIM_Base_Start_IT(&htim2);
	
	// 可选：发送确认消息给上位机
    uint8_t ack[] = "OK\r\n";
    HAL_UART_Transmit(&huart1, ack, sizeof(ack)-1, 100);
}

/* USER CODE END 0 */

/**
  * @brief  The application entry point.
  * @retval int
  */
int main(void)
{
  /* USER CODE BEGIN 1 */

  /* USER CODE END 1 */

  /* MCU Configuration--------------------------------------------------------*/

  /* Reset of all peripherals, Initializes the Flash interface and the Systick. */
  HAL_Init();

  /* USER CODE BEGIN Init */

  /* USER CODE END Init */

  /* Configure the system clock */
  SystemClock_Config();

  /* USER CODE BEGIN SysInit */

  /* USER CODE END SysInit */

  /* Initialize all configured peripherals */
  MX_GPIO_Init();
  MX_I2C1_Init();
  MX_TIM2_Init();
  MX_USART1_UART_Init();
  /* USER CODE BEGIN 2 */

  // 初始化MPU6050
  MPU6050_Init();

  // 启动串口接收中断（接收单个字符）
  HAL_UART_Receive_IT(&huart1, rx_buffer, 1);

  // 设置默认采样率25Hz并启动定时器
  SetSamplingRate(25);

  // 可选：添加一个LED指示（如果配置了GPIO，此处可闪烁）
  // 例如：HAL_GPIO_WritePin(LED_GPIO_Port, LED_Pin, GPIO_PIN_RESET);

  /* USER CODE END 2 */

  /* Infinite loop */
  /* USER CODE BEGIN WHILE */
  while (1)
  {
    /* USER CODE END WHILE */

    /* USER CODE BEGIN 3 */
    // 主循环可执行其他低优先级任务，如LED闪烁等
    HAL_Delay(100);
  }
  /* USER CODE END 3 */
}

/**
  * @brief System Clock Configuration
  * @retval None
  */
void SystemClock_Config(void)
{
  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

  /** Initializes the RCC Oscillators according to the specified parameters
  * in the RCC_OscInitTypeDef structure.
  */
  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSE;
  RCC_OscInitStruct.HSEState = RCC_HSE_ON;
  RCC_OscInitStruct.HSEPredivValue = RCC_HSE_PREDIV_DIV1;
  RCC_OscInitStruct.HSIState = RCC_HSI_ON;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSE;
  RCC_OscInitStruct.PLL.PLLMUL = RCC_PLL_MUL9;
  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
  {
    Error_Handler();
  }

  /** Initializes the CPU, AHB and APB buses clocks
  */
  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK
                              |RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2;
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV2;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;

  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_2) != HAL_OK)
  {
    Error_Handler();
  }
}

/**
  * @brief I2C1 Initialization Function
  * @param None
  * @retval None
  */
static void MX_I2C1_Init(void)
{

  /* USER CODE BEGIN I2C1_Init 0 */

  /* USER CODE END I2C1_Init 0 */

  /* USER CODE BEGIN I2C1_Init 1 */

  /* USER CODE END I2C1_Init 1 */
  hi2c1.Instance = I2C1;
  hi2c1.Init.ClockSpeed = 100000;
  hi2c1.Init.DutyCycle = I2C_DUTYCYCLE_2;
  hi2c1.Init.OwnAddress1 = 0;
  hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  hi2c1.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
  hi2c1.Init.OwnAddress2 = 0;
  hi2c1.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
  hi2c1.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
  if (HAL_I2C_Init(&hi2c1) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN I2C1_Init 2 */

  /* USER CODE END I2C1_Init 2 */

}

/**
  * @brief TIM2 Initialization Function
  * @param None
  * @retval None
  */
static void MX_TIM2_Init(void)
{

  /* USER CODE BEGIN TIM2_Init 0 */

  /* USER CODE END TIM2_Init 0 */

  TIM_ClockConfigTypeDef sClockSourceConfig = {0};
  TIM_MasterConfigTypeDef sMasterConfig = {0};

  /* USER CODE BEGIN TIM2_Init 1 */

  /* USER CODE END TIM2_Init 1 */
  htim2.Instance = TIM2;
  htim2.Init.Prescaler = 7199;
  htim2.Init.CounterMode = TIM_COUNTERMODE_UP;
  htim2.Init.Period = 399;
  htim2.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
  htim2.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;
  if (HAL_TIM_Base_Init(&htim2) != HAL_OK)
  {
    Error_Handler();
  }
  sClockSourceConfig.ClockSource = TIM_CLOCKSOURCE_INTERNAL;
  if (HAL_TIM_ConfigClockSource(&htim2, &sClockSourceConfig) != HAL_OK)
  {
    Error_Handler();
  }
  sMasterConfig.MasterOutputTrigger = TIM_TRGO_RESET;
  sMasterConfig.MasterSlaveMode = TIM_MASTERSLAVEMODE_DISABLE;
  if (HAL_TIMEx_MasterConfigSynchronization(&htim2, &sMasterConfig) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN TIM2_Init 2 */

  /* USER CODE END TIM2_Init 2 */

}

/**
  * @brief USART1 Initialization Function
  * @param None
  * @retval None
  */
static void MX_USART1_UART_Init(void)
{

  /* USER CODE BEGIN USART1_Init 0 */

  /* USER CODE END USART1_Init 0 */

  /* USER CODE BEGIN USART1_Init 1 */

  /* USER CODE END USART1_Init 1 */
  huart1.Instance = USART1;
  huart1.Init.BaudRate = 115200;
  huart1.Init.WordLength = UART_WORDLENGTH_8B;
  huart1.Init.StopBits = UART_STOPBITS_1;
  huart1.Init.Parity = UART_PARITY_NONE;
  huart1.Init.Mode = UART_MODE_TX_RX;
  huart1.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  huart1.Init.OverSampling = UART_OVERSAMPLING_16;
  if (HAL_UART_Init(&huart1) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN USART1_Init 2 */

  /* USER CODE END USART1_Init 2 */

}

/**
  * @brief GPIO Initialization Function
  * @param None
  * @retval None
  */
static void MX_GPIO_Init(void)
{
  /* USER CODE BEGIN MX_GPIO_Init_1 */

  /* USER CODE END MX_GPIO_Init_1 */

  /* GPIO Ports Clock Enable */
  __HAL_RCC_GPIOD_CLK_ENABLE();
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();

  /* USER CODE BEGIN MX_GPIO_Init_2 */

  /* USER CODE END MX_GPIO_Init_2 */
}

/* USER CODE BEGIN 4 */
// ==================== 中断回调函数 ====================
void HAL_TIM_PeriodElapsedCallback(TIM_HandleTypeDef *htim)
{
    if (htim->Instance == TIM2)
    {
        static int16_t ax, ay, az, gx, gy, gz;
        static float dt = 0.04f;  // 初始值25Hz对应40ms
        uint32_t now = HAL_GetTick();

        // 计算实际时间间隔（秒）
        dt = (now - last_tick) / 1000.0f;
        if (dt <= 0.0f || dt > 0.1f) dt = 0.04f;  // 限幅
        last_tick = now;

        // 读取传感器数据
        MPU6050_ReadAccel(&ax, &ay, &az);
        MPU6050_ReadGyro(&gx, &gy, &gz);

        // 加速度转换为mg（原始值 * 0.06103515625 = mg，因为1g = 1000mg = 16384 LSB）
        accel_x_mg = (int16_t)(ax * 0.06103515625f);
        accel_y_mg = (int16_t)(ay * 0.06103515625f);
        accel_z_mg = (int16_t)(az * 0.06103515625f);

        // 从加速度计算角度
        float pitch_acc, roll_acc;
        CalcAnglesFromAccel(ax, ay, az, &pitch_acc, &roll_acc);

        // 陀螺仪转换为度/秒（量程±250°/s，分辨率131 LSB/°/s）
        float gyro_x_deg_s = gx / 131.0f;
        float gyro_y_deg_s = gy / 131.0f;
        float gyro_z_deg_s = gz / 131.0f;

        // 互补滤波融合角度
        float alpha = 0.96f;
        pitch_angle = alpha * (pitch_angle + gyro_y_deg_s * dt) + (1 - alpha) * pitch_acc;
        roll_angle  = alpha * (roll_angle  + gyro_x_deg_s * dt) + (1 - alpha) * roll_acc;
        yaw_angle  += gyro_z_deg_s * dt;
        // 将航向角限制在 [-180, 180) 度范围内
        if (yaw_angle >= 180.0f)
            yaw_angle -= 360.0f;
        else if (yaw_angle < -180.0f)
            yaw_angle += 360.0f;
        // 转换为0.1度整数（用于传输）
        pitch_deg10 = (int16_t)(pitch_angle * 10);
        roll_deg10  = (int16_t)(roll_angle * 10);
        yaw_deg10   = (int16_t)(yaw_angle * 10);

        // 发送数据
        SendSensorData();
    }
}

void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart)
{
    if (huart->Instance == USART1)
    {
        // 将接收到的字符存入缓冲区
        rx_buffer[rx_len++] = rx_buffer[0];  // 因为接收缓冲区只放了一个字符，直接取rx_buffer[0]

        // 如果收到换行符，解析命令
        if (rx_buffer[rx_len-1] == '\n')
        {
            ParseCommand(rx_buffer, rx_len);
            rx_len = 0;
        }

        // 如果缓冲区满，重置（避免溢出）
        if (rx_len >= sizeof(rx_buffer))
        {
            rx_len = 0;
        }

        // 继续接收下一个字符
        HAL_UART_Receive_IT(&huart1, rx_buffer, 1);
    }
}
/* USER CODE END 4 */

/**
  * @brief  This function is executed in case of error occurrence.
  * @retval None
  */
void Error_Handler(void)
{
  /* USER CODE BEGIN Error_Handler_Debug */
  /* User can add his own implementation to report the HAL error return state */
  __disable_irq();
  while (1)
  {
  }
  /* USER CODE END Error_Handler_Debug */
}

#ifdef USE_FULL_ASSERT
/**
  * @brief  Reports the name of the source file and the source line number
  *         where the assert_param error has occurred.
  * @param  file: pointer to the source file name
  * @param  line: assert_param error line source number
  * @retval None
  */
void assert_failed(uint8_t *file, uint32_t line)
{
  /* USER CODE BEGIN 6 */
  /* User can add his own implementation to report the file name and line number,
     ex: printf("Wrong parameters value: file %s on line %d\r\n", file, line) */
  /* USER CODE END 6 */
}
#endif /* USE_FULL_ASSERT */