"""数据导出模块 — HDF5 / MAT 格式

支持将采集数据导出为标准数据格式，便于后续分析。
HDF5 需要 h5py 库（可选），MAT 使用 scipy.io。
"""

import os
import numpy as np
from datetime import datetime


def export_mat(filepath, data_dict):
    """导出为 MAT 文件 (使用 scipy.io.savemat)

    Parameters
    ----------
    filepath : str
        输出文件路径 (.mat)
    data_dict : dict
        数据字典，值应为 numpy 数组或可转换为数组的类型
    """
    from scipy.io import savemat
    savemat(filepath, data_dict, do_compression=True)
    return filepath


def export_hdf5(filepath, data_dict):
    """导出为 HDF5 文件 (使用 h5py)

    Parameters
    ----------
    filepath : str
        输出文件路径 (.h5)
    data_dict : dict
        数据字典，值应为 numpy 数组或可转换为数组的类型

    Raises
    ------
    ImportError
        如果未安装 h5py
    """
    try:
        import h5py
    except ImportError:
        raise ImportError("导出 HDF5 需要安装 h5py: pip install h5py")

    with h5py.File(filepath, 'w') as f:
        for key, value in data_dict.items():
            arr = np.asarray(value)
            f.create_dataset(key, data=arr, compression='gzip', compression_opts=6)
    return filepath


def export_data(filepath, time_stamps, frame_numbers,
                raw_data, filtered_data,
                channel_names=None, metadata=None):
    """统一数据导出接口 (自动选择格式)

    Parameters
    ----------
    filepath : str
        输出路径 (.mat 或 .h5)
    time_stamps : 1D array
        时间戳
    frame_numbers : 1D array
        帧序号
    raw_data : ndarray (N x 6)
        原始数据 [ax, ay, az, pitch, roll, yaw]
    filtered_data : ndarray (N x 6)
        滤波后数据
    channel_names : list of str, optional
        通道名称
    metadata : dict, optional
        元数据 (采样率、滤波类型等)

    Returns
    -------
    str
        保存的文件路径
    """
    if channel_names is None:
        channel_names = ['ax_mg', 'ay_mg', 'az_mg', 'pitch_deg', 'roll_deg', 'yaw_deg']

    data_dict = {
        'time': np.asarray(time_stamps),
        'frame': np.asarray(frame_numbers),
        'raw': np.asarray(raw_data),
        'filtered': np.asarray(filtered_data),
    }

    for i, name in enumerate(channel_names):
        data_dict[f'raw_{name}'] = np.asarray(raw_data)[:, i]
        data_dict[f'filt_{name}'] = np.asarray(filtered_data)[:, i]

    if metadata:
        data_dict['metadata'] = str(metadata)

    ext = os.path.splitext(filepath)[1].lower()
    if ext == '.h5':
        return export_hdf5(filepath, data_dict)
    else:
        return export_mat(filepath, data_dict)
