# 工具集

## 概述

项目辅助工具，提供固件烧录、数据处理等便捷功能。

---

## 工具列表

### `flash_tool.py`

STM32 固件烧录辅助脚本。

**功能**：
- 通过串口将固件发送到 Bootloader
- 自动计算 CRC16-CCITT 校验和
- 支持自定义波特率、串口、文件路径

**用法**：

```bash
python tools/flash_tool.py <固件.bin> --port COM3 --baud 115200
```

**参数**：

| 参数 | 说明 |
|------|------|
| `固件.bin` | 待烧录的二进制固件文件 |
| `--port` | 串口号（默认：自动扫描） |
| `--baud` | 波特率（默认：115200） |

---

### `parse_h5.py`

HDF5 数据文件解析脚本，用于读取导出的 `.h5` 数据文件。

**用法**：

```bash
pip install h5py numpy
python tools/parse_h5.py
```

---

### `serial_helper.exe`

Windows 串口调试工具，免安装直接运行。支持自定义波特率、HEX 显示/发送、数据保存。

---

## 依赖

```bash
pip install pyserial
```

---

**文档版本**：V1.1  
**最后更新**：2026年5月7日
