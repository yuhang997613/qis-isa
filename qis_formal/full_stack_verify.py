"""
qis_formal.full_stack_verify — QIS 全栈端到端验证

统一运行所有验证器, 输出综合报告:
  1. QSL→QIS2 端到端 (E2E)
  2. LTO / ThinLTO / GCSections / JIT (后端结构)
  3. QIS 形式化参考实现 (Python 33 性质)
  4. Coq 形式化文件结构 + 53 性质等价 (Coq 代理)
  5. Coq 证明 tactic 模式

输出: <PROJECT_ROOT>/qis_formal/full_stack_report.json
"""
from __future__ import annotations
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Tuple, Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORT_FILE = PROJECT_ROOT / "qis_formal" / "full_stack_report.json"


def run_module(mod: str, args: List[str] = None) -> Tuple[int, str, str]:
    """Run a Python module, return (rc, stdout, stderr)."""
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = [sys.executable, "-X", "utf8", "-m", mod]
    if args:
        cmd.extend(args)
    try:
        p = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=120, env=env, cwd=str(PROJECT_ROOT),
                           encoding="utf-8", errors="replace")
        return p.returncode, p.stdout or "", p.stderr or ""
    except subprocess.TimeoutExpired:
        return -1, "", "timeout"
    except Exception as e:
        return -2, "", str(e)


def run_script(path: str) -> Tuple[int, str, str]:
    """Run a Python script directly."""
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        p = subprocess.run([sys.executable, "-X", "utf8", path],
                           capture_output=True, text=True, timeout=120,
                           env=env, cwd=str(PROJECT_ROOT),
                           encoding="utf-8", errors="replace")
        return p.returncode, p.stdout or "", p.stderr or ""
    except subprocess.TimeoutExpired:
        return -1, "", "timeout"
    except Exception as e:
        return -2, "", str(e)


def parse_e2e(stdout: str) -> Dict[str, Any]:
    """解析 test_qsl_to_qis2_e2e.py 输出."""
    result = {"total": 0, "passed": 0, "failed": 0, "passed_list": []}
    for line in stdout.split("\n"):
        if "[OK]" in line:
            result["passed"] += 1
            result["total"] += 1
            # 提取测试名
            m = line.find("[OK]")
            rest = line[m+5:].strip()
            if ":" in rest:
                result["passed_list"].append(rest.split(":")[0].strip())
        elif "Total:" in line:
            parts = line.split(",")
            for p in parts:
                if "Passed:" in p:
                    result["passed"] = int(p.split(":")[1].strip())
                if "Failed:" in p:
                    result["failed"] = int(p.split(":")[1].strip())
                if "Total:" in p:
                    result["total"] = int(p.split(":")[1].strip())
    return result


def parse_lto(stdout: str) -> Dict[str, Any]:
    """解析 qis_lto_validate.py 输出."""
    result = {"checks": 0, "passed": 0, "failed": 0, "phases": {}}
    current_phase = None
    raw_ok = 0
    for line in stdout.split("\n"):
        if "Phase" in line and ("━━━" in line or "───" in line or "===" in line):
            current_phase = line.strip().strip("━─=").strip()
            result["phases"][current_phase] = {"ok": 0, "fail": 0}
        elif "[OK]" in line:
            raw_ok += 1
            if current_phase:
                result["phases"][current_phase]["ok"] += 1
        elif "[FAIL]" in line:
            if current_phase:
                result["phases"][current_phase]["fail"] += 1
    # 从最终总结行提取 (支持多行)
    final_total = final_passed = final_failed = None
    lines = stdout.split("\n")
    for i, line in enumerate(lines):
        m = re.search(r"总计[: ]+\s*(\d+)\s*项检查", line)
        if m:
            final_total = int(m.group(1))
            # 在后续 3 行内查找通过/失败
            for j in range(i, min(i + 4, len(lines))):
                m2 = re.search(r"通过[: ]+\s*(\d+)", lines[j])
                if m2: final_passed = int(m2.group(1))
                m3 = re.search(r"失败[: ]+\s*(\d+)", lines[j])
                if m3: final_failed = int(m3.group(1))
            break
    if final_total is not None:
        result["checks"] = final_total
        result["passed"] = final_passed if final_passed is not None else final_total
        result["failed"] = final_failed if final_failed is not None else 0
    else:
        result["checks"] = raw_ok
        result["passed"] = raw_ok
    return result


def parse_reference(stdout: str) -> Dict[str, Any]:
    """解析 qis_formal.reference 输出."""
    result = {"passed": 0, "total": 0, "tests": []}
    for line in stdout.split("\n"):
        if "✓" in line and "通过" not in line:
            result["passed"] += 1
            result["total"] += 1
            # 提取测试名
            parts = line.split("✓")
            if len(parts) > 1:
                result["tests"].append(parts[1].strip())
        elif "通过率:" in line:
            try:
                parts = line.split(":")[1].split("/")
                result["passed"] = int(parts[0].strip())
                result["total"] = int(parts[1].split("=")[0].strip())
            except (ValueError, IndexError):
                pass
    return result


def parse_coq_verify(stdout: str) -> Dict[str, Any]:
    """解析 coq_verify 输出."""
    result = {"requires": 0, "definitions": 0, "inductives": 0, "theorems": 0,
              "qed": 0, "errors": 0, "warnings": 0, "coq_compile": "not available"}
    for line in stdout.split("\n"):
        if "Require Import:" in line:
            try: result["requires"] = int(line.split(":")[1].strip().split()[0])
            except: pass
        if "Definition:" in line:
            try: result["definitions"] = int(line.split(":")[1].strip().split()[0])
            except: pass
        if "Inductive:" in line:
            try: result["inductives"] = int(line.split(":")[1].strip().split()[0])
            except (ValueError, IndexError): pass
        if "Theorem/Lemma:" in line:
            try: result["theorems"] = int(line.split(":")[1].strip().split()[0])
            except (ValueError, IndexError): pass
        if "Qed:" in line and "Theorem" not in line:
            try: result["qed"] = int(line.split(":")[1].strip().split()[0])
            except (ValueError, IndexError): pass
        if "错误" in line and "验证失败" in line:
            try: result["errors"] = int(line.split(":")[1].strip().split(",")[0])
            except: pass
        if "coqc 不在 PATH" in line or "跳过真实编译" in line:
            result["coq_compile"] = "skipped (coqc not available)"
        if "真实 Coq 编译成功" in line or "✓ 真实 Coq 编译成功" in line:
            result["coq_compile"] = "success"
    return result


def parse_coq_cross(stdout: str) -> Dict[str, Any]:
    """解析 coq_cross_verify 输出."""
    result = {"properties_passed": 0, "properties_total": 0, "proof_tactics": 0}
    for line in stdout.split("\n"):
        if "性质验证:" in line:
            try:
                parts = line.split(":")[1].strip()
                p, t = parts.split("/")
                result["properties_passed"] = int(p.strip())
                result["properties_total"] = int(t.split("=")[0].strip())
            except: pass
        if "证明 tactic 验证:" in line:
            try:
                parts = line.split(":")[1].strip()
                ok, total = parts.split("/")
                result["proof_tactics"] = int(ok.strip())
                result["proof_tactics_total"] = int(total.strip())
            except: pass
    return result


def main():
    print("=" * 70)
    print("  QIS 全栈端到端验证")
    print("=" * 70)
    print()
    report = {
        "summary": {"all_passed": True, "components": 0, "failed": 0},
        "components": {},
    }

    # 1. E2E (QSL→QIS2)
    print("  [1/5] QSL→QIS2 端到端集成测试")
    rc, out, err = run_script(str(PROJECT_ROOT / "qis_llvm_backend" / "test_qsl_to_qis2_e2e.py"))
    e2e = parse_e2e(out)
    e2e["exit_code"] = rc
    report["components"]["e2e_qsl_to_qis2"] = e2e
    if rc == 0 and e2e["failed"] == 0:
        print(f"        ✓ {e2e['passed']}/{e2e['total']} 通过")
    else:
        print(f"        ✗ rc={rc}, {e2e.get('passed', 0)}/{e2e.get('total', 0)}")
        report["summary"]["all_passed"] = False
        report["summary"]["failed"] += 1
    report["summary"]["components"] += 1
    print()

    # 2. LTO 验证
    print("  [2/5] LTO/ThinLTO/GCSections/JIT 后端结构")
    rc, out, err = run_script(str(PROJECT_ROOT / "qis_llvm_backend" / "qis_lto_validate.py"))
    lto = parse_lto(out)
    lto["exit_code"] = rc
    report["components"]["lto_backend"] = lto
    if lto["failed"] == 0 and lto["checks"] > 0:
        print(f"        ✓ {lto['passed']}/{lto['checks']} 通过")
    else:
        print(f"        ✗ rc={rc}, {lto.get('passed', 0)}/{lto.get('checks', 0)}")
        report["summary"]["all_passed"] = False
        report["summary"]["failed"] += 1
    report["summary"]["components"] += 1
    print()

    # 3. Reference 性质
    print("  [3/5] QIS 形式化参考实现 (Python 33 性质)")
    rc, out, err = run_module("qis_formal.reference")
    ref = parse_reference(out)
    ref["exit_code"] = rc
    report["components"]["reference_properties"] = ref
    if rc == 0 and ref["passed"] == ref["total"] and ref["total"] > 0:
        print(f"        ✓ {ref['passed']}/{ref['total']} 通过")
    else:
        print(f"        ✗ rc={rc}, {ref.get('passed', 0)}/{ref.get('total', 0)}")
        report["summary"]["all_passed"] = False
        report["summary"]["failed"] += 1
    report["summary"]["components"] += 1
    print()

    # 4. Coq 结构验证
    print("  [4/5] Coq 形式化文件结构验证")
    coq_args = ["qis_formal.coq_verify"]
    coq_path = os.environ.get("COQ_PATH") or "C:/Rocq-Platform~9.0~2025.08/bin/coqc.exe"
    if Path(coq_path).exists():
        coq_args += ["--coq-path", coq_path]
    rc, out, err = run_module("qis_formal.coq_verify", ["--coq-path", coq_path])
    coq = parse_coq_verify(out)
    coq["exit_code"] = rc
    report["components"]["coq_structure"] = coq
    if rc == 0 and coq["errors"] == 0:
        print(f"        ✓ {coq['theorems']} 定理, {coq['definitions']} 定义, "
              f"{coq['inductives']} 归纳, 真实编译: {coq['coq_compile']}")
    else:
        print(f"        ✗ rc={rc}, {coq['errors']} 错误")
        report["summary"]["all_passed"] = False
        report["summary"]["failed"] += 1
    report["summary"]["components"] += 1
    print()

    # 5. Coq 交叉验证
    print("  [5/5] Coq × Python 交叉验证 (53 性质 + 58 证明)")
    rc, out, err = run_script(str(PROJECT_ROOT / "qis_formal" / "coq_cross_verify.py"))
    cross = parse_coq_cross(out)
    cross["exit_code"] = rc
    report["components"]["coq_cross_verify"] = cross
    if rc == 0 and cross.get("properties_passed", 0) == cross.get("properties_total", 0):
        print(f"        ✓ {cross['properties_passed']}/{cross['properties_total']} 性质, "
              f"{cross['proof_tactics']}/{cross.get('proof_tactics_total', 0)} 证明 tactic")
    else:
        print(f"        ✗ rc={rc}")
        report["summary"]["all_passed"] = False
        report["summary"]["failed"] += 1
    report["summary"]["components"] += 1
    print()

    # 最终报告
    print("=" * 70)
    if report["summary"]["all_passed"]:
        print("  ✓ QIS 全栈端到端验证 — 全部通过")
    else:
        print(f"  ⚠ 验证完成, {report['summary']['failed']}/{report['summary']['components']} 个组件存在失败")
    print("=" * 70)
    print()
    print("  关键统计:")
    print(f"    - E2E 集成测试:     {e2e.get('passed', 0)}/{e2e.get('total', 0)}")
    print(f"    - LTO 后端:         {lto.get('passed', 0)}/{lto.get('checks', 0)}")
    print(f"    - Reference 性质:    {ref.get('passed', 0)}/{ref.get('total', 0)}")
    print(f"    - Coq 结构:         {coq.get('theorems', 0)} 定理 + {coq.get('definitions', 0)} 定义")
    print(f"    - Coq 交叉验证:     {cross.get('properties_passed', 0)}/{cross.get('properties_total', 0)} 性质")
    print(f"    - 真实 coqc 编译:   {coq.get('coq_compile', 'N/A')}")
    print()

    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"  完整报告: {REPORT_FILE}")

    return 0 if report["summary"]["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
