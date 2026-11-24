//===- QISWaveInstrInfo.cpp - QISWave Instruction Information Implementation -*- C++ -*-===//
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWaveInstrInfo.h"
#include "QISWaveMachineFunctionInfo.h"
#include "QISWaveSubtarget.h"

#include "llvm/ADT/STLExtras.h"
#include "llvm/CodeGen/MachineConstantPool.h"
#include "llvm/CodeGen/MachineFunction.h"
#include "llvm/CodeGen/MachineInstrBuilder.h"
#include "llvm/CodeGen/MachineRegisterInfo.h"
#include "llvm/Support/ErrorHandling.h"

using namespace llvm;

QISWaveInstrInfo::QISWaveInstrInfo(const QISWaveSubtarget &STI)
    : TargetInstrInfo(STI.getInstrItineraryData()),
      RI(STI.getRegisterInfo()) {
}

void QISWaveInstrInfo::copyPhysReg(MachineBasicBlock &MBB,
                                    MachineBasicBlock::iterator MI,
                                    const DebugLoc &DL, MCRegister DestReg,
                                    MCRegister SrcReg, bool KillSrc) const {
  // GPR → GPR: 用 ADD rd, rs, zero
  if (QISWave::GPRRegClass.contains(DestReg) &&
      QISWave::GPRRegClass.contains(SrcReg)) {
    BuildMI(MBB, MI, DL, get(QISWave::ADD), DestReg)
        .addReg(SrcReg, getKillRegState(KillSrc))
        .addReg(QISWave::R0);
    return;
  }
  // PSI → PSI: 用 WCONV
  if (QISWave::PSIRegClass.contains(DestReg) &&
      QISWave::PSIRegClass.contains(SrcReg)) {
    BuildMI(MBB, MI, DL, get(QISWave::WCONV_RR), DestReg)
        .addReg(SrcReg, getKillRegState(KillSrc))
        .addReg(SrcReg, getKillRegState(KillSrc));
    return;
  }
  // GPR → PSI: 走 COPY_TO_PSI 伪指令 (DAG 阶段会展开)
  if (QISWave::PSIRegClass.contains(DestReg) &&
      QISWave::GPRRegClass.contains(SrcReg)) {
    BuildMI(MBB, MI, DL, get(QISWave::COPY_TO_PSI), DestReg)
        .addReg(SrcReg, getKillRegState(KillSrc));
    return;
  }
  // PSI → GPR: 走 COPY_FROM_PSI
  if (QISWave::GPRRegClass.contains(DestReg) &&
      QISWave::PSIRegClass.contains(SrcReg)) {
    BuildMI(MBB, MI, DL, get(QISWave::COPY_FROM_PSI), DestReg)
        .addReg(SrcReg, getKillRegState(KillSrc));
    return;
  }
  errs() << "[QISWave] 无法复制: " << DestReg << " ← " << SrcReg << "\n";
}

void QISWaveInstrInfo::storeRegToStackSlot(MachineBasicBlock &MBB,
                                            MachineBasicBlock::iterator MBBI,
                                            Register SrcReg, bool isKill,
                                            int FrameIndex,
                                            const TargetRegisterClass *RC,
                                            const TargetRegisterInfo *TRI) const {
  DebugLoc DL;
  if (MBBI != MBB.end()) DL = MBBI->getDebugLoc();

  if (RC == &QISWave::GPRRegClass) {
    BuildMI(MBB, MBBI, DL, get(QISWave::SW))
        .addReg(SrcReg, getKillRegState(isKill))
        .addFrameIndex(FrameIndex)
        .addImm(0);
    return;
  }
  if (RC == &QISWave::PSIRegClass) {
    // PSI 16-bit → 用 SH
    BuildMI(MBB, MBBI, DL, get(QISWave::SH))
        .addReg(SrcReg, getKillRegState(isKill))
        .addFrameIndex(FrameIndex)
        .addImm(0);
    return;
  }
  llvm_unreachable("无法 store 该寄存器类");
}

void QISWaveInstrInfo::loadRegFromStackSlot(MachineBasicBlock &MBB,
                                             MachineBasicBlock::iterator MBBI,
                                             Register DestReg, int FrameIndex,
                                             const TargetRegisterClass *RC,
                                             const TargetRegisterInfo *TRI) const {
  DebugLoc DL;
  if (MBBI != MBB.end()) DL = MBBI->getDebugLoc();

  if (RC == &QISWave::GPRRegClass) {
    BuildMI(MBB, MBBI, DL, get(QISWave::LW), DestReg)
        .addFrameIndex(FrameIndex)
        .addImm(0);
    return;
  }
  if (RC == &QISWave::PSIRegClass) {
    BuildMI(MBB, MBBI, DL, get(QISWave::LH), DestReg)
        .addFrameIndex(FrameIndex)
        .addImm(0);
    return;
  }
  llvm_unreachable("无法 load 该寄存器类");
}

unsigned QISWaveInstrInfo::getInstSizeInBytes(const MachineInstr &MI) const {
  switch (MI.getOpcode()) {
  case QISWave::ADJCALLSTACKDOWN:
  case QISWave::ADJCALLSTACKUP:
  case QISWave::COPY:
    return 0;  // 伪指令
  default:
    return 4;  // 标准 32-bit
  }
}

// ── 分支分析 ──
bool QISWaveInstrInfo::analyzeBranch(MachineBasicBlock &MBB,
                                      MachineBasicBlock *&TBB,
                                      MachineBasicBlock *&FBB,
                                      SmallVectorImpl<MachineOperand> &Cond,
                                      bool AllowModify) const {
  TBB = FBB = nullptr;
  MachineBasicBlock::iterator I = MBB.end();
  if (I == MBB.begin()) return false;
  --I;
  while (I->isDebugInstr()) {
    if (I == MBB.begin()) return false;
    --I;
  }
  if (!I->isBranch()) return false;

  if (I->getOpcode() == QISWave::JAL) {
    // 无条件分支
    TBB = I->getOperand(0).getMBB();
    return false;
  }
  if (I->getOpcode() == QISWave::BEQ ||
      I->getOpcode() == QISWave::BNE ||
      I->getOpcode() == QISWave::BLT ||
      I->getOpcode() == QISWave::BGE) {
    // 条件分支
    Cond.push_back(I->getOperand(0));
    Cond.push_back(I->getOperand(1));
    Cond.push_back(I->getOperand(2));
    TBB = I->getOperand(3).getMBB();
    if (I != MBB.begin()) {
      --I;
      if (I->getOpcode() == QISWave::JAL) {
        FBB = I->getOperand(0).getMBB();
      }
    }
    return false;
  }
  return true;
}

unsigned QISWaveInstrInfo::insertBranch(MachineBasicBlock &MBB,
                                         MachineBasicBlock *TBB,
                                         MachineBasicBlock *FBB,
                                         ArrayRef<MachineOperand> Cond,
                                         const DebugLoc &DL,
                                         int *BytesAdded) const {
  if (BytesAdded) *BytesAdded = 0;
  if (Cond.empty()) {
    // 无条件跳转
    BuildMI(&MBB, DL, get(QISWave::JAL)).addMBB(TBB);
    if (BytesAdded) *BytesAdded += 4;
    return 1;
  }
  // 条件分支
  unsigned Opc = Cond[0].getImm();
  BuildMI(&MBB, DL, get(Opc))
      .addReg(Cond[1].getReg())
      .addReg(Cond[2].getReg())
      .addImm(Cond[3].getImm())
      .addMBB(TBB);
  if (BytesAdded) *BytesAdded += 4;
  if (FBB) {
    BuildMI(&MBB, DL, get(QISWave::JAL)).addMBB(FBB);
    if (BytesAdded) *BytesAdded += 4;
    return 2;
  }
  return 1;
}

unsigned QISWaveInstrInfo::removeBranch(MachineBasicBlock &MBB,
                                         int *BytesRemoved) const {
  if (BytesRemoved) *BytesRemoved = 0;
  MachineBasicBlock::iterator I = MBB.end();
  if (I == MBB.begin()) return 0;
  --I;
  while (I->isDebugInstr()) {
    if (I == MBB.begin()) return 0;
    --I;
  }
  if (I->getOpcode() != QISWave::JAL &&
      I->getOpcode() != QISWave::BEQ &&
      I->getOpcode() != QISWave::BNE) {
    return 0;
  }
  if (BytesRemoved) *BytesRemoved += 4;
  MBB.erase(I);
  if (I != MBB.begin()) {
    --I;
    if (I->getOpcode() == QISWave::JAL) {
      if (BytesRemoved) *BytesRemoved += 4;
      MBB.erase(I);
      return 2;
    }
  }
  return 1;
}

void QISWaveInstrInfo::insertIndirectBranch(MachineBasicBlock &MBB,
                                             MachineBasicBlock *NewDestBB,
                                             const DebugLoc &DL, int64_t BrOffset,
                                             RegScavenger *RS) const {
  // 用 JALR 跳转
  BuildMI(&MBB, DL, get(QISWave::JALR), QISWave::R0)
      .addReg(QISWave::R1)
      .addImm(0);
}

bool QISWaveInstrInfo::reverseBranchCondition(
    SmallVectorImpl<MachineOperand> &Cond) const {
  if (Cond.size() != 4) return true;
  switch (Cond[0].getImm()) {
  case QISWave::BEQ: Cond[0].setImm(QISWave::BNE); return false;
  case QISWave::BNE: Cond[0].setImm(QISWave::BEQ); return false;
  case QISWave::BLT: Cond[0].setImm(QISWave::BGE); return false;
  case QISWave::BGE: Cond[0].setImm(QISWave::BLT); return false;
  }
  return true;
}

MachineFunctionInfo *QISWaveInstrInfo::createDefaultMachineFunctionInfo(
    const Function &F, const TargetSubtargetInfo *STI) const {
  return new (F.getContext()) QISWaveMachineFunctionInfo(F, *this);
}
