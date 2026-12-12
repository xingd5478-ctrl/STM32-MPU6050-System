// ROS2 节点（C++ / rclcpp）：把 0xBADD 遥测帧转成 sensor_msgs/Imu
//
// 与 Python 版 imu_node.py 行为一致，区别是：
//   * 解析走 C++ 环形缓冲实现（frame_parser.hpp），无 GIL、无对象分配抖动
//   * 串口用 termios 直接配置（Linux 系统调用层），不依赖 pyserial
//
// 用法：
//   ros2 run mpu6050_imu_cpp imu_node_cpp --ros-args -p source:=synthetic
//   ros2 run mpu6050_imu_cpp imu_node_cpp --ros-args -p source:=serial -p port:=/dev/ttyUSB0

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <functional>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

#include "rclcpp/rclcpp.hpp"
#include "sensor_msgs/msg/imu.hpp"

#include "mpu6050_imu_cpp/frame_parser.hpp"

#ifdef __linux__
#include <fcntl.h>
#include <termios.h>
#include <unistd.h>
#include <cerrno>
#endif

namespace
{

constexpr double kPi = 3.14159265358979323846;
constexpr double kDeg2Rad = kPi / 180.0;

struct Quat
{
  double x, y, z, w;
};

/// 欧拉角(ZYX) → 四元数
Quat quat_from_euler(double roll, double pitch, double yaw)
{
  const double cr = std::cos(roll * 0.5), sr = std::sin(roll * 0.5);
  const double cp = std::cos(pitch * 0.5), sp = std::sin(pitch * 0.5);
  const double cy = std::cos(yaw * 0.5), sy = std::sin(yaw * 0.5);
  return Quat{
    sr * cp * cy - cr * sp * sy,
    cr * sp * cy + sr * cp * sy,
    cr * cp * sy - sr * sp * cy,
    cr * cp * cy + sr * sp * sy,
  };
}

/// 用加速度计求横滚/俯仰（准静态假设）：比力 = R^T·[0,0,1]g
void tilt_from_accel(double ax, double ay, double az, double & roll, double & pitch)
{
  roll = std::atan2(ay, az);
  pitch = std::atan2(-ax, std::sqrt(ay * ay + az * az));
}

double wrap_deg(double a)
{
  return std::fmod(std::fmod(a + 180.0, 360.0) + 360.0, 360.0) - 180.0;
}

/// 串口封装（仅 Linux）。打不开就抛 std::runtime_error
class SerialPort
{
public:
  SerialPort(const std::string & device, int baud)
  {
#ifdef __linux__
    fd_ = ::open(device.c_str(), O_RDWR | O_NOCTTY | O_NONBLOCK);
    if (fd_ < 0) {
      throw std::runtime_error("打不开串口 " + device + ": " + std::strerror(errno));
    }

    struct termios tio;
    std::memset(&tio, 0, sizeof(tio));
    if (::tcgetattr(fd_, &tio) != 0) {
      throw std::runtime_error("tcgetattr 失败");
    }
    ::cfmakeraw(&tio);
    tio.c_cflag |= (CLOCAL | CREAD);
    tio.c_cflag &= ~CRTSCTS;
    tio.c_cc[VMIN] = 0;
    tio.c_cc[VTIME] = 0;

    speed_t speed = B460800;
    if (baud != 460800) {
      switch (baud) {
        case 115200: speed = B115200; break;
#ifdef B921600
        case 921600: speed = B921600; break;
#endif
        default: speed = B460800; break;
      }
    }
    ::cfsetispeed(&tio, speed);
    ::cfsetospeed(&tio, speed);
    if (::tcsetattr(fd_, TCSANOW, &tio) != 0) {
      throw std::runtime_error("tcsetattr 失败");
    }
    ::tcflush(fd_, TCIFLUSH);
#else
    (void)device;
    (void)baud;
    throw std::runtime_error("当前平台不支持 termios 串口，请用 source:=synthetic");
#endif
  }

  ~SerialPort()
  {
#ifdef __linux__
    if (fd_ >= 0) {::close(fd_);}
#endif
  }

  /// 读最多 len 字节；返回实际读到的字节数（非阻塞）
  std::size_t read(uint8_t * buf, std::size_t len)
  {
#ifdef __linux__
    const ssize_t n = ::read(fd_, buf, len);
    return n > 0 ? static_cast<std::size_t>(n) : 0;
#else
    (void)buf;
    (void)len;
    return 0;
#endif
  }

private:
#ifdef __linux__
  int fd_{-1};
#endif
};

}  // namespace

namespace mpu6050_imu
{

class ImuNodeCpp : public rclcpp::Node
{
public:
  ImuNodeCpp()
  : rclcpp::Node("mpu6050_imu_cpp_node")
  {
    port_ = this->declare_parameter<std::string>("port", "/dev/ttyUSB0");
    baud_ = this->declare_parameter<int>("baud", 460800);
    frame_id_ = this->declare_parameter<std::string>("frame_id", "imu_link");
    source_ = this->declare_parameter<std::string>("source", "synthetic");
    publish_raw_ = this->declare_parameter<bool>("publish_raw", true);
    rate_hz_ = this->declare_parameter<double>("rate", 100.0);

    rclcpp::QoS qos(rclcpp::KeepLast(50));
    qos.best_effort();

    pub_data_ = this->create_publisher<sensor_msgs::msg::Imu>("imu/data", qos);
    pub_raw_ = this->create_publisher<sensor_msgs::msg::Imu>("imu/data_raw", qos);

    if (source_ == "serial") {
      serial_ = std::make_unique<SerialPort>(port_, baud_);
      RCLCPP_INFO(this->get_logger(), "串口 %s @ %d 已打开", port_.c_str(), baud_);
    } else {
      RCLCPP_INFO(this->get_logger(), "数据源: synthetic（无硬件演示）");
    }

    // 200 Hz 轮询：串口读取和发布都在这个回调里，单线程无锁
    timer_ = this->create_wall_timer(
      std::chrono::milliseconds(5),
      std::bind(&ImuNodeCpp::on_timer, this));
  }

private:
  void on_timer()
  {
    if (source_ == "serial") {
      uint8_t buf[512];
      const std::size_t n = serial_->read(buf, sizeof(buf));
      if (n > 0) {
        parser_.feed(buf, n);
        drain();
      }
    } else {
      make_synthetic();
      drain();
    }
  }

  void drain()
  {
    BaddFrame f{};
    while (parser_.pop(f)) {
      publish(f);
    }
  }

  void publish(const BaddFrame & f)
  {
    const double ax = f.ax_g(), ay = f.ay_g(), az = f.az_g();

    sensor_msgs::msg::Imu msg;
    msg.header.stamp = this->now();
    msg.header.frame_id = frame_id_;

    msg.linear_acceleration.x = ax * kGravity;
    msg.linear_acceleration.y = ay * kGravity;
    msg.linear_acceleration.z = az * kGravity;
    msg.angular_velocity.x = f.gx_dps() * kDeg2Rad;
    msg.angular_velocity.y = f.gy_dps() * kDeg2Rad;
    msg.angular_velocity.z = f.gz_dps() * kDeg2Rad;

    const double g_var = std::pow(0.02 * kDeg2Rad, 2.0);
    msg.angular_velocity_covariance.fill(0.0);
    msg.angular_velocity_covariance[0] = g_var;
    msg.angular_velocity_covariance[4] = g_var;
    msg.angular_velocity_covariance[8] = g_var;

    const double a_var = std::pow(0.002 * kGravity, 2.0);
    msg.linear_acceleration_covariance.fill(0.0);
    msg.linear_acceleration_covariance[0] = a_var;
    msg.linear_acceleration_covariance[4] = a_var;
    msg.linear_acceleration_covariance[8] = a_var;

    // ---- raw：不提供姿态，按 REP-145 置 -1 ----
    msg.orientation_covariance.fill(0.0);
    msg.orientation_covariance[0] = -1.0;
    if (publish_raw_) {
      pub_raw_->publish(msg);
    }

    // ---- data：横滚/俯仰由加计解算，偏航用 MCU 卡尔曼输出 ----
    double roll = 0.0, pitch = 0.0;
    tilt_from_accel(ax, ay, az, roll, pitch);
    const double yaw = wrap_deg(f.yaw_deg()) * kDeg2Rad;
    const Quat q = quat_from_euler(roll, pitch, yaw);

    msg.orientation.x = q.x;
    msg.orientation.y = q.y;
    msg.orientation.z = q.z;
    msg.orientation.w = q.w;

    const double tilt_var = std::pow(1.0 * kDeg2Rad, 2.0);
    const double yaw_var = std::pow(1.0 * kDeg2Rad, 2.0);
    msg.orientation_covariance.fill(0.0);
    msg.orientation_covariance[0] = tilt_var;
    msg.orientation_covariance[4] = tilt_var;
    msg.orientation_covariance[8] = yaw_var;
    pub_data_->publish(msg);

    ++published_;
  }

  /// 无硬件时的合成信号：俯仰/横滚正弦摆动 + 偏航慢转
  void make_synthetic()
  {
    const double t = static_cast<double>(++sample_) / rate_hz_;
    const double pitch_deg = 10.0 * std::sin(0.6 * t);
    const double roll_deg = 6.0 * std::sin(0.9 * t + 0.7);

    const double r = roll_deg * kDeg2Rad;
    const double p = pitch_deg * kDeg2Rad;
    const double ax = -std::sin(p);
    const double ay = std::sin(r) * std::cos(p);
    const double az = std::cos(r) * std::cos(p);

    std::vector<uint8_t> frame(40, 0);
    frame[0] = 0xBA;
    frame[1] = 0xDD;
    frame[2] = static_cast<uint8_t>(sample_ & 0xFF);
    auto put16 = [&](std::size_t off, uint16_t v) {
        frame[off] = static_cast<uint8_t>(v & 0xFF);
        frame[off + 1] = static_cast<uint8_t>((v >> 8) & 0xFF);
      };
    put16(3, static_cast<uint16_t>(static_cast<int16_t>(45.0 * std::sin(0.08 * t) * 10.0)));
    put16(11, static_cast<uint16_t>(static_cast<int16_t>(ax * kAccelLsbPerG)));
    put16(13, static_cast<uint16_t>(static_cast<int16_t>(ay * kAccelLsbPerG)));
    put16(15, static_cast<uint16_t>(static_cast<int16_t>(az * kAccelLsbPerG)));
    put16(17, static_cast<uint16_t>(static_cast<int16_t>(6.0 * std::cos(0.9 * t + 0.7) * 0.9 * kGyroLsbPerDps)));
    put16(19, static_cast<uint16_t>(static_cast<int16_t>(10.0 * std::cos(0.6 * t) * 0.6 * kGyroLsbPerDps)));
    put16(21, static_cast<uint16_t>(static_cast<int16_t>(45.0 * 0.08 * std::cos(0.08 * t) * kGyroLsbPerDps)));
    frame[29] = 0x01;
    put16(26, 24120);
    put16(34, 500);
    frame[36] = 1;
    frame[37] = 10;
    put16(38, crc16_ccitt(frame.data(), 38));

    parser_.feed(frame.data(), frame.size());
  }

  std::string port_, frame_id_, source_;
  int baud_{460800};
  bool publish_raw_{true};
  double rate_hz_{100.0};

  FrameParser parser_;
  std::unique_ptr<SerialPort> serial_;
  rclcpp::Publisher<sensor_msgs::msg::Imu>::SharedPtr pub_data_;
  rclcpp::Publisher<sensor_msgs::msg::Imu>::SharedPtr pub_raw_;
  rclcpp::TimerBase::SharedPtr timer_;

  uint64_t published_{0};
  uint64_t sample_{0};
};

}  // namespace mpu6050_imu

int main(int argc, char ** argv)
{
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<mpu6050_imu::ImuNodeCpp>());
  rclcpp::shutdown();
  return 0;
}
