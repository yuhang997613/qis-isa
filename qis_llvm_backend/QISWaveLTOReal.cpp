//===- QISWaveLTOReal.cpp - QISWave 真实 LTO 实现 -*- C++ -*-===//
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-23
//
//===----------------------------------------------------------------------===//

#include "QISWaveLTOReal.h"

#include "llvm/Support/Debug.h"

#include <algorithm>
#include <fstream>
#include <sstream>

#define DEBUG_TYPE "qiswave-lto-real"

namespace llvm {

// ────────────────────────────────────────────────────────────
// addModuleFromFile
// ────────────────────────────────────────────────────────────
bool QISWaveLTOReal::addModuleFromFile(const std::string &Path) {
  QISParsedELF ELF = QISWaveELFSymbolParser::parseFile(Path);
  if (ELF.Symbols.empty() && ELF.Sections.empty()) {
    LLVM_DEBUG(dbgs() << "[QISWaveLTOReal] failed to parse: " << Path << "\n");
    return false;
  }
  Result.SizeIn += 0;  // file size 需在外部计算
  for (const auto &S : ELF.Sections) {
    Result.SizeIn += S.Size;
  }
  Modules.push_back(std::move(ELF));
  Result.NumModulesIn++;
  return true;
}

// ────────────────────────────────────────────────────────────
// addModuleFromMemory
// ────────────────────────────────────────────────────────────
bool QISWaveLTOReal::addModuleFromMemory(const std::string &Name,
                                          const uint8_t *Data, size_t Size) {
  QISParsedELF ELF = QISWaveELFSymbolParser::parse(Data, Size);
  if (ELF.Symbols.empty() && ELF.Sections.empty()) {
    LLVM_DEBUG(dbgs() << "[QISWaveLTOReal] failed to parse memory: " << Name << "\n");
    return false;
  }
  (void)Name;
  for (const auto &S : ELF.Sections) Result.SizeIn += S.Size;
  Modules.push_back(std::move(ELF));
  Result.NumModulesIn++;
  return true;
}

// ────────────────────────────────────────────────────────────
// resolveSymbols
// ────────────────────────────────────────────────────────────
bool QISWaveLTOReal::resolveSymbols() {
  SymbolTable.clear();

  // 1. 多遍: 先 LOCAL 符号, 后 GLOBAL
  // 第一遍: LOCAL
  for (const auto &M : Modules) {
    for (const auto &S : M.Symbols) {
      if (S.Bind == /*STB_LOCAL*/ 0 && S.IsDefined()) {
        // LOCAL 限定在模块内
        // 简化: 也加入全局表 (key: ModuleName::SymName)
        // 实际 LOCAL 不应跨模块
      }
    }
  }
  // 第二遍: GLOBAL / WEAK
  for (const auto &M : Modules) {
    for (const auto &S : M.Symbols) {
      if (S.IsGlobal() && S.IsDefined()) {
        auto It = SymbolTable.find(S.Name);
        if (It == SymbolTable.end()) {
          SymbolTable[S.Name] = &S;
        } else {
          // 重复定义: 取第一个 (真实 LTO 会报 weak/strong 冲突)
          LLVM_DEBUG(dbgs() << "[QISWaveLTOReal] duplicate symbol: " << S.Name << "\n");
        }
      }
    }
  }

  // 第三遍: 解析未定义符号
  uint32_t NumUndef = 0;
  for (const auto &M : Modules) {
    for (const auto &S : M.Symbols) {
      if (!S.IsDefined() && !S.Name.empty()) {
        NumUndef++;
        // 检查是否能在 SymbolTable 中找到
        if (SymbolTable.find(S.Name) == SymbolTable.end()) {
          LLVM_DEBUG(dbgs() << "[QISWaveLTOReal] unresolved: " << S.Name << "\n");
        }
      }
    }
  }
  LLVM_DEBUG(dbgs() << "[QISWaveLTOReal] resolved " << SymbolTable.size()
                    << " symbols, " << NumUndef << " undefined refs\n");
  return true;
}

// ────────────────────────────────────────────────────────────
// buildCallGraph — 真实调用图
// ────────────────────────────────────────────────────────────
bool QISWaveLTOReal::buildCallGraph() {
  Result.CallGraph.clear();

  // 策略: 扫描每个模块的 .rela.text (CALL 的重定位)
  //       → 找到 caller function, callee symbol
  //       → 查 SymbolTable 解析 callee section

  for (const auto &M : Modules) {
    // 1. 找 caller function: 对 .text 中每个符号
    auto TextFuncs = M.getDefinedFuncs();

    // 2. 对每个 .rela.text 重定位
    auto TextRelas = M.RelasBySection.count(".text")
                       ? M.RelasBySection.at(".text")
                       : std::vector<QISParsedRela>{};

    for (const auto &R : TextRelas) {
      // 找此重定位所在的 caller function
      // 通过偏移二分查找
      std::string Caller;
      std::string CallerSec;
      for (const auto *F : TextFuncs) {
        if (F->Section == ".text" &&
            R.Offset >= F->Value &&
            R.Offset < F->Value + F->Size) {
          Caller = F->Name;
          CallerSec = F->Section;
          break;
        }
      }
      if (Caller.empty()) continue;

      // 解析 callee
      std::string CalleeSec;
      auto It = SymbolTable.find(R.SymName);
      bool IsExternal = (It != SymbolTable.end() &&
                         It->second->Section != CallerSec);
      if (It != SymbolTable.end()) {
        CalleeSec = It->second->Section;
      }

      QISRealCallEdge Edge;
      Edge.Caller = Caller;
      Edge.CallerSection = CallerSec;
      Edge.CallerOffset = R.Offset;
      Edge.Callee = R.SymName;
      Edge.CalleeSection = CalleeSec;
      Edge.IsExternal = IsExternal;
      Edge.IsDirect = true;
      Result.CallGraph.push_back(Edge);
    }
  }

  LLVM_DEBUG(dbgs() << "[QISWaveLTOReal] call graph: "
                    << Result.CallGraph.size() << " edges\n");
  return true;
}

// ────────────────────────────────────────────────────────────
// crossModuleInline
// ────────────────────────────────────────────────────────────
bool QISWaveLTOReal::crossModuleInline(uint32_t MaxInlineSize) {
  (void)MaxInlineSize;
  Result.Inlines.clear();

  // 1. 统计每个函数被调用次数
  std::map<std::string, int> CallCount;
  for (const auto &E : Result.CallGraph) {
    CallCount[E.Callee]++;
  }

  // 2. 决定内联: 小函数 + 调用次数少 + 跨模块
  for (const auto &M : Modules) {
    for (const auto &S : M.Symbols) {
      if (!S.IsFunc() || !S.IsDefined()) continue;
      if (S.Size > MaxInlineSize) continue;
      if (S.Size == 0) continue;

      bool IsPSI = (S.Name.find("psi_") != std::string::npos) ||
                   (S.Name.find("_psi_") != std::string::npos);
      bool IsQWT = (S.Name.find("qwt_") != std::string::npos) ||
                   (S.Name.find("_qwt_") != std::string::npos);

      if (IsPSI || IsQWT) {
        QISRealInlineDecision D;
        D.Function = S.Name;
        // 找调用方
        for (const auto &E : Result.CallGraph) {
          if (E.Callee == S.Name) {
            D.InlinedInto = E.Caller;
            break;
          }
        }
        D.Reason = IsQWT ? "qwt-helper" : "psi-helper";
        D.OriginalSize = (uint32_t)S.Size;
        D.AfterSize = 0;
        Result.Inlines.push_back(D);
      }
    }
  }

  LLVM_DEBUG(dbgs() << "[QISWaveLTOReal] decided "
                    << Result.Inlines.size() << " inlines\n");
  return true;
}

// ────────────────────────────────────────────────────────────
// deadCodeElim
// ────────────────────────────────────────────────────────────
bool QISWaveLTOReal::deadCodeElim(const std::string &Entry) {
  // 1. 标记入口可达
  std::set<std::string> Live;
  Live.insert(Entry);
  for (const auto &S : KeepSymbols) Live.insert(S);

  // 2. 迭代 mark
  bool Changed = true;
  while (Changed) {
    Changed = false;
    for (const auto &E : Result.CallGraph) {
      if (Live.count(E.Caller) && !Live.count(E.Callee)) {
        Live.insert(E.Callee);
        Changed = true;
      }
    }
  }

  // 3. 标记所有 live 函数引用的全局
  for (const auto &M : Modules) {
    for (const auto &S : M.Symbols) {
      if (Live.count(S.Name)) {
        for (const auto &R : M.Relas) {
          if (R.Offset < S.Size) {  // 简化
            Result.GC.LiveSymbols.insert(R.SymName);
          }
        }
      }
    }
  }

  // 4. 记录结果
  for (const auto &M : Modules) {
    for (const auto &S : M.Symbols) {
      if (!S.IsFunc()) continue;
      if (Live.count(S.Name)) {
        Result.GC.LiveFunctions.insert(S.Name);
      } else {
        Result.GC.DeadFunctions.insert(S.Name);
        Result.GC.RemovedFunctions++;
        Result.GC.RemovedBytes += (uint32_t)S.Size;
      }
    }
  }

  LLVM_DEBUG(dbgs() << "[QISWaveLTOReal] DCE: live=" << Result.GC.LiveFunctions.size()
                    << " dead=" << Result.GC.DeadFunctions.size()
                    << " removed=" << Result.GC.RemovedBytes << " bytes\n");
  return true;
}

// ────────────────────────────────────────────────────────────
// emit — 输出合并的 QISLinkedOutput
// ────────────────────────────────────────────────────────────
QISLinkedOutput QISWaveLTOReal::emit() {
  QISLinkedOutput Output;
  Output.Entry = "main";

  // 合并 sections (按 LTO 决策移除内联函数 + 死代码)
  std::set<std::string> InlinedFuncs;
  for (const auto &D : Result.Inlines) InlinedFuncs.insert(D.Function);

  for (const auto &M : Modules) {
    for (size_t i = 0; i < M.Sections.size(); ++i) {
      if (i >= M.SectionNames.size()) continue;
      const auto &Name = M.SectionNames[i];
      if (Name.empty() || Name[0] == '*') continue;

      // 跳过死函数所在 section
      bool Skip = false;
      for (const auto &S : M.Symbols) {
        if (S.Shndx == i && S.IsFunc() &&
            Result.GC.DeadFunctions.count(S.Name) &&
            !KeepSymbols.count(S.Name)) {
          Skip = true;
          break;
        }
      }
      if (Skip) continue;

      QISSection Sec;
      Sec.Name = Name;
      Sec.Flags = (uint32_t)M.Sections[i].Flags;
      Sec.Size = (uint32_t)M.Sections[i].Size;
      // 简化: section data 不复制 (解析时未保存)
      Sec.Data = {};

      Output.Sections[Name] = Sec;
      Result.SizeOut += Sec.Size;
    }
  }

  // 统计
  Result.FunctionsIn = 0;
  for (const auto &M : Modules) {
    for (const auto &S : M.Symbols) {
      if (S.IsFunc() && S.IsDefined()) Result.FunctionsIn++;
    }
  }
  Result.FunctionsOut = Result.GC.LiveFunctions.size();
  Result.NumModulesOut = 1;
  if (Result.SizeIn > 0) {
    Result.ReductionPct = 100.0f *
        float(Result.SizeIn - Result.SizeOut) / float(Result.SizeIn);
  }
  return Output;
}

} // namespace llvm
