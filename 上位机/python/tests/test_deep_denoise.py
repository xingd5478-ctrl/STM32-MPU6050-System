import torch

from deep_denoise.models import create_model, count_parameters


def test_create_model_cnn_lstm_tcn_forward():
    for name in ["cnn", "lstm", "tcn"]:
        model = create_model(name)
        assert count_parameters(model) > 0

        model.eval()
        x = torch.randn(4, 1, 128)  # [B, 1, window_size]
        with torch.no_grad():
            out = model(x)

        assert out.shape == (4,), f"{name} 输出形状错误: {out.shape}"
        assert torch.isfinite(out).all()


def test_create_model_unknown_raises():
    import pytest
    with pytest.raises(ValueError):
        create_model("不存在的模型")
