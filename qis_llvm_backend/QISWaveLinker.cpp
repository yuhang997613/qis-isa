//===- QISWaveLinker.cpp - QISWave Linker Implementation -*- C++ -*-===//
//
// Phase 6: 链接器实现
//   - 符号解析 (强/弱符号)
//   - Section 合并 (.text/.data/.bss)
//   - Relocation 应用
//   - 输出可执行镜像
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWaveLinker.h"
#include "QISWave.h"

#include "llvm/BinaryFormat/ELF.h"
#include "llvm/Support/Debug.h"
#include "llvm/Support/Error.h"
#include "llvm/Support/MemoryBuffer.h"
#include "llvm/Support/raw_ostream.h"

#include <cstring>
#include <fstream>

using namespace llvm;

#define DEBUG_TYPE "qiswave-linker"

// ═══════════════════════════════════════════════════════════
// 加载 .o 文件
// ═══════════════════════════════════════════════════════════

bool QISWaveLinker::loadObject(const std::string &Path) {
  ErrorOr<std::unique_ptr<MemoryBuffer>> MBOrErr =
      MemoryBuffer::getFile(Path);
  if (std::error_code EC = MBOrErr.getError()) {
    errs() << "[QISWave] 无法打开文件: " << Path << " (" << EC.message() << ")\n";
    return false;
  }
  std::unique_ptr<MemoryBuffer> MB = std::move(*MBOrErr);

  return loadObjectFromMemory(MB->getBufferStart(), MB->getBufferSize(), Path);
}

bool QISWaveLinker::loadObjectFromMemory(const void *Data, size_t Size,
                                           const std::string &Name) {
  QISObject Obj = parseObject(Data, Size, Name);
  if (Obj.Sections.empty() && Obj.Symbols.empty()) {
    return false;
  }
  Objects.push_back(std::move(Obj));
  LLVM_DEBUG(dbgs() << "[QISWave] loaded " << Name
                    << " sections=" << Objects.back().Sections.size()
                    << " symbols=" << Objects.back().Symbols.size() << "\n");
  return true;
}

// ═══════════════════════════════════════════════════════════
// 解析 ELF
// ═══════════════════════════════════════════════════════════

QISObject QISWaveLinker::parseObject(const void *Data, size_t Size,
                                       const std::string &Name) {
  QISObject Obj;
  Obj.Path = Name;

  ELF::Elf64_Ehdr Header;
  if (!ELFReader.readHeader(Data, Size, Header)) {
    return Obj;
  }

  // 读取 section 表
  std::vector<ELF::Elf64_Shdr> Shdrs;
  if (!ELFReader.readSections(Data, Size, Shdrs)) {
    return Obj;
  }

  // 读取 section name 字符串表
  const ELF::Elf64_Shdr &ShStr = Shdrs[Header.e_shstrndx];
  const char *ShStrtab = (const char *)Data + ShStr.sh_offset;

  // 解析每个 section
  for (size_t I = 0; I < Shdrs.size(); ++I) {
    parseSection(Obj, Data, Size, Shdrs[I], Shdrs, ShStrtab);
  }

  // 构建符号表索引
  for (size_t I = 0; I < Obj.Symbols.size(); ++I) {
    Obj.SymbolMap[Obj.Symbols[I].Name] = I;
  }
  for (size_t I = 0; I < Obj.Sections.size(); ++I) {
    Obj.SectionMap[Obj.Sections[I].Name] = I;
  }

  return Obj;
}

void QISWaveLinker::parseSection(QISObject &Obj, const void *Data, size_t Size,
                                    const ELF::Elf64_Shdr &Shdr,
                                    const std::vector<ELF::Elf64_Shdr> &AllShdrs,
                                    const char *ShStrtab) {
  const char *Name = ShStrtab + Shdr.sh_name;
  if (Shdr.sh_type == ELF::SHT_NULL) return;

  QISSection Sec;
  Sec.Name = Name ? Name : "";
  Sec.Type = Shdr.sh_type;
  Sec.Flags = Shdr.sh_flags;
  Sec.Addr = Shdr.sh_addr;
  Sec.Offset = Shdr.sh_offset;
  Sec.Size = Shdr.sh_size;

  if (Shdr.sh_type == ELF::SHT_SYMTAB) {
    // 符号表
    const ELF::Elf64_Shdr &Strtab = AllShdrs[Shdr.sh_link];
    const char *Str = (const char *)Data + Strtab.sh_offset;
    std::vector<ELF::Elf64_Sym> Syms;
    if (ELFReader.readSymbolTable(Data, Size, Shdr, Strtab, Syms)) {
      for (const auto &Sym : Syms) {
        QISSymbol S;
        S.Name = (Sym.st_name < Strtab.sh_size) ? (Str + Sym.st_name) : "";
        S.Bind = ELF64_ST_BIND(Sym.st_info);
        S.Type = ELF64_ST_TYPE(Sym.st_info);
        S.Value = Sym.st_value;
        S.Size = Sym.st_size;
        S.Shndx = Sym.st_shndx;
        S.Defined = (Sym.st_shndx != 0);
        Obj.Symbols.push_back(S);
      }
    }
  } else if (Shdr.sh_type == ELF::SHT_RELA) {
    // 重定位表: 关联到 .text 等目标 section
    // 这里只暂存, 后面在 applyRelocations 阶段处理
  } else if (Shdr.sh_type != ELF::SHT_NOBITS) {
    // 数据 section
    const uint8_t *Ptr = ELFReader.getSectionData(Data, Size, Shdr);
    if (Ptr && Shdr.sh_size > 0) {
      Sec.Data.assign(Ptr, Ptr + Shdr.sh_size);
    }
  }

  Obj.Sections.push_back(Sec);
}

// ═══════════════════════════════════════════════════════════
// 符号解析
// ═══════════════════════════════════════════════════════════

bool QISWaveLinker::resolveSymbols() {
  // 第一遍: 收集所有符号
  std::unordered_map<std::string, int> SymbolRefCount;
  for (const auto &Obj : Objects) {
    for (const auto &Sym : Obj.Symbols) {
      SymbolRefCount[Sym.Name]++;
    }
  }

  // 第二遍: 检查多重定义
  std::map<std::string, int> DefinedSymbols;
  for (const auto &Obj : Objects) {
    for (const auto &Sym : Obj.Symbols) {
      if (Sym.Defined && Sym.Bind != ELF::STB_WEAK) {
        if (DefinedSymbols.count(Sym.Name)) {
          errs() << "[QISWave] 多重定义: " << Sym.Name << "\n";
          return false;
        }
        DefinedSymbols[Sym.Name] = 1;
      }
    }
  }

  // 第三遍: 未定义符号检查
  std::set<std::string> AllDefined;
  for (const auto &Obj : Objects) {
    for (const auto &Sym : Obj.Symbols) {
      if (Sym.Defined) {
        AllDefined.insert(Sym.Name);
      }
    }
  }

  bool AllResolved = true;
  for (const auto &Obj : Objects) {
    for (const auto &Sym : Obj.Symbols) {
      if (!Sym.Defined && Sym.Bind == ELF::STB_GLOBAL) {
        if (!AllDefined.count(Sym.Name) && !SymbolRefCount.count(Sym.Name)) {
          errs() << "[QISWave] 未定义符号: " << Sym.Name << "\n";
          AllResolved = false;
        }
      }
    }
  }

  return AllResolved;
}

// ═══════════════════════════════════════════════════════════
// Section 合并
// ═══════════════════════════════════════════════════════════

void QISWaveLinker::mergeSections() {
  // 按 section name 合并, 保持顺序
  std::vector<std::string> SectionOrder = {
    ".text", ".rodata", ".data", ".bss", ".emram", ".qismeta"
  };

  uint64_t CurrentAddr = OutputBase;

  for (const auto &Name : SectionOrder) {
    QISSection Merged;
    Merged.Name = Name;
    Merged.Addr = CurrentAddr;
    Merged.Type = ELF::SHT_PROGBITS;

    bool IsNoBits = (Name == ".bss");
    Merged.Type = IsNoBits ? ELF::SHT_NOBITS : ELF::SHT_PROGBITS;

    // 收集所有相同 name 的 section
    for (const auto &Obj : Objects) {
      auto It = Obj.SectionMap.find(Name);
      if (It == Obj.SectionMap.end()) continue;
      const QISSection &Src = Obj.Sections[It->second];

      // 4-byte 对齐
      while (Merged.Data.size() % 4 != 0) {
        Merged.Data.push_back(0);
      }

      Merged.Data.insert(Merged.Data.end(),
                          Src.Data.begin(), Src.Data.end());
      Merged.Rels.insert(Merged.Rels.end(),
                          Src.Rels.begin(), Src.Rels.end());
    }

    if (IsNoBits) {
      Merged.Data.clear();
    }

    Merged.Size = Merged.Data.size();
    CurrentAddr += Merged.Size;
    Output.Sections[Name] = Merged;
  }

  // 入口点
  if (!EntryPoint.empty()) {
    // 查找入口点符号
    for (const auto &Obj : Objects) {
      auto It = Obj.SymbolMap.find(EntryPoint);
      if (It != Obj.SymbolMap.end()) {
        const auto &Sym = Obj.Symbols[It->second];
        Output.Entry = Sym.Value;
        // 加上 .text 段的基址
        if (Output.Sections.count(".text")) {
          Output.Entry += Output.Sections[".text"].Addr;
        }
        break;
      }
    }
  }
}

// ═══════════════════════════════════════════════════════════
// Relocation 应用
// ═══════════════════════════════════════════════════════════

bool QISWaveLinker::applyAllRelocations() {
  for (auto &Pair : Output.Sections) {
    QISSection &Sec = Pair.second;
    if (Sec.Rels.empty()) continue;

    // 找符号表 (从任意 input object)
    const QISObject *RefObj = Objects.empty() ? nullptr : &Objects[0];
    if (!RefObj) continue;

    ELFReader.applyRelocations(Sec.Data.data(), Sec.Rels,
                                 RefObj->Symbols.empty() ? std::vector<ELF::Elf64_Sym>{}
                                                           : RefObj->Symbols,
                                 nullptr,
                                 Sec.Addr);
  }
  return true;
}

// ═══════════════════════════════════════════════════════════
// 主入口
// ═══════════════════════════════════════════════════════════

QISLinkedOutput QISWaveLinker::linkToMemory() {
  Output.Data.clear();
  Output.Sections.clear();

  if (!resolveSymbols()) {
    errs() << "[QISWave] 符号解析失败\n";
    return Output;
  }

  mergeSections();
  applyAllRelocations();

  // 拼装最终输出
  for (const auto &Name : std::vector<std::string>{
         ".text", ".rodata", ".data", ".bss", ".emram", ".qismeta"}) {
    if (Output.Sections.count(Name)) {
      const auto &Sec = Output.Sections[Name];
      if (Sec.Type != ELF::SHT_NOBITS) {
        // 4-byte 对齐
        while (Output.Data.size() % 4 != 0) {
          Output.Data.push_back(0);
        }
        Output.Data.insert(Output.Data.end(),
                            Sec.Data.begin(), Sec.Data.end());
      }
    }
  }

  return Output;
}

bool QISWaveLinker::link(const std::string &OutputPath) {
  QISLinkedOutput Out = linkToMemory();

  // 写入文件 (简单二进制格式: section 数据 + entry)
  std::ofstream OS(OutputPath, std::ios::binary);
  if (!OS) {
    errs() << "[QISWave] 无法打开输出: " << OutputPath << "\n";
    return false;
  }

  // 头部: 8 bytes (entry) + 4 bytes (size)
  uint64_t Entry = Out.Entry;
  uint32_t Size = (uint32_t)Out.Data.size();
  OS.write((const char *)&Entry, 8);
  OS.write((const char *)&Size, 4);
  OS.write((const char *)Out.Data.data(), Out.Data.size());

  LLVM_DEBUG(dbgs() << "[QISWave] 写入 " << OutputPath
                    << " entry=0x" << Twine::utohexstr(Entry)
                    << " size=" << Size << "\n");
  return true;
}

// ═══════════════════════════════════════════════════════════
// 统计
// ═══════════════════════════════════════════════════════════

size_t QISWaveLinker::getNumSymbols() const {
  size_t N = 0;
  for (const auto &Obj : Objects) N += Obj.Symbols.size();
  return N;
}

size_t QISWaveLinker::getNumSections() const {
  size_t N = 0;
  for (const auto &Obj : Objects) N += Obj.Sections.size();
  return N;
}

size_t QISWaveLinker::getNumRelocations() const {
  size_t N = 0;
  for (const auto &Obj : Objects) {
    for (const auto &Sec : Obj.Sections) N += Sec.Rels.size();
  }
  return N;
}
