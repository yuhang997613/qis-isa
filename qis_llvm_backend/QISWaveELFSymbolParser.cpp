//===- QISWaveELFSymbolParser.cpp - QISWave 真实 ELF 解析 -*- C++ -*-===//
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-23
//
//===----------------------------------------------------------------------===//

#include "QISWaveELFSymbolParser.h"

#include "llvm/Support/Debug.h"

#include <cstring>
#include <fstream>
#include <sstream>

#define DEBUG_TYPE "qiswave-elf-parser"

namespace llvm {

// ── ELF64 常量 ──
static constexpr uint8_t  ELFMAG[4]      = {0x7F, 'E', 'L', 'F'};
static constexpr uint8_t  ELFCLASS64     = 2;
static constexpr uint8_t  ELFDATA2LSB    = 1;  // 小端
static constexpr uint32_t SHT_SYMTAB     = 2;
static constexpr uint32_t SHT_STRTAB     = 3;
static constexpr uint32_t SHT_RELA       = 4;
static constexpr uint32_t SHF_ALLOC      = 0x2;

// ── 读小端值 ──
static uint16_t read16(const uint8_t *P) {
  return (uint16_t)P[0] | ((uint16_t)P[1] << 8);
}
static uint32_t read32(const uint8_t *P) {
  return (uint32_t)P[0] | ((uint32_t)P[1] << 8) |
         ((uint32_t)P[2] << 16) | ((uint32_t)P[3] << 24);
}
static uint64_t read64(const uint8_t *P) {
  return (uint64_t)P[0] | ((uint64_t)P[1] << 8) |
         ((uint64_t)P[2] << 16) | ((uint64_t)P[3] << 24) |
         ((uint64_t)P[4] << 32) | ((uint64_t)P[5] << 40) |
         ((uint64_t)P[6] << 48) | ((uint64_t)P[7] << 56);
}

// ────────────────────────────────────────────────────────────
// isValidELF
// ────────────────────────────────────────────────────────────
bool QISWaveELFSymbolParser::isValidELF(const uint8_t *Data, size_t Size) {
  if (Size < 16) return false;
  if (std::memcmp(Data, ELFMAG, 4) != 0) return false;
  if (Data[4] != ELFCLASS64) return false;
  if (Data[5] != ELFDATA2LSB) return false;
  return true;
}

// ────────────────────────────────────────────────────────────
// parseSymInfo
// ────────────────────────────────────────────────────────────
std::pair<uint8_t, uint8_t>
QISWaveELFSymbolParser::parseSymInfo(uint8_t Info) {
  return {(uint8_t)(Info >> 4), (uint8_t)(Info & 0xF)};
}

// ────────────────────────────────────────────────────────────
// sectionName
// ────────────────────────────────────────────────────────────
std::string QISWaveELFSymbolParser::sectionName(const QISParsedELF &ELF,
                                                  uint16_t Shndx) {
  // 特殊 section index
  if (Shndx == 0) return "*UNDEF*";
  if (Shndx == 0xFFF1) return "*ABS*";
  if (Shndx == 0xFFF2) return "*COM*";

  if (Shndx >= ELF.Sections.size()) return "*INV*";
  return ELF.SectionNames[Shndx];
}

// ────────────────────────────────────────────────────────────
// findSymbol
// ────────────────────────────────────────────────────────────
const QISParsedSymbol *
QISParsedELF::findSymbol(const std::string &Name) const {
  for (const auto &S : Symbols) {
    if (S.Name == Name) return &S;
  }
  return nullptr;
}

std::vector<const QISParsedSymbol *> QISParsedELF::getDefinedFuncs() const {
  std::vector<const QISParsedSymbol *> R;
  for (const auto &S : Symbols) {
    if (S.IsFunc() && S.IsDefined()) R.push_back(&S);
  }
  return R;
}

std::vector<const QISParsedSymbol *> QISParsedELF::getUndefinedRefs() const {
  std::vector<const QISParsedSymbol *> R;
  for (const auto &S : Symbols) {
    if (S.IsFunc() && !S.IsDefined()) R.push_back(&S);
  }
  return R;
}

// ────────────────────────────────────────────────────────────
// parse — 主入口
// ────────────────────────────────────────────────────────────
QISParsedELF
QISWaveELFSymbolParser::parse(const uint8_t *Data, size_t Size) {
  QISParsedELF ELF;

  if (!isValidELF(Data, Size)) {
    LLVM_DEBUG(dbgs() << "[QISELF] invalid ELF magic or class\n");
    return ELF;
  }
  if (Size < 64) {
    LLVM_DEBUG(dbgs() << "[QISELF] too small for ELF64 header\n");
    return ELF;
  }

  // 1. 解析 Ehdr (64 字节)
  const uint8_t *P = Data;
  std::memcpy(ELF.Header.Ident, P, 16);
  P += 16;
  ELF.Header.Type      = read16(P); P += 2;
  ELF.Header.Machine   = read16(P); P += 2;
  ELF.Header.Version   = read32(P); P += 4;
  ELF.Header.Entry     = read64(P); P += 8;
  ELF.Header.PHOffset  = read64(P); P += 8;
  ELF.Header.SHOffset  = read64(P); P += 8;
  ELF.Header.Flags     = read32(P); P += 4;
  ELF.Header.EHSize    = read16(P); P += 2;
  ELF.Header.PHEntSize = read16(P); P += 2;
  ELF.Header.PHNum     = read16(P); P += 2;
  ELF.Header.SHEntSize = read16(P); P += 2;
  ELF.Header.SHNum     = read16(P); P += 2;
  ELF.Header.SHStrNdx  = read16(P); P += 2;

  LLVM_DEBUG(dbgs() << "[QISELF] type=" << ELF.Header.Type
                    << " machine=0x" << std::hex << ELF.Header.Machine << std::dec
                    << " shnum=" << ELF.Header.SHNum
                    << " shstrndx=" << ELF.Header.SHStrNdx << "\n");

  // 2. 解析 Shdr 数组
  ELF.Sections.resize(ELF.Header.SHNum);
  for (uint16_t i = 0; i < ELF.Header.SHNum; ++i) {
    size_t Off = ELF.Header.SHOffset + (size_t)i * ELF.Header.SHEntSize;
    if (Off + 64 > Size) break;
    const uint8_t *Q = Data + Off;
    auto &S = ELF.Sections[i];
    S.Name      = read32(Q); Q += 4;
    S.Type      = read32(Q); Q += 4;
    S.Flags     = read64(Q); Q += 8;
    S.Addr      = read64(Q); Q += 8;
    S.Offset    = read64(Q); Q += 8;
    S.Size      = read64(Q); Q += 8;
    S.Link      = read32(Q); Q += 4;
    S.Info      = read32(Q); Q += 4;
    S.AddrAlign = read64(Q); Q += 8;
    S.EntSize   = read64(Q);
  }

  // 3. 解析 SHStrtab (.shstrtab)
  ELF.SectionNames.resize(ELF.Header.SHNum);
  if (ELF.Header.SHStrNdx < ELF.Sections.size()) {
    const auto &SHStr = ELF.Sections[ELF.Header.SHStrNdx];
    if (SHStr.Offset + SHStr.Size <= Size) {
      for (uint16_t i = 0; i < ELF.Header.SHNum; ++i) {
        const uint8_t *Q = Data + SHStr.Offset + ELF.Sections[i].Name;
        std::string Name;
        while (Q < Data + SHStr.Offset + SHStr.Size && *Q) {
          Name.push_back((char)*Q++);
        }
        ELF.SectionNames[i] = Name.empty() ? "*noname*" : Name;
        ELF.SectionByName[ELF.SectionNames[i]] = i;
      }
    }
  }

  // 4. 找 symtab + strtab
  const QISELF64Shdr *SymShdr = nullptr;
  const QISELF64Shdr *StrShdr = nullptr;
  for (const auto &S : ELF.Sections) {
    if (S.Type == SHT_SYMTAB) SymShdr = &S;
    if (S.Type == SHT_STRTAB && &S != SymShdr) {
      // 取 symtab.Link 指向的 strtab
    }
  }
  if (SymShdr && SymShdr->Link < ELF.Sections.size()) {
    StrShdr = &ELF.Sections[SymShdr->Link];
  }

  // 5. 解析 symtab
  if (SymShdr && StrShdr &&
      SymShdr->Offset + SymShdr->Size <= Size &&
      StrShdr->Offset + StrShdr->Size <= Size) {
    size_t N = (size_t)(SymShdr->Size / SymShdr->EntSize);
    ELF.Symbols.reserve(N);
    for (size_t i = 0; i < N; ++i) {
      const uint8_t *Q = Data + SymShdr->Offset + i * SymShdr->EntSize;
      QISParsedSymbol S;
      S.Name   = read32(Q); Q += 4;
      S.Info   = *Q++;
      S.Other  = *Q++;
      S.Shndx  = read16(Q); Q += 2;
      S.Value  = read64(Q); Q += 8;
      S.Size   = read64(Q);

      // 解析 name
      if (S.Name) {
        const uint8_t *NP = Data + StrShdr->Offset + S.Name;
        while (NP < Data + StrShdr->Offset + StrShdr->Size && *NP) {
          S.Name = 0;  // 重用 Name 字段为 offset — 先存, 再读
          break;       // 简化: 改用临时 string
        }
        // 重新读: 先存 offset
        uint32_t NameOff = S.Name;
        // 之前已经覆盖了, 修复:
        const uint8_t *QQ = Data + SymShdr->Offset + i * SymShdr->EntSize;
        NameOff = read32(QQ);
        const uint8_t *NPtr = Data + StrShdr->Offset + NameOff;
        std::string NameStr;
        while (NPtr < Data + StrShdr->Offset + StrShdr->Size && *NPtr) {
          NameStr.push_back((char)*NPtr++);
        }
        S.Name = NameStr;
      } else {
        S.Name = "";
      }

      // 解析 Bind/Type
      auto [Bind, Type] = QISWaveELFSymbolParser::parseSymInfo(S.Info);
      S.Bind = Bind;
      S.Type = Type;

      // 解析 Section name
      S.Section = QISWaveELFSymbolParser::sectionName(ELF, S.Shndx);

      ELF.Symbols.push_back(S);
      ELF.SymbolsBySection[S.Section].push_back(S);
    }
    LLVM_DEBUG(dbgs() << "[QISELF] parsed " << ELF.Symbols.size() << " symbols\n");
  }

  // 6. 解析 rela 段
  for (const auto &S : ELF.Sections) {
    if (S.Type != SHT_RELA) continue;
    if (S.Offset + S.Size > Size) continue;
    if (S.EntSize == 0) continue;
    size_t N = (size_t)(S.Size / S.EntSize);
    for (size_t i = 0; i < N; ++i) {
      const uint8_t *Q = Data + S.Offset + i * S.EntSize;
      QISParsedRela R;
      R.Offset   = read64(Q); Q += 8;
      R.Info     = read64(Q); Q += 8;
      R.Addend   = (int64_t)read64(Q);
      R.SymIndex = (uint32_t)(R.Info >> 32);
      R.Type     = (uint32_t)(R.Info & 0xFFFFFFFF);
      R.Section  = S.Name;  // 简化: 用 section index
      R.Section  = QISWaveELFSymbolParser::sectionName(ELF, (uint16_t)0);
      // 实际是 section name, 不是 offset
      // 找该 rela 段对应的 section (通过 sh_info 字段通常)
      // 简化: 用 shstrtab 解析
      if (S.Name) {
        const auto &SHStr = ELF.Sections[ELF.Header.SHStrNdx];
        if (SHStr.Offset + SHStr.Size <= Size) {
          const uint8_t *NP = Data + SHStr.Offset + S.Name;
          std::string N;
          while (NP < Data + SHStr.Offset + SHStr.Size && *NP) {
            N.push_back((char)*NP++);
          }
          // 去掉 .rela. 前缀
          if (N.size() > 6 && N.substr(0, 6) == ".rela.") {
            R.Section = N.substr(6);
          } else {
            R.Section = N;
          }
        }
      }
      // 解析 sym name
      if (R.SymIndex < ELF.Symbols.size()) {
        R.SymName = ELF.Symbols[R.SymIndex].Name;
      }
      ELF.Relas.push_back(R);
      ELF.RelasBySection[R.Section].push_back(R);
    }
  }
  LLVM_DEBUG(dbgs() << "[QISELF] parsed " << ELF.Relas.size() << " relocations\n");

  return ELF;
}

// ────────────────────────────────────────────────────────────
// parseFile
// ────────────────────────────────────────────────────────────
QISParsedELF
QISWaveELFSymbolParser::parseFile(const std::string &Path) {
  std::ifstream F(Path, std::ios::binary);
  if (!F) {
    LLVM_DEBUG(dbgs() << "[QISELF] cannot open: " << Path << "\n");
    return {};
  }
  std::ostringstream OSS;
  OSS << F.rdbuf();
  std::string Buf = OSS.str();
  return parse((const uint8_t *)Buf.data(), Buf.size());
}

} // namespace llvm
