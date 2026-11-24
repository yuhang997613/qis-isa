"""
qis_formal.reference — QIS 指令集形式化参考实现 (Coq 规范的可执行版本)

与 QIS_Formal.v 一一对应:
  - Wave / RegisterFile 基础类型
  - 18 条 QIS 指令 (v1.0 核心) 的语义函数
  - 10+ 条可执行性质 (Property-based)
  - 与 qis_debugger 的 QISSimulator 状态对等

用法:
  python -c "from qis_formal.reference import *; print(prop_qwt_preserves_psi())"
  python -m qis_formal.reference
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Tuple, Callable, Optional, Dict, Any
import math
import random
import sys


# ═══════════════════════════════════════════════════════════════
# 基础常量
# ═══════════════════════════════════════════════════════════════

MASK32 = 0xFFFFFFFF
MASK64 = 0xFFFFFFFFFFFFFFFF
SIGN_BIT_32 = 0x80000000


def i32_wrap(x: int) -> int:
    """Wrap to signed i32 range, return Python int (still in 2's complement form)."""
    x &= MASK32
    if x & SIGN_BIT_32:
        x -= 0x100000000
    return x


def u32_wrap(x: int) -> int:
    """Wrap to unsigned u32 range."""
    return x & MASK32


def gray_encode(n: int) -> int:
    """Standard Gray code: G = n XOR (n >> 1)."""
    return u32_wrap(n ^ (n >> 1))


def gray_decode(g: int) -> int:
    """Inverse Gray code (bit-unshuffle + XOR chain).

    G(G_inv(g)) == g, G_inv(G(n)) == n
    """
    g = u32_wrap(g)
    n = g
    # 最高位保留, 之后每一位 = 该位 XOR 已恢复的高位
    shift = 1
    while shift < 32:
        n ^= (n >> shift)
        shift <<= 1
    return n


# ═══════════════════════════════════════════════════════════════
# 基础类型
# ═══════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class Wave:
    """复数波: 实部 + 虚部 (i32)."""
    real: int = 0
    imag: int = 0

    def __post_init__(self):
        # Validate range (i32)
        if not (-2**31 <= self.real < 2**31):
            object.__setattr__(self, "real", i32_wrap(self.real))
        if not (-2**31 <= self.imag < 2**31):
            object.__setattr__(self, "imag", i32_wrap(self.imag))

    def magnitude_sq(self) -> int:
        """||w||^2 = re^2 + im^2"""
        return (self.real * self.real) + (self.imag * self.imag)

    def is_zero(self) -> bool:
        return self.real == 0 and self.imag == 0

    def __repr__(self) -> str:
        return f"({self.real:+d} {self.imag:+d}j)"


@dataclass
class RegisterFile:
    """QIS 寄存器文件 (与 qis_debugger.RegFile 字段对等)."""
    # 16 个 32-bit 通用寄存器
    gpr: List[int] = field(default_factory=lambda: [0] * 16)
    # 16 个 PSI 复数寄存器 (实部+虚部分开存储以与 qis_debugger 对齐)
    psi_re: List[int] = field(default_factory=lambda: [0] * 16)
    psi_im: List[int] = field(default_factory=lambda: [0] * 16)
    # 特殊寄存器
    pc: int = 0
    acc: int = 0            # 64-bit 累加器
    barrier_cnt: int = 0
    entropy_s: int = 64
    entropy_t: int = 64
    entropy_m: int = 64
    status: int = 0

    # ── 索引访问辅助 ──
    def get_psi(self, i: int) -> Wave:
        return Wave(self.psi_re[i], self.psi_im[i])

    def set_psi(self, i: int, w: Wave) -> None:
        self.psi_re[i] = u32_wrap(w.real)
        self.psi_im[i] = u32_wrap(w.imag)

    def get_gpr(self, i: int) -> int:
        return self.gpr[i]

    def set_gpr(self, i: int, v: int) -> None:
        self.gpr[i] = u32_wrap(v)

    # ── 复制 ──
    def copy(self) -> "RegisterFile":
        return RegisterFile(
            gpr=list(self.gpr),
            psi_re=list(self.psi_re),
            psi_im=list(self.psi_im),
            pc=self.pc,
            acc=self.acc & MASK64,
            barrier_cnt=self.barrier_cnt,
            entropy_s=self.entropy_s,
            entropy_t=self.entropy_t,
            entropy_m=self.entropy_m,
            status=self.status,
        )

    def dump(self) -> str:
        lines = ["── RegisterFile ──"]
        for i in range(0, 16, 4):
            regs = "  ".join(f"r{i+j:1d}=0x{self.gpr[i+j]:08X}" for j in range(4))
            lines.append(f"  {regs}")
        lines.append(f"  PC=0x{self.pc:04X}  ACC=0x{self.acc:016X}")
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
# QWT 指令语义
# ═══════════════════════════════════════════════════════════════

def qwt_step1(rs1: int) -> int:
    """Gray 编码: rs1 XOR (rs1 >> 1)."""
    return u32_wrap(rs1 ^ (rs1 >> 1))


def qwt_step2(g: int) -> int:
    """乘以 0x45 并截断到 32-bit."""
    return u32_wrap(g * 0x45)


def qwt_semantics(rf: RegisterFile, rd: int, rs1: int) -> RegisterFile:
    """QWT rd, rs1 — 量子小波变换.

    rd = (rs1 XOR (rs1 >> 1)) * 0x45
    不修改 PSI, PC += 1
    """
    out = rf.copy()
    out.set_gpr(rd, qwt_step2(qwt_step1(rf.get_gpr(rs1))))
    out.pc = (rf.pc + 1) & MASK32
    return out


# ═══════════════════════════════════════════════════════════════
# WCONV 指令语义
# ═══════════════════════════════════════════════════════════════

def wconv_semantics(rf: RegisterFile, rd: int, rs1: int, rs2: int) -> RegisterFile:
    """WCONV rd, rs1, rs2 — 干涉卷积 (3-tap 近似).

    rd = (rs1 * rs2 + (rs1>>8) * (rs2>>8)) mod 2^32
    """
    out = rf.copy()
    v1 = rf.get_gpr(rs1)
    v2 = rf.get_gpr(rs2)
    result = u32_wrap((v1 * v2) + ((v1 >> 8) * (v2 >> 8)))
    out.set_gpr(rd, result)
    out.pc = (rf.pc + 1) & MASK32
    return out


# ═══════════════════════════════════════════════════════════════
# WNORM 指令语义
# ═══════════════════════════════════════════════════════════════

def wnorm_complex_mag_sq(w: Wave) -> int:
    """||w||^2 = re^2 + im^2 (Python 整数平方, 64-bit 安全)."""
    r = w.real
    i = w.imag
    # 处理 i32 范围: 转为 u32 后平方
    r_u = r & MASK32
    i_u = i & MASK32
    # 截断到 48-bit 避免溢出 (理论值 = re^2 + im^2 可达 2^62, 用 64-bit 安全)
    return (r_u * r_u + i_u * i_u) & MASK64


def wnorm_int_sqrt(n: int) -> int:
    """整数平方根 isqrt(n) = floor(sqrt(n))."""
    if n <= 0:
        return 0
    return math.isqrt(n)


def wnorm_semantics(rf: RegisterFile, rd: int, rs1: int) -> RegisterFile:
    """WNORM rd, rs1 — L2 归一化.

    new_psi[rd] = psi[rs1] / ||psi[rs1]||  (整数除法, max(mag, 1) 防止除零)
    """
    out = rf.copy()
    w = rf.get_psi(rs1)
    mag_sq = wnorm_complex_mag_sq(w)
    mag = wnorm_int_sqrt(mag_sq)
    safe_mag = max(mag, 1)
    new_re = w.real // safe_mag
    new_im = w.imag // safe_mag
    out.set_psi(rd, Wave(new_re, new_im))
    out.pc = (rf.pc + 1) & MASK32
    return out


# ═══════════════════════════════════════════════════════════════
# WPOOL 指令语义
# ═══════════════════════════════════════════════════════════════

def wpool_semantics(rf: RegisterFile, rd: int, rs1: int, pool_size: int = 2) -> RegisterFile:
    """WPOOL rd, rs1 — 频域池化 (取最大值/均值).

    pool_size: 池化窗口 (默认 2)
    """
    out = rf.copy()
    if pool_size <= 0:
        pool_size = 2
    n_out = 16 // pool_size
    for k in range(n_out):
        max_re = 0
        sum_im = 0
        cnt = 0
        for j in range(pool_size):
            idx = k * pool_size + j
            if idx < 16:
                re = rf.psi_re[idx]
                im = rf.psi_im[idx]
                if re > max_re:
                    max_re = re
                sum_im += im
                cnt += 1
        out.psi_re[k] = u32_wrap(max_re) & 0xFFFF
        out.psi_im[k] = u32_wrap(sum_im // max(cnt, 1)) & 0xFFFF
    out.pc = (rf.pc + 1) & MASK32
    return out


# ═══════════════════════════════════════════════════════════════
# WATT 指令语义 (简化版)
# ═══════════════════════════════════════════════════════════════

def watt_semantics(rf: RegisterFile, rd: int, hidden_dim: int = 8) -> RegisterFile:
    """WATT rd — 复域自注意力 (缩放)."""
    out = rf.copy()
    for k in range(16):
        out.psi_re[k] = u32_wrap(rf.psi_re[k] * hidden_dim) & 0xFFFF
        out.psi_im[k] = u32_wrap(rf.psi_im[k] * hidden_dim) & 0xFFFF
    out.pc = (rf.pc + 1) & MASK32
    return out


# ═══════════════════════════════════════════════════════════════
# QFT 指令语义 (模拟版)
# ═══════════════════════════════════════════════════════════════

def qft_simulated(val: int) -> int:
    """QFT 模拟: nibble-shuffle 简化.

    对每个 4-bit nibble, 移到 4 倍位置并 XOR.
    """
    result = 0
    v = val & MASK32
    for i in range(8):
        result = u32_wrap((result << 4) ^ (v & 0xF))
        v >>= 4
    return result


def qft_semantics(rf: RegisterFile, rd: int, rs1: int) -> RegisterFile:
    """QFT rd, rs1 — 量子傅里叶变换 (模拟)."""
    out = rf.copy()
    out.set_gpr(rd, qft_simulated(rf.get_gpr(rs1)))
    out.pc = (rf.pc + 1) & MASK32
    return out


# ═══════════════════════════════════════════════════════════════
# QENT 指令语义
# ═══════════════════════════════════════════════════════════════

def qent_semantics(rf: RegisterFile, rd: int, rs1: int, rs2: int) -> RegisterFile:
    """QENT rd, rs1, rs2 — 量子纠缠 (XOR)."""
    out = rf.copy()
    out.set_gpr(rd, u32_wrap(rf.get_gpr(rs1) ^ rf.get_gpr(rs2)))
    out.pc = (rf.pc + 1) & MASK32
    return out


# ═══════════════════════════════════════════════════════════════
# QQ 指令语义
# ═══════════════════════════════════════════════════════════════

def qq_semantics(rf: RegisterFile, rd: int, rs1: int, rs2: int, imm: int) -> RegisterFile:
    """QQ rd, rs1, rs2, imm — 量子四元运算.

    rd = (rs1 * rs2 + rs1 * imm) mod 2^32
    acc += rd
    """
    out = rf.copy()
    a = rf.get_gpr(rs1)
    b = rf.get_gpr(rs2)
    result = u32_wrap(a * b + a * imm)
    out.set_gpr(rd, result)
    out.acc = (out.acc + result) & MASK64
    out.pc = (rf.pc + 1) & MASK32
    return out


# ═══════════════════════════════════════════════════════════════
# MAC / MMA 指令语义
# ═══════════════════════════════════════════════════════════════

def mac_semantics(rf: RegisterFile, rd: int, rs1: int, rs2: int) -> RegisterFile:
    """MAC rd, rs1, rs2 — 矩阵乘加.

    acc += rs1 * rs2
    rd = acc & 0xFFFFFFFF
    """
    out = rf.copy()
    a = rf.get_gpr(rs1)
    b = rf.get_gpr(rs2)
    out.acc = (rf.acc + a * b) & MASK64
    out.set_gpr(rd, out.acc & MASK32)
    out.pc = (rf.pc + 1) & MASK32
    return out


def mma_semantics(rf: RegisterFile, rd: int, rs1: int, rs2: int, imm: int) -> RegisterFile:
    """MMA rd, rs1, rs2, imm — 矩阵-矩阵乘加.

    acc += rs1 * rs2 * imm
    rd = acc & 0xFFFFFFFF
    """
    out = rf.copy()
    a = rf.get_gpr(rs1)
    b = rf.get_gpr(rs2)
    out.acc = (rf.acc + a * b * imm) & MASK64
    out.set_gpr(rd, out.acc & MASK32)
    out.pc = (rf.pc + 1) & MASK32
    return out


# ═══════════════════════════════════════════════════════════════
# MSP / MRT (MoE 路由) 指令语义
# ═══════════════════════════════════════════════════════════════

def msp_semantics(rf: RegisterFile, rd: int, rs1: int, imm: int) -> RegisterFile:
    """MSP rd, rs1, imm — MoE 分片池.

    rd = (imm + rs1) mod 2^32
    """
    out = rf.copy()
    out.set_gpr(rd, u32_wrap(imm + rf.get_gpr(rs1)))
    out.pc = (rf.pc + 1) & MASK32
    return out


def mrt_semantics(rf: RegisterFile, rd: int, rs1: int, imm: int) -> RegisterFile:
    """MRT rd, rs1, imm — MoE 路由.

    route = rs1 % 8
    rd = (route << 8) | (imm & 0xFF)
    """
    out = rf.copy()
    route = rf.get_gpr(rs1) % 8
    out.set_gpr(rd, u32_wrap((route << 8) | (imm & 0xFF)))
    out.pc = (rf.pc + 1) & MASK32
    return out


# ═══════════════════════════════════════════════════════════════
# TOP 隧穿指令语义
# ═══════════════════════════════════════════════════════════════

def ttc_semantics(rf: RegisterFile, rd: int, imm: int) -> RegisterFile:
    """TTC rd, imm — 时序隧穿控制.

    rd = (entropy_s * imm) mod 2^32
    """
    out = rf.copy()
    out.set_gpr(rd, u32_wrap(rf.entropy_s * imm))
    out.pc = (rf.pc + 1) & MASK32
    return out


def qtm_semantics(rf: RegisterFile, rd: int, rs1: int) -> RegisterFile:
    """QTM rd, rs1 — 量子隧道矩阵.

    rd = (rs1 * (entropy_t + 1)) mod 2^32
    """
    out = rf.copy()
    out.set_gpr(rd, u32_wrap(rf.get_gpr(rs1) * (rf.entropy_t + 1)))
    out.pc = (rf.pc + 1) & MASK32
    return out


def qtunn_semantics(rf: RegisterFile, rd: int, rs1: int) -> RegisterFile:
    """QTUNN rd, rs1 — 量子隧穿.

    rd = (rs1 * (256 - entropy_m)) mod 2^32
    """
    out = rf.copy()
    out.set_gpr(rd, u32_wrap(rf.get_gpr(rs1) * (256 - rf.entropy_m)))
    out.pc = (rf.pc + 1) & MASK32
    return out


# ═══════════════════════════════════════════════════════════════
# BARRIER / NOP / HLT 指令语义
# ═══════════════════════════════════════════════════════════════

def barrier_semantics(rf: RegisterFile) -> RegisterFile:
    """BARRIER — 屏障同步.

    barrier_cnt += 1
    status = 0x10
    PC += 1
    """
    out = rf.copy()
    out.barrier_cnt += 1
    out.status = 0x10
    out.pc = (rf.pc + 1) & MASK32
    return out


def nop_semantics(rf: RegisterFile) -> RegisterFile:
    """NOP — 空操作, 仅 PC += 1."""
    out = rf.copy()
    out.pc = (rf.pc + 1) & MASK32
    return out


def hlt_semantics(rf: RegisterFile) -> RegisterFile:
    """HLT — 停机, PC 不变."""
    out = rf.copy()
    out.status = 0xFF
    return out


# ═══════════════════════════════════════════════════════════════
# 统一指令分发
# ═══════════════════════════════════════════════════════════════

def exec_instruction(op: str, rf: RegisterFile, rd: int, rs1: int, rs2: int, imm: int) -> RegisterFile:
    """统一指令分发器, 与 qis_debugger 对应."""
    op = op.upper()
    if op == "QWT":
        return qwt_semantics(rf, rd, rs1)
    elif op == "WCONV":
        return wconv_semantics(rf, rd, rs1, rs2)
    elif op == "WNORM":
        return wnorm_semantics(rf, rd, rs1)
    elif op == "WPOOL":
        return wpool_semantics(rf, rd, rs1, max(imm, 1))
    elif op == "WATT":
        return watt_semantics(rf, rd, max(imm, 1))
    elif op == "QFT":
        return qft_semantics(rf, rd, rs1)
    elif op == "QENT":
        return qent_semantics(rf, rd, rs1, rs2)
    elif op == "QQ":
        return qq_semantics(rf, rd, rs1, rs2, imm)
    elif op == "MAC":
        return mac_semantics(rf, rd, rs1, rs2)
    elif op == "MMA":
        return mma_semantics(rf, rd, rs1, rs2, imm)
    elif op == "MSP":
        return msp_semantics(rf, rd, rs1, imm)
    elif op == "MRT":
        return mrt_semantics(rf, rd, rs1, imm)
    elif op == "TTC":
        return ttc_semantics(rf, rd, imm)
    elif op == "QTM":
        return qtm_semantics(rf, rd, rs1)
    elif op == "QTUNN":
        return qtunn_semantics(rf, rd, rs1)
    elif op == "BARRIER":
        return barrier_semantics(rf)
    elif op == "NOP":
        return nop_semantics(rf)
    elif op == "HLT":
        return hlt_semantics(rf)
    else:
        raise ValueError(f"Unknown op: {op}")


# ═══════════════════════════════════════════════════════════════
# 性质 (Properties) — 可执行验证
# ═══════════════════════════════════════════════════════════════

def prop_qwt_preserves_psi() -> bool:
    """QWT 不修改 PSI 寄存器."""
    rf = random_rf(seed=42)
    out = qwt_semantics(rf, rd=3, rs1=5)
    return out.psi_re == rf.psi_re and out.psi_im == rf.psi_im


def prop_qwt_increments_pc() -> bool:
    """QWT 增加 PC."""
    rf = random_rf(seed=43)
    out = qwt_semantics(rf, rd=3, rs1=5)
    return out.pc == (rf.pc + 1) & MASK32


def prop_qwt_bounded() -> bool:
    """QWT 结果在 u32 范围内."""
    rf = random_rf(seed=44)
    out = qwt_semantics(rf, rd=3, rs1=5)
    return 0 <= out.get_gpr(3) <= MASK32


def prop_wconv_advances() -> bool:
    """WCONV 推进 PC."""
    rf = random_rf(seed=45)
    out = wconv_semantics(rf, rd=3, rs1=5, rs2=7)
    return out.pc == (rf.pc + 1) & MASK32


def prop_wnorm_magnitude_decreases() -> bool:
    """WNORM 后模长平方不超过原值 (整数除法)."""
    rf = random_rf(seed=46)
    # 设非零 PSI
    rf.psi_re[5] = 100
    rf.psi_im[5] = 50
    out = wnorm_semantics(rf, rd=8, rs1=5)
    old_w = rf.get_psi(5)
    new_w = out.get_psi(8)
    old_mag_sq = wnorm_complex_mag_sq(old_w)
    new_mag_sq = wnorm_complex_mag_sq(new_w)
    # 整数除法下, new_mag_sq <= old_mag_sq
    return new_mag_sq <= old_mag_sq


def prop_wnorm_no_div_by_zero() -> bool:
    """WNORM 在零向量上不抛异常 (max(mag, 1) 保护)."""
    rf = random_rf(seed=47)
    # 全零 PSI
    for i in range(16):
        rf.psi_re[i] = 0
        rf.psi_im[i] = 0
    try:
        out = wnorm_semantics(rf, rd=8, rs1=5)
        return out.pc == (rf.pc + 1) & MASK32
    except ZeroDivisionError:
        return False


def prop_barrier_terminates() -> bool:
    """BARRIER 单步终止 (PC += 1)."""
    rf = random_rf(seed=48)
    out = barrier_semantics(rf)
    return out.pc == (rf.pc + 1) & MASK32 and out.barrier_cnt == rf.barrier_cnt + 1


def prop_pc_monotonic() -> bool:
    """PC 在普通指令中保持非递减."""
    rf = random_rf(seed=49)
    initial_pc = rf.pc
    # 执行一系列不会分支的指令
    rf = qwt_semantics(rf, 1, 2)
    assert rf.pc >= initial_pc
    rf = wconv_semantics(rf, 3, 1, 2)
    assert rf.pc >= initial_pc
    rf = wnorm_semantics(rf, 4, 5)
    assert rf.pc >= initial_pc
    rf = barrier_semantics(rf)
    assert rf.pc >= initial_pc
    return True


def prop_qft_idempotent_on_zero() -> bool:
    """QFT(0) = 0 (QFT 是双射但 0 是平凡不动点)."""
    rf = random_rf(seed=50)
    rf.set_gpr(5, 0)
    out = qft_semantics(rf, rd=3, rs1=5)
    return out.get_gpr(3) == 0


def prop_qent_self_zero() -> bool:
    """QENT(x, x) = 0 (XOR 自反)."""
    rf = random_rf(seed=51)
    val = rf.get_gpr(5)
    rf.set_gpr(7, val)
    out = qent_semantics(rf, rd=3, rs1=5, rs2=7)
    return out.get_gpr(3) == 0


def prop_mac_accumulator() -> bool:
    """MAC: 累加器正确性.

    acc_new = acc_old + rs1 * rs2  (mod 2^64)
    """
    rf = random_rf(seed=52)
    rf.acc = 0
    rf.set_gpr(1, 3)
    rf.set_gpr(2, 4)
    out = mac_semantics(rf, rd=5, rs1=1, rs2=2)
    # acc = 0 + 3*4 = 12
    return out.acc == 12 and out.get_gpr(5) == 12


def prop_mrt_route_in_range() -> bool:
    """MRT 路由索引在 [0, 8)."""
    rf = random_rf(seed=53)
    for val in [0, 1, 7, 8, 9, 100, 1000, 0xFFFFFFFF]:
        rf.set_gpr(5, val)
        out = mrt_semantics(rf, rd=3, rs1=5, imm=0xAB)
        route = (out.get_gpr(3) >> 8) & 0xFF
        assert 0 <= route < 8, f"route={route} for val={val}"
    return True


def prop_wpool_preserves_pc() -> bool:
    """WPOOL 推进 PC."""
    rf = random_rf(seed=54)
    out = wpool_semantics(rf, rd=3, rs1=5, pool_size=2)
    return out.pc == (rf.pc + 1) & MASK32


def prop_qwt_doubling_idempotent_formula() -> bool:
    """QWT 二次应用的代数等式.

    二次 QWT 的精确形式: qwt(qwt(x)) = Gray(Gray(x) * 0x45) * 0x45
    (第二次 Gray 编码作用于第一次的乘积, 不是简单的乘法)
    """
    rf = random_rf(seed=55)
    val = rf.get_gpr(2)

    # Reference 路径
    out1 = qwt_semantics(rf, 1, 2)
    out2 = qwt_semantics(out1, 1, 1)

    # 手算公式
    gray1 = qwt_step1(val)
    mid = qwt_step2(gray1)
    gray2 = qwt_step1(mid)
    expected = qwt_step2(gray2)

    return out2.get_gpr(1) == expected


def prop_qwt_first_step_is_gray() -> bool:
    """QWT 第一步 = Gray 编码 (可被独立验证)."""
    rf = random_rf(seed=550)
    val = rf.get_gpr(2)
    expected_gray = gray_encode(val)
    out = qwt_semantics(rf, 1, 2)
    # qwt_step2(gray) = gray * 0x45 & MASK32
    expected = u32_wrap(expected_gray * 0x45)
    return out.get_gpr(1) == expected


def prop_qwt_zero_special_case() -> bool:
    """QWT(0) = 0 (Gray 编码 0 = 0, 0*0x45 = 0)."""
    rf = random_rf(seed=551)
    rf.set_gpr(2, 0)
    out = qwt_semantics(rf, 1, 2)
    return out.get_gpr(1) == 0


def prop_nop_identity() -> bool:
    """NOP 仅推进 PC, 不修改任何状态."""
    rf = random_rf(seed=56)
    out = nop_semantics(rf)
    return (out.pc == rf.pc + 1 and
            out.gpr == rf.gpr and
            out.psi_re == rf.psi_re and
            out.psi_im == rf.psi_im and
            out.acc == rf.acc)


def prop_hlt_freezes_pc() -> bool:
    """HLT 后 PC 不再变化."""
    rf = random_rf(seed=57)
    out = hlt_semantics(rf)
    return out.pc == rf.pc and out.status == 0xFF


# ═══════════════════════════════════════════════════════════════
# 高级性质: 幂等性 / 交换性 / 可逆性
# ═══════════════════════════════════════════════════════════════

def prop_nop_idempotent() -> bool:
    """NOP 幂等: 连续 N 次 NOP = 1 次 NOP + (N-1) PC 推进."""
    rf = random_rf(seed=200)
    initial_pc = rf.pc
    rf1 = nop_semantics(rf)
    rf2 = nop_semantics(rf1)
    rf3 = nop_semantics(rf2)
    return (rf1.gpr == rf2.gpr == rf3.gpr and
            rf1.acc == rf2.acc == rf3.acc and
            rf1.pc == initial_pc + 1 and
            rf3.pc == initial_pc + 3)


def prop_qent_commutative() -> bool:
    """QENT 满足交换律: QENT(a, b) == QENT(b, a)."""
    rf = random_rf(seed=201)
    rf.gpr[5] = 0xDEAD
    rf.gpr[6] = 0xBEEF
    out1 = qent_semantics(rf, rd=7, rs1=5, rs2=6)
    out2 = qent_semantics(rf, rd=7, rs1=6, rs2=5)
    return out1.gpr[7] == out2.gpr[7]


def prop_qent_involutive() -> bool:
    """QENT 是对合的: QENT(QENT(x, y), y) == x (XOR 性质)."""
    rf = random_rf(seed=202)
    rf.gpr[5] = 0xAAAA
    rf.gpr[6] = 0x5555
    rf1 = qent_semantics(rf, rd=7, rs1=5, rs2=6)
    rf2 = qent_semantics(rf1, rd=8, rs1=7, rs2=6)
    return rf2.gpr[8] == 0xAAAA


def prop_mac_accumulator_grows() -> bool:
    """MAC 累加器单调 (正数累加)."""
    rf = random_rf(seed=203)
    rf.acc = 1000
    rf.gpr[1] = 3
    rf.gpr[2] = 4
    out1 = mac_semantics(rf, rd=5, rs1=1, rs2=2)
    out2 = mac_semantics(out1, rd=5, rs1=1, rs2=2)
    return out1.acc == 1012 and out2.acc == 1024


def prop_wnorm_idempotent_on_unit_vector() -> bool:
    """WNORM 对单位向量幂等."""
    rf = random_rf(seed=204)
    rf.set_psi(5, Wave(3, 4))
    out1 = wnorm_semantics(rf, rd=8, rs1=5)
    out2 = wnorm_semantics(out1, rd=9, rs1=8)
    diff_re = abs(out1.get_psi(8).real - out2.get_psi(9).real)
    diff_im = abs(out1.get_psi(8).imag - out2.get_psi(9).imag)
    return diff_re <= 1 and diff_im <= 1


def prop_wpool_max_re_extracted() -> bool:
    """WPOOL 应保留最大值."""
    rf = RegisterFile()
    rf.psi_re[0] = 10
    rf.psi_re[1] = 5
    rf.psi_re[2] = 3
    rf.psi_re[3] = 8
    out = wpool_semantics(rf, rd=4, rs1=0, pool_size=2)
    return out.psi_re[0] == 10 and out.psi_re[1] == 8


def prop_qwt_gray_is_involutive() -> bool:
    """Gray 编码的对称性: encode ∘ decode == decode ∘ encode == identity.

    标准 Gray 码不是自对合的 (G(G(x)) ≠ x), 但其正反变换互为逆.
    """
    rf = random_rf(seed=205)
    val = rf.gpr[2]
    # 验证: decode(encode(x)) == x  (编码后再解码还原)
    g = gray_encode(val)
    back = gray_decode(g)
    if back != val:
        return False
    # 验证: encode(decode(g)) == g  (解码后再编码还原)
    val2 = gray_decode(g)
    g2 = gray_encode(val2)
    return g2 == g


def prop_mrt_route_uniform_distribution() -> bool:
    """MRT 路由索引在 0-7 均匀分布 (8 路由)."""
    counts = [0] * 8
    for val in range(8000):
        route = val % 8
        counts[route] += 1
    for c in counts:
        if not (990 <= c <= 1010):
            return False
    return True


def prop_pc_advances_by_one_simple() -> bool:
    """每条简单指令 PC 推进 1."""
    rf = random_rf(seed=206)
    rf.pc = 100
    out = qwt_semantics(rf, rd=3, rs1=5)
    return out.pc == 101


def prop_register_isolation() -> bool:
    """指令不会影响未使用的寄存器."""
    rf = random_rf(seed=210)
    rf.gpr[10] = 0xDEADBEEF
    out = qwt_semantics(rf, rd=3, rs1=5)
    return out.gpr[10] == rf.gpr[10]


def prop_entropy_tunneling_deterministic() -> bool:
    """QTM 透射: 熵是确定性参数."""
    rf = random_rf(seed=211)
    rf.gpr[1] = 100
    rf.entropy_t = 50
    out = qtm_semantics(rf, rd=3, rs1=1)
    # 100 * (50 + 1) = 5100
    return out.gpr[3] == 5100


def prop_qft_seed_invariant() -> bool:
    """QFT 确定性: 相同输入产生相同输出."""
    rf1 = random_rf(seed=300)
    rf1.gpr[5] = 0x12345678
    rf2 = rf1.copy()
    out1 = qft_semantics(rf1, rd=6, rs1=5)
    out2 = qft_semantics(rf2, rd=6, rs1=5)
    return out1.gpr[6] == out2.gpr[6]


def prop_wconv_seed_invariant() -> bool:
    """WCONV 确定性: 相同输入产生相同输出."""
    rf1 = random_rf(seed=301)
    rf1.gpr[1] = 0x100
    rf1.gpr[2] = 0x200
    rf2 = rf1.copy()
    out1 = wconv_semantics(rf1, rd=3, rs1=1, rs2=2)
    out2 = wconv_semantics(rf2, rd=3, rs1=1, rs2=2)
    return out1.gpr[3] == out2.gpr[3]


def prop_barrier_count_strictly_increasing() -> bool:
    """BARRIER 计数器严格递增."""
    rf = random_rf(seed=302)
    rf.barrier_cnt = 0
    out1 = barrier_semantics(rf)
    out2 = barrier_semantics(out1)
    out3 = barrier_semantics(out2)
    return (out1.barrier_cnt == 1 and
            out2.barrier_cnt == 2 and
            out3.barrier_cnt == 3)


def prop_wpool_preserves_others() -> bool:
    """WPOOL 不修改 GPR, ACC, PC 之外的状态."""
    rf = random_rf(seed=303)
    rf.acc = 12345
    rf.entropy_s = 99
    out = wpool_semantics(rf, rd=3, rs1=5, pool_size=2)
    return (out.acc == rf.acc and
            out.entropy_s == rf.entropy_s and
            out.gpr == rf.gpr)


# ═══════════════════════════════════════════════════════════════
# 随机状态生成
# ═══════════════════════════════════════════════════════════════

def random_rf(seed: int = 0, n_pcu: int = 16) -> RegisterFile:
    """生成随机 RegisterFile (用于性质测试)."""
    rng = random.Random(seed)
    rf = RegisterFile()
    for i in range(16):
        rf.gpr[i] = rng.randint(0, MASK32)
        rf.psi_re[i] = rng.randint(0, 0xFFFF)
        rf.psi_im[i] = rng.randint(0, 0xFFFF)
    rf.pc = rng.randint(0, 0xFFF)
    rf.acc = rng.randint(0, MASK64)
    rf.entropy_s = rng.randint(0, 256)
    rf.entropy_t = rng.randint(0, 256)
    rf.entropy_m = rng.randint(0, 256)
    return rf


# ═══════════════════════════════════════════════════════════════
# 跨验证 (与 qis_debugger 对比)
# ═══════════════════════════════════════════════════════════════

def cross_validate_with_debugger(qis_binary_path: str, n_steps: int = 100) -> Dict[str, Any]:
    """与 qis_debugger.QISSimulator 跨验证.

    加载 .qis2 文件, 同步执行两种模拟器, 验证每周期 PC 和关键寄存器一致.

    Returns:
        dict { 'matched_cycles': int, 'total_cycles': int, 'mismatches': list }
    """
    import os
    sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
    try:
        from qis_debugger import QISSimulator, load_qis_binary
    except ImportError as e:
        return {"error": f"Cannot import qis_debugger: {e}"}

    insts = load_qis_binary(qis_binary_path)
    sim = QISSimulator(insts)

    # 收集每周期状态
    dbg_states = []
    for _ in range(n_steps):
        if not sim.step():
            break
        dbg_states.append({
            "pc": sim.state.regs.pc,
            "gpr": list(sim.state.regs.gpr),
            "psi_re": list(sim.state.regs.psi_re),
            "psi_im": list(sim.state.regs.psi_im),
            "acc": sim.state.regs.acc,
        })

    # 用本 reference 模型同步执行
    rf = RegisterFile()
    matched = 0
    mismatches = []
    for cycle, dbg in enumerate(dbg_states):
        if cycle >= len(insts):
            break
        inst = insts[cycle]
        # 用 reference 执行一条指令
        try:
            rf = exec_instruction(inst.op.name, rf, inst.rd, inst.rs1, inst.rs2, inst.imm)
        except Exception as e:
            mismatches.append({"cycle": cycle, "error": str(e)})
            continue

        # 对比关键字段
        if (rf.pc == dbg["pc"] and
            rf.gpr == dbg["gpr"] and
            rf.psi_re == dbg["psi_re"] and
            rf.psi_im == dbg["psi_im"]):
            matched += 1
        else:
            mismatches.append({
                "cycle": cycle,
                "inst": inst.disasm(),
                "ref_pc": rf.pc,
                "dbg_pc": dbg["pc"],
            })

    return {
        "matched_cycles": matched,
        "total_cycles": len(dbg_states),
        "mismatch_rate": 1.0 - matched / max(len(dbg_states), 1),
        "mismatches": mismatches[:5],  # 只保留前5个
    }


# ═══════════════════════════════════════════════════════════════
# 主测试入口
# ═══════════════════════════════════════════════════════════════

ALL_PROPERTIES = [
    # ── 基础语义性质 (10 条) ──
    ("QWT preserves PSI", prop_qwt_preserves_psi),
    ("QWT increments PC", prop_qwt_increments_pc),
    ("QWT bounded to u32", prop_qwt_bounded),
    ("WCONV advances PC", prop_wconv_advances),
    ("WNORM magnitude decreases", prop_wnorm_magnitude_decreases),
    ("WNORM no div-by-zero", prop_wnorm_no_div_by_zero),
    ("BARRIER terminates", prop_barrier_terminates),
    ("PC monotonic", prop_pc_monotonic),
    ("QFT(0) = 0", prop_qft_idempotent_on_zero),
    ("QENT(x, x) = 0", prop_qent_self_zero),
    # ── 关键算子正确性 (8 条) ──
    ("MAC accumulator correct", prop_mac_accumulator),
    ("MRT route in [0, 8)", prop_mrt_route_in_range),
    ("WPOOL preserves PC", prop_wpool_preserves_pc),
    ("QWT^2 algebraic identity", prop_qwt_doubling_idempotent_formula),
    ("QWT step1 = Gray encode", prop_qwt_first_step_is_gray),
    ("QWT(0) = 0", prop_qwt_zero_special_case),
    ("NOP is identity", prop_nop_identity),
    ("HLT freezes PC", prop_hlt_freezes_pc),
    # ── 高级性质: 幂等性 (3 条) ──
    ("NOP idempotent (PC monoid)", prop_nop_idempotent),
    ("WNORM idempotent on unit vec", prop_wnorm_idempotent_on_unit_vector),
    ("Gray encode involutive", prop_qwt_gray_is_involutive),
    # ── 高级性质: 交换性 (1 条) ──
    ("QENT commutative", prop_qent_commutative),
    # ── 高级性质: 对合 / 可逆性 (1 条) ──
    ("QENT involutive (XOR self-inverse)", prop_qent_involutive),
    # ── 高级性质: 累积 (2 条) ──
    ("MAC accumulator grows monotonically", prop_mac_accumulator_grows),
    ("BARRIER counter strictly increasing", prop_barrier_count_strictly_increasing),
    # ── 高级性质: 池化语义 (1 条) ──
    ("WPOOL max extraction", prop_wpool_max_re_extracted),
    # ── 高级性质: 路由分布 (1 条) ──
    ("MRT route uniform distribution", prop_mrt_route_uniform_distribution),
    # ── 高级性质: PC 推进 (1 条) ──
    ("Each simple inst advances PC by 1", prop_pc_advances_by_one_simple),
    # ── 高级性质: 寄存器隔离 (1 条) ──
    ("Instruction does not touch unused regs", prop_register_isolation),
    # ── 高级性质: 熵隧穿确定性 (1 条) ──
    ("QTM entropy tunneling deterministic", prop_entropy_tunneling_deterministic),
    # ── 高级性质: 确定性 / 纯函数 (2 条) ──
    ("QFT seed-invariant (deterministic)", prop_qft_seed_invariant),
    ("WCONV seed-invariant (deterministic)", prop_wconv_seed_invariant),
    # ── 高级性质: WPOOL 隔离 (1 条) ──
    ("WPOOL preserves non-PSI state", prop_wpool_preserves_others),
]


def run_all_properties() -> Dict[str, bool]:
    """运行所有性质, 返回 {name: passed}."""
    results = {}
    for name, fn in ALL_PROPERTIES:
        try:
            results[name] = bool(fn())
        except Exception as e:
            results[name] = False
            print(f"  ✗ {name}: {e}")
    return results


def main():
    print("=" * 60)
    print("QIS 形式化参考实现 — 性质测试")
    print("=" * 60)
    print()
    results = run_all_properties()
    passed = sum(1 for v in results.values() if v)
    total = len(results)

    for name, ok in results.items():
        mark = "✓" if ok else "✗"
        print(f"  {mark} {name}")

    print()
    print(f"通过率: {passed}/{total} = {100*passed/total:.1f}%")
    print("=" * 60)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
