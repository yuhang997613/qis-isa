#!/usr/bin/env python3
"""
qis_isel_validate.py — QIS LLVM ISel C++ 验证器
====================================================

扫描 Phase 3 落地的 C++ 文件, 检查关键类和函数.

用法:
  python qis_isel_validate.py
  python qis_isel_validate.py --json report.json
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
    "QISWaveTargetLowering",
    "QISWaveDAGToDAGISel",
    "QISWaveSubtarget",
    "QISWaveFrameLowering",
    "QISWaveInstrInfo",
    "QISWaveRegisterInfo",
    "QISWaveTargetMachine",
    "QISWaveMachineFunctionInfo",
]

REQUIRED_LOWERING = [
    "LowerI64Op",
    "LowerComplex",
    "LowerQISIntrinsic",
    "LowerGlobalAddress",
    "LowerCall",
    "LowerFormalArguments",
    "LowerReturn",
    "LowerVASTART",
    "LowerDYNAMIC_STACKALLOC",
    "LowerFRAMEADDR",
]

REQUIRED_SELECT = [
    "SelectWCONV",
    "SelectWATT",
    "SelectWPOOL",
    "SelectWMIX",
    "SelectQWT",
    "SelectMMV",
    "SelectMCONV2D",
    "SelectMQA",
    "SelectBARRIER",
    "SelectAddr",
    "SelectAddrFI",
]

REQUIRED_I64_OPS = [
    "lowerI64Add", "lowerI64Sub", "lowerI64Mul",
    "lowerI64And", "lowerI64Or", "lowerI64Xor",
    "lowerI64Shl", "lowerI64Sra", "lowerI64Srl",
    "lowerI64SetCC", "lowerI64Select",
]


def scan_file(path: Path) -> Dict:
    text = path.read_text(encoding="utf-8")
    return {
        "path": str(path.relative_to(ROOT)),
        "lines": text.count("\n") + 1,
        "classes": re.findall(r"(?:class|struct)\s+(\w+)\s*[:{]", text),
        "functions": re.findall(r"\b(\w+)\s*\([^;]*\)\s*(?:const)?\s*(?:\{|->|override)", text),
        "i64_funcs": [f for f in re.findall(r"SDValue\s+(\w+)\s*\(\s*SDValue", text)
                      if f.startswith("lowerI64")],
        "select_funcs": [f for f in re.findall(r"bool\s+(\w+)\s*\(\s*SDNode", text)
                         if f.startswith("Select")],
        "set_op_action": len(re.findall(r"setOperationAction\(", text)),
        "add_reg_class": len(re.findall(r"addRegisterClass\(", text)),
        "isq_node_enum": len(re.findall(r"\bRET\b|\bCALL\b|\bLUI\b|\bQWT\b|\bWCONV\b|\bMMV\b", text)),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=str, default=None)
    args = ap.parse_args()

    print("═" * 78)
    print("  QIS LLVM ISel C++ 验证器 (Phase 3 静态分析)")
    print("═" * 78)

    if not BACKEND_DIR.exists():
        print(f"  [ERROR] 后端目录不存在: {BACKEND_DIR}")
        return 1

    # Phase 3 文件
    phase3_files = {
        "QISWave.h":                      BACKEND_DIR / "QISWave.h",
        "QISWaveSubtarget.h":             BACKEND_DIR / "QISWaveSubtarget.h",
        "QISWaveSubtarget.cpp":           BACKEND_DIR / "QISWaveSubtarget.cpp",
        "QISWaveISelLowering.h":          BACKEND_DIR / "QISWaveISelLowering.h",
        "QISWaveISelLowering.cpp":        BACKEND_DIR / "QISWaveISelLowering.cpp",
        "QISWaveISelDAGToDAG.cpp":        BACKEND_DIR / "QISWaveISelDAGToDAG.cpp",
        "QISWaveFrameLowering.h":         BACKEND_DIR / "QISWaveFrameLowering.h",
        "QISWaveFrameLowering.cpp":       BACKEND_DIR / "QISWaveFrameLowering.cpp",
        "QISWaveInstrInfo.h":             BACKEND_DIR / "QISWaveInstrInfo.h",
        "QISWaveInstrInfo.cpp":           BACKEND_DIR / "QISWaveInstrInfo.cpp",
        "QISWaveRegisterInfo.h":          BACKEND_DIR / "QISWaveRegisterInfo.h",
        "QISWaveRegisterInfo.cpp":        BACKEND_DIR / "QISWaveRegisterInfo.cpp",
        "QISWaveMachineFunctionInfo.h":   BACKEND_DIR / "QISWaveMachineFunctionInfo.h",
        "QISWaveTargetMachine.h":         BACKEND_DIR / "QISWaveTargetMachine.h",
        "QISWaveTargetMachine.cpp":       BACKEND_DIR / "QISWaveTargetMachine.cpp",
        "IntrinsicsQISWave.td":           BACKEND_DIR / "IntrinsicsQISWave.td",
        "legal_test.c":                   BACKEND_DIR / "legal_test.c",
    }

    print(f"\n  Phase 3 落地 {len(phase3_files)} 个文件\n")

    parsed: Dict[str, Dict] = {}
    total_lines = 0
    for name, path in phase3_files.items():
        if path.exists():
            p = scan_file(path)
            parsed[name] = p
            total_lines += p["lines"]
            print(f"  [OK]    {name:<40} {p['lines']:>5} 行")
        else:
            print(f"  [MISS]  {name:<40}       缺失")
            parsed[name] = {"path": name, "lines": 0, "classes": [], "functions": [],
                            "i64_funcs": [], "select_funcs": [],
                            "set_op_action": 0, "add_reg_class": 0, "isq_node_enum": 0}

    print(f"\n  总行数: {total_lines}")

    # 聚合类/函数
    all_classes = set()
    all_i64_funcs = set()
    all_select_funcs = set()
    n_set_op = 0
    n_add_reg = 0
    for p in parsed.values():
        all_classes.update(p["classes"])
        all_i64_funcs.update(p["i64_funcs"])
        all_select_funcs.update(p["select_funcs"])
        n_set_op += p["set_op_action"]
        n_add_reg += p["add_reg_class"]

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

    # ── lowering 函数检查 ──
    print("\n" + "─" * 78)
    print("  关键 Lowering 函数检查")
    print("─" * 78)
    # 从 .h 文件和 .cpp 中抽取函数签名
    all_funcs_text = ""
    for name, p in parsed.items():
        path = BACKEND_DIR / name
        if path.exists():
            all_funcs_text += path.read_text(encoding="utf-8")
    n_lowering_ok = 0
    for fn in REQUIRED_LOWERING:
        # 支持 "::Fn" 或 "Fn(" 两种出现方式
        found = bool(re.search(rf"(?::|\s|\b){re.escape(fn)}\s*\(", all_funcs_text))
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_lowering_ok += 1
        print(f"  {status} {fn}")

    # ── Select 函数检查 ──
    print("\n" + "─" * 78)
    print("  关键 Select 函数检查")
    print("─" * 78)
    n_select_ok = 0
    for fn in REQUIRED_SELECT:
        # 用宽松匹配: 函数名后跟 (
        found = bool(re.search(rf"(?::|\s|\b){re.escape(fn)}\s*\(", all_funcs_text))
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_select_ok += 1
        print(f"  {status} {fn}")

    # ── i64 操作检查 ──
    print("\n" + "─" * 78)
    print("  i64 操作 lowering 覆盖 (11 个)")
    print("─" * 78)
    n_i64_ok = 0
    for op in REQUIRED_I64_OPS:
        found = op in all_i64_funcs or op in all_funcs_text
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_i64_ok += 1
        print(f"  {status} {op}")

    # ── 评分 ──
    print("\n" + "─" * 78)
    print("  最终评估")
    print("─" * 78)
    n_total_required = (
        len(REQUIRED_CLASSES) + len(REQUIRED_LOWERING) +
        len(REQUIRED_SELECT) + len(REQUIRED_I64_OPS)
    )
    n_ok = n_class_ok + n_lowering_ok + n_select_ok + n_i64_ok
    score = int(100 * n_ok / n_total_required)

    print(f"  关键类: {n_class_ok}/{len(REQUIRED_CLASSES)}")
    print(f"  Lowering 函数: {n_lowering_ok}/{len(REQUIRED_LOWERING)}")
    print(f"  Select 函数: {n_select_ok}/{len(REQUIRED_SELECT)}")
    print(f"  i64 操作: {n_i64_ok}/{len(REQUIRED_I64_OPS)}")
    print(f"  setOperationAction 调用: {n_set_op}")
    print(f"  addRegisterClass 调用:  {n_add_reg}")
    print(f"  Phase 3 文件行数: {total_lines}")
    print(f"  综合评分: {n_ok}/{n_total_required} = {score}/100")

    if score >= 90:
        print(f"\n  状态: [OK] Phase 3 主体完成, 可进入 Phase 4 (RegAlloc)")
    elif score >= 70:
        print(f"\n  状态: [~] Phase 3 多数完成, 需补全缺失项")
    else:
        print(f"\n  状态: [WARN] Phase 3 早期, 需大量补全")

    # JSON
    if args.json:
        out = {
            "total_lines": total_lines,
            "classes_ok": n_class_ok,
            "lowering_ok": n_lowering_ok,
            "select_ok": n_select_ok,
            "i64_ok": n_i64_ok,
            "score": score,
            "file_lines": {k: p["lines"] for k, p in parsed.items()},
        }
        Path(args.json).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n  JSON 报告: {args.json}")

    print("\n" + "═" * 78)
    return 0 if score >= 80 else 2


if __name__ == "__main__":
    sys.exit(main())
