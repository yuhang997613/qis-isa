//===- QISWaveRegisterInfo.h - QISWave Register Information -*- C++ -*-===//
//
// 寄存器消除 + 索引规则 + Phase 4 RegAlloc Hint Hook
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVEREGISTERINFO_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVEREGISTERINFO_H

#include "llvm/ADT/SmallVector.h"
#include "llvm/CodeGen/TargetRegisterInfo.h"

namespace llvm {

struct QISWaveRegisterInfo : public TargetRegisterInfo {
  QISWaveRegisterInfo(const QISWaveSubtarget &STI);

  // ── 帧消除 (FP/SP 引用 → 实际寄存器) ──
  bool requiresFrameIndexScavenging(const MachineFunction &MF) const override {
    return false;  // QISWave 有充裕的 GPR
  }

  bool requiresRegisterScavenging(const MachineFunction &MF) const override {
    return true;  // 复杂 lowering 可能需要临时
  }

  const MCPhysReg *getCalleeSavedRegs(const MachineFunction *MF) const override;

  const uint32_t *getCallPreservedMask(const MachineFunction *MF,
                                       CallingConv::ID CC) const override;

  // ── Frame 消除 ──
  void eliminateFrameIndex(MachineBasicBlock::iterator II,
                           int SPAdj, unsigned FIOperandNum,
                           RegScavenger *RS = nullptr) const override;

  unsigned getFrameRegister(const MachineFunction &MF) const override {
    return QISWave::R8;  // s0 / fp
  }

  // ═══════════════════════════════════════════════════════════
  // Phase 4: RegAlloc Hint Hook
  // ═══════════════════════════════════════════════════════════
  //
  // 告诉 LLVM RegAllocGreedy 哪些物理寄存器是某个虚拟寄存器的
  // 首选 hint. 实际生产代码中, LLVM 的 RegAllocGreedy 会调用此方法.
  //
  // QISWave 策略:
  //   - PSI 虚拟寄存器: 优先 P0/P1/P2 (低编号, 高频对)
  //   - ACC 虚拟寄存器: 只能 ACC
  //   - GPR 虚拟寄存器: 根据 calling convention 决定
  //     * 参数传递: R10-R17
  //     * 返回值: R10 (i32) / ACC (i64)
  //     * 短寿命: R0-R7 (caller-saved)
  //     * 长寿命: R8-R15 (callee-saved)

  /// 返回虚拟寄存器的 hint 列表
  /// 返回: 添加到 OutHints 的 hint 数量
  unsigned getRegAllocationHints(unsigned VirtReg,
                                  SmallVectorImpl<MCPhysReg> &OutHints,
                                  const MachineFunction &MF) const {
    OutHints.clear();
    const MachineRegisterInfo &MRI = MF.getRegInfo();
    const TargetRegisterClass *RC = MRI.getRegClass(VirtReg);

    if (!RC) return 0;

    unsigned ClassID = RC->getID();
    unsigned Count = 0;

    if (ClassID == QISWave::PSIRegClassID) {
      // PSI 优先 P0/P1/P2
      OutHints.push_back(QISWave::P0);
      OutHints.push_back(QISWave::P1);
      OutHints.push_back(QISWave::P2);
      Count = 3;
    } else if (ClassID == QISWave::ACCRegClassID) {
      // ACC 只能 ACC
      OutHints.push_back(QISWave::ACC);
      Count = 1;
    } else if (ClassID == QISWave::GPRRegClassID) {
      // GPR: 根据函数签名提示
      // 简化: 给一个 caller-saved hint
      OutHints.push_back(QISWave::R10);  // 第一个参数/返回值寄存器
      OutHints.push_back(QISWave::R11);
      Count = 2;
    }

    return Count;
  }
};

} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVEREGISTERINFO_H
