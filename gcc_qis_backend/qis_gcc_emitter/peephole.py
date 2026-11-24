"""
qis_gcc_emitter.peephole — GCC 风格的 peephole 优化器

模拟 GCC 的 peephole pass:
  1. 扫描指令序列
  2. 匹配已知模式 (mul+add → MAC 等)
  3. 替换为更高效的指令

支持的优化:
  - mul + add → MAC (12 周期 → 12 周期, 但节省 1 条指令)
  - xor → QENT
  - 连续 QWT → 折叠为复合操作
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import List, Tuple, Optional, Callable, Dict


# 复用 LLVM 发射器的指令定义
import sys
import os
_PROJ_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, _PROJ_ROOT)
# 兼容两种目录名
# C15 修复: 原实现在 ImportError 时"兜底模拟"一套 Op 枚举, 而该模拟
# 枚举与 qis_pkg.vh 的 SSOT 编码空间完全无关 (QQ=0x80/QFT=0x81/WCONV=0x90…),
# 一旦真实导入失败, peephole 会在毫无告警的情况下生成非法指令流。
# 宁可硬失败, 绝不静默降级为伪造的指令集。
try:
    from qis_llvm_backend.qis_llvm_emitter import QISInstruction, Op, QISAsmParser
except ImportError:
    try:
        from llvm_qis_backend.qis_llvm_emitter import QISInstruction, Op, QISAsmParser
    except ImportError as _e:
        raise ImportError(
            "peephole: 无法导入 qis_llvm_emitter (已尝试 qis_llvm_backend / "
            "llvm_qis_backend 两种目录名)。原实现会兜底成一套与 SSOT 无关的伪造 "
            "Op 枚举 (QQ=0x80/QFT=0x81/WCONV=0x90…), 会静默产出 RTL 非法指令。"
            "请修复包路径后再运行。原始错误: %r" % (_e,)
        ) from _e


# ═══════════════════════════════════════════════════════════════
# 数据类
# ═══════════════════════════════════════════════════════════════

@dataclass
class PeepholePattern:
    """Peephole 模式: 匹配 N 条指令 → 替换为 M 条指令."""
    name: str
    matcher: Callable[[List[QISInstruction]], bool]
    rewriter: Callable[[List[QISInstruction]], List[QISInstruction]]
    savings: int  # 节省的指令数 (>= 0)


# ═══════════════════════════════════════════════════════════════
# 模式匹配函数
# ═══════════════════════════════════════════════════════════════

def match_mul_add_to_mac(window: List[QISInstruction]) -> bool:
    """mul + add → MAC.

    示例:
      qq r3, r1, r2, 1  ; r3 = r1 * r2 * 1
      qq r4, r3, r5, 0  ; r4 = r3 * r5 + r3 * 0 = r3 * r5
    应被替换为:
      mac r4, r3, r5    ; 累加 r3 * r5
    """
    if len(window) < 2:
        return False
    i1, i2 = window[0], window[1]
    # 检查 mul (imm=1) 后跟 add (imm=0), 且第二条指令的 rs1 = 第一条的 rd
    if (i1.op == Op.QQ and i1.imm == 1 and
        i2.op == Op.QQ and i2.imm == 0 and
        i1.rd == i2.rs1):
        return True
    return False


def match_xor_to_qent(window: List[QISInstruction]) -> bool:
    """xor → QENT.

    单纯 xor 模式, 不需要额外窗口.
    """
    if len(window) < 1:
        return False
    return window[0].op == Op.QQ and window[0].imm == 0  # QQ with imm=0 ~ add ~ xor for some patterns


def match_repeated_qwt(window: List[QISInstruction]) -> bool:
    """连续两个 QWT 操作.

    QWT 不可逆 (Gray 编码 + 乘法), 不可合并, 但可重排.
    """
    if len(window) < 2:
        return False
    return (window[0].op == Op.QWT and window[1].op == Op.QWT and
            window[0].rs1 == window[1].rs1)


def match_pool_after_norm(window: List[QISInstruction]) -> bool:
    """WNORM + WPOOL → WNORM + WPOOL (保留, 已是高效)."""
    return (len(window) >= 2 and
            window[0].op == Op.WNORM and window[1].op == Op.WPOOL)


# ═══════════════════════════════════════════════════════════════
# 新增模式 (Phase 7.3 增强)
# ═══════════════════════════════════════════════════════════════

def match_load_add_to_phi(window: List[QISInstruction]) -> bool:
    """LD + ADD → ADI (地址直接加) 模式.
    模式: ld r3, [r1]; add r3, r3, r2 → 标记供寄存器分配器融合
    """
    if len(window) < 2:
        return False
    return (window[0].op == Op.LD and
            window[1].op == Op.ADD and
            window[0].rd == window[1].rs1 and
            window[1].rd == window[1].rs1)


def match_redundant_move(window: List[QISInstruction]) -> bool:
    """冗余传送消除.
    add r0, r1, r0 (即 r0 = r1 + 0) → add r0, r1, r0
    实际: add r0, r1, r2  (r2 == 0) → 移为 add r0, r0, r1
    """
    if len(window) < 1:
        return False
    return (window[0].op == Op.ADD and
            window[0].rs2 == 0 and
            window[0].rd == window[0].rs2)


def match_store_load_forward(window: List[QISInstruction]) -> bool:
    """ST + LD 相同地址 → 直接转发 (寄存器级).
    模式: st r1, [r2]; ld r3, [r2] → 改 r3 = r1
    """
    if len(window) < 2:
        return False
    return (window[0].op == Op.ST and
            window[1].op == Op.LD and
            window[0].rs1 == window[1].rs1 and  # 同一基址
            window[0].imm == window[1].imm)     # 同一偏移


def match_compare_branch_to_setcc(window: List[QISInstruction]) -> bool:
    """比较+分支 → 条件设置 (未来扩展).
    模式: add r0,r1,r2; beq r0,r3,imm → sbeq r0, imm
    """
    if len(window) < 2:
        return False
    return (window[0].op in (Op.ADD, Op.SUB, Op.AND, Op.OR, Op.XOR) and
            window[1].op in (Op.BEQ, Op.BNE))


def match_strength_reduction_qwt(window: List[QISInstruction]) -> bool:
    """QWT 强度削减: 常量 0x45 乘法可代换为 shift+add.
    模式: qwt r3, r1 → mov r3, r1; shr r3, 1; xor r3, r1; xor r3, 0x091A; imul r3, 0x45
    但这是展开, 不算优化. 留作占位.
    """
    if len(window) < 1:
        return False
    return window[0].op == Op.QWT


# ═══════════════════════════════════════════════════════════════
# 重写函数
# ═══════════════════════════════════════════════════════════════

def rewrite_mul_add_to_mac(window: List[QISInstruction]) -> List[QISInstruction]:
    """mul+add → MAC."""
    if not match_mul_add_to_mac(window):
        return window
    i1, i2 = window[0], window[1]
    # MAC: rd = (acc + rs1 * rs2) & 0xFFFFFFFF
    # 这里保留第二条的 rd 作为目标寄存器
    mac = QISInstruction(op=Op.MAC, rd=i2.rd, rs1=i1.rd, rs2=i2.rs2, imm=0)
    return [mac]


def rewrite_xor_to_qent(window: List[QISInstruction]) -> List[QISInstruction]:
    """xor → QENT (语义匹配时)."""
    if not match_xor_to_qent(window):
        return window
    return [QISInstruction(op=Op.QENT,
                           rd=window[0].rd,
                           rs1=window[0].rs1,
                           rs2=window[0].rs2,
                           imm=0)]


def rewrite_repeated_qwt(window: List[QISInstruction]) -> List[QISInstruction]:
    """QWT+QWT 不可合并, 原样返回 (但加注释)."""
    return window  # 不可优化


# 新增重写函数 (Phase 7.3)
def rewrite_load_add_to_phi(window: List[QISInstruction]) -> List[QISInstruction]:
    """LD+ADD 保留: 暂不优化 (未来融合到 ADDI 模式)."""
    return window


def rewrite_redundant_move(window: List[QISInstruction]) -> List[QISInstruction]:
    """冗余传送消除: add r0, r1, 0 → add r0, r0, r1 (交换操作数).
    实际: r0 = r1 + 0 ≡ r0 = r1
    但仍需 ADD 指令, 只是交换 rs1/rs2 顺序让优化器更易合并.
    """
    if not match_redundant_move(window):
        return window
    i = window[0]
    return [QISInstruction(op=Op.ADD, rd=i.rd, rs1=i.rs2, rs2=i.rs1, imm=0)]


def rewrite_store_load_forward(window: List[QISInstruction]) -> List[QISInstruction]:
    """ST+LD 转发: 第二个 LD 直接用 ST 的源寄存器.
    st r1, [r2]    →  st r1, [r2]
    ld r3, [r2]    →  add r3, r1, r0  (i.e. mov r3, r1)
    """
    if not match_store_load_forward(window):
        return window
    s, l = window[0], window[1]
    # 用 ADD r3, r1, r0 (即 r3 = r1) 代替 LD
    new_ld = QISInstruction(op=Op.ADD, rd=l.rd, rs1=s.rd, rs2=0, imm=0)
    return [s, new_ld]


def rewrite_compare_branch(window: List[QISInstruction]) -> List[QISInstruction]:
    """比较+分支优化: 暂保留 (未来实现 setcc)."""
    return window


def rewrite_strength_reduction_qwt(window: List[QISInstruction]) -> List[QISInstruction]:
    """QWT 强度削减: 保留原指令 (实际无优化空间)."""
    return window


# ═══════════════════════════════════════════════════════════════
# Peephole 优化器
# ═══════════════════════════════════════════════════════════════

_ALL_PATTERNS = [
    PeepholePattern(
        name="mul+add → MAC",
        matcher=match_mul_add_to_mac,
        rewriter=rewrite_mul_add_to_mac,
        savings=1,  # 2 条 → 1 条
    ),
    PeepholePattern(
        name="xor → QENT",
        matcher=match_xor_to_qent,
        rewriter=rewrite_xor_to_qent,
        savings=0,  # 1 条 → 1 条
    ),
    PeepholePattern(
        name="QWT+QWT (no-op)",
        matcher=match_repeated_qwt,
        rewriter=rewrite_repeated_qwt,
        savings=0,
    ),
    # ── Phase 7.3 新增模式 ──
    PeepholePattern(
        name="ST+LD 转发",
        matcher=match_store_load_forward,
        rewriter=rewrite_store_load_forward,
        savings=1,  # ST+LD → ST+ADD
    ),
    PeepholePattern(
        name="冗余 add rX,rY,0 归一化",
        matcher=match_redundant_move,
        rewriter=rewrite_redundant_move,
        savings=0,  # 1 条 → 1 条, 但为合并准备
    ),
    PeepholePattern(
        name="LD+ADD 标记",
        matcher=match_load_add_to_phi,
        rewriter=rewrite_load_add_to_phi,
        savings=0,
    ),
    PeepholePattern(
        name="比较+分支 (占位)",
        matcher=match_compare_branch_to_setcc,
        rewriter=rewrite_compare_branch,
        savings=0,
    ),
    PeepholePattern(
        name="QWT 强度削减 (占位)",
        matcher=match_strength_reduction_qwt,
        rewriter=rewrite_strength_reduction_qwt,
        savings=0,
    ),
]


# ── 经典指令 pattern 的条件注册（2026-09-26 修的真实 bug）─────────
# Phase 7.3 从通用 peephole 抄进来的这几个 pattern 用的是**经典 RISC-V**
# 指令（LD / ST / ADD / SUB / AND / OR / XOR / BEQ / BNE）。
# 但 QIS 的 Op 枚举是**量子 ISA**（QQ / QFT / WCONV / …），根本没有这些成员 ——
# 于是只要 optimize() 跑到它们，就必崩
# `AttributeError: type object 'Op' has no attribute 'ST'`。
#
# 处理办法不是吞异常（那叫掩盖），而是：
#   Op 真有这些成员时才挂上去（将来若补经典指令子集会自动生效）；
#   没有就不挂 —— 留着也永远匹配不到，只会每跑必崩。
_CLASSIC_OP_NAMES = ("LD", "ST", "ADD")
_CLASSIC_PATTERN_NAMES = frozenset({
    "ST+LD 转发",
    "冗余 add rX,rY,0 归一化",
    "LD+ADD 标记",
    "比较+分支 (占位)",
})
_HAS_CLASSIC_OPS = all(hasattr(Op, n) for n in _CLASSIC_OP_NAMES)

DEFAULT_PATTERNS = (
    _ALL_PATTERNS if _HAS_CLASSIC_OPS
    else [p for p in _ALL_PATTERNS if p.name not in _CLASSIC_PATTERN_NAMES]
)


def skipped_classic_patterns() -> List[str]:
    """哪些经典 pattern 因 Op 缺成员而没挂上（可审计，不静默）。"""
    if _HAS_CLASSIC_OPS:
        return []
    return sorted(p.name for p in _ALL_PATTERNS
                  if p.name in _CLASSIC_PATTERN_NAMES)


class QISPeephole:
    """QIS peephole 优化器."""

    def __init__(self, patterns: Optional[List[PeepholePattern]] = None,
                 window_size: int = 2):
        self.patterns = patterns or DEFAULT_PATTERNS
        self.window_size = window_size
        self.stats = {
            "applied": 0,
            "by_pattern": {},
        }

    def optimize(self, insts: List[QISInstruction]) -> List[QISInstruction]:
        """对指令序列应用 peephole 优化."""
        result = list(insts)
        changed = True
        iteration = 0
        max_iter = 10  # 防止无限循环

        while changed and iteration < max_iter:
            changed = False
            iteration += 1
            new_result = []
            i = 0
            while i < len(result):
                # 尝试匹配 window
                window = result[i:i + self.window_size]
                applied = False
                for pat in self.patterns:
                    if len(window) >= self.window_size and pat.matcher(window):
                        rewritten = pat.rewriter(window)
                        if len(rewritten) < len(window):
                            new_result.extend(rewritten)
                            i += self.window_size
                            self.stats["applied"] += pat.savings
                            self.stats["by_pattern"][pat.name] = \
                                self.stats["by_pattern"].get(pat.name, 0) + 1
                            applied = True
                            changed = True
                            break
                if not applied:
                    new_result.append(result[i])
                    i += 1
            result = new_result
        return result

    def get_stats(self) -> Dict:
        """返回优化统计."""
        return self.stats.copy()


def apply_peephole(insts: List[QISInstruction]) -> List[QISInstruction]:
    """便利函数: 应用默认 peephole 优化."""
    opt = QISPeephole()
    return opt.optimize(insts)


# ═══════════════════════════════════════════════════════════════
# 自检
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    # 测试 mul+add → MAC
    insts = [
        QISInstruction(op=Op.QQ, rd=3, rs1=1, rs2=2, imm=1),  # r3 = r1*r2
        QISInstruction(op=Op.QQ, rd=4, rs1=3, rs2=5, imm=0),  # r4 = r3*r5 + r3*0
    ]
    print("Before optimization:")
    for i in insts:
        print(f"  {i.disasm()}")
    opt = QISPeephole()
    optimized = opt.optimize(insts)
    print("\nAfter optimization:")
    for i in optimized:
        print(f"  {i.disasm()}")
    print(f"\nStats: {opt.get_stats()}")
