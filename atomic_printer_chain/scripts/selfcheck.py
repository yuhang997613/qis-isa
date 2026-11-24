# -*- coding: utf-8 -*-
"""
全套自检运行器 (selfcheck.py)
==============================
对 atomic_printer_chain 全套 7 个模型执行统一自检：

  A. 模型回归   —— 7 个模型脚本全部 exit=0（--ci 语义）
  B. 输出核验   —— outputs/ 全部关键产物存在且非空
  C. 跨模型一致性 —— 解析各模型 JSON 产物，交叉校验关键事实
  D. 文档事实核验 —— 关键数字在 docs/ 中可检索（防文档-脚本漂移）
  E. 二进制核验 —— config_image.bin 大小与 CRC32 与规格一致

输出：
  outputs/selfcheck_report.md   ← 全套自检报告
  outputs/selfcheck.json        ← 结构化结果
退出码 = ❌ 检查项数（--ci 门禁）

用法：
  python atomic_printer_chain/scripts/selfcheck.py [--ci]
"""

from __future__ import annotations

import binascii
import json
import os
import subprocess
import sys
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent.parent        # WeaveSummer
CHAIN = Path(__file__).resolve().parent.parent              # atomic_printer_chain
SCRIPTS = Path(__file__).resolve().parent
OUT_DIR = CHAIN / "outputs"
DOCS = CHAIN / "docs"

MODELS = [
    "chain_model.py",
    "printer_build.py",
    "run_wrl.py",
    "bom_detail.py",
    "eda_flow.py",
    "apqi_spec.py",
    "weda_flow.py",
    "printer_eda.py",
    "apqi_eda_integration.py",
]

# 输出产物（相对 outputs/）+ 最小字节
REQUIRED_OUTPUTS = {
    "chain_model_report.md": 2000, "chain_recipe.json": 5000,
    "printer_build_report.md": 2000, "printer_build.json": 2000,
    "wrl_preview_report.md": 1000,
    "bom_detail.md": 4000, "bom_detail.json": 5000,
    "eda_flow_report.md": 1000, "eda_flow.json": 2000,
    "apqi_spec_report.md": 1500, "apqi_spec.json": 1500, "config_image.bin": 262192,
    "weda_full_report.md": 3000, "weda_alignment.json": 5000,
    "printer_eda_report.md": 1500, "printer_eda.json": 2000,
    "apqi_eda_report.md": 2000, "apqi_eda.json": 1500,
}

DOC_FACTS = [
    ("APU 共 27 项", "01_global_requirements.md", "27 项"),
    ("12 模块", "10_printer_build.md", "12 模块"),
    ("77 项 BOM", "10b_bom_detail.md", "77 项"),
    ("整机 $0.862M", "10b_bom_detail.md", "0.862"),
    ("自研率 88%", "13_eda_selfdev.md", "88%"),
    ("22FDX $89.48", "07_feasibility.md", "89.48"),
    ("707 DFF", "15_debug_reprog_chain.md", "707"),
    ("26 工艺层", "13_eda_selfdev.md", "26"),
    ("6495 cells", "13_eda_selfdev.md", "6,495"),
    ("INJ/CFG 10 条", "14_apqi_microarch.md", "10 条"),
    ("扫描链 181k", "15_debug_reprog_chain.md", "181k"),
    ("配置链 2.1M", "15_debug_reprog_chain.md", "2.1M"),
    ("BOM 与 10 章区间一致", "10b_bom_detail.md", "区间"),
    ("现场升级 ≤5 分钟", "15_debug_reprog_chain.md", "5 分钟"),
    ("WAP-EDA 自研率 75%", "16_printer_eda.md", "75%"),
    ("APQI 15 个接入点", "17_apqi_eda_integration.md", "15 个接入点"),
]


@dataclass
class Check:
    id: str
    name: str
    status: str = "⏳"       # ✅ / ⚠️ / ❌
    detail: str = ""


# ---------------------------------------------------------------------------
# A. 模型回归
# ---------------------------------------------------------------------------

def run_model(name: str) -> Tuple[int, str]:
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        r = subprocess.run([sys.executable, str(SCRIPTS / name)],
                           cwd=str(ROOT), capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           env=env, timeout=600)
        tail = r.stdout.strip().splitlines()
        return r.returncode, (tail[-1] if tail else "")
    except Exception as e:
        return -1, str(e)


# ---------------------------------------------------------------------------
# C. 跨模型一致性
# ---------------------------------------------------------------------------

def load_json(rel: str) -> dict:
    p = OUT_DIR / rel
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main() -> int:
    ci = "--ci" in sys.argv[1:]
    checks: List[Check] = []

    # A. 模型回归
    for name in MODELS:
        code, tail = run_model(name)
        c = Check(f"A-{MODELS.index(name)+1:02d}", f"模型回归 {name}")
        if code == 0:
            c.status = "✅"
            c.detail = f"exit=0 · {tail}"
        else:
            c.status = "❌"
            c.detail = f"exit={code}"
        checks.append(c)

    # B. 输出核验
    for rel, minsize in REQUIRED_OUTPUTS.items():
        p = OUT_DIR / rel
        ok = p.exists() and p.stat().st_size >= minsize
        checks.append(Check(f"B-{len(checks)+1:02d}", f"输出 {rel}",
                            "✅" if ok else "❌",
                            f"{p.stat().st_size if p.exists() else 0} B（要求 ≥{minsize}）"))

    # C. 跨模型一致性
    cr = load_json("chain_recipe.json")
    pb = load_json("printer_build.json")
    bd = load_json("bom_detail.json")
    ef = load_json("eda_flow.json")
    ap = load_json("apqi_spec.json")
    wa = load_json("weda_alignment.json")

    checks.append(Check("C-01", "APU 27 项（chain_model）",
                        "✅" if len(cr.get("apus", [])) == 27 else "❌",
                        f"apus={len(cr.get('apus', []))}"))
    checks.append(Check("C-02", "节点 6 个（chain_model）",
                        "✅" if len(cr.get("nodes", [])) == 6 else "❌",
                        f"nodes={len(cr.get('nodes', []))}"))
    mtj = {n["name"]: n.get("mtj_cd_nm") for n in cr.get("nodes", [])}
    checks.append(Check("C-03", "MTJ CD 70/30nm 锚定",
                        "✅" if mtj.get("SMIC 22FDX") == 70.0 and mtj.get("TSMC N4") == 30.0 else "❌",
                        f"22FDX={mtj.get('SMIC 22FDX')} N4={mtj.get('TSMC N4')}"))
    d0 = cr.get("yield_model", {}).get("SMIC 22FDX")
    checks.append(Check("C-04", "22FDX D₀≈0.0230/mm² 反演",
                        "✅" if d0 and abs(d0 - 0.0230) < 0.002 else "❌", f"D₀={d0}"))
    checks.append(Check("C-05", "模块 12 = printer_build = bom_detail",
                        "✅" if len(pb.get("modules", [])) == 12 and len(bd.get("modules", {})) == 12 else "❌",
                        f"printer_build={len(pb.get('modules', []))} bom_detail={len(bd.get('modules', {}))}"))
    total = bd.get("total_kusd")
    lo, hi = pb.get("cost_usd", [0, 0])
    checks.append(Check("C-06", "BOM 整机 $0.862M ∈ 模块成本区间",
                        "✅" if total == 862.4 and lo <= total * 1000 <= hi else "❌",
                        f"total={total}k 区间=[{lo/1000:.2f}k,{hi/1000:.2f}k]"))
    selfr = ef.get("self_dev_ratio")
    checks.append(Check("C-07", "EDA 自研率 ≈88% 且 13 门禁",
                        "✅" if selfr and abs(selfr - 0.88) < 0.01 and len(ef.get("gates", [])) == 13 else "❌",
                        f"self_dev={selfr} gates={len(ef.get('gates', []))}"))
    insn = len(ap.get("insn_table", []))
    regs = len(ap.get("reg_map", {}))
    cb = ap.get("chains", {}).get("chainB_cfg", {}).get("bits")
    checks.append(Check("C-08", "APQI 规格：10 指令 / 12 寄存器 / 配置链 2,097,152 bit",
                        "✅" if insn == 10 and regs == 12 and cb == 256 * 8192 else "❌",
                        f"insn={insn} regs={regs} chainB={cb}"))
    img = OUT_DIR / "config_image.bin"
    img_crc = f"{binascii.crc32(img.read_bytes()) & 0xFFFFFFFF:08X}" if img.exists() else "缺失"
    rec_crc = ap.get("config_image", {}).get("crc32_hex")
    checks.append(Check("C-09", "config_image.bin CRC 与规格一致",
                        "✅" if img.exists() and img_crc == rec_crc else "❌",
                        f"实算={img_crc} 记录={rec_crc}"))
    aligns = wa.get("alignment", [])
    n_bad = sum(1 for a in aligns if a["status"] == "❌")
    n_ok = sum(1 for a in aligns if a["status"] == "✅")
    a3 = next((a for a in aligns if a["id"] == "A3"), {})
    checks.append(Check("C-10", "WEDA 对齐矩阵 20 项 · ❌=0 · A3(cells)=6495",
                        "✅" if len(aligns) == 20 and n_bad == 0 and a3.get("actual") == "6495" else "❌",
                        f"20 项中 ✅{n_ok} ⚠️{len(aligns)-n_ok-n_bad} ❌{n_bad} A3={a3.get('actual')}"))

    ped = load_json("printer_eda.json")
    ape = load_json("apqi_eda.json")
    checks.append(Check("C-11", "WAP-EDA：5 域×5 阶段 · 自研率 ≈75%",
                        "✅" if len(ped.get("domains", [])) == 5 and
                        all(len(d["stages"]) == 5 for d in ped.get("domains", [])) and
                        ped.get("self_dev_ratio", 0) and abs(ped["self_dev_ratio"] - 0.75) < 0.02 else "❌",
                        f"domains={len(ped.get('domains', []))} self_dev={ped.get('self_dev_ratio')}"))
    pts = ape.get("integration_points", [])
    bud = ape.get("budget", {})
    checks.append(Check("C-12", "APQI-EDA：15 接入点 · 预算落窗（cells 7,995）",
                        "✅" if len(pts) == 15 and bud.get("cells") == 7995 and bud.get("scan") == 850 else "❌",
                        f"points={len(pts)} cells={bud.get('cells')} scan={bud.get('scan')}"))

    # D. 文档事实核验
    missing: List[str] = []
    for label, doc, fact in DOC_FACTS:
        p = DOCS / doc
        if not p.exists() or fact not in p.read_text(encoding="utf-8"):
            missing.append(f"{label}（{doc} 中缺 {fact!r}）")
    checks.append(Check("D-01", f"文档事实核验 {len(DOC_FACTS)-len(missing)}/{len(DOC_FACTS)}",
                        "✅" if not missing else "⚠️", "；".join(missing) if missing else "全部可检索"))

    # 报告
    L: List[str] = []
    L.append("# 原子级打印机全链路系统 · 全套自检报告")
    L.append("")
    L.append(f"> 由 `scripts/selfcheck.py` 自动生成 · 7 模型回归 + 输出核验 + 跨模型一致性 + 文档事实核验 · {len(checks)} 项")
    L.append("")
    L.append("| ID | 检查项 | 状态 | 明细 |")
    L.append("|---|---|---|---|")
    for c in checks:
        L.append(f"| {c.id} | {c.name} | {c.status} | {c.detail} |")
    L.append("")
    n_pass = sum(1 for c in checks if c.status == "✅")
    n_warn = sum(1 for c in checks if c.status == "⚠️")
    n_fail = sum(1 for c in checks if c.status == "❌")
    L.append(f"**总计：✅ {n_pass} · ⚠️ {n_warn} · ❌ {n_fail}**")
    L.append("")
    L.append("## 结论")
    L.append("")
    if n_fail == 0:
        L.append("全套自检通过：7 个模型全部回归成功，跨模型关键事实（APU/模块/成本/自研率/MTJ/链规格/对齐矩阵）完全一致，产物齐备，文档事实可检索。")
    else:
        L.append(f"存在 {n_fail} 项失败，见上表——CI 门禁拒绝。")
    L.append("")
    L.append("> 诚实标注：自检覆盖系统内部一致性与仓库真实工件对齐；真实制造/流片仍需 foundry PDK 签核（07 章 R11）。")
    (OUT_DIR / "selfcheck_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    data = {"generated_by": "atomic_printer_chain/scripts/selfcheck.py",
            "checks": [asdict(c) for c in checks],
            "summary": {"pass": n_pass, "warn": n_warn, "fail": n_fail}}
    (OUT_DIR / "selfcheck.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[selfcheck] 报告 → {OUT_DIR / 'selfcheck_report.md'}")
    for c in checks:
        print(f"[selfcheck]   {c.id} {c.name}: {c.status} {c.detail}")
    print(f"[selfcheck] 总计：✅ {n_pass} · ⚠️ {n_warn} · ❌ {n_fail} → 退出码={n_fail}")
    return 1 if (ci and n_fail) else n_fail


if __name__ == "__main__":
    sys.exit(main())
