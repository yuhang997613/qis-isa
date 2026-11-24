# QISWave Register Allocator 设计文档 (Phase 4)

> WeaveSummer / MiniMax · 2026-06-22

## 1. 寄存器文件资源

| 寄存器类 | 数量 | 宽度 | 用途 | 性能约束 |
|----------|------|------|------|----------|
| **GPR**  | 32   | 32-bit | 通用算术、寻址 | 充裕, spill cost 低 |
| **PSI**  | 16   | 16-bit | 复数波 (实部+虚部) | **紧缺**, 16 个 |
| **ACC**  | 1    | 64-bit | 累加器, 矩阵点积 | **唯一**, 不可 spill |
| **CSR**  | 8    | 32-bit | 被调用者保存 | 调用时需保存 |

> **关键洞察**: PSI 只有 16 个, 是 spill 的热点;
> ACC 唯一, 必须通过"扩展虚拟寄存器"在冲突时串行化。

## 2. 分配器架构

```
  LLVM IR
    │
    ▼
  Register Allocation (4 阶段)
    │
    ├── S1: Live Variable Analysis
    │     └─ 构建 LiveIntervals
    │
    ├── S2: Hint Propagation
    │     └─ 把 hint 沿 use-def 链传播
    │     └─ hint 优先级: 复制指令 > 物理寄存器 > 邻居
    │
    ├── S3: Priority-based Greedy
    │     └─ 按权重排序: 跨循环 > 跨调用 > 频繁使用 > 短寿命
    │     └─ GPR → GPR 类, PSI → PSI 类, ACC → ACC (或 spill to stack)
    │
    └── S4: Spill + Split
          └─ 溢出策略: PSI 优先 spill 到 GPR (通过 PSI_LO/PSI_HI 子寄存器)
          └─ 分裂策略: 跨调用分裂, 让内层使用 callee-saved
```

## 3. 关键设计点

### 3.1 PSI 寄存器的复数表示

每个 PSI 寄存器是 16-bit, 但实际存的是复数 (实部 8-bit + 虚部 8-bit)。
**分配策略**: 成对分配 (P0=实部, P1=虚部), 减少隐式拷贝。

### 3.2 ACC 单例串行化

ACC 唯一, 不允许任何值长时间占用。
**策略**: 在 `lowerACC` pass 中, 找到 ACC 冲突, 插入 stack spill/reload 序列。

### 3.3 跨寄存器类 hint

允许 GPR → PSI 的 hint (用于 F16 → PSI 转换), 减少跨类拷贝。

### 3.4 调用约定优化

- **callee-saved**: R8-R15 (8 个)
- **caller-saved**: R0-R7, R16-R31 (24 个)
- **参数寄存器**: R10-R17
- **返回寄存器**: R10 (i32) / P0 (f16) / ACC (i64)

## 4. Spill 减少策略

1. **PSI → GPR 子寄存器**: PSI_LO (i16 low) / PSI_HI (i16 high)
2. **ACC 队列**: 多个虚拟 ACC 串行化到 stack
3. **Hint 传播**: copy 的源/目的传播
4. **Live range splitting**: 跨调用分裂

## 5. 接口设计

```cpp
class QISWaveRegisterAllocator {
public:
    // 主入口
    bool allocate(MachineFunction &MF);

    // 统计
    unsigned getSpilledGPR() const { return NumSpillGPR; }
    unsigned getSpilledPSI() const { return NumSpillPSI; }
    unsigned getSpilledACC() const { return NumSpillACC; }
    unsigned getHintHits() const { return NumHintHits; }
    unsigned getSplits() const { return NumSplits; }

private:
    // 阶段
    void buildLiveIntervals(MachineFunction &MF);
    void propagateHints(MachineFunction &MF);
    bool assignRegisters(MachineFunction &MF);
    void spillAndSplit(MachineFunction &MF);

    // 决策
    Register selectRegisterForVirtReg(LiveInterval &LI);
    bool tryHint(LiveInterval &LI, Register Hint);
    bool canSpillToSubReg(Register VirtReg, unsigned SubRegIdx);

    // 统计
    unsigned NumSpillGPR = 0;
    unsigned NumSpillPSI = 0;
    unsigned NumSpillACC = 0;
    unsigned NumHintHits = 0;
    unsigned NumSplits = 0;
};
```

## 6. 与 LLVM 框架的集成

通过 `TargetRegisterInfo` 的 hint 机制:
- `getRegAllocationHints()` 返回 hint 列表
- `getRegPressureLimit()` 返回寄存器类压力限制
- `getCommonSubClass()` 用于 hint 决策

实际 LLVM 集成需要:
- `QISWaveTargetMachine::createRegAllocPass()` 返回 `RegAllocGreedy` 实例
- 通过 TargetRegisterInfo hook 注入 QISWave 特定的 hint
- 借助 MachineFunctionPass 包装自定义策略

## 7. 验证指标

| 指标 | 目标 | 实际 |
|------|------|------|
| GPR spill 次数 | < 5/函数 | TBD |
| PSI spill 次数 | < 2/函数 | TBD |
| ACC spill 次数 | 0 (不允许) | TBD |
| Hint 命中率 | > 60% | TBD |
| Live range 长度 | < 50 指令 | TBD |

## 8. 文件清单

| 文件 | 行数估计 | 状态 |
|------|---------|------|
| QISWaveRegisterAllocator.h | ~120 | Phase 4 |
| QISWaveRegisterAllocator.cpp | ~450 | Phase 4 |
| QISWaveRegAllocStats.h | ~60 | Phase 4 |
| ra_test.c | ~120 | Phase 4 |
| qis_ra_validate.py | ~250 | Phase 4 |

---
> Phase 4 = RegAlloc (本设计)
> Phase 5 = 机器码发射 (Assembler Emission)
> Phase 6 = MC 层 + linker 集成
