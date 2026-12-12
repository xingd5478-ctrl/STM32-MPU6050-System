// 40 字节遥测帧解析器（纯 C++17，不依赖 ROS）
//
// 与 Python 实现（mpu6050_imu/protocol.py）逐字节等价：
//   [0-1] 0xBA 0xDD   [2] seq
//   [3-4] current_yaw (int16, 0.1°)   [5-6] target_yaw
//   [7-8] motor_left                  [9-10] motor_right
//   [11-16] ax ay az (int16 raw LSB)  [17-22] gx gy gz
//   [23] estop [24] heading_mode [25] last_cmd_id
//   [26-27] acq_time*10 (uint16)  [28] missed  [29] ver
//   [30-31] gyro_yaw  [32-33] mag_heading  [34-35] kf_gain*1000
//   [36] kf_updated  [37] q_mult*10
//   [38-39] CRC16-CCITT (poly 0x1021, init 0xFFFF)，小端存放
//
// 设计要点：
//   * 内部是固定容量**环形缓冲区**，高频数据流下不重新分配内存
//   * 半包等待、粘包切分、帧头错位重同步、CRC 损坏恢复都覆盖
//   * 纯标准库，可在没有 ROS 的环境单独编译和测试

#ifndef MPU6050_IMU_CPP__FRAME_PARSER_HPP_
#define MPU6050_IMU_CPP__FRAME_PARSER_HPP_

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <vector>

namespace mpu6050_imu
{

// 物理量换算
constexpr double kAccelLsbPerG = 16384.0;    // ±2 g
constexpr double kGyroLsbPerDps = 131.0;     // ±250 °/s
constexpr double kGravity = 9.80665;         // m/s²

/// CRC16-CCITT：poly=0x1021, init=0xFFFF, 不做反射，与固件 data_protocol.c 一致
uint16_t crc16_ccitt(const uint8_t * data, std::size_t len);

/// 一帧 0xBADD 遥测
struct BaddFrame
{
  uint8_t seq{0};
  int16_t current_yaw_d10{0};
  int16_t target_yaw_d10{0};
  int16_t motor_left{0};
  int16_t motor_right{0};
  int16_t ax{0}, ay{0}, az{0};
  int16_t gx{0}, gy{0}, gz{0};
  uint8_t emergency_stop{0};
  uint8_t heading_mode{0};
  uint8_t last_cmd_id{0};
  uint16_t acq_time_x10{0};
  uint8_t missed_cycles{0};
  uint8_t version{0};
  int16_t gyro_yaw_d10{0};
  int16_t mag_heading_d10{0};
  uint16_t kf_gain_x1000{0};
  uint8_t kf_updated{0};
  uint8_t q_mult_x10{0};

  // ---- 物理量 ----
  double yaw_deg() const {return current_yaw_d10 / 10.0;}
  double gyro_yaw_deg() const {return gyro_yaw_d10 / 10.0;}
  double mag_heading_deg() const {return mag_heading_d10 / 10.0;}
  double kf_gain() const {return kf_gain_x1000 / 1000.0;}
  double ax_g() const {return ax / kAccelLsbPerG;}
  double ay_g() const {return ay / kAccelLsbPerG;}
  double az_g() const {return az / kAccelLsbPerG;}
  double gx_dps() const {return gx / kGyroLsbPerDps;}
  double gy_dps() const {return gy / kGyroLsbPerDps;}
  double gz_dps() const {return gz / kGyroLsbPerDps;}

  /// 加速度模长（g）。静止时应接近 1.0，偏离说明有标定残差或在运动
  double accel_norm_g() const;
};

/// 解析统计
struct ParserStats
{
  uint64_t frames{0};
  uint64_t crc_errors{0};
  uint64_t resyncs{0};
  uint64_t dropped_bytes{0};
  uint64_t overflow_bytes{0};
};

/// 增量式帧解析器：喂任意长度的字节块，取出完整帧
class FrameParser
{
public:
  explicit FrameParser(std::size_t capacity = 4096);

  /// 喂入一段字节流。可任意切分（半包/粘包都能处理）
  void feed(const uint8_t * data, std::size_t len);

  /// 取出一个已解析的帧；队列空返回 false
  bool pop(BaddFrame & out);

  std::size_t buffered() const {return size_;}
  const ParserStats & stats() const {return stats_;}
  void reset();

private:
  void parse_available();
  int find_sync() const;
  uint8_t at(std::size_t i) const {return ring_[(head_ + i) % ring_.size()];}
  void drop(std::size_t n);

  std::vector<uint8_t> ring_;
  std::size_t head_{0};
  std::size_t size_{0};

  std::vector<BaddFrame> pending_;
  std::size_t pending_idx_{0};
  ParserStats stats_{};
};

}  // namespace mpu6050_imu

#endif  // MPU6050_IMU_CPP__FRAME_PARSER_HPP_
