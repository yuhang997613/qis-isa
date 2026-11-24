//===- QISWaveDisassembler.h - QISWave Disassembler -*- C++ -*-===//
//
// 32-bit 二进制 → MCInst 反汇编
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVEDISASSEMBLER_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVEDISASSEMBLER_H

#include "llvm/MC/MCContext.h"
#include "llvm/MC/MCDisassembler.h"
#include "llvm/MC/MCInst.h"
#include "llvm/MC/SubtargetFeature.h"

#include <cstdint>
#include <memory>

namespace llvm {

class MCInstrInfo;
class MCSubtargetInfo;

/// QISWaveDisassembler — 反汇编器
class QISWaveDisassembler : public MCDisassembler {
public:
  QISWaveDisassembler(const MCSubtargetInfo &STI, MCContext &Ctx);
  ~QISWaveDisassembler() override = default;

  /// 主入口: 把字节流解码为 MCInst
  DecodeStatus getInstruction(MCInst &Instr, uint64_t &Size,
                               ArrayRef<uint8_t> Bytes,
                               uint64_t Address,
                               raw_ostream &CStream) const override;

private:
  /// 解码 R-type
  DecodeStatus decodeR(MCInst &Inst, uint32_t Bits, uint64_t Address) const;
  /// 解码 I-type
  DecodeStatus decodeI(MCInst &Inst, uint32_t Bits, uint64_t Address) const;
  /// 解码 S-type
  DecodeStatus decodeS(MCInst &Inst, uint32_t Bits, uint64_t Address) const;
  /// 解码 U-type
  DecodeStatus decodeU(MCInst &Inst, uint32_t Bits, uint64_t Address) const;
  /// 解码 J-type
  DecodeStatus decodeJ(MCInst &Inst, uint32_t Bits, uint64_t Address) const;
  /// 解码 B-type
  DecodeStatus decodeB(MCInst &Inst, uint32_t Bits, uint64_t Address) const;
  /// 解码 BARRIER
  DecodeStatus decodeBarrier(MCInst &Inst, uint32_t Bits) const;
  /// 解码 HLT
  DecodeStatus decodeHLT(MCInst &Inst) const;

  /// 通过 opcode 表查找 LLVM opcode
  unsigned lookupLLVMOpcode(uint8_t Op, uint8_t F3, uint8_t F7) const;

  /// 解码物理寄存器
  unsigned decodePhysReg(uint8_t Encoded) const;
};

} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVEDISASSEMBLER_H
