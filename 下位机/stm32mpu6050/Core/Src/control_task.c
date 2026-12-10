#include "control_task.h"
#include "tasks/app_tasks.h"
#include "bsp_mpu6050.h"
#include "bsp_qmc5883l.h"
#include "kalman_yaw.h"
#include "data_protocol.h"
#include <math.h>

// --- Global state ---
ControlState_t g_ctrl_state = {0};
QueueHandle_t  g_cmdQ = NULL;

// --- Shared fusion output (updated by Control task) ---
FusionState g_fusion_state = {0};
float       g_fusion_q[4]  = {1.0f, 0.0f, 0.0f, 0.0f};
float       g_fusion_euler[3] = {0.0f, 0.0f, 0.0f};

// --- Magnetometer device handle ---
QMC5883L_Handle_t g_mag_dev = {0};

// --- Kalman filter yaw state (for telemetry) ---
KFYawState_t g_kf_yaw_state = {0};

// --- Kalman filter handle ---
static KalmanYaw_t s_kf_yaw;

// --- Pure gyro integration yaw (for comparison) ---
static float s_gyro_yaw = 0.0f;

// --- Timestamp for control dt calculation ---
static uint32_t s_last_ctrl_tick = 0;

// --- KF initialization flag ---
static uint8_t s_kf_initialized = 0;

void Control_Init(void)
{
    g_ctrl_state = (ControlState_t){0};
    Fusion_Init(&g_fusion_state);
}

// Wrap angle difference to [-180, 180]
static float angle_diff(float target, float current)
{
    float diff = target - current;
    while (diff > 180.0f)  diff -= 360.0f;
    while (diff < -180.0f) diff += 360.0f;
    return diff;
}

void Task_Control(void *param)
{
    (void)param;
    TickType_t last_wake = xTaskGetTickCount();
    ControlCmd_t cmd;
    RawSensorData_t raw;
    float prev_yaw_error = 0.0f;
    float i_error = 0.0f;
    uint8_t has_data = 0;

    // Wait for first sensor data to arrive
    vTaskDelay(pdMS_TO_TICKS(50));

    for (;;) {
        vTaskDelayUntil(&last_wake, pdMS_TO_TICKS(CONTROL_PERIOD_MS));

        uint32_t now = xTaskGetTickCount();
        uint32_t dt_ticks = now - s_last_ctrl_tick;
        float dt = (float)dt_ticks / 1000.0f;
        s_last_ctrl_tick = now;

        g_ctrl_state.cycle_count++;

        if (dt_ticks > CONTROL_PERIOD_MS * 2.5f) {
            g_ctrl_state.missed_cycles++;
        }

        // --- Check for incoming commands (non-blocking) ---
        while (xQueueReceive(g_cmdQ, &cmd, 0) == pdPASS) {
            g_ctrl_state.cmd_count++;

            switch (cmd.type) {
            case CMD_STOP:
                g_ctrl_state.heading_mode = 0;
                Motor_ApplyCmd(&(RobotCmd_t){0});
                break;

            case CMD_EMERGENCY_STOP:
                g_ctrl_state.emergency_stop = 1;
                g_ctrl_state.heading_mode  = 0;
                Motor_EmergencyStop();
                break;

            case CMD_SET_VEL:
                g_ctrl_state.heading_mode = 0;
                Motor_ApplyCmd(&(RobotCmd_t){
                    .linear_vel  = cmd.value1,
                    .angular_vel = cmd.value2,
                });
                break;

            case CMD_HEADING:
                g_ctrl_state.heading_mode = 1;
                g_ctrl_state.target_yaw   = (float)cmd.value1;
                i_error = 0.0f;
                break;

            case CMD_MOVE_FWD:
                g_ctrl_state.heading_mode = 0;
                Motor_ApplyCmd(&(RobotCmd_t){
                    .linear_vel = cmd.value1,
                });
                break;

            case CMD_MOVE_BACK:
                g_ctrl_state.heading_mode = 0;
                Motor_ApplyCmd(&(RobotCmd_t){
                    .linear_vel = (int16_t)(-(int32_t)cmd.value1),
                });
                break;

            case CMD_TURN_LEFT:
                g_ctrl_state.heading_mode = 0;
                Motor_ApplyCmd(&(RobotCmd_t){
                    .angular_vel = (int16_t)(-(int32_t)cmd.value1),
                });
                break;

            case CMD_TURN_RIGHT:
                g_ctrl_state.heading_mode = 0;
                Motor_ApplyCmd(&(RobotCmd_t){
                    .angular_vel = cmd.value1,
                });
                break;

            default:
                break;
            }
        }

        // --- If emergency stop active, skip everything ---
        if (g_ctrl_state.emergency_stop) {
            continue;
        }

        // --- Drain sensor queue, keep latest frame ---
        // Latest-sample policy: if multiple frames queued, use the newest
        // to minimize control latency.
        {
            RawSensorData_t tmp;
            while (xQueueReceive(g_sensorDataQ, &tmp, 0) == pdPASS) {
                raw = tmp;
                has_data = 1;
            }
        }

        if (!has_data) continue;

        // --- Run Madgwick fusion using raw sensor data from Acquire task ---
        {
            float dt_fusion = dt > 0.001f ? dt : 0.01f;
            Fusion_Update(&g_fusion_state,
                raw.ax, raw.ay, raw.az,
                raw.gx, raw.gy, raw.gz,
                dt_fusion,
                g_fusion_q,
                &g_fusion_euler[0], &g_fusion_euler[1], &g_fusion_euler[2]);
        }

        // --- Use magnetometer data from Acquire task (synchronized with IMU) ---
        int16_t mx = raw.mx, my = raw.my, mz = raw.mz;
        /* Check if magnetometer data is valid (non-zero reading) */
        int mag_valid = (mx != 0 || my != 0) ? 1 : 0;

        // --- Compute magnetometer heading ---
        float mag_heading = 0.0f;
        if (mag_valid) {
            mag_heading = QMC5883L_ComputeHeading(mx, my);
        }

        // --- Compute gyro Z angular rate in deg/s ---
        float gyro_z_dps = (float)raw.gz / g_mpu_dev.gyro_lsb_per_dps;

        // --- Pure gyro integration yaw (for comparison / A/B/C/D baseline) ---
        s_gyro_yaw += gyro_z_dps * dt;
        while (s_gyro_yaw > 360.0f)  s_gyro_yaw -= 360.0f;
        while (s_gyro_yaw < 0.0f)    s_gyro_yaw += 360.0f;

        // --- Initialize KF on first valid magnetometer reading ---
        if (!s_kf_initialized && mag_valid) {
            /* 参数组选择 (切换注释即可):
             *   A 组: R=0.1f,        Q=0.001f,      beta=1 (无自适应)
             *   B 组: R=1.01e-4f,    Q=1.11e-4f,    beta=1
             *   C 组: R=1.01e-4f,    Q=1.11e-4f,    beta=10
             */
            float R = 1.01e-4f;       /* Allan 优化值 */
            float Q_base = 1.11e-4f;  /* Allan 优化值 */
            float beta_max = 10.0f;   /* 自适应Q上界 */

            KalmanYaw_Init(&s_kf_yaw, R, Q_base, beta_max, dt);
            KalmanYaw_SetHeading(&s_kf_yaw, mag_heading);
            s_gyro_yaw = mag_heading;
            s_kf_initialized = 1;
        }

        // --- Run Kalman filter step ---
        float kalman_yaw = 0.0f;
        if (s_kf_initialized) {
            /* 加速度幅值用于自适应Q检测 */
            float accel_lsb = g_mpu_dev.accel_lsb_per_g;
            float ax_g = (float)raw.ax / accel_lsb;
            float ay_g = (float)raw.ay / accel_lsb;
            float az_g = (float)raw.az / accel_lsb;
            float acc_mag = sqrtf(ax_g * ax_g + ay_g * ay_g + az_g * az_g);

            kalman_yaw = KalmanYaw_Step(&s_kf_yaw, gyro_z_dps,
                                        mag_heading, mag_valid, acc_mag);
        } else {
            kalman_yaw = s_gyro_yaw;
        }

        // --- Update telemetry state ---
        g_kf_yaw_state.kalman_yaw = kalman_yaw;
        g_kf_yaw_state.gyro_yaw = s_gyro_yaw;
        g_kf_yaw_state.mag_heading = mag_heading;
        g_kf_yaw_state.current_Q = s_kf_yaw.Q;
        g_kf_yaw_state.current_q_mult = s_kf_yaw.current_q_mult;
        g_kf_yaw_state.kf_gain = s_kf_yaw.P / (s_kf_yaw.P + s_kf_yaw.R);
        g_kf_yaw_state.kf_updated = (mag_valid && s_kf_initialized) ? 1 : 0;

        // --- Use KF yaw for PID control (was: gyro_yaw from Madgwick) ---
        g_ctrl_state.current_yaw = kalman_yaw;

        // --- Heading PID control ---
        if (g_ctrl_state.heading_mode) {
            float yaw_error = angle_diff(g_ctrl_state.target_yaw, g_ctrl_state.current_yaw);
            g_ctrl_state.yaw_error = yaw_error;

            float p_out = YAW_KP * yaw_error;
            float d_out = 0.0f;
            if (dt > 0.001f) {
                d_out = YAW_KD * (yaw_error - prev_yaw_error) / dt;
            }
            prev_yaw_error = yaw_error;

            i_error += YAW_KI * yaw_error * dt;
            if (i_error > 300.0f) i_error = 300.0f;
            if (i_error < -300.0f) i_error = -300.0f;

            g_ctrl_state.pid_p_out = p_out;
            g_ctrl_state.pid_d_out = d_out;
            g_ctrl_state.pid_i_out = i_error;

            float pid_out = p_out + d_out + i_error;
            if (fabsf(yaw_error) < 2.0f) {
                pid_out = 0.0f;
            }

            int16_t ang_pwm = (int16_t)pid_out;
            if (ang_pwm > 500)  ang_pwm = 500;
            if (ang_pwm < -500) ang_pwm = -500;

            g_ctrl_state.motor_left_pwm  = -ang_pwm;
            g_ctrl_state.motor_right_pwm = ang_pwm;

            Motor_ApplyCmd(&(RobotCmd_t){
                .linear_vel  = 0,
                .angular_vel = ang_pwm,
            });
        }
    }
}
