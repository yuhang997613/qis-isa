//===- QISWaveELFSymbolParser.h - QISWave 真实 ELF 符号表解析 -*- C++ -*-===//
//
// 解析 ELF64 .symtab / .strtab / .rela.* 段, 重建符号表 + 重定位
// 用于:
//   - QISWaveLTO 真实调用图构造 (替代启发式)
//   - QISWaveGCSections findSectionForSymbol (真实符号→section 映射)
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-23
//
//===----------------------------------------------------------------------===//

#ifndef QISWAVE_ELF_SYMBOL_PARSER_H
#define QISWAVE_ELF_SYMBOL_PARSER_H

#include "QISWaveLinker.h"

#include <cstdint>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace llvm {

// ── ELF64 头部结构 (小端) ──
struct QISELF64Ehdr {
  uint8_t  Ident[16];
  uint16_t Type;      // ET_REL=1, ET_EXEC=2, ET_DYN=3
  uint16_t Machine;   // EM_QISWAVE = 0xDF1 (自定义)
  uint32_t Version;
  uint64_t Entry;
  uint64_t PHOffset;
  uint64_t SHOffset;
  uint32_t Flags;
  uint16_t EHSize;
  uint16_t PHEntSize;
  uint16_t PHNum;
  uint16_t SHEntSize;
  uint16_t SHNum;
  uint16_t SHStrNdx;
};

// ── ELF64 段头 (Section Header) ──
struct QISELF64Shdr {
  uint32_t Name;       // 在 SHStrtab 中的偏移
  uint32_t Type;       // SHT_* (NULL=0, PROGBITS=1, SYMTAB=2, STRTAB=3, RELA=4, ...)
  uint64_t Flags;      // SHF_* (WRITE=1, ALLOC=2, EXECINSTR=4, ...)
  uint64_t Addr;
  uint64_t Offset;     // 在文件中的偏移
  uint64_t Size;
  uint32_t Link;       // 链接到其他段 (symtab → strtab)
  uint32_t Info;
  uint64_t AddrAlign;
  uint64_t EntSize;
};

// ── ELF64 符号表项 (24 字节) ──
struct QISELF64Sym {
  uint32_t Name;    // 在 strtab 中的偏移
  uint8_t  Info;    // 高 4 位 = STB, 低 4 位 = STT
  uint8_t  Other;   // STV_*
  uint16_t Shndx;   // 所在 section index (SHN_UNDEF=0, SHN_ABS=0xFFF1)
  uint64_t Value;   // 符号值/地址
  uint64_t Size;    // 符号大小
};

// ── ELF64 重定位 (Rela, 24 字节) ──
struct QISELF64Rela {
  uint64_t Offset;   // 应用位置
  uint64_t Info;     // 高 32 位 = symbol index, 低 32 位 = type
  int64_t  Addend;
};

// ── 解析后的符号 ──
struct QISParsedSymbol {
  std::string Name;
  uint8_t     Bind;     // STB_LOCAL=0, STB_GLOBAL=1, STB_WEAK=2
  uint8_t     Type;     // STT_NOTYPE=0, STT_OBJECT=1, STT_FUNC=2, STT_SECTION=3, STT_FILE=4
  uint16_t    Shndx;    // 所在 section index
  std::string Section;  // section 名称 (从 Shndx 解析)
  uint64_t    Value;
  uint64_t    Size;
  bool        IsDefined() const { return Shndx != 0; }
  bool        IsFunc()   const { return Type == 2; }
  bool        IsGlobal() const { return Bind == 1 || Bind == 2; }
};

// ── 解析后的重定位 ──
struct QISParsedRela {
  std::string Section;      // 所在 section
  uint64_t    Offset;       // 在 section 中的偏移
  uint32_t    SymIndex;     // 符号索引
  std::string SymName;      // 符号名
  uint32_t    Type;
  int64_t     Addend;
};

// ── 解析后的 ELF ──
struct QISParsedELF {
  QISELF64Ehdr                          Header;
  std::vector<QISELF64Shdr>             Sections;        // 按 index
  std::vector<std::string>              SectionNames;    // SectionNames[i] = name
  std::vector<QISParsedSymbol>          Symbols;
  std::vector<QISParsedRela>            Relas;
  std::map<std::string, uint16_t>       SectionByName;   // name → index
  std::map<std::string, std::vector<QISParsedSymbol>>  SymbolsBySection;
  std::map<std::string, std::vector<QISParsedRela>>    RelasBySection;

  // 工具
  const QISParsedSymbol *findSymbol(const std::string &Name) const;
  std::vector<const QISParsedSymbol *> getDefinedFuncs() const;
  std::vector<const QISParsedSymbol *> getUndefinedRefs() const;
};

// ═══════════════════════════════════════════════════════════
// QISWaveELFSymbolParser
// ═══════════════════════════════════════════════════════════

class QISWaveELFSymbolParser {
public:
  /// 解析内存中的 ELF 字节流
  static QISParsedELF parse(const uint8_t *Data, size_t Size);

  /// 解析文件
  static QISParsedELF parseFile(const std::string &Path);

  /// 验证 ELF 头
  static bool isValidELF(const uint8_t *Data, size_t Size);

  /// 工具: Section index → name
  static std::string sectionName(const QISParsedELF &ELF, uint16_t Shndx);

  /// 工具: 解析 STT/STB 字段
  static std::pair<uint8_t, uint8_t> parseSymInfo(uint8_t Info);
};

} // namespace llvm

#endif // QISWAVE_ELF_SYMBOL_PARSER_H
