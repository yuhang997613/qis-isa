//===- QISWaveMCInstLower.cpp - QISWave MCInst Lowering Implementation -*- C++ -*-===//
//
// Phase 5: MachineInstr → MCInst 转换实现
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWaveMCInstLower.h"
#include "QISWave.h"
#include "QISWaveEncoding.h"
#include "QISWaveInstrInfo.h"
#include "QISWaveSubtarget.h"
#include "QISWaveAsmPrinter.h"

#include "llvm/CodeGen/MachineBasicBlock.h"
#include "llvm/CodeGen/MachineFunction.h"
#include "llvm/CodeGen/MachineJumpTableInfo.h"
#include "llvm/CodeGen/MachineModuleInfo.h"
#include "llvm/IR/Constants.h"
#include "llvm/IR/GlobalValue.h"
#include "llvm/IR/Mangler.h"
#include "llvm/MC/MCContext.h"
#include "llvm/MC/MCExpr.h"
#include "llvm/MC/MCInst.h"
#include "llvm/MC/MCStreamer.h"
#include "llvm/MC/MCSymbol.h"
#include "llvm/Support/ErrorHandling.h"
#include "llvm/Support/raw_ostream.h"

using namespace llvm;

#define DEBUG_TYPE "qiswave-mcinst-lower"

QISWaveMCInstLower::QISWaveMCInstLower(QISWaveAsmPrinter &Asm,
                                         QISWaveSubtarget &STI)
    : AsmPrinter_(&Asm), Subtarget_(&STI),
      MCAsmInfo_(Asm.MA) {}

// ═══════════════════════════════════════════════════════════
// 主入口
// ═══════════════════════════════════════════════════════════

bool QISWaveMCInstLower::lowerInstruction(const MachineInstr &MI,
                                           MCInst &OutMI) {
  OutMI.setOpcode(MI.getOpcode());

  for (unsigned I = 0, E = MI.getNumOperands(); I != E; ++I) {
    const MachineOperand &MO = MI.getOperand(I);
    MCOperand MCOp = lowerOperand(MO);
    if (MCOp.isValid())
      OutMI.addOperand(MCOp);
  }
  return true;
}

// ═══════════════════════════════════════════════════════════
// 通用 lowering
// ═══════════════════════════════════════════════════════════

MCOperand QISWaveMCInstLower::lowerOperand(const MachineOperand &MO,
                                             int64_t Offset) {
  switch (MO.getType()) {
  case MachineOperand::MO_Register:
    if (MO.isImplicit())
      return MCOperand();  // 跳过隐式操作数
    return MCOperand::createReg(MO.getReg());
  case MachineOperand::MO_Immediate:
    return lowerImmediate(MO, Offset);
  case MachineOperand::MO_MachineBasicBlock:
    return lowerBlockAddress(MO, Offset);
  case MachineOperand::MO_GlobalAddress:
    return lowerGlobalAddress(MO, Offset);
  case MachineOperand::MO_ExternalSymbol:
    return lowerExternalSymbol(MO, Offset);
  case MachineOperand::MO_JumpTableIndex:
    return lowerJumpTable(MO, Offset);
  case MachineOperand::MO_ConstantPoolIndex:
    return lowerConstantPool(MO, Offset);
  case MachineOperand::MO_BlockAddress:
    return lowerBlockAddress(MO, Offset);
  case MachineOperand::MO_RegisterMask:
    // 寄存器掩码不映射为 MC 操作数
    return MCOperand();
  case MachineOperand::MO_CFIIndex:
    // CFI 不映射
    return MCOperand();
  case MachineOperand::MO_MCSymbol:
    return MCOperand::createExpr(MCSymbolRefExpr::create(MO.getMCSymbol(),
                                                          getContext()));
  case MachineOperand::MO_FrameIndex:
    // FrameIndex 应该在 FrameLowering 中已被消除
    errs() << "[QISWave] 警告: FrameIndex 未消除\n";
    return MCOperand();
  default:
    errs() << "[QISWave] 未知操作数类型: " << MO.getType() << "\n";
    return MCOperand();
  }
}

// ═══════════════════════════════════════════════════════════
// 立即数
// ═══════════════════════════════════════════════════════════

MCOperand QISWaveMCInstLower::lowerImmediate(const MachineOperand &MO,
                                                int64_t Offset) {
  int64_t Val = MO.getImm() + Offset;
  return MCOperand::createImm(Val);
}

// ═══════════════════════════════════════════════════════════
// 全局地址 → 符号表达式
// ═══════════════════════════════════════════════════════════

MCSymbol *
QISWaveMCInstLower::GetSymbolFromOperand(const MachineOperand &MO) const {
  const MachineFunction &MF = *MO.getParent()->getParent()->getParent();
  Mangler &Mang = AsmPrinter_->Mang;
  const GlobalValue *GV = MO.getGlobal();
  if (!GV) {
    errs() << "[QISWave] 非 GlobalValue 操作数\n";
    return nullptr;
  }
  return Mang.getSymbol(GV);
}

MCOperand QISWaveMCInstLower::lowerGlobalAddress(const MachineOperand &MO,
                                                    int64_t Offset) {
  MCSymbol *Sym = GetSymbolFromOperand(MO);
  if (!Sym) return MCOperand();

  const MCExpr *Expr = MCSymbolRefExpr::create(Sym, getContext());
  if (Offset != 0) {
    Expr = MCBinaryExpr::createAdd(Expr,
                                     MCConstantExpr::create(Offset, getContext()),
                                     getContext());
  }
  return MCOperand::createExpr(Expr);
}

// ═══════════════════════════════════════════════════════════
// 块地址
// ═══════════════════════════════════════════════════════════

MCOperand QISWaveMCInstLower::lowerBlockAddress(const MachineOperand &MO,
                                                  int64_t Offset) {
  if (MO.getType() == MachineOperand::MO_MachineBasicBlock) {
    const MachineBasicBlock *MBB = MO.getMBB();
    MCSymbol *Sym = AsmPrinter_->MBB->getSymbol();
    const MCExpr *Expr = MCSymbolRefExpr::create(Sym, getContext());
    if (Offset != 0) {
      Expr = MCBinaryExpr::createAdd(Expr,
                                       MCConstantExpr::create(Offset, getContext()),
                                       getContext());
    }
    return MCOperand::createExpr(Expr);
  }
  // BlockAddress
  const BlockAddress *BA = MO.getBlockAddress();
  MCSymbol *Sym = AsmPrinter_->GetBlockAddressSymbol(BA);
  const MCExpr *Expr = MCSymbolRefExpr::create(Sym, getContext());
  if (Offset != 0) {
    Expr = MCBinaryExpr::createAdd(Expr,
                                     MCConstantExpr::create(Offset, getContext()),
                                     getContext());
  }
  return MCOperand::createExpr(Expr);
}

// ═══════════════════════════════════════════════════════════
// Jump table
// ═══════════════════════════════════════════════════════════

MCOperand QISWaveMCInstLower::lowerJumpTable(const MachineOperand &MO,
                                                int64_t Offset) {
  const MachineFunction &MF = *MO.getParent()->getParent()->getParent();
  MachineJumpTableInfo *MJTI = MF.getJumpTableInfo();
  unsigned Idx = MO.getIndex();
  MCSymbol *Sym = AsmPrinter_->GetJTISymbol(Idx, MJTI->getEntrySize(Idx));
  const MCExpr *Expr = MCSymbolRefExpr::create(Sym, getContext());
  if (Offset != 0) {
    Expr = MCBinaryExpr::createAdd(Expr,
                                     MCConstantExpr::create(Offset, getContext()),
                                     getContext());
  }
  return MCOperand::createExpr(Expr);
}

// ═══════════════════════════════════════════════════════════
// Constant pool
// ═══════════════════════════════════════════════════════════

MCOperand QISWaveMCInstLower::lowerConstantPool(const MachineOperand &MO,
                                                  int64_t Offset) {
  const MachineFunction &MF = *MO.getParent()->getParent()->getParent();
  const ConstantPoolInfo *CPI = MF.getConstantPool();
  unsigned Idx = MO.getIndex();
  MCSymbol *Sym = AsmPrinter_->GetCPISymbol(Idx);
  const MCExpr *Expr = MCSymbolRefExpr::create(Sym, getContext());
  if (Offset != 0) {
    Expr = MCBinaryExpr::createAdd(Expr,
                                     MCConstantExpr::create(Offset, getContext()),
                                     getContext());
  }
  return MCOperand::createExpr(Expr);
}

// ═══════════════════════════════════════════════════════════
// 外部符号
// ═══════════════════════════════════════════════════════════

MCOperand QISWaveMCInstLower::lowerExternalSymbol(const MachineOperand &MO,
                                                     int64_t Offset) {
  MCSymbol *Sym = AsmPrinter_->GetExternalSymbolSymbol(MO.getSymbolName());
  const MCExpr *Expr = MCSymbolRefExpr::create(Sym, getContext());
  if (Offset != 0) {
    Expr = MCBinaryExpr::createAdd(Expr,
                                     MCConstantExpr::create(Offset, getContext()),
                                     getContext());
  }
  return MCOperand::createExpr(Expr);
}

// ═══════════════════════════════════════════════════════════
// 寄存器名生成
// ═══════════════════════════════════════════════════════════

std::string QISWaveMCInstLower::createQISRegName(Register VirtReg,
                                                   const MachineRegisterInfo &MRI) {
  const TargetRegisterClass *RC = MRI.getRegClass(VirtReg);
  if (RC->getID() == QISWave::GPRRegClassID) {
    return "r" + std::to_string(VirtReg.virtRegIndex());
  } else if (RC->getID() == QISWave::PSIRegClassID) {
    return "p" + std::to_string(VirtReg.virtRegIndex());
  } else if (RC->getID() == QISWave::ACCRegClassID) {
    return "acc";
  }
  return "v" + std::to_string(VirtReg.virtRegIndex());
}

void QISWaveMCInstLower::AppendAddress(MCInst &Inst, const MCOperand &Op) {
  Inst.addOperand(Op);
}
