//===- QISWaveELFObjectReader.cpp - QISWave ELF Object Reader Impl -*- C++ -*-===//
//
// Phase 6: .o 文件解析实现
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWaveELFObjectReader.h"
#include "QISWave.h"

#include "llvm/BinaryFormat/ELF.h"
#include "llvm/Support/Debug.h"
#include "llvm/Support/Error.h"
#include "llvm/Support/MemoryBuffer.h"
#include "llvm/Support/SwapByteOrder.h"
#include "llvm/Support/raw_ostream.h"

#include <cstring>

using namespace llvm;

#define DEBUG_TYPE "qiswave-elf-reader"

// ═══════════════════════════════════════════════════════════
// 头读取
// ═══════════════════════════════════════════════════════════

bool QISWaveELFObjectReader::readHeader(const void *Data, size_t Size,
                                          ELF::Elf64_Ehdr &Header) const {
  if (Size < sizeof(ELF::Elf64_Ehdr)) {
    errs() << "[QISWave] 文件太小, 无法读取 ELF 头\n";
    return false;
  }
  std::memcpy(&Header, Data, sizeof(ELF::Elf64_Ehdr));

  // 验证 magic
  if (Header.e_ident[0] != 0x7F ||
      Header.e_ident[1] != 'E' ||
      Header.e_ident[2] != 'L' ||
      Header.e_ident[3] != 'F') {
    errs() << "[QISWave] 不是 ELF 文件\n";
    return false;
  }

  // 验证 machine
  if (Header.e_machine != 0xCE) {  // EM_QISWAVE
    LLVM_DEBUG(dbgs() << "[QISWave] 警告: e_machine=" << Header.e_machine
                       << " (期望 0xCE)\n");
  }

  LLVM_DEBUG(dbgs() << "[QISWave] ELF header: " << Header.e_shoff
                    << " section 数=" << Header.e_shnum
                    << " shstrndx=" << Header.e_shstrndx << "\n");
  return true;
}

// ═══════════════════════════════════════════════════════════
// 验证
// ═══════════════════════════════════════════════════════════

bool QISWaveELFObjectReader::isValid(const void *Data, size_t Size) const {
  ELF::Elf64_Ehdr Header;
  return readHeader(Data, Size, Header);
}

// ═══════════════════════════════════════════════════════════
// Section 表
// ═══════════════════════════════════════════════════════════

bool QISWaveELFObjectReader::readSections(
    const void *Data, size_t Size,
    std::vector<ELF::Elf64_Shdr> &Sections) const {
  ELF::Elf64_Ehdr Header;
  if (!readHeader(Data, Size, Header)) return false;

  if (Header.e_shoff + Header.e_shnum * sizeof(ELF::Elf64_Shdr) > Size) {
    errs() << "[QISWave] section 表超出文件范围\n";
    return false;
  }

  Sections.resize(Header.e_shnum);
  std::memcpy(Sections.data(),
              (const uint8_t *)Data + Header.e_shoff,
              Header.e_shnum * sizeof(ELF::Elf64_Shdr));
  return true;
}

// ═══════════════════════════════════════════════════════════
// 符号表
// ═══════════════════════════════════════════════════════════

bool QISWaveELFObjectReader::readSymbolTable(
    const void *Data, size_t Size,
    const ELF::Elf64_Shdr &Symtab,
    const ELF::Elf64_Shdr &Strtab,
    std::vector<ELF::Elf64_Sym> &Symbols) const {
  if (Symtab.sh_size % sizeof(ELF::Elf64_Sym) != 0) {
    errs() << "[QISWave] 符号表大小不对齐\n";
    return false;
  }

  size_t N = Symtab.sh_size / sizeof(ELF::Elf64_Sym);
  if (Symtab.sh_offset + Symtab.sh_size > Size) {
    errs() << "[QISWave] 符号表超出文件\n";
    return false;
  }

  Symbols.resize(N);
  std::memcpy(Symbols.data(),
              (const uint8_t *)Data + Symtab.sh_offset,
              Symtab.sh_size);
  return true;
}

// ═══════════════════════════════════════════════════════════
// 重定位表
// ═══════════════════════════════════════════════════════════

bool QISWaveELFObjectReader::readRelocations(
    const void *Data, size_t Size,
    const ELF::Elf64_Shdr &Reloc,
    std::vector<ELF::Elf64_Rela> &Rels) const {
  if (Reloc.sh_size % sizeof(ELF::Elf64_Rela) != 0) {
    errs() << "[QISWave] 重定位表大小不对齐\n";
    return false;
  }

  size_t N = Reloc.sh_size / sizeof(ELF::Elf64_Rela);
  if (Reloc.sh_offset + Reloc.sh_size > Size) {
    errs() << "[QISWave] 重定位表超出文件\n";
    return false;
  }

  Rels.resize(N);
  std::memcpy(Rels.data(),
              (const uint8_t *)Data + Reloc.sh_offset,
              Reloc.sh_size);
  return true;
}

// ═══════════════════════════════════════════════════════════
// Section 数据
// ═══════════════════════════════════════════════════════════

const uint8_t *QISWaveELFObjectReader::getSectionData(
    const void *Data, size_t Size, const ELF::Elf64_Shdr &Section) const {
  if (Section.sh_type == ELF::SHT_NOBITS) {
    return nullptr;  // BSS 类型无内容
  }
  if (Section.sh_offset + Section.sh_size > Size) {
    errs() << "[QISWave] section 数据超出文件\n";
    return nullptr;
  }
  return (const uint8_t *)Data + Section.sh_offset;
}

// ═══════════════════════════════════════════════════════════
// 字符串表
// ═══════════════════════════════════════════════════════════

const char *QISWaveELFObjectReader::getString(const void *Data, size_t Size,
                                                 const ELF::Elf64_Shdr &Strtab,
                                                 uint64_t Offset) const {
  if (Strtab.sh_type != ELF::SHT_STRTAB) {
    return nullptr;
  }
  if (Offset >= Strtab.sh_size) {
    return nullptr;
  }
  return (const char *)Data + Strtab.sh_offset + Offset;
}

// ═══════════════════════════════════════════════════════════
// 应用单个 relocation
// ═══════════════════════════════════════════════════════════

int64_t QISWaveELFObjectReader::applyRelocation(uint8_t Type, int64_t S,
                                                  int64_t A, int64_t P,
                                                  int64_t Size) const {
  switch (Type) {
  case R_QISWAVE_NONE:   return 0;
  case R_QISWAVE_32:     return S + A;
  case R_QISWAVE_PC32:   return S + A - P;
  case R_QISWAVE_CALL:   return (S + A - P) >> 1;  // 32-bit call
  case R_QISWAVE_BRANCH: return (S + A - P) >> 1;  // B-type 短距离
  case R_QISWAVE_JAL:    return (S + A - P) >> 1;  // JAL 长距离
  case R_QISWAVE_HI20:   return (S + A) >> 12;     // 高 20-bit
  case R_QISWAVE_LO12_I: return (S + A) & 0xFFF;   // 低 12-bit (I-type)
  case R_QISWAVE_LO12_S: return (S + A) & 0xFFF;   // 低 12-bit (S-type)
  case R_QISWAVE_48BIT:  return S + A;             // 48-bit eMRAM
  case R_QISWAVE_RELAX:  return 0;                 // linker relaxation
  default:
    errs() << "[QISWave] 未知 relocation type: " << (int)Type << "\n";
    return 0;
  }
}

// ═══════════════════════════════════════════════════════════
// 应用整个 section 的 relocation
// ═══════════════════════════════════════════════════════════

bool QISWaveELFObjectReader::applyRelocations(
    uint8_t *SectionData,
    const std::vector<ELF::Elf64_Rela> &Rels,
    const std::vector<ELF::Elf64_Sym> &Symbols,
    const char *Strtab,
    uint64_t SectionAddr) const {
  for (const auto &Rel : Rels) {
    uint64_t Offset = Rel.r_offset;
    if (Offset + 4 > /*SecSize*/ 0) {
      errs() << "[QISWave] relocation offset 超出 section\n";
      return false;
    }

    uint32_t SymIdx = ELF64_R_SYM(Rel.r_info);
    uint8_t Type = ELF64_R_TYPE(Rel.r_info);
    int64_t A = Rel.r_addend;

    if (SymIdx >= Symbols.size()) {
      errs() << "[QISWave] 无效符号索引: " << SymIdx << "\n";
      return false;
    }

    int64_t S = Symbols[SymIdx].st_value;
    int64_t P = SectionAddr + Offset;

    int64_t Result = applyRelocation(Type, S, A, P, 4);

    // 写回
    uint32_t *Word = (uint32_t *)(SectionData + Offset);
    *Word = (uint32_t)Result;
  }
  return true;
}
