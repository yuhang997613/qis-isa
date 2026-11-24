//===- QISWaveELFObjectWriter.cpp - QISWave ELF Object Writer Impl -*- C++ -*-===//
//
// Phase 6: .o 文件输出实现
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWaveELFObjectWriter.h"
#include "QISWave.h"
#include "QISWaveEncoding.h"
#include "QISWaveFixupKinds.h"

#include "llvm/MC/MCAsmInfo.h"
#include "llvm/MC/MCContext.h"
#include "llvm/MC/MCExpr.h"
#include "llvm/MC/MCFixup.h"
#include "llvm/MC/MCSymbol.h"
#include "llvm/MC/MCValue.h"
#include "llvm/Support/ErrorHandling.h"

using namespace llvm;

#define DEBUG_TYPE "qiswave-elf-writer"

// ═══════════════════════════════════════════════════════════
// 构造
// ═══════════════════════════════════════════════════════════

QISWaveELFObjectWriter::QISWaveELFObjectWriter(uint8_t OSABI, uint16_t EMachine)
    : MCELFObjectTargetWriter(/*Is64Bit=*/true, OSABI,
                               ELF::EM_QISWAVE,  // 默认 QIS machine
                               /*HasRelocationAddend=*/true) {}

// ═══════════════════════════════════════════════════════════
// 主入口: MCFixup → ELF Relocation Type
// ═══════════════════════════════════════════════════════════

unsigned QISWaveELFObjectWriter::getRelocType(MCContext &Ctx,
                                                const MCValue &Target,
                                                const MCFixup &Fixup,
                                                bool IsPCRel) const {
  unsigned Kind = Fixup.getKind();
  LLVM_DEBUG(dbgs() << "[QISWave] getRelocType: kind=" << Kind
                    << " isPCRel=" << IsPCRel << "\n");

  switch (Kind) {
  case QISWave::fixup_qiswave_call:
    return ELF::R_QISWAVE_CALL;
  case QISWave::fixup_qiswave_branch:
    return ELF::R_QISWAVE_BRANCH;
  case QISWave::fixup_qiswave_jal:
    return ELF::R_QISWAVE_JAL;
  case QISWave::fixup_qiswave_pcrel_hi20:
    return ELF::R_QISWAVE_HI20;
  case QISWave::fixup_qiswave_pcrel_lo12_i:
    return ELF::R_QISWAVE_LO12_I;
  case QISWave::fixup_qiswave_pcrel_lo12_s:
    return ELF::R_QISWAVE_LO12_S;
  case QISWave::fixup_qiswave_48bit_addr:
    return ELF::R_QISWAVE_48BIT;
  case QISWave::fixup_qiswave_relax:
    return ELF::R_QISWAVE_RELAX;
  default:
    // 通用 fixup
    if (IsPCRel) {
      return ELF::R_QISWAVE_PC32;
    }
    return ELF::R_QISWAVE_32;
  }
}

// ═══════════════════════════════════════════════════════════
// needsRelocateWithSymbol
// ═══════════════════════════════════════════════════════════

bool QISWaveELFObjectWriter::needsRelocateWithSymbol(const MCValue &Val,
                                                       const MCSymbol &Sym,
                                                       unsigned Type) const {
  switch (Type) {
  case ELF::R_QISWAVE_CALL:
  case ELF::R_QISWAVE_JAL:
    return true;  // 远距离跳转需要符号
  case ELF::R_QISWAVE_BRANCH:
    return false;  // B-type 短距离可用相对地址
  default:
    return false;
  }
}

// ═══════════════════════════════════════════════════════════
// ELF QIS 私有 relocation 类型 (在 ELF.h 标准范围外)
// ═══════════════════════════════════════════════════════════
//
// 标准 ELF relocation 类型在 0-256 范围, QIS 私有使用 200-220.
//
// 我们在 llvm/include/llvm/BinaryFormat/ELF.h 中添加:
//   R_QISWAVE_NONE      = 200
//   R_QISWAVE_32        = 201
//   R_QISWAVE_PC32      = 202
//   R_QISWAVE_CALL      = 203
//   R_QISWAVE_BRANCH    = 204
//   R_QISWAVE_JAL       = 205
//   R_QISWAVE_HI20      = 206
//   R_QISWAVE_LO12_I    = 207
//   R_QISWAVE_LO12_S    = 208
//   R_QISWAVE_48BIT     = 209
//   R_QISWAVE_RELAX     = 210

namespace ELF {
enum {
  R_QISWAVE_NONE      = 200,
  R_QISWAVE_32        = 201,
  R_QISWAVE_PC32      = 202,
  R_QISWAVE_CALL      = 203,
  R_QISWAVE_BRANCH    = 204,
  R_QISWAVE_JAL       = 205,
  R_QISWAVE_HI20      = 206,
  R_QISWAVE_LO12_I    = 207,
  R_QISWAVE_LO12_S    = 208,
  R_QISWAVE_48BIT     = 209,
  R_QISWAVE_RELAX     = 210
};
} // namespace ELF
