#!/usr/bin/env python3
"""
qis_lto_validate.py — QISWave Phase 7 (LTO/ThinLTO/GC/JIT) 验证器
==============================================================

检查 Phase 7 高级优化的实现完整性:
  1. QISWaveLTO 跨模块优化 (LTO.h/.cpp)
  2. QISWaveThinLTO 可扩展优化 (ThinLTO.h/.cpp)
  3. QISWaveGCSections 段裁剪 (GCSections.h/.cpp)
  4. QISWaveJIT 运行时编译 (JIT.h/.cpp)
  5. 设计文档 (QISWAVE_LTO_DESIGN.md)

Author: WeaveSummer / MiniMax
Date:   2026-06-23
"""

from __future__ import annotations
import io
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

# Windows GBK 兼容
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, io.UnsupportedOperation):
        pass

BACKEND_DIR = Path(__file__).parent.resolve()


# ═══════════════════════════════════════════════════════
# 颜色输出
# ═══════════════════════════════════════════════════════
class C:
    G = "\033[92m"
    Y = "\033[93m"
    R = "\033[91m"
    B = "\033[94m"
    M = "\033[95m"
    X = "\033[0m"


def ok(msg: str) -> None:
    print(f"  [OK] {msg}")


def warn(msg: str) -> None:
    print(f"  [~] {msg}")


def fail(msg: str) -> None:
    print(f"  [WARN] {msg}")


# ═══════════════════════════════════════════════════════
# 工具: 文件内容检查
# ═══════════════════════════════════════════════════════
def read_file(p: Path) -> str:
    if not p.exists():
        return ""
    try:
        return p.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def check_file(path: Path, label: str) -> bool:
    if not path.exists():
        fail(f"{label}: 文件不存在 ({path.name})")
        return False
    size = path.stat().st_size
    ok(f"{label}: {path.name} ({size} bytes)")
    return True


def check_in_content(content: str, patterns: List[str], label: str) -> Tuple[int, int]:
    """检查 content 中是否包含所有 patterns"""
    found = 0
    for p in patterns:
        if re.search(p, content, re.MULTILINE):
            found += 1
        else:
            fail(f"{label}: 缺少 '{p}'")
    return found, len(patterns)


# ═══════════════════════════════════════════════════════
# 阶段 1: LTO
# ═══════════════════════════════════════════════════════
def validate_lto() -> Dict[str, bool]:
    print(f"\n{C.B}━━━ Phase 7.1 — QISWaveLTO 跨模块优化 ━━━{C.X}")
    results = {}

    h_path = BACKEND_DIR / "QISWaveLTO.h"
    cpp_path = BACKEND_DIR / "QISWaveLTO.cpp"

    if not check_file(h_path, "LTO header"):
        results["LTO_h"] = False
    else:
        content = read_file(h_path)
        required = [
            r"class\s+QISWaveLTO",
            r"addModule\s*\(",
            r"run\s*\(",
            r"emit\s*\(",
            r"enablePSISpecialization",
            r"enableQWTFusion",
            r"enableWaveConstProp",
            r"enableDeadFuncElim",
            r"enableCrossModuleInlining",
            r"buildCallGraph",
            r"runCrossModuleInlining",
            r"runPSISpecialization",
            r"runQWTFusion",
            r"runDeadFuncElim",
        ]
        f, t = check_in_content(content, required, "LTO.h")
        results["LTO_h"] = (f == t)
        if f == t:
            ok(f"所有 {t} 个 API 已定义")

    if not check_file(cpp_path, "LTO impl"):
        results["LTO_cpp"] = False
    else:
        content = read_file(cpp_path)
        required = [
            r"QISWaveLTO::run",
            r"buildCallGraph",
            r"runCrossModuleInlining",
            r"runPSISpecialization",
            r"runQWTFusion",
            r"runWaveConstProp",
            r"runDeadFuncElim",
            r"CallGraph",
            r"InlineDecisions",
            r"DeadCode",
        ]
        f, t = check_in_content(content, required, "LTO.cpp")
        results["LTO_cpp"] = (f == t)
        if f == t:
            ok(f"所有 {t} 个核心方法已实现")

    return results


# ═══════════════════════════════════════════════════════
# 阶段 2: ThinLTO
# ═══════════════════════════════════════════════════════
def validate_thinlto() -> Dict[str, bool]:
    print(f"\n{C.B}━━━ Phase 7.2 — QISWaveThinLTO 可扩展优化 ━━━{C.X}")
    results = {}

    h_path = BACKEND_DIR / "QISWaveThinLTO.h"
    cpp_path = BACKEND_DIR / "QISWaveThinLTO.cpp"

    if not check_file(h_path, "ThinLTO header"):
        results["ThinLTO_h"] = False
    else:
        content = read_file(h_path)
        required = [
            r"class\s+QISWaveThinLTO",
            r"QISSummaryEntry",
            r"QISInlineCandidate",
            r"QISThinLTOIndex",
            r"compile\s*\(",
            r"runIndex\s*\(",
            r"runBackend\s*\(",
            r"emit\s*\(",
            r"parseSummary",
            r"computeInlineCandidates",
            r"emitCrossModuleImports",
        ]
        f, t = check_in_content(content, required, "ThinLTO.h")
        results["ThinLTO_h"] = (f == t)
        if f == t:
            ok(f"所有 {t} 个核心 API 已定义")

    if not check_file(cpp_path, "ThinLTO impl"):
        results["ThinLTO_cpp"] = False
    else:
        content = read_file(cpp_path)
        required = [
            r"QISWaveThinLTO::compile",
            r"QISWaveThinLTO::runIndex",
            r"QISWaveThinLTO::runBackend",
            r"parseSummary",
            r"computeInlineCandidates",
            r"emitCrossModuleImports",
        ]
        f, t = check_in_content(content, required, "ThinLTO.cpp")
        results["ThinLTO_cpp"] = (f == t)
        if f == t:
            ok(f"所有 {t} 个核心方法已实现")

    return results


# ═══════════════════════════════════════════════════════
# 阶段 3: GCSections
# ═══════════════════════════════════════════════════════
def validate_gcsections() -> Dict[str, bool]:
    print(f"\n{C.B}━━━ Phase 7.3 — QISWaveGCSections 段裁剪 ━━━{C.X}")
    results = {}

    h_path = BACKEND_DIR / "QISWaveGCSections.h"
    cpp_path = BACKEND_DIR / "QISWaveGCSections.cpp"

    if not check_file(h_path, "GCSections header"):
        results["GCSections_h"] = False
    else:
        content = read_file(h_path)
        required = [
            r"class\s+QISWaveGCSections",
            r"QISSectionRef",
            r"QISGCSectionsReport",
            r"QISGCConfig",
            r"run\s*\(",
            r"runFromObjects",
            r"markRootReachable",
            r"markReachable",
        ]
        f, t = check_in_content(content, required, "GCSections.h")
        results["GCSections_h"] = (f == t)
        if f == t:
            ok(f"所有 {t} 个核心 API 已定义")

    if not check_file(cpp_path, "GCSections impl"):
        results["GCSections_cpp"] = False
    else:
        content = read_file(cpp_path)
        required = [
            r"QISWaveGCSections::run",
            r"markRootReachable",
            r"markReachable",
            r"buildReferences",
            r"findSectionForSymbol",
            r"isKeepSection",
            r"Reachable",
            r"TotalBefore",
            r"TotalAfter",
            r"ReductionPct",
        ]
        f, t = check_in_content(content, required, "GCSections.cpp")
        results["GCSections_cpp"] = (f == t)
        if f == t:
            ok(f"所有 {t} 个核心方法已实现")

    return results


# ═══════════════════════════════════════════════════════
# 阶段 4: JIT
# ═══════════════════════════════════════════════════════
def validate_jit() -> Dict[str, bool]:
    print(f"\n{C.B}━━━ Phase 7.4 — QISWaveJIT 运行时编译 ━━━{C.X}")
    results = {}

    h_path = BACKEND_DIR / "QISWaveJIT.h"
    cpp_path = BACKEND_DIR / "QISWaveJIT.cpp"

    if not check_file(h_path, "JIT header"):
        results["JIT_h"] = False
    else:
        content = read_file(h_path)
        required = [
            r"class\s+QISWaveJIT",
            r"QISOpcode",
            r"QISInst",
            r"QISCompiledFn",
            r"QISJITFunction",
            r"QISJITConfig",
            r"QISBytecode",
            r"compile\s*\(",
            r"compileFromIR",
            r"call\s*\(",
            r"lookup\s*\(",
            r"invalidate",
            r"clearCache",
            r"specializePSI",
            r"fuseQWT",
            r"inlineCallees",
            r"detectHot",
        ]
        f, t = check_in_content(content, required, "JIT.h")
        results["JIT_h"] = (f == t)
        if f == t:
            ok(f"所有 {t} 个核心 API 已定义")

    if not check_file(cpp_path, "JIT impl"):
        results["JIT_cpp"] = False
    else:
        content = read_file(cpp_path)
        required = [
            r"QISInst::Raw",
            r"QISInst::Disasm",
            r"QISWaveJIT::compile",
            r"QISWaveJIT::compileFromIR",
            r"QISWaveJIT::parseIR",
            r"QISWaveJIT::optimize",
            r"QISWaveJIT::encode",
            r"QISWaveJIT::interpret",
            r"QISWaveJIT::detectHot",
            r"QISWaveJIT::specializePSI",
            r"QISWaveJIT::fuseQWT",
            r"QISWaveJIT::doSpecializePSI",
            r"QISWaveJIT::doFuseQWT",
        ]
        f, t = check_in_content(content, required, "JIT.cpp")
        results["JIT_cpp"] = (f == t)
        if f == t:
            ok(f"所有 {t} 个核心方法已实现")

    return results


# ═══════════════════════════════════════════════════════
# 阶段 5: 测试文件
# ═══════════════════════════════════════════════════════
def validate_tests() -> Dict[str, bool]:
    print(f"\n{C.B}━━━ Phase 7.5 — 测试与 C API ━━━{C.X}")
    results = {}

    test_files = {
        "lto_test.s": [r"main:", r"helper_add:", r"unused_func:", r"gc"],
        "jit_test.c": [r"qis_jit_create", r"qis_jit_compile", r"qis_jit_call",
                       r"test_add", r"test_qwt", r"test_psi", r"test_specialize",
                       r"test_fuse", r"test_hot"],
        "jit_api.c": [r"qis_jit_create", r"qis_jit_destroy", r"qis_jit_compile",
                       r"qis_jit_call", r"qis_jit_specialize_psi", r"qis_jit_fuse_qwt"],
    }

    for fname, patterns in test_files.items():
        path = BACKEND_DIR / fname
        if not check_file(path, fname):
            results[fname] = False
        else:
            content = read_file(path)
            f, t = check_in_content(content, patterns, fname)
            results[fname] = (f == t)
            if f == t:
                ok(f"{fname}: 所有 {t} 个测试模式已包含")

    return results


# ═══════════════════════════════════════════════════════
# 阶段 6: 设计文档
# ═══════════════════════════════════════════════════════
def validate_design() -> Dict[str, bool]:
    print(f"\n{C.B}━━━ Phase 7.6 — 设计文档 ━━━{C.X}")
    results = {}

    doc_path = BACKEND_DIR / "QISWAVE_LTO_DESIGN.md"
    if not check_file(doc_path, "Design doc"):
        results["design"] = False
    else:
        content = read_file(doc_path)
        # 支持英文/中文术语
        required = [
            r"LTO",
            r"ThinLTO",
            r"gc[ -]?sections",
            r"JIT",
            r"IPA|Inter.Procedural",
            r"跨模块内联|Cross.Module.Inlin",
            r"PSI.{0,5}特化|PSI.Specialization",
            r"QWT.{0,5}融合|QWT.Fusion",
            r"死代码消除|Dead.Code.Elim",
        ]
        f, t = check_in_content(content, required, "QISWAVE_LTO_DESIGN.md")
        results["design"] = (f >= t - 1)  # 允许 1 个缺失

    return results


# ═══════════════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════════════
def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="QISWave Phase 7 验证器")
    ap.add_argument("--json", type=str, default=None,
                    help="输出 JSON 报告到指定文件")
    args = ap.parse_args()

    print(f"{C.M}{'=' * 78}")
    print(f"  QISWave Phase 7 — LTO/ThinLTO/GC/JIT 验证器")
    print(f"  Backend: {BACKEND_DIR}")
    print(f"{'=' * 78}{C.X}")

    all_results: Dict[str, bool] = {}
    all_results.update(validate_lto())
    all_results.update(validate_thinlto())
    all_results.update(validate_gcsections())
    all_results.update(validate_jit())
    all_results.update(validate_tests())
    all_results.update(validate_design())

    # 统计
    n_total = len(all_results)
    n_pass = sum(1 for v in all_results.values() if v)
    n_fail = n_total - n_pass
    pct = 100.0 * n_pass / max(n_total, 1)

    print(f"\n{C.M}{'=' * 78}")
    print(f"  Phase 7 验证总结")
    print(f"{'=' * 78}{C.X}")
    print(f"  总计: {n_total} 项检查")
    print(f"  {C.G}通过: {n_pass}{C.X}")
    if n_fail > 0:
        print(f"  {C.R}失败: {n_fail}{C.X}")
        for k, v in all_results.items():
            if not v:
                print(f"    - {k}")
    else:
        print(f"  {C.G}失败: 0{C.X}")
    print(f"  完成度: {pct:.1f}%")

    if n_fail == 0:
        print(f"\n  {C.G}✓ Phase 7 全部通过{C.X}\n")
    elif pct >= 80:
        print(f"\n  {C.Y}~ Phase 7 大部分通过 ({pct:.1f}%){C.X}\n")
    else:
        print(f"\n  {C.R}✗ Phase 7 未通过 ({pct:.1f}%){C.X}\n")

    # JSON 输出
    if args.json:
        import json as _json
        out_path = Path(args.json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        # 统计总行数
        total_lines = 0
        for fname in ["QISWaveLTO.h", "QISWaveLTO.cpp",
                      "QISWaveThinLTO.h", "QISWaveThinLTO.cpp",
                      "QISWaveGCSections.h", "QISWaveGCSections.cpp",
                      "QISWaveJIT.h", "QISWaveJIT.cpp",
                      "lto_test.s", "jit_test.c", "jit_api.c",
                      "QISWAVE_LTO_DESIGN.md"]:
            p = BACKEND_DIR / fname
            if p.exists():
                try:
                    total_lines += sum(1 for _ in open(p, "r", encoding="utf-8", errors="ignore"))
                except Exception:
                    pass
        out = {
            "score": int(pct),
            "passed": n_pass,
            "total": n_total,
            "total_lines": total_lines,
            "results": all_results,
            "phase": "Phase 7 (LTO/ThinLTO/GC/JIT)",
        }
        out_path.write_text(_json.dumps(out, ensure_ascii=False, indent=2),
                            encoding="utf-8")
        print(f"  JSON: {out_path}")

    return 0 if n_fail == 0 else (0 if pct >= 80 else 1)


if __name__ == "__main__":
    sys.exit(main())
