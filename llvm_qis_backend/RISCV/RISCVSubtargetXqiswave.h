//===-- RISCVSubtargetXqiswave.h - Xqiswave subtarget hooks -----*- C++ -*-===//
//
// 注入位置: llvm/lib/Target/RISCV/RISCVSubtarget.h
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_RISCV_RISCVSUBTARGET_HQXISWAVE
#define LLVM_LIB_TARGET_RISCV_RISCVSUBTARGET_HQXISWAVE

#include "RISCVSubtarget.h"

namespace llvm {

class RISCVSubtarget {
public:
  // ── Xqiswave 特性查询 ──
  bool hasXqiswave() const { return HasXqiswave; }

  // ── PSI 复数寄存器操作辅助 ──
  bool isPSIRegister(unsigned Reg) const;
  unsigned getPSIRegisterClass() const { return RISCV::PSIRegClass; }

  // ── QIS 指令延迟表 (用于调度) ──
  unsigned getQISLatency(unsigned Opcode) const;
  unsigned getQISFamily(unsigned Opcode) const;

  // ── BARRIER 同步计数 ──
  unsigned getBarrierCount() const { return BarrierCount; }
  void incBarrierCount() { ++BarrierCount; }

private:
  bool HasXqiswave = false;     // 由 -march=rv64ixqiswave 触发
  unsigned BarrierCount = 0;   // 运行时屏障计数
};

} // namespace llvm

#endif // LLVM_LIB_TARGET_RISCV_RISCVSUBTARGET_HQXISWAVE
