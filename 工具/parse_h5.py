# read_mpu6050_h5.py
# 功能：读取 MATLAB 导出的 MPU6050 HDF5 文件，并绘制加速度与角度曲线
# 修正：处理数据为行向量 (1, N) 的情况，自动展平为一维。

import h5py
import numpy as np
import matplotlib
# 强制使用 TkAgg 后端，确保图形窗口在 Windows 下正常弹出
matplotlib.use('TkAgg')
import matplotlib.pyplot as plt
import tkinter as tk
from tkinter import filedialog
import sys

def read_mpu6050_data(filename):
    """
    读取由 MATLAB 导出的 HDF5 文件，返回包含数据的字典。
    所有数据集都被展平为一维数组。
    """
    with h5py.File(filename, 'r') as f:
        data = {}
        for key in ['time', 'acc_x', 'acc_y', 'acc_z', 'pitch', 'roll', 'yaw']:
            arr = f[key][:]
            # 展平为1D，处理行向量或列向量
            data[key] = arr.flatten()
        
        # 读取元数据属性
        attrs = {}
        for attr in f.attrs:
            val = f.attrs[attr]
            # 如果值是数组且长度为1，转换为标量
            if isinstance(val, np.ndarray) and val.size == 1:
                val = val.item()
            attrs[attr] = val
        data['metadata'] = attrs
    return data

def plot_data(data):
    """
    绘制加速度和角度曲线。
    """
    plt.figure(figsize=(10, 8))
    
    # 子图1：加速度
    plt.subplot(2, 1, 1)
    plt.plot(data['time'], data['acc_x'], label='Acc X', linewidth=1)
    plt.plot(data['time'], data['acc_y'], label='Acc Y', linewidth=1)
    plt.plot(data['time'], data['acc_z'], label='Acc Z', linewidth=1)
    plt.legend()
    plt.ylabel('Acceleration (mg)')
    plt.grid(True)
    
    # 子图2：角度
    plt.subplot(2, 1, 2)
    plt.plot(data['time'], data['pitch'], label='Pitch', linewidth=1)
    plt.plot(data['time'], data['roll'], label='Roll', linewidth=1)
    plt.plot(data['time'], data['yaw'], label='Yaw', linewidth=1)
    plt.legend()
    plt.xlabel('Time (s)')
    plt.ylabel('Angle (0.1°)')
    plt.grid(True)
    
    plt.tight_layout()
    plt.show(block=True)   # 保持窗口打开，直到手动关闭

if __name__ == '__main__':
    # 隐藏 tkinter 主窗口
    root = tk.Tk()
    root.withdraw()
    
    # 弹出文件选择对话框
    filename = filedialog.askopenfilename(
        title="选择 HDF5 文件",
        filetypes=[("HDF5 files", "*.h5"), ("All files", "*.*")]
    )
    if not filename:
        print("未选择文件，程序退出。")
        sys.exit()
    
    try:
        data = read_mpu6050_data(filename)
        print("文件加载成功！")
        sample_rate = data['metadata'].get('sampleRate_Hz', '未知')
        print("采样率:", sample_rate)
        num_points = len(data['time'])
        print("数据点数:", num_points)
        
        # 检查数据是否为空
        if num_points == 0:
            print("警告：数据点数为0，无法绘图。")
        else:
            plot_data(data)
    except Exception as e:
        print("加载或绘图过程中出错：", e)
        import traceback
        traceback.print_exc()
        sys.exit(1)