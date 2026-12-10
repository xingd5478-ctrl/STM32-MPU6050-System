import numpy as np

from fusion import FusionPipeline, MadgwickAHRS, GyroCalibrator


def test_madgwick_identity_euler_zero():
    m = MadgwickAHRS()
    roll, pitch, yaw = m.get_euler()
    assert abs(roll) < 1e-6 and abs(pitch) < 1e-6 and abs(yaw) < 1e-6


def test_fusion_raw_only_units():
    p = FusionPipeline(raw_only=True)
    accel = np.array([16384, 0, 0], dtype=np.int16)  # +1g on X
    gyro = np.array([131, 0, 0], dtype=np.int16)     # 1 dps on X
    out = p.process(accel, gyro, 0)

    assert abs(out["accel_mg"][0] - 1000.0) < 1e-6  # 16384 LSB = 1000 mg
    assert abs(out["gyro_dps"][0] - 1.0) < 1e-6     # 131 LSB = 1 dps
    assert out["calibrated"] is True


def test_gyro_calibrator_computes_mean_offset():
    c = GyroCalibrator(n_samples=3)
    assert not c.push(np.array([100.0, 0.0, 0.0]))
    assert not c.push(np.array([200.0, 0.0, 0.0]))
    assert c.push(np.array([300.0, 0.0, 0.0]))  # 均值 = 200
    assert c.offset[0] == 200.0
