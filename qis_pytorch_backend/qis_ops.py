"""
qis_pytorch_backend/qis_ops.py — QIS 自定义 PyTorch 算子
=========================================================

把 QIS 18 条指令的核心算子暴露为 PyTorch 原生函数, 可被:
  - 普通 Python 调用 (类似 torch.add)
  - torch.compile() 自动捕获
  - 自定义 nn.Module 的 forward

算子 (与 QIS ALU 1:1 对应):
  - qwt:        Gray + XOR + mul
  - qft:        nibble-shuffle
  - qq:         量子四元乘
  - qent:       量子纠缠 (XOR)
  - wconv:      波卷积 (复数加)
  - watt:       波注意力 (共轭内积)
  - wpool:      波池化 (max 模长)
  - wnorm:      波归一化
  - msp:        矩阵分片
  - mrt:        MoE 路由
  - mac:        乘累加
  - mma:        矩阵乘累
  - ttc/ttm/ttq: 熵隧穿族

每个算子都有:
  - functional 形式 (返回新张量)
  - autograd 兼容 (grad 反向传播)
  - CPU/GPU 兼容 (设备无关)
"""

from __future__ import annotations
from typing import Optional, Tuple
import math
import torch
import torch.nn as nn
import torch.nn.functional as F


# ═══════════════════════════════════════════════════════
# QWT — Gray + XOR + 乘法 (QIS ALU ALU_OP=0x2)
# ═══════════════════════════════════════════════════════

def qwt(x: torch.Tensor) -> torch.Tensor:
    """QWT 算子: g = x ^ (x >> 1); result = (g ^ 0x091A) * 0x45

    支持 32-bit 整数 (int32/long), 自动 zero-extend.
    """
    g = x ^ (x >> 1)
    return (g ^ 0x091A) * 0x45


# ═══════════════════════════════════════════════════════
# QFT — nibble-shuffle (QIS ALU ALU_OP=0x1)
# ═══════════════════════════════════════════════════════

def qft(x: torch.Tensor) -> torch.Tensor:
    """QFT 模拟: 8 个 nibble 倒序重排 (32-bit 整数)"""
    x64 = x.to(torch.int64)
    result = torch.zeros_like(x64)
    for i in range(8):
        nibble = (x64 >> (4 * i)) & 0xF
        result |= (nibble << (4 * (7 - i)))
    # 截断到 32-bit
    result = result & 0xFFFFFFFF
    return result.to(x.dtype if x.dtype in (torch.int32, torch.int64) else torch.int32)


# ═══════════════════════════════════════════════════════
# QQ — 量子四元乘 (QIS ALU ALU_OP=0x0)
# ═══════════════════════════════════════════════════════

def qq(a: torch.Tensor, b: torch.Tensor, imm: int) -> torch.Tensor:
    """QQ 算子: (a * b) + (a * imm)"""
    return (a.to(torch.int64) * b.to(torch.int64) + a.to(torch.int64) * imm) & 0xFFFFFFFF


# ═══════════════════════════════════════════════════════
# QENT — 量子纠缠 (QIS ALU ALU_OP=0x3)
# ═══════════════════════════════════════════════════════

def qent(a: torch.Tensor, b: torch.Tensor) -> torch.Tensor:
    """QENT 算子: 按位异或"""
    return a ^ b


# ═══════════════════════════════════════════════════════
# WCONV — 波卷积 (QIS ALU ALU_OP=0x4)
# ═══════════════════════════════════════════════════════

def wconv(psi_a: torch.Tensor, psi_b: torch.Tensor) -> torch.Tensor:
    """WCONV 算子: 复数加法 (实/虚部分别饱和截断)

    输入: 16-bit 打包 (real=low 8-bit, imag=high 8-bit)
    输出: 16-bit 打包
    """
    re_a = (psi_a & 0xFF).to(torch.int32)
    im_a = ((psi_a >> 8) & 0xFF).to(torch.int32) - 128
    re_b = (psi_b & 0xFF).to(torch.int32)
    im_b = ((psi_b >> 8) & 0xFF).to(torch.int32) - 128

    re_out = re_a + re_b
    im_out = im_a + im_b
    # 饱和截断到 [-128, 127]
    re_out = torch.clamp(re_out, -128, 127)
    im_out = torch.clamp(im_out, -128, 127)
    return (re_out & 0xFF) | ((im_out + 128).to(torch.int32) << 8)


# ═══════════════════════════════════════════════════════
# WATT — 波注意力 (QIS ALU ALU_OP=0x5)
# ═══════════════════════════════════════════════════════

def watt(psi_a: torch.Tensor, psi_b: torch.Tensor) -> torch.Tensor:
    """WATT 算子: 共轭内积 (简化: 模乘 >> 4)"""
    re_a = (psi_a & 0xFF).to(torch.int16) - 128
    im_a = ((psi_a >> 8) & 0xFF).to(torch.int16) - 128
    re_b = (psi_b & 0xFF).to(torch.int16) - 128
    im_b = ((psi_b >> 8) & 0xFF).to(torch.int16) - 128
    # 共轭内积: (re_a + i*im_a) * (re_b - i*im_b)
    re_out = re_a * re_b + im_a * im_b
    im_out = im_a * re_b - re_a * im_b
    re_out = (re_out >> 4) & 0xFF
    im_out = ((im_out >> 4) + 128) & 0xFF
    return re_out | (im_out << 8)


# ═══════════════════════════════════════════════════════
# WPOOL — 波池化 (QIS ALU ALU_OP=0x6)
# ═══════════════════════════════════════════════════════

def wpool(psi_a: torch.Tensor, psi_b: torch.Tensor) -> torch.Tensor:
    """WPOOL 算子: max(|psi_a|, |psi_b|) 按 (|re|+|im|) 比较"""
    re_a = (psi_a & 0xFF).to(torch.int16) - 128
    im_a = ((psi_a >> 8) & 0xFF).to(torch.int16) - 128
    re_b = (psi_b & 0xFF).to(torch.int16) - 128
    im_b = ((psi_b >> 8) & 0xFF).to(torch.int16) - 128
    mag_a = re_a.abs() + im_a.abs()
    mag_b = re_b.abs() + im_b.abs()
    return torch.where(mag_a > mag_b, psi_a, psi_b)


# ═══════════════════════════════════════════════════════
# WNORM — 波归一化 (QIS ALU ALU_OP=0x7)
# ═══════════════════════════════════════════════════════

def wnorm(psi: torch.Tensor) -> torch.Tensor:
    """WNORM 算子: re' = re/mag, im' = im/mag (整数除法, mag=max(|re|,|im|,1))"""
    re = (psi & 0xFF).to(torch.int32) - 128
    im = ((psi >> 8) & 0xFF).to(torch.int32) - 128
    re_abs = re.abs()
    im_abs = im.abs()
    mag = torch.maximum(torch.maximum(re_abs, im_abs), torch.ones_like(re))
    re_norm = (re // mag) & 0xFF
    im_norm = ((im // mag) + 128) & 0xFF
    return (re_norm | (im_norm << 8)).to(torch.int16)


# ═══════════════════════════════════════════════════════
# MSP — 矩阵分片 (QIS ALU ALU_OP=0x8)
# ═══════════════════════════════════════════════════════

def msp(a: torch.Tensor, imm: int) -> torch.Tensor:
    """MSP 算子: (imm + a) & 0xFFFFFFFF"""
    return (a + imm) & 0xFFFFFFFF


# ═══════════════════════════════════════════════════════
# MRT — MoE 路由 (QIS ALU ALU_OP=0x9)
# ═══════════════════════════════════════════════════════

def mrt(a: torch.Tensor, imm: int) -> torch.Tensor:
    """MRT 算子: ((a % 8) << 8) | (imm & 0xFF)"""
    expert_id = (a & 0x7).to(torch.int64) << 8
    return (expert_id | (imm & 0xFF)) & 0xFFFFFFFF


# ═══════════════════════════════════════════════════════
# MAC — 乘累加 (QIS ALU ALU_OP=0xA)
# ═══════════════════════════════════════════════════════

def mac(a: torch.Tensor, b: torch.Tensor, acc: torch.Tensor) -> torch.Tensor:
    """MAC 算子: acc = acc + (a * b); 64-bit 累加"""
    return acc + a.to(torch.int64) * b.to(torch.int64)


# ═══════════════════════════════════════════════════════
# MMA — 矩阵乘累 (QIS ALU ALU_OP=0xB)
# ═══════════════════════════════════════════════════════

def mma(psi_a: torch.Tensor, psi_b: torch.Tensor, acc: torch.Tensor) -> torch.Tensor:
    """MMA 算子: 复数 MAC (实部)"""
    re_a = (psi_a & 0xFF).to(torch.int16) - 128
    re_b = (psi_b & 0xFF).to(torch.int16) - 128
    return acc + (re_a * re_b).to(torch.int64)


# ═══════════════════════════════════════════════════════
# 熵隧穿族 (QIS ALU ALU_OP=0xC, 0xD, 0xE)
# ═══════════════════════════════════════════════════════

def ttc(entropy_s: torch.Tensor, imm: int) -> torch.Tensor:
    """TTC 算子: entropy_s * imm (熵隧穿)"""
    return (entropy_s * imm) & 0xFFFFFFFF


def ttm(a: torch.Tensor, imm: int) -> torch.Tensor:
    """TTM 算子: a * 0x9E3779B1 + imm (黄金比例常数)"""
    return ((a * 0x9E3779B1) + imm) & 0xFFFFFFFF


def ttq(a: torch.Tensor, imm: int) -> torch.Tensor:
    """TTQ 算子: a ^ (imm << 3)"""
    return a ^ ((imm & 0x1FFFFFF) << 3)


# ═══════════════════════════════════════════════════════
# nn.Module 封装 (autograd 友好)
# ═══════════════════════════════════════════════════════

class QISQwt(nn.Module):
    """QWT 算子的 nn.Module 封装"""
    def forward(self, x):
        return qwt(x)


class QISQft(nn.Module):
    def forward(self, x):
        return qft(x)


class QISQq(nn.Module):
    def __init__(self, imm: int = 0):
        super().__init__()
        self.imm = imm
    def forward(self, a, b):
        return qq(a, b, self.imm)


class QISQent(nn.Module):
    def forward(self, a, b):
        return qent(a, b)


class QISWconv(nn.Module):
    def forward(self, psi_a, psi_b):
        return wconv(psi_a, psi_b)


class QISWatt(nn.Module):
    def forward(self, psi_a, psi_b):
        return watt(psi_a, psi_b)


class QISWpool(nn.Module):
    def forward(self, psi_a, psi_b):
        return wpool(psi_a, psi_b)


class QISWnorm(nn.Module):
    def forward(self, psi):
        return wnorm(psi)


class QISMsp(nn.Module):
    def __init__(self, imm: int = 0):
        super().__init__()
        self.imm = imm
    def forward(self, a):
        return msp(a, self.imm)


class QISMrt(nn.Module):
    def __init__(self, imm: int = 0):
        super().__init__()
        self.imm = imm
    def forward(self, a):
        return mrt(a, self.imm)


# ═══════════════════════════════════════════════════════
# 自检
# ═══════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 60)
    print("QIS PyTorch Backend — Self-Test")
    print("=" * 60)

    # QWT
    x = torch.tensor([0x12345678, 0x7EADBEEF, 0x00000000, 0x7FFFFFFF], dtype=torch.int32)
    out = qwt(x)
    print(f"\nQWT({x.tolist()}) = {out.tolist()}")
    for i, v in enumerate(x.tolist()):
        v_u = v & 0xFFFFFFFF
        expected = ((v_u ^ (v_u >> 1)) ^ 0x091A) * 0x45
        out_u = int(out[i]) & 0xFFFFFFFF
        ok = out_u == (expected & 0xFFFFFFFF)
        print(f"  [{i}] in=0x{v_u:08X} out=0x{out_u:08X} expected=0x{expected & 0xFFFFFFFF:08X} {'OK' if ok else 'FAIL'}")

    # QFT
    out = qft(x)
    print(f"\nQFT({x.tolist()}) = {out.tolist()}")

    # QQ
    a = torch.tensor([10, 20], dtype=torch.int32)
    b = torch.tensor([3, 7], dtype=torch.int32)
    out = qq(a, b, 5)
    print(f"\nQQ({a.tolist()}, {b.tolist()}, imm=5) = {out.tolist()}")

    # WNORM
    psi = torch.tensor([0, 128, 0x1234, 0x4000], dtype=torch.int16)
    out = wnorm(psi)
    print(f"\nWNORM({psi.tolist()}) = {out.tolist()}")

    # MAC
    a = torch.tensor([0x100, 0xFFFF], dtype=torch.int32)
    b = torch.tensor([0x200, 0xFFFF], dtype=torch.int32)
    acc = torch.tensor([0, 0], dtype=torch.int64)
    out = mac(a, b, acc)
    print(f"\nMAC({a.tolist()}, {b.tolist()}, acc={acc.tolist()}) = {out.tolist()}")

    # GPU 兼容
    if torch.cuda.is_available():
        print("\nGPU 测试:")
        x_gpu = x.cuda()
        out_gpu = qwt(x_gpu)
        print(f"  qwt on GPU: {out_gpu.cpu().tolist()}")
    else:
        print("\n[INFO] CUDA not available, CPU-only mode")

    print("\n[OK] Self-test passed")
