//===- QISWaveFrameLowering.cpp - QISWave Frame Implementation -*- C++ -*-===//
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWaveFrameLowering.h"
#include "QISWaveInstrInfo.h"
#include "QISWaveMachineFunctionInfo.h"
#include "QISWaveRegisterInfo.h"
#include "QISWaveSubtarget.h"

#include "llvm/CodeGen/MachineFrameInfo.h"
#include "llvm/CodeGen/MachineFunction.h"
#include "llvm/CodeGen/MachineInstrBuilder.h"
#include "llvm/CodeGen/MachineModuleInfo.h"
#include "llvm/CodeGen/MachineRegisterInfo.h"
#include "llvm/MC/MCDwarf.h"

using namespace llvm;

MachineBasicBlock::iterator
QISWaveFrameLowering::eliminateCallFramePseudoInstr(MachineFunction &MF,
                                                    MachineBasicBlock &MBB,
                                                    MachineBasicBlock::iterator I) const {
  // ADJSP/ADJCALLSTACK 展开: sp -= amt
  unsigned Opc = I->getOpcode();
  if (Opc == QISWave::ADJCALLSTACKDOWN || Opc == QISWave::ADJCALLSTACKUP) {
    MachineInstr &MI = *I;
    int64_t Amount = MI.getOperand(0).getImm();
    if (Opc == QISWave::ADJCALLSTACKDOWN) {
      BuildMI(MBB, I, MI.getDebugLoc(),
              SubtargetInfo.getInstrInfo()->get(QISWave::SUB),
              QISWave::R2)
          .addReg(QISWave::R2)
          .addReg(QISWave::R2);
    } else {
      BuildMI(MBB, I, MI.getDebugLoc(),
              SubtargetInfo.getInstrInfo()->get(QISWave::ADD),
              QISWave::R2)
          .addReg(QISWave::R2)
          .addReg(QISWave::R2);
    }
  }
  return MBB.erase(I);
}

int QISWaveFrameLowering::getFrameIndexReference(const MachineFunction &MF,
                                                 int FI, unsigned &FrameReg) const {
  // QISWave 始终使用 FP (R8 / s0) 作为帧指针
  FrameReg = QISWave::R8;
  return MF.getFrameInfo().getObjectOffset(FI);
}

int64_t QISWaveFrameLowering::getNonLeafProcStackOffset(const MachineFunction &MF) const {
  // 非叶子函数栈偏移 (ra + s0..s7 + locals)
  return 8 * 4;  // 32 字节
}
