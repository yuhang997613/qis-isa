# 原子级打印机全链路系统（Atomic Printer Full-Chain System）

> **定位**：Weave Summer 全局需求 → 工艺实现 的原子级"打印 + 雕刻"精细化全链路系统设计。
> **目标**：① 完整满足当前全局需求的设计要求（可制造性、可追溯性、可验收性）；
> ② 以原子级打印（增材）/雕刻（减材）双子系统为核心手段，推进制程跨越
> （SMIC 22FDX → TSMC N5/N4 → N3 → 0.5nm 单原子层隧穿势垒路线）。
> **状态**：系统设计文档 + 可运行参数化模型（自研工具链，非 foundry 签核；与仓库既有声明的诚实原则一致）。

---

## 1. 系统一句话

把 Weave Summer 的芯片制造理解为"**一台原子级打印机**"：

- **打印（增材）**——原子层沉积 ALD、光刻曝光、电子束直写、纳米压印/喷墨、原子操纵：把材料"一层一层、一个原子一个原子"地印上去；
- **雕刻（减材）**——原子层刻蚀 ALE、等离子体刻蚀、离子束铣削、激光烧蚀：把不要的材料"一层一层、一个原子一个原子"地刻下来；
- **闭环**——量测（CD-SEM/OCD/AFM/TEM）实时回灌，SPC + 运行到运行（R2R）控制，使每一次打印/雕刻都落在工艺窗口内。

全链路 = 需求原子化 → 版图（GDS）→ 掩模 → 打印 → 雕刻 → 沉积 → 平坦化 → 量测 → 良率 → 封装 → 测试。

---

## 2. 为什么是"原子级打印机"（与制程跨越的关系）

| 传统制程瓶颈 | 原子级打印机对策 | 跨越收益 |
|---|---|---|
| 光刻分辨率墙 R = k₁λ/NA | 电子束直写绕开掩模/波长极限；EUV 低 k₁ | CD 从 70nm → 30nm → 10nm 以下 |
| 厚度控制只能到 nm 级 | ALD 自限性反应，单循环 0.05–0.3nm | 栅介质/势垒厚度精确到原子层 |
| 刻蚀损伤/过刻 | ALE 两步自限刻蚀，0.1–0.3nm/循环 | MTJ 30nm 柱无损成形 |
| 掩模制造成本随节点爆炸 | 直写打印 + 掩模复用策略 | 跨越节点时成本可控 |
| 单层密度墙 | 3D 集成 + 单原子层势垒（0.5nm） | 10⁷ 倍缩放路线可执行 |

---

## 3. 文档地图

| 文档 | 内容 | 输入资产（仓库既有） |
|---|---|---|
| [docs/01_global_requirements.md](docs/01_global_requirements.md) | 全局需求 → 工艺需求原子化映射，APU 原子工序单元库，需求-工序追溯矩阵 | README.md、ROADMAP.md、COMPLETE_UNIVERSE.md |
| [docs/02_printer_architecture.md](docs/02_printer_architecture.md) | 原子级打印机总体架构：双子系统 + 平台 + 闭环控制 + 数据链 | gds_tapeout/、process_binding/ |
| [docs/03_printing_subsystem.md](docs/03_printing_subsystem.md) | 打印子系统：ALD / 光刻 / 电子束直写 / 纳米压印喷墨 / 原子操纵 5 类打印头 | pdk/、docs/PHYSICAL_IMPLEMENTATION_DETAILS.md |
| [docs/04_engraving_subsystem.md](docs/04_engraving_subsystem.md) | 雕刻子系统：ALE / 等离子刻蚀 / 离子束铣削 / 激光烧蚀 + MTJ 三步雕刻 | gds_tapeout/dist/SMIC_22FDX_MPW_v1.0/ |
| [docs/05_full_chain_flow.md](docs/05_full_chain_flow.md) | 全链路工序流：GDS → 掩模 → FEOL → eMRAM → 势垒 → BEOL → 量测 → 良率 → 封装 → 测试 | weavesummer_detailed_v3.gds、drc_report.md、pdn_layout.md |
| [docs/06_leapfrog_roadmap.md](docs/06_leapfrog_roadmap.md) | 制程跨越路线图：22FDX → N5 → N4 → N3 → 0.5nm，里程碑与决策门 | PEMQT_V3_REPLAN.md、ULTIMATE_05NM.md |
| [docs/07_feasibility.md](docs/07_feasibility.md) | 可行性：设备 / 材料 / 化学 / TRL / 风险登记 / 良率成本模型 | tapeout_budget.md、PERF_REPORT.md |
| [docs/08_metrology_control.md](docs/08_metrology_control.md) | 精细化：量测体系 / SPC / DOE / 缺陷预算 / R2R 控制 | drc_report.md、lvs_erc.py |
| [docs/09_domain_requirements.md](docs/09_domain_requirements.md) | **7 域底层芯片需求（量子/电/磁/光/热/波/标量）→ 定制化打印机 PRS** | UNIFIED_5DOMAIN_UPGRADE.md、wrapper_7domain_report.md、synth_v3_report.md |
| [docs/10_printer_build.md](docs/10_printer_build.md) | **定制化原子打印机 WAP-1 全链路 Build：12 模块架构、自研/外购矩阵、BOM、B0–B4** | 09 PRS、gds_tapeout/dr_ready.py |
| [docs/10b_bom_detail.md](docs/10b_bom_detail.md) | **逐模块 BOM 采购/自制明细：12 模块 × 77 项部件清单、A/B/C 采购策略、供应商分布** | 10 章 BOM、bom_detail.py |
| [docs/11_control_system_selfdev.md](docs/11_control_system_selfdev.md) | **全系统软件栈自研 WAP-OS：实时内核 / WRL 配方语言 / R2R / SPC / MES / HMI / 数字孪生** | weave_os/、weave_db.py、weave_web.py、weave_security.py |
| [docs/12_operations.md](docs/12_operations.md) | **操作体系自研：7 域分层批流 / SOP / 校准 / IQ-OQ-PQ / 安全 / KPI / 培训** | 10/11 章接口 |
| [docs/13_eda_selfdev.md](docs/13_eda_selfdev.md) | **完整自研 EDA（WEDA）：13 阶段全流程、门禁、数据格式、自研率 ≈88%** | qsl_compiler_v3、synth_v3、gds_tapeout/*、atpg_generate、pdn_place_route |
| [docs/14_apqi_microarch.md](docs/14_apqi_microarch.md) | **原子打印+量子注入微架构（APQI）：QIP 注入端口、PTBA 势垒阵列、QIS v3.3 INJ/CFG 两族 10 指令** | qis_pkg.vh、cru_noc_3d_soc_top、qtm_*、pcu_domain_wrapper |
| [docs/15_debug_reprog_chain.md](docs/15_debug_reprog_chain.md) | **物理机实时调试+现场再编程逻辑链路：UART-JTAG 三级链、断点/追踪、eFPGA-lite 双库配置** | uart_qis_bridge、qis_gdb、atpg_stim.vec、weave_security |
| [docs/16_printer_eda.md](docs/16_printer_eda.md) | **原子打印机自身 EDA（WAP-EDA）：电子/机械/光学/控制/工艺五域 × 5 阶段门禁，与 WEDA 四接口（I-1~I-4）** | 10/10b/11/12 章 |
| [docs/17_apqi_eda_integration.md](docs/17_apqi_eda_integration.md) | **APQI 在当前 EDA 中的集成：WEDA 15 接入点（G0–G14）、物理影响预算、扩展对齐 A21–A24** | 13/14/15 章 + apqi_spec |
| [scripts/chain_model.py](scripts/chain_model.py) | 可运行的全链路参数化模型：CD 预算 / 良率 / 成本 / 路线图推演 | 全部上文数据 |
| [scripts/printer_build.py](scripts/printer_build.py) | **WAP-1 Build 参数化模型：模块 BOM / 域×模块矩阵 / 软件栈 / 里程碑推演** | 09–12 章数据 |
| [scripts/wrl_compiler.py](scripts/wrl_compiler.py) | **WRL 配方语言编译器原型：词法/语法/语义/数字孪生/发射（对齐 qsl_compiler 架构）** | 11 章 L3 规格 |
| [scripts/wrl_recipes/](scripts/wrl_recipes/) | **5 个 WRL 示例配方（MTJ 三步雕刻/MTJ 堆栈/势垒 ALD/光刻/ALE 精修）** | 01 章 APU 库 |
| [scripts/run_wrl.py](scripts/run_wrl.py) | **WRL 批量编译+蒙特卡洛预演运行器（退出码=失败数，可作 CI 门禁）** | wrl_compiler + 配方 |
| [scripts/bom_detail.py](scripts/bom_detail.py) | **逐模块 BOM 采购/自制模型：77 项部件、A/B/C 策略、与 printer_build 交叉校验** | 10 章 BOM |
| [scripts/eda_flow.py](scripts/eda_flow.py) | **WEDA 自研 EDA 门禁模型：13 阶段（G0–G12）、门禁判定、自研率核算、--ci 模式** | 13 章 + 仓库实测指标 |
| [scripts/apqi_spec.py](scripts/apqi_spec.py) | **APQI 规格模型：INJ/CFG 指令编解码对拍、寄存器映射、三级链预算、配置镜像生成与链加载/双库仿真** | 14/15 章 + config_image.bin |
| [scripts/weda_flow.py](scripts/weda_flow.py) | **完整全 EDA 可运行流程：13 阶段直接摄取仓库真实资产（含真实 iverilog 依赖闭包编译）+ 20 项对齐矩阵（17✅/3⚠️/0❌）** | 13 章 + 仓库全部工件 |
| [scripts/selfcheck.py](scripts/selfcheck.py) | **全套自检运行器：9 模型回归 + 输出核验 + 跨模型一致性 + 文档事实核验（38 项）** | 全部模型与文档 |
| [scripts/printer_eda.py](scripts/printer_eda.py) | **WAP-EDA 模型：5 域 × 5 阶段门禁、模块金额映射、自研率 ≈75%** | 16 章 + bom_detail |
| [scripts/apqi_eda_integration.py](scripts/apqi_eda_integration.py) | **APQI-EDA 集成模型：15 接入点、预算门禁（cells 7,995/扫描 850）、A21–A24 交叉核验** | 17 章 + apqi_spec/weda_alignment |

---

## 4. 快速使用

```bash
# 运行全链路参数化模型（纯标准库，无需安装依赖）
python atomic_printer_chain/scripts/chain_model.py

# 输出
# atomic_printer_chain/outputs/chain_model_report.md   ← 全链路推演报告
# atomic_printer_chain/outputs/chain_recipe.json       ← 原子工序单元配方表

# 运行定制化原子打印机 WAP-1 Build 模型（7 域定制机台）
python atomic_printer_chain/scripts/printer_build.py

# 输出
# atomic_printer_chain/outputs/printer_build_report.md ← WAP-1 Build 推演报告
# atomic_printer_chain/outputs/printer_build.json      ← 模块/软件栈/里程碑数据

# 编译 WRL 配方语言并数字孪生预演（5 个示例配方）
python atomic_printer_chain/scripts/run_wrl.py

# 输出
# atomic_printer_chain/outputs/wrl_compiled/*.json    ← 编译产物（上机 runcard）
# atomic_printer_chain/outputs/wrl_preview_report.md  ← 蒙特卡洛预演报告

# 生成逐模块 BOM 采购/自制明细（12 模块 × 77 项）
python atomic_printer_chain/scripts/bom_detail.py

# 输出
# atomic_printer_chain/outputs/bom_detail.md          ← 明细报告（含 A/B/C 采购策略）
# atomic_printer_chain/outputs/bom_detail.json        ← 结构化 BOM 数据

# 运行 WEDA 自研 EDA 门禁流水线（--ci 模式失败即退出码 1）
python atomic_printer_chain/scripts/eda_flow.py --ci

# 输出
# atomic_printer_chain/outputs/eda_flow_report.md     ← 13 阶段门禁报告
# atomic_printer_chain/outputs/eda_flow.json          ← 门禁结构化数据

# 运行 APQI 微架构规格模型（指令解码对拍 + 现场再编程仿真）
python atomic_printer_chain/scripts/apqi_spec.py

# 输出
# atomic_printer_chain/outputs/apqi_spec_report.md    ← 规格推演报告
# atomic_printer_chain/outputs/config_image.bin       ← 示例配置镜像（现场再编程载荷）
# atomic_printer_chain/outputs/apqi_spec.json         ← 结构化数据

# 运行完整全 EDA（真实摄取 + 与现有设计全对齐；--ci 失败即退出码 1）
python atomic_printer_chain/scripts/weda_flow.py --ci

# 输出
# atomic_printer_chain/outputs/weda_full_report.md    ← 13 阶段 + 20 项对齐矩阵报告
# atomic_printer_chain/outputs/weda_alignment.json    ← 对齐矩阵结构化数据

# 运行全套自检（7 模型回归 + 输出核验 + 跨模型一致性 + 文档事实核验；--ci 失败即退出码 1）
python atomic_printer_chain/scripts/selfcheck.py --ci

# 输出
# atomic_printer_chain/outputs/selfcheck_report.md    ← 全套自检报告（38 项）
# atomic_printer_chain/outputs/selfcheck.json         ← 结构化结果

# 运行 WAP-EDA（原子打印机自身 EDA：五域门禁）
python atomic_printer_chain/scripts/printer_eda.py

# 运行 APQI-EDA 集成（片上原子打印+量子注入 × WEDA 15 接入点）
python atomic_printer_chain/scripts/apqi_eda_integration.py
```

---

## 5. 核心设计原则（与仓库既有诚实原则一致）

1. **可追溯**：每个原子工序单元（APU）都挂接全局需求编号，需求 → 工艺 → 验收全链路可查（见 01）。
2. **可落地**：所有参数锚定仓库既有数据（4 节点绑定表、P2 单元面积、MTJ 70/30nm、DRC 0 违规、22FDX MPW 良率/成本），不虚构数字。
3. **诚实标注**：凡自研工具链估算或理论外推（尤其 0.5nm 单原子势垒），一律显式标注 TRL 与"待 foundry PDK 签核 / 待实验验证"。
4. **跨越导向**：每个阶段的打印/雕刻工具组合都指向下一节点的能力缺口，构成连续的"制程跨越引擎"。
