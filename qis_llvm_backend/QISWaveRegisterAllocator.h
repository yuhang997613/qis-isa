//===- QISWaveRegisterAllocator.h - QISWave RegAlloc -*- C++ -*-===//
//
// QISWave 自定义寄存器分配器
// 基于 LLVM RegAllocBase 框架, 加入 QIS 特定 hint 和 PSI/ACC 优化策略
//
// Phase 4: 寄存器分配
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVEREGISTERALLOCATOR_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVEREGISTERALLOCATOR_H

#include "llvm/ADT/BitVector.h"
#include "llvm/ADT/DenseMap.h"
#include "llvm/ADT/IndexedMap.h"
#include "llvm/ADT/MapVector.h"
#include "llvm/ADT/SetVector.h"
#include "llvm/ADT/SmallPtrSet.h"
#include "llvm/ADT/SmallVector.h"
#include "llvm/CodeGen/LiveInterval.h"
#include "llvm/CodeGen/LiveIntervals.h"
#include "llvm/CodeGen/MachineBasicBlock.h"
#include "llvm/CodeGen/MachineFunction.h"
#include "llvm/CodeGen/MachineFunctionPass.h"
#include "llvm/CodeGen/MachineInstr.h"
#include "llvm/CodeGen/MachineRegisterInfo.h"
#include "llvm/CodeGen/RegisterClassInfo.h"
#include "llvm/CodeGen/TargetRegisterInfo.h"
#include "llvm/Support/Compiler.h"
#include "llvm/Support/Debug.h"
#include "llvm/Support/raw_ostream.h"

#include <algorithm>
#include <memory>
#include <queue>
#include <vector>

namespace llvm {

// ── Forward declarations ──
class QISWaveSubtarget;
class QISWaveRegisterInfo;
class QISWaveInstrInfo;

// ═══════════════════════════════════════════════════════════
// RegClass 类别 — QIS 特有的分类
// ═══════════════════════════════════════════════════════════

enum class QISRegClass {
  GPR,     // 32 × 32-bit 通用寄存器, 充裕
  PSI,     // 16 × 16-bit 复数寄存器, 紧缺
  ACC,     // 1  × 64-bit 累加器, 唯一
  Unknown
};

// ═══════════════════════════════════════════════════════════
// Spill 统计
// ═══════════════════════════════════════════════════════════

struct QISWaveSpillStats {
  unsigned NumSpillGPR = 0;        // GPR spill 次数
  unsigned NumSpillPSI = 0;        // PSI spill 次数
  unsigned NumSpillACC = 0;        // ACC spill 次数 (理想 0)
  unsigned NumSpillSlots = 0;      // 总 stack slot 数
  unsigned NumHintHits = 0;        // hint 命中次数
  unsigned NumHintMisses = 0;      // hint 失败次数
  unsigned NumSplits = 0;          // live range 分裂次数
  unsigned NumCopiesFolded = 0;    // 拷贝合并次数
  unsigned NumHints = 0;           // 传播 hint 总数

  void reset() {
    NumSpillGPR = NumSpillPSI = NumSpillACC = 0;
    NumSpillSlots = NumHintHits = NumHintMisses = 0;
    NumSplits = NumCopiesFolded = NumHints = 0;
  }

  unsigned totalSpills() const {
    return NumSpillGPR + NumSpillPSI + NumSpillACC;
  }
};

// ═══════════════════════════════════════════════════════════
// 候选寄存器 — 分配决策单元
// ═══════════════════════════════════════════════════════════

struct QISWaveRegCandidate {
  Register PhysReg;
  float Weight = 0.0f;       // 综合权重
  int NumAvail = 0;          // 可用次数
  int NumUses = 0;           // 估计使用次数
  float SpillCost = 0.0f;    // 估计 spill 成本

  QISWaveRegCandidate() = default;
  QISWaveRegCandidate(Register R) : PhysReg(R) {}
};

// ═══════════════════════════════════════════════════════════
// QISWaveRegisterAllocator — 主类
// ═══════════════════════════════════════════════════════════

class QISWaveRegisterAllocator {
public:
  QISWaveRegisterAllocator(MachineFunction &MF,
                            const QISWaveRegisterInfo &TRI,
                            const QISWaveInstrInfo  &TII,
                            const QISWaveSubtarget  &STI);

  /// 主入口: 执行寄存器分配
  bool allocate();

  // ── 访问器 ──
  const QISWaveSpillStats &stats() const { return Stats; }
  QISWaveSpillStats &stats() { return Stats; }

  // ── 分类工具 ──
  static QISRegClass classifyRegClass(const TargetRegisterClass *RC);
  static QISRegClass classifyVirtReg(Register VirtReg,
                                      const MachineRegisterInfo &MRI);

private:
  // ── 阶段 ──
  void buildLiveIntervals();
  void propagateHints();
  bool assignRegisters();
  void spillAndSplit();

  // ── 决策 ──
  Register selectRegisterForVirtReg(LiveInterval &LI);
  bool tryHint(LiveInterval &LI, Register Hint);
  bool canSpillToSubReg(Register VirtReg, const TargetRegisterClass *RC);

  // ── Hint 收集 ──
  void collectHintsFromCopy(MachineInstr &MI);
  void collectHintsFromArg(Register VirtReg, Register PhysReg);
  void collectHintsFromDef(MachineInstr &MI);

  // ── 优先级 ──
  float computePriority(LiveInterval &LI) const;

  // ── 候选评估 ──
  QISWaveRegCandidate evaluateCandidate(Register PhysReg, LiveInterval &LI);
  QISWaveRegCandidate selectBestCandidate(SmallVectorImpl<QISWaveRegCandidate> &Candidates);

  // ── Spill 决策 ──
  Register selectSpillCandidate(SmallVectorImpl<LiveInterval *> &Active,
                                 LiveInterval &Current);
  bool canUseSubRegSpill(LiveInterval &LI);

  // ── 统计 ──
  void recordSpill(QISRegClass RC);

  // ── 数据成员 ──
  MachineFunction               &MF;
  const QISWaveRegisterInfo     &TRI;
  const QISWaveInstrInfo        &TII;
  const QISWaveSubtarget        &STI;
  MachineRegisterInfo           &MRI;
  const TargetRegisterInfo      &TRI_Base;
  LiveIntervals                  *LIS = nullptr;

  /// 候选分配
  MapVector<Register, Register> VirtToPhys;        // vreg → preg
  DenseMap<Register, Register>   VirtToHint;        // vreg → hint
  DenseSet<Register>             SpilledVirtRegs;   // 已 spill

  /// Live interval 排序队列
  std::vector<LiveInterval *> SortedLIs;

  /// Hint 列表 (vreg → 多个 hint)
  DenseMap<Register, SmallVector<Register, 4>> RegHints;

  /// 物理寄存器使用情况
  BitVector GPRUsed;
  BitVector PSIUsed;
  BitVector ACCUsed;
  bool      ACCInUse = false;

  /// 统计
  QISWaveSpillStats Stats;

  /// 调试
  bool Verbose = false;
};

// ═══════════════════════════════════════════════════════════
// QISWaveRegAllocStats — 输出报告
// ═══════════════════════════════════════════════════════════

class QISWaveRegAllocStats {
public:
  static void printReport(const QISWaveSpillStats &Stats,
                           const MachineFunction &MF,
                           raw_ostream &OS);

  static std::string toJSON(const QISWaveSpillStats &Stats,
                             const MachineFunction &MF);
};

} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVEREGISTERALLOCATOR_H
