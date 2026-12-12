// 离线帧解析 CLI —— 不依赖 ROS，可直接用 g++ 编译
//
//   g++ -std=c++17 -O2 -I include src/frame_parser.cpp tools/frame_dump.cpp -o frame_dump
//   ./frame_dump imu_real_60s.bin out.csv
//
// 输出 CSV 列与 Python 版 tools/dump_frames.py 完全一致，便于逐字节比对。

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cmath>
#include <string>
#include <vector>

#include "mpu6050_imu_cpp/frame_parser.hpp"

namespace
{

std::vector<uint8_t> read_file(const char * path)
{
  std::vector<uint8_t> data;
  std::FILE * fp = std::fopen(path, "rb");
  if (fp == nullptr) {
    std::fprintf(stderr, "打不开 %s\n", path);
    return data;
  }
  std::fseek(fp, 0, SEEK_END);
  const long n = std::ftell(fp);
  std::fseek(fp, 0, SEEK_SET);
  if (n > 0) {
    data.resize(static_cast<std::size_t>(n));
    const std::size_t got = std::fread(data.data(), 1, data.size(), fp);
    data.resize(got);
  }
  std::fclose(fp);
  return data;
}

}  // namespace

int main(int argc, char ** argv)
{
  if (argc < 2) {
    std::fprintf(stderr,
      "用法: %s <input.bin> [output.csv]\n"
      "  解析 0xBADD 遥测帧，可输出 CSV 用于与 Python 实现比对\n", argv[0]);
    return 2;
  }

  const std::vector<uint8_t> raw = read_file(argv[1]);
  if (raw.empty()) {return 1;}

  mpu6050_imu::FrameParser parser;
  std::FILE * out = nullptr;
  if (argc >= 3) {
    out = std::fopen(argv[2], "w");
    if (out == nullptr) {
      std::fprintf(stderr, "写不了 %s\n", argv[2]);
      return 1;
    }
    std::fprintf(out,
      "idx,seq,yaw_deg,gyro_yaw_deg,mag_heading_deg,ax,ay,az,gx,gy,gz,kf_gain,acq_us\n");
  }

  std::size_t idx = 0;
  double norm_sum = 0.0;
  double norm_min = 1e9, norm_max = -1e9;

  // 按 1 KB 切片喂入：模拟真实串口流，同时验证「大块输入也不会丢数据」
  constexpr std::size_t kChunk = 1024;
  mpu6050_imu::BaddFrame f{};
  for (std::size_t off = 0; off < raw.size(); off += kChunk) {
    const std::size_t n = std::min(kChunk, raw.size() - off);
    parser.feed(raw.data() + off, n);

    while (parser.pop(f)) {
      const double norm = f.accel_norm_g();
      norm_sum += norm;
      norm_min = std::min(norm_min, norm);
      norm_max = std::max(norm_max, norm);
      if (out != nullptr) {
        std::fprintf(out,
          "%zu,%u,%.1f,%.1f,%.1f,%d,%d,%d,%d,%d,%d,%.3f,%.1f\n",
          idx, f.seq, f.yaw_deg(), f.gyro_yaw_deg(), f.mag_heading_deg(),
          f.ax, f.ay, f.az, f.gx, f.gy, f.gz, f.kf_gain(), f.acq_time_x10 / 10.0);
      }
      ++idx;
    }
  }
  if (out != nullptr) {std::fclose(out);}

  const auto & st = parser.stats();
  std::printf("bytes=%zu  frames=%llu  crc_errors=%llu  resyncs=%llu  dropped=%llu  overflow=%llu\n",
    raw.size(),
    static_cast<unsigned long long>(st.frames),
    static_cast<unsigned long long>(st.crc_errors),
    static_cast<unsigned long long>(st.resyncs),
    static_cast<unsigned long long>(st.dropped_bytes),
    static_cast<unsigned long long>(st.overflow_bytes));
  if (idx > 0) {
    std::printf("|a| mean=%.4f g  range=[%.4f, %.4f]  时长≈%.2f s @100Hz\n",
      norm_sum / static_cast<double>(idx), norm_min, norm_max,
      static_cast<double>(idx) / 100.0);
  }
  return 0;
}
