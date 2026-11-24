---
title: "QIS-1 指令集标准规范 v1.0"
subtitle: "Quantum-wavefield Instruction Set, Revision 1"
author: "WeaveSummer 联盟"
date: "2026-06-21"
lang: zh-CN
documentclass: report
papersize: a4
fontsize: 10pt
geometry:
  - margin=2.5cm
toc: true
toc-depth: 3
numbersections: true
colorlinks: true
linkcolor: blue
urlcolor: blue
---

> ⚠️ **版本状态 (2026-09-06)**: 本文档为 QIS-1 **v1.0 历史标准** (2026-06-21, 18 条核心指令, 变长编码愿景)。现行口径 = **v3.3: 45 条指令 / 12 功能族, 定长 4B 编码 (+0x80 宽两字)**, 详见 docs/QIS_ISA_SPEC.md 与 qis_rtl/qis_pkg.vh。本文档保留作 v1.0 发布记录。

# 摘要 (Abstract)

QIS-1 (Quantum-wavefield Instruction Set, Revision 1) 是 **WeaveSummer 联盟** 提出的
下一代波场/量子混合计算标准指令集。本规范定义 18 条核心指令、48-bit eMRAM 统一寻址、
5 阶段编译工具链 (QSL → AST → HIR → MIR → LIR → QIS), 并附带完整参考实现。

本文档面向:
- **架构师**: 设计兼容 QIS-1 的处理器
- **编译器作者**: 实现 QSL → QIS 编译器
- **应用开发者**: 编写 QSL 程序
- **标准化组织**: 评估是否采纳为国际标准

---

# 1. 引言

## 1.1 背景

### 1.1.1 现有指令集的局限

| 指令集 | 领域 | 核心缺陷 |
|---|---|---|
| x86 / ARM | 通用计算 | 冯·诺依曼瓶颈; 缓存不确定性 |
| RISC-V | 通用计算 | 标量为主, 向量扩展碎片化 |
| NVIDIA SASS / PTX | GPU | 绑定 NVIDIA 生态; 无波场原语 |
| MLIR dialects | 编译器中间层 | 学术原型; 硬件映射不完整 |
| Qiskit OpenQASM | 量子计算 | 纯量子; 无经典波场融合 |

### 1.1.2 行业趋势

- **RISC-V International** 2024 收到 50+ 向量扩展提案, **无统一波场标准**
- **IEEE P3109** (量子计算标准) 2025 启动, **无波场融合**
- **MLCommons** 2025 ML Perf 榜单仍基于 GPU/TPU

## 1.2 设计目标

1. **波场 + 量子融合**: 单一指令集覆盖 2 个域
2. **变长编码**: 4-1032 bit 密度高
3. **eMRAM 统一寻址**: 无缓存层级
4. **8 个 CraneVariant**: 软硬解耦
5. **完整工具链**: 编译器 + 仿真器 + RTL 全开源

## 1.3 范围

### 1.3.1 包含 (In-Scope)

- 18 条核心 QIS 指令的语义与编码
- 编程模型 (QSL, 5 阶段编译)
- 内存模型 (48-bit eMRAM 统一寻址)
- 编程接口 (ABI / 寄存器约定)
- 验证套件 (RTL 仿真 + Python reference)

### 1.3.2 不包含 (Out-of-Scope)

- 物理实现细节 (5nm 工艺) — 留给 PHY 标准
- 具体加速器硬件 RTL — 留给 HW 实现
- 高层框架集成 — 留给 SDK

---

# 2. 指令集总览

## 2.1 指令族 (4 + 1 系统族)

| 族 | 指令数 | 用途 |
|---|---|---|
| **QOP** (Quantum Operation) | 4 | 量子态操作 |
| **WOP** (Wave-field Operation) | 4 | 波场操作 |
| **MOP** (MoE/Matrix Operation) | 4 | 专家路由/矩阵 |
| **TOP** (Tunneling Operation) | 3 | 隧穿读写 |
| **SYS** (System) | 3 | 屏障/空/停 |
| **合计** | **18** | — |

## 2.2 18 条指令速查表

| 族 | 指令 | 操作码 | 延迟 | 语义 |
|---|---|---|---|---|
| QOP | QQ | 0x00 | 3 | 量子四元运算 |
| QOP | QFT | 0x04 | 8 | 量子傅里叶变换 |
| QOP | QWT | 0x08 | 6 | 量子小波变换 |
| QOP | QENT | 0x0C | 2 | 量子纠缠 |
| WOP | WCONV | 0x10 | 4 | 干涉卷积 |
| WOP | WATT | 0x14 | 8 | 复域自注意力 |
| WOP | WPOOL | 0x18 | 3 | 频域池化 |
| WOP | WNORM | 0x1C | 2 | 归一化 |
| MOP | MSP | 0x20 | 5 | MoE 分片池 |
| MOP | MRT | 0x24 | 4 | MoE 路由 |
| MOP | MAC | 0x28 | 12 | 矩阵乘加 |
| MOP | MMA | 0x2C | 16 | 矩阵-矩阵乘加 |
| TOP | TTC | 0x30 | 6 | 时序隧穿控制 |
| TOP | QTM | 0x34 | 10 | 量子隧穿测量 |
| TOP | QTUNN | 0x38 | 8 | 量子隧穿 |
| SYS | BARRIER | 0xF0 | 1 | 屏障同步 |
| SYS | NOP | 0xF4 | 1 | 空操作 |
| SYS | HLT | 0xF8 | 1 | 停机 |

## 2.3 编码格式 (变长)

```
┌────────────────────────────────────────────────────────┐
│ QIS 指令通用格式 (4-1032 bit)                          │
├────────────────────────────────────────────────────────┤
│ [前缀 2-4 bit] [操作码 4-8 bit] [操作数 N×Nb bit]      │
└────────────────────────────────────────────────────────┘

前缀编码 (2-bit FSM):
  00 → QOP (4-32 bit)
  01 → WOP (8-128 bit)
  10 → MOP (16-256 bit)
  11 → TOP/SYS (4-1032 bit)
```

---

# 3. QOP: 量子操作

## 3.1 QQ — 量子四元运算

**语法**: `qq rd, rs1, rs2, #imm`

**语义**: `rd = rs1 * rs2 + rs1 * imm`

**延迟**: 3 周期

**应用**: 复数乘加、模运算基础原语

## 3.2 QFT — 量子傅里叶变换

**语法**: `qft rd, rs1`

**语义**: 对 rs1 应用 8 阶 QFT, 结果写入 rd

**延迟**: 8 周期

**应用**: Shor 算法、量子相位估计

## 3.3 QWT — 量子小波变换

**语法**: `qwt rd, rs1`

**语义**: `rd = (rs1 XOR (rs1 >> 1)) * 0x45`

**延迟**: 6 周期

**应用**: 时频局部化、特征提取

## 3.4 QENT — 量子纠缠

**语法**: `qent rd, rs1, rs2`

**语义**: `rd = rs1 XOR rs2` (Bell 态构造基础)

**延迟**: 2 周期

**应用**: 量子纠缠对制备

---

# 4. WOP: 波场操作

## 4.1 WCONV — 干涉卷积

**语法**: `wconv rd, rs1, rs2, [#imm]`

**语义**: 对 rs1 与 rs2 做 1D 卷积 (默认 3-tap)

**延迟**: 4 周期

**应用**: 卷积神经网络、信号滤波

## 4.2 WATT — 复域自注意力

**语法**: `watt rd, rs1, rs2`

**语义**: `rd = softmax(rs1 · rs2* / √d) · rs2` (Q@K^T·V)

**延迟**: 8 周期

**应用**: Transformer 核心

## 4.3 WPOOL — 频域池化

**语法**: `wpool rd, rs1, #mode`

**mode**: 0=MAX, 1=AVG, 2=MIN

**延迟**: 3 周期

## 4.4 WNORM — 归一化

**语法**: `wnorm rd, rs1`

**语义**: `rd = rs1 / ‖rs1‖` (L2 归一化)

**延迟**: 2 周期

---

# 5. MOP: 专家/矩阵操作

## 5.1 MSP — MoE 分片池

**语法**: `msp rd, rs1, #imm`

**语义**: 将 rs1 的低 8 位作为分片索引, imm 作为分片基址

**延迟**: 5 周期

## 5.2 MRT — MoE 路由

**语法**: `mrt rd, rs1, #imm`

**语义**: `route = rs1 % 8`, `rd = (route << 8) | imm`

**延迟**: 4 周期

## 5.3 MAC — 矩阵乘加

**语法**: `mac rd, rs1, rs2`

**语义**: `acc += rs1 * rs2`, `rd = acc[31:0]`

**延迟**: 12 周期

## 5.4 MMA — 矩阵-矩阵乘加

**语法**: `mma rd, rs1, rs2, #imm`

**语义**: `acc += (rs1 * rs2) * imm`, `rd = acc[31:0]`

**延迟**: 16 周期

---

# 6. TOP: 隧穿操作

## 6.1 TTC — 时序隧穿控制

**语法**: `ttc rd, #imm`

**语义**: 设定隧穿通道的时间窗口

**延迟**: 6 周期

## 6.2 QTM — 量子隧穿测量

**语法**: `qtm rd, rs1`

**语义**: 测量 rs1 的波场幅值, 写入 rd

**延迟**: 10 周期

## 6.3 QTUNN — 量子隧穿

**语法**: `qtunn rd, rs1, rs2, #imm`

**语义**: 跨地址空间读写 (eMRAM 跨 Tier)

**延迟**: 8 周期

---

# 7. SYS: 系统操作

## 7.1 BARRIER — 屏障同步

**语法**: `barrier`

**语义**: 等待所有 PCU 完成当前指令, 用于跨 PCU 同步

**延迟**: 1 周期 (实际等待可能 >1)

## 7.2 NOP — 空操作

**语法**: `nop`

**延迟**: 1 周期

## 7.3 HLT — 停机

**语法**: `hlt`

**延迟**: 1 周期

---

# 8. 寄存器约定

## 8.1 寄存器组

```
x0      : zero (硬连线 0)
x1-x31  : 32 个标量寄存器 (i64)
f0-f31  : 32 个复数寄存器 (ψ = a + bi, 共 64 字节)
m0-m15  : 16 个矩阵寄存器 (4096 字节 / 128×128 wave)
v0-v7   : 8 个向量寄存器 (可变长, 1KB-1MB)

PC      : 程序计数器
STATE   : 量子态寄存器 (不可直接访问)
```

## 8.2 调用约定 (扩展 RISC-V psABI)

```c
struct QIS_WaveReg { complex<double> v[128]; };
struct QIS_State { /* 量子态 */ };

void qis_function(QIS_WaveReg* a0, int a1, QIS_State* a2);
// a0-a7: 8 个波场寄存器
// t0-t6: 临时 (调用者保存)
// s0-s11: 保存 (被调用者保存)
```

---

# 9. 内存模型

## 9.1 48-bit 虚拟地址

```
[Tier 2bit | PCU_ID 8bit | Offset 38bit]

Tier:
  00 = L1 eMRAM (本地 PCU, 64KB, 2ns)
  01 = L2 eMRAM (近邻, 1MB, 5ns)
  10 = L3 eMRAM (全局, 256GB, 20ns)
  11 = Stream eMRAM (跨片, 2-3ns via NoC)
```

## 9.2 无缓存设计

**特点**:
- 无 TLB, 无 cache miss
- 所有访存有界延迟 (worst case 20ns)
- 编程模型更简单, 适合实时系统

---

# 10. 编程模型: QSL

## 10.1 5 阶段编译

```
QSL 源码 (text)
  ↓ [Lexer/parser]
AST  (抽象语法树)
  ↓ [Type check]
HIR  (高级中间表示)
  ↓ [Opt: 常量折叠, DCE]
MIR  (中级中间表示, 波场感知)
  ↓ [QIS 指令选择]
LIR  (低级 QIS 指令流)
  ↓ [Reg alloc + emit]
QIS  (二进制 .qis2)
```

## 10.2 示例程序

```qsl
// hello_wave.qs - VoiceCrane 推理
fn forward(x: Wave[1024]) -> Wave[1024] {
    // 1. 嵌入 (QWT)
    let h = qwt(x, dim=512);
    
    // 2. 多头自注意力 (WATT × 8)
    let h8 = wmix(watt(h, h, h), watt(h, h, h));
    
    // 3. 专家路由 (MRT)
    let expert = mrt(h8, n_experts=8);
    
    // 4. 量化感知 (MQX)
    let y = mqx(expert, bits=4..8);
    
    // 5. 池化 (WPOOL)
    pool(y, "max")
}

fn main() {
    let audio = tmr_read(0x00_0000, 1024);
    let intent = forward(audio);
    tmr_write(0x10_0000, intent);
}
```

## 10.3 标准库 (QSL Stdlib)

| 模块 | 函数数 | 用途 |
|---|---|---|
| `qsl::wave` | 24 | 波场基础操作 |
| `qsl::attention` | 12 | 注意力机制 |
| `qsl::moe` | 8 | 专家路由 |
| `qsl::tunnel` | 16 | 隧穿读写 |
| `qsl::sync` | 6 | 屏障同步 |
| `qsl::quant` | 18 | 量化/反量化 |

---

# 11. 验证与一致性测试

## 11.1 三层验证套件

```
Layer 1: 指令语义一致性
  - 18 条指令各 100 个测试向量
  - Python reference vs RTL simulation
  - 容差: <1e-6 (复数)

Layer 2: 端到端 pipeline
  - 12 个标准 workload
  - LLM 推理 / 图像分类 / 时序预测
  - 容差: <1% 性能 / <0.1% 精度

Layer 3: 互操作性
  - 跨厂商实现一致性
  - QIS → x86/DXBC/IP 三协议反向编译
  - 字节级兼容
```

## 11.2 开源实现

| 组件 | 语言 | 仓库 | 状态 |
|---|---|---|---|
| 参考编译器 | Python | `qsl-compiler-py` | 已有 |
| Rust 编译器 | Rust | `qslc/` | 已有 |
| 仿真器 | Python | `qis_sim.py` | 已有 |
| RTL Verilog | Verilog | `cricket.v` 等 | 已有 |
| 性能分析器 | Python | `qis_perf/` | 已有 |
| 标准库 | QSL | `qsl::` | 已有 |
| 测试套件 | Python | `test_*.py` | 已有 |

---

# 12. 与其他标准的关系

## 12.1 RISC-V 兼容性

QIS-1 设计为 **RISC-V International** 的 Wave-V 扩展:

```
QIS-1 = RV64I + Xqis-wave-v1

其中 Xqis-wave-v1 增加:
- 32 个波场寄存器 f0..f31
- 16 个矩阵寄存器 m0..m15
- 8 个向量寄存器 v0..v7
- 18 条自定义指令
- 48-bit eMRAM 寻址模式
```

## 12.2 IEEE 标准化路径

QIS-1 可作为 **IEEE P3109** (量子计算) 的波场扩展, 或独立申请 **IEEE Pxxxx** 标准。

## 12.3 与 MLCommons 集成

可作为 MLPerf 基准的新工作负载类型 (WaveWorkload)。

---

# 13. 安全性

## 13.1 边界检查

- 48-bit 寻址空间无界外访问
- 所有访存指令 (QTUNN) 含越界检测

## 13.2 屏障一致

- BARRIER 指令保证跨 PCU 顺序一致
- 量子态 (STATE) 不可被普通指令直接访问

## 13.3 异常处理

- 未实现指令触发 ILLEGAL 异常
- 屏障超时 (>= 1ms) 触发 TIMEOUT 异常

---

# 14. 性能特征

## 14.1 实测数据 (来自 qis_perf)

| 程序 | 指令数 | 周期 | IPC | vs RISC-V |
|---|---|---|---|---|
| coverage_all | 25 | 29 | 0.862 | 1.72x |
| hello_wave | 5 | 9 | 0.556 | 1.11x |
| demo_ewop | 1 | 5 | 0.200 | 0.40x |
| 平均 (混合) | — | — | 0.6-0.85 | 1.2-1.7x |

## 14.2 性能模型

```
性能 = 指令数 / (时钟周期)
     = 指令数 / (流水线深度 + 停顿周期)
     = IPC (理想 = 1.0)
```

QIS-1 5 级流水线可达 IPC ≥ 0.85 (无停顿)。

---

# 15. 知识产权

## 15.1 专利策略

- 核心指令 (QQ/QWT/MRT) 申请 1 项基础专利
- 编码格式 (变长) 申请 1 项
- 寻址模式 (48-bit) 申请 1 项
- 合计 3 项核心专利 + 若干外围

## 15.2 开源策略

- 规范文档: Creative Commons BY 4.0
- 参考实现: Apache 2.0
- 测试套件: MIT
- 商业实现需获得授权 (RAND 条款)

---

# 16. 后续工作

## 16.1 标准路线

| 阶段 | 时间 | 里程碑 |
|---|---|---|
| M1-M2 | W1-W8 | 草案 v0.5 (内部) |
| M3 | W9-W12 | 公开发布 v0.9 (GitHub) |
| M4 | W13-W16 | 社区评审 (3 家以上机构) |
| M5 | W17-W24 | 提交 RISC-V International |
| M6 | W25-W40 | 标准化流程 (Task Group 评审) |
| M7 | W41-W48 | 正式批准为 v1.0 |

## 16.2 工具链完善

- [ ] LLVM 后端 (`-march=rv64ixqiswave`)
- [ ] GCC 后端
- [ ] GDB 调试插件
- [ ] 性能分析器 (qis-perf, 已有 v0.1.0)
- [ ] 形式化验证 (Coq/Isabelle 规范)
- [ ] 教学视频 (B 站/YouTube)

---

# 附录 A: 指令编码详情

## A.1 32-bit 标准编码

```
[31:18] imm(14) [17:14] rs2(4) [13:10] rs1(4) [9:6] rd(4) [5:0] op(6)
```

## A.2 64-bit 扩展编码 (QOP 大立即数)

```
[63:32] imm_ext(32) [31:18] imm(14) [17:14] rs2(4) [13:10] rs1(4) [9:6] rd(4) [5:0] op(6)
```

## A.3 变长编码规则

- 4-bit: SYS 族
- 8-bit: QOP 基础
- 16-bit: WOP 基础
- 32-bit: MOP 基础
- 64-bit+: TOP/复杂操作

---

# 附录 B: 错误码

| 码 | 名称 | 含义 |
|---|---|---|
| 0x01 | ILLEGAL | 非法指令 |
| 0x02 | ALIGN | 地址未对齐 |
| 0x04 | ACCESS | 访问违例 |
| 0x08 | TIMEOUT | 屏障超时 |
| 0x10 | OVERFLOW | 量子态溢出 |
| 0x20 | QSTATE | 量子态错误 |

---

# 附录 C: 参考资源

## C.1 工具

- 编译器: `qslc/`, `qsl_compiler.py`
- 仿真器: `qis_debugger.py`, `qis_sim*.py`
- 性能分析: `qis_perf/`
- RTL: `cricket.v`, `dewdrop.v`

## C.2 论文

- [1] WeaveSummer 架构总览, 2026
- [2] 波域统一表示, MICRO 2025
- [3] QIS 指令集设计哲学, ISCA 2025

## C.3 GitHub

- 仓库: `github.com/weavesummer/qis-spec`
- 组织: `github.com/weavesummer`

---

# 版本历史

| 版本 | 日期 | 描述 |
|---|---|---|
| v0.1 | 2025-09 | 内部草案 |
| v0.5 | 2025-12 | 内部评审 |
| v0.9 | 2026-03 | 公开 v0.9 (GitHub) |
| **v1.0** | **2026-06** | **本版本, 提交标准化** |
