#!/usr/bin/env python3
"""
qis_linker_validate.py — QIS LLVM Linker 验证器
==================================================

扫描 Phase 6 落地的 C/C++ 文件, 检查关键类、函数、relocation、link script.

用法:
  python qis_linker_validate.py
  python qis_linker_validate.py --json report.json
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
    "QISWaveELFObjectWriter",
    "QISWaveELFObjectReader",
    "QISWaveLinker",
]

REQUIRED_WRITER_METHODS = [
    "getRelocType",
    "needsRelocateWithSymbol",
    "getSectionHeaderSize",
]

REQUIRED_READER_METHODS = [
    "readHeader",
    "isValid",
    "readSections",
    "readSymbolTable",
    "readRelocations",
    "getSectionData",
    "getString",
    "applyRelocation",
    "applyRelocations",
]

REQUIRED_LINKER_METHODS = [
    "loadObject",
    "loadObjectFromMemory",
    "link",
    "linkToMemory",
    "resolveSymbols",
    "mergeSections",
    "applyAllRelocations",
    "setEntryPoint",
    "getNumInputObjects",
    "getNumSymbols",
    "getNumSections",
    "getNumRelocations",
]

REQUIRED_DATA_STRUCTS = [
    "QISSymbol",
    "QISSection",
    "QISObject",
    "QISLinkedOutput",
]

REQUIRED_RELOCATIONS = [
    "R_QISWAVE_NONE",
    "R_QISWAVE_32",
    "R_QISWAVE_PC32",
    "R_QISWAVE_CALL",
    "R_QISWAVE_BRANCH",
    "R_QISWAVE_JAL",
    "R_QISWAVE_HI20",
    "R_QISWAVE_LO12_I",
    "R_QISWAVE_LO12_S",
    "R_QISWAVE_48BIT",
    "R_QISWAVE_RELAX",
]

REQUIRED_LD_SECTIONS = [
    "MEMORY",
    "SECTIONS",
    ".text",
    ".rodata",
    ".data",
    ".bss",
    ".emram",
    ".qismeta",
    "ENTRY",
    "ORIGIN",
    "LENGTH",
    "ALIGN",
    "KEEP",
    "__data_start",
    "__data_end",
    "__bss_start",
    "__bss_end",
    "__stack_top",
    "__emram_start",
    "__emram_end",
]

REQUIRED_RUNTIME_SYMBOLS = [
    "_start",
    "main",
    "exit",
    "copy_data",
    "clear_bss",
    "call_init_array",
    "call_fini_array",
    "__stack_chk_fail",
    "qis_emram_prefetch",
    "qis_get_emram_base",
    "qis_get_emram_size",
]

REQUIRED_LOADER_FUNCS = [
    "qis_load_qis2",
    "qis_load_elf",
    "qis_load",
    "qis_run",
    "memcpy_to",
    "memset_to",
]

REQUIRED_LOADER_STRUCTS = [
    "QIS2_Header",
    "QIS2_Section",
    "Elf64_Ehdr",
    "Elf64_Shdr",
    "qis_load_info_t",
]

REQUIRED_ELF_CONSTANTS = [
    "QIS2_MAGIC",
    "QIS2_VERSION",
    "ELFMAG0",
    "SHT_NULL",
    "SHT_PROGBITS",
    "SHT_NOBITS",
    "SHT_SYMTAB",
    "SHT_STRTAB",
    "SHT_RELA",
]


def scan_file(path: Path) -> Dict:
    text = path.read_text(encoding="utf-8")
    method_pattern = r"(\w+)\s*\([^;{]*\)\s*(?:const)?\s*(?:\{|->|override|;)"
    class_pattern = r"(?:class|struct)\s+(?:\w+\s+)*(\w+)\s*[:{]"
    return {
        "path": str(path.relative_to(ROOT)),
        "lines": text.count("\n") + 1,
        "classes": re.findall(class_pattern, text),
        "structs": re.findall(r"typedef\s+struct\s+(\w+)", text),
        "methods": re.findall(method_pattern, text, re.DOTALL),
        "macros": re.findall(r"#define\s+(\w+)", text),
        "relocs": re.findall(r"R_QISWAVE_\w+", text),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=str, default=None)
    args = ap.parse_args()

    print("═" * 78)
    print("  QIS LLVM Linker 验证器 (Phase 6 静态分析)")
    print("═" * 78)

    if not BACKEND_DIR.exists():
        print(f"  [ERROR] 后端目录不存在: {BACKEND_DIR}")
        return 1

    phase6_files = {
        "QISWAVE_LINKER_DESIGN.md":       BACKEND_DIR / "QISWAVE_LINKER_DESIGN.md",
        "QISWaveELFObjectWriter.h":       BACKEND_DIR / "QISWaveELFObjectWriter.h",
        "QISWaveELFObjectWriter.cpp":     BACKEND_DIR / "QISWaveELFObjectWriter.cpp",
        "QISWaveELFObjectReader.h":       BACKEND_DIR / "QISWaveELFObjectReader.h",
        "QISWaveELFObjectReader.cpp":     BACKEND_DIR / "QISWaveELFObjectReader.cpp",
        "QISWaveLinker.h":                BACKEND_DIR / "QISWaveLinker.h",
        "QISWaveLinker.cpp":              BACKEND_DIR / "QISWaveLinker.cpp",
        "qiswave.ld":                     BACKEND_DIR / "qiswave.ld",
        "runtime_stub.c":                 BACKEND_DIR / "runtime_stub.c",
        "loader.c":                       BACKEND_DIR / "loader.c",
    }

    print(f"\n  Phase 6 落地 {len(phase6_files)} 个文件\n")

    parsed: Dict[str, Dict] = {}
    total_lines = 0
    for name, path in phase6_files.items():
        if path.exists():
            p = scan_file(path)
            parsed[name] = p
            total_lines += p["lines"]
            print(f"  [OK]    {name:<40} {p['lines']:>5} 行")
        else:
            print(f"  [MISS]  {name:<40}       缺失")
            parsed[name] = {"path": name, "lines": 0, "classes": [], "structs": [],
                            "methods": [], "macros": [], "relocs": []}

    print(f"\n  总行数: {total_lines}")

    # 聚合
    all_classes = set()
    all_structs = set()
    all_methods = set()
    all_macros = set()
    all_relocs = set()
    all_text = ""

    for name, p in parsed.items():
        all_classes.update(p["classes"])
        all_structs.update(p["structs"])
        all_methods.update(p["methods"])
        all_macros.update(p["macros"])
        all_relocs.update(p["relocs"])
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

    # ── Writer 方法 ──
    print("\n" + "─" * 78)
    print("  ELF Writer 方法")
    print("─" * 78)
    n_writer_ok = 0
    for fn in REQUIRED_WRITER_METHODS:
        found = fn in all_methods
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_writer_ok += 1
        print(f"  {status} {fn}")

    # ── Reader 方法 ──
    print("\n" + "─" * 78)
    print("  ELF Reader 方法")
    print("─" * 78)
    n_reader_ok = 0
    for fn in REQUIRED_READER_METHODS:
        found = fn in all_methods
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_reader_ok += 1
        print(f"  {status} {fn}")

    # ── Linker 方法 ──
    print("\n" + "─" * 78)
    print("  Linker 方法")
    print("─" * 78)
    n_linker_ok = 0
    for fn in REQUIRED_LINKER_METHODS:
        found = fn in all_methods
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_linker_ok += 1
        print(f"  {status} {fn}")

    # ── 数据结构 ──
    print("\n" + "─" * 78)
    print("  数据结构")
    print("─" * 78)
    n_struct_ok = 0
    for s in REQUIRED_DATA_STRUCTS:
        found = s in all_classes or s in all_structs or s in all_text
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_struct_ok += 1
        print(f"  {status} {s}")

    # ── Relocation 类型 ──
    print("\n" + "─" * 78)
    print("  Relocation 类型 (11 个)")
    print("─" * 78)
    n_reloc_ok = 0
    for r in REQUIRED_RELOCATIONS:
        found = r in all_relocs
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_reloc_ok += 1
        print(f"  {status} {r}")

    # ── 链接脚本检查 ──
    print("\n" + "─" * 78)
    print("  Link Script 元素")
    print("─" * 78)
    ld_text = ""
    ld = BACKEND_DIR / "qiswave.ld"
    if ld.exists():
        ld_text = ld.read_text(encoding="utf-8")
    n_ld_ok = 0
    for s in REQUIRED_LD_SECTIONS:
        found = s in ld_text
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_ld_ok += 1
        print(f"  {status} {s}")

    # ── Runtime Stub ──
    print("\n" + "─" * 78)
    print("  Runtime Stub 函数/符号")
    print("─" * 78)
    rt_text = ""
    rt = BACKEND_DIR / "runtime_stub.c"
    if rt.exists():
        rt_text = rt.read_text(encoding="utf-8")
    n_rt_ok = 0
    for s in REQUIRED_RUNTIME_SYMBOLS:
        found = re.search(rf"\b{re.escape(s)}\b", rt_text) is not None
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_rt_ok += 1
        print(f"  {status} {s}")

    # ── Loader 函数 ──
    print("\n" + "─" * 78)
    print("  Loader 函数")
    print("─" * 78)
    loader_text = ""
    lf = BACKEND_DIR / "loader.c"
    if lf.exists():
        loader_text = lf.read_text(encoding="utf-8")
    n_loader_ok = 0
    for fn in REQUIRED_LOADER_FUNCS:
        pattern = rf"\b{re.escape(fn)}\s*\("
        found = re.search(pattern, loader_text) is not None
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_loader_ok += 1
        print(f"  {status} {fn}")

    # ── Loader 结构 ──
    print("\n" + "─" * 78)
    print("  Loader 数据结构")
    print("─" * 78)
    n_lstruct_ok = 0
    for s in REQUIRED_LOADER_STRUCTS:
        found = s in loader_text
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_lstruct_ok += 1
        print(f"  {status} {s}")

    # ── ELF 常量 ──
    print("\n" + "─" * 78)
    print("  ELF 常量")
    print("─" * 78)
    n_const_ok = 0
    for c in REQUIRED_ELF_CONSTANTS:
        found = c in all_macros
        status = "[OK]  " if found else "[MISS]"
        if found:
            n_const_ok += 1
        print(f"  {status} {c}")

    # ── 评分 ──
    print("\n" + "─" * 78)
    print("  最终评估")
    print("─" * 78)
    n_total_required = (
        len(REQUIRED_CLASSES) + len(REQUIRED_WRITER_METHODS) +
        len(REQUIRED_READER_METHODS) + len(REQUIRED_LINKER_METHODS) +
        len(REQUIRED_DATA_STRUCTS) + len(REQUIRED_RELOCATIONS) +
        len(REQUIRED_LD_SECTIONS) + len(REQUIRED_RUNTIME_SYMBOLS) +
        len(REQUIRED_LOADER_FUNCS) + len(REQUIRED_LOADER_STRUCTS) +
        len(REQUIRED_ELF_CONSTANTS)
    )
    n_ok = (n_class_ok + n_writer_ok + n_reader_ok + n_linker_ok +
            n_struct_ok + n_reloc_ok + n_ld_ok + n_rt_ok +
            n_loader_ok + n_lstruct_ok + n_const_ok)
    score = int(100 * n_ok / n_total_required) if n_total_required > 0 else 0

    print(f"  关键类:      {n_class_ok}/{len(REQUIRED_CLASSES)}")
    print(f"  Writer 方法: {n_writer_ok}/{len(REQUIRED_WRITER_METHODS)}")
    print(f"  Reader 方法: {n_reader_ok}/{len(REQUIRED_READER_METHODS)}")
    print(f"  Linker 方法: {n_linker_ok}/{len(REQUIRED_LINKER_METHODS)}")
    print(f"  数据结构:    {n_struct_ok}/{len(REQUIRED_DATA_STRUCTS)}")
    print(f"  Relocation:  {n_reloc_ok}/{len(REQUIRED_RELOCATIONS)}")
    print(f"  Link Script: {n_ld_ok}/{len(REQUIRED_LD_SECTIONS)}")
    print(f"  Runtime:     {n_rt_ok}/{len(REQUIRED_RUNTIME_SYMBOLS)}")
    print(f"  Loader 函数: {n_loader_ok}/{len(REQUIRED_LOADER_FUNCS)}")
    print(f"  Loader 结构: {n_lstruct_ok}/{len(REQUIRED_LOADER_STRUCTS)}")
    print(f"  ELF 常量:    {n_const_ok}/{len(REQUIRED_ELF_CONSTANTS)}")
    print(f"  Phase 6 文件行数: {total_lines}")
    print(f"  综合评分: {n_ok}/{n_total_required} = {score}/100")

    if score >= 90:
        print(f"\n  状态: [OK] Phase 6 主体完成, 可进入 Phase 7 (LTO/ThinLTO)")
    elif score >= 70:
        print(f"\n  状态: [~] Phase 6 多数完成, 需补全缺失项")
    else:
        print(f"\n  状态: [WARN] Phase 6 早期, 需大量补全")

    if args.json:
        out = {
            "total_lines": total_lines,
            "classes_ok": n_class_ok,
            "writer_ok": n_writer_ok,
            "reader_ok": n_reader_ok,
            "linker_ok": n_linker_ok,
            "struct_ok": n_struct_ok,
            "reloc_ok": n_reloc_ok,
            "ld_ok": n_ld_ok,
            "rt_ok": n_rt_ok,
            "loader_ok": n_loader_ok,
            "lstruct_ok": n_lstruct_ok,
            "const_ok": n_const_ok,
            "score": score,
            "file_lines": {k: p["lines"] for k, p in parsed.items()},
        }
        Path(args.json).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n  JSON 报告: {args.json}")

    print("\n" + "═" * 78)
    return 0 if score >= 80 else 2


if __name__ == "__main__":
    sys.exit(main())
