"""训练与模型超参数配置"""


class TrainConfig:
    # 数据
    data_dir = "../recordings"
    static_csv = "../matlab/experiments/experiment1_static_2h.csv"  # 2 小时静态数据, CWD = python/
    window_size = 128       # 输入窗口长度 (1.28s @ 100Hz)
    stride = 64             # 滑动步长 (原16→64, 避免窗口重叠过度)
    test_split = 0.2        # 按时间轴切分: 前80%训练, 后20%测试 (非随机)
    channels = ["gx_dps", "gy_dps", "gz_dps", "ax_mg", "ay_mg", "az_mg",
                "pitch_deg", "roll_deg"]

    # 训练
    batch_size = 128
    epochs = 50
    lr = 1e-3
    weight_decay = 1e-4
    patience = 10           # early stopping

    # 硬件
    device = "cuda"
    num_workers = 2
    use_amp = True


class ModelConfig:
    in_channels = 1         # 单通道输入 (每个 channel 独立训练)
    base_dim = 64           # CNN base channels
    lstm_hidden = 128       # LSTM hidden size
    lstm_layers = 2
    kernel_size = 5         # CNN kernel size
    dropout = 0.1
