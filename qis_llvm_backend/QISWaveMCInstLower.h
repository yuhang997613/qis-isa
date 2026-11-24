//===- QISWaveMCInstLower.h - QISWave MCInst Lowering -*- C++ -*-===//
//
// MachineInstr → MCInst 转换
// 关键: 虚拟寄存器映射、立即数处理、Fixup 注入
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVEMCINSTLOWER_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVEMCINSTLOWER_H

#include "llvm/CodeGen/AsmPrinter.h"
#include "llvm/CodeGen/MachineFunction.h"
#include "llvm/CodeGen/MachineInstr.h"
#include "llvm/CodeGen/MachineOperand.h"
#include "llvm/MC/MCAsmInfo.h"
#include "llvm/MC/MCContext.h"
#include "llvm/MC/MCExpr.h"
#include "llvm/MC/MCInst.h"
#include "llvm/Support/Compiler.h"

#include <string>

namespace llvm {

class QISWaveAsmPrinter;
class QISWaveSubtarget;

/// QISWaveMCInstLower — 降低 MachineInstr 到 MCInst
class LLVM_LIBRARY_VISIBILITY QISWaveMCInstLower {
public:
  QISWaveMCInstLower(QISWaveAsmPrinter &Asm, QISWaveSubtarget &STI);

  /// 主入口: 降低单个 MachineInstr → MCInst
  bool lowerInstruction(const MachineInstr &MI, MCInst &OutMI);

  /// 操作数 lowering
  MCOperand lowerSymbolOperand(const MachineOperand &MO, MCSymbol *Sym);
  MCOperand lowerOperand(const MachineOperand &MO, int64_t Offset = 0);
  MCOperand createTempSymbol(const MCSymbol *Sym, int64_t Offset);

  /// 寄存器名解析
  std::string createQISRegName(Register VirtReg, const MachineRegisterInfo &MRI);

  /// 立即数
  MCOperand lowerImmediate(const MachineOperand &MO, int64_t Offset = 0);

  /// 全局地址
  MCOperand lowerGlobalAddress(const MachineOperand &MO, int64_t Offset = 0);

  /// Block 地址
  MCOperand lowerBlockAddress(const MachineOperand &MO, int64_t Offset = 0);

  /// Jump table
  MCOperand lowerJumpTable(const MachineOperand &MO, int64_t Offset = 0);

  /// Constant pool
  MCOperand lowerConstantPool(const MachineOperand &MO, int64_t Offset = 0);

  /// 外部符号
  MCOperand lowerExternalSymbol(const MachineOperand &MO, int64_t Offset = 0);

  /// Accessors
  AsmPrinter &getAsmPrinter() const { return *AsmPrinter_; }
  MCContext &getContext() const { return AsmPrinter_->OutContext; }
  MCOperand createMCOperand(unsigned Reg) {
    return MCOperand::createReg(Reg);
  }

private:
  QISWaveAsmPrinter   *AsmPrinter_;
  QISWaveSubtarget    *Subtarget_;
  const MCAsmInfo     *MCAsmInfo_;
  MCSymbol            *CurrentSymbol = nullptr;

  /// 内部辅助
  MCSymbol *GetSymbolFromOperand(const MachineOperand &MO) const;
  void      AppendAddress(MCInst &Inst, const MCOperand &Op);
};

} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVEMCINSTLOWER_H
