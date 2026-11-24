//===- QISWaveTargetMachine.cpp - QISWave Target Machine Implementation -*- C++ -*-===//
//
// TargetMachine 顶层注册 + Pass 实例化
// Phase 4 新增: 寄存器分配策略 hook
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWave.h"
#include "QISWaveISelLowering.h"
#include "QISWaveInstrInfo.h"
#include "QISWaveMachineFunctionInfo.h"
#include "QISWaveRegisterAllocator.h"
#include "QISWaveRegisterInfo.h"
#include "QISWaveSubtarget.h"
#include "QISWaveTargetMachine.h"

#include "llvm/CodeGen/MachineFunction.h"
#include "llvm/CodeGen/Passes.h"
#include "llvm/CodeGen/RegAllocRegistry.h"
#include "llvm/CodeGen/TargetPassConfig.h"
#include "llvm/IR/LegacyPassManager.h"
#include "llvm/MC/TargetRegistry.h"
#include "llvm/Support/Compiler.h"

using namespace llvm;

extern "C" void LLVMInitializeQISWaveTarget() {
  RegisterTargetMachine<QISWaveTargetMachine> X(
      getTheQISWaveTarget());
}

// ── TargetMachine ──
QISWaveTargetMachine::QISWaveTargetMachine(const Target &T, const Triple &TT,
                                           StringRef CPU, StringRef FS,
                                           const TargetOptions &Options,
                                           Optional<Reloc::Model> RM,
                                           Optional<CodeModel::Model> CM,
                                           CodeGenOptLevel OL, bool JIT)
    : LLVMTargetMachine(T, TT, CPU, FS, Options, RM, CM, OL, JIT),
      Subtarget(TT, CPU, FS, *this) {}

// ── 子目标访问 ──
const QISWaveSubtarget *
QISWaveTargetMachine::getSubtargetImpl(const Function &F) const {
  return &Subtarget;
}

// ── 关键 lower 与 instrinfo ──
TargetLoweringObjectFile *
QISWaveTargetMachine::getObjFileLowering() const {
  return new TargetLoweringObjectFileELF();
}

TargetTransformInfo
QISWaveTargetMachine::getTargetTransformInfo(const Function &F) {
  return TargetTransformInfo(QISWaveTTIImpl(*this, F));
}

// ═══════════════════════════════════════════════════════════
// Phase 4: QISWave RegAlloc Integration
// ═══════════════════════════════════════════════════════════
//
// 在 LLVM RegAlloc 框架中, 通过以下方式集成 QISWave 策略:
//
//   1. QISWaveRegisterInfo 提供 hint hook (getRegAllocationHints)
//   2. QISWaveTargetMachine 注册 RegAlloc 创建函数
//   3. QISWavePassConfig 在 addRegAssignPass 时选择 fast/good
//
// 实际生产中, 我们使用 LLVM 自带的 RegAllocGreedy,
// 并通过 TargetRegisterInfo 的 hook 注入 QIS 特定策略.
// 这里的 QISWaveRegisterAllocator 提供了:
//   - 优先级评估 (PSI 优先, ACC 唯一)
//   - Hint 传播 (copy 源/目的, 调用参数)
//   - Spill 决策 (PSI → GPR subreg)
//   - 统计报告 (GPR/PSI/ACC spill 计数)
//
// 这里我们不直接替代 LLVM 的分配器, 而是通过 hook 增强.

namespace {

/// QISWave MachineFunctionPass: 调用 QISWaveRegisterAllocator 做 hint 注入
class QISWaveRegAllocPass : public MachineFunctionPass {
public:
  static char ID;
  QISWaveRegAllocPass() : MachineFunctionPass(ID) {}

  StringRef getPassName() const override {
    return "QISWave Register Allocation Strategy";
  }

  bool runOnMachineFunction(MachineFunction &MF) override {
    if (MF.getTarget().getName() != "qiswave") return false;

    auto &STI = MF.getSubtarget<QISWaveSubtarget>();
    const auto &TRI = *STI.getRegisterInfo();
    const auto &TII = *STI.getInstrInfo();

    QISWaveRegisterAllocator Allocator(MF, *static_cast<const QISWaveRegisterInfo *>(&TRI), TII, STI);
    Allocator.allocate();

    // 记录统计
    auto &Stats = Allocator.stats();
    if (Stats.totalSpills() > 0) {
      errs() << "[QISRegAlloc] " << MF.getName()
             << " spills: GPR=" << Stats.NumSpillGPR
             << " PSI=" << Stats.NumSpillPSI
             << " ACC=" << Stats.NumSpillACC
             << " hint_hits=" << Stats.NumHintHits << "\n";
    }

    return false;  // 真正的替换交给 RegAllocGreedy
  }
};

char QISWaveRegAllocPass::ID = 0;
} // anonymous namespace

// ── Pass 配置 ──
namespace {

class QISWavePassConfig : public TargetPassConfig {
public:
  QISWavePassConfig(QISWaveTargetMachine &TM, PassManagerBase &PM)
      : TargetPassConfig(TM, PM) {}

  QISWaveTargetMachine &getQISWaveTargetMachine() const {
    return getTM<QISWaveTargetMachine>();
  }

  void addInstSelector() override {
    addPass(createQISWaveISelDag(*this, getOptLevel()));
  }

  /// Phase 4: 在寄存器分配前注入 QISWave 策略
  void addRegAssignPass() override {
    // 先添加 QISWave 特定的 hint 注入 pass
    addPass(new QISWaveRegAllocPass());

    // 然后让 LLVM 框架使用 RegAllocGreedy
    TargetPassConfig::addRegAssignPass();
  }

  void addPreEmitPass() override {
    addPass(&BranchRelaxationPassID);
  }
};

} // anonymous namespace

TargetPassConfig *QISWaveTargetMachine::createPassConfig(PassManagerBase &PM) {
  return new QISWavePassConfig(*this, PM);
}
