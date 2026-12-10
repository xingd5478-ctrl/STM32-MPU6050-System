# -*- coding: utf-8 -*-
"""按 GB 规范生成 4 张电气图（DXF + PDF/PNG 预览）
DQ-01 电源与主控原理图
DQ-02 通信与调试接口
DQ-03 端子接线图
DQ-04 电缆表/端子表
"""
import os
import ezdxf
from ezdxf.enums import TextEntityAlignment

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
os.makedirs(OUT, exist_ok=True)

A3_W, A3_H = 420.0, 297.0
LEFT, BOT, RIGHT, TOP = 25.0, 5.0, 415.0, 292.0
FONT = "txt.shx"
BIGFONT = "gbcbig.shx"


def new_doc():
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4
    doc.styles.add("CN", font=FONT)
    doc.styles.get("CN").dxf.bigfont = BIGFONT
    for name, lw in (("FRAME", 70), ("POWER", 50), ("SIGNAL", 25), ("TEXT", 18), ("TABLE", 25)):
        doc.layers.add(name, color=250, lineweight=lw)
    return doc


def rect(msp, x1, y1, x2, y2, layer="FRAME"):
    msp.add_lwpolyline([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], close=True,
                       dxfattribs={"layer": layer})


def line(msp, pts, layer="SIGNAL"):
    msp.add_lwpolyline(pts, dxfattribs={"layer": layer})


def text(msp, s, x, y, h=3.2, layer="TEXT", align=TextEntityAlignment.LEFT):
    t = msp.add_text(s, height=h,
                     dxfattribs={"layer": layer, "style": "CN", "color": 250})
    t.set_placement((x, y), align=align)
    return t


def cap(msp, x, y, lbl):
    line(msp, [(x, y), (x, y + 6)], "SIGNAL")
    line(msp, [(x - 3, y + 6), (x + 3, y + 6)], "SIGNAL")
    line(msp, [(x - 3, y + 9), (x + 3, y + 9)], "SIGNAL")
    line(msp, [(x, y + 9), (x, y + 16)], "SIGNAL")
    text(msp, lbl, x - 7, y - 6, 2.4)


def gnd(msp, x, y):
    line(msp, [(x, y), (x, y - 6)], "SIGNAL")
    line(msp, [(x - 5, y - 6), (x + 5, y - 6)], "SIGNAL")
    line(msp, [(x - 3, y - 9), (x + 3, y - 9)], "SIGNAL")
    line(msp, [(x - 1, y - 12), (x + 1, y - 12)], "SIGNAL")


def frame_and_title(doc, sheet, name, dwg_no):
    msp = doc.modelspace()
    rect(msp, 0, 0, A3_W, A3_H)
    rect(msp, LEFT, BOT, RIGHT, TOP)
    x0, y0 = 235, 5
    rect(msp, x0, y0, x0 + 180, y0 + 56)
    for yy in (14, 28, 42):
        line(msp, [(x0, yy), (x0 + 180, yy)], "FRAME")
    line(msp, [(x0 + 80, 42), (x0 + 80, 56)], "FRAME")
    line(msp, [(x0 + 100, 0), (x0 + 100, 56)], "FRAME")
    # 第 1 行：图名/图号
    text(msp, "图名", x0 + 4, 48, 3.0)
    text(msp, name, x0 + 16, 47.5, 3.0)
    text(msp, "图号", x0 + 104, 48, 3.0)
    text(msp, dwg_no, x0 + 122, 47.5, 3.4)
    # 第 2 行
    text(msp, "比例", x0 + 4, 34, 3.0)
    text(msp, "不按比例", x0 + 16, 33.5, 3.0)
    text(msp, "设计", x0 + 104, 34, 3.0)
    text(msp, "邢栋", x0 + 122, 33.5, 3.0)
    # 第 3 行
    text(msp, "审核", x0 + 4, 20, 3.0)
    text(msp, "张培", x0 + 16, 19.5, 3.0)
    text(msp, "日期", x0 + 104, 20, 3.0)
    text(msp, "2026-11", x0 + 122, 19.5, 3.0)
    # 第 4 行
    text(msp, "单位", x0 + 4, 6, 3.0)
    text(msp, "天津中德应用技术大学", x0 + 16, 5.5, 2.2)
    text(msp, "共 4 张 第 %s 张" % sheet, x0 + 104, 6, 2.4)
    text(msp, "A3", 5, 289, 5)
    return msp


def pin_left(msp, x, y, label):
    line(msp, [(x - 8, y), (x, y)], "SIGNAL")
    text(msp, label, x + 2, y - 1.2, 2.6)


def pin_right(msp, x, y, label):
    line(msp, [(x, y), (x + 8, y)], "SIGNAL")
    text(msp, label, x - 1, y - 1.2, 2.6, align=TextEntityAlignment.RIGHT)


def sheet_dq01():
    doc = new_doc()
    msp = frame_and_title(doc, "1", "电源与主控电气原理图", "DQ-01")

    # ---- 电源链 ----
    rect(msp, 35, 215, 70, 255, "POWER")
    text(msp, "X1 电源输入", 37, 250, 3.0)
    text(msp, "1  +5V", 40, 242, 2.8)
    text(msp, "2  GND", 40, 235, 2.8)
    line(msp, [(70, 242), (78, 242)], "POWER")
    # 保险丝 F1
    rect(msp, 78, 238, 92, 246, "POWER")
    text(msp, "F1", 82, 249, 2.4)
    line(msp, [(92, 242), (100, 242)], "POWER")
    rect(msp, 100, 215, 140, 255, "POWER")
    text(msp, "U2 AMS1117-3.3", 102, 250, 3.0)
    text(msp, "IN", 104, 242, 2.8)
    text(msp, "OUT", 104, 230, 2.8)
    text(msp, "GND", 104, 222, 2.6)
    line(msp, [(140, 230), (152, 230)], "POWER")
    text(msp, "+3V3", 155, 231, 3.0)
    line(msp, [(104, 222), (104, 210)], "POWER")
    line(msp, [(104, 210), (152, 210)], "SIGNAL")
    gnd(msp, 152, 210)
    # 输入/输出电容
    cap(msp, 80, 186, "C1 10uF")
    cap(msp, 128, 186, "C2 10uF")
    cap(msp, 145, 186, "C3 0.1uF")
    line(msp, [(80, 212), (80, 202)], "POWER")
    line(msp, [(128, 212), (128, 202)], "POWER")
    line(msp, [(145, 212), (145, 202)], "POWER")
    line(msp, [(80, 180), (145, 180)], "SIGNAL")
    gnd(msp, 112, 180)
    line(msp, [(50, 215), (50, 210)], "SIGNAL")
    gnd(msp, 50, 210)

    # ---- MCU ----
    rect(msp, 185, 150, 275, 255, "FRAME")
    text(msp, "U1  STM32F103C8T6", 187, 249, 3.2)
    left_pins = [("VBAT 1", 240), ("VDD 24/36/48", 232), ("VSS 23/35/47", 224),
                 ("NRST 7", 216), ("BOOT0 44", 208)]
    for lbl, y in left_pins:
        pin_left(msp, 185, y, lbl)
    right_pins = [("PB6/SCL 42", 240), ("PB7/SDA 43", 232), ("PA9/TX 30", 224),
                  ("PA10/RX 31", 216), ("PA13/SWDIO 34", 208), ("PA14/SWCLK 37", 200),
                  ("PB1/INT 19", 192)]
    for lbl, y in right_pins:
        pin_right(msp, 275, y, lbl)
    # 去耦
    cap(msp, 292, 168, "C4 0.1uF")
    line(msp, [(292, 184), (292, 168)], "POWER")
    line(msp, [(292, 184), (275, 184)], "POWER")
    # 电源/地网络标号
    text(msp, "（VDD→+3V3，VSS→GND）", 187, 156, 2.2)
    text(msp, "+3V3", 306, 232, 2.4)

    # ---- MPU6050 ----
    rect(msp, 320, 185, 370, 245, "FRAME")
    text(msp, "U3  MPU6050", 322, 240, 3.2)
    mpu = [("VCC", 232), ("GND", 224), ("SCL", 216), ("SDA", 208), ("INT", 200), ("AD0", 192)]
    for lbl, y in mpu:
        pin_left(msp, 320, y, lbl)
    # 上拉电阻说明（U3 模块内置，避免与引脚标号重叠）
    text(msp, "注：U3 模块内置 4.7 kΩ I2C 上拉。", 320, 250, 2.2)

    # ---- 调试/通信接口 ----
    rect(msp, 300, 85, 355, 125, "SIGNAL")
    text(msp, "J1 ST-Link/SWD", 302, 120, 3.0)
    for i, lbl in enumerate(("1 +3V3", "2 SWDIO", "3 SWCLK", "4 GND")):
        text(msp, lbl, 304, 112 - i * 7, 2.6)
    for i, net in enumerate(("+3V3", "SWDIO", "SWCLK", "GND")):
        y = 112 - i * 7
        line(msp, [(355, y + 1.2), (363, y + 1.2)], "SIGNAL")
        text(msp, net, 365, y, 2.4)
    rect(msp, 185, 80, 235, 120, "SIGNAL")
    text(msp, "J2 UART", 187, 115, 3.0)
    for i, lbl in enumerate(("1 5V", "2 TX", "3 RX", "4 GND")):
        text(msp, lbl, 189, 107 - i * 7, 2.6)
    for i, net in enumerate(("5V", "TX", "RX", "GND")):
        y = 107 - i * 7
        line(msp, [(235, y + 1.2), (243, y + 1.2)], "SIGNAL")
        text(msp, net, 245, y, 2.4)

    # ---- 网络标号 ----
    text(msp, "SCL", 288, 240, 2.6)
    text(msp, "SDA", 288, 232, 2.6)
    text(msp, "TX", 288, 224, 2.6)
    text(msp, "RX", 288, 216, 2.6)
    text(msp, "SWDIO", 288, 208, 2.6)
    text(msp, "SWCLK", 288, 200, 2.6)
    text(msp, "INT", 288, 192, 2.6)

    # 注释
    text(msp, "注：1. 图形符号按 GB/T 4728；2. 线宽：主回路 0.5 mm、信号 0.25 mm；", 30, 66, 2.6)
    text(msp, "3. +3V3 由 AMS1117-3.3 输出；4. AD0 接 GND，I2C 地址 0x68。", 30, 61, 2.6)
    return doc, "DQ-01"


def sheet_dq02():
    doc = new_doc()
    msp = frame_and_title(doc, "2", "通信与调试接口原理图", "DQ-02")
    rect(msp, 55, 180, 125, 245, "SIGNAL")
    text(msp, "U4  CH340 USB-TTL", 57, 240, 3.2)
    for lbl, y in (("VCC 5V", 228), ("GND", 220)):
        text(msp, lbl, 59, y - 1, 2.8)
        line(msp, [(125, y), (140, y)], "SIGNAL")
    text(msp, "5V", 142, 227, 2.4)
    line(msp, [(140, 228), (150, 228), (150, 221), (165, 221)], "SIGNAL")
    gnd(msp, 100, 180)
    # TXD/RXD 到 J2
    line(msp, [(125, 212), (150, 212), (150, 214), (165, 214)], "SIGNAL")
    line(msp, [(125, 204), (150, 204), (150, 207), (165, 207)], "SIGNAL")
    text(msp, "TX", 152, 215, 2.4)
    text(msp, "RX", 152, 200, 2.4)
    rect(msp, 165, 190, 205, 235, "SIGNAL")
    text(msp, "J2 UART", 167, 230, 3.0)
    for i, lbl in enumerate(("1 5V", "2 TX", "3 RX", "4 GND")):
        text(msp, lbl, 169, 221 - i * 7, 2.6)
    line(msp, [(148, 212), (165, 212)], "SIGNAL")
    line(msp, [(148, 204), (165, 204)], "SIGNAL")
    line(msp, [(165, 200), (155, 200), (155, 190)], "SIGNAL")
    gnd(msp, 155, 190)
    rect(msp, 240, 180, 310, 240, "FRAME")
    text(msp, "U1 STM32F103C8T6（局部）", 242, 235, 3.0)
    for lbl, y in (("PA9/TX 30", 222), ("PA10/RX 31", 212), ("PA13 34", 202), ("PA14 37", 192)):
        text(msp, lbl, 244, y, 2.6)
        line(msp, [(225, y + 2), (240, y + 2)], "SIGNAL")
    text(msp, "TX", 228, 226, 2.6)
    text(msp, "RX", 228, 216, 2.6)
    rect(msp, 55, 110, 125, 155, "SIGNAL")
    text(msp, "JP1  BOOT0 选择", 57, 150, 3.0)
    line(msp, [(65, 135), (85, 135)], "SIGNAL")
    line(msp, [(85, 127), (85, 143)], "SIGNAL")
    line(msp, [(85, 135), (105, 135)], "SIGNAL")
    for i, x in enumerate((65, 85, 105)):
        msp.add_circle((x, 135), 2.2, dxfattribs={"layer": "SIGNAL"})
        text(msp, str(i + 1), x - 0.8, 128, 2.2)
    text(msp, "2 → BOOT0", 88, 146, 2.2)
    text(msp, "1-2 运行（GND）", 57, 121, 2.4)
    text(msp, "2-3 下载（+3V3）", 57, 115, 2.4)
    text(msp, "注：1. CH340 逻辑电平 3.3 V；2. TX/RX 交叉连接；3. SWD 见 DQ-01。", 30, 66, 2.6)
    return doc, "DQ-02"


def sheet_dq03():
    doc = new_doc()
    msp = frame_and_title(doc, "3", "端子接线图", "DQ-03")
    rect(msp, 45, 165, 95, 270, "FRAME")
    text(msp, "X2 端子排", 47, 264, 3.2)
    terms = [("1", "+5V"), ("2", "GND"), ("3", "+3V3"), ("4", "SCL"), ("5", "SDA"),
             ("6", "INT"), ("7", "TX"), ("8", "RX"), ("9", "SWDIO"), ("10", "SWCLK")]
    dests = ["电源输入", "电源地", "传感器供电", "MPU6050 SCL", "MPU6050 SDA",
             "MPU6050 INT", "CH340 RXD", "CH340 TXD", "ST-Link SWDIO", "ST-Link SWCLK"]
    colors = ["红", "黑", "橙", "黄", "绿", "蓝", "白", "棕", "灰", "灰"]
    for i, (num, sig) in enumerate(terms):
        y = 252 - i * 8
        line(msp, [(45, y), (95, y)], "TABLE")
        text(msp, "X2:%s" % num, 48, y + 2, 2.6)
        text(msp, sig, 60, y + 2, 2.6)
        line(msp, [(95, y + 2), (125, y + 2)], "SIGNAL")
        text(msp, dests[i], 128, y + 1, 2.4)
        text(msp, "线色：" + colors[i], 205, y + 1, 2.4)
    text(msp, "线色约定：+5V 红、GND 黑、+3V3 橙、SCL 黄、SDA 绿、INT 蓝、TX 白、RX 棕、SWD 灰。",
         30, 150, 2.6)
    text(msp, "注：端子编号按 GB/T 4026；电源线 0.5 mm2，信号线 0.2 mm2。", 30, 66, 2.6)
    return doc, "DQ-03"


def sheet_dq04():
    doc = new_doc()
    msp = frame_and_title(doc, "4", "电缆表 / 端子表", "DQ-04")
    cols = [30, 75, 150, 195, 245, 315, 355, 385]
    rows = [
        ("编号", "起点", "终点", "芯数×线径", "线色", "信号", "备注", ""),
        ("W1", "USB 5V", "X1:1", "2×0.5", "红/黑", "+5V/GND", "电源", ""),
        ("W2", "X1:1", "AMS1117 IN", "1×0.5", "红", "+5V", "—", ""),
        ("W3", "AMS1117 OUT", "U1 VDD", "1×0.2", "橙", "+3V3", "C4 去耦", ""),
        ("W4", "U1 PB6", "U3 SCL", "1×0.2", "黄", "SCL", "R1 上拉", ""),
        ("W5", "U1 PB7", "U3 SDA", "1×0.2", "绿", "SDA", "R2 上拉", ""),
        ("W6", "U1 PB1", "U3 INT", "1×0.2", "蓝", "INT", "可选", ""),
        ("W7", "U1 PA9", "CH340 RXD", "1×0.2", "白", "TX", "交叉", ""),
        ("W8", "U1 PA10", "CH340 TXD", "1×0.2", "棕", "RX", "交叉", ""),
        ("W9", "U1 PA13", "J1 2", "1×0.2", "灰", "SWDIO", "SWD", ""),
        ("W10", "U1 PA14", "J1 3", "1×0.2", "灰", "SWCLK", "SWD", ""),
    ]
    y0, h = 250, 10
    for r, row in enumerate(rows):
        y = y0 - r * h
        line(msp, [(30, y), (385, y)], "TABLE")
        for c in range(len(cols) - 1):
            text(msp, row[c], cols[c] + 2, y - 6, 2.6)
    line(msp, [(30, y0 - len(rows) * h), (385, y0 - len(rows) * h)], "TABLE")
    for x in cols[:-1]:
        line(msp, [(x, y0), (x, y0 - len(rows) * h)], "TABLE")
    text(msp, "注：1. 线径单位 mm2；2. W7/W8 为交叉连接（TX→RX）；3. 线色按 DQ-03 约定。", 30, y0 - len(rows) * h - 10, 2.6)
    return doc, "DQ-04"


def main():
    for fn, (doc, code) in (("DQ-01", sheet_dq01()), ("DQ-02", sheet_dq02()),
                            ("DQ-03", sheet_dq03()), ("DQ-04", sheet_dq04())):
        path = os.path.join(OUT, fn + ".dxf")
        doc.saveas(path)
        print("saved", path)


if __name__ == "__main__":
    main()
