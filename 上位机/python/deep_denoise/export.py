"""模型量化与 STM32 部署可行性分析"""

import os
import sys
import torch
import torch.quantization as quant
import numpy as np

from .models import create_model, count_parameters


# STM32F103C8T6 规格
STM32_FLASH_KB = 64
STM32_SRAM_KB = 20
STM32_FREQ_MHZ = 72


def quantize_model(model, calib_loader=None):
    """动态量化 (int8)"""
    model.eval()
    # PyTorch dynamic quantization for LSTM / Linear layers
    if hasattr(model, "lstm"):
        model.qconfig = quant.default_dynamic_qconfig
        model = quant.quantize_dynamic(
            model, {torch.nn.LSTM, torch.nn.Linear}, dtype=torch.qint8
        )
    else:
        model.qconfig = quant.default_dynamic_qconfig
        model = quant.quantize_dynamic(
            model, {torch.nn.Linear, torch.nn.Conv1d}, dtype=torch.qint8
        )
    return model


def estimate_flops(model, window_size=128):
    """粗略估计 FLOPs (不精确但数量级可用)"""
    n_params = count_parameters(model)
    # 卷积: ~ params * window_size
    conv_flops = n_params * window_size * 0.7  # 粗略比例
    # 全连接: ~ params * 1
    fc_flops = n_params * 0.3
    return conv_flops + fc_flops


def analyze(checkpoint_path):
    """分析模型是否可以部署到 STM32F103"""
    device = "cpu"
    ckpt = torch.load(checkpoint_path, map_location=device, weights_only=False)
    model_name = ckpt["model_name"]
    channel = ckpt["channel"]

    model = create_model(model_name).to(device)
    model.load_state_dict(ckpt["state_dict"])
    model.eval()

    fp32_params = count_parameters(model)
    fp32_size_kb = fp32_params * 4 / 1024  # float32 = 4 bytes

    # 量化
    model_q = quantize_model(model)
    int8_size_kb = fp32_params * 1 / 1024  # int8 = 1 byte (weight only)

    flops = estimate_flops(model, 128)
    # STM32F103 72MHz, 假设每个 MAC 需要 2 cycle, 利用率 50%
    inference_us = flops / (72e6 * 0.5 / 2) * 1e6

    # 内存估算
    fmap_memory_kb = 64 * 128 * 4 / 1024  # 特征图: base_dim * window_size * fp32
    sram_needed_kb = fmap_memory_kb + fp32_size_kb

    print(f"\n{'='*60}")
    print(f"部署可行性分析: {channel} / {model_name}")
    print(f"{'='*60}")
    print(f"{'指标':<30s} {'数值':>15s} {'STM32F103 限额':>15s} {'判定':>8s}")
    print(f"{'─'*60}")
    print(f"{'FP32 参数量':<30s} {fp32_params:>15,d} {'':>15s} {'':>8s}")
    print(f"{'FP32 模型大小':<30s} {fp32_size_kb:>14.1f} KB {'64 KB (Flash)':>15s} {'OK' if fp32_size_kb < STM32_FLASH_KB else 'FAIL':>8s}")
    print(f"{'INT8 模型大小':<30s} {int8_size_kb:>14.1f} KB {'64 KB (Flash)':>15s} {'OK' if int8_size_kb < STM32_FLASH_KB else 'FAIL':>8s}")
    print(f"{'推理 SRAM 需求':<30s} {sram_needed_kb:>14.1f} KB {'20 KB (SRAM)':>15s} {'OK' if sram_needed_kb < STM32_SRAM_KB else 'FAIL':>8s}")
    print(f"{'估算推理时间':<30s} {inference_us:>14.1f} us {'10 ms (100Hz)':>15s} {'OK' if inference_us < 10000 else 'FAIL':>8s}")
    print(f"{'─'*60}")

    feasible = (int8_size_kb < STM32_FLASH_KB and
                sram_needed_kb < STM32_SRAM_KB and
                inference_us < 10000)

    if feasible:
        print(f"\n结论: 可部署 (INT8 量化后)")
        print(f"  部署方式: STM32Cube.AI / X-CUBE-AI 导入 ONNX → 生成 C 代码")
    else:
        print(f"\n结论: 超出 STM32F103 资源限制")
        print(f"  建议: 使用 STM32H743 (2MB Flash / 1MB SRAM) 或 STM32F407 (1MB / 192KB)")

    return {
        "fp32_params": fp32_params,
        "fp32_size_kb": fp32_size_kb,
        "int8_size_kb": int8_size_kb,
        "sram_needed_kb": sram_needed_kb,
        "inference_us": inference_us,
        "feasible": feasible,
    }


def main():
    import argparse
    parser = argparse.ArgumentParser(description="模型量化与部署分析")
    parser.add_argument("checkpoint", type=str, help="模型 checkpoint 路径")
    args = parser.parse_args()
    analyze(args.checkpoint)


if __name__ == "__main__":
    main()
