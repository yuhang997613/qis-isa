//===- QISWaveTargetMachine.h - QISWave TargetMachine Interface -*- C++ -*-===//
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVETARGETMACHINE_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVETARGETMACHINE_H

#include "QISWaveSubtarget.h"
#include "llvm/Target/TargetMachine.h"

namespace llvm {

class QISWaveTargetMachine : public LLVMTargetMachine {
  QISWaveSubtarget Subtarget;

public:
  QISWaveTargetMachine(const Target &T, const Triple &TT, StringRef CPU,
                       StringRef FS, const TargetOptions &Options,
                       Optional<Reloc::Model> RM,
                       Optional<CodeModel::Model> CM, CodeGenOptLevel OL,
                       bool JIT);

  const QISWaveSubtarget *getSubtargetImpl(const Function &F) const override;

  // ── 关键方法 ──
  TargetTransformInfo getTargetTransformInfo(const Function &F) override;
  TargetLoweringObjectFile *getObjFileLowering() const override;
  TargetPassConfig *createPassConfig(PassManagerBase &PM) override;
};

} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVETARGETMACHINE_H
