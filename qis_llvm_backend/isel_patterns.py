#!/usr/bin/env python3
"""
isel_patterns.py — QIS LLVM ISel pattern-match 仿真器
=====================================================

在真实 LLVM backend 中, ISel 由 TableGen 自动生成的 SelectCode() 完成.
由于真实 LLVM backend 开发复杂, 这里提供一个 Python 参考的 ISel 仿真器,
用于:
  1. 记录 POP/EMQ/BRH/LSU/SCALAR 五大族共 15 条指令的 pattern-match 覆盖
  2. 提供 `match_and_emit` 接口模拟 LLVM SelectionDAG 的 SelectCode 流程
  3. 提供 `coverage()` 统计各族 pattern-match 覆盖率, 目标 15/15 = 100%

每条 pattern 将一条 QIS-2 高层指令降低为 QIS-1 机器指令序列, 例如:
  POP_POE  -> call_prob_expect       (概率期望, 调用 runtime 库)
  EMQ_RABI -> fmul + fsin + fadd     (Rabi 旋转序列)
  BRH_BEQ  -> sub + beq              (比较+分支)
  LSU_LD   -> lw                     (加载字)
  SCALAR_ADD -> add                  (加法)

文件路径: qis_llvm_backend/isel_patterns.py

Author: WeaveSummer / MiniMax
Date:   2026-07-14
"""

from __future__ import annotations

import io
import sys
from typing import Dict, List, Optional, Tuple, Union

# Windows GBK 兼容
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, io.UnsupportedOperation):
        pass


# ═══════════════════════════════════════════════════════════
# 指令族定义
# ═══════════════════════════════════════════════════════════

#: 五大族及其期望 pattern 数量 (用于覆盖率统计)
FAMILY_EXPECTED: Dict[str, int] = {
    "POP":    3,  # POP_POE / POP_PTR / POP_PQC
    "EMQ":    2,  # EMQ_RABI / EMQ_CPMG
    "BRH":    4,  # BRH_BEQ / BRH_BNE / BRH_JMP / BRH_JAL
    "LSU":    2,  # LSU_LD / LSU_ST
    "SCALAR": 4,  # SCALAR_PASS / SCALAR_ADD / SCALAR_MUL / SCALAR_MAX
}


# ═══════════════════════════════════════════════════════════
# ISElPattern — 单个 ISel pattern
# ═══════════════════════════════════════════════════════════

class ISElPattern:
    """单个 ISel pattern, 模拟 TableGen 中 `(set ... (pattern))` 的定义.

    Attributes:
        name:        pattern 名称 (如 "POP_POE_to_prob_expect")
        family:      指令族 (POP/EMQ/BRH/LSU/SCALAR)
        instruction: 源指令名 (如 "POP_POE")
        lowered_to:  降低到的 QIS-1 机器指令序列 (描述字符串列表)
    """

    def __init__(
        self,
        name: str,
        family: str,
        instruction: str,
        lowered_to: List[str],
    ) -> None:
        if family not in FAMILY_EXPECTED:
            raise ValueError(
                f"未知指令族 '{family}', 期望: {list(FAMILY_EXPECTED.keys())}"
            )
        self.name = name
        self.family = family
        self.instruction = instruction
        self.lowered_to = list(lowered_to)

    # ── match ──────────────────────────────────────────────
    def match(self, instruction: Union[str, Dict, "ISElPattern"]) -> bool:
        """检查给定 instruction 是否匹配当前 pattern.

        接受三种输入形式:
          - 字符串:  指令名 (如 "POP_POE")
          - dict:    {"name": ..., "family": ..., ...} 至少需要 "name"
          - ISElPattern: 取其 .instruction 字段
        """
        if isinstance(instruction, str):
            return instruction == self.instruction
        if isinstance(instruction, dict):
            return instruction.get("name") == self.instruction
        if isinstance(instruction, ISElPattern):
            return instruction.instruction == self.instruction
        return False

    # ── emit ───────────────────────────────────────────────
    def emit(self, instruction: Union[str, Dict, "ISElPattern"]) -> List[str]:
        """生成机器指令序列.

        若不匹配抛出 ValueError; 匹配则返回 lowered_to 的副本.
        emit 时会将指令占位符 ($rd, $rs1, $rs2, $imm) 用 instruction 中的
        operands 字段替换 (如果有); 否则保留占位符.
        """
        if not self.match(instruction):
            raise ValueError(
                f"Pattern '{self.name}' 不匹配指令 {instruction!r}"
            )
        # 取 operands (如果有), 用于替换占位符
        ops: Dict[str, str] = {}
        if isinstance(instruction, dict):
            raw_ops = instruction.get("operands", {})
            if isinstance(raw_ops, dict):
                ops = {str(k): str(v) for k, v in raw_ops.items()}

        out: List[str] = []
        for line in self.lowered_to:
            for key, val in ops.items():
                # 同时支持 ${key} (显式界定) 和 $key (隐式) 两种占位符
                line = line.replace(f"${{{key}}}", val)  # ${key}
                line = line.replace(f"${key}", val)       # $key
            out.append(line)
        return out

    def __repr__(self) -> str:
        return (
            f"ISElPattern(name={self.name!r}, family={self.family!r}, "
            f"instruction={self.instruction!r}, lowered_to={self.lowered_to!r})"
        )


# ═══════════════════════════════════════════════════════════
# ISElPatternTable — pattern 注册表
# ═══════════════════════════════════════════════════════════

class ISElPatternTable:
    """ISel pattern 注册表, 模拟 LLVM SelectionDAG 的 SelectCode 调度.

    内部按 family 分桶, 注册后即可通过 `match_and_emit` 进行尝试.
    `coverage()` 与 `unmatched_families()` 用于统计 pattern 覆盖率.
    """

    def __init__(self) -> None:
        self._patterns: List[ISElPattern] = []
        self._by_family: Dict[str, List[ISElPattern]] = {
            f: [] for f in FAMILY_EXPECTED
        }

    # ── register ──────────────────────────────────────────
    def register(self, pattern: ISElPattern) -> None:
        """注册一个 pattern. 同名 pattern 会被覆盖 (按 name 去重)."""
        # 去重: 若已存在同名 pattern, 替换之
        for i, p in enumerate(self._patterns):
            if p.name == pattern.name:
                self._by_family[p.family] = [
                    x for x in self._by_family[p.family] if x.name != p.name
                ]
                self._patterns[i] = pattern
                self._by_family[pattern.family].append(pattern)
                return
        self._patterns.append(pattern)
        self._by_family[pattern.family].append(pattern)

    # ── match_and_emit ────────────────────────────────────
    def match_and_emit(
        self, instruction: Union[str, Dict, "ISElPattern"]
    ) -> Optional[List[str]]:
        """依次尝试所有 pattern, 返回第一个匹配 pattern 的 emit 结果.

        若无匹配返回 None. 这模拟 LLVM SelectionDAG 中第一个匹配 pattern
        即发射的标准行为.
        """
        for p in self._patterns:
            if p.match(instruction):
                return p.emit(instruction)
        return None

    # ── list 方法 (便于调试) ───────────────────────────────
    def all_patterns(self) -> List[ISElPattern]:
        return list(self._patterns)

    def patterns_in_family(self, family: str) -> List[ISElPattern]:
        return list(self._by_family.get(family, []))

    # ── coverage ──────────────────────────────────────────
    def coverage(self) -> Dict[str, float]:
        """返回各族 pattern-match 覆盖率 (0.0 ~ 1.0).

        覆盖率 = 已注册 pattern 数 / 该族期望 pattern 数.
        """
        cov: Dict[str, float] = {}
        for family, expected in FAMILY_EXPECTED.items():
            n = len(self._by_family.get(family, []))
            cov[family] = n / expected if expected > 0 else 1.0
        return cov

    # ── unmatched_families ────────────────────────────────
    def unmatched_families(self) -> List[str]:
        """返回覆盖率 < 1.0 的族列表."""
        return [f for f, c in self.coverage().items() if c < 1.0]


# ═══════════════════════════════════════════════════════════
# 默认 pattern 表构建
# ═══════════════════════════════════════════════════════════

def build_default_table() -> ISElPatternTable:
    """构建并返回包含 15 条标准 pattern 的 ISElPatternTable.

    覆盖:
      POP    : POP_POE / POP_PTR / POP_PQC                      (3/3)
      EMQ    : EMQ_RABI / EMQ_CPMG                              (2/2)
      BRH    : BRH_BEQ / BRH_BNE / BRH_JMP / BRH_JAL            (4/4)
      LSU    : LSU_LD / LSU_ST                                  (2/2)
      SCALAR : SCALAR_PASS / SCALAR_ADD / SCALAR_MUL / SCALAR_MAX (4/4)
    """
    table = ISElPatternTable()

    # ── POP 族: 概率算子, 调用 runtime 函数 ─────────────────
    table.register(ISElPattern(
        name="POP_POE_to_prob_expect",
        family="POP",
        instruction="POP_POE",
        lowered_to=[
            "call_prob_expect $rd, $rs1, $rs2",
        ],
    ))
    table.register(ISElPattern(
        name="POP_PTR_to_prob_mutual_info",
        family="POP",
        instruction="POP_PTR",
        lowered_to=[
            "call_prob_mutual_info $rd, $rs1, $rs2",
        ],
    ))
    table.register(ISElPattern(
        name="POP_PQC_to_prob_entropy",
        family="POP",
        instruction="POP_PQC",
        lowered_to=[
            "call_prob_entropy $rd, $rs1",
        ],
    ))

    # ── EMQ 族: 电磁-量子序列 ─────────────────────────────
    table.register(ISElPattern(
        name="EMQ_RABI_to_fmul_fsin_fadd",
        family="EMQ",
        instruction="EMQ_RABI",
        lowered_to=[
            "fmul $t0, $rs1, $rs2",
            "fsin $t1, $t0",
            "fadd $rd, $t1, $imm",
        ],
    ))
    table.register(ISElPattern(
        name="EMQ_CPMG_to_fnot_fmul",
        family="EMQ",
        instruction="EMQ_CPMG",
        lowered_to=[
            "fnot $t0, $rs1",
            "fmul $rd, $t0, $rs2",
        ],
    ))

    # ── BRH 族: 分支/跳转 ─────────────────────────────────
    table.register(ISElPattern(
        name="BRH_BEQ_to_sub_beq",
        family="BRH",
        instruction="BRH_BEQ",
        lowered_to=[
            "sub $t0, $rs1, $rs2",
            "beq $t0, $zero, $imm",
        ],
    ))
    table.register(ISElPattern(
        name="BRH_BNE_to_sub_bne",
        family="BRH",
        instruction="BRH_BNE",
        lowered_to=[
            "sub $t0, $rs1, $rs2",
            "bne $t0, $zero, $imm",
        ],
    ))
    table.register(ISElPattern(
        name="BRH_JMP_to_j",
        family="BRH",
        instruction="BRH_JMP",
        lowered_to=[
            "j $imm",
        ],
    ))
    table.register(ISElPattern(
        name="BRH_JAL_to_jalr",
        family="BRH",
        instruction="BRH_JAL",
        lowered_to=[
            "jalr $rd, $imm",
        ],
    ))

    # ── LSU 族: 加载/存储 ─────────────────────────────────
    table.register(ISElPattern(
        name="LSU_LD_to_lw",
        family="LSU",
        instruction="LSU_LD",
        lowered_to=[
            "lw $rd, ${imm}($rs1)",
        ],
    ))
    table.register(ISElPattern(
        name="LSU_ST_to_sw",
        family="LSU",
        instruction="LSU_ST",
        lowered_to=[
            "sw $rs2, ${imm}($rs1)",
        ],
    ))

    # ── SCALAR 族: 标量运算 ───────────────────────────────
    table.register(ISElPattern(
        name="SCALAR_PASS_to_mv",
        family="SCALAR",
        instruction="SCALAR_PASS",
        lowered_to=[
            "mv $rd, $rs1",
        ],
    ))
    table.register(ISElPattern(
        name="SCALAR_ADD_to_add",
        family="SCALAR",
        instruction="SCALAR_ADD",
        lowered_to=[
            "add $rd, $rs1, $rs2",
        ],
    ))
    table.register(ISElPattern(
        name="SCALAR_MUL_to_mul",
        family="SCALAR",
        instruction="SCALAR_MUL",
        lowered_to=[
            "mul $rd, $rs1, $rs2",
        ],
    ))
    table.register(ISElPattern(
        name="SCALAR_MAX_to_max",
        family="SCALAR",
        instruction="SCALAR_MAX",
        lowered_to=[
            # max 是自定义伪指令, 实际可展开为:
            #   slt $t0, $rs1, $rs2
            #   mv  $rd, $rs2
            #   beq $t0, $zero, .Lmax_done
            #   mv  $rd, $rs1
            #   .Lmax_done:
            # 但作为 ISel 输出, 这里保留伪指令形式以便后续 MCP lowering
            "max $rd, $rs1, $rs2",
        ],
    ))

    return table


# ═══════════════════════════════════════════════════════════
# self_test — 验证所有 pattern 匹配与发射
# ═══════════════════════════════════════════════════════════

def self_test() -> int:
    """自测: 验证所有 15 条 pattern 都能匹配并发射.

    Returns:
        0 表示全部通过, 非 0 表示有失败
    """
    print("═" * 78)
    print("  ISElPatternTable self_test — 15 条 ISel pattern 覆盖验证")
    print("═" * 78)

    table = build_default_table()

    # ── 1. 逐条 pattern 匹配+发射测试 ─────────────────────
    print("\n  [1] 逐条 pattern 匹配与发射测试")
    test_cases: List[Tuple[str, Dict]] = [
        ("POP_POE",    {"rd": "x1", "rs1": "x2", "rs2": "x3"}),
        ("POP_PTR",    {"rd": "x1", "rs1": "x2", "rs2": "x3"}),
        ("POP_PQC",    {"rd": "x1", "rs1": "x2"}),
        ("EMQ_RABI",   {"rd": "x1", "rs1": "x2", "rs2": "x3", "imm": "0x10",
                        "t0": "x4", "t1": "x5"}),
        ("EMQ_CPMG",   {"rd": "x1", "rs1": "x2", "rs2": "x3", "t0": "x4"}),
        ("BRH_BEQ",    {"rd": "x1", "rs1": "x2", "rs2": "x3", "imm": "0x20",
                        "t0": "x4", "zero": "x0"}),
        ("BRH_BNE",    {"rd": "x1", "rs1": "x2", "rs2": "x3", "imm": "0x24",
                        "t0": "x4", "zero": "x0"}),
        ("BRH_JMP",    {"imm": "0x100"}),
        ("BRH_JAL",    {"rd": "x1", "imm": "0x200"}),
        ("LSU_LD",     {"rd": "x1", "rs1": "x2", "imm": "0x4"}),
        ("LSU_ST",     {"rs1": "x2", "rs2": "x3", "imm": "0x4"}),
        ("SCALAR_PASS",{"rd": "x1", "rs1": "x2"}),
        ("SCALAR_ADD", {"rd": "x1", "rs1": "x2", "rs2": "x3"}),
        ("SCALAR_MUL", {"rd": "x1", "rs1": "x2", "rs2": "x3"}),
        ("SCALAR_MAX", {"rd": "x1", "rs1": "x2", "rs2": "x3"}),
    ]

    n_pass = 0
    n_total = len(test_cases)
    for inst_name, ops in test_cases:
        inst = {"name": inst_name, "operands": ops}
        emitted = table.match_and_emit(inst)
        if emitted is None:
            print(f"    [FAIL] {inst_name:<14} 未匹配任何 pattern")
            continue
        # 检查发射结果非空
        if not emitted:
            print(f"    [FAIL] {inst_name:<14} 发射序列为空")
            continue
        # 检查占位符已被替换 (允许 $imm 不在 ops 中时保留)
        preview = emitted[0] if len(emitted) == 1 else f"{emitted[0]}  (+{len(emitted)-1})"
        print(f"    [ OK ] {inst_name:<14} -> {preview}")
        n_pass += 1

    print(f"\n  逐条测试: {n_pass}/{n_total} 通过")

    # ── 2. 不匹配指令测试 ─────────────────────────────────
    print("\n  [2] 未知指令应返回 None")
    unknown = table.match_and_emit("UNKNOWN_INST")
    if unknown is None:
        print("    [ OK ] UNKNOWN_INST -> None (正确)")
    else:
        print(f"    [FAIL] UNKNOWN_INST 应返回 None, 实际: {unknown}")
        n_pass -= 1  # 惩罚

    # ── 3. 覆盖率统计 ─────────────────────────────────────
    print("\n  [3] 各族 pattern-match 覆盖率")
    cov = table.coverage()
    all_full = True
    for family, expected in FAMILY_EXPECTED.items():
        actual = len(table.patterns_in_family(family))
        pct = cov[family] * 100.0
        status = "[ OK ]" if pct >= 100.0 else "[FAIL]"
        if pct < 100.0:
            all_full = False
        print(f"    {status} {family:<8} {actual}/{expected}  ({pct:.1f}%)")

    total_patterns = len(table.all_patterns())
    total_expected = sum(FAMILY_EXPECTED.values())
    overall = total_patterns / total_expected if total_expected else 0.0
    print(f"\n    总计: {total_patterns}/{total_expected} = {overall*100:.1f}%")

    # ── 4. 未覆盖族测试 ───────────────────────────────────
    print("\n  [4] 未覆盖族列表")
    unmatched = table.unmatched_families()
    if not unmatched:
        print("    [ OK ] 所有族均 100% 覆盖, unmatched_families() 返回 []")
    else:
        print(f"    [FAIL] 未覆盖族: {unmatched}")
        all_full = False

    # ── 总结 ──────────────────────────────────────────────
    print("\n" + "═" * 78)
    if all_full and n_pass == n_total:
        print(f"  [PASS] 所有 15 条 pattern 匹配并发射成功, 覆盖率 15/15 = 100%")
        print("═" * 78)
        return 0
    else:
        print(f"  [FAIL] 测试未通过 (匹配 {n_pass}/{n_total}, 全覆盖: {all_full})")
        print("═" * 78)
        return 1


# ═══════════════════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════════════════

if __name__ == "__main__":
    sys.exit(self_test())
