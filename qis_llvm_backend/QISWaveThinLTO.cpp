//===- QISWaveThinLTO.cpp - QISWave ThinLTO Implementation -*- C++ -*-===//
//
// Phase 7: ThinLTO 实现 (3 阶段: compile / index / backend)
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWaveThinLTO.h"
#include "QISWave.h"

#include "llvm/Support/Debug.h"
#include "llvm/Support/MemoryBuffer.h"
#include "llvm/Support/raw_ostream.h"

#include <fstream>

using namespace llvm;

#define DEBUG_TYPE "qiswave-thinlto"

// ═══════════════════════════════════════════════════════════
// 编译阶段: 生成摘要
// ═══════════════════════════════════════════════════════════

bool QISWaveThinLTO::compile(const std::string &Path) {
  ErrorOr<std::unique_ptr<MemoryBuffer>> MBOrErr =
      MemoryBuffer::getFile(Path);
  if (std::error_code EC = MBOrErr.getError()) {
    errs() << "[QISWaveThinLTO] 无法打开: " << Path << "\n";
    return false;
  }
  std::unique_ptr<MemoryBuffer> MB = std::move(*MBOrErr);

  QISSummaryEntry Entry = parseSummary(Path);
  Summaries.push_back(Entry);

  LLVM_DEBUG(dbgs() << "[QISWaveThinLTO] compiled summary for "
                    << Path << " funcs=" << Entry.Callees.size() << "\n");
  return true;
}

QISSummaryEntry QISWaveThinLTO::parseSummary(const std::string &Path) {
  QISSummaryEntry E;
  E.ModuleId = Path;

  // 简化: 实际应解析 LLVM bitcode summary
  // 这里标记一些常见模式
  E.IsPSIHelper = (Path.find("psi") != std::string::npos);
  E.IsQWTHelper = (Path.find("qwt") != std::string::npos);

  return E;
}

// ═══════════════════════════════════════════════════════════
// 索引阶段: 合并摘要
// ═══════════════════════════════════════════════════════════

bool QISWaveThinLTO::runIndex() {
  // 合并所有摘要
  Index.Entries.clear();
  Index.ByFunction.clear();
  Index.ExportedSymbols.clear();

  for (auto &S : Summaries) {
    Index.Entries.push_back(S);
    // 简化: 添加到 by function 索引
    for (const auto &Callee : S.Callees) {
      QISSummaryEntry *Ptr = &Index.Entries.back();
      Index.ByFunction[Callee].push_back(Ptr);
    }
  }

  // 标记 exported symbols
  for (const auto &E : Index.Entries) {
    if (E.IsExported) {
      Index.ExportedSymbols.insert(E.FunctionName);
    }
  }

  LLVM_DEBUG(dbgs() << "[QISWaveThinLTO] index built: "
                    << Index.Entries.size() << " entries, "
                    << Index.ExportedSymbols.size() << " exports\n");

  // 计算内联候选
  computeInlineCandidates();
  return true;
}

void QISWaveThinLTO::computeInlineCandidates() {
  InlineCandidates.clear();
  for (const auto &E : Index.Entries) {
    for (const auto &Callee : E.Callees) {
      // 简化: 找到对应 callee 摘要
      bool IsPSI = E.IsPSIHelper;
      bool IsQWT = E.IsQWTHelper;

      if (IsPSI || IsQWT) {
        QISInlineCandidate C;
        C.Function = Callee;
        C.Target = E.FunctionName;
        C.Priority = IsQWT ? 10 : 5;  // QWT 优先
        C.Reason = IsQWT ? "QWT fusion" : "PSI spec";
        InlineCandidates.push_back(C);
      }
    }
  }
}

void QISWaveThinLTO::emitCrossModuleImports(const QISSummaryEntry &S) {
  // 简化: 把 imports 写入文件 (LLVM ThinLTO bitcode writer)
  LLVM_DEBUG(dbgs() << "[QISWaveThinLTO] emit imports for "
                    << S.ModuleId << "\n");
}

// ═══════════════════════════════════════════════════════════
// 后端阶段: 应用摘要决策
// ═══════════════════════════════════════════════════════════

bool QISWaveThinLTO::runBackend(QISOptLevel Level) {
  for (const auto &Cand : InlineCandidates) {
    if (Cand.Priority > 0) {
      ++NumDecidedInlines;
    }
  }

  for (const auto &S : Summaries) {
    emitCrossModuleImports(S);
  }

  LLVM_DEBUG(dbgs() << "[QISWaveThinLTO] backend done: "
                    << NumDecidedInlines << " inlines\n");
  return true;
}

// ═══════════════════════════════════════════════════════════
// 输出
// ═══════════════════════════════════════════════════════════

QISLinkedOutput QISWaveThinLTO::emit() {
  QISLinkedOutput Output;
  // 简化: 把摘要合并
  for (const auto &E : Index.Entries) {
    QISSection Sec;
    Sec.Name = ".lto.summary";
    Sec.Size = E.Callees.size() * 8;
    Output.Sections[Sec.Name] = Sec;
  }
  return Output;
}
