# -*- coding: utf-8 -*-
"""
WRL 批量编译运行器 (run_wrl.py)
================================
编译 scripts/wrl_recipes/ 下全部 .wrl 配方：
  1. 逐配方：词法 → 语法 → 语义校验 → 数字孪生预演（固定种子）
  2. 输出：outputs/wrl_compiled/<job>.json（编译结果+runcard）
           outputs/wrl_preview_report.md（汇总预演报告）
  3. 退出码 = 失败配方数（供 CI 使用）

用法：
  python atomic_printer_chain/scripts/run_wrl.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import List

import wrl_compiler as wrl

RECIPES_DIR = Path(__file__).resolve().parent / "wrl_recipes"
OUT_DIR = Path(__file__).resolve().parent.parent / "outputs"
COMPILED_DIR = OUT_DIR / "wrl_compiled"


def main() -> int:
    COMPILED_DIR.mkdir(parents=True, exist_ok=True)
    recipes = sorted(RECIPES_DIR.glob("*.wrl"))
    if not recipes:
        print("[run_wrl] ✗ 未找到配方文件")
        return 1

    results: List[dict] = []
    failures = 0
    for rp in recipes:
        try:
            res = wrl.compile_recipe(rp.read_text(encoding="utf-8"), src_name=rp.name)
        except SyntaxError as e:
            res = {"job": rp.stem, "source": rp.name, "validation": {"ok": False,
                   "errors": [str(e)], "warnings": []}, "preview": None,
                   "chamber": "?", "steps": [], "accept": []}
        ok = res["validation"]["ok"] and res["preview"] and res["preview"]["pass_rate"] >= 0.95
        res["_verdict"] = "✅ 通过" if ok else "❌ 失败"
        results.append(res)
        failures += 0 if ok else 1
        (COMPILED_DIR / f"{res['job']}.json").write_text(
            json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[run_wrl] {res['_verdict']} {res['job']:28s} 腔体={res['chamber']:6s} "
              f"步骤={len(res['steps'])} 断言={len(res['accept'])} "
              f"预演通过率={res['preview']['pass_rate'] if res['preview'] else '—'}")
        for e in res["validation"]["errors"]:
            print(f"    [错误] {e}")
        for w in res["validation"]["warnings"]:
            print(f"    [警告] {w}")

    # 汇总报告
    L: List[str] = []
    L.append("# WRL 配方语言 · 编译与数字孪生预演报告")
    L.append("")
    L.append("> 由 `scripts/run_wrl.py` 自动生成 · 固定种子蒙特卡洛（seed=42, n=300）· 原型级模型")
    L.append("")
    L.append("## 1. 配方总览")
    L.append("")
    L.append("| 作业 | 腔体 | 步骤 | 断言 | 语义校验 | 预演通过率 | 判定 |")
    L.append("|---|---|---|---|---|---|---|")
    for r in results:
        pr = r["preview"]["pass_rate"] if r["preview"] else "—"
        L.append(f"| {r['job']} | {r['chamber']} | {len(r['steps'])} | {len(r['accept'])} | "
                 f"{'✅' if r['validation']['ok'] else '❌'} | {pr} | {r['_verdict']} |")
    L.append("")
    L.append("## 2. 逐配方预演明细")
    L.append("")
    for r in results:
        L.append(f"### {r['job']}（{r['source']}）")
        L.append("")
        L.append(f"- 腔体：{r['chamber']} · 晶圆：{r['wafer'] if 'wafer' in r else '—'} · 步骤："
                 + " → ".join(f"{s['name']}" for s in r["steps"]) or "无")
        if r["validation"]["warnings"]:
            L.append(f"- 警告：{'；'.join(r['validation']['warnings'])}")
        p = r.get("preview")
        if p:
            L.append("")
            L.append("| 指标 | mean | 3σ | 断言通过率 |")
            L.append("|---|---|---|---|")
            for m, s in p["metrics"].items():
                L.append(f"| {m} | {s['mean']} | {s['sigma3']} | {s['pass_rate']:.0%} |")
        L.append("")
    L.append("## 3. 结论")
    L.append("")
    L.append(f"- 配方总数：{len(results)} · 通过：{len(results) - failures} · 失败：{failures}")
    L.append("- 语义校验：腔体/步骤/参数窗口/步骤顺序/ACCEPT 断言 全覆盖；ACCEPT 缺失或指标未建模会显式告警。")
    L.append("- 数字孪生：全部配方在固定种子下完成 300 次蒙特卡洛预演，通过率 ≥95% 视为工艺窗口落窗。")
    L.append("- 与 11 章 §3.2 一致：每个 APU 有 WRL 模板，验收标准内嵌为 ACCEPT 断言；编译产物即上机 runcard。")
    (OUT_DIR / "wrl_preview_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"\n[run_wrl] 汇总 → {OUT_DIR / 'wrl_preview_report.md'}")
    print(f"[run_wrl] 通过 {len(results) - failures}/{len(results)}，退出码={failures}")
    return failures


if __name__ == "__main__":
    sys.exit(main())
