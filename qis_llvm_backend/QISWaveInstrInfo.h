//===- QISWaveInstrInfo.h - QISWave Instruction Information -*- C++ -*-===//
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVEINSTRINFO_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVEINSTRINFO_H

#include "QISWaveRegisterInfo.h"
#include "llvm/CodeGen/TargetInstrInfo.h"

namespace llvm {

class QISWaveSubtarget;

class QISWaveInstrInfo : public TargetInstrInfo {
public:
  QISWaveInstrInfo(const QISWaveSubtarget &STI);

  // ── 拷贝与粘贴 ──
  void copyPhysReg(MachineBasicBlock &MBB, MachineBasicBlock::iterator MI,
                   const DebugLoc &DL, MCRegister DestReg,
                   MCRegister SrcReg, bool KillSrc) const override;

  // ── Store 折叠 ──
  void storeRegToStackSlot(MachineBasicBlock &MBB,
                           MachineBasicBlock::iterator MBBI,
                           Register SrcReg, bool isKill, int FrameIndex,
                           const TargetRegisterClass *RC,
                           const TargetRegisterInfo *TRI) const override;

  void loadRegFromStackSlot(MachineBasicBlock &MBB,
                            MachineBasicBlock::iterator MBBI,
                            Register DestReg, int FrameIndex,
                            const TargetRegisterClass *RC,
                            const TargetRegisterInfo *TRI) const override;

  // ── 分析 ──
  unsigned getInstSizeInBytes(const MachineInstr &MI) const override;

  // ── 分支分析 ──
  bool analyzeBranch(MachineBasicBlock &MBB, MachineBasicBlock *&TBB,
                     MachineBasicBlock *&FBB,
                     SmallVectorImpl<MachineOperand> &Cond,
                     bool AllowModify) const override;

  unsigned insertBranch(MachineBasicBlock &MBB, MachineBasicBlock *TBB,
                        MachineBasicBlock *FBB, ArrayRef<MachineOperand> Cond,
                        const DebugLoc &DL, int *BytesAdded = nullptr) const override;

  unsigned removeBranch(MachineBasicBlock &MBB,
                        int *BytesRemoved = nullptr) const override;

  void insertIndirectBranch(MachineBasicBlock &MBB,
                            MachineBasicBlock *NewDestBB,
                            const DebugLoc &DL, int64_t BrOffset,
                            RegScavenger *RS) const override;

  bool reverseBranchCondition(SmallVectorImpl<MachineOperand> &Cond) const override;

  // ── 反向分析 ──
  MachineFunctionInfo *createDefaultMachineFunctionInfo(
      const Function &F, const TargetSubtargetInfo *STI) const override;

  // ── getRegisterInfo ──
  const QISWaveRegisterInfo &getRegisterInfo() const {
    return RI;
  }

private:
  const QISWaveRegisterInfo RI;
};

} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVEINSTRINFO_H
