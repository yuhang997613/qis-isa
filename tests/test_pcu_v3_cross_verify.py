#!/usr/bin/env python3
"""
PCU v3 跨 SSOT 一致性验证

验证 pcu_definition.py (Python SSOT) 与 qis_pkg.vh (RTL SSOT) 的一致性:
1. ISA 指令数: PCU_V3.isa_count == qis_pkg.vh OP_ 定义数
2. ISA 族数: PCU_V3.isa_families == qis_pkg.vh FAMILY_ 定义数
3. 族计数: PCU_V3.isa_family_counts 与 qis_pkg.vh 实际 OP_ 定义数一致
4. 5 域接口: PCU_V3.domain_count == qis_pkg.vh QTM_DOMAIN_ 定义数
5. FSM_5D: PCU_V3.fsm_states == qis_pkg.vh FSM_5D_ 定义数
6. 耦合模式: PCU_V3.coupling_modes == qis_pkg.vh COUPLING_ 定义数

对应 SSOT:
- pcu_definition.py: PCU 规格 (Python SSOT)
- qis_rtl/qis_pkg.vh: 指令集编码 (RTL SSOT)
"""

import re
import sys
import os
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from pcu_definition import (
    PCU_V3, PCU_P2, QIS_V3_FAMILY_COUNTS, QIS_V3_TOTAL,
    QuantumDomain, FSM5DState, CouplingMode,
    COUPLING_NONZERO_EDGES, validate_v3_baseline,
    SSOT_NON_INSTRUCTION_OP_DEFINES, SSOT_RESERVED_QSYN_DEFINES,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
QIS_PKG = REPO_ROOT / "qis_rtl" / "qis_pkg.vh"


def _read_qis_pkg() -> str:
    return QIS_PKG.read_text(encoding="utf-8", errors="ignore")


def _count_defines(text: str, prefix: str) -> int:
    """统计 `define PREFIX_ 开头的定义数."""
    pattern = rf"`define\s+{re.escape(prefix)}\w+"
    return len(re.findall(pattern, text))


def _count_op_defines(text: str) -> int:
    """统计 OP_ 开头的指令操作码定义数 (排除 OP_NONE 等)."""
    matches = re.findall(r"`define\s+OP_(\w+)\s+8'h", text)
    return len(matches)


def _define_names(text: str, prefix: str) -> set:
    """返回**完整**宏名集合 (含前缀), 例如 {"OP_V4_PREFIX", ...}。

    坑: 早期这里写成 `define\\s+OP_(\\w+) 只捕获 "V4_PREFIX",
    与 pcu_definition 里用全名声明的排除集合对不上, 排除静默失效。
    """
    return set(re.findall(r"`define\s+(%s\w+)\s+8'h" % re.escape(prefix), text))


def _count_qsyn_defines(text: str) -> int:
    """v4.0 QSYN 协同族子码数 (排除保留的 QSYN_PAGE_EXT)."""
    return len(_define_names(text, "QSYN_") - SSOT_RESERVED_QSYN_DEFINES)


def _count_instruction_defines(text: str) -> int:
    """指令条数 = (OP_* − 前缀类) + (QSYN_* − 保留类) = 72 + 10 = 82.

    不能用 "OP_ 定义数 == 指令数" 的朴素等式: OP_V4_PREFIX 是**前缀字节**,
    本身不是一条指令; QSYN_PAGE_EXT 是保留引出符, 也不是指令。
    前缀/保留项在 pcu_definition 里显式声明, 不在这里硬编码。
    """
    ops = _define_names(text, "OP_") - SSOT_NON_INSTRUCTION_OP_DEFINES
    return len(ops) + _count_qsyn_defines(text)


def _count_family_defines(text: str) -> int:
    """统计 ISA 功能族数 = OP_ 定义占用的高半字节去重数.

    v3.4 之前这里数的是 `define FAMILY_* 宏个数, 但宏口径与功能族口径不等价:
    SEC 族跨 0xAx/0xBx 两个半字节却只有 1 个功能族, 而 v3.4 补了
    FAMILY_SEC_B / FAMILY_GWIDE / FAMILY_WOPX / FAMILY_EWOP / FAMILY_MOPX 之后
    宏数变成 17, 功能族仍是 16 —— 直接比宏数会把"宏改名"误报成"ISA 变了"。
    改用"OP_ 实际占用的 nibble 去重数"作为 RTL 侧族数, 与功能族口径一致。
    """
    nibbles = {int(v, 16) >> 4
               for v in re.findall(r"`define\s+OP_\w+\s+8'h([0-9A-Fa-f]{2})", text)}
    n = len(nibbles)
    # v4.0: QSYN 与 SYS 共享 0xF 半字节 (同 SCALAR/HYBRID 共享 0x9 的范式),
    # 故"占用半字节数"仍是 16, 但"功能族数"是 17 —— 两个口径必须分开说。
    if _count_qsyn_defines(text) > 0:
        n += 1
    return n


# 功能族 → 编码半字节。SCALAR/HYBRID 共享 0x9x, SEC 跨 0xAx/0xBx,
# 因此 0x9 两族必须按成员名切分, 不能只按半字节统计。
_FAMILY_NIBBLES = {
    "QOP": (0x0,), "WOP": (0x1,), "MOP": (0x2,), "TOP": (0x3,),
    "POP": (0x4,), "EMQ": (0x5,), "BRH": (0x6,), "LSU": (0x7,),
    "GWIDE": (0x8,), "SCALAR": (0x9,), "HYBRID": (0x9,),
    "SEC": (0xA, 0xB), "WOPX": (0xC,), "EWOP": (0xD,), "MOPX": (0xE,), "SYS": (0xF,),
}
_FAMILY_MEMBERS = {   # 仅共享半字节的族需要列成员
    "SCALAR": ("PASS", "ADD", "MUL", "MAX"),
    "HYBRID": ("H2LOG", "HADD", "HMUL", "HMAC", "HPACK", "HUNPACK"),
}


def _op_count_by_family(text: str) -> dict:
    """返回 {功能族名: qis_pkg.vh 中该族实际定义条数}.

    排除 SSOT_NON_INSTRUCTION_OP_DEFINES: OP_V4_PREFIX 的半字节是 0xF,
    不排除的话会被算进 SYS 族 (7 → 8), 与功能族口径冲突。
    """
    ops = [(n[3:], v) for n, v in      # n[3:] 剥掉 "OP_", 与 _FAMILY_MEMBERS 口径一致
           re.findall(r"`define\s+(OP_\w+)\s+8'h([0-9A-Fa-f]{2})", text)
           if n not in SSOT_NON_INSTRUCTION_OP_DEFINES]
    out = {}
    for fam, nibs in _FAMILY_NIBBLES.items():
        members = _FAMILY_MEMBERS.get(fam)
        if members:
            out[fam] = sum(1 for name, _ in ops if name in members)
        else:
            out[fam] = sum(1 for _, v in ops if (int(v, 16) >> 4) in nibs)
    # v4.0 QSYN: 子码是 QSYN_* 定义, 不属于 OP_ 命名空间, 单独统计
    out["QSYN"] = _count_qsyn_defines(text)
    return out


def _count_domain_defines(text: str) -> int:
    """统计 QTM_DOMAIN_ 开头的域定义数."""
    return _count_defines(text, "QTM_DOMAIN_")


def _count_fsm_defines(text: str) -> int:
    """统计 FSM_5D_ 开头的状态定义数."""
    return _count_defines(text, "FSM_5D_")


def _count_coupling_defines(text: str) -> int:
    """统计 COUPLING_ 开头的耦合模式定义数."""
    return _count_defines(text, "COUPLING_")


# ─── 测试 1: ISA 指令数一致 ─────────────────────────────────────

def test_isa_count_consistency():
    """PCU_V3.isa_count 应等于 qis_pkg.vh 实测指令数 (v4.0 = 82)."""
    text = _read_qis_pkg()
    rtl_count = _count_instruction_defines(text)
    assert PCU_V3.isa_count == rtl_count == 82, (
        f"ISA count mismatch: pcu_definition={PCU_V3.isa_count}, "
        f"qis_pkg.vh={rtl_count}, expected=82"
    )


# ─── 测试 2: ISA 族数一致 ───────────────────────────────────────

def test_family_count_consistency():
    """PCU_V3.isa_families 应等于 qis_pkg.vh 的 FAMILY_ 定义数."""
    text = _read_qis_pkg()
    rtl_families = _count_family_defines(text)
    assert PCU_V3.isa_families == rtl_families, (
        f"Family count mismatch: pcu_definition={PCU_V3.isa_families}, "
        f"qis_pkg.vh={rtl_families}"
    )


# ─── 测试 3: 族计数一致 ─────────────────────────────────────────

def test_family_counts_detail():
    """PCU_V3.isa_family_counts 之和应等于 82, 且逐族与 qis_pkg.vh 实测一致."""
    total = sum(QIS_V3_FAMILY_COUNTS.values())
    assert total == 82, f"Family counts sum = {total}, expected 82"
    # 逐族比对: 每个族的声明条数 == qis_pkg.vh 里该族实际定义的 OP_ 条数
    text = _read_qis_pkg()
    rtl_per_fam = _op_count_by_family(text)
    for fam, cnt in QIS_V3_FAMILY_COUNTS.items():
        rtl = rtl_per_fam.get(fam, 0)
        assert cnt == rtl, (
            f"Family {fam} count mismatch: pcu_definition={cnt}, qis_pkg.vh={rtl}"
        )
    # 检查每个族的计数 > 0
    for fam, cnt in QIS_V3_FAMILY_COUNTS.items():
        assert cnt > 0, f"Family {fam} has count {cnt}, expected > 0"


# ─── 测试 4: 5 域接口一致 ───────────────────────────────────────

def test_domain_count_consistency():
    """PCU_V3.domain_count 应等于 qis_pkg.vh 的 QTM_DOMAIN_ 定义数."""
    text = _read_qis_pkg()
    rtl_domains = _count_domain_defines(text)
    assert PCU_V3.domain_count == rtl_domains == 5, (
        f"Domain count mismatch: pcu_definition={PCU_V3.domain_count}, "
        f"qis_pkg.vh={rtl_domains}, expected=5"
    )


# ─── 测试 5: FSM_5D 状态数一致 ──────────────────────────────────

def test_fsm_states_consistency():
    """PCU_V3.fsm_states 应等于 qis_pkg.vh 的 FSM_5D_ 定义数."""
    text = _read_qis_pkg()
    rtl_fsm = _count_fsm_defines(text)
    assert PCU_V3.fsm_states == rtl_fsm, (
        f"FSM states mismatch: pcu_definition={PCU_V3.fsm_states}, "
        f"qis_pkg.vh={rtl_fsm}"
    )
    assert PCU_V3.fsm_returns_to_idle, "FSM should return to IDLE in 12 steps"


# ─── 测试 6: 耦合模式数一致 ─────────────────────────────────────

def test_coupling_modes_consistency():
    """PCU_V3.coupling_modes 应等于 qis_pkg.vh 的 COUPLING_ 定义数."""
    text = _read_qis_pkg()
    rtl_coupling = _count_coupling_defines(text)
    assert PCU_V3.coupling_modes == rtl_coupling, (
        f"Coupling modes mismatch: pcu_definition={PCU_V3.coupling_modes}, "
        f"qis_pkg.vh={rtl_coupling}"
    )


# ─── 测试 7: 耦合矩阵非零向数 ───────────────────────────────────

def test_coupling_edges():
    """COUPLING_NONZERO_EDGES 应有 10 条."""
    assert len(COUPLING_NONZERO_EDGES) == 10, (
        f"Coupling edges = {len(COUPLING_NONZERO_EDGES)}, expected 10"
    )
    # 无自耦合
    for d1, d2 in COUPLING_NONZERO_EDGES:
        assert d1 != d2, f"Self-coupling found: {d1} -> {d2}"


# ─── 测试 8: 枚举完整性 ─────────────────────────────────────────

def test_enum_completeness():
    """5 域枚举应有 5 个值, FSM 应有 12 个, 耦合应有 3 个."""
    assert len(list(QuantumDomain)) == 5
    assert len(list(FSM5DState)) == 12
    assert len(list(CouplingMode)) == 3


# ─── 测试 9: v3 基线验证 ────────────────────────────────────────

def test_v3_baseline_validation():
    """validate_v3_baseline() 应全部通过."""
    result = validate_v3_baseline()
    assert result["all_consistent"], (
        f"v3 baseline validation failed: {result['checks']}"
    )


# ─── 测试 10: P2 基线 ISA 对齐 ──────────────────────────────────

def test_p2_isa_aligned():
    """P2 基线 ISA 应也指向 v3.4 SSOT (72 条)."""
    assert PCU_P2.isa_count == 82, f"P2 isa_count = {PCU_P2.isa_count}, expected 82"
    assert PCU_P2.isa == "QISv4.0", f"P2 isa = {PCU_P2.isa}, expected QISv4.0"


# ─── Main ──────────────────────────────────────────────────────

def run_all():
    tests = [
        test_isa_count_consistency,
        test_family_count_consistency,
        test_family_counts_detail,
        test_domain_count_consistency,
        test_fsm_states_consistency,
        test_coupling_modes_consistency,
        test_coupling_edges,
        test_enum_completeness,
        test_v3_baseline_validation,
        test_p2_isa_aligned,
    ]
    passed = 0
    failed = 0
    for fn in tests:
        try:
            fn()
            print(f"  [OK ] {fn.__name__}")
            passed += 1
        except AssertionError as e:
            print(f"  [FAIL] {fn.__name__}: {e}")
            failed += 1
        except Exception as e:
            print(f"  [ERR ] {fn.__name__}: {type(e).__name__}: {e}")
            failed += 1
    print(f"\n  {passed}/{passed + failed} passed")
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(run_all())
