from recorder import DataRecorder


def test_recorder_header_matches_data_columns(tmp_path):
    rec = DataRecorder(base_dir=str(tmp_path))
    rec.start()
    rec.write(0.0, 0, [0.0] * 9, [0.0] * 9)
    path, count = rec.stop()

    with open(path) as f:
        header = f.readline().strip().split(",")
        data_line = f.readline().strip().split(",")

    assert count == 1
    assert len(header) == 20
    assert len(data_line) == 20
    assert header[0] == "time"
    assert header[1] == "frame"
    assert header[-1] == "gz_filt"
    # 数据顺序：raw9 在前（0..10 含 gz_dps），filt9 在后（11..19）
    assert header[10] == "gz_dps"
    assert header[11] == "ax_filt"
