# 17 · 片上原子打印 + 量子注入（APQI）在当前 EDA 中的集成

> 输入资产：14 章 APQI 微架构（QIP 注入端口/PTBA/INJ·CFG 指令族/12 寄存器）、15 章三级调试链、
> 13 章 WEDA 13 阶段（G0–G12）、`weda_flow.py`（20 项对齐矩阵）、`apqi_spec.py`（指令解码/链规格仿真）
> 本文定义 APQI 在**当前芯片 EDA 流程**中的逐阶段集成点（G0–G14）、物理实现影响（面积/扫描链/层数）、
> 以及扩展对齐矩阵 A21–A24 的校验方法。

---

## 1. 集成总览（APQI 进入 WEDA 的 15 个接入点）

```
WEDA 阶段        APQI 集成点                                    状态
────────────────────────────────────────────────────────────────────────
G0  规格  ──── ISA v3.3：INJ/CFG 10 条入 qis_pkg.vh（A19 待审批）   ⚠️ 草案
G1  前端  ──── 新模块 apqi_unit.v 实例化于 pcu_domain_wrapper.v    设计态
G2  lint  ──── 依赖闭包自动纳入 apqi_unit.v（weda_flow 已验证）     ✅ 机制就绪
G3  综合  ──── PCU 6,495 cells + APQI ≈1,500 cells（+23%）；面积 +1,500μm²
G4  DFT   ──── 扫描链 707 → ≈850 DFF/PCU（APQI 12 寄存器部分扫描）；ATPG 增加注入端口测试
G5  形式  ──── INJ/CFG 解码等价性（apqi_spec 对拍为前置证据）        ✅ 工具就绪
G6  仿真  ──── 注入指令测试向量（INJQ 保真度/QIP 响应）
G7  P&R   ──── 注入网络布线（挂 cru_noc_3d_soc_top）；APQI 区块摆放
G8  PDN   ──── PTBA 编程电源域（STT 电流路径 IR 预算）
G9  物理  ──── PTBA 可编程势垒器件规则纳入自研 DRC
G10 GDS   ──── 26 层 + PTBA 结构层 → 27 层（估算，待实现）
G11 MDP   ──── PTBA 掩模数据 → WAP-1 CH-M/CH-Q 打印（I-1 接口）
G12 签核  ──── config_image.bin 纳入流片包（15 章现场再编程载荷）
G13 调试  ──── APQI_DBG 寄存器并入链 C（追踪/断点，15 章）
G14 再编程 ──── 配置镜像双库激活/回滚（apqi_spec 仿真已验证）        ✅ 仿真通过
```

---

## 2. 物理实现影响预算（锚定仓库数据）

| 参数 | 现值（仓库锚定） | APQI 集成后 | 预算门禁 |
|---|---|---|---|
| PCU cells | 6,495（synth_v3_stat） | ≈7,995（+1,500） | ≤8,500（+31%） |
| PCU 面积 | 31,520μm²（P2，22FDX） | ≈33,020μm²（+1,500） | 面积占比 ≤8% |
| 扫描 DFF | 707（atpg_stim.vec） | ≈850（+143） | ≤1,024 |
| 指令数 | 45 宏（v3.2 口径） | 55（45+10） | G0 门禁审批 |
| 工艺层 | 26（FULL_CHIP_LAYOUT_SUMMARY） | 27（+PTBA 结构层） | G10 核验 |
| 域调度 | 7 域（pcu_scheduler.v） | 8 域（+INJECT） | G3 综合验证 |
| 配置链 | 2,097,152 bit/256 PCU（15 章） | 不变 | apqi_spec 断言 |

> 诚实标注：APQI cells/面积/DFF 为**设计态估算**（14 章 §6 apqi_unit.v 规格），
> 需经 G2 真实编译 + G3 综合实测后更新——这正是 EDA 集成的意义：估算→实测闭环。

---

## 3. 扩展对齐矩阵 A21–A24（本系统内部一致性校验）

| ID | 声称（14/15 章） | 实测（apqi_spec.py 产物） | 状态 |
|---|---|---|---|
| A21 | APQI 寄存器 12 个（14 章 §6） | apqi_spec.json reg_map = 12 | ✅ 一致 |
| A22 | INJ/CFG 10 条指令（14 章 §5） | apqi_spec.json insn_table = 10 | ✅ 一致 |
| A23 | 配置链 2,097,152 bit（15 章 §1） | apqi_spec.json chainB_cfg.bits | ✅ 一致 |
| A24 | v3.3 49 条/13 族 与现网 45 宏 | 45+10=55（含 HYBRID 口径） | ⚠️ 口径差异（同 A19） |

> 校验方法：`apqi_eda_integration.py` 读取 `outputs/apqi_spec.json` 与 `outputs/weda_alignment.json` 交叉比对（可运行）。

---

## 4. 与打印机 EDA（16 章）的集成数据流

```
WEDA G11 掩模数据 ──I-1──► WAP-EDA O 域 ──► CH-L/CH-B 打印 PTBA 结构层
WEDA G4 扫描链/测试 ──I-2─► WAP-EDA E 域 ──► 首片 bring-up（15 章）
WAP-EDA P 域量测 ──I-3──► WEDA G3/G9 回灌（校准表）
WEDA G12 config_image.bin ──I-4─► WAP-EDA C 域 ──► 现场再编程（15 章双库激活）
```

**闭环语义**：芯片 EDA 设计的 APQI 结构（PTBA/注入端口），由打印机 EDA 驱动的 WAP-1 打印出来；
打印后的量测数据回灌芯片 EDA 修正预算；芯片上的 APQI 通过现场再编程链持续校准。
**"设计-制造-调试-再编程"四条 EDA 链合拢为一条**。

---

## 5. 结论

1. APQI 集成是"在现有 WEDA 上增加 15 个接入点"而非另起炉灶——G2 闭包编译机制已就绪，G5/G14 工具已验证。
2. 物理影响预算（cells +23%、面积 +5%、扫描链 +143 DFF、层 26→27）全部设门禁，估算→实测闭环。
3. 扩展对齐 A21–A23 与现有 A1–A20 同一机制（weda_flow 对齐矩阵），A24 与 A19 同源（ISA 口径待 SSOT 修订）。
4. 与 WAP-EDA（16 章）的 I-1～I-4 接口使芯片 EDA、打印机 EDA、APQI 微架构、现场再编程形成完整闭环。
