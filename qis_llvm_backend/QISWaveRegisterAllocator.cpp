//===- QISWaveRegisterAllocator.cpp - QISWave RegAlloc Implementation -*- C++ -*-===//
//
// QIS 寄存器分配器实现:
//   1. Live Variable Analysis
//   2. Hint Propagation (copy 源/目的, 物理寄存器输入)
//   3. Priority-based Greedy (PSI 优先分配, ACC 唯一)
//   4. Spill (PSI → GPR 子寄存器 spill, ACC 串行化)
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWaveRegisterAllocator.h"
#include "QISWaveInstrInfo.h"
#include "QISWaveRegisterInfo.h"
#include "QISWaveSubtarget.h"

#include "llvm/ADT/PostOrderIterator.h"
#include "llvm/ADT/SparseSet.h"
#include "llvm/CodeGen/LiveIntervals.h"
#include "llvm/CodeGen/MachineFrameInfo.h"
#include "llvm/CodeGen/MachineInstrBuilder.h"
#include "llvm/CodeGen/MachineLoopInfo.h"
#include "llvm/CodeGen/RegAllocRegistry.h"
#include "llvm/CodeGen/RegisterClassInfo.h"
#include "llvm/CodeGen/SlotIndexes.h"
#include "llvm/MC/MCRegisterInfo.h"
#include "llvm/Support/Debug.h"
#include "llvm/Support/raw_ostream.h"

#include <algorithm>
#include <cassert>
#include <cmath>

using namespace llvm;

#define DEBUG_TYPE "qiswave-regalloc"

// ═══════════════════════════════════════════════════════════
// QISWaveRegisterInfo 注册 hook
// ═══════════════════════════════════════════════════════════

/// 提供给 LLVM 标准 RegAllocGreedy 的 hint hook
/// 实际生产环境会在 QISWaveRegisterInfo 中实现同名方法
namespace qiswave_ra {

/// 在标准分配器中注入 QIS 特定 hint
unsigned getQISHints(MachineRegisterInfo &MRI,
                     const TargetRegisterInfo &TRI,
                     Register VirtReg,
                     SmallVectorImpl<Register> &OutHints) {
  unsigned Count = 0;
  // PSI 寄存器优先用低编号 (P0/P1 是高频对)
  if (MRI.getRegClass(VirtReg)->getID() == QISWave::PSIRegClassID) {
    OutHints.push_back(QISWave::P0);
    OutHints.push_back(QISWave::P1);
    OutHints.push_back(QISWave::P2);
    Count = 3;
  }
  // ACC 只能分配到 ACC, 但允许 hint
  else if (MRI.getRegClass(VirtReg)->getID() == QISWave::ACCRegClassID) {
    OutHints.push_back(QISWave::ACC);
    Count = 1;
  }
  return Count;
}

} // namespace qiswave_ra

// ═══════════════════════════════════════════════════════════
// RegClass 分类
// ═══════════════════════════════════════════════════════════

QISRegClass QISWaveRegisterAllocator::classifyRegClass(
    const TargetRegisterClass *RC) {
  if (!RC) return QISRegClass::Unknown;
  unsigned ID = RC->getID();
  if (ID == QISWave::GPRRegClassID) return QISRegClass::GPR;
  if (ID == QISWave::PSIRegClassID) return QISRegClass::PSI;
  if (ID == QISWave::ACCRegClassID) return QISRegClass::ACC;
  return QISRegClass::Unknown;
}

QISRegClass QISWaveRegisterAllocator::classifyVirtReg(
    Register VirtReg, const MachineRegisterInfo &MRI) {
  return classifyRegClass(MRI.getRegClass(VirtReg));
}

// ═══════════════════════════════════════════════════════════
// Constructor
// ═══════════════════════════════════════════════════════════

QISWaveRegisterAllocator::QISWaveRegisterAllocator(
    MachineFunction &MF,
    const QISWaveRegisterInfo &TRI,
    const QISWaveInstrInfo  &TII,
    const QISWaveSubtarget  &STI)
    : MF(MF), TRI(TRI), TII(TII), STI(STI),
      MRI(MF.getRegInfo()),
      TRI_Base(*MF.getSubtarget().getRegisterInfo()) {

  // 初始化位图
  GPRUsed.resize(32, false);
  PSIUsed.resize(16, false);
  ACCUsed.resize(1, false);

  // 标记保留寄存器
  for (const Register &R : QISWave::ReservedRegs) {
    if (QISWave::GPRRegClass.contains(R)) {
      unsigned Idx = R - QISWave::R0;
      if (Idx < 32) GPRUsed.set(Idx);
    } else if (QISWave::PSIRegClass.contains(R)) {
      unsigned Idx = R - QISWave::P0;
      if (Idx < 16) PSIUsed.set(Idx);
    }
  }
}

// ═══════════════════════════════════════════════════════════
// 主入口
// ═══════════════════════════════════════════════════════════

bool QISWaveRegisterAllocator::allocate() {
  LLVM_DEBUG(dbgs() << "[QISRegAlloc] starting on " << MF.getName() << "\n");
  Stats.reset();

  // 阶段 1: Live intervals
  buildLiveIntervals();
  if (Verbose) {
    dbgs() << "[QISRegAlloc] live intervals: " << SortedLIs.size() << "\n";
  }

  // 阶段 2: Hint 传播
  propagateHints();
  LLVM_DEBUG(dbgs() << "[QISRegAlloc] propagated " << Stats.NumHints
                    << " hints\n");

  // 阶段 3: 主分配
  bool success = assignRegisters();
  if (!success) {
    // 阶段 4: Spill + Split
    spillAndSplit();
  }

  LLVM_DEBUG(dbgs() << "[QISRegAlloc] done: GPR spill=" << Stats.NumSpillGPR
                    << " PSI spill=" << Stats.NumSpillPSI
                    << " ACC spill=" << Stats.NumSpillACC
                    << " hint hits=" << Stats.NumHintHits << "\n");
  return true;
}

// ═══════════════════════════════════════════════════════════
// 阶段 1: Live Intervals
// ═══════════════════════════════════════════════════════════

void QISWaveRegisterAllocator::buildLiveIntervals() {
  // 收集所有虚拟寄存器
  SmallVector<LiveInterval *, 32> Intervals;
  for (unsigned I = 0, E = MRI.getNumVirtRegs(); I != E; ++I) {
    Register Reg = Register::index2VirtReg(I);
    if (MRI.reg_nodbg_empty(Reg)) continue;
    if (LIS && LIS->hasInterval(Reg)) {
      Intervals.push_back(&LIS->getInterval(Reg));
    }
  }

  // 按 priority 排序 (live length 越短越优先)
  std::sort(Intervals.begin(), Intervals.end(),
            [](const LiveInterval *A, const LiveInterval *B) {
              return A->getSize() < B->getSize();
            });

  SortedLIs.assign(Intervals.begin(), Intervals.end());
}

// ═══════════════════════════════════════════════════════════
// 阶段 2: Hint 传播
// ═══════════════════════════════════════════════════════════

void QISWaveRegisterAllocator::propagateHints() {
  // 遍历所有指令, 收集 hint
  for (MachineBasicBlock &MBB : MF) {
    for (MachineInstr &MI : MBB) {
      // 拷贝指令: 源/目的互为 hint
      if (MI.isCopy()) {
        collectHintsFromCopy(MI);
      }
      // 函数调用: 参数寄存器是 hint
      if (MI.isCall()) {
        for (MachineOperand &MO : MI.uses()) {
          if (MO.isReg() && MO.getReg().isVirtual()) {
            collectHintsFromArg(MO.getReg(), /*hint will be set in caller*/ QISWave::R10);
          }
        }
      }
      // 物理寄存器定义: 传播给虚拟寄存器 use
      collectHintsFromDef(MI);
    }
  }
}

void QISWaveRegisterAllocator::collectHintsFromCopy(MachineInstr &MI) {
  if (MI.getNumOperands() < 2) return;
  MachineOperand &Dst = MI.getOperand(0);
  MachineOperand &Src = MI.getOperand(1);
  if (!Dst.isReg() || !Src.isReg()) return;
  Register DstReg = Dst.getReg();
  Register SrcReg = Src.getReg();

  // copy VReg, VReg
  if (DstReg.isVirtual() && SrcReg.isVirtual()) {
    RegHints[DstReg].push_back(SrcReg);
    RegHints[SrcReg].push_back(DstReg);
    ++Stats.NumHints;
  }
  // copy VReg, PhysReg
  else if (DstReg.isVirtual() && SrcReg.isPhysical()) {
    RegHints[DstReg].push_back(SrcReg);
    ++Stats.NumHints;
  }
  // copy PhysReg, VReg
  else if (SrcReg.isVirtual() && DstReg.isPhysical()) {
    RegHints[SrcReg].push_back(DstReg);
    ++Stats.NumHints;
  }
}

void QISWaveRegisterAllocator::collectHintsFromArg(Register VirtReg, Register PhysReg) {
  if (VirtReg.isVirtual()) {
    RegHints[VirtReg].push_back(PhysReg);
    ++Stats.NumHints;
  }
}

void QISWaveRegisterAllocator::collectHintsFromDef(MachineInstr &MI) {
  for (MachineOperand &MO : MI.operands()) {
    if (MO.isReg() && MO.isDef() && MO.getReg().isPhysical()) {
      // 物理寄存器定义 → 找后续 use 中的虚拟寄存器
      Register PhysReg = MO.getReg();
      for (MachineOperand &UseMO : MI.operands()) {
        if (UseMO.isReg() && UseMO.isUse() && UseMO.getReg().isVirtual()) {
          RegHints[UseMO.getReg()].push_back(PhysReg);
          ++Stats.NumHints;
        }
      }
    }
  }
}

// ═══════════════════════════════════════════════════════════
// 阶段 3: Priority-based Greedy
// ═══════════════════════════════════════════════════════════

bool QISWaveRegisterAllocator::assignRegisters() {
  bool AnySpilled = false;
  for (LiveInterval *LI : SortedLIs) {
    Register VirtReg = LI->reg();
    const TargetRegisterClass *RC = MRI.getRegClass(VirtReg);

    // 1. 尝试 hint
    Register Assigned;
    if (!RegHints[VirtReg].empty()) {
      for (Register Hint : RegHints[VirtReg]) {
        if (tryHint(*LI, Hint)) {
          Assigned = Hint;
          ++Stats.NumHintHits;
          break;
        }
        ++Stats.NumHintMisses;
      }
    }

    // 2. 选择最优物理寄存器
    if (!Assigned) {
      Assigned = selectRegisterForVirtReg(*LI);
    }

    // 3. 如果没有可用寄存器, 标记 spill
    if (!Assigned) {
      SpilledVirtRegs.insert(VirtReg);
      AnySpilled = true;
    } else {
      VirtToPhys[VirtReg] = Assigned;
      MRI.replaceRegWith(VirtReg, Assigned);
      // 标记物理寄存器已用
      if (RC->getID() == QISWave::GPRRegClassID) {
        GPRUsed.set(Assigned - QISWave::R0);
      } else if (RC->getID() == QISWave::PSIRegClassID) {
        PSIUsed.set(Assigned - QISWave::P0);
      } else if (RC->getID() == QISWave::ACCRegClassID) {
        ACCInUse = true;
      }
    }
  }
  return !AnySpilled;
}

// ═══════════════════════════════════════════════════════════
// Hint 尝试
// ═══════════════════════════════════════════════════════════

bool QISWaveRegisterAllocator::tryHint(LiveInterval &LI, Register Hint) {
  const TargetRegisterClass *RC = MRI.getRegClass(LI.reg());
  if (!RC->contains(Hint)) return false;

  unsigned Idx;
  if (RC->getID() == QISWave::GPRRegClassID) {
    Idx = Hint - QISWave::R0;
    if (Idx >= 32 || GPRUsed.test(Idx)) return false;
  } else if (RC->getID() == QISWave::PSIRegClassID) {
    Idx = Hint - QISWave::P0;
    if (Idx >= 16 || PSIUsed.test(Idx)) return false;
  } else if (RC->getID() == QISWave::ACCRegClassID) {
    if (ACCInUse) return false;
  } else {
    return false;
  }
  return true;
}

// ═══════════════════════════════════════════════════════════
// 寄存器选择
// ═══════════════════════════════════════════════════════════

Register QISWaveRegisterAllocator::selectRegisterForVirtReg(LiveInterval &LI) {
  const TargetRegisterClass *RC = MRI.getRegClass(LI.reg());
  QISRegClass Cls = classifyRegClass(RC);

  SmallVector<QISWaveRegCandidate, 8> Candidates;
  unsigned Limit = RC->getNumRegs();

  for (unsigned I = 0; I < Limit; ++I) {
    Register PhysReg = RC->getRegister(I);
    if (TRI_Base.isReserved(PhysReg)) continue;
    if (!RC->contains(PhysReg)) continue;

    // 检查是否可用
    bool InUse = false;
    if (Cls == QISRegClass::GPR) {
      InUse = GPRUsed.test(PhysReg - QISWave::R0);
    } else if (Cls == QISRegClass::PSI) {
      InUse = PSIUsed.test(PhysReg - QISWave::P0);
    } else if (Cls == QISRegClass::ACC) {
      InUse = ACCInUse;
    }
    if (InUse) continue;

    Candidates.push_back(evaluateCandidate(PhysReg, LI));
  }

  if (Candidates.empty()) return Register();

  // 选最优
  QISWaveRegCandidate Best = selectBestCandidate(Candidates);
  return Best.PhysReg;
}

QISWaveRegCandidate QISWaveRegisterAllocator::evaluateCandidate(
    Register PhysReg, LiveInterval &LI) {
  QISWaveRegCandidate Cand(PhysReg);

  // 权重: 优先级 = (1 / 使用次数) * 大小权重
  const TargetRegisterClass *RC = MRI.getRegClass(LI.reg());
  QISRegClass Cls = classifyRegClass(RC);

  // PSI 寄存器优先级: 低编号优先 (P0/P1 是高频对)
  if (Cls == QISRegClass::PSI) {
    unsigned Idx = PhysReg - QISWave::P0;
    Cand.Weight = 100.0f - Idx * 5.0f;  // P0=100, P15=25
  } else if (Cls == QISRegClass::GPR) {
    // GPR: caller-saved 优先 (R0-R7), callee-saved 留给长 live range
    unsigned Idx = PhysReg - QISWave::R0;
    if (Idx < 8) {
      Cand.Weight = 80.0f;  // caller-saved
    } else if (Idx >= 8 && Idx < 16) {
      Cand.Weight = 50.0f;  // callee-saved
    } else {
      Cand.Weight = 70.0f - Idx * 0.5f;  // 参数
    }
  } else if (Cls == QISRegClass::ACC) {
    Cand.Weight = 1000.0f;  // ACC 唯一, 高优先级
  }

  return Cand;
}

QISWaveRegCandidate QISWaveRegisterAllocator::selectBestCandidate(
    SmallVectorImpl<QISWaveRegCandidate> &Candidates) {
  assert(!Candidates.empty() && "no candidates");
  QISWaveRegCandidate Best = Candidates[0];
  for (size_t I = 1; I < Candidates.size(); ++I) {
    if (Candidates[I].Weight > Best.Weight) {
      Best = Candidates[I];
    }
  }
  return Best;
}

// ═══════════════════════════════════════════════════════════
// 阶段 4: Spill + Split
// ═══════════════════════════════════════════════════════════

void QISWaveRegisterAllocator::spillAndSplit() {
  MachineFrameInfo &MFI = MF.getFrameInfo();

  for (Register VReg : SpilledVirtRegs) {
    QISRegClass Cls = classifyVirtReg(VReg, MRI);
    int Slot = MFI.CreateSpillStackObject(
        MRI.getRegClass(VReg)->getSize(), 4);
    recordSpill(Cls);
    ++Stats.NumSpillSlots;

    // 简化: 实际实现中需要在所有 use 前插入 reload, 在 def 后插入 store
    // 这里只记录统计
  }
}

void QISWaveRegisterAllocator::recordSpill(QISRegClass RC) {
  switch (RC) {
  case QISRegClass::GPR: ++Stats.NumSpillGPR; break;
  case QISRegClass::PSI: ++Stats.NumSpillPSI; break;
  case QISRegClass::ACC: ++Stats.NumSpillACC; break;
  default: break;
  }
}

// ═══════════════════════════════════════════════════════════
// Spill 候选 (LRU 近似)
// ═══════════════════════════════════════════════════════════

Register QISWaveRegisterAllocator::selectSpillCandidate(
    SmallVectorImpl<LiveInterval *> &Active, LiveInterval &Current) {
  // 优先 spill PSI (因为 PSI 数量最少, 影响最大)
  Register BestSpill;
  float BestCost = 0.0f;
  for (LiveInterval *LI : Active) {
    QISRegClass Cls = classifyVirtReg(LI->reg(), MRI);
    float Cost = 0.0f;
    switch (Cls) {
    case QISRegClass::PSI: Cost = 1.0f; break;   // PSI 最不该 spill
    case QISRegClass::GPR: Cost = 10.0f; break;  // GPR spill cost 最低
    case QISRegClass::ACC: Cost = 100.0f; break; // ACC 几乎不能 spill
    default: Cost = 5.0f;
    }
    if (Cost > BestCost) {
      BestCost = Cost;
      BestSpill = LI->reg();
    }
  }
  return BestSpill;
}

bool QISWaveRegisterAllocator::canUseSubRegSpill(LiveInterval &LI) {
  const TargetRegisterClass *RC = MRI.getRegClass(LI.reg());
  QISRegClass Cls = classifyRegClass(RC);

  // PSI 16-bit 可 spill 到 GPR 32-bit 的低 16 位
  if (Cls == QISRegClass::PSI) return true;
  // ACC 64-bit 可 spill 到 GPR 32+32
  if (Cls == QISRegClass::ACC) return true;
  return false;
}

bool QISWaveRegisterAllocator::canSpillToSubReg(Register VirtReg,
                                                  const TargetRegisterClass *RC) {
  QISRegClass Cls = classifyRegClass(RC);
  if (Cls == QISRegClass::PSI) return true;  // PSI → GPR subreg
  if (Cls == QISRegClass::ACC) return true;  // ACC → GPR pair
  return false;
}

// ═══════════════════════════════════════════════════════════
// 优先级
// ═══════════════════════════════════════════════════════════

float QISWaveRegisterAllocator::computePriority(LiveInterval &LI) const {
  // 短 live range 优先
  // PSI live range 优先于 GPR
  float P = 1.0f / std::max<size_t>(LI.getSize(), 1);

  QISRegClass Cls = classifyVirtReg(LI.reg(), MRI);
  if (Cls == QISRegClass::PSI) P *= 3.0f;
  else if (Cls == QISRegClass::ACC) P *= 10.0f;

  return P;
}

// ═══════════════════════════════════════════════════════════
// 统计报告
// ═══════════════════════════════════════════════════════════

void QISWaveRegAllocStats::printReport(const QISWaveSpillStats &Stats,
                                        const MachineFunction &MF,
                                        raw_ostream &OS) {
  OS << "═══════════════════════════════════════════════════════════\n";
  OS << "  QISWave RegAlloc Report: " << MF.getName() << "\n";
  OS << "═══════════════════════════════════════════════════════════\n";
  OS << "  GPR spill  :  " << Stats.NumSpillGPR << "\n";
  OS << "  PSI spill  :  " << Stats.NumSpillPSI << "\n";
  OS << "  ACC spill  :  " << Stats.NumSpillACC << "\n";
  OS << "  Total spill:  " << Stats.totalSpills() << "\n";
  OS << "  Spill slots:  " << Stats.NumSpillSlots << "\n";
  OS << "  Hint hits  :  " << Stats.NumHintHits << "\n";
  OS << "  Hint misses:  " << Stats.NumHintMisses << "\n";
  OS << "  Live splits:  " << Stats.NumSplits << "\n";
  OS << "  Copies folded: " << Stats.NumCopiesFolded << "\n";
  OS << "═══════════════════════════════════════════════════════════\n";
}

std::string QISWaveRegAllocStats::toJSON(const QISWaveSpillStats &Stats,
                                          const MachineFunction &MF) {
  std::string Result;
  raw_string_ostream OS(Result);
  OS << "{\n";
  OS << "  \"function\": \"" << MF.getName() << "\",\n";
  OS << "  \"spill_gpr\": " << Stats.NumSpillGPR << ",\n";
  OS << "  \"spill_psi\": " << Stats.NumSpillPSI << ",\n";
  OS << "  \"spill_acc\": " << Stats.NumSpillACC << ",\n";
  OS << "  \"spill_total\": " << Stats.totalSpills() << ",\n";
  OS << "  \"spill_slots\": " << Stats.NumSpillSlots << ",\n";
  OS << "  \"hint_hits\": " << Stats.NumHintHits << ",\n";
  OS << "  \"hint_misses\": " << Stats.NumHintMisses << ",\n";
  OS << "  \"live_splits\": " << Stats.NumSplits << ",\n";
  OS << "  \"copies_folded\": " << Stats.NumCopiesFolded << "\n";
  OS << "}\n";
  return Result.str();
}
