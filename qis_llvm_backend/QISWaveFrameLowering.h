//===- QISWaveFrameLowering.h - QISWave Frame Information -*- C++ -*-===//
//
// 栈帧布局 (16-byte 对齐, RA/FP/S0 区域)
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVEFRAMELOWERING_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVEFRAMELOWERING_H

#include "llvm/CodeGen/TargetFrameLowering.h"

namespace llvm {

class QISWaveSubtarget;

class QISWaveFrameLowering : public TargetFrameLowering {
public:
  explicit QISWaveFrameLowering(const Triple &TT)
      : TargetFrameLowering(TargetFrameLowering::StackGrowsDown,
                            Align(16), 0, Align(16)) {}

  // ── Prologue / Epilogue / Frame 偏移 ──
  void emitPrologue(MachineFunction &MF, MachineBasicBlock &MBB) const override {}
  void emitEpilogue(MachineFunction &MF, MachineBasicBlock &MBB) const override {}
  bool hasFP(const MachineFunction &MF) const override { return true; }
  bool hasReservedCallFrame(const MachineFunction &MF) const override { return false; }

  MachineBasicBlock::iterator
  eliminateCallFramePseudoInstr(MachineFunction &MF,
                                MachineBasicBlock &MBB,
                                MachineBasicBlock::iterator I) const override;

  int getFrameIndexReference(const MachineFunction &MF, int FI,
                             unsigned &FrameReg) const override;

  // ── 栈偏移计算 ──
  int64_t getNonLeafProcStackOffset(const MachineFunction &MF) const;
};

} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVEFRAMELOWERING_H
