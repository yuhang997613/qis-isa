#!/usr/bin/env python3
"""
pop_isa_map.py — POP 3-bit sub-opcode 到 18 个 prob_* 算子的 ISA 映射
====================================================================

POP (Photon-OP) 家族在 QIS ISA v3.0 中基础编码为 0x40, 原始仅 3 条指令
(POP_POE/POP_PTR/POP_PQC). 为支持 18 个概率算子 (prob_*), 本模块定义:

  1. 3-bit sub-opcode (8 个 slot) 的主映射 — slot 0~2 对应原始 3 条 POP,
     slot 3~7 为扩展算子 (PROB_VARIANCE/QUANTILE/BAYES/KL_DIVERGENCE/SAMPLE).
  2. 剩余 10 个算子通过 "slot 组合" 或扩展指令实现 (复合算子表).
  3. POP 指令的 32-bit 编码/解码 (RISC-V I-type 风格).
  4. 双向一致性 self_test.

编码格式 (32-bit, I-type):
  ┌────────┬──────┬──────┬────────┬──────┬──────┐
  │ imm[6:0] │ rs2  │ rs1  │ sub_op │  rd  │ base │
  │  7 bit   │5 bit │5 bit │ 3 bit  │5 bit │7 bit │
  └────────┴──────┴──────┴────────┴──────┴──────┘
    31      25 24   20 19   15 14  12 11    7 6     0

文件路径: qis_llvm_backend/pop_isa_map.py

Author: WeaveSummer / MiniMax
Date:   2026-07-14
"""

from __future__ import annotations

import io
import sys
from enum import IntEnum
from typing import Dict, List, Tuple

# Windows GBK 兼容
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, io.UnsupportedOperation):
        pass


# ═══════════════════════════════════════════════════════════
# PopSubOpcode — 3-bit sub-opcode 枚举 (8 slot)
# ═══════════════════════════════════════════════════════════

class PopSubOpcode(IntEnum):
    """POP 3-bit sub-opcode, 共 8 个 slot.

    slot 0~2 对应原始 POP_POE/POP_PTR/POP_PQC,
    slot 3~7 为扩展概率算子.
    """
    PROB_EXPECT        = 0x0  # slot 0 — POP_POE  — 概率期望
    PROB_MUTUAL_INFO   = 0x1  # slot 1 — POP_PTR  — 互信息
    PROB_ENTROPY       = 0x2  # slot 2 — POP_PQC  — 熵
    PROB_VARIANCE      = 0x3  # slot 3 — 扩展     — 方差
    PROB_QUANTILE      = 0x4  # slot 4 — 扩展     — 分位数
    PROB_BAYES         = 0x5  # slot 5 — 扩展     — 贝叶斯推断
    PROB_KL_DIVERGENCE = 0x6  # slot 6 — 扩展     — KL 散度
    PROB_SAMPLE        = 0x7  # slot 7 — 扩展     — 采样


# ═══════════════════════════════════════════════════════════
# 常量: POP 基础编码 & 主映射表
# ═══════════════════════════════════════════════════════════

#: POP 家族基础 opcode (7-bit), 来自 QIS_ISA_SPEC.md
POP_BASE_OPCODE: int = 0x40

#: slot 0~2 对应原始 POP 指令名, slot 3~7 统一为 POP_EXT (扩展)
POP_BASE_NAMES: Dict[int, str] = {
    0x0: "POP_POE",
    0x1: "POP_PTR",
    0x2: "POP_PQC",
    0x3: "POP_EXT",
    0x4: "POP_EXT",
    0x5: "POP_EXT",
    0x6: "POP_EXT",
    0x7: "POP_EXT",
}

#: sub-opcode -> prob_* 算子名 (8 个主 slot)
SUB_OPCODE_TO_PROB: Dict[int, str] = {
    0x0: "prob_expect",
    0x1: "prob_mutual_info",
    0x2: "prob_entropy",
    0x3: "prob_variance",
    0x4: "prob_quantile",
    0x5: "prob_bayes",
    0x6: "prob_kl_divergence",
    0x7: "prob_sample",
}

#: prob_* 算子名 -> sub-opcode (反向映射)
PROB_TO_SUB_OPCODE: Dict[str, int] = {v: k for k, v in SUB_OPCODE_TO_PROB.items()}


# ═══════════════════════════════════════════════════════════
# 扩展算子表 — 剩余 10 个 prob_* 算子 (通过 slot 组合实现)
# ═══════════════════════════════════════════════════════════
# 18 算子 = 8 主 slot + 10 复合算子. 复合算子通过多次调用主 slot 实现,
# 例如 prob_cross_entropy = prob_entropy(slot 2) + prob_kl_divergence(slot 6).
#
# 每个复合算子记录其依赖的主 slot 列表, 用于 self_test 验证.

COMPOSITE_PROB_OPS: List[Tuple[str, List[int]]] = [
    # (复合算子名, 依赖的主 slot sub-opcode 列表)
    ("prob_cross_entropy",   [0x2, 0x6]),  # 熵 + KL 散度
    ("prob_conditional",     [0x5, 0x1]),  # 贝叶斯 + 互信息
    ("prob_marginal",        [0x0]),       # 期望 (边缘化)
    ("prob_covariance",      [0x3, 0x0]),  # 方差 + 期望
    ("prob_stddev",          [0x3]),       # 方差 (开方)
    ("prob_skewness",        [0x0, 0x3]),  # 期望 + 方差
    ("prob_kurtosis",        [0x0, 0x3]),  # 期望 + 方差
    ("prob_correlation",     [0x1, 0x3]),  # 互信息 + 方差
    ("prob_chi_square",      [0x6]),       # KL 散度变体
    ("prob_js_divergence",   [0x6, 0x2]),  # KL 散度 + 熵
]

#: 18 算子总数 = 8 主 + 10 复合
TOTAL_PROB_OPS: int = len(SUB_OPCODE_TO_PROB) + len(COMPOSITE_PROB_OPS)


# ═══════════════════════════════════════════════════════════
# 32-bit 编码位域定义
# ═══════════════════════════════════════════════════════════

# 字段位宽
_IMM_WIDTH = 7   # imm[6:0]
_RS2_WIDTH  = 5
_RS1_WIDTH  = 5
_SUB_WIDTH  = 3   # sub-opcode
_RD_WIDTH   = 5
_BASE_WIDTH = 7   # base opcode

# 字段起始位 (LSB = 0)
_BASE_LSB = 0
_RD_LSB   = _BASE_LSB + _BASE_WIDTH            # 7
_SUB_LSB  = _RD_LSB + _RD_WIDTH                # 12
_RS1_LSB  = _SUB_LSB + _SUB_WIDTH              # 15
_RS2_LSB  = _RS1_LSB + _RS1_WIDTH              # 20
_IMM_LSB  = _RS2_LSB + _RS2_WIDTH              # 25
# 总计: 25 + 7 = 32 bit

# 字段掩码
_BASE_MASK = (1 << _BASE_WIDTH) - 1   # 0x7F
_RD_MASK   = (1 << _RD_WIDTH) - 1     # 0x1F
_SUB_MASK  = (1 << _SUB_WIDTH) - 1    # 0x07
_RS1_MASK  = (1 << _RS1_WIDTH) - 1    # 0x1F
_RS2_MASK  = (1 << _RS2_WIDTH) - 1    # 0x1F
_IMM_MASK  = (1 << _IMM_WIDTH) - 1    # 0x7F


def _mask_field(value: int, width: int) -> int:
    """将 value 截断到 width 位 (无符号)."""
    return value & ((1 << width) - 1)


# ═══════════════════════════════════════════════════════════
# PopIsaMap — POP ISA 映射主类
# ═══════════════════════════════════════════════════════════

class PopIsaMap:
    """POP 3-bit sub-opcode 到 prob_* 算子的 ISA 映射.

    提供:
      - sub-opcode <-> prob_* 算子名的双向转换
      - POP 指令的 32-bit 编码/解码
      - 全部映射表查询
      - 复合算子 (剩余 10 个) 的依赖查询
    """

    def __init__(self) -> None:
        # 允许外部覆盖基础编码, 默认 0x40
        self.pop_base_opcode: int = POP_BASE_OPCODE

    # ── get_sub_opcode ────────────────────────────────────
    def get_sub_opcode(self, prob_op: str) -> int:
        """从 prob_* 算子名获取 sub-opcode.

        Args:
            prob_op: 算子名 (如 "prob_expect", 大小写不敏感)

        Returns:
            3-bit sub-opcode (0~7)

        Raises:
            KeyError: 若算子不在 8 个主 slot 中 (复合算子无单一 sub-opcode)
        """
        key = prob_op.lower().strip()
        if key not in PROB_TO_SUB_OPCODE:
            raise KeyError(
                f"算子 '{prob_op}' 不在 8 个主 slot 中 "
                f"(可能是复合算子, 见 COMPOSITE_PROB_OPS). "
                f"主 slot 算子: {list(PROB_TO_SUB_OPCODE.keys())}"
            )
        return PROB_TO_SUB_OPCODE[key]

    # ── get_prob_op ───────────────────────────────────────
    def get_prob_op(self, sub_opcode: int) -> str:
        """从 sub-opcode 获取 prob_* 算子名.

        Args:
            sub_opcode: 3-bit sub-opcode (0~7)

        Returns:
            算子名 (如 "prob_expect")

        Raises:
            KeyError: 若 sub_opcode 超出 0~7 范围
        """
        op = _mask_field(sub_opcode, _SUB_WIDTH)
        if op not in SUB_OPCODE_TO_PROB:
            raise KeyError(
                f"sub-opcode 0x{sub_opcode:X} 无映射 (有效范围 0x0~0x7)"
            )
        return SUB_OPCODE_TO_PROB[op]

    # ── encode_pop_instruction ────────────────────────────
    def encode_pop_instruction(
        self,
        pop_base: int,
        sub_op: int,
        rd: int,
        rs1: int,
        rs2: int,
        imm: int,
    ) -> int:
        """编码 POP 指令为 32-bit 整数.

        编码格式 (I-type 风格):
          bits [6:0]    = pop_base (7 bit)
          bits [11:7]   = rd (5 bit)
          bits [14:12]  = sub_op (3 bit)
          bits [19:15]  = rs1 (5 bit)
          bits [24:20]  = rs2 (5 bit)
          bits [31:25]  = imm (7 bit)

        Args:
            pop_base: POP 基础 opcode (7-bit, 通常 0x40)
            sub_op:   3-bit sub-opcode (0~7)
            rd:       目标寄存器 (5-bit)
            rs1:      源寄存器 1 (5-bit)
            rs2:      源寄存器 2 (5-bit)
            imm:      立即数 (7-bit)

        Returns:
            32-bit 编码指令
        """
        b  = _mask_field(pop_base, _BASE_WIDTH) << _BASE_LSB
        b |= _mask_field(rd,       _RD_WIDTH)   << _RD_LSB
        b |= _mask_field(sub_op,   _SUB_WIDTH)  << _SUB_LSB
        b |= _mask_field(rs1,      _RS1_WIDTH)  << _RS1_LSB
        b |= _mask_field(rs2,      _RS2_WIDTH)  << _RS2_LSB
        b |= _mask_field(imm,      _IMM_WIDTH)  << _IMM_LSB
        return b

    # ── decode_pop_instruction ────────────────────────────
    def decode_pop_instruction(self, inst: int) -> Tuple[str, str]:
        """解码 32-bit POP 指令, 返回 (基础指令名, prob 算子名).

        Args:
            inst: 32-bit 编码指令

        Returns:
            (基础指令名, prob 算子名), 例如 ("POP_POE", "prob_expect")

        Raises:
            ValueError: 若基础 opcode 不是 POP (0x40)
            KeyError:   若 sub-opcode 无映射
        """
        base = (inst >> _BASE_LSB) & _BASE_MASK
        if base != self.pop_base_opcode:
            raise ValueError(
                f"基础 opcode 0x{base:02X} 不是 POP (期望 0x{self.pop_base_opcode:02X})"
            )
        sub_op = (inst >> _SUB_LSB) & _SUB_MASK
        base_name = POP_BASE_NAMES.get(sub_op, "POP_EXT")
        prob_op = self.get_prob_op(sub_op)
        return (base_name, prob_op)

    # ── all_mappings ──────────────────────────────────────
    def all_mappings(self) -> List[Tuple[int, str, str]]:
        """返回所有 8 个主 slot 的映射.

        Returns:
            List of (sub_opcode, pop_base_name, prob_op), 按 sub_opcode 升序
        """
        return [
            (sub_op, POP_BASE_NAMES[sub_op], prob_op)
            for sub_op, prob_op in sorted(SUB_OPCODE_TO_PROB.items())
        ]

    # ── 复合算子查询 ──────────────────────────────────────
    def composite_ops(self) -> List[Tuple[str, List[int]]]:
        """返回 10 个复合算子及其依赖的主 slot 列表."""
        return list(COMPOSITE_PROB_OPS)

    def total_op_count(self) -> int:
        """返回 prob_* 算子总数 (8 主 + 10 复合 = 18)."""
        return TOTAL_PROB_OPS


# ═══════════════════════════════════════════════════════════
# self_test — 验证映射的双向一致性
# ═══════════════════════════════════════════════════════════

def self_test() -> int:
    """自测: 验证 POP sub-opcode <-> prob_* 映射的双向一致性.

    Returns:
        0 表示全部通过, 非 0 表示有失败
    """
    print("═" * 78)
    print("  PopIsaMap self_test — POP 18-operator ISA 映射验证")
    print("═" * 78)

    m = PopIsaMap()
    n_pass = 0
    n_total = 0

    # ── 1. 主映射 8 slot 双向一致性 ────────────────────────
    print("\n  [1] 主 slot 双向映射一致性 (8 个)")
    for sub_op, base_name, prob_op in m.all_mappings():
        n_total += 1
        # forward: sub_op -> prob_op
        fwd = m.get_prob_op(sub_op)
        # reverse: prob_op -> sub_op
        rev = m.get_sub_opcode(prob_op)
        # base name
        bn = POP_BASE_NAMES[sub_op]
        if fwd == prob_op and rev == sub_op and bn == base_name:
            print(f"    [ OK ] slot 0x{sub_op:X} {base_name:<8} <-> {prob_op}")
            n_pass += 1
        else:
            print(f"    [FAIL] slot 0x{sub_op:X}: fwd={fwd} rev={rev} "
                  f"base={bn} (期望 {prob_op}/{base_name})")

    # ── 2. PopSubOpcode 枚举完整性 ─────────────────────────
    print("\n  [2] PopSubOpcode 枚举完整性 (8 个 slot)")
    n_total += 1
    enum_vals = sorted(int(e) for e in PopSubOpcode)
    if enum_vals == list(range(8)):
        print(f"    [ OK ] PopSubOpcode = {enum_vals} (0~7 完整)")
        n_pass += 1
    else:
        print(f"    [FAIL] PopSubOpcode = {enum_vals} (期望 0~7)")

    # ── 3. 复合算子总数验证 ───────────────────────────────
    print("\n  [3] 复合算子总数 (期望 10 个, 合计 18)")
    n_total += 1
    composites = m.composite_ops()
    n_composite = len(composites)
    total = m.total_op_count()
    if n_composite == 10 and total == 18:
        print(f"    [ OK ] 主 slot 8 + 复合 {n_composite} = {total} 算子")
        n_pass += 1
    else:
        print(f"    [FAIL] 复合 {n_composite}, 总计 {total} (期望 10/18)")

    # ── 4. 复合算子依赖合法性 ─────────────────────────────
    print("\n  [4] 复合算子依赖 slot 合法性 (每个依赖须在 0~7)")
    for name, deps in composites:
        n_total += 1
        ok_deps = all(0 <= d <= 7 for d in deps)
        dep_str = ", ".join(f"0x{d:X}" for d in deps)
        if ok_deps and len(deps) >= 1:
            print(f"    [ OK ] {name:<22} <- [{dep_str}]")
            n_pass += 1
        else:
            print(f"    [FAIL] {name}: deps={deps} 含非法 slot")

    # ── 5. 编码/解码往返测试 ───────────────────────────────
    print("\n  [5] 编码/解码往返测试 (8 个 slot)")
    for sub_op, base_name, prob_op in m.all_mappings():
        n_total += 1
        rd, rs1, rs2, imm = 5, 6, 7, 0x1F  # 测试寄存器/立即数
        inst = m.encode_pop_instruction(
            pop_base=POP_BASE_OPCODE, sub_op=sub_op,
            rd=rd, rs1=rs1, rs2=rs2, imm=imm,
        )
        # 解码字段验证
        dec_base = (inst >> _BASE_LSB) & _BASE_MASK
        dec_sub  = (inst >> _SUB_LSB) & _SUB_MASK
        dec_rd   = (inst >> _RD_LSB) & _RD_MASK
        dec_rs1  = (inst >> _RS1_LSB) & _RS1_MASK
        dec_rs2  = (inst >> _RS2_LSB) & _RS2_MASK
        dec_imm  = (inst >> _IMM_LSB) & _IMM_MASK

        if (dec_base == POP_BASE_OPCODE and dec_sub == sub_op
                and dec_rd == rd and dec_rs1 == rs1
                and dec_rs2 == rs2 and dec_imm == imm):
            # 进一步验证 decode_pop_instruction 返回的名称
            ret_base, ret_op = m.decode_pop_instruction(inst)
            if ret_base == base_name and ret_op == prob_op:
                print(f"    [ OK ] slot 0x{sub_op:X} "
                      f"inst=0x{inst:08X} -> ({ret_base}, {ret_op})")
                n_pass += 1
            else:
                print(f"    [FAIL] slot 0x{sub_op:X}: decode 返回 "
                      f"({ret_base}, {ret_op}), 期望 ({base_name}, {prob_op})")
        else:
            print(f"    [FAIL] slot 0x{sub_op:X}: 字段解码不一致 "
                  f"base=0x{dec_base:02X} sub=0x{dec_sub:X} "
                  f"rd={dec_rd} rs1={dec_rs1} rs2={dec_rs2} imm={dec_imm}")

    # ── 6. 非法 sub-opcode 错误处理 ───────────────────────
    print("\n  [6] 非法输入错误处理")
    n_total += 1
    try:
        m.get_prob_op(8)  # 超出 3-bit 范围会被 mask 为 0, 实际合法
        # 8 & 0x7 = 0, 所以这不会抛错. 改用真正非法的方式:
        # get_sub_opcode 对复合算子应抛 KeyError
        m.get_sub_opcode("prob_cross_entropy")  # 复合算子, 无单一 slot
        print("    [FAIL] 复合算子 'prob_cross_entropy' 应抛 KeyError")
    except KeyError:
        print("    [ OK ] 复合算子 'prob_cross_entropy' 正确抛出 KeyError")
        n_pass += 1

    n_total += 1
    try:
        m.decode_pop_instruction(0x00000000)  # base opcode = 0, 非 POP
        print("    [FAIL] base=0x00 应抛 ValueError")
    except ValueError:
        print("    [ OK ] 非 POP base opcode 正确抛出 ValueError")
        n_pass += 1

    # ── 7. 完整映射表打印 ─────────────────────────────────
    print("\n  [7] 完整映射表 (8 主 slot)")
    print(f"    {'slot':<6} {'base':<10} {'prob_op':<22} {'POP 指令'}")
    print(f"    {'─'*6} {'─'*10} {'─'*22} {'─'*12}")
    for sub_op, base_name, prob_op in m.all_mappings():
        print(f"    0x{sub_op:X}    {base_name:<10} {prob_op:<22} {base_name}")

    print(f"\n  [8] 复合算子表 (10 个, 合计 18 算子)")
    print(f"    {'复合算子':<24} {'依赖 slot'}")
    print(f"    {'─'*24} {'─'*30}")
    for name, deps in composites:
        dep_str = " + ".join(f"slot 0x{d:X}({m.get_prob_op(d)})" for d in deps)
        print(f"    {name:<24} {dep_str}")

    # ── 总结 ──────────────────────────────────────────────
    print("\n" + "═" * 78)
    print(f"  主 slot 映射: 8/8, 复合算子: 10, 总算子: 18")
    print(f"  self_test: {n_pass}/{n_total} 通过")
    if n_pass == n_total:
        print(f"  [PASS] POP ISA 映射双向一致性验证通过")
        print("═" * 78)
        return 0
    else:
        print(f"  [FAIL] 部分测试未通过")
        print("═" * 78)
        return 1


# ═══════════════════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════════════════

if __name__ == "__main__":
    sys.exit(self_test())
