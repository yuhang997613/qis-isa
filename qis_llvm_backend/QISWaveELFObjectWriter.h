//===- QISWaveELFObjectWriter.h - QISWave ELF Object Writer -*- C++ -*-===//
//
// .o 文件输出: 写入 ELF 头 + section 表 + 重定位表
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVEELFOBJECTWRITER_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVEELFOBJECTWRITER_H

#include "llvm/MC/MCELFObjectWriter.h"
#include "llvm/MC/MCValue.h"
#include "llvm/Support/Compiler.h"

#include <cstdint>

namespace llvm {

class MCContext;
class MCFixup;
class MCObjectWriter;
class MCSymbol;

/// QISWave ELF Object Writer
class QISWaveELFObjectWriter : public MCELFObjectTargetWriter {
public:
  QISWaveELFObjectWriter(uint8_t OSABI, uint16_t EMachine = 0xCE);
  ~QISWaveELFObjectWriter() override = default;

  /// 主入口: 把 MCFixup 转换为 ELF relocation type
  unsigned getRelocType(MCContext &Ctx, const MCValue &Target,
                        const MCFixup &Fixup, bool IsPCRel) const override;

  /// 自定义 hook
  bool needsRelocateWithSymbol(const MCValue &Val, const MCSymbol &Sym,
                                unsigned Type) const override;

  /// 获取特定 section 的对齐
  unsigned getSectionHeaderSize() const { return 64; }

  /// 自定义 ELF 标识 (QIS 私有 OSABI 范围)
  static constexpr uint8_t ELFOSABI_QISWAVE = 0xC0;

  /// ELF machine ID (0xCE = 206, 私有范围)
  static constexpr uint16_t EM_QISWAVE = 0xCE;
};

} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVEELFOBJECTWRITER_H
