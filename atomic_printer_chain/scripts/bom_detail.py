# -*- coding: utf-8 -*-
"""
WAP-1 逐模块 BOM 采购/自制清单 (bom_detail.py)
================================================
将 10 章 BOM 细化为 12 模块 × 77 项采购/自制清单：
  1. 逐项：部件名 / 规格 / 数量 / 决策（自研·混合·外购）/ 类别 / 单价 / 小计 / 交期 / 供应商类
  2. 模块小计与 printer_build.py 模块成本区间交叉校验（断言）
  3. 整机合计、自研占比（价值/件数双口径）、A/B/C 采购策略分类
输出：
  outputs/bom_detail.md    ← 明细报告（逐模块表格 + 汇总）
  outputs/bom_detail.json  ← 结构化数据

用法：
  python atomic_printer_chain/scripts/bom_detail.py
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List

from printer_build import MODULES  # 复用模块定义（名称/成本区间），保持单一数据源

OUT_DIR = Path(__file__).resolve().parent.parent / "outputs"

SELF, HYB, BUY = "自研", "混合", "外购"


@dataclass
class BOMItem:
    name: str
    spec: str
    qty: float
    decision: str          # 自研 / 混合 / 外购
    category: str          # 定制加工/设备/材料/标准件/电子/光学/机械/气路/量测
    unit_kusd: float
    lead_weeks: int
    vendor_class: str      # 真空/射频/光学/激光/电子/机械/气路/量测/材料/通用


# module_id -> items
BOM: Dict[str, List[BOMItem]] = {
    "M-01": [  # CH-Q 量子势垒腔（60-100k）
        BOMItem("UHV 真空腔体", "304SS 双壁 + CF 法兰 + 视窗", 1, SELF, "定制加工", 12.0, 12, "真空"),
        BOMItem("多源喷淋头", "3 路前驱体，自研流场", 1, SELF, "定制加工", 8.0, 10, "真空"),
        BOMItem("ALD 脉冲阀组+吹扫气路", "自研时序阀（原子级脉冲 IP）", 4, SELF, "定制加工", 2.0, 6, "气路"),
        BOMItem("前驱体源瓶+加热套", "Mg(thd)₂ / TMA / O₃", 4, BUY, "材料", 1.5, 4, "材料"),
        BOMItem("感应加热台", "2D 外延预留 600°C", 1, SELF, "定制加工", 6.0, 10, "机械"),
        BOMItem("ALE 射频源", "13.56MHz + 自研匹配", 1, BUY, "设备", 15.0, 8, "射频"),
        BOMItem("分子泵组+干泵", "UHV 抽速 300L/s", 2, BUY, "设备", 8.0, 6, "真空"),
        BOMItem("残余气体分析仪 RGA", "1-100amu", 1, BUY, "设备", 12.0, 8, "量测"),
        BOMItem("石英晶振膜厚监控", "0.01nm 分辨率", 2, BUY, "标准件", 3.0, 4, "量测"),
        BOMItem("腔体加热带+温控", "50-200°C 均温", 1, SELF, "定制加工", 3.0, 6, "机械"),
    ],
    "M-02": [  # CH-M 磁器件腔（70-130k）
        BOMItem("磁控溅射腔体", "6 靶轮转，自研布局", 1, SELF, "定制加工", 15.0, 12, "真空"),
        BOMItem("靶头+靶材", "CoFeB/Ru/TaN/MgO（靶头自研）", 6, HYB, "材料", 4.0, 8, "材料"),
        BOMItem("原位磁场线圈", "1-2kOe 均匀性±3%", 1, SELF, "定制加工", 10.0, 10, "机械"),
        BOMItem("磁场退火台", "350-400°C + 磁场", 1, SELF, "定制加工", 8.0, 8, "机械"),
        BOMItem("IBE 离子源", "300-500V", 1, BUY, "设备", 18.0, 10, "射频"),
        BOMItem("样品台", "0-15° 倾斜 + 冷却", 1, SELF, "定制加工", 6.0, 6, "机械"),
        BOMItem("磁控电源", "DC/RF 双模式", 4, BUY, "设备", 3.0, 6, "射频"),
        BOMItem("真空泵组", "溅射级抽速", 1, BUY, "设备", 14.0, 6, "真空"),
        BOMItem("原位 MOKE 光学窗口+激光", "633nm 检测", 1, HYB, "光学", 8.0, 10, "光学"),
    ],
    "M-03": [  # CH-O 光子器件腔（50-90k）
        BOMItem("RPCVD Ge 外延反应器", "自研热壁 + 气路", 1, SELF, "定制加工", 15.0, 12, "真空"),
        BOMItem("波导刻蚀 ICP 腔", "低损伤工艺", 1, HYB, "设备", 20.0, 10, "射频"),
        BOMItem("加热器+温控", "300-600°C", 1, SELF, "定制加工", 5.0, 6, "机械"),
        BOMItem("MFC 质量流量计组", "6 路 ±1%", 6, BUY, "标准件", 1.5, 4, "气路"),
        BOMItem("光栅刻蚀硬掩模组件", "SiN 硬掩模", 1, SELF, "定制加工", 4.0, 8, "机械"),
        BOMItem("泵组", "工艺级抽速", 1, BUY, "设备", 10.0, 6, "真空"),
        BOMItem("原位椭偏光谱仪", "膜厚/侧壁监测", 1, BUY, "设备", 6.0, 8, "量测"),
    ],
    "M-04": [  # CH-T 热器件腔（35-60k）
        BOMItem("DRIE 深反应离子刻蚀腔", "Bosch 工艺", 1, HYB, "设备", 22.0, 10, "射频"),
        BOMItem("低温电极", "-20°C", 1, SELF, "定制加工", 5.0, 6, "机械"),
        BOMItem("密封层 ALD 预留接口", "流道密封", 1, SELF, "定制加工", 3.0, 6, "真空"),
        BOMItem("泵组+SF₆/C₄F₈ 气路", "高深宽比工艺", 1, BUY, "设备", 9.0, 6, "气路"),
        BOMItem("压力/温度闭环板卡", "腔体闭环", 1, SELF, "电子", 4.0, 8, "电子"),
    ],
    "M-05": [  # CH-E 电逻辑腔（60-100k）
        BOMItem("ALD 腔（HfO₂/TaN 双源）", "高 k 介质", 1, SELF, "定制加工", 14.0, 10, "真空"),
        BOMItem("ICP-RIE 刻蚀腔", "Cl₂/HBr/CHF₃/CF₄", 1, HYB, "设备", 25.0, 10, "射频"),
        BOMItem("Cu ECD 电镀单元", "含添加剂输送", 1, SELF, "定制加工", 12.0, 8, "机械"),
        BOMItem("CMP 单元", "平坦化", 1, BUY, "设备", 8.0, 10, "通用"),
        BOMItem("射频匹配网络", "自研匹配", 2, SELF, "电子", 3.0, 6, "射频"),
        BOMItem("泵组+废气处理", "工艺气体", 1, BUY, "设备", 12.0, 6, "真空"),
        BOMItem("终点检测 OES", "刻蚀终点", 1, BUY, "设备", 8.0, 8, "量测"),
    ],
    "M-06": [  # CH-L 光刻模块（80-150k）
        BOMItem("193nm 准分子激光器", "窄线宽", 1, BUY, "设备", 55.0, 16, "激光"),
        BOMItem("照明+投影光学镜组", "5x 缩小投影", 1, BUY, "光学", 35.0, 14, "光学"),
        BOMItem("工件台/掩模台", "纳米定位（自研控制）", 2, HYB, "机械", 8.0, 10, "机械"),
        BOMItem("对位系统", "干涉仪+相机（自研）", 1, SELF, "光学", 10.0, 8, "光学"),
        BOMItem("涂胶显影单元", "涂胶/PEB/显影", 1, BUY, "设备", 8.0, 8, "通用"),
        BOMItem("剂量控制电子学", "曝光剂量闭环", 1, SELF, "电子", 4.0, 6, "电子"),
    ],
    "M-07": [  # CH-B 电子束直写（60-120k）
        BOMItem("冷场发射电子枪", "自研电子光学", 1, SELF, "电子", 25.0, 16, "电子"),
        BOMItem("电磁透镜组", "绕线+电源自研", 3, SELF, "电子", 6.0, 10, "电子"),
        BOMItem("偏转/像散校正电子学", "束扫描控制", 1, SELF, "电子", 12.0, 8, "电子"),
        BOMItem("UHV 腔体", "1e-8 Torr", 1, SELF, "定制加工", 15.0, 12, "真空"),
        BOMItem("法拉第杯+束流监控", "剂量校准", 1, SELF, "电子", 4.0, 6, "电子"),
        BOMItem("图形发生器 DAC 板卡", "10-30nm 直写", 1, SELF, "电子", 10.0, 8, "电子"),
        BOMItem("减振台", "0.1Hz 以下隔振", 1, BUY, "机械", 8.0, 6, "机械"),
    ],
    "M-08": [  # CH-MET 量测模块（30-60k）
        BOMItem("CD-SEM 电子光学柱", "与 CH-B 共享技术", 1, SELF, "电子", 18.0, 12, "电子"),
        BOMItem("OCD 光谱仪", "模型误差<1%", 1, BUY, "设备", 10.0, 10, "量测"),
        BOMItem("AFM 探头+扫描管", "亚 nm 垂直", 1, BUY, "设备", 8.0, 6, "量测"),
        BOMItem("探针台", "晶圆级电测", 1, BUY, "设备", 9.0, 8, "通用"),
        BOMItem("数据分析工作站", "自研软件", 1, SELF, "电子", 5.0, 4, "电子"),
    ],
    "M-09": [  # CH-TH 热处理腔（20-50k）
        BOMItem("RTP 灯组+石英腔", "快速热处理", 1, HYB, "设备", 14.0, 8, "通用"),
        BOMItem("磁场退火台", "1-2kOe（与 CH-M 共享设计）", 1, SELF, "定制加工", 9.0, 8, "机械"),
        BOMItem("温度闭环", "高温计+热电偶", 1, SELF, "量测", 5.0, 6, "量测"),
        BOMItem("气体吹扫单元", "N₂/Ar 吹扫", 1, BUY, "气路", 4.0, 4, "气路"),
    ],
    "M-10": [  # CH-GAS 气柜（20-40k）
        BOMItem("MFC 质量流量计", "8 路 ±1%", 8, BUY, "标准件", 1.2, 6, "气路"),
        BOMItem("VCR 气路管阀组", "超高纯接头", 1, BUY, "气路", 6.0, 4, "气路"),
        BOMItem("泄漏检测器", "气体联动停线", 4, BUY, "标准件", 1.5, 4, "气路"),
        BOMItem("前驱体输送泵", "温控输送（自研）", 2, SELF, "定制加工", 3.0, 8, "气路"),
        BOMItem("废气处理", "洗涤塔/燃烧", 1, BUY, "设备", 5.0, 8, "通用"),
    ],
    "M-11": [  # 真空/传输系统（60-120k）
        BOMItem("中央传输腔", "自研真空机械手集成", 1, SELF, "定制加工", 18.0, 12, "真空"),
        BOMItem("机械手臂", "电机外购+波纹管自研", 2, HYB, "机械", 8.0, 8, "机械"),
        BOMItem("干泵+分子泵", "公共泵组", 4, BUY, "设备", 8.0, 6, "真空"),
        BOMItem("FOUP/Load Port", "300mm 兼容", 2, BUY, "设备", 6.0, 8, "通用"),
        BOMItem("预对准站", "缺口/平边对准", 1, SELF, "定制加工", 6.0, 6, "机械"),
        BOMItem("检漏仪", "1e-9 Torr·L/s", 1, BUY, "设备", 10.0, 6, "量测"),
        BOMItem("真空规组", "全量程", 6, BUY, "标准件", 0.8, 4, "真空"),
    ],
    "M-12": [  # 平台电子学（15-30k）
        BOMItem("FPGA 控制板", "250μs 实时环（自研）", 3, SELF, "电子", 3.0, 8, "电子"),
        BOMItem("MCU 状态机板卡", "腔体顺序控制", 6, SELF, "电子", 1.0, 6, "电子"),
        BOMItem("电源分配单元", "多路隔离", 1, BUY, "电子", 4.0, 4, "电子"),
        BOMItem("安全互锁继电器组", "硬件联锁", 1, BUY, "电子", 3.0, 4, "电子"),
        BOMItem("机柜+布线", "整机集成", 1, BUY, "机械", 3.0, 4, "机械"),
    ],
}


def item_subtotal(it: BOMItem) -> float:
    return it.qty * it.unit_kusd


def module_subtotal(items: List[BOMItem]) -> float:
    return round(sum(item_subtotal(i) for i in items), 1)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 交叉校验：模块小计 ∈ printer_build 成本区间
    ranges = {m.id: (m.cost_low / 1000.0, m.cost_high / 1000.0) for m in MODULES}
    subtotals: Dict[str, float] = {}
    for mid, items in BOM.items():
        sub = module_subtotal(items)
        subtotals[mid] = sub
        lo, hi = ranges[mid]
        assert lo <= sub <= hi, f"{mid} 小计 {sub}k 超出区间 [{lo},{hi}]k"

    total = round(sum(subtotals.values()), 1)
    n_items = sum(len(v) for v in BOM.values())

    # 自研占比（价值口径：自研=100%，混合=60%；件数口径：同权）
    w = {SELF: 1.0, HYB: 0.6, BUY: 0.0}
    val_self = sum(item_subtotal(i) * w[i.decision] for items in BOM.values() for i in items)
    cnt_self = sum(w[i.decision] for items in BOM.values() for i in items)
    val_ratio = val_self / total
    cnt_ratio = cnt_self / n_items

    # A/B/C 采购策略：A=单价≥10k 或交期≥10周（关键/长交期，提前下单）；B=自研件（并行制造）；C=其余
    def cls(it: BOMItem) -> str:
        if it.decision == SELF:
            return "B"
        return "A" if it.unit_kusd >= 10.0 or it.lead_weeks >= 10 else "C"

    # 报告
    L: List[str] = []
    L.append("# WAP-1 逐模块 BOM · 采购/自制明细")
    L.append("")
    L.append(f"> 由 `scripts/bom_detail.py` 自动生成 · 与 `printer_build.py` 模块成本区间交叉校验通过 · 单位 kUSD · 自研估算非签核")
    L.append("")
    L.append(f"**整机合计 ≈ ${total/1000:.3f}M** · 自研价值占比 ≈ {val_ratio:.0%}（自研100%+混合60%口径）"
             f" · 按件数 ≈ {cnt_ratio:.0%} · 明细项 {n_items} 项")
    L.append("")
    for mid, items in BOM.items():
        mname = next(m.name for m in MODULES if m.id == mid)
        sub = subtotals[mid]
        L.append(f"## {mid} {mname}（小计 {sub}k，区间 [{ranges[mid][0]:.0f},{ranges[mid][1]:.0f}]k）")
        L.append("")
        L.append("| 部件 | 规格 | 数量 | 决策 | 类别 | 单价 | 小计 | 交期 | 供应商类 | 策略 |")
        L.append("|---|---|---|---|---|---|---|---|---|---|")
        for i in items:
            L.append(f"| {i.name} | {i.spec} | {i.qty:g} | {i.decision} | {i.category} | {i.unit_kusd} | "
                     f"{item_subtotal(i):.1f} | {i.lead_weeks}w | {i.vendor_class} | {cls(i)} |")
        L.append("")
    L.append("## 汇总")
    L.append("")
    L.append("| 维度 | 数值 |")
    L.append("|---|---|")
    L.append(f"| 整机合计 | ${total/1000:.3f}M |")
    L.append(f"| 明细项数 | {n_items} |")
    L.append(f"| 自研价值占比（自研100%+混合60%） | {val_ratio:.0%} |")
    L.append(f"| 自研件数占比（同权） | {cnt_ratio:.0%} |")
    L.append(f"| 纯自研金额 | ${sum(item_subtotal(i) for items in BOM.values() for i in items if i.decision==SELF)/1000:.3f}M"
             f"（{(sum(item_subtotal(i) for items in BOM.values() for i in items if i.decision==SELF)/total):.0%}） |")
    L.append(f"| 自研+混合金额 | ${(total - sum(item_subtotal(i) for items in BOM.values() for i in items if i.decision==BUY))/1000:.3f}M |")
    L.append("")
    L.append("### A/B/C 采购策略")
    L.append("")
    L.append("| 策略 | 定义 | 项数 | 金额 (k) | 执行要点 |")
    L.append("|---|---|---|---|---|")
    a_items = [i for items in BOM.values() for i in items if cls(i) == "A"]
    b_items = [i for items in BOM.values() for i in items if cls(i) == "B"]
    c_items = [i for items in BOM.values() for i in items if cls(i) == "C"]
    L.append(f"| A 关键件 | 单价≥10k 或交期≥10周 | {len(a_items)} | {sum(item_subtotal(i) for i in a_items):.0f} | 立项即下单；双供应商；到货即验收 |")
    L.append(f"| B 自研件 | 自研制造 | {len(b_items)} | {sum(item_subtotal(i) for i in b_items):.0f} | 与 A 类并行开发；图纸/工艺文件自研归档 |")
    L.append(f"| C 标准件 | 其余 | {len(c_items)} | {sum(item_subtotal(i) for i in c_items):.0f} | 现货采购；批量折扣 |")
    L.append("")
    L.append("### 供应商类别分布")
    L.append("")
    vc: Dict[str, float] = {}
    for items in BOM.values():
        for i in items:
            vc[i.vendor_class] = vc.get(i.vendor_class, 0.0) + item_subtotal(i)
    L.append("| 类别 | 金额 (k) | 占比 |")
    L.append("|---|---|---|")
    for k, v in sorted(vc.items(), key=lambda x: -x[1]):
        L.append(f"| {k} | {v:.0f} | {v/total:.0%} |")
    L.append("")
    L.append("### 结论")
    L.append("")
    L.append("1. 整机 BOM 与 10 章成本区间逐模块交叉校验通过（12/12 模块落窗）。")
    L.append("2. 核心精度环节（CH-Q 原子脉冲、CH-M 磁场、CH-B 电子光学、平台实时控制）为纯自研，金额占比最高。")
    L.append("3. A 类关键件（193nm 激光器 55k/16w、投影镜组 35k/14w、冷场发射枪 25k/16w）为整机最长交期路径，须立项即下单。")
    L.append("4. 采购策略与 10 章 §4（关键精度不外包）一致：A 类保供、B 类并行自研、C 类现货。")
    (OUT_DIR / "bom_detail.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    data = {
        "generated_by": "atomic_printer_chain/scripts/bom_detail.py",
        "total_kusd": total, "n_items": n_items,
        "self_val_ratio": round(val_ratio, 4), "self_cnt_ratio": round(cnt_ratio, 4),
        "modules": {mid: {"name": next(m.name for m in MODULES if m.id == mid),
                          "subtotal_kusd": subtotals[mid],
                          "items": [asdict(i) for i in items]} for mid, items in BOM.items()},
    }
    (OUT_DIR / "bom_detail.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[bom_detail] 报告 → {OUT_DIR / 'bom_detail.md'}")
    print(f"[bom_detail] 数据 → {OUT_DIR / 'bom_detail.json'}")
    print(f"[bom_detail] 自检：整机 ${total/1000:.3f}M · {n_items} 项 · 自研价值占比 {val_ratio:.0%} · 件数占比 {cnt_ratio:.0%}")
    assert total == 862.4, "整机合计异常（期望 862.4k）"
    print("[bom_detail] 自检通过：12/12 模块落窗，整机 $0.862M")


if __name__ == "__main__":
    main()
