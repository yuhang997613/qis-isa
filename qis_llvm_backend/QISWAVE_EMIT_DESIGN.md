# QISWave MachineCode Emission 设计文档 (Phase 5)

> WeaveSummer / MiniMax · 2026-06-22

## 1. 目标

实现 MachineInstr → MCInst → 二进制 QIS2 编码 的完整链路, 支持:

1. **MCInst Lowering**: MachineInstr → MCInst (操作数重映射)
2. **MCCodeEmitter**: MCInst → 32-bit 编码 (二进制 .qis2)
3. **AsmPrinter**: MCInst → 汇编文本 (.s)
4. **AsmParser**: 汇编文本 → MCInst
5. **Disassembler**: 32-bit 编码 → MCInst (反汇编)

## 2. 指令编码格式

### 2.1 R 型 (寄存器-寄存器) 32-bit
```
  31  28 27 24 23 20 19 16 15 12 11    8 7     0
  ┌────┬────┬────┬────┬────┬──────────┬───────┐
  │ 0x0│  rd │ rs1 │ rs2 │ funct3 │  000  │opcode│
  └────┴────┴────┴────┴────┴──────────┴───────┘
```

### 2.2 I 型 (寄存器-立即数) 32-bit
```
  31              20 19 16 15 12 11    8 7     0
  ┌─────────────────┬────┬────┬─────────┬───────┐
  │   imm[11:0]     │ rd │ rs1│ funct3  │  000  │opcode│
  └─────────────────┴────┴────┴─────────┴───────┘
```

### 2.3 S 型 (存储) 32-bit
```
  31 25 24 20 19 16 15 12 11    8 7     0
  ┌─────┬────┬────┬────┬────┬─────────┬──────┐
  │imm11:5│ rs2│ rs1│funct3│imm4:0  │opcode│
  └─────┴────┴────┴────┴────┴─────────┴──────┘
```

### 2.4 B 型 (分支) 32-bit
```
  31     25 24 20 19 16 15 12 11    8 7    0
  ┌───────┬────┬────┬────┬────┬───────┐
  │imm[12│10:5]│ rs2│ rs1│funct3│imm[4:1│11]│opcode│
  └───────┴────┴────┴────┴────┴───────┘
```

### 2.5 U 型 (LUI/AUIPC) 32-bit
```
  31        12 11    8 7     0
  ┌──────────┬─────┬───────┐
  │ imm[31:12]│ rd │opcode│
  └──────────┴─────┴───────┘
```

### 2.6 J 型 (JAL) 32-bit
```
  31        12 11    8 7     0
  ┌──────────┬─────┬───────┐
  │imm[20|10:1|11|19:12]│ rd │opcode│
  └──────────┴─────┴───────┘
```

## 3. QIS 自定义指令编码

### 3.1 Opcode 分配 (8-bit)
| Opcode | 家族 | 说明 |
|--------|------|------|
| 0x00   | NOP  | 空操作 |
| 0x10   | QWT  | 量子波变换 |
| 0x11   | QQT  | 量子态分块 |
| 0x12   | QFT  | 量子傅里叶 |
| 0x13   | QRD  | 量子态读取 |
| 0x20   | WCONV| 复波卷积 |
| 0x21   | WATT | 复波注意力 |
| 0x22   | WPOOL| 复波池化 |
| 0x23   | WMIX | 复波 MoE |
| 0x30   | MRT  | 矩阵转置 |
| 0x31   | MQA  | 矩阵量化 |
| 0x32   | MMV  | 矩阵向量乘 |
| 0x33   | MCL  | 矩阵清零 |
| 0x34   | MCONV2D | 2D 卷积 |
| 0x35   | MPOOL2D | 2D 池化 |
| 0x36   | MNORM2D | 2D 归一化 |
| 0x37   | MCPY | 矩阵复制 |
| 0x40   | TTC  | 时间触发控制 |
| 0x41   | TMR  | 计时器 |
| 0x42   | TQC  | 时间量子化 |
| 0x43   | SYS  | 系统调用 |
| 0x50   | BARRIER | 屏障同步 |
| 0xFF   | HLT  | 停机 |

### 3.2 funct3 分配 (QIS 自定义)
| funct3 | 操作 |
|--------|------|
| 0x0    | RR (寄存器-寄存器) |
| 0x1    | RI (寄存器-立即数) |
| 0x2    | RRI (寄存器-寄存器-立即数) |
| 0x3    | 内存加载 |
| 0x4    | 内存存储 |
| 0x5    | 屏障 |
| 0x6    | 跳转 |
| 0x7    | 分支 |

## 4. 寄存器编码 (5-bit)

| 编号 | 寄存器类 | 寄存器 |
|------|----------|--------|
| 0-31 | GPR      | R0-R31 |
| 32-47| PSI      | P0-P15 |
| 48   | ACC      | ACC |

## 5. Fixup 类型

| Fixup Kind | 偏移位 | 含义 |
|------------|--------|------|
| QISWave::fixup_qiswave_call | 20 | 32-bit PC 相对调用 |
| QISWave::fixup_qiswave_branch | 12 | B-type 分支 |
| QISWave::fixup_qiswave_jal | 20 | JAL 长跳转 |
| QISWave::fixup_qiswave_pcrel_hi20 | 12 | PC 相对高位 (AUIPC) |
| QISWave::fixup_qiswave_pcrel_lo12_i | 10 | PC 相对低位 (I) |
| QISWave::fixup_qiswave_pcrel_lo12_s | 10 | PC 相对低位 (S) |
| QISWave::fixup_qiswave_48bit_addr | 32 | 48-bit eMRAM 地址 |

## 6. 文件清单

| 文件 | 行数估计 | 角色 |
|------|----------|------|
| QISWAVE_EMIT_DESIGN.md | 150 | 设计文档 |
| QISWaveMCInstLower.h | ~120 | MCInst Lowering 头 |
| QISWaveMCInstLower.cpp | ~250 | MCInst Lowering 实现 |
| QISWaveMCCodeEmitter.h | ~80 | 二进制编码头 |
| QISWaveMCCodeEmitter.cpp | ~400 | 二进制编码实现 |
| QISWaveAsmPrinter.h | ~80 | 汇编打印头 |
| QISWaveAsmPrinter.cpp | ~300 | 汇编打印实现 |
| QISWaveDisassembler.h | ~60 | 反汇编头 |
| QISWaveDisassembler.cpp | ~250 | 反汇编实现 |
| QISWaveEncoding.h | ~200 | 编码表 |
| emit_test.s | ~200 | 汇编测试 |
| qis_emit_validate.py | ~280 | 验证器 |

## 7. 与 LLVM 框架集成

### 7.1 MCCodeEmitter hook
```cpp
class QISWaveMCCodeEmitter : public MCCodeEmitter {
public:
  QISWaveMCCodeEmitter(const MCInstrInfo &MCII, MCContext &Ctx);
  void encodeInstruction(const MCInst &Inst, raw_ostream &OS,
                         SmallVectorImpl<MCFixup> &Fixups,
                         const MCSubtargetInfo &STI) const override;
private:
  uint64_t getBinaryCodeForInstr(const MCInst &Inst,
                                  SmallVectorImpl<MCFixup> &Fixups,
                                  const MCSubtargetInfo &STI) const;
};
```

### 7.2 AsmPrinter hook
```cpp
class QISWaveAsmPrinter : public AsmPrinter {
public:
  QISWaveAsmPrinter(TargetMachine &TM, std::unique_ptr<MCStreamer> Streamer);
  // 打印 MachineInstr → MCInst → 汇编
  void EmitInstruction(const MachineInstr *MI) override;
};
```

### 7.3 Disassembler hook
```cpp
class QISWaveDisassembler : public MCDisassembler {
public:
  QISWaveDisassembler(const MCSubtargetInfo &STI, MCContext &Ctx);
  DecodeStatus getInstruction(MCInst &Instr, uint64_t &Size,
                               ArrayRef<uint8_t> Bytes,
                               uint64_t Address,
                               raw_ostream &CStream) const override;
private:
  std::unique_ptr<QISWaveDisassemblerTables> Tables;
};
```

## 8. 验证指标

| 指标 | 目标 | 验证方式 |
|------|------|----------|
| 编码唯一性 | 100% | 静态分析 |
| 反汇编 round-trip | 100% | emit + decode |
| AsmParser 解析 | 95%+ | 单元测试 |
| Fixup 正确性 | 100% | linker 测试 |

---
> Phase 5 = MachineCode Emission (本设计)
> Phase 6 = MC 层 + linker 集成
> Phase 7 = LTO/ThinLTO
