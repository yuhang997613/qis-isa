//===- QISWaveMachineFunctionInfo.h - QISWave Machine Function Info -*- C++ -*-===//
//
// 机器函数级别信息: 栈大小、RA 偏移、eMRAM 位置
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVEMACHINEFUNCTIONINFO_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVEMACHINEFUNCTIONINFO_H

#include "llvm/CodeGen/MachineFunction.h"

namespace llvm {

class QISWaveInstrInfo;

class QISWaveMachineFunctionInfo : public MachineFunctionInfo {
public:
  QISWaveMachineFunctionInfo(const Function &F, const QISWaveInstrInfo &TII)
      : SRetReturnReg(0), GlobalBaseReg(0) {}

  // ── 扩展接口 ──
  int getRAOffset() const { return RAOffset; }
  void setRAOffset(int O) { RAOffset = O; }

  int getSRetReturnReg() const { return SRetReturnReg; }
  void setSRetReturnReg(int R) { SRetReturnReg = R; }

  int getGlobalBaseReg() const { return GlobalBaseReg; }
  void setGlobalBaseReg(int R) { GlobalBaseReg = R; }

  unsigned getNumStressors() const { return NumStressors; }
  void incrementNumStressors() { ++NumStressors; }

private:
  int RAOffset = 0;
  int SRetReturnReg = 0;
  int GlobalBaseReg = 0;
  unsigned NumStressors = 0;

  virtual void anchor();
};

} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVEMACHINEFUNCTIONINFO_H
