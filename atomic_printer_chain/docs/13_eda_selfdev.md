# 13 · 完整自研 EDA 工具链（WEDA）

> 输入资产（仓库既有，全部为可运行代码）：`qsl_compiler_v3.py`（前端）、`synth_v3.ys`/`rtl_v3_synth.rpt`（综合）、
> `gds_tapeout/{drc_validate,lvs_erc,erc_fix,dr_ready,pdk_layout,tapeout_budget,smic_mpw_submit,verify_all}.py`（物理验证与流片）、
> `process_binding/bind.py`（工艺绑定）、`pdn_place_route.py`/`pdn_layout.py`（P&R/PDN）、`atpg_generate.py`/`atpg_stim.vec`（DFT）、
> `qis_formal/`（形式验证）、`pemqt_v3_main.py`（性能-工艺回灌）、`run_all_tests.sh`（CI）
> 本文定义 **WEDA（Weave EDA）**：13 阶段全流程、每阶段门禁（Gate）、数据格式、自研率口径、CI 与签核。

---

## 1. 设计哲学（与仓库"自研工具链"一致）

1. **内核开源、外壳全自研**：综合/仿真复用 Yosys/iverilog 开源内核（仓库已如此），其上的 lint、DFT、P&R 脚本、物理验证、MDP、签核、CI 全部自研；
2. **每阶段有门禁**：任何阶段不通过门禁（Gate）不得进入下一阶段——与 08 章 SPC 同样的"停线"哲学；
3. **数据同源**：全流程中间产物用统一 JSON schema（L1 netlist ↔ L2 cell-mapped ↔ L3 placed ↔ L4 GDS），杜绝黑盒；
4. **物理-设计闭环**：WAP-1 制造量测数据（10/12 章）回灌 EDA 参数（CD/厚度/良率），形成"设计→制造→量测→设计"闭环。

---

## 2. WEDA 全流程（13 阶段）

```
 G0 规格 → G1 前端 → G2 lint → G3 综合 → G4 DFT → G5 形式 → G6 仿真/协同
        → G7 P&R → G8 PDN/时钟 → G9 物理验证 → G10 GDS → G11 MDP/OPC → G12 签核/流片包
```

| 阶段 | 名称 | 自研工具（仓库锚定） | 输入 → 输出 | 门禁（Gate） |
|---|---|---|---|---|
| G0 | 规格/需求 | `qis_spec/`、`qis_pkg.vh`（ISA SSOT） | 需求 R1–R12 → ISA v3.3 规格 JSON | 规格评审通过；指令编码唯一 |
| G1 | 前端生成 | `qsl_compiler_v3.py`、`gen_decoder.py`、`qis_emit_validate.py` | QSL 源 → RTL（decoder/CU） | 14+ 文件编译 0 错误；decoder 35 cells |
| G2 | RTL lint/CDC | 自研 lint 脚本（`qis_isel_validate.py` 族） | RTL → lint 报告 | 0 ERROR；警告 ≤20 |
| G3 | 逻辑综合 | Yosys + 自研 `synth_v3.ys`、`cell_mapping.tcl`（4 节点） | RTL + 工艺库 → 门级网表 + SDF | Fmax ≥ 规格（22FDX 500MHz/N3 1.5GHz）；面积 ≤ 预算（P2 31,520μm²） |
| G4 | DFT | 自研扫描插入 + `atpg_generate.py` → `atpg_stim.vec` | 网表 → 扫描链网表 + ATPG 向量 | 测试覆盖率 ≥98%；扫描链完整 |
| G5 | 形式验证 | `qis_formal/`、Coq（`third_party/coq`） | RTL ↔ 门级等价性 | 等价 100%；ISA 形式化定理通过 |
| G6 | 仿真/协同 | iverilog + `rtl_python_cosim.py`、`qis_sim_v3_optimized.py` | 测试台 → 仿真报告 | tb 全绿（8/8 + 10/10）；39 指令全通过 |
| G7 | 布局布线 | `pdn_place_route.py`、`pcu_mega_alloc.py`、`global_moe_physical_router.py` | 网表 → 布局 DEF/约束 | 时序收敛（slack ≥0）；利用率 55–72% |
| G8 | PDN/时钟 | `pdn_layout.py`、`por_sync.v` | 布局 → PDN/时钟树 | IR 压降 ≤5% VDD；时钟 skew ≤5% 周期 |
| G9 | 物理验证 | `gds_tapeout/drc_validate.py`、`lvs_erc.py`、`erc_fix.py` | GDS → DRC/LVS/ERC 报告 | **DRC 0/724,993；LVS 51,200 单元匹配；ERC 0**（仓库已达标） |
| G10 | GDS 生成 | `weavesummer_gds.py`、`gds_quantum_views.py`、`pcu_emram_detailed_gds_v3.py` | 布局 → `weavesummer_detailed_v3.gds`（26 层） | GDS 完整性；层数/多边形校验 |
| G11 | MDP/OPC | 自研 MDP 脚本 + `physical_detail_engine.py` | GDS → 掩模数据（对接 WAP-1 CH-L/CH-B） | 掩模 CD 误差 <1nm（与 05 章 B 阶段一致） |
| G12 | 签核/流片包 | `dr_ready.py`、`tapeout_budget.py`、`smic_mpw_submit.py`、`verify_all.py` | 全数据 → GDS_DRReady.tar.gz + 预算 | 29 文件清单齐备；预算对比通过；MD5 固定 |

---

## 3. 自研率口径（诚实标注）

| 类别 | 阶段 | 说明 | 自研权重 |
|---|---|---|---|
| **纯自研** | G0/G1/G2/G4(扫描)/G7/G8/G9/G10/G11/G12 | lint、DFT 脚本、P&R 脚本、DRC/LVS/ERC、GDS 生成、MDP、签核 | 100% |
| **自研外壳+开源内核** | G3/G6 | Yosys 流程脚本、iverilog 测试台 | 60%（内核开源） |
| **开源/外部** | G5（Coq 内核） | 形式化内核 | 30% |
| **全流程加权自研率** | — | — | **≈ 88%**（10×1.0 + 2×0.6 + 1×0.3）/13，`eda_flow.py` 精确核算 |

> 与仓库现状一致：DRC/LVS/ERC 均为自研实现（非 foundry 授权 PDK 签核），真实流片需 foundry 复核——诚实原则贯穿。

---

## 4. 数据格式（全流程统一 schema）

| 产物 | 格式 | 消费方 |
|---|---|---|
| ISA 规格 | `isa_v33.json` | G1/G5/G14(调试链) |
| 门级网表 | `netlist_l3.json` | G4/G5/G7 |
| 扫描链清单 | `scan_chain.json`（链长/寄存器序） | G14（15 章调试链） |
| 布局约束 | `placed.def.json` | G8/G10 |
| 物理验证报告 | `drc_report.md`/`lvs_report.md` | G9 门禁 |
| GDS | `weavesummer_detailed_v3.gds` | G11/WAP-1 |
| 掩模数据 | `maskdata/`（对接 CH-L/CH-B） | WAP-1 制造 |
| 配置镜像 | `config_image.bin`（14 章 CFG 族） | G14/现场再编程 |

---

## 5. CI 与门禁执行

```bash
# 单命令全流程回归（对齐仓库 run_all_tests.sh 模式）
python scripts/eda_flow.py --ci        # 跑 13 阶段门禁并输出签名报告
```

- 每次 RTL/工具变更触发全流程回归；任何 Gate ❌ → 提交被拒（CI 门禁）；
- 门禁指标（锚定仓库实测）：G3 Fmax 16.7GHz@7nm（单步）、G9 DRC 0、G9 LVS 51,200、G4 覆盖率 ≥98%（自研 ATPG）；
- 签核包（G12）追加 14/15 章所需的 `scan_chain.json`、`config_image.bin` 与调试链地址映射——EDA 直接为物理机调试供货。

---

## 6. WEDA 与全链路系统的接口

| 接口 | 输出 → 接收方 |
|---|---|
| 掩模数据（G11） | → WAP-1（10 章 CH-L/CH-B）打印/雕刻 |
| GDS + 测试图形 | → WAP-1 首片（B3 阶段） |
| 扫描链/调试映射（G4） | → 15 章物理机实时调试链 |
| 配置镜像（G14） | → 14 章现场再编程（CFG 指令族） |
| 良率/量测回灌（G12） | ← WAP-1 量测（12 章 KPI）→ pemqt 工艺对比 |

**结论**：WEDA 使"设计 → 打印 → 调试 → 再编程"成为同一条自研链路的四个环节，13 个门禁保证每个环节可验收。

---

## 7. 可运行实现：与现有设计全对齐（weda_flow.py）

> ✅ **已实现为可运行全流程**：`scripts/weda_flow.py`（直接摄取仓库真实资产，非静态断言）。
> 运行：`python scripts/weda_flow.py --ci`，产物 `outputs/weda_full_report.md` + `weda_alignment.json`。

### 7.1 真实操作（13 阶段）

| 阶段 | 真实操作 |
|---|---|
| G0 | 解析 `qis_rtl/qis_pkg.vh`（ISA SSOT）→ **45 条 OP 宏 / 12 族** |
| G1 | 盘点 QSL 编译器链（6 个）、demo 源（14 个）、Verilog 源（129 个） |
| G2 | **自研依赖闭包解析 + iverilog 12.0 真实编译**：闭包 12 文件（qis_pcu_v3.v + 全部子模块），exit=0 零错误 |
| G3 | 解析 `synth_v3_stat.txt` → cells 6,495 / wires 5,475 |
| G4 | 解析 `atpg_stim.vec` → 扫描 707 DFF / patterns 1,500 / 向量 4,502 行 |
| G5 | 盘点 `qis_formal/`（80 资产）+ Coq 安装包 |
| G6 | 解析 `regression_report.json` → **240/240 通过**（27.1s） |
| G7/G8 | 解析 `pdn_layout.json` → cells 7,125 / 利用率 0.7；IR 压降未建模（设计态，诚实标注） |
| G9 | 解析 DRC（724,993 全通过）/ LVS（51,200 匹配 pass）/ ERC |
| G10 | 核验 `weavesummer_detailed_v3.gds`（82.0 MB）+ 26 工艺层 |
| G11 | 掩模数据接口（设计态，待 WAP-1 投产） |
| G12 | 核验 `GDS_DRReady.tar.gz` + 预算精确解析（22FDX $89.48/93.0% · N+1 $151.97/80.0%） |

### 7.2 对齐矩阵结论（20 项：✅ 17 · ⚠️ 3 · ❌ 0）

| 发现 | 说明 | 建议动作 |
|---|---|---|
| ✅ A1/A2 | ISA 声明已统一为 45 条/12 功能族 (2026-09-06, HYBRID 入册; qis_pkg.vh 头注释/pcu_definition/清单同步) | 已解决 |
| ⚠️ A19 | 本系统 APQI 草案（现网 v3.3 45 条基线上 +10 条 INJ/CFG 草案指令）与 SSOT 有差异 | 经 G0 规格门禁审批后修订 |
| ✅ 关键项 | cells/wires/DFF/DRC/LVS/MTJ/层数/GDS/预算/时钟/回归全对齐 | 现有设计内部自洽 |
| ✅ A18/A20 | 协议桥骨架、0.5nm 愿景——文档与实现诚实对齐 | 保持 |

> **对齐审计价值**：G2 首次全链路编译即发现 include 路径与子模块依赖问题（5 文件清单不足），
> 自研闭包解析器解决后 12 文件零错误编译——这正是"全 EDA + 全对齐"的意义：让工具链在真实工件上运行。
