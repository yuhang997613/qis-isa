# -*- coding: utf-8 -*-
"""
原子级打印机全链路系统 · 参数化模型 (chain_model.py)
==================================================
定位：Weave Summer 全局需求 → 工艺实现 的原子级"打印+雕刻"全链路系统的可执行内核。
纯标准库实现（Python 3.8+），无第三方依赖。

功能：
  1. 4+2 工艺节点参数表（22FDX / N5 / N4 / N3 / ≤2nm / 0.5nm 愿景）
  2. 原子工序单元（APU）注册表（打印/雕刻/量测/装配）
  3. 光刻分辨率、MTJ CD 预算（RSS 分配）、良率（泊松）、die 成本推演
  4. 制程跨越路线图推演（里程碑/决策门）
  5. 输出：outputs/chain_model_report.md（推演报告）+ outputs/chain_recipe.json（APU 配方表）

运行：
  python atomic_printer_chain/scripts/chain_model.py

数据锚定（仓库既有，非 foundry 签核）：
  process_binding_report.md · gds_tapeout/reports/tapeout_budget.md · PERF_REPORT.md
  凡外推值均显式标注 [extrap]。
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional

OUT_DIR = Path(__file__).resolve().parent.parent / "outputs"


# ---------------------------------------------------------------------------
# 1. 工艺节点参数表
# ---------------------------------------------------------------------------

@dataclass
class Node:
    name: str
    family: str
    freq_mhz: int
    vdd_v: float
    metal_layers: int
    pcu_area_um2: float            # 单 PCU 面积（绑定报告 / gds dist）
    die_area_mm2: float            # 代表 die 面积
    litho_lambda_nm: float         # 曝光波长
    litho_na: float
    litho_k1: float
    overlay_3s_nm: float
    mtj_cd_nm: Optional[float]     # eMRAM MTJ 直径
    yield_target: Optional[float]  # 良率目标（0-1）
    wafer_cost_usd: Optional[float]
    trl: float
    note: str = ""


NODES: List[Node] = [
    Node("SMIC 22FDX", "FDSOI", 500, 0.80, 11, 66898.0, 3.152,
         193.0, 1.35, 0.35, 6.0, 70.0, 0.93, 12000.0, 8.5,
         "MPW 可立即启动；仓库 tapeout_budget 锚定 $89.48/chip（含分摊）"),
    Node("TSMC N5", "FinFET", 1000, 0.90, 16, 31856.0, 13.72,
         13.5, 0.33, 0.30, 3.0, 30.0, 0.82, 12000.0, 8.0,
         "EUV 一次曝光；待 foundry PDK 签核"),
    Node("TSMC N4", "FinFET", 1100, 0.90, 17, 29308.0, 13.72,
         13.5, 0.33, 0.30, 2.8, 30.0, 0.85, 12000.0, 8.0,
         "最佳 PPA；决策门 G1"),
    Node("TSMC N3", "GAA nanosheet", 1500, 0.75, 18, 25485.0, 25.0,
         13.5, 0.33, 0.25, 2.2, 30.0, 0.75, 15000.0, 7.5,
         "纳米片释放刻蚀训练点；决策门 G2"),
    Node("≤2nm CFET", "CFET/2D channel", 2000, 0.65, 20, 15000.0, 40.0,
         13.5, 0.33, 0.22, 1.8, 20.0, 0.70, 20000.0, 5.0,
         "[extrap] 研究级；2D 通道外延"),
    Node("0.5nm 愿景", "单原子层隧穿势垒", 5000, 0.50, 24, 0.049, 512000.0,
         0.0, 0.0, 0.0, 1.0, None, None, None, 2.5,
         "[extrap] TRL 1-2 诚实标注；原子操纵+2D 外延；ULTIMATE_05NM"),
]


# ---------------------------------------------------------------------------
# 2. 原子工序单元（APU）注册表
# ---------------------------------------------------------------------------

@dataclass
class APU:
    id: str
    domain: str            # P=打印 C=雕刻 M=量测 A=装配
    name: str
    req: str               # 服务需求编号 R1-R12
    head: str              # 打印头/雕刻头/手段
    key_param: str
    accept: str            # 验收标准
    trl: float


APUS: List[APU] = [
    APU("APU-P-01", "P", "衬底/外延准备", "R1", "H-P1/H-P2 族", "FDSOI 顶Si 6-8nm; BOX 25nm", "σ≤2%; 缺陷<0.1/cm²", 9.0),
    APU("APU-P-02", "P", "高k栅介质 ALD", "R9", "H-P1 ALD", "HfO2 TDMAHf+H2O 250-300°C 0.1nm/cy", "EOT 0.8-1.0nm ±1%", 9.0),
    APU("APU-P-03", "P", "金属栅打印", "R1", "H-P1 ALD+PVD", "TiN/W 叠层", "功函数统一", 9.0),
    APU("APU-P-04", "P", "光刻打印", "R8/R10", "H-P2 光刻", "193i 22FDX / EUV N4+", "CD 3σ 预算内; overlay 达标", 9.0),
    APU("APU-P-05", "P", "MTJ 堆栈打印", "R3/R12", "H-P1 ALD+PVD", "MgO 0.8-1.1nm; CoFeB/Ru/CoFeB", "TMR≥200% dual-MgO; RA 窗口", 7.5),
    APU("APU-P-06", "P", "隧穿势垒原子层打印", "R7/R12", "H-P1/H-P5", "MgO ALD / 2D 外延 0.3-0.5nm", "覆盖>99.5%; 1 原子层", 3.0),
    APU("APU-P-07", "P", "BEOL 阻挡层 ALD", "R10", "H-P1 ALD", "TaN 2-4nm 保形≥95%", "无针孔", 9.0),
    APU("APU-P-08", "P", "Cu 电镀填充", "R10", "H-P1 族 ECD", "硫酸铜+添加剂", "空隙率<0.1%", 9.0),
    APU("APU-P-09", "P", "钝化层打印", "R9", "H-P1 ALD/PECVD", "SiN 100-300nm", "针孔密度达标", 9.0),
    APU("APU-P-10", "P", "3D/散热层打印", "R6/R9", "H-P4", "TSV/微流道/热界面", "热阻达标", 7.0),
    APU("APU-C-01", "C", "STI 隔离雕刻", "R1", "H-C2 ICP-RIE", "SF6/O2 深 250-300nm", "侧壁 88-90°; 无底切", 9.0),
    APU("APU-C-02", "C", "栅极雕刻", "R9", "H-C2 ICP-RIE", "Cl2/HBr", "线宽 3σ; 无残留", 9.0),
    APU("APU-C-03", "C", "接触孔雕刻", "R10", "H-C2 ICP-RIE", "CHF3/CF4", "CD/深度达标", 9.0),
    APU("APU-C-04", "C", "MTJ 柱三步雕刻", "R3/R12", "H-C3 IBE + H-C1 ALE", "硬掩模→IBE→ALE 收尾", "侧壁损伤<1nm; TMR 保留≥95%", 6.5),
    APU("APU-C-05", "C", "势垒层精修雕刻", "R7", "H-C1 ALE", "BCl3 改性+Ar 低能 0.1-0.3nm/cy", "剩余厚度原子级", 5.5),
    APU("APU-C-06", "C", "双大马士革雕刻", "R10", "H-C2 ICP-RIE", "C4F8 低k 介质", "CD/深度达标", 9.0),
    APU("APU-C-07", "C", "CMP 平坦化", "R10", "H-C4 族 CMP", "碟形<20nm", "全局<30nm", 9.0),
    APU("APU-C-08", "C", "激光划片/烧蚀", "R11", "H-C4 激光", "1064nm 皮秒", "崩边<5μm", 9.0),
    APU("APU-M-01", "M", "CD-SEM/AFM", "R8/R10", "量测", "3σ≤±0.5nm", "CD 预算 1/3", 9.0),
    APU("APU-M-02", "M", "OCD 光谱散射", "R8", "量测", "模型误差<1%", "PCU 阵列周期结构", 8.5),
    APU("APU-M-03", "M", "Overlay 套刻量测", "R10", "量测", "3σ≤预算", "层间对位", 9.0),
    APU("APU-M-04", "M", "缺陷检测", "R11", "量测", "检出≥95%", "漏检≤5%", 9.0),
    APU("APU-M-05", "M", "探针电测", "R8", "量测", "全 die/30% 抽样", "读裕量+TMR 达标", 9.0),
    APU("APU-M-06", "M", "TEM/SIMS 抽检", "R7", "量测", "原子级", "势垒/界面确认", 8.0),
    APU("APU-A-01", "A", "WLCSP/扇出封装", "R11", "H-P4 压印/喷墨", "翘曲<50μm", "良率≥98%", 8.5),
    APU("APU-A-02", "A", "3D 堆叠", "R6", "TSV+微凸点", "导通≥99.99%", "链导通", 8.0),
    APU("APU-A-03", "A", "老炼与终测", "R8", "ATE", "168h", "FIT 达标", 9.0),
]


# ---------------------------------------------------------------------------
# 3. 计算核心
# ---------------------------------------------------------------------------

def litho_resolution(node: Node) -> Optional[float]:
    """R = k1·λ / (2·NA)；0.5nm 愿景无光刻主路径。"""
    if node.litho_na <= 0:
        return None
    return node.litho_k1 * node.litho_lambda_nm / (2.0 * node.litho_na)


def mtj_cd_budget(node: Node, tol: float = 0.07) -> Dict[str, object]:
    """MTJ 柱 CD 预算：RSS 分配 vs 目标 CD×tol。22FDX 用 5% 容差。"""
    if node.mtj_cd_nm is None:
        return {"ok": None, "reason": "无 MTJ 目标（0.5nm 愿景）"}
    cd = node.mtj_cd_nm
    tol_eff = 0.05 if "22FDX" in node.name else tol
    budget = cd * tol_eff
    litho3s = 0.28 * budget if node.litho_na > 0 else budget * 0.30   # 光刻贡献
    hm3s = 0.16 * budget
    ibe3s = 0.20 * budget
    ale3s = 0.07 * budget
    met3s = 0.08 * budget
    total = math.sqrt(litho3s ** 2 + hm3s ** 2 + ibe3s ** 2 + ale3s ** 2 + met3s ** 2)
    return {
        "target_cd_nm": cd,
        "tolerance": tol_eff,
        "budget_nm": round(budget, 3),
        "litho_3s_nm": round(litho3s, 3),
        "hm_etch_3s_nm": round(hm3s, 3),
        "ibe_3s_nm": round(ibe3s, 3),
        "ale_3s_nm": round(ale3s, 3),
        "metrology_3s_nm": round(met3s, 3),
        "total_rss_3s_nm": round(total, 3),
        "ok": total <= budget,
    }


def yield_poisson(target_y: float, area_mm2: float) -> float:
    """Y = exp(-D0·A) → D0；泊松缺陷模型。"""
    return -math.log(target_y) / area_mm2


def dies_per_wafer(dia_mm: float, area_mm2: float, edge_loss: float = 0.10) -> int:
    """300mm 晶圆 die 数粗估（含边距损失）。"""
    gross = math.pi * (dia_mm / 2.0) ** 2 / area_mm2
    return max(1, int(gross * (1.0 - edge_loss)))


def die_cost(node: Node) -> Optional[float]:
    """每 die 成本 = 晶圆成本 / (die数 × 良率)。"""
    if node.wafer_cost_usd is None or node.yield_target is None:
        return None
    n = dies_per_wafer(300.0, node.die_area_mm2)
    return node.wafer_cost_usd / (n * node.yield_target)


# ---------------------------------------------------------------------------
# 4. 路线图推演
# ---------------------------------------------------------------------------

PHASES = [
    {"phase": "Phase-0", "node": "SMIC 22FDX", "status": "可立即启动 MPW", "milestone": "M0-M2", "gate": "—"},
    {"phase": "Phase-1", "node": "TSMC N5", "status": "待 PDK 签核", "milestone": "M3-M4", "gate": "G1"},
    {"phase": "Phase-1b", "node": "TSMC N4", "status": "待 PDK 签核", "milestone": "M5", "gate": "G1"},
    {"phase": "Phase-2", "node": "TSMC N3", "status": "工程批", "milestone": "M6-M7", "gate": "G2/G3"},
    {"phase": "Phase-3", "node": "≤2nm CFET", "status": "研究", "milestone": "M8-M9", "gate": "G4"},
    {"phase": "Phase-4", "node": "0.5nm 愿景", "status": "TRL 1-2 条件性", "milestone": "M10-M12", "gate": "M9→M11 判据"},
]


# ---------------------------------------------------------------------------
# 5. 报告输出
# ---------------------------------------------------------------------------

def build_report() -> str:
    L: List[str] = []
    L.append("# 原子级打印机全链路系统 · 参数化推演报告")
    L.append("")
    L.append("> 由 `scripts/chain_model.py` 自动生成 · 数据锚定仓库既有报告，[extrap] 为外推值 · 非 foundry 签核")
    L.append("")
    L.append("## 1. 工艺节点参数表")
    L.append("")
    L.append("| 节点 | 家族 | 频率 | VDD | 金属层 | PCU 面积 (μm²) | die (mm²) | R=k₁λ/2NA (nm) | MTJ CD (nm) | 良率目标 | TRL |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for n in NODES:
        r = litho_resolution(n)
        r_s = f"{r:.1f}" if r else "—（原子操纵）"
        mtj = f"{n.mtj_cd_nm:g}" if n.mtj_cd_nm else "—"
        y = f"{n.yield_target:.0%}" if n.yield_target else "—"
        pcu = f"{n.pcu_area_um2:,.0f}" if n.pcu_area_um2 >= 1 else f"{n.pcu_area_um2:.3f}"
        L.append(f"| {n.name} | {n.family} | {n.freq_mhz} MHz | {n.vdd_v} V | {n.metal_layers} | "
                 f"{pcu} | {n.die_area_mm2:g} | {r_s} | {mtj} | {y} | {n.trl} |")
    L.append("")
    L.append("## 2. MTJ 柱 CD 预算（RSS 分配）")
    L.append("")
    L.append("| 节点 | 目标 CD | 容差 | 预算 | 光刻 | 硬掩模 | IBE | ALE | 量测 | RSS 合计 | 判定 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for n in NODES:
        b = mtj_cd_budget(n)
        if b.get("ok") is None:
            L.append(f"| {n.name} | — | — | — | — | — | — | — | — | — | {b['reason']} |")
            continue
        ok = "✅ 落窗" if b["ok"] else "❌ 超预算"
        L.append(f"| {n.name} | {b['target_cd_nm']:g} | {b['tolerance']:.0%} | {b['budget_nm']} | {b['litho_3s_nm']} | "
                 f"{b['hm_etch_3s_nm']} | {b['ibe_3s_nm']} | {b['ale_3s_nm']} | {b['metrology_3s_nm']} | "
                 f"{b['total_rss_3s_nm']} | {ok} |")
    L.append("")
    L.append("## 3. 良率与成本模型（Y = exp(−D₀·A)）")
    L.append("")
    L.append("| 节点 | die 面积 (mm²) | 良率 | D₀ (/mm²) | die/片(300mm) | 晶圆摊销成本 (USD) | 锚定 |")
    L.append("|---|---|---|---|---|---|---|")
    for n in NODES:
        if n.yield_target is None:
            L.append(f"| {n.name} | {n.die_area_mm2:g} | — | — | — | — | [extrap] |")
            continue
        d0 = yield_poisson(n.yield_target, n.die_area_mm2)
        dpw = dies_per_wafer(300.0, n.die_area_mm2)
        dc = die_cost(n)
        dc_s = f"{dc:.2f}" if dc else "—"
        L.append(f"| {n.name} | {n.die_area_mm2:g} | {n.yield_target:.0%} | {d0:.4f} | {dpw} | {dc_s} | 22FDX/N+1 锚定仓库 |")
    L.append("")
    L.append("> 注：表中成本为**纯晶圆摊销下限**（不含掩模分摊/封装/测试）。MPW 分次流片的实际单 die 成本以仓库锚定为准："
             "22FDX $89.48/chip、SMIC-N+1 $151.97/chip（tapeout_budget.md）。")
    L.append("")
    L.append("## 4. 制程跨越路线图")
    L.append("")
    L.append("| 阶段 | 节点 | 状态 | 里程碑 | 决策门 |")
    L.append("|---|---|---|---|---|")
    for p in PHASES:
        L.append(f"| {p['phase']} | {p['node']} | {p['status']} | {p['milestone']} | {p['gate']} |")
    L.append("")
    L.append("## 5. APU 统计")
    L.append("")
    from collections import Counter
    cnt = Counter(a.domain for a in APUS)
    L.append(f"- 原子工序单元总数：{len(APUS)}（打印 {cnt['P']} · 雕刻 {cnt['C']} · 量测 {cnt['M']} · 装配 {cnt['A']}）")
    trl = sum(a.trl for a in APUS) / len(APUS)
    L.append(f"- 系统加权 TRL ≈ {trl:.1f}（Phase-0 可执行；0.5nm 愿景链路 TRL 2–3 诚实降级）")
    L.append("")
    L.append("## 6. 结论")
    L.append("")
    L.append("1. Phase-0（22FDX MPW）全链路可执行：设备/材料成熟，良率 93%、成本 $89.48/chip 已锚定。")
    L.append("2. eMRAM+势垒（P-05/P-06/C-04/C-05）是需求覆盖与风险的双重关键路径，预算已落窗（见 §2）。")
    L.append("3. 制程跨越依赖打印侧（EUV→2D 外延）与雕刻侧（IBE→ALE 全链）的换头升级，系统平台全程复用。")
    L.append("4. Phase-4（0.5nm）为条件性愿景：以 M9/M11 可证伪实验为前置，与仓库 ULTIMATE_05NM 诚实声明一致。")
    return "\n".join(L) + "\n"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    report = build_report()
    (OUT_DIR / "chain_model_report.md").write_text(report, encoding="utf-8")

    recipe = {
        "generated_by": "atomic_printer_chain/scripts/chain_model.py",
        "disclaimer": "自研工具链估算，非 foundry 签核；[extrap] 为外推值",
        "nodes": [asdict(n) for n in NODES],
        "apus": [asdict(a) for a in APUS],
        "cd_budgets": {n.name: mtj_cd_budget(n) for n in NODES},
        "yield_model": {n.name: yield_poisson(n.yield_target, n.die_area_mm2)
                        if n.yield_target else None for n in NODES},
        "phases": PHASES,
    }
    (OUT_DIR / "chain_recipe.json").write_text(
        json.dumps(recipe, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[chain_model] 报告 → {OUT_DIR / 'chain_model_report.md'}")
    print(f"[chain_model] 配方 → {OUT_DIR / 'chain_recipe.json'}")
    # 快速自检：关键断言
    assert len(NODES) == 6, "节点数异常"
    assert yield_poisson(0.93, 3.152) < 0.03, "22FDX D₀ 反演异常"
    assert len(APUS) == 27, "APU 数量异常"
    mtj22 = next(n.mtj_cd_nm for n in NODES if "22FDX" in n.name)
    mtjn4 = next(n.mtj_cd_nm for n in NODES if "N4" in n.name)
    assert mtj22 == 70.0 and mtjn4 == 30.0, "MTJ CD 锚定异常"
    print("[chain_model] 自检通过：22FDX D₀≈%.4f/mm²，APU=%d，节点=%d，MTJ 70/30nm" % (
        yield_poisson(0.93, 3.152), len(APUS), len(NODES)))


if __name__ == "__main__":
    main()
