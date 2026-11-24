#!/usr/bin/env python3
"""
qis_ra_validate.py — QIS LLVM RegAlloc C++ 验证器
====================================================

扫描 Phase 4 落地的 C++ 文件, 检查关键类、函数、Hint 策略.

用法:
  python qis_ra_validate.py
  python qis_ra_validate.py --json report.json
"""

from __future__ import annotations
import argparse
import io
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Set

# Windows 终端编码兼容
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, io.UnsupportedOperation):
        pass

ROOT = Path(__file__).parent
BACKEND_DIR = ROOT / "qis_llvm_backend"

# ══════ 检查项 ══════
REQUIRED_CLASSES = [
    "QISWaveRegisterAllocator",
    "QISWaveRegAllocStats",
]

REQUIRED_REGALLOC_METHODS = [
    "allocate",
    "buildLiveIntervals",
    "propagateHints",
    "assignRegisters",
    "spillAndSplit",
    "selectRegisterForVirtReg",
    "tryHint",
    "canSpillToSubReg",
]

REQUIRED_HINT_METHODS = [
    "collectHintsFromCopy",
    "collectHintsFromArg",
    "collectHintsFromDef",
    "evaluateCandidate",
    "selectBestCandidate",
]

REQUIRED_SPILL_METHODS = [
    "selectSpillCandidate",
    "canUseSubRegSpill",
    "recordSpill",
]

REQUIRED_REGCLASS_HELPERS = [
    "classifyRegClass",
    "classifyVirtReg",
    "computePriority",
]

REQUIRED_TARGETMACHINE_HOOKS = [
    "QISWaveRegAllocPass",       # 在 TargetMachine.cpp 中
    "addRegAssignPass",          # 覆盖 TargetPassConfig
    "getRegAllocationHints",     # 在 RegisterInfo 中
]

REQUIRED_INTRINSIC_TESTS = [
    "test_psi_pressure",
    "test_gpr_pressure",
    "test_acc_simple",
    "test_acc_conflict",
    "test_hint_copy",
    "test_psi_spill",
    "test_live_split",
    "test_complex_expr",
    "test_qis_quantum",
    "test_matrix",
    "test_all_resources",
]

REQUIRED_QIS_REGC = [
    "QISRegClass",               # enum class
    "QISWaveSpillStats",         # spill 统计
    "GPR",                        # 类别之一
    "PSI",
    "ACC",
]


def scan_file(path: Path) -> Dict:
    text = path.read_text(encoding="utf-8")
    # 使用 re.DOTALL 让 . 匹配换行符, 处理多行函数定义
    # 匹配函数定义 (以 { 结尾) 或声明 (以 ; 结尾)
    method_pattern = r"(\w+)\s*\([^;{]*\)\s*(?:const)?\s*(?:\{|->|override|;)"
    return {
        "path": str(path.relative_to(ROOT)),
        "lines": text.count("\n") + 1,
        "classes": re.findall(r"(?:class|struct)\s+(\w+)\s*[:{]", text),
        "enum_classes": re.findall(r"enum\s+class\s+(\w+)", text),
        "methods": re.findall(method_pattern, text, re.DOTALL),
        "regclass_uses": [r for r in re.findall(r"QISRegClass::(\w+)", text)],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=str, default=None)
    args = ap.parse_args()

    print("═" * 78)
    print("  QIS LLVM RegAlloc C++ 验证器 (Phase 4 静态分析)")
    print("═" * 78)

    if not BACKEND_DIR.exists():
        print(f"  [ERROR] 后端目录不存在: {BACKEND_DIR}")
        return 1

    # Phase 4 文件
    phase4_files = {
        "QISWaveRegisterAllocator.h":   BACKEND_DIR / "QISWaveRegisterAllocator.h",
        "QISWaveRegisterAllocator.cpp": BACKEND_DIR / "QISWaveRegisterAllocator.cpp",
        "QISWaveRegisterInfo.h":        BACKEND_DIR / "QISWaveRegisterInfo.h",
        "QISWaveTargetMachine.cpp":     BACKEND_DIR / "QISWaveTargetMachine.cpp",
        "ra_test.c":                    BACKEND_DIR / "ra_test.c",
        "QISWAVE_REGALLOC_DESIGN.md":   BACKEND_DIR / "QISWAVE_REGALLOC_DESIGN.md",
    }

    print(f"\n  Phase 4 落地 {len(phase4_files)} 个文件\n")

    parsed: Dict[str, Dict] = {}
    total_lines = 0
    for name, path in phase4_files.items():
        if path.exists():
            p = scan_file(path)
            parsed[name] = p
            total_lines += p["lines"]
            print(f"  [OK]    {name:<40} {p['lines']:>5} 行")
        else:
            print(f"  [MISS]  {name:<40}       缺失")
            parsed[name] = {"path": name, "lines": 0, "classes": [], "enum_classes": [], "methods": [], "regclass_uses": []}

    print(f"\n  总行数: {total_lines}")

    # 聚合
    all_classes = set()
    all_enum_classes = set()
    all_methods = set()
    all_regclass_uses = set()
    for p in parsed.values():
        all_classes.update(p["classes"])
        all_enum_classes.update(p["enum_classes"])
        all_methods.update(p["methods"])
        all_regclass_uses.update(p["regclass_uses"])

    # ── 必需类检查 ──
    print("\n" + "─" * 78)
    print("  关键类检查")
    print("─" * 78)
    n_class_ok = 0
    for cls in REQUIRED_CLASSES:
        status = "[OK]  " if cls in all_classes else "[MISS]"
        if cls in all_classes:
            n_class_ok += 1
        print(f"  {status} class {cls}")

    # ── RegAlloc 方法检查 ──
    print("\n" + "─" * 78)
    print("  RegAlloc 主方法检查")
    print("─" * 78)
    n_method_ok = 0
    for fn in REQUIRED_REGALLOC_METHODS:
        found = bool(re.search(rf"(?::|\s|\b){re.escape(fn)}\s*\(", " ".join([str(p.get("path", "")) for p in parsed.values()])) or fn in all_methods)
        # 简化: 直接在所有方法名中查找
        found = fn in all_methods
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_method_ok += 1
        print(f"  {status} {fn}")

    # ── Hint 方法检查 ──
    print("\n" + "─" * 78)
    print("  Hint 传播方法检查")
    print("─" * 78)
    n_hint_ok = 0
    for fn in REQUIRED_HINT_METHODS:
        found = fn in all_methods
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_hint_ok += 1
        print(f"  {status} {fn}")

    # ── Spill 方法检查 ──
    print("\n" + "─" * 78)
    print("  Spill 决策方法检查")
    print("─" * 78)
    n_spill_ok = 0
    for fn in REQUIRED_SPILL_METHODS:
        found = fn in all_methods
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_spill_ok += 1
        print(f"  {status} {fn}")

    # ── RegClass 辅助函数检查 ──
    print("\n" + "─" * 78)
    print("  RegClass 辅助函数检查")
    print("─" * 78)
    n_helper_ok = 0
    for fn in REQUIRED_REGCLASS_HELPERS:
        found = fn in all_methods
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_helper_ok += 1
        print(f"  {status} {fn}")

    # ── TargetMachine 集成检查 ──
    print("\n" + "─" * 78)
    print("  TargetMachine 集成 hook 检查")
    print("─" * 78)
    # 读取所有文本用于跨文件搜索
    all_text = ""
    for name, p in parsed.items():
        path = BACKEND_DIR / name
        if path.exists():
            all_text += path.read_text(encoding="utf-8")
    n_tm_ok = 0
    for hook in REQUIRED_TARGETMACHINE_HOOKS:
        found = hook in all_text
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_tm_ok += 1
        print(f"  {status} {hook}")

    # ── QISRegClass enum 检查 ──
    print("\n" + "─" * 78)
    print("  QISRegClass 枚举检查")
    print("─" * 78)
    n_enum_ok = 0
    for item in REQUIRED_QIS_REGC:
        if item == "QISRegClass":
            found = "QISRegClass" in all_enum_classes or "QISRegClass" in all_text
        elif item == "QISWaveSpillStats":
            found = "QISWaveSpillStats" in all_classes
        else:
            # GPR/PSI/ACC 是 enum class 的值
            found = item in all_regclass_uses or item in all_text
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_enum_ok += 1
        print(f"  {status} {item}")

    # ── 内联函数测试检查 ──
    print("\n" + "─" * 78)
    print("  ra_test.c 内联测试函数检查")
    print("─" * 78)
    n_test_ok = 0
    test_text = ""
    rt = BACKEND_DIR / "ra_test.c"
    if rt.exists():
        test_text = rt.read_text(encoding="utf-8")
    for fn in REQUIRED_INTRINSIC_TESTS:
        # 检查函数定义 (支持前缀匹配, 例如 test_psi_pressure 匹配 test_psi_pressure_16)
        # 模式: 函数名 + 可选的 _NN 后缀 + (
        pattern = rf"\b{re.escape(fn)}\w*\s*\("
        found = re.search(pattern, test_text) is not None
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_test_ok += 1
        print(f"  {status} {fn}")

    # ── 评分 ──
    print("\n" + "─" * 78)
    print("  最终评估")
    print("─" * 78)
    n_total_required = (
        len(REQUIRED_CLASSES) + len(REQUIRED_REGALLOC_METHODS) +
        len(REQUIRED_HINT_METHODS) + len(REQUIRED_SPILL_METHODS) +
        len(REQUIRED_REGCLASS_HELPERS) + len(REQUIRED_TARGETMACHINE_HOOKS) +
        len(REQUIRED_QIS_REGC) + len(REQUIRED_INTRINSIC_TESTS)
    )
    n_ok = (n_class_ok + n_method_ok + n_hint_ok + n_spill_ok +
            n_helper_ok + n_tm_ok + n_enum_ok + n_test_ok)
    score = int(100 * n_ok / n_total_required) if n_total_required > 0 else 0

    print(f"  关键类:        {n_class_ok}/{len(REQUIRED_CLASSES)}")
    print(f"  RegAlloc 方法: {n_method_ok}/{len(REQUIRED_REGALLOC_METHODS)}")
    print(f"  Hint 方法:     {n_hint_ok}/{len(REQUIRED_HINT_METHODS)}")
    print(f"  Spill 方法:    {n_spill_ok}/{len(REQUIRED_SPILL_METHODS)}")
    print(f"  辅助函数:      {n_helper_ok}/{len(REQUIRED_REGCLASS_HELPERS)}")
    print(f"  TM 集成 hook:  {n_tm_ok}/{len(REQUIRED_TARGETMACHINE_HOOKS)}")
    print(f"  RegClass 枚举: {n_enum_ok}/{len(REQUIRED_QIS_REGC)}")
    print(f"  测试函数:      {n_test_ok}/{len(REQUIRED_INTRINSIC_TESTS)}")
    print(f"  Phase 4 文件行数: {total_lines}")
    print(f"  综合评分: {n_ok}/{n_total_required} = {score}/100")

    if score >= 90:
        print(f"\n  状态: [OK] Phase 4 主体完成, 可进入 Phase 5 (MachineCode Emission)")
    elif score >= 70:
        print(f"\n  状态: [~] Phase 4 多数完成, 需补全缺失项")
    else:
        print(f"\n  状态: [WARN] Phase 4 早期, 需大量补全")

    # JSON
    if args.json:
        out = {
            "total_lines": total_lines,
            "classes_ok": n_class_ok,
            "regalloc_methods_ok": n_method_ok,
            "hint_methods_ok": n_hint_ok,
            "spill_methods_ok": n_spill_ok,
            "helpers_ok": n_helper_ok,
            "tm_hooks_ok": n_tm_ok,
            "enum_ok": n_enum_ok,
            "test_funcs_ok": n_test_ok,
            "score": score,
            "file_lines": {k: p["lines"] for k, p in parsed.items()},
        }
        Path(args.json).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n  JSON 报告: {args.json}")

    print("\n" + "═" * 78)
    return 0 if score >= 80 else 2


if __name__ == "__main__":
    sys.exit(main())
