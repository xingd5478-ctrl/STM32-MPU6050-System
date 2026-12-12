#include "mpu6050_imu_cpp/frame_parser.hpp"

#include <cmath>
#include <cstring>

namespace mpu6050_imu
{
namespace
{

// 帧头 → (总长, CRC 覆盖长度)。只处理本项目实际会出现的 0xBADD。
constexpr int kSync0 = 0xBA;
constexpr int kSync1 = 0xDD;
constexpr std::size_t kBaddLen = 40;
constexpr std::size_t kBaddCrcLen = 38;

inline int16_t read_i16(const uint8_t * p)
{
  // 显式小端解析，避免依赖主机字节序（x86/ARM 都是小端，但别赌）
  return static_cast<int16_t>(static_cast<uint16_t>(p[0]) |
                              (static_cast<uint16_t>(p[1]) << 8));
}

inline uint16_t read_u16(const uint8_t * p)
{
  return static_cast<uint16_t>(static_cast<uint16_t>(p[0]) |
                               (static_cast<uint16_t>(p[1]) << 8));
}

}  // namespace

uint16_t crc16_ccitt(const uint8_t * data, std::size_t len)
{
  uint16_t crc = 0xFFFF;
  for (std::size_t i = 0; i < len; ++i) {
    crc ^= static_cast<uint16_t>(data[i]) << 8;
    for (int b = 0; b < 8; ++b) {
      if (crc & 0x8000) {
        crc = static_cast<uint16_t>((crc << 1) ^ 0x1021);
      } else {
        crc = static_cast<uint16_t>(crc << 1);
      }
    }
  }
  return crc;
}

double BaddFrame::accel_norm_g() const
{
  const double x = ax_g(), y = ay_g(), z = az_g();
  return std::sqrt(x * x + y * y + z * z);
}

FrameParser::FrameParser(std::size_t capacity)
: ring_(capacity > 64 ? capacity : 64)
{
}

void FrameParser::reset()
{
  head_ = 0;
  size_ = 0;
  pending_.clear();
  pending_idx_ = 0;
  stats_ = ParserStats{};
}

void FrameParser::drop(std::size_t n)
{
  if (n >= size_) {
    head_ = 0;
    size_ = 0;
    return;
  }
  head_ = (head_ + n) % ring_.size();
  size_ -= n;
}

void FrameParser::feed(const uint8_t * data, std::size_t len)
{
  for (std::size_t i = 0; i < len; ++i) {
    if (size_ == ring_.size()) {
      // 缓冲满：丢最老的一字节并记账，绝不无限增长
      head_ = (head_ + 1) % ring_.size();
      --size_;
      ++stats_.overflow_bytes;
    }
    ring_[(head_ + size_) % ring_.size()] = data[i];
    ++size_;
  }
  parse_available();
}

int FrameParser::find_sync() const
{
  for (std::size_t i = 0; i + 1 < size_; ++i) {
    if (at(i) == kSync0 && at(i + 1) == kSync1) {
      return static_cast<int>(i);
    }
  }
  return -1;
}

void FrameParser::parse_available()
{
  uint8_t frame[kBaddLen];

  while (size_ >= 2) {
    const int sync = find_sync();
    if (sync < 0) {
      // 没有帧头，保留最后 1 字节（可能是 0xBA 的前半）
      const std::size_t keep = 1;
      const std::size_t drop_n = size_ > keep ? size_ - keep : 0;
      if (drop_n == 0) {break;}
      stats_.dropped_bytes += drop_n;
      drop(drop_n);
      break;
    }
    if (sync > 0) {
      stats_.dropped_bytes += static_cast<std::size_t>(sync);
      ++stats_.resyncs;
      drop(static_cast<std::size_t>(sync));
      if (size_ < 2) {break;}
    }

    if (size_ < kBaddLen) {break;}  // 半包，等更多数据

    for (std::size_t i = 0; i < kBaddLen; ++i) {frame[i] = at(i);}

    const uint16_t calc = crc16_ccitt(frame, kBaddCrcLen);
    const uint16_t stored = read_u16(frame + kBaddCrcLen);
    if (calc != stored) {
      ++stats_.crc_errors;
      drop(1);                       // 只丢 1 字节，重新找同步
      continue;
    }

    BaddFrame f{};
    f.seq = frame[2];
    f.current_yaw_d10 = read_i16(frame + 3);
    f.target_yaw_d10 = read_i16(frame + 5);
    f.motor_left = read_i16(frame + 7);
    f.motor_right = read_i16(frame + 9);
    f.ax = read_i16(frame + 11);
    f.ay = read_i16(frame + 13);
    f.az = read_i16(frame + 15);
    f.gx = read_i16(frame + 17);
    f.gy = read_i16(frame + 19);
    f.gz = read_i16(frame + 21);
    f.emergency_stop = frame[23];
    f.heading_mode = frame[24];
    f.last_cmd_id = frame[25];
    f.acq_time_x10 = read_u16(frame + 26);
    f.missed_cycles = frame[28];
    f.version = frame[29];
    f.gyro_yaw_d10 = read_i16(frame + 30);
    f.mag_heading_d10 = read_i16(frame + 32);
    f.kf_gain_x1000 = read_u16(frame + 34);
    f.kf_updated = frame[36];
    f.q_mult_x10 = frame[37];

    pending_.push_back(f);
    ++stats_.frames;
    drop(kBaddLen);
  }
}

bool FrameParser::pop(BaddFrame & out)
{
  if (pending_idx_ >= pending_.size()) {
    // 队列已消费完，回收内存，避免长期运行单调增长
    if (!pending_.empty()) {
      pending_.clear();
      pending_idx_ = 0;
    }
    return false;
  }
  out = pending_[pending_idx_++];
  return true;
}

}  // namespace mpu6050_imu
