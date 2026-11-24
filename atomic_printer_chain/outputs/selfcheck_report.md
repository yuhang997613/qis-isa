# 原子级打印机全链路系统 · 全套自检报告

> 由 `scripts/selfcheck.py` 自动生成 · 7 模型回归 + 输出核验 + 跨模型一致性 + 文档事实核验 · 40 项

| ID | 检查项 | 状态 | 明细 |
|---|---|---|---|
| A-01 | 模型回归 chain_model.py | ✅ | exit=0 · [chain_model] 自检通过：22FDX D₀≈0.0230/mm²，APU=27，节点=6，MTJ 70/30nm |
| A-02 | 模型回归 printer_build.py | ✅ | exit=0 · [printer_build] 自检：模块=12 软件模块=8 成本=$0.56-1.05M 自研占比=77% |
| A-03 | 模型回归 run_wrl.py | ✅ | exit=0 · [run_wrl] 通过 5/5，退出码=0 |
| A-04 | 模型回归 bom_detail.py | ✅ | exit=0 · [bom_detail] 自检通过：12/12 模块落窗，整机 $0.862M |
| A-05 | 模型回归 eda_flow.py | ✅ | exit=0 · [eda_flow] 自检：门禁 13/13 通过 · 自研率 ≈ 88% |
| A-06 | 模型回归 apqi_spec.py | ✅ | exit=0 · [apqi_spec] 自检通过：10/10 指令解码对拍 · 链加载移位一致 · 双库激活成功 · CRC 校验通过 · 规格 5 项断言通过 |
| A-07 | 模型回归 weda_flow.py | ✅ | exit=0 · [weda_flow] 自检通过：阶段 11/13 ✅ · 对齐矩阵 20 项完整 |
| A-08 | 模型回归 printer_eda.py | ✅ | exit=0 · [printer_eda] 自检：5 域 × 5 阶段 · 已就绪 8/25 · 加权自研率 ≈ 75% |
| A-09 | 模型回归 apqi_eda_integration.py | ✅ | exit=0 · [apqi_eda] 自检通过：15 接入点 · cells 7995≤8500 · 扫描 850≤1024 · A21-A23 一致 |
| B-10 | 输出 chain_model_report.md | ✅ | 3761 B（要求 ≥2000） |
| B-11 | 输出 chain_recipe.json | ✅ | 12645 B（要求 ≥5000） |
| B-12 | 输出 printer_build_report.md | ✅ | 4544 B（要求 ≥2000） |
| B-13 | 输出 printer_build.json | ✅ | 7625 B（要求 ≥2000） |
| B-14 | 输出 wrl_preview_report.md | ✅ | 2608 B（要求 ≥1000） |
| B-15 | 输出 bom_detail.md | ✅ | 11967 B（要求 ≥4000） |
| B-16 | 输出 bom_detail.json | ✅ | 23657 B（要求 ≥5000） |
| B-17 | 输出 eda_flow_report.md | ✅ | 2303 B（要求 ≥1000） |
| B-18 | 输出 eda_flow.json | ✅ | 4614 B（要求 ≥2000） |
| B-19 | 输出 apqi_spec_report.md | ✅ | 3318 B（要求 ≥1500） |
| B-20 | 输出 apqi_spec.json | ✅ | 2861 B（要求 ≥1500） |
| B-21 | 输出 config_image.bin | ✅ | 262192 B（要求 ≥262192） |
| B-22 | 输出 weda_full_report.md | ✅ | 4365 B（要求 ≥3000） |
| B-23 | 输出 weda_alignment.json | ✅ | 9084 B（要求 ≥5000） |
| B-24 | 输出 printer_eda_report.md | ✅ | 3365 B（要求 ≥1500） |
| B-25 | 输出 printer_eda.json | ✅ | 6033 B（要求 ≥2000） |
| B-26 | 输出 apqi_eda_report.md | ✅ | 2834 B（要求 ≥2000） |
| B-27 | 输出 apqi_eda.json | ✅ | 2556 B（要求 ≥1500） |
| C-01 | APU 27 项（chain_model） | ✅ | apus=27 |
| C-02 | 节点 6 个（chain_model） | ✅ | nodes=6 |
| C-03 | MTJ CD 70/30nm 锚定 | ✅ | 22FDX=70.0 N4=30.0 |
| C-04 | 22FDX D₀≈0.0230/mm² 反演 | ✅ | D₀=0.02302369696536655 |
| C-05 | 模块 12 = printer_build = bom_detail | ✅ | printer_build=12 bom_detail=12 |
| C-06 | BOM 整机 $0.862M ∈ 模块成本区间 | ✅ | total=862.4k 区间=[560.00k,1050.00k] |
| C-07 | EDA 自研率 ≈88% 且 13 门禁 | ✅ | self_dev=0.8846 gates=13 |
| C-08 | APQI 规格：10 指令 / 12 寄存器 / 配置链 2,097,152 bit | ✅ | insn=10 regs=12 chainB=2097152 |
| C-09 | config_image.bin CRC 与规格一致 | ✅ | 实算=2144DF1C 记录=2144DF1C |
| C-10 | WEDA 对齐矩阵 20 项 · ❌=0 · A3(cells)=6495 | ✅ | 20 项中 ✅17 ⚠️3 ❌0 A3=6495 |
| C-11 | WAP-EDA：5 域×5 阶段 · 自研率 ≈75% | ✅ | domains=5 self_dev=0.7539 |
| C-12 | APQI-EDA：15 接入点 · 预算落窗（cells 7,995） | ✅ | points=15 cells=7995 scan=850 |
| D-01 | 文档事实核验 16/16 | ✅ | 全部可检索 |

**总计：✅ 40 · ⚠️ 0 · ❌ 0**

## 结论

全套自检通过：7 个模型全部回归成功，跨模型关键事实（APU/模块/成本/自研率/MTJ/链规格/对齐矩阵）完全一致，产物齐备，文档事实可检索。

> 诚实标注：自检覆盖系统内部一致性与仓库真实工件对齐；真实制造/流片仍需 foundry PDK 签核（07 章 R11）。
