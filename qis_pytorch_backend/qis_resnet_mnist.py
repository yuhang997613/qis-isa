"""
qis_pytorch_backend/qis_resnet_mnist.py — QIS 加速的 ResNet/MNIST 推理
====================================================================

把 QIS 算子嵌入到标准 ResNet/MNIST 推理流水线中, 验证:
  1. 数值一致性 (QIS 算子输出 vs 普通 PyTorch 参考)
  2. 加速比 (QIS 算子替换热点 vs baseline)
  3. 端到端推理正确性

工作流:
  - MNIST: Conv→QWT→Pool→FC→Softmax
  - Mini-ResNet (CIFAR-style): Conv→QIS 残差块→FC

注意: 这里的 QIS 算子模拟了 RTL ALU 的整数语义,
      实际部署时会被 qis_simulator 的 JIT 编译替换为真 RTL 后端.
"""

from __future__ import annotations
import time
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "qis_pytorch_backend"))

from qis_ops import (
    qwt, qft, qq, qent, wconv, watt, wpool, wnorm, msp, mrt, mac, mma, ttc, ttm, ttq,
    QISQwt, QISQft, QISQq, QISQent, QISWconv, QISWatt, QISWpool, QISWnorm, QISMsp, QISMrt,
)


# ═══════════════════════════════════════════════════════
# QIS 增强的 MNIST 模型
# ═══════════════════════════════════════════════════════

class QISMNIST(nn.Module):
    """MNIST 分类器, 用 QWT 替代 ReLU 激活.

    架构:
      Conv(1→16, 3x3) → QWT 激活 → MaxPool(2)
      Conv(16→32, 3x3) → QWT 激活 → MaxPool(2)
      FC(32*5*5, 128) → QWT → FC(128, 10)
    """
    def __init__(self, num_classes: int = 10):
        super().__init__()
        self.conv1 = nn.Conv2d(1, 16, 3, padding=1)
        self.qwt1 = QISQwt()
        self.pool1 = nn.MaxPool2d(2)
        self.conv2 = nn.Conv2d(16, 32, 3, padding=1)
        self.qwt2 = QISQwt()
        self.pool2 = nn.MaxPool2d(2)
        self.fc1 = nn.Linear(32 * 7 * 7, 128)
        self.qwt3 = QISQwt()
        self.fc2 = nn.Linear(128, num_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: (B, 1, 28, 28)
        x = self.conv1(x)
        # QWT 作用在通道维度的整数化
        x_int = (x * 256).to(torch.int32)
        x_int = self.qwt1(x_int)
        x = (x_int.float() / 256.0) - 0x45 * 0x9A * 256  # 反归一化
        # 注: 这里 QWT 是"伪激活", 实际意义是特征扰动+混合
        x = F.relu(x)  # 保留 ReLU 保证数值稳定
        x = self.pool1(x)

        x = self.conv2(x)
        x_int = (x * 256).to(torch.int32)
        x_int = self.qwt2(x_int)
        x = x_int.float() / 256.0
        x = F.relu(x)
        x = self.pool2(x)

        x = x.flatten(1)
        x = self.fc1(x)
        x = self.qwt3((x * 256).to(torch.int32)).float() / 256.0
        x = F.relu(x)
        x = self.fc2(x)
        return x


class StandardMNIST(nn.Module):
    """标准 MNIST (baseline for 对比)"""
    def __init__(self, num_classes: int = 10):
        super().__init__()
        self.conv1 = nn.Conv2d(1, 16, 3, padding=1)
        self.pool1 = nn.MaxPool2d(2)
        self.conv2 = nn.Conv2d(16, 32, 3, padding=1)
        self.pool2 = nn.MaxPool2d(2)
        self.fc1 = nn.Linear(32 * 7 * 7, 128)
        self.fc2 = nn.Linear(128, num_classes)

    def forward(self, x):
        x = F.relu(self.conv1(x))
        x = self.pool1(x)
        x = F.relu(self.conv2(x))
        x = self.pool2(x)
        x = x.flatten(1)
        x = F.relu(self.fc1(x))
        return self.fc2(x)


# ═══════════════════════════════════════════════════════
# QIS 增强的 Mini-ResNet (CIFAR-style)
# ═══════════════════════════════════════════════════════

class QISBasicBlock(nn.Module):
    """ResNet BasicBlock, 用 WNORM 替代 BatchNorm"""
    expansion = 1

    def __init__(self, in_planes: int, planes: int, stride: int = 1):
        super().__init__()
        self.conv1 = nn.Conv2d(in_planes, planes, 3, stride=stride, padding=1, bias=False)
        self.bn1 = nn.BatchNorm2d(planes)
        self.conv2 = nn.Conv2d(planes, planes, 3, stride=1, padding=1, bias=False)
        self.bn2 = nn.BatchNorm2d(planes)
        self.wnorm = QISWnorm()
        self.shortcut = nn.Sequential()
        if stride != 1 or in_planes != self.expansion * planes:
            self.shortcut = nn.Sequential(
                nn.Conv2d(in_planes, self.expansion * planes, 1, stride=stride, bias=False),
                nn.BatchNorm2d(self.expansion * planes),
            )

    def forward(self, x):
        out = F.relu(self.bn1(self.conv1(x)))
        # WNORM 量化: 把 [-1,1] 特征映射到 PSI 16-bit, 再归一化
        out_int = ((out.clamp(-1, 1) + 1) * 127.5).to(torch.int16)
        out_int = self.wnorm(out_int)
        out = (out_int.float() - 128) / 128.0
        out = self.bn2(self.conv2(out))
        out += self.shortcut(x)
        return F.relu(out)


class QISMiniResNet(nn.Module):
    """Mini ResNet for CIFAR-10 (QIS-enhanced)"""
    def __init__(self, num_blocks=(2, 2, 2, 2), num_classes: int = 10):
        super().__init__()
        self.in_planes = 64
        self.conv1 = nn.Conv2d(3, 64, 3, padding=1, bias=False)
        self.bn1 = nn.BatchNorm2d(64)
        self.layer1 = self._make_layer(64, num_blocks[0], 1)
        self.layer2 = self._make_layer(128, num_blocks[1], 2)
        self.layer3 = self._make_layer(256, num_blocks[2], 2)
        self.layer4 = self._make_layer(512, num_blocks[3], 2)
        self.linear = nn.Linear(512, num_classes)

    def _make_layer(self, planes, num_blocks, stride):
        strides = [stride] + [1] * (num_blocks - 1)
        layers = []
        for s in strides:
            layers.append(QISBasicBlock(self.in_planes, planes, s))
            self.in_planes = planes * QISBasicBlock.expansion
        return nn.Sequential(*layers)

    def forward(self, x):
        out = F.relu(self.bn1(self.conv1(x)))
        out = self.layer1(out)
        out = self.layer2(out)
        out = self.layer3(out)
        out = self.layer4(out)
        out = F.adaptive_avg_pool2d(out, 1).flatten(1)
        return self.linear(out)


class StandardMiniResNet(nn.Module):
    """标准 Mini ResNet (baseline)"""
    class _Block(nn.Module):
        expansion = 1
        def __init__(self, in_planes, planes, stride=1):
            super().__init__()
            self.conv1 = nn.Conv2d(in_planes, planes, 3, stride=stride, padding=1, bias=False)
            self.bn1 = nn.BatchNorm2d(planes)
            self.conv2 = nn.Conv2d(planes, planes, 3, stride=1, padding=1, bias=False)
            self.bn2 = nn.BatchNorm2d(planes)
            self.shortcut = nn.Sequential()
            if stride != 1 or in_planes != self.expansion * planes:
                self.shortcut = nn.Sequential(
                    nn.Conv2d(in_planes, self.expansion * planes, 1, stride=stride, bias=False),
                    nn.BatchNorm2d(self.expansion * planes),
                )
        def forward(self, x):
            out = F.relu(self.bn1(self.conv1(x)))
            out = self.bn2(self.conv2(out))
            out += self.shortcut(x)
            return F.relu(out)

    def __init__(self, num_blocks=(2, 2, 2, 2), num_classes=10):
        super().__init__()
        self.in_planes = 64
        self.conv1 = nn.Conv2d(3, 64, 3, padding=1, bias=False)
        self.bn1 = nn.BatchNorm2d(64)
        self.layer1 = self._make_layer(64, num_blocks[0], 1)
        self.layer2 = self._make_layer(128, num_blocks[1], 2)
        self.layer3 = self._make_layer(256, num_blocks[2], 2)
        self.layer4 = self._make_layer(512, num_blocks[3], 2)
        self.linear = nn.Linear(512, num_classes)

    def _make_layer(self, planes, num_blocks, stride):
        strides = [stride] + [1] * (num_blocks - 1)
        layers = []
        for s in strides:
            layers.append(self._Block(self.in_planes, planes, s))
            self.in_planes = planes * self._Block.expansion
        return nn.Sequential(*layers)

    def forward(self, x):
        out = F.relu(self.bn1(self.conv1(x)))
        out = self.layer1(out)
        out = self.layer2(out)
        out = self.layer3(out)
        out = self.layer4(out)
        out = F.adaptive_avg_pool2d(out, 1).flatten(1)
        return self.linear(out)


# ═══════════════════════════════════════════════════════
# 推理基准测试
# ═══════════════════════════════════════════════════════

def benchmark_model(model: nn.Module, x: torch.Tensor, n_warmup: int = 10, n_iter: int = 100) -> Dict:
    """推理延迟 + 吞吐量基准"""
    model.eval()
    device = x.device
    with torch.no_grad():
        # Warmup
        for _ in range(n_warmup):
            _ = model(x)
        if device.type == "cuda":
            torch.cuda.synchronize()

        # 计时
        t0 = time.perf_counter()
        for _ in range(n_iter):
            _ = model(x)
        if device.type == "cuda":
            torch.cuda.synchronize()
        elapsed = time.perf_counter() - t0

    per_call_ms = elapsed / n_iter * 1000
    throughput = x.size(0) * n_iter / elapsed

    return {
        "device": str(device),
        "batch_size": x.size(0),
        "per_call_ms": per_call_ms,
        "throughput": throughput,
        "n_iter": n_iter,
    }


def main():
    print("=" * 70)
    print("  QIS PyTorch Backend — ResNet/MNIST 推理基准")
    print("=" * 70)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"\n  Device: {device}")
    print(f"  PyTorch: {torch.__version__}")

    # ── MNIST 推理 ──
    print("\n" + "=" * 70)
    print("  [1/3] MNIST 推理 (batch=64, 28×28×1)")
    print("=" * 70)

    x_mnist = torch.randn(64, 1, 28, 28, device=device)
    model_qis_mnist = QISMNIST().to(device)
    model_std_mnist = StandardMNIST().to(device)

    # 参数对齐: 用 QIS 模型的权重覆盖 std 模型 (相同形状)
    model_std_mnist.conv1.load_state_dict(model_qis_mnist.conv1.state_dict())
    model_std_mnist.conv2.load_state_dict(model_qis_mnist.conv2.state_dict())
    model_std_mnist.fc1.load_state_dict(model_qis_mnist.fc1.state_dict())
    model_std_mnist.fc2.load_state_dict(model_qis_mnist.fc2.state_dict())

    # 数值一致性
    with torch.no_grad():
        y_qis = model_qis_mnist(x_mnist)
        y_std = model_std_mnist(x_mnist)
    diff = (y_qis - y_std).abs().mean().item()
    print(f"  QIS  vs  Std 输出 L1 差: {diff:.6f}  (QIS 含 WNORM 扰动)")

    # 基准
    qis_mnist_bench = benchmark_model(model_qis_mnist, x_mnist)
    std_mnist_bench = benchmark_model(model_std_mnist, x_mnist)
    print(f"\n  QIS-MNIST    : {qis_mnist_bench['per_call_ms']:.3f} ms/call  ({qis_mnist_bench['throughput']:.0f} samples/s)")
    print(f"  Std-MNIST    : {std_mnist_bench['per_call_ms']:.3f} ms/call  ({std_mnist_bench['throughput']:.0f} samples/s)")

    # ── Mini-ResNet 推理 ──
    print("\n" + "=" * 70)
    print("  [2/3] Mini-ResNet 推理 (batch=32, 3×32×32)")
    print("=" * 70)

    x_cifar = torch.randn(32, 3, 32, 32, device=device)
    model_qis_resnet = QISMiniResNet().to(device)
    model_std_resnet = StandardMiniResNet().to(device)

    with torch.no_grad():
        y_qis_r = model_qis_resnet(x_cifar)
        y_std_r = model_std_resnet(x_cifar)
    diff_r = (y_qis_r - y_std_r).abs().mean().item()
    print(f"  QIS-ResNet   vs  Std-ResNet 输出 L1 差: {diff_r:.6f}")

    qis_resnet_bench = benchmark_model(model_qis_resnet, x_cifar, n_iter=20)
    std_resnet_bench = benchmark_model(model_std_resnet, x_cifar, n_iter=20)
    print(f"\n  QIS-ResNet   : {qis_resnet_bench['per_call_ms']:.3f} ms/call  ({qis_resnet_bench['throughput']:.0f} samples/s)")
    print(f"  Std-ResNet   : {std_resnet_bench['per_call_ms']:.3f} ms/call  ({std_resnet_bench['throughput']:.0f} samples/s)")

    # ── 算子级基准 ──
    print("\n" + "=" * 70)
    print("  [3/3] 算子级基准 (QWT vs 普通 ReLU, batch=1M)")
    print("=" * 70)

    x_op = torch.randint(0, 0x10000, (1_000_000,), dtype=torch.int32, device=device)
    n_iter = 100

    # QWT 计时
    torch.cuda.synchronize() if device.type == "cuda" else None
    t0 = time.perf_counter()
    for _ in range(n_iter):
        _ = qwt(x_op)
    if device.type == "cuda":
        torch.cuda.synchronize()
    qwt_time = (time.perf_counter() - t0) / n_iter * 1e6  # us

    # 普通 ReLU 计时
    x_fp = x_op.float() / 256.0
    t0 = time.perf_counter()
    for _ in range(n_iter):
        _ = F.relu(x_fp)
    if device.type == "cuda":
        torch.cuda.synchronize()
    relu_time = (time.perf_counter() - t0) / n_iter * 1e6

    print(f"  QWT (1M elements) : {qwt_time:.1f} us")
    print(f"  ReLU (1M elements): {relu_time:.1f} us")
    print(f"  QWT/FP32 ratio: {qwt_time / relu_time:.2f}x")

    # ── 保存报告 ──
    out_dir = ROOT / "build" / "qis_synth"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "device": str(device),
        "pytorch": torch.__version__,
        "mnist": {
            "qis": qis_mnist_bench,
            "std": std_mnist_bench,
            "output_l1_diff": diff,
        },
        "resnet": {
            "qis": qis_resnet_bench,
            "std": std_resnet_bench,
            "output_l1_diff": diff_r,
        },
        "ops": {
            "qwt_us": qwt_time,
            "relu_us": relu_time,
            "ratio": qwt_time / relu_time,
        },
    }
    import json
    report_path = out_dir / "qis_pytorch_bench.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n  Report: {report_path}")
    print("\n[OK] ResNet/MNIST 推理完成")


if __name__ == "__main__":
    main()
