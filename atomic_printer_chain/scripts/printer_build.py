# -*- coding: utf-8 -*-
"""
定制化原子打印机 WAP-1 · Build 参数化模型 (printer_build.py)
============================================================
定位：面向量子/电/磁/光/热/波/标量 7 域底层芯片需求的定制化原子打印机，
      机器本体 + 全系统软件 + 操作体系三线自研的 Build 推演内核。
纯标准库实现（Python 3.8+）。

输出：
  outputs/printer_build_report.md   ← Build 推演报告（模块/BOM/域矩阵/软件栈/里程碑）
  outputs/printer_build.json        ← 结构化数据（模块/软件栈/里程碑）

数据锚定：09 章 PRS · 10 章 BOM · 11 章 WAP-OS · 12 章操作体系（本文档族内部闭环）。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List

OUT_DIR = Path(__file__).resolve().parent.parent / "outputs"

SELF = "自研"
COTS = "外购"
HYB = "自研控制+外购核心件"


# ---------------------------------------------------------------------------
# 1. 机台模块注册表（10 章）
# ---------------------------------------------------------------------------

@dataclass
class Module:
    id: str
    name: str
    domain: str                # 服务域
    func: str
    decision: str              # 自研/外购
    cost_low: int              # USD
    cost_high: int
    key_spec: str
    trl: float                 # 自研起点 TRL


MODULES: List[Module] = [
    Module("M-01", "CH-Q 量子势垒腔", "量子", "ALD+2D外延+ALE（UHV 1e-8）", SELF, 60000, 100000,
           "覆盖>99.5%；界面杂质<1e13/cm²", 4.0),
    Module("M-02", "CH-M 磁器件腔", "磁", "MTJ溅射+原位磁场退火+IBE/ALE柱成形", SELF, 70000, 130000,
           "MTJ 70nm±5%/30nm±3%；TMR≥200%；磁场±3%", 5.0),
    Module("M-03", "CH-O 光子器件腔", "光/波", "Ge外延+波导低损刻蚀+光栅", HYB, 50000, 90000,
           "波导侧壁RMS<2nm；损耗<1dB/cm；3波长响应", 4.5),
    Module("M-04", "CH-T 热器件腔", "热", "微流道DRIE+密封层", HYB, 35000, 60000,
           "深宽比>10:1；深度50-200μm", 5.5),
    Module("M-05", "CH-E 电逻辑腔", "电/标量/电磁", "高k ALD+ICP-RIE+Cu ECD", HYB, 60000, 100000,
           "CD 25nm；EOT 0.8-1.0nm±1%", 6.0),
    Module("M-06", "CH-L 光刻模块", "全域图形化", "193i定制stepper", HYB, 80000, 150000,
           "CD≈25nm；overlay 3σ≤6nm", 5.0),
    Module("M-07", "CH-B 电子束直写", "全域", "冷场发射电子光学柱（自研）", SELF, 60000, 120000,
           "CD 10-30nm；PEC 邻近效应校正", 3.5),
    Module("M-08", "CH-MET 量测模块", "全域", "CD-SEM/OCD/AFM/MOKE 自研集成", HYB, 30000, 60000,
           "CD 3σ≤±0.5nm；OCD模型误差<1%", 5.0),
    Module("M-09", "CH-TH 热处理腔", "磁/量子", "RTP+钉扎退火（含磁场）", SELF, 20000, 50000,
           "350-400°C±2°C；1-2kOe±3%", 6.0),
    Module("M-10", "CH-GAS 气柜", "全域", "MFC气路+前驱体输送+废气处理", HYB, 20000, 40000,
           "流量±1%；泄漏检测联动", 7.0),
    Module("M-11", "真空/传输系统", "全域", "腔体+中央机械手+泵组", HYB, 60000, 120000,
           "漏率<1e-9 Torr·L/s；传输≤90s", 6.0),
    Module("M-12", "平台电子学", "全域", "控制板卡/电源/互锁（FPGA/MCU）", SELF, 15000, 30000,
           "250μs实时环；互锁100%有效", 6.0),
]


# ---------------------------------------------------------------------------
# 2. 域 × 模块矩阵（09 章）
# ---------------------------------------------------------------------------

DOMAINS = ["量子Q", "电E", "磁M", "光P", "热Th", "电磁EM", "波W", "标量S"]

DOMAIN_MATRIX: Dict[str, List[str]] = {
    "量子Q": ["M-01", "M-09"],
    "电E": ["M-05", "M-06", "M-07", "M-08"],
    "磁M": ["M-02", "M-08", "M-09"],
    "光P": ["M-03", "M-06", "M-07", "M-08"],
    "热Th": ["M-04", "M-08"],
    "电磁EM": ["M-03", "M-05"],
    "波W": ["M-03", "M-06"],
    "标量S": ["M-05", "M-06"],
}

# ---------------------------------------------------------------------------
# 3. 软件栈注册表（11 章）
# ---------------------------------------------------------------------------

@dataclass
class SWModule:
    id: str
    layer: str
    name: str
    func: str
    effort_pm: int            # 人月
    trl: float


SW_STACK: List[SWModule] = [
    SWModule("S-01", "L1", "设备驱动层", "泵/阀/MFC/射频/电机/磁场/量测驱动", 6, 6.0),
    SWModule("S-02", "L2", "WAP-Kernel 实时内核", "FPGA 250μs 实时环 + 软PLC + 互锁", 10, 5.0),
    SWModule("S-03", "L3", "WRL 配方引擎", "配方语言解释器+窗口检查+数字孪生预演", 12, 4.5),
    SWModule("S-04", "L4", "量测融合与 R2R", "统一schema采集+R2R引擎+OCD模型库", 9, 4.5),
    SWModule("S-05", "L5", "SPC/质量层", "控制图+Cpk+缺陷台账+良率学习", 8, 5.0),
    SWModule("S-06", "L6", "MES-lite", "批次/WIP/谱系/排程/工单", 12, 4.0),
    SWModule("S-07", "L7", "HMI/门户", "Web仪表盘+告警+移动端", 6, 6.0),
    SWModule("S-08", "横切", "数字孪生", "虚拟腔体模型+配方预演+故障注入", 12, 3.5),
]


# ---------------------------------------------------------------------------
# 4. Build 阶段（10 章）与里程碑
# ---------------------------------------------------------------------------

BUILD_PHASES = [
    {"phase": "B0", "name": "概念/PRS 冻结", "months": 3, "milestone": "PRS v1.0 签署", "output": "PRS+数字孪生骨架"},
    {"phase": "B1", "name": "模块制造", "months": 8, "milestone": "12 模块齐套", "output": "自研件+外购件"},
    {"phase": "B2", "name": "整机集成", "months": 4, "milestone": "首真空1e-6；首片传输", "output": "WAP-OS 部署"},
    {"phase": "B3", "name": "首片出片", "months": 5, "milestone": "首片7域结构共存", "output": "CH-E→M/O/T/Q 顺序跑通"},
    {"phase": "B4", "name": "认证", "months": 4, "milestone": "IQ/OQ/PQ 通过", "output": "关键APU验收+foundry交叉验证"},
]

SOFTWARE_MILESTONES = [
    {"ms": "S0", "name": "WRL+解释器+数字孪生骨架", "months": 3},
    {"ms": "S1", "name": "WAP-Kernel v1+驱动层", "months": 4},
    {"ms": "S2", "name": "量测融合+R2R+SPC v1", "months": 3},
    {"ms": "S3", "name": "MES-lite+HMI+安全", "months": 3},
    {"ms": "S4", "name": "B3 联调首跑", "months": 2},
]


# ---------------------------------------------------------------------------
# 5. 推演
# ---------------------------------------------------------------------------

def self_dev_ratio() -> float:
    """按模块数量的自研占比（SELF 全自研，HYB 计 60%，COTS 计 0%）。"""
    w = {"自研": 1.0, "自研控制+外购核心件": 0.6, "外购": 0.0}
    return sum(w[m.decision] for m in MODULES) / len(MODULES)


def cost_range() -> tuple:
    lo = sum(m.cost_low for m in MODULES)
    hi = sum(m.cost_high for m in MODULES)
    return lo, hi


def build_report() -> str:
    L: List[str] = []
    L.append("# 定制化原子打印机 WAP-1 · Build 推演报告")
    L.append("")
    L.append("> 由 `scripts/printer_build.py` 自动生成 · 锚定 09 PRS / 10 BOM / 11 WAP-OS / 12 操作体系 · 自研估算非签核")
    L.append("")
    L.append("## 1. 机台模块（12 模块，7 域服务）")
    L.append("")
    L.append("| ID | 模块 | 服务域 | 自研决策 | 成本 (kUSD) | 关键规格 | TRL |")
    L.append("|---|---|---|---|---|---|---|")
    for m in MODULES:
        L.append(f"| {m.id} | {m.name} | {m.domain} | {m.decision} | {m.cost_low//1000}-{m.cost_high//1000} | "
                 f"{m.key_spec} | {m.trl} |")
    lo, hi = cost_range()
    L.append("")
    L.append(f"**整机成本估计：${lo/1e6:.2f}–{hi/1e6:.2f}M** · 自研占比（按模块加权）≈ {self_dev_ratio():.0%}")
    L.append("")
    L.append("## 2. 域 × 模块矩阵")
    L.append("")
    L.append("| 域 | 服务模块 | 关键 PRS |")
    L.append("|---|---|---|")
    prs = {
        "量子Q": "PRS-03/09 势垒原子级", "电E": "PRS-01/07 CD与套刻",
        "磁M": "PRS-02/04 MTJ与磁场", "光P": "PRS-05 波导损耗",
        "热Th": "PRS-06 深宽比", "电磁EM": "PRS-07/08",
        "波W": "PRS-05 耦合器", "标量S": "PRS-07",
    }
    for d in DOMAINS:
        mods = ", ".join(DOMAIN_MATRIX[d])
        L.append(f"| {d} | {mods} | {prs[d]} |")
    L.append("")
    L.append("## 3. WAP-OS 软件栈（全自研，11 章）")
    L.append("")
    L.append("| ID | 层 | 模块 | 功能 | 人月 | TRL |")
    L.append("|---|---|---|---|---|---|")
    for s in SW_STACK:
        L.append(f"| {s.id} | {s.layer} | {s.name} | {s.func} | {s.effort_pm} | {s.trl} |")
    total_pm = sum(s.effort_pm for s in SW_STACK)
    L.append("")
    L.append(f"**软件栈总工作量 ≈ {total_pm} 人月**（≈{total_pm/8:.1f} 人年，按 8 人团队）")
    L.append("")
    L.append("## 4. Build 阶段（硬件）与软件里程碑")
    L.append("")
    L.append("| 阶段 | 内容 | 时长 | 里程碑 |")
    L.append("|---|---|---|---|")
    hw_total = 0
    for p in BUILD_PHASES:
        hw_total += p["months"]
        L.append(f"| {p['phase']} | {p['name']} | {p['months']} 月 | {p['milestone']} |")
    L.append("")
    L.append(f"**硬件 Build 总周期 ≈ {hw_total} 个月**")
    L.append("")
    L.append("| 软件里程碑 | 内容 | 时长 |")
    L.append("|---|---|---|")
    sw_total = 0
    for s in SOFTWARE_MILESTONES:
        sw_total += s["months"]
        L.append(f"| {s['ms']} | {s['name']} | {s['months']} 月 |")
    L.append("")
    L.append(f"**软件里程碑总周期 ≈ {sw_total} 个月（与硬件 B 阶段并行）**")
    L.append("")
    L.append("## 5. 结论")
    L.append("")
    L.append("1. WAP-1 以 12 个模块覆盖 7 域全部底层器件制造需求，核心精度模块（CH-Q/CH-M/CH-B/平台电子学）全自研。")
    L.append(f"2. 自研占比 ≈ {self_dev_ratio():.0%}（按模块加权；按价值/复杂度估算 ≈ 65%，见 10 章），"
             f"软件栈 {len(SW_STACK)} 模块全自研，总工作量 ≈ {sum(s.effort_pm for s in SW_STACK)} 人月。")
    L.append("3. 硬件 Build 18–24 个月 + 软件并行 15 个月 → 首片出片（B3）≈ 20 个月，整机认证（B4）≈ 24 个月。")
    L.append("4. 定位为研究级 pilot line：自研工艺验证 + 量子/磁/光/热域定制制造，300mm 量产仍走 foundry（诚实标注）。")
    return "\n".join(L) + "\n"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "printer_build_report.md").write_text(build_report(), encoding="utf-8")

    data = {
        "generated_by": "atomic_printer_chain/scripts/printer_build.py",
        "disclaimer": "自研估算，非签核；pilot line 定位",
        "modules": [asdict(m) for m in MODULES],
        "domain_matrix": DOMAIN_MATRIX,
        "sw_stack": [asdict(s) for s in SW_STACK],
        "build_phases": BUILD_PHASES,
        "software_milestones": SOFTWARE_MILESTONES,
        "cost_usd": list(cost_range()),
        "self_dev_ratio": self_dev_ratio(),
    }
    (OUT_DIR / "printer_build.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    lo, hi = cost_range()
    print(f"[printer_build] 报告 → {OUT_DIR / 'printer_build_report.md'}")
    print(f"[printer_build] 数据 → {OUT_DIR / 'printer_build.json'}")
    print(f"[printer_build] 自检：模块={len(MODULES)} 软件模块={len(SW_STACK)} 成本=${lo/1e6:.2f}-{hi/1e6:.2f}M 自研占比={self_dev_ratio():.0%}")
    assert len(MODULES) == 12 and len(SW_STACK) == 8, "模块数量异常"
    assert self_dev_ratio() > 0.5, "自研占比过低"
    assert 0.5e6 <= lo and hi <= 1.1e6, "整机成本区间异常"
    assert sum(p["months"] for p in BUILD_PHASES) == 24, "硬件 Build 总周期异常"
    assert sum(s["months"] for s in SOFTWARE_MILESTONES) == 15, "软件里程碑总周期异常"


if __name__ == "__main__":
    main()
