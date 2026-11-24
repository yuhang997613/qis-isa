//===- QISWaveMCCodeEmitter.h - QISWave Binary Code Emitter -*- C++ -*-===//
//
// MCInst → 32-bit 二进制编码发射器
// 关键: 18+ 指令编码 + Fixup 注入
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVEMCCODEEMITTER_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVEMCCODEEMITTER_H

#include "llvm/MC/MCCodeEmitter.h"
#include "llvm/MC/MCContext.h"
#include "llvm/MC/MCExpr.h"
#include "llvm/MC/MCInst.h"
#include "llvm/MC/MCInstrInfo.h"
#include "llvm/MC/MCRegisterInfo.h"
#include "llvm/MC/MCFixup.h"
#include "llvm/MC/SubtargetFeature.h"

#include <cstdint>
#include <memory>

namespace llvm {

class MCInstrInfo;
class MCSubtargetInfo;
class raw_ostream;

/// QISWaveMCCodeEmitter — 二进制编码发射器
class QISWaveMCCodeEmitter : public MCCodeEmitter {
public:
  QISWaveMCCodeEmitter(const MCInstrInfo &MCII, MCContext &Ctx);
  ~QISWaveMCCodeEmitter() override = default;

  /// 主入口: 把 MCInst 编码为 little-endian 32-bit 写入 OS
  void encodeInstruction(const MCInst &Inst, raw_ostream &OS,
                          SmallVectorImpl<MCFixup> &Fixups,
                          const MCSubtargetInfo &STI) const override;

private:
  /// 把 MCInst 编码为 32-bit 值 (含 Fixup 占位)
  uint64_t getBinaryCodeForInstr(const MCInst &Inst,
                                   SmallVectorImpl<MCFixup> &Fixups,
                                   const MCSubtargetInfo &STI) const;

  // ── 编码器 (按操作数类型分派) ──
  uint32_t encodeR(const MCInst &Inst, unsigned OpNo,
                     SmallVectorImpl<MCFixup> &Fixups,
                     const MCSubtargetInfo &STI) const;
  uint32_t encodeI(const MCInst &Inst, unsigned OpNo,
                     SmallVectorImpl<MCFixup> &Fixups,
                     const MCSubtargetInfo &STI) const;
  uint32_t encodeS(const MCInst &Inst, unsigned OpNo,
                     SmallVectorImpl<MCFixup> &Fixups,
                     const MCSubtargetInfo &STI) const;
  uint32_t encodeU(const MCInst &Inst, unsigned OpNo,
                     SmallVectorImpl<MCFixup> &Fixups,
                     const MCSubtargetInfo &STI) const;

  /// 编码 GPR/PSI/ACC 物理寄存器 ID
  uint8_t encodePhysReg(unsigned Reg) const;

  /// 处理 fixup
  void getFixupForOperand(const MCInst &Inst, unsigned OpIdx,
                            unsigned Kind, uint64_t Offset,
                            SmallVectorImpl<MCFixup> &Fixups) const;

  const MCInstrInfo &MCII;
};

} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVEMCCODEEMITTER_H
