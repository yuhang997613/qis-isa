//===- QISWaveRegisterInfo.cpp - QISWave Register Information Implementation -*- C++ -*-===//
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWaveRegisterInfo.h"
#include "QISWaveFrameLowering.h"
#include "QISWaveInstrInfo.h"
#include "QISWaveSubtarget.h"

#include "llvm/ADT/APInt.h"
#include "llvm/ADT/ArrayRef.h"
#include "llvm/CodeGen/MachineBasicBlock.h"
#include "llvm/CodeGen/MachineFrameInfo.h"
#include "llvm/CodeGen/MachineFunction.h"
#include "llvm/CodeGen/MachineInstrBuilder.h"
#include "llvm/CodeGen/RegisterScavenging.h"
#include "llvm/CodeGen/TargetFrameLowering.h"
#include "llvm/IR/DebugLoc.h"
#include "llvm/MC/MCRegisterInfo.h"
#include "llvm/Support/ErrorHandling.h"

using namespace llvm;

QISWaveRegisterInfo::QISWaveRegisterInfo(const QISWaveSubtarget &STI)
    : TargetRegisterInfo(getRegisterInfo(), getSubRegIndexTable(),
                          getRegUnitLaneMasks(), STI.getRegisterInfo()) {}

const MCPhysReg *QISWaveRegisterInfo::getCalleeSavedRegs(
    const MachineFunction *MF) const {
  // 静态数组 (CSR_QISWave)
  static const MCPhysReg CalleeSaved[] = {
    QISWave::R8,  QISWave::R9,
    QISWave::R10, QISWave::R11, QISWave::R12, QISWave::R13,
    QISWave::R14, QISWave::R15,
    0
  };
  return CalleeSaved;
}

const uint32_t *QISWaveRegisterInfo::getCallPreservedMask(
    const MachineFunction *MF, CallingConv::ID CC) const {
  return QISWaveCSR_SaveList;  // 自动生成
}

void QISWaveRegisterInfo::eliminateFrameIndex(MachineBasicBlock::iterator II,
                                              int SPAdj, unsigned FIOperandNum,
                                              RegScavenger *RS) const {
  MachineInstr &MI = *II;
  MachineFunction &MF = *MI.getParent()->getParent();
  const QISWaveFrameLowering &TFL = *MF.getSubtarget<QISWaveSubtarget>().getFrameLowering();
  DebugLoc DL = MI.getDebugLoc();

  int FrameIndex = MI.getOperand(FIOperandNum).getIndex();
  int64_t Offset = TFL.getFrameIndexReference(MF, FrameIndex, /*FrameReg=*/(unsigned &)*(uint32_t *)nullptr);
  // 简单化: 直接用 FP 寄存器
  unsigned FrameReg = QISWave::R8;

  // 替换为: 寄存器 + 偏移
  if (Offset == 0) {
    MI.getOperand(FIOperandNum).ChangeToRegister(FrameReg, false);
  } else {
    // 用 ADDI 修正
    MI.getOperand(FIOperandNum).ChangeToImmediate(Offset);
  }
}
