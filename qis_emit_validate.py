#!/usr/bin/env python3
"""
qis_emit_validate.py — QIS LLVM MachineCode Emission 验证器
==============================================================

扫描 Phase 5 落地的 C++ 文件, 检查关键类、函数、编码器、反汇编器.

用法:
  python qis_emit_validate.py
  python qis_emit_validate.py --json report.json
"""

from __future__ import annotations
import argparse
import io
import json
import re
import sys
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
    "QISWaveMCInstLower",
    "QISWaveMCCodeEmitter",
    "QISWaveAsmPrinter",
    "QISWaveDisassembler",
]

REQUIRED_EMITTER_METHODS = [
    "encodeInstruction",
    "getBinaryCodeForInstr",
    "encodePhysReg",
    "getFixupForOperand",
]

REQUIRED_LOWER_METHODS = [
    "lowerInstruction",
    "lowerOperand",
    "lowerImmediate",
    "lowerGlobalAddress",
    "lowerBlockAddress",
    "lowerJumpTable",
    "lowerConstantPool",
    "lowerExternalSymbol",
    "createQISRegName",
    "AppendAddress",
]

REQUIRED_PRINTER_METHODS = [
    "EmitInstruction",
    "EmitFunctionBodyStart",
    "EmitFunctionBodyEnd",
    "EmitFunctionEntryLabel",
    "EmitStartOfAsmFile",
    "EmitEndOfAsmFile",
    "EmitModuleFlags",
    "EmitGlobalVariable",
    "setSubtarget",
]

REQUIRED_DISASSEMBLER_METHODS = [
    "getInstruction",
    "decodeR",
    "decodeI",
    "decodeS",
    "decodeU",
    "decodeJ",
    "decodeB",
    "decodeBarrier",
    "decodeHLT",
    "lookupLLVMOpcode",
    "decodePhysReg",
]

REQUIRED_OPCODES = [
    "OP_NOP", "OP_QWT", "OP_QQT", "OP_QFT", "OP_QRD",
    "OP_WCONV", "OP_WATT", "OP_WPOOL", "OP_WMIX",
    "OP_MRT", "OP_MQA", "OP_MMV", "OP_MCL",
    "OP_MCONV2D", "OP_MPOOL2D", "OP_MNORM2D", "OP_MCPY",
    "OP_TTC", "OP_TMR", "OP_TQC", "OP_SYS",
    "OP_BARRIER", "OP_FENCE", "OP_HLT",
]

REQUIRED_FUNCT3 = [
    "F3_RR", "F3_RI", "F3_LD", "F3_ST", "F3_BRANCH", "F3_JAL", "F3_BARRIER",
]

REQUIRED_FUNCT7 = [
    "F7_NORMAL", "F7_ALT", "F7_QIS", "F7_WAVE", "F7_MOE", "F7_TIME", "F7_BARRIER", "F7_HALT",
]

REQUIRED_FIXUPS = [
    "fixup_qiswave_call",
    "fixup_qiswave_branch",
    "fixup_qiswave_jal",
    "fixup_qiswave_pcrel_hi20",
    "fixup_qiswave_pcrel_lo12_i",
    "fixup_qiswave_pcrel_lo12_s",
    "fixup_qiswave_48bit_addr",
]

REQUIRED_ENCODERS = [
    "encodeR", "encodeI", "encodeS", "encodeU", "encodeJ", "encodeBarrier", "encodeHLT",
]

REQUIRED_TEST_SECTIONS = [
    "test_r_type", "test_i_type", "test_memory",
    "test_branches", "test_u_type", "test_qis_quantum",
    "test_wop", "test_mop", "test_top", "test_barrier",
    "test_acc", "test_psi", "test_emram", "test_complex",
    "test_imm_boundary", "test_halt", "test_linker",
]

REQUIRED_MNEMONICS = [
    "add", "sub", "and", "or", "xor", "sll", "srl", "sra",
    "addi", "andi", "ori", "xori",
    "lw", "sw", "lh", "sh", "lb", "sb",
    "beq", "bne", "blt", "bge", "jal", "ret", "call", "hlt",
    "lui", "auipc",
    "qwt", "qqt", "qft", "qrd",
    "wconv", "watt", "wpool", "wmix",
    "mrt", "mqa", "mmv", "mcl", "mconv2d", "mpool2d", "mnorm2d", "mcp",
    "ttc", "tmr", "tqc", "sys",
    "barrier", "fence",
]


def scan_file(path: Path) -> Dict:
    text = path.read_text(encoding="utf-8")
    method_pattern = r"(\w+)\s*\([^;{]*\)\s*(?:const)?\s*(?:\{|->|override|;)"
    # 类匹配: 处理 class MACRO ClassName { 模式
    class_pattern = r"(?:class|struct)\s+(?:\w+\s+)*(\w+)\s*[:{]"
    return {
        "path": str(path.relative_to(ROOT)),
        "lines": text.count("\n") + 1,
        "classes": re.findall(class_pattern, text),
        "enums": re.findall(r"enum(?:\s+class)?\s+(\w+)", text),
        "methods": re.findall(method_pattern, text, re.DOTALL),
        "opcodes": re.findall(r"OP_\w+", text),
        "funct3": re.findall(r"F3_\w+", text),
        "funct7": re.findall(r"F7_\w+", text),
        "fixups": re.findall(r"fixup_\w+", text),
        "encoders": re.findall(r"encode\w+", text),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=str, default=None)
    args = ap.parse_args()

    print("═" * 78)
    print("  QIS LLVM MachineCode Emission 验证器 (Phase 5 静态分析)")
    print("═" * 78)

    if not BACKEND_DIR.exists():
        print(f"  [ERROR] 后端目录不存在: {BACKEND_DIR}")
        return 1

    phase5_files = {
        "QISWAVE_EMIT_DESIGN.md":     BACKEND_DIR / "QISWAVE_EMIT_DESIGN.md",
        "QISWaveEncoding.h":          BACKEND_DIR / "QISWaveEncoding.h",
        "QISWaveMCInstLower.h":       BACKEND_DIR / "QISWaveMCInstLower.h",
        "QISWaveMCInstLower.cpp":     BACKEND_DIR / "QISWaveMCInstLower.cpp",
        "QISWaveMCCodeEmitter.h":     BACKEND_DIR / "QISWaveMCCodeEmitter.h",
        "QISWaveMCCodeEmitter.cpp":   BACKEND_DIR / "QISWaveMCCodeEmitter.cpp",
        "QISWaveAsmPrinter.h":        BACKEND_DIR / "QISWaveAsmPrinter.h",
        "QISWaveAsmPrinter.cpp":      BACKEND_DIR / "QISWaveAsmPrinter.cpp",
        "QISWaveDisassembler.h":      BACKEND_DIR / "QISWaveDisassembler.h",
        "QISWaveDisassembler.cpp":    BACKEND_DIR / "QISWaveDisassembler.cpp",
        "emit_test.s":                BACKEND_DIR / "emit_test.s",
    }

    print(f"\n  Phase 5 落地 {len(phase5_files)} 个文件\n")

    parsed: Dict[str, Dict] = {}
    total_lines = 0
    for name, path in phase5_files.items():
        if path.exists():
            p = scan_file(path)
            parsed[name] = p
            total_lines += p["lines"]
            print(f"  [OK]    {name:<40} {p['lines']:>5} 行")
        else:
            print(f"  [MISS]  {name:<40}       缺失")
            parsed[name] = {"path": name, "lines": 0, "classes": [], "enums": [],
                            "methods": [], "opcodes": [], "funct3": [],
                            "funct7": [], "fixups": [], "encoders": []}

    print(f"\n  总行数: {total_lines}")

    # 聚合
    all_classes = set()
    all_enums = set()
    all_methods = set()
    all_opcodes = set()
    all_funct3 = set()
    all_funct7 = set()
    all_fixups = set()
    all_encoders = set()
    all_text = ""

    for name, p in parsed.items():
        all_classes.update(p["classes"])
        all_enums.update(p["enums"])
        all_methods.update(p["methods"])
        all_opcodes.update(p["opcodes"])
        all_funct3.update(p["funct3"])
        all_funct7.update(p["funct7"])
        all_fixups.update(p["fixups"])
        all_encoders.update(p["encoders"])
        path = BACKEND_DIR / name
        if path.exists():
            all_text += path.read_text(encoding="utf-8")

    # ── 关键类检查 ──
    print("\n" + "─" * 78)
    print("  关键类检查")
    print("─" * 78)
    n_class_ok = 0
    for cls in REQUIRED_CLASSES:
        status = "[OK]  " if cls in all_classes else "[MISS]"
        if cls in all_classes:
            n_class_ok += 1
        print(f"  {status} class {cls}")

    # ── 发射器方法 ──
    print("\n" + "─" * 78)
    print("  MCCodeEmitter 方法检查")
    print("─" * 78)
    n_emitter_ok = 0
    for fn in REQUIRED_EMITTER_METHODS:
        found = fn in all_methods
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_emitter_ok += 1
        print(f"  {status} {fn}")

    # ── Lower 方法 ──
    print("\n" + "─" * 78)
    print("  MCInstLower 方法检查")
    print("─" * 78)
    n_lower_ok = 0
    for fn in REQUIRED_LOWER_METHODS:
        found = fn in all_methods
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_lower_ok += 1
        print(f"  {status} {fn}")

    # ── AsmPrinter 方法 ──
    print("\n" + "─" * 78)
    print("  AsmPrinter 方法检查")
    print("─" * 78)
    n_printer_ok = 0
    for fn in REQUIRED_PRINTER_METHODS:
        found = fn in all_methods
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_printer_ok += 1
        print(f"  {status} {fn}")

    # ── Disassembler 方法 ──
    print("\n" + "─" * 78)
    print("  Disassembler 方法检查")
    print("─" * 78)
    n_dis_ok = 0
    for fn in REQUIRED_DISASSEMBLER_METHODS:
        found = fn in all_methods
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_dis_ok += 1
        print(f"  {status} {fn}")

    # ── Opcode 编码 ──
    print("\n" + "─" * 78)
    print("  Opcode 编码 (24 个核心)")
    print("─" * 78)
    n_opcode_ok = 0
    for op in REQUIRED_OPCODES:
        found = op in all_opcodes
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_opcode_ok += 1
        print(f"  {status} {op}")

    # ── Funct3 编码 ──
    print("\n" + "─" * 78)
    print("  Funct3 编码")
    print("─" * 78)
    n_f3_ok = 0
    for f3 in REQUIRED_FUNCT3:
        found = f3 in all_funct3
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_f3_ok += 1
        print(f"  {status} {f3}")

    # ── Funct7 编码 ──
    print("\n" + "─" * 78)
    print("  Funct7 编码")
    print("─" * 78)
    n_f7_ok = 0
    for f7 in REQUIRED_FUNCT7:
        found = f7 in all_funct7
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_f7_ok += 1
        print(f"  {status} {f7}")

    # ── Fixup 类型 ──
    print("\n" + "─" * 78)
    print("  Fixup 类型")
    print("─" * 78)
    n_fixup_ok = 0
    for fx in REQUIRED_FIXUPS:
        found = fx in all_fixups
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_fixup_ok += 1
        print(f"  {status} {fx}")

    # ── 编码辅助函数 ──
    print("\n" + "─" * 78)
    print("  编码辅助函数")
    print("─" * 78)
    n_enc_ok = 0
    for enc in REQUIRED_ENCODERS:
        found = enc in all_encoders
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_enc_ok += 1
        print(f"  {status} {enc}")

    # ── 测试段 ──
    print("\n" + "─" * 78)
    print("  emit_test.s 测试段检查")
    print("─" * 78)
    n_test_ok = 0
    test_text = ""
    rt = BACKEND_DIR / "emit_test.s"
    if rt.exists():
        test_text = rt.read_text(encoding="utf-8")
    for fn in REQUIRED_TEST_SECTIONS:
        pattern = rf"^{re.escape(fn)}:"  # 标签定义
        found = re.search(pattern, test_text, re.MULTILINE) is not None
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_test_ok += 1
        print(f"  {status} {fn}")

    # ── 助记符 ──
    print("\n" + "─" * 78)
    print("  emit_test.s 助记符使用")
    print("─" * 78)
    n_mne_ok = 0
    for mne in REQUIRED_MNEMONICS:
        pattern = rf"\b{re.escape(mne)}\b"
        found = re.search(pattern, test_text) is not None
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_mne_ok += 1
        print(f"  {status} {mne}")

    # ── 评分 ──
    print("\n" + "─" * 78)
    print("  最终评估")
    print("─" * 78)
    n_total_required = (
        len(REQUIRED_CLASSES) + len(REQUIRED_EMITTER_METHODS) +
        len(REQUIRED_LOWER_METHODS) + len(REQUIRED_PRINTER_METHODS) +
        len(REQUIRED_DISASSEMBLER_METHODS) + len(REQUIRED_OPCODES) +
        len(REQUIRED_FUNCT3) + len(REQUIRED_FUNCT7) +
        len(REQUIRED_FIXUPS) + len(REQUIRED_ENCODERS) +
        len(REQUIRED_TEST_SECTIONS) + len(REQUIRED_MNEMONICS)
    )
    n_ok = (n_class_ok + n_emitter_ok + n_lower_ok + n_printer_ok +
            n_dis_ok + n_opcode_ok + n_f3_ok + n_f7_ok + n_fixup_ok +
            n_enc_ok + n_test_ok + n_mne_ok)
    score = int(100 * n_ok / n_total_required) if n_total_required > 0 else 0

    print(f"  关键类:      {n_class_ok}/{len(REQUIRED_CLASSES)}")
    print(f"  Emitter 方法: {n_emitter_ok}/{len(REQUIRED_EMITTER_METHODS)}")
    print(f"  Lower 方法:   {n_lower_ok}/{len(REQUIRED_LOWER_METHODS)}")
    print(f"  Printer 方法: {n_printer_ok}/{len(REQUIRED_PRINTER_METHODS)}")
    print(f"  Disassembler: {n_dis_ok}/{len(REQUIRED_DISASSEMBLER_METHODS)}")
    print(f"  Opcode:       {n_opcode_ok}/{len(REQUIRED_OPCODES)}")
    print(f"  Funct3:       {n_f3_ok}/{len(REQUIRED_FUNCT3)}")
    print(f"  Funct7:       {n_f7_ok}/{len(REQUIRED_FUNCT7)}")
    print(f"  Fixup:        {n_fixup_ok}/{len(REQUIRED_FIXUPS)}")
    print(f"  编码函数:     {n_enc_ok}/{len(REQUIRED_ENCODERS)}")
    print(f"  测试段:       {n_test_ok}/{len(REQUIRED_TEST_SECTIONS)}")
    print(f"  助记符:       {n_mne_ok}/{len(REQUIRED_MNEMONICS)}")
    print(f"  Phase 5 文件行数: {total_lines}")
    print(f"  综合评分: {n_ok}/{n_total_required} = {score}/100")

    if score >= 90:
        print(f"\n  状态: [OK] Phase 5 主体完成, 可进入 Phase 6 (MC 层 + linker)")
    elif score >= 70:
        print(f"\n  状态: [~] Phase 5 多数完成, 需补全缺失项")
    else:
        print(f"\n  状态: [WARN] Phase 5 早期, 需大量补全")

    if args.json:
        out = {
            "total_lines": total_lines,
            "classes_ok": n_class_ok,
            "emitter_methods_ok": n_emitter_ok,
            "lower_methods_ok": n_lower_ok,
            "printer_methods_ok": n_printer_ok,
            "disassembler_ok": n_dis_ok,
            "opcodes_ok": n_opcode_ok,
            "funct3_ok": n_f3_ok,
            "funct7_ok": n_f7_ok,
            "fixups_ok": n_fixup_ok,
            "encoders_ok": n_enc_ok,
            "test_sections_ok": n_test_ok,
            "mnemonics_ok": n_mne_ok,
            "score": score,
            "file_lines": {k: p["lines"] for k, p in parsed.items()},
        }
        Path(args.json).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n  JSON 报告: {args.json}")

    print("\n" + "═" * 78)
    return 0 if score >= 80 else 2


if __name__ == "__main__":
    sys.exit(main())
