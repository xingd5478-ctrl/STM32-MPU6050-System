// 帧解析器单元测试（纯标准库，不需要 ROS / gtest）
//
//   g++ -std=c++17 -O2 -I include src/frame_parser.cpp test/test_frame_parser.cpp -o test_frame_parser
//   ./test_frame_parser
//
// 返回 0 表示全部通过。

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "mpu6050_imu_cpp/frame_parser.hpp"

namespace
{

int g_failed = 0;
int g_passed = 0;

#define CHECK(cond) \
  do { \
    if (cond) { ++g_passed; } \
    else { ++g_failed; std::printf("  [FAIL] %s:%d  %s\n", __FILE__, __LINE__, #cond); } \
  } while (0)

#define CHECK_NEAR(a, b, tol) \
  do { \
    const double _a = (a), _b = (b); \
    if ((_a - _b) <= (tol) && (_b - _a) <= (tol)) { ++g_passed; } \
    else { ++g_failed; std::printf("  [FAIL] %s:%d  %s=%.6f vs %.6f\n", __FILE__, __LINE__, #a, _a, _b); } \
  } while (0)

/// 按固件布局编码一帧（含正确 CRC），用于构造测试输入
std::vector<uint8_t> encode_badd(
  uint8_t seq, int16_t yaw_d10, int16_t gyro_yaw_d10, int16_t mag_d10,
  int16_t ax, int16_t ay, int16_t az,
  int16_t gx, int16_t gy, int16_t gz,
  uint16_t kf_gain_x1000 = 500, uint8_t flags = 1)
{
  std::vector<uint8_t> b(40, 0);
  b[0] = 0xBA;
  b[1] = 0xDD;
  b[2] = seq;
  auto put16 = [&](std::size_t off, uint16_t v) {
      b[off] = static_cast<uint8_t>(v & 0xFF);
      b[off + 1] = static_cast<uint8_t>((v >> 8) & 0xFF);
    };
  put16(3, static_cast<uint16_t>(yaw_d10));
  put16(5, 0);
  put16(7, 0);
  put16(9, 0);
  put16(11, static_cast<uint16_t>(ax));
  put16(13, static_cast<uint16_t>(ay));
  put16(15, static_cast<uint16_t>(az));
  put16(17, static_cast<uint16_t>(gx));
  put16(19, static_cast<uint16_t>(gy));
  put16(21, static_cast<uint16_t>(gz));
  b[23] = 0;
  b[24] = 0;
  b[25] = 0;
  put16(26, 24120);
  b[28] = 0;
  b[29] = 0x01;
  put16(30, static_cast<uint16_t>(gyro_yaw_d10));
  put16(32, static_cast<uint16_t>(mag_d10));
  put16(34, kf_gain_x1000);
  b[36] = flags;
  b[37] = 10;
  put16(38, mpu6050_imu::crc16_ccitt(b.data(), 38));
  return b;
}

void test_crc()
{
  std::printf("[1] CRC16 标准校验值\n");
  const char * s = "123456789";
  CHECK(mpu6050_imu::crc16_ccitt(reinterpret_cast<const uint8_t *>(s), 9) == 0x29B1);
}

void test_roundtrip()
{
  std::printf("[2] 单帧编解码往返\n");
  const auto frame = encode_badd(0x5A, -1234, -1200, 450, 100, -200, 16384, -11, 22, -33, 612);
  mpu6050_imu::FrameParser parser;
  parser.feed(frame.data(), frame.size());

  mpu6050_imu::BaddFrame f{};
  CHECK(parser.pop(f));
  CHECK(f.seq == 0x5A);
  CHECK_NEAR(f.yaw_deg(), -123.4, 1e-9);
  CHECK(f.ax == 100 && f.ay == -200 && f.az == 16384);
  CHECK(f.gx == -11 && f.gy == 22 && f.gz == -33);
  CHECK_NEAR(f.mag_heading_deg(), 45.0, 1e-9);
  CHECK_NEAR(f.kf_gain(), 0.612, 1e-9);
  CHECK(f.version == 0x01);
  CHECK(!parser.pop(f));           // 只有一帧
  CHECK(parser.stats().frames == 1);
  CHECK(parser.stats().crc_errors == 0);
}

void test_fragmented()
{
  std::printf("[3] 逐字节喂入（半包）\n");
  std::vector<uint8_t> stream;
  for (int i = 0; i < 5; ++i) {
    const auto f = encode_badd(static_cast<uint8_t>(i), 100 * i, 0, 0, 0, 0, 16384, 0, 0, 0);
    stream.insert(stream.end(), f.begin(), f.end());
  }
  mpu6050_imu::FrameParser parser;
  for (uint8_t byte : stream) {parser.feed(&byte, 1);}

  int n = 0;
  mpu6050_imu::BaddFrame f{};
  while (parser.pop(f)) {
    CHECK(f.seq == static_cast<uint8_t>(n));
    ++n;
  }
  CHECK(n == 5);
  CHECK(parser.stats().crc_errors == 0);
}

void test_sticky()
{
  std::printf("[4] 一次性喂 3 帧（粘包）\n");
  std::vector<uint8_t> stream;
  for (int i = 10; i < 13; ++i) {
    const auto f = encode_badd(static_cast<uint8_t>(i), 0, 0, 0, 0, 0, 16384, 0, 0, 0);
    stream.insert(stream.end(), f.begin(), f.end());
  }
  mpu6050_imu::FrameParser parser;
  parser.feed(stream.data(), stream.size());

  int n = 0;
  mpu6050_imu::BaddFrame f{};
  while (parser.pop(f)) {
    CHECK(f.seq == static_cast<uint8_t>(10 + n));
    ++n;
  }
  CHECK(n == 3);
}

void test_garbage_resync()
{
  std::printf("[5] 帧头前有垃圾数据\n");
  const uint8_t junk[] = {0x00, 0x11, 0x22, 'g', 'a', 'r', 'b', 'a', 'g', 'e'};
  const auto good = encode_badd(42, 0, 0, 0, 0, 0, 16384, 0, 0, 0);

  mpu6050_imu::FrameParser parser;
  parser.feed(junk, sizeof(junk));
  parser.feed(good.data(), good.size());

  mpu6050_imu::BaddFrame f{};
  CHECK(parser.pop(f));
  CHECK(f.seq == 42);
  CHECK(parser.stats().dropped_bytes >= sizeof(junk));
}

void test_crc_corruption()
{
  std::printf("[6] 中间一帧 CRC 损坏，后续帧仍能解析\n");
  const auto a = encode_badd(1, 0, 0, 0, 0, 0, 16384, 0, 0, 0);
  auto bad = encode_badd(2, 0, 0, 0, 0, 0, 16384, 0, 0, 0);
  bad[5] ^= 0xFF;                  // 破坏载荷，CRC 不再匹配
  const auto c = encode_badd(3, 0, 0, 0, 0, 0, 16384, 0, 0, 0);

  std::vector<uint8_t> stream;
  stream.insert(stream.end(), a.begin(), a.end());
  stream.insert(stream.end(), bad.begin(), bad.end());
  stream.insert(stream.end(), c.begin(), c.end());

  mpu6050_imu::FrameParser parser;
  parser.feed(stream.data(), stream.size());

  int n = 0;
  uint8_t seqs[8] = {0};
  mpu6050_imu::BaddFrame f{};
  while (parser.pop(f)) {seqs[n++] = f.seq;}
  CHECK(n == 2);
  CHECK(seqs[0] == 1 && seqs[1] == 3);
  CHECK(parser.stats().crc_errors >= 1);
}

void test_no_overflow_growth()
{
  std::printf("[7] 大量垃圾输入不会撑爆缓冲\n");
  mpu6050_imu::FrameParser parser(256);
  std::vector<uint8_t> junk(64, 0x01);
  for (int i = 0; i < 100; ++i) {parser.feed(junk.data(), junk.size());}
  CHECK(parser.buffered() <= 256);
}

void test_accel_norm()
{
  std::printf("[8] 加速度模长换算\n");
  const auto frame = encode_badd(0, 0, 0, 0, 0, 0, 16384, 0, 0, 0);
  mpu6050_imu::FrameParser parser;
  parser.feed(frame.data(), frame.size());
  mpu6050_imu::BaddFrame f{};
  CHECK(parser.pop(f));
  CHECK_NEAR(f.accel_norm_g(), 1.0, 1e-6);
}

}  // namespace

int main()
{
  std::printf("=== mpu6050_imu_cpp frame_parser 测试 ===\n");
  test_crc();
  test_roundtrip();
  test_fragmented();
  test_sticky();
  test_garbage_resync();
  test_crc_corruption();
  test_no_overflow_growth();
  test_accel_norm();

  std::printf("----------------------------------------\n");
  std::printf("%s  通过 %d 项，失败 %d 项\n",
    g_failed == 0 ? "[PASS]" : "[FAIL]", g_passed, g_failed);
  return g_failed == 0 ? 0 : 1;
}
