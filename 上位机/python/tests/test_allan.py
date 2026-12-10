import csv
from pathlib import Path

import numpy as np

from analysis.allan_variance import compute_allan, detect_bad_frames, run_allan_analysis

STATIC_2H = "实验/实验数据/4/static_2h.csv"


def _find_data(relative):
    d = Path.cwd()
    while d != d.parent:
        p = d / relative
        if p.exists():
            return str(p)
        d = d.parent
    raise FileNotFoundError(relative)


def _load_columns(path, names):
    cols = []
    with open(path, newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        idx = [header.index(n) for n in names]
        for row in reader:
            cols.append([float(row[i]) for i in idx])
    return np.array(cols)


def _load_column(path, name):
    return _load_columns(path, [name])[:, 0]


def test_allan_benchmark_raw_contains_bad_frames():
    """原始流未剔坏帧：Z 轴 ARW ≈ 6.084 °/√h（锁住污染值，防算法改动跑偏）。"""
    gz = _load_column(_find_data(STATIC_2H), "gz_dps")

    tau, adev, params = compute_allan(gz, 100.0)
    arw = params["angle_random_walk"]

    assert abs(arw - 6.0844) / 6.0844 < 0.05  # 允许 ±5%


def test_detect_bad_frames_on_static_2h():
    """2 h 静态流含 65 个坏帧：17 个 CRC 校验失败 + 若干超 ±5 °/s 尖峰。"""
    a = _load_columns(_find_data(STATIC_2H),
                      ["gx_dps", "gy_dps", "gz_dps", "crc_ok"])
    gyro, crc = a[:, :3], a[:, 3]

    good = detect_bad_frames(crc=crc, gyro=gyro)

    assert good.shape[0] == len(a)
    assert int((~good).sum()) == 65
    assert int((crc < 1).sum()) == 17


def test_allan_cleaned_static_2h():
    """剔除坏帧后：Z 轴 ARW 由 ~6.08 降至 ~0.294 °/√h，RRW/R/Q 可解。"""
    a = _load_columns(_find_data(STATIC_2H),
                      ["gx_dps", "gy_dps", "gz_dps", "crc_ok"])
    gyro, crc = a[:, :3], a[:, 3]
    good = detect_bad_frames(crc=crc, gyro=gyro)
    gz = a[good, 2]

    res = run_allan_analysis(gz, 100.0)
    params = res["params"]
    arw = params["angle_random_walk"]

    assert abs(arw - 0.294) / 0.294 < 0.1          # 允许 ±10%
    assert np.isfinite(params["bias_instability"])
    assert np.isfinite(params["rate_random_walk"])  # 长 τ 段足够，RRW 可解
    assert abs(params["rate_random_walk"] - 0.0233) / 0.0233 < 0.15
    assert abs(res["R_opt"] - 2.40e-7) / 2.40e-7 < 0.05


def test_clean_removes_spike_and_crc():
    """合成数据的单元测试：CRC=0 与超限尖峰均被剔除。"""
    crc = np.array([1, 1, 0, 1, 1])
    gyro = np.array([
        [0.1, 0.2, 0.3],
        [231.0, 0.0, 0.0],   # 尖峰
        [0.0, 0.0, 0.0],     # 虽 crc=0 但幅值正常，仍应剔除
        [0.0, -0.1, 0.2],
        [0.0, 0.0, 6.0],     # 超 5 °/s 上限
    ])

    good = detect_bad_frames(crc=crc, gyro=gyro)

    assert good.tolist() == [True, False, False, True, False]
