//===- QISWaveELFObjectReader.h - QISWave ELF Object Reader -*- C++ -*-===//
//
// .o 文件解析: 读取 ELF 头 + section + relocation 表
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVEELFOBJECTREADER_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVEELFOBJECTREADER_H

#include "llvm/BinaryFormat/ELF.h"
#include "llvm/Object/ELFObjectFile.h"
#include "llvm/Support/Compiler.h"
#include "llvm/Support/Error.h"

#include <cstdint>
#include <memory>

namespace llvm {

class MemoryBuffer;
class QISWaveRelocationEntry;

/// QISWave ELF Object Reader
class QISWaveELFObjectReader {
public:
  QISWaveELFObjectReader() = default;
  ~QISWaveELFObjectReader() = default;

  /// 读取 ELF 头
  bool readHeader(const void *Data, size_t Size, ELF::Elf64_Ehdr &Header) const;

  /// 验证 ELF 文件
  bool isValid(const void *Data, size_t Size) const;

  /// 读取 section 表
  bool readSections(const void *Data, size_t Size,
                     std::vector<ELF::Elf64_Shdr> &Sections) const;

  /// 读取符号表
  bool readSymbolTable(const void *Data, size_t Size,
                        const ELF::Elf64_Shdr &Symtab,
                        const ELF::Elf64_Shdr &Strtab,
                        std::vector<ELF::Elf64_Sym> &Symbols) const;

  /// 读取重定位表
  bool readRelocations(const void *Data, size_t Size,
                        const ELF::Elf64_Shdr &Reloc,
                        std::vector<ELF::Elf64_Rela> &Rels) const;

  /// 读取 section 数据
  const uint8_t *getSectionData(const void *Data, size_t Size,
                                  const ELF::Elf64_Shdr &Section) const;

  /// 字符串表查询
  const char *getString(const void *Data, size_t Size,
                         const ELF::Elf64_Shdr &Strtab,
                         uint64_t Offset) const;

  /// 应用单个 relocation (PC 相对)
  int64_t applyRelocation(uint8_t Type, int64_t S, int64_t A,
                            int64_t P, int64_t Size) const;

  /// 应用整个 section 的 relocation
  bool applyRelocations(uint8_t *SectionData,
                          const std::vector<ELF::Elf64_Rela> &Rels,
                          const std::vector<ELF::Elf64_Sym> &Symbols,
                          const char *Strtab,
                          uint64_t SectionAddr) const;

  // ── QIS 私有 relocation 类型 ──
  static constexpr uint8_t R_QISWAVE_NONE      = 200;
  static constexpr uint8_t R_QISWAVE_32        = 201;
  static constexpr uint8_t R_QISWAVE_PC32      = 202;
  static constexpr uint8_t R_QISWAVE_CALL      = 203;
  static constexpr uint8_t R_QISWAVE_BRANCH    = 204;
  static constexpr uint8_t R_QISWAVE_JAL       = 205;
  static constexpr uint8_t R_QISWAVE_HI20      = 206;
  static constexpr uint8_t R_QISWAVE_LO12_I    = 207;
  static constexpr uint8_t R_QISWAVE_LO12_S    = 208;
  static constexpr uint8_t R_QISWAVE_48BIT     = 209;
  static constexpr uint8_t R_QISWAVE_RELAX     = 210;
};

} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVEELFOBJECTREADER_H
