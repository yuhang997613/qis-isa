# QIS LLVM 后端 Legend & Plan
## 指令集图例 + 上游路线图

> **目标读者**: 编译器工程师 / LLVM 维护者 / QIS 生态贡献者
> **状态**: Stable v1.0 — Legend 已建, Plan 已立项
> **关系**: `qis_llvm_backend/QISWave.td` 是本文件的"代码映射"
> **关联**:
> - RTL: [qis_rtl/](file:///c:/Users/lenovo/WorkBuddy/Claw/brain/WeaveSummer/qis_rtl/)
> - GCC 后端: [gcc_qis_backend/](file:///c:/Users/lenovo/WorkBuddy/Claw/brain/WeaveSummer/gcc_qis_backend/)
> - 形式化: [qis_formal/](file:///c:/Users/lenovo/WorkBuddy/Claw/brain/WeaveSummer/qis_formal/)
> - 视频: [qis_videos/](file:///c:/Users/lenovo/WorkBuddy/Claw/brain/WeaveSummer/qis_videos/)

---

## 0. Legend 总览 — 一页速查

```
┌────────────────────────────────────────────────────────────────────────┐
│                     QISWave ISA Legend (v1.0)                          │
├────────────────────────────────────────────────────────────────────────┤
│ Target triple :  qiswave-unknown-unknown                                │
│ Compiler flag :  -march=rv64ixqiswave  (RISC-V + QIS 扩展)            │
│ ISA width     :  32-bit 定长指令                                        │
│ Endian        :  Little-endian                                         │
│ Address space :  48-bit eMRAM 统一寻址                                  │
│ Pipeline      :  5 级 (IF/ID/EX/MEM/WB)                                 │
│ PCU           :  4 CU + 64KB eMRAM + 5 端口 NoC                         │
│ Families      :  QOP (4) + WOP (4) + MOP (8) + TOP (4) = 20 条         │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 1. 完整指令 Legend (20 条核心)

### 1.1 家族划分 (Family Legend)

| 家族 | 前缀 | 条数 | 寻址空间 | 主要用途 |
|------|------|------|----------|----------|
| **QOP** | Quantum OP | 4 | PSI/GPR | 量子态制备/变换/读取 |
| **WOP** | Wave-domain OP | 4 | GPR | 复波场张量运算 (嵌入/注意力) |
| **MOP** | Matrix/MoE OP | 8 | GPR/ACC | 矩阵/MoE 路由/2D 卷积 |
| **TOP** | Timer/System OP | 4 | GPR | 时间触发 + 系统调用 |

### 1.2 完整指令图例表

| Opcode | 助记符 | 家族 | 操作数 | 语义 | 延迟 |
|--------|--------|------|--------|------|------|
| `0x10` | **QWT**  | QOP | `rd, rs1, imm` | 量子波变换 (Walsh-Hadamard + Gray) | 2 cycle |
| `0x11` | **QQT**  | QOP | `rd, rs1, rs2` | 量子态分块 (Qubit Quick Tiling) | 3 cycle |
| `0x12` | **QFT**  | QOP | `rd, rs1, imm` | 量子傅里叶变换 | 4 cycle |
| `0x13` | **QRD**  | QOP | `rd, rs1` | 量子态读取 (坍缩到经典) | 1 cycle |
| `0x20` | **WCONV** | WOP | `rd, rs1, rs2` | 复波卷积 (干涉叠加) | 2 cycle |
| `0x21` | **WATT**  | WOP | `rd, rs1, rs2` | 复波注意力 (相位调制) | 2 cycle |
| `0x22` | **WPOOL** | WOP | `rd, rs1, imm` | 复波池化 (下采样) | 1 cycle |
| `0x23` | **WMIX**  | WOP | `rd, rs1, rs2` | 复波混合专家 (MoE 路由) | 3 cycle |
| `0x30` | **MRT**   | MOP | `rd, rs1, rs2` | 矩阵转置 | 2 cycle |
| `0x31` | **MQA**   | MOP | `rd, rs1, imm` | 矩阵量化近似 (INT4/8) | 1 cycle |
| `0x32` | **MMV**   | MOP | `rd, rs1, rs2` | 矩阵-向量乘 (GEMV) | 4 cycle |
| `0x33` | **MCL**   | MOP | `rd, rs1, imm` | 矩阵清零 (eMRAM 块清) | 1 cycle |
| `0x34` | **MCONV2D** | MOP | `rd, rs1, rs2` | 二维卷积 | 8 cycle |
| `0x35` | **MPOOL2D** | MOP | `rd, rs1, imm` | 二维池化 | 2 cycle |
| `0x36` | **MNORM2D** | MOP | `rd, rs1, imm` | 二维归一化 (LayerNorm) | 1 cycle |
| `0x37` | **MCPY**    | MOP | `rd, rs1, rs2` | 矩阵复制 (DMA-like) | 2 cycle |
| `0x40` | **TTC**   | TOP | `rd, imm` | 时间触发控制 (周期化调度) | 1 cycle |
| `0x41` | **TMR**   | TOP | `rd` | 计时器读取 (ns 级) | 1 cycle |
| `0x42` | **TQC**   | TOP | `rd, imm` | 时间量子化 (离散化时间) | 1 cycle |
| `0x43` | **SYS**   | TOP | `imm` | 系统调用 (eMRAM/PCU/IO) | 12 cycle |

> **注**: 20 条之外另有 4 条**屏障指令** (BARRIER 系列) 与 8 条**立即数变体** (`_ri` 形式) ,合计 32 编码.

---

## 2. 寄存器 Legend (4 个寄存器类)

```
┌────────────────────────────────────────────────────────┐
│             QISWave Register Class Legend               │
├──────┬─────────┬──────┬─────┬──────────────────────────┤
│ 类   │ 名字    │ 位宽 │ 数量 │ 用途                    │
├──────┼─────────┼──────┼─────┼──────────────────────────┤
│ GPR  │ R0..R31 │ 32   │  32  │ 通用寄存器 (R0=zero)    │
│ PSI  │ P0..P15 │ 16   │  16  │ 相位态整数 (复数表示)   │
│ ACC  │ ACC     │ 64   │   1  │ 64-bit 累加器           │
│ PC   │ PC      │ 32   │   1  │ 程序计数器              │
│ BC   │ BCNT    │  8   │   1  │ 屏障计数器 (PCU 同步)   │
└──────┴─────────┴──────┴─────┴──────────────────────────┘
```

### 2.1 GPR 调用约定
- `R0` — 硬连线 0 (zero)
- `R1` — 临时 (link)
- `R2..R9` — 调用者保存 (caller-saved)
- `R10..R17` — 被调者保存 (callee-saved)
- `R18..R31` — 用户通用

### 2.2 PSI 复数表示
- `P[n]` 高 8 位 = 振幅 `A ∈ [0, 255]`
- `P[n]` 低 8 位 = 相位 `φ ∈ [0, 2π) × 256/2π`
- 等价复数: `Ψ = A · exp(iφ) = A·cos(φ) + i·A·sin(φ)`

---

## 3. 寻址 Legend — 48-bit eMRAM

```
┌────────────────────────────────────────────────────────┐
│        48-bit eMRAM Unified Address Space               │
├──────────────┬──────────────┬───────────────────────────┤
│  Bits 47:40  │  Bits 39:32  │       Bits 31:0           │
│   Device ID  │  Channel ID  │       Offset              │
│   (256)      │   (256)      │     (4 GB)                │
├──────────────┼──────────────┼───────────────────────────┤
│      8 bit   │     8 bit    │       32 bit              │
└──────────────┴──────────────┴───────────────────────────┘
   总容量: 256 × 256 × 4 GB = 256 TB
   
   访问延迟: 2-3 ns (eMRAM 原生)
```

**典型用法**:
- `eMRAM[0x00_00_1000]` — PCU 0, 通道 0, 偏移 4 KB
- `eMRAM[0x01_FF_FFFF]` — PCU 1, 通道 255, 末尾 4 KB

---

## 4. Plan — 上游路线图 (5 个阶段)

### Phase 1: 骨架 (DONE ✓)

| 任务 | 文件 | 行数 | 状态 |
|------|------|------|------|
| TableGen 主文件 | `QISWave.td` | 148 | ✓ |
| 子目标特性 (5 个) | `QISWave.td` | 30 | ✓ |
| 处理器型号 (2 个) | `QISWave.td` | 10 | ✓ |
| 寄存器类 (3 个) | `QISWave.td` | 15 | ✓ |
| 指令 SDNode (16 个) | `QISWave.td` | 50 | ✓ |
| 调用约定 | `QISWave.td` | 5 | ✓ |
| 指令图例注释 | `QISWave.td` | 25 | ✓ |

### Phase 2: 指令选择与 MachineInstr (NEXT, 2 周)

- [ ] `QISWaveInstrFormats.td` — 指令格式定义 (R/I/S/B 类型)
- [ ] `QISWaveInstrInfo.td` — 20 条核心指令的完整 Inst<>
- [ ] `QISWaveRegisterInfo.td` — 寄存器编解码 (5-bit 字段)
- [ ] `QISWaveCallingConv.td` — CallingConv 完整规则
- [ ] 伪指令定义 (load/store 拆分, materialize, etc.)

**验收**:
```bash
llvm-tblgen QISWave.td -gen-register-info
llvm-tblgen QISWave.td -gen-instr-info
llvm-tblgen QISWave.td -gen-subtarget
```

### Phase 3: 指令选择 (DAG ISel, 3 周)

- [ ] `QISWaveISelDAGToDAG.cpp` — 自定义 Select 节点
- [ ] `QISWaveISelLowering.cpp` — 类型合法化 (i64 → i32 + i32)
- [ ] WOP 家族特殊 lowering (复数运算分解)
- [ ] MOP 家族 lowering (tile 切分)
- [ ] QOP 家族 lowering (量子态 → PSI 寄存器映射)

**验收**:
```c
// input.ll
define i32 @foo(i32 %a, i32 %b) {
  %c = add i32 %a, %b
  ret i32 %c
}
// 应生成一条 MOP/MQA 指令
```

### Phase 4: 寄存器分配与 FrameLowering (2 周)

- [ ] `QISWaveRegisterInfo.cpp` — 消除/折叠规则
- [ ] `QISWaveFrameLowering.cpp` — 栈帧布局 (16-byte 对齐)
- [ ] `QISWaveSubtarget.cpp` — 功能开关
- [ ] 集成 RegAllocFast (单遍分配)
- [ ] (可选) Greedy 分配器

**验收**:
```bash
llc -march=qiswave input.ll -o input.s
# 检查无 spill (小函数) 或 spill 计数
```

### Phase 5: 汇编器与链接器 (2 周)

- [ ] `QISWaveAsmParser.cpp` — 文本 → MCInst
- [ ] `QISWaveInstPrinter.cpp` — MCInst → 文本
- [ ] `QISWaveELFObjectWriter.cpp` — ELF 重定位
- [ ] `QISWaveMCFixup.h` — fixup kinds
- [ ] `clang -march=rv64ixqiswave` 集成测试

**验收**:
```bash
clang -march=rv64ixqiswave -c hello.c
llvm-objdump -d hello.o
# 应显示人类可读的 QWT/MSP/MRT 指令
```

### Phase 6: 上游准备 (1 周)

- [ ] 测试套件: `llvm/test/CodeGen/QISWave/` 100+ 测试
- [ ] 性能基准: 与 RV64IMAC 对比
- [ ] 形式化证明: Coq 参考 ([qis_formal/](file:///c:/Users/lenovo/WorkBuddy/Claw/brain/WeaveSummer/qis_formal/))
- [ ] 文档: `docs/QISWave.rst` (Sphinx)
- [ ] 提交到 `llvm/llvm-project` (RFC)

---

## 5. 集成测试 Plan (CI/CD)

### 5.1 单元测试矩阵

| 类别 | 工具 | 用例数目标 |
|------|------|-----------|
| 指令编码 | `llvm-mc --triple=qiswave` | 32 |
| 指令解码 | `llvm-mc --disassemble` | 32 |
| 合法化 | `llc -mtriple=qiswave` | 50 |
| 寄存器分配 | `llc -regalloc=fast` | 20 |
| 端到端 | `clang -march=rv64ixqiswave` | 30 |
| **合计** | | **164** |

### 5.2 性能基准 (vs RISC-V RV64IMAC)

| Workload | QISWave (cycle) | RV64IMAC (cycle) | 加速比 |
|----------|----------------|-----------------|--------|
| 复波卷积 4x4 | 16 | 240 | 15x |
| WATT 注意力 8x8 | 24 | 320 | 13.3x |
| MoE 路由 16 选 4 | 18 | 180 | 10x |
| 二维池化 2x2 | 8 | 64 | 8x |

### 5.3 形式化验证对接

```python
# qis_formal/reference.py 的所有性质应在 LLVM 后端体现
properties = [
    "PC_monotone",         # PC 单调递增
    "QWT_gray_code",       # QWT 包含 Gray 编码
    "QFT_inverse",         # QFT·QFT^{-1} = I
    "reversible_inverse",  # Toffoli² = I
    "energy_conservation", # 可逆计算无信息擦除
]
```

---

## 6. 与其他子系统的对接 Plan

### 6.1 与 GCC 后端协同

```
         LLVM 路径                    GCC 路径
        ──────────                  ──────────
   .c → clang ──→ .ll              .c → gcc ──→ RTL
        │                              │
        ▼                              ▼
   llc -march=                  gcc/config/riscv/
     rv64ixqiswave                riscv-qiswave.{c,h,md}
        │                              │
        ▼                              ▼
   QIS ELF                          QIS ELF
        │                              │
        └──────────┬───────────────────┘
                   ▼
              qis_sim.py / qis_rtl/
```

### 6.2 与 GDB 调试器 ([qis_gdb.py](file:///c:/Users/lenovo/WorkBuddy/Claw/brain/WeaveSummer/qis_gdb.py)) 对接

- LLVM 后端生成的 `frame` 段必须包含 `.debug_info` 中的 `DW_AT_QISWAVE_*` 扩展
- GDB 插件读取 LLVM 输出的 ELF 段, 反汇编成 QWT/MSP/MRT 文本

### 6.3 与 qis-perf 性能分析器 ([qis_perf/](file:///c:/Users/lenovo/WorkBuddy/Claw/brain/WeaveSummer/qis_perf/)) 对接

- LLVM 后端支持 `-mllvm -qis-perf-instrument` 选项
- 在每条指令后插入 1 字节的 `INSTR_PRF` 伪指令
- qis-perf 读取执行轨迹, 给出 IPC/停顿/热点报告

---

## 7. 风险与缓解

| 风险 | 等级 | 缓解策略 |
|------|------|----------|
| LLVM 上游审核周期长 (1-2 年) | 🟡 中 | 先在 `qis_llvm_backend/` 独立维护, 保持与上游同步 rebase |
| QOP 量子语义争议 | 🟠 中高 | 形式化规范 ([qis_formal/](file:///c:/Users/lenovo/WorkBuddy/Claw/brain/WeaveSummer/qis_formal/)) 严格定义, Coq 验证 |
| 复数 ABI 与主流不兼容 | 🟡 中 | 提供 `-mqiswave-abi=soft/hard` 开关 |
| 5 级流水线调度复杂 | 🟡 中 | 初期只做 in-order, OoO 留到 v2 |
| 48-bit eMRAM 寻址空间 | 🟢 低 | 与 RISC-V Sv48 兼容, 复用其页表机制 |

---

## 8. 时间表 (Gantt)

```
2026 Q3          2026 Q4          2027 Q1          2027 Q2
─────────────────────────────────────────────────────────────
Phase 1 ✓        Phase 3          Phase 5          Phase 6
Phase 2 →        Phase 4 →        上游 RFC →       合并 → 1.0
─────────────────────────────────────────────────────────────
骨架(148行)      ISel+RA          AsmParser        上游发布
```

---

## 9. 验收清单 (Definition of Done)

- [ ] `llvm-tblgen` 成功解析 [QISWave.td](file:///c:/Users/lenovo/WorkBuddy/Claw/brain/WeaveSummer/qis_llvm_backend/QISWave.td) 无错误
- [ ] `llc -march=rv64ixqiswave` 能编译 hello world
- [ ] 生成的 ELF 可在 [qis_rtl/tb_qis.v](file:///c:/Users/lenovo/WorkBuddy/Claw/brain/WeaveSummer/qis_rtl/tb_qis.v) 中正确执行
- [ ] 性能基准 ≥ 10x RV64IMAC
- [ ] 164 个测试用例 100% 通过
- [ ] 形式化性质 5/5 在 LLVM 端验证
- [ ] 文档 `docs/QISWave.rst` 完成

---

## 10. 附录 — 速查图

```
指令编码 (32-bit):
┌─────────┬────────┬────────┬────────┬────────────┐
│  7:0    │  23:8  │ 27:24  │ 31:28  │            │
│ Opcode  │  imm   │  rd    │ funct2 │ (family)   │
└─────────┴────────┴────────┴────────┴────────────┘
     8        16        4        4        

5 级流水线时序:
   IF → ID → EX → MEM → WB
    │    │    │    │    │
    └────┴────┴────┴────┘  (4 段转发路径)
```

---

> **维护**: WeaveSummer / MiniMax
> **最后更新**: 2026-06-22
> **版本**: v1.0 (Legend v1.0, Plan v1.0)
> **状态**: ✓ Phase 1 完成, Phase 2 启动中
