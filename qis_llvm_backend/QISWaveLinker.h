//===- QISWaveLinker.h - QISWave Linker -*- C++ -*-===//
//
// 符号解析 + section 合并 + relocation 应用
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef QISWAVE_LINKER_H
#define QISWAVE_LINKER_H

#include "QISWaveELFObjectReader.h"

#include "llvm/BinaryFormat/ELF.h"

#include <cstdint>
#include <map>
#include <string>
#include <unordered_map>
#include <vector>

namespace llvm {

// ── 符号 ──
struct QISSymbol {
  std::string Name;
  uint8_t  Bind;          // STB_LOCAL / GLOBAL / WEAK
  uint8_t  Type;          // STT_NOTYPE / OBJECT / FUNC
  uint64_t Value;
  uint64_t Size;
  uint16_t Shndx;         // section 索引
  bool     Defined;       // 是否在本链接中已定义
};

// ── Section ──
struct QISSection {
  std::string Name;
  uint32_t Type;          // SHT_PROGBITS / NOBITS / etc
  uint64_t Flags;         // SHF_WRITE / ALLOC / EXECINSTR
  uint64_t Addr;         // VMA
  uint64_t Offset;       // file offset
  uint64_t Size;
  std::vector<uint8_t> Data;
  std::vector<ELF::Elf64_Rela> Rels;
};

// ── Object File ──
struct QISObject {
  std::string Path;
  std::vector<QISSection> Sections;
  std::vector<QISSymbol>  Symbols;
  std::map<std::string, size_t> SymbolMap;   // name → index
  std::map<std::string, size_t> SectionMap;  // name → index
};

// ── Linked Output ──
struct QISLinkedOutput {
  std::vector<uint8_t> Data;
  std::map<std::string, QISSection> Sections;
  uint64_t Entry = 0;
};

// ═══════════════════════════════════════════════════════════
// QISWaveLinker
// ═══════════════════════════════════════════════════════════

class QISWaveLinker {
public:
  QISWaveLinker() = default;
  ~QISWaveLinker() = default;

  /// 加载 .o 文件
  bool loadObject(const std::string &Path);

  /// 从内存加载 .o
  bool loadObjectFromMemory(const void *Data, size_t Size,
                              const std::string &Name = "<memory>");

  /// 主入口: 链接所有加载的 .o
  bool link(const std::string &OutputPath);

  /// 链接到内存
  QISLinkedOutput linkToMemory();

  /// 符号解析
  bool resolveSymbols();

  /// Section 合并
  void mergeSections();

  /// Relocation 应用
  bool applyAllRelocations();

  /// 入口点
  void setEntryPoint(const std::string &Entry) { EntryPoint = Entry; }
  void setOutputBase(uint64_t Base) { OutputBase = Base; }
  void setStackTop(uint64_t Top) { StackTop = Top; }

  // ── 访问器 ──
  const QISLinkedOutput &getOutput() const { return Output; }
  const std::vector<QISObject> &getObjects() const { return Objects; }

  // ── 统计 ──
  size_t getNumInputObjects() const { return Objects.size(); }
  size_t getNumSymbols() const;
  size_t getNumSections() const;
  size_t getNumRelocations() const;

private:
  std::vector<QISObject>  Objects;
  QISLinkedOutput         Output;
  std::string             EntryPoint;
  uint64_t                OutputBase = 0x0;
  uint64_t                StackTop = 0x80000;  // 512KB 栈

  QISWaveELFObjectReader  ELFReader;

  // 内部辅助
  QISObject parseObject(const void *Data, size_t Size, const std::string &Name);
  void parseSection(QISObject &Obj, const void *Data, size_t Size,
                     const ELF::Elf64_Shdr &Shdr,
                     const std::vector<ELF::Elf64_Shdr> &AllShdrs,
                     const char *ShStrtab);
};

} // namespace llvm

#endif // QISWAVE_LINKER_H
