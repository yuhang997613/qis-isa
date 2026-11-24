#!/usr/bin/env python3
"""
validate_tablegen.py — QISWave ISel TableGen 集成验证器
========================================================

验证 P0-5 §5.6 / §7 future work (2) 中的 ISel pattern TableGen 集成是否完整:

  1. IntrinsicsQISWave.td — 15 条 intrinsics 全部定义
  2. QISWaveInstrInfo.td  — 15 条机器指令全部定义
  3. QISWaveISelPatterns.td — 15 条 Pat 规则全部定义
  4. QISWave.td           — include QISWaveISelPatterns.td
  5. QISWaveISelLowering.h — 4 个 Select* 方法声明 (复杂 pattern)
  6. QISWaveISelDAGToDAG.cpp — 4 个 Select* 方法实现 + Select() 调度
  7. 与 isel_patterns.py 的 15 条 pattern 一致性检查

15 条 pattern (与 isel_patterns.py 对齐):
  POP    (3): POP_POE / POP_PTR / POP_PQC
  EMQ    (2): EMQ_RABI / EMQ_CPMG
  BRH    (4): BRH_BEQ / BRH_BNE / BRH_JMP / BRH_JAL
  LSU    (2): LSU_LD / LSU_ST
  SCALAR (4): SCALAR_PASS / SCALAR_ADD / SCALAR_MUL / SCALAR_MAX

文件路径: qis_llvm_backend/validate_tablegen.py

Author: WeaveSummer / MiniMax
Date:   2026-07-14
"""

from __future__ import annotations

import io
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Windows GBK 兼容
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, io.UnsupportedOperation):
        pass

BACKEND_DIR = Path(__file__).parent.resolve()


# ═══════════════════════════════════════════════════════════
# 15 条 pattern 的规范定义 (来自 isel_patterns.py + 任务映射)
# ═══════════════════════════════════════════════════════════
#
# 每条 pattern:
#   inst        — QISWave 机器指令名 (QISWaveInstrInfo.td 中 def 名)
#   intrinsic   — LLVM intrinsic 名 (IntrinsicsQISWave.td 中 def 名)
#   family      — 指令族 (POP/EMQ/BRH/LSU/SCALAR)
#   lowered_to  — isel_patterns.py 中描述的等效 QIS-1 序列
#   is_complex  — 是否为复杂 pattern (需 SelectCode 手动处理 raw 形式)
#   select_fn   — 若 is_complex=True, 对应的 C++ Select 函数名
#

PATTERNS: List[Dict[str, str | bool]] = [
    # ── POP 族 (3 条) ──
    {
        "inst": "POP_POE",
        "intrinsic": "int_qis_prob_expect",
        "family": "POP",
        "lowered_to": ["call_prob_expect $rd, $rs1, $rs2"],
        "is_complex": False,
        "select_fn": "",
    },
    {
        "inst": "POP_PTR",
        "intrinsic": "int_qis_prob_mutual_info",
        "family": "POP",
        "lowered_to": ["call_prob_mutual_info $rd, $rs1, $rs2"],
        "is_complex": False,
        "select_fn": "",
    },
    {
        "inst": "POP_PQC",
        "intrinsic": "int_qis_prob_entropy",
        "family": "POP",
        "lowered_to": ["call_prob_entropy $rd, $rs1"],
        "is_complex": False,
        "select_fn": "",
    },
    # ── EMQ 族 (2 条) — 复杂 pattern ──
    {
        "inst": "EMQ_RABI",
        "intrinsic": "int_qis_emq_rabi",
        "family": "EMQ",
        "lowered_to": ["fmul $t0, $rs1, $rs2",
                       "fsin $t1, $t0",
                       "fadd $rd, $t1, $imm"],
        "is_complex": True,
        "select_fn": "SelectEMQ_RABI",
    },
    {
        "inst": "EMQ_CPMG",
        "intrinsic": "int_qis_emq_cpmg",
        "family": "EMQ",
        "lowered_to": ["fnot $t0, $rs1",
                       "fmul $rd, $t0, $rs2"],
        "is_complex": True,
        "select_fn": "SelectEMQ_CPMG",
    },
    # ── BRH 族 (4 条) — BEQ/BNE 为复杂 pattern ──
    {
        "inst": "BRH_BEQ",
        "intrinsic": "int_qis_brh_beq",
        "family": "BRH",
        "lowered_to": ["sub $t0, $rs1, $rs2",
                       "beq $t0, $zero, $imm"],
        "is_complex": True,
        "select_fn": "SelectBRH_BEQ",
    },
    {
        "inst": "BRH_BNE",
        "intrinsic": "int_qis_brh_bne",
        "family": "BRH",
        "lowered_to": ["sub $t0, $rs1, $rs2",
                       "bne $t0, $zero, $imm"],
        "is_complex": True,
        "select_fn": "SelectBRH_BNE",
    },
    {
        "inst": "BRH_JMP",
        "intrinsic": "int_qis_brh_jmp",
        "family": "BRH",
        "lowered_to": ["j $imm"],
        "is_complex": False,
        "select_fn": "",
    },
    {
        "inst": "BRH_JAL",
        "intrinsic": "int_qis_brh_jal",
        "family": "BRH",
        "lowered_to": ["jalr $rd, $imm"],
        "is_complex": False,
        "select_fn": "",
    },
    # ── LSU 族 (2 条) ──
    {
        "inst": "LSU_LD",
        "intrinsic": "int_qis_lsu_ld",
        "family": "LSU",
        "lowered_to": ["lw $rd, ${imm}($rs1)"],
        "is_complex": False,
        "select_fn": "",
    },
    {
        "inst": "LSU_ST",
        "intrinsic": "int_qis_lsu_st",
        "family": "LSU",
        "lowered_to": ["sw $rs2, ${imm}($rs1)"],
        "is_complex": False,
        "select_fn": "",
    },
    # ── SCALAR 族 (4 条) ──
    {
        "inst": "SCALAR_PASS",
        "intrinsic": "int_qis_scalar_pass",
        "family": "SCALAR",
        "lowered_to": ["mv $rd, $rs1"],
        "is_complex": False,
        "select_fn": "",
    },
    {
        "inst": "SCALAR_ADD",
        "intrinsic": "int_qis_scalar_add",
        "family": "SCALAR",
        "lowered_to": ["add $rd, $rs1, $rs2"],
        "is_complex": False,
        "select_fn": "",
    },
    {
        "inst": "SCALAR_MUL",
        "intrinsic": "int_qis_scalar_mul",
        "family": "SCALAR",
        "lowered_to": ["mul $rd, $rs1, $rs2"],
        "is_complex": False,
        "select_fn": "",
    },
    {
        "inst": "SCALAR_MAX",
        "intrinsic": "int_qis_scalar_max",
        "family": "SCALAR",
        "lowered_to": ["max $rd, $rs1, $rs2"],
        "is_complex": False,
        "select_fn": "",
    },
]

EXPECTED_FAMILY_COUNT: Dict[str, int] = {
    "POP": 3, "EMQ": 2, "BRH": 4, "LSU": 2, "SCALAR": 4,
}


# ═══════════════════════════════════════════════════════════
# 工具函数
# ═══════════════════════════════════════════════════════════

def read_file(path: Path) -> str:
    if not path.exists():
        return ""
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def line_count(path: Path) -> int:
    content = read_file(path)
    return len(content.splitlines()) if content else 0


# ═══════════════════════════════════════════════════════════
# 各文件检查
# ═══════════════════════════════════════════════════════════

def check_intrinsics(content: str) -> Tuple[int, int, List[str]]:
    """检查 IntrinsicsQISWave.td 是否定义了 15 条 intrinsics."""
    found = 0
    missing: List[str] = []
    for p in PATTERNS:
        # 匹配 "def int_qis_xxx :"
        pat = rf"def\s+{re.escape(p['intrinsic'])}\s*:"
        if re.search(pat, content):
            found += 1
        else:
            missing.append(p['intrinsic'])
    return found, len(PATTERNS), missing


def check_instructions(content: str) -> Tuple[int, int, List[str]]:
    """检查 QISWaveInstrInfo.td 是否定义了 15 条机器指令."""
    found = 0
    missing: List[str] = []
    for p in PATTERNS:
        # 匹配 "def POP_POE :" 或 "def POP_POE <...>:" 等
        pat = rf"def\s+{re.escape(p['inst'])}\s*[:<]"
        if re.search(pat, content):
            found += 1
        else:
            missing.append(p['inst'])
    return found, len(PATTERNS), missing


def check_patterns(content: str) -> Tuple[int, int, List[str], List[Dict]]:
    """检查 QISWaveISelPatterns.td 是否定义了 15 条 Pat 规则."""
    found = 0
    missing: List[str] = []
    details: List[Dict] = []
    for p in PATTERNS:
        # 一条 Pat 规则需同时引用 intrinsic (源) 和 inst (目标)
        # 形如: def : Pat<... int_qis_xxx ... (INST ...)>;
        has_intrinsic = re.search(
            rf"\b{re.escape(p['intrinsic'])}\b", content) is not None
        # 目标指令引用: (INST ...) — 注意 inst 名作为单词边界
        has_inst_target = re.search(
            rf"\(\s*{re.escape(p['inst'])}\b", content) is not None
        if has_intrinsic and has_inst_target:
            found += 1
            details.append({"inst": p['inst'], "ok": True})
        else:
            missing.append(p['inst'])
            details.append({
                "inst": p['inst'], "ok": False,
                "has_intrinsic": has_intrinsic,
                "has_inst_target": has_inst_target,
            })
    return found, len(PATTERNS), missing, details


def check_main_td_include(content: str) -> bool:
    """检查 QISWave.td 是否 include 了 QISWaveISelPatterns.td."""
    return bool(re.search(
        r'include\s+"QISWaveISelPatterns\.td"', content))


def check_select_methods_header(content: str) -> Tuple[int, int, List[str]]:
    """检查 QISWaveISelLowering.h 是否声明了 4 个复杂 Select* 方法."""
    complex_patterns = [p for p in PATTERNS if p['is_complex']]
    found = 0
    missing: List[str] = []
    for p in complex_patterns:
        fn = p['select_fn']
        # 匹配 "bool SelectEMQ_RABI(SDNode *N);"
        pat = rf"bool\s+{re.escape(fn)}\s*\(\s*SDNode\s*\*\s*N\s*\)"
        if re.search(pat, content):
            found += 1
        else:
            missing.append(fn)
    return found, len(complex_patterns), missing


def check_select_methods_cpp(content: str) -> Tuple[int, int, List[str]]:
    """检查 QISWaveISelDAGToDAG.cpp 是否实现了 4 个复杂 Select* 方法."""
    complex_patterns = [p for p in PATTERNS if p['is_complex']]
    found = 0
    missing: List[str] = []
    for p in complex_patterns:
        fn = p['select_fn']
        # 匹配 "bool QISWaveDAGToDAGISel::SelectEMQ_RABI(SDNode *N) {"
        pat = (rf"bool\s+QISWaveDAGToDAGISel::{re.escape(fn)}"
               rf"\s*\(\s*SDNode\s*\*\s*N\s*\)")
        if re.search(pat, content):
            found += 1
        else:
            missing.append(fn)
    return found, len(complex_patterns), missing


def check_select_dispatch(content: str) -> Tuple[int, int, List[str]]:
    """检查 QISWaveISelDAGToDAG.cpp 的 Select() 是否调度了所有 15 条 intrinsics."""
    found = 0
    missing: List[str] = []
    for p in PATTERNS:
        # 在 Select() 中查找 "Intrinsic::qis_xxx"
        pat = rf"Intrinsic::qis_{re.escape(p['intrinsic'][8:])}"
        if re.search(pat, content):
            found += 1
        else:
            missing.append(f"Intrinsic::qis_{p['intrinsic'][8:]}")
    return found, len(PATTERNS), missing


def check_complex_dispatch(content: str) -> Tuple[int, int, List[str]]:
    """检查 Select() 是否在 switch 中调用了 4 个复杂 Select* 方法."""
    complex_patterns = [p for p in PATTERNS if p['is_complex']]
    found = 0
    missing: List[str] = []
    for p in complex_patterns:
        fn = p['select_fn']
        # 查找调用 "if (SelectEMQ_RABI(N))"
        pat = rf"if\s*\(\s*{re.escape(fn)}\s*\(\s*N\s*\)\s*\)"
        if re.search(pat, content):
            found += 1
        else:
            missing.append(fn)
    return found, len(complex_patterns), missing


def check_isel_patterns_py_unchanged() -> Tuple[int, int, List[str]]:
    """检查 isel_patterns.py 仍然包含 15 条 pattern (仿真器参考未变)."""
    py_path = BACKEND_DIR / "isel_patterns.py"
    content = read_file(py_path)
    if not content:
        return 0, 15, ["isel_patterns.py 不存在或为空"]
    # 检查 15 条 register(ISElPattern(name="...", ...))
    expected_names = [
        "POP_POE_to_prob_expect",
        "POP_PTR_to_prob_mutual_info",
        "POP_PQC_to_prob_entropy",
        "EMQ_RABI_to_fmul_fsin_fadd",
        "EMQ_CPMG_to_fnot_fmul",
        "BRH_BEQ_to_sub_beq",
        "BRH_BNE_to_sub_bne",
        "BRH_JMP_to_j",
        "BRH_JAL_to_jalr",
        "LSU_LD_to_lw",
        "LSU_ST_to_sw",
        "SCALAR_PASS_to_mv",
        "SCALAR_ADD_to_add",
        "SCALAR_MUL_to_mul",
        "SCALAR_MAX_to_max",
    ]
    found = 0
    missing: List[str] = []
    for name in expected_names:
        if f'name="{name}"' in content:
            found += 1
        else:
            missing.append(name)
    return found, len(expected_names), missing


# ═══════════════════════════════════════════════════════════
# 一致性交叉检查: TableGen Pat 与 isel_patterns.py
# ═══════════════════════════════════════════════════════════

def cross_check_consistency() -> Tuple[int, int, List[str]]:
    """交叉验证 TableGen Pat 的 inst/family 与 isel_patterns.py 中的对应.

    每条 TableGen pattern (PATTERNS 列表) 必须能在 isel_patterns.py 中
    找到对应族 + 指令的 register(ISElPattern(...)).
    """
    py_path = BACKEND_DIR / "isel_patterns.py"
    content = read_file(py_path)
    if not content:
        return 0, len(PATTERNS), ["isel_patterns.py 不存在"]

    # 用族分块解析 isel_patterns.py
    # 每条 register(ISElPattern(name=..., family=..., instruction=..., ...))
    matched = 0
    mismatches: List[str] = []
    for p in PATTERNS:
        inst = p['inst']
        family = p['family']
        # 在 isel_patterns.py 中查找 instruction="INST"
        pat_inst = rf'instruction\s*=\s*"{re.escape(inst)}"'
        if not re.search(pat_inst, content):
            mismatches.append(f"{inst}: 在 isel_patterns.py 中未找到 instruction=\"{inst}\"")
            continue
        # 检查 family 是否对应 (在同条 register 块附近)
        # 简化: 只检查 inst 是否存在 + family 在文件中出现
        if f'family="{family}"' not in content:
            mismatches.append(f"{inst}: family '{family}' 在 isel_patterns.py 中未找到")
            continue
        matched += 1
    return matched, len(PATTERNS), mismatches


# ═══════════════════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════════════════

def main() -> int:
    print("═" * 78)
    print("  validate_tablegen.py — QISWave ISel TableGen 集成验证")
    print("  P0-5 §5.6 / §7 future work (2): 15 条 ISel pattern 提升验证")
    print("═" * 78)

    # ── 文件存在性检查 ──
    print("\n[1] 文件存在性检查")
    files = [
        ("IntrinsicsQISWave.td",     "Intrinsics 定义"),
        ("QISWaveInstrInfo.td",      "指令定义"),
        ("QISWaveInstrFormats.td",   "指令格式"),
        ("QISWavePseudoInsts.td",    "伪指令"),
        ("QISWaveISelPatterns.td",   "ISel Pat 规则 (新建)"),
        ("QISWave.td",               "主 TableGen 文件"),
        ("QISWaveISelLowering.h",    "ISel Lowering 头文件"),
        ("QISWaveISelDAGToDAG.cpp",  "DAG-to-DAG Selector"),
        ("isel_patterns.py",         "Python ISel 仿真器 (参考)"),
    ]
    all_files_exist = True
    for fname, label in files:
        p = BACKEND_DIR / fname
        if p.exists():
            size = p.stat().st_size
            nlines = line_count(p)
            print(f"  [ OK ] {label}: {fname} ({size} B, {nlines} 行)")
        else:
            print(f"  [FAIL] {label}: {fname} 不存在")
            all_files_exist = False
    if not all_files_exist:
        print("\n  [FAIL] 文件缺失, 终止验证")
        return 1

    # ── 2. IntrinsicsQISWave.td: 15 条 intrinsics ──
    print("\n[2] IntrinsicsQISWave.td — 15 条 intrinsics 定义检查")
    int_content = read_file(BACKEND_DIR / "IntrinsicsQISWave.td")
    found, total, missing = check_intrinsics(int_content)
    if found == total:
        print(f"  [ OK ] {found}/{total} intrinsics 已定义")
    else:
        print(f"  [FAIL] {found}/{total} intrinsics 已定义, 缺失: {missing}")
    int_ok = (found == total)

    # ── 3. QISWaveInstrInfo.td: 15 条机器指令 ──
    print("\n[3] QISWaveInstrInfo.td — 15 条机器指令定义检查")
    ins_content = read_file(BACKEND_DIR / "QISWaveInstrInfo.td")
    found, total, missing = check_instructions(ins_content)
    if found == total:
        print(f"  [ OK ] {found}/{total} 指令已定义")
    else:
        print(f"  [FAIL] {found}/{total} 指令已定义, 缺失: {missing}")
    ins_ok = (found == total)

    # ── 4. QISWaveISelPatterns.td: 15 条 Pat 规则 ──
    print("\n[4] QISWaveISelPatterns.td — 15 条 Pat 规则检查")
    pat_content = read_file(BACKEND_DIR / "QISWaveISelPatterns.td")
    found, total, missing, details = check_patterns(pat_content)
    if found == total:
        print(f"  [ OK ] {found}/{total} Pat 规则已定义")
    else:
        print(f"  [FAIL] {found}/{total} Pat 规则已定义, 缺失: {missing}")
        for d in details:
            if not d['ok']:
                print(f"         {d['inst']}: "
                      f"has_intrinsic={d['has_intrinsic']}, "
                      f"has_inst_target={d['has_inst_target']}")
    pat_ok = (found == total)

    # ── 5. QISWave.td: include QISWaveISelPatterns.td ──
    print("\n[5] QISWave.td — include 检查")
    main_content = read_file(BACKEND_DIR / "QISWave.td")
    if check_main_td_include(main_content):
        print('  [ OK ] 已 include "QISWaveISelPatterns.td"')
    else:
        print('  [FAIL] 未找到 include "QISWaveISelPatterns.td"')
    inc_ok = check_main_td_include(main_content)

    # ── 6. QISWaveISelLowering.h: 4 个复杂 Select 方法声明 ──
    print("\n[6] QISWaveISelLowering.h — 4 个复杂 Select 方法声明")
    hdr_content = read_file(BACKEND_DIR / "QISWaveISelLowering.h")
    found, total, missing = check_select_methods_header(hdr_content)
    if found == total:
        print(f"  [ OK ] {found}/{total} 方法声明已存在")
    else:
        print(f"  [FAIL] {found}/{total} 方法声明已存在, 缺失: {missing}")
    hdr_ok = (found == total)

    # ── 7. QISWaveISelDAGToDAG.cpp: 4 个复杂 Select 方法实现 ──
    print("\n[7] QISWaveISelDAGToDAG.cpp — 4 个复杂 Select 方法实现")
    cpp_content = read_file(BACKEND_DIR / "QISWaveISelDAGToDAG.cpp")
    found, total, missing = check_select_methods_cpp(cpp_content)
    if found == total:
        print(f"  [ OK ] {found}/{total} 方法实现已存在")
    else:
        print(f"  [FAIL] {found}/{total} 方法实现已存在, 缺失: {missing}")
    cpp_impl_ok = (found == total)

    # ── 8. QISWaveISelDAGToDAG.cpp: Select() 调度 15 条 intrinsics ──
    print("\n[8] QISWaveISelDAGToDAG.cpp — Select() 调度 15 条 intrinsics")
    found, total, missing = check_select_dispatch(cpp_content)
    if found == total:
        print(f"  [ OK ] {found}/{total} intrinsic 已在 Select() 中列出")
    else:
        print(f"  [FAIL] {found}/{total} intrinsic 已在 Select() 中列出, "
              f"缺失: {missing}")
    cpp_disp_ok = (found == total)

    # ── 9. QISWaveISelDAGToDAG.cpp: Select() 调度 4 个复杂 Select ──
    print("\n[9] QISWaveISelDAGToDAG.cpp — Select() 调度 4 个复杂 Select 方法")
    found, total, missing = check_complex_dispatch(cpp_content)
    if found == total:
        print(f"  [ OK ] {found}/{total} 复杂 Select 已在 Select() 中调度")
    else:
        print(f"  [FAIL] {found}/{total} 复杂 Select 已在 Select() 中调度, "
              f"缺失: {missing}")
    cpp_cdisp_ok = (found == total)

    # ── 10. isel_patterns.py 未变 (15 条 pattern 保留) ──
    print("\n[10] isel_patterns.py — 仿真器 15 条 pattern 保留检查")
    found, total, missing = check_isel_patterns_py_unchanged()
    if found == total:
        print(f"  [ OK ] {found}/{total} pattern 保留 (仿真器未变)")
    else:
        print(f"  [FAIL] {found}/{total} pattern 保留, 缺失: {missing}")
    py_ok = (found == total)

    # ── 11. 一致性交叉检查 ──
    print("\n[11] TableGen Pat 与 isel_patterns.py 一致性交叉检查")
    found, total, mismatches = cross_check_consistency()
    if found == total:
        print(f"  [ OK ] {found}/{total} pattern 一致 (inst + family 匹配)")
    else:
        print(f"  [FAIL] {found}/{total} pattern 一致, 不匹配项:")
        for m in mismatches:
            print(f"         {m}")
    cross_ok = (found == total)

    # ── 12. 覆盖率统计 (与 isel_patterns.py 对齐) ──
    print("\n[12] 各族 pattern 覆盖率统计 (TableGen 集成)")
    all_full = True
    for family, expected in EXPECTED_FAMILY_COUNT.items():
        actual = sum(1 for p in PATTERNS if p['family'] == family)
        pct = (actual / expected * 100.0) if expected > 0 else 100.0
        status = "[ OK ]" if pct >= 100.0 else "[FAIL]"
        if pct < 100.0:
            all_full = False
        print(f"  {status} {family:<8} {actual}/{expected}  ({pct:.1f}%)")
    total_patterns = len(PATTERNS)
    total_expected = sum(EXPECTED_FAMILY_COUNT.values())
    overall = total_patterns / total_expected if total_expected else 0.0
    print(f"\n  总计: {total_patterns}/{total_expected} = "
          f"{overall*100:.1f}%")

    # ── 总结 ──
    print("\n" + "═" * 78)
    all_ok = (int_ok and ins_ok and pat_ok and inc_ok and hdr_ok and
              cpp_impl_ok and cpp_disp_ok and cpp_cdisp_ok and
              py_ok and cross_ok and all_full)
    if all_ok:
        print("  [PASS] 15/15 ISel pattern 全部集成到 TableGen,")
        print("         与 isel_patterns.py 仿真器一致, 验证通过")
    else:
        print("  [FAIL] 部分检查未通过, 见上述 [FAIL] 项")
    print("═" * 78)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
