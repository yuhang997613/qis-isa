//===- QISWaveThinLTO.h - QISWave ThinLTO (可扩展 LTO) -*- C++ -*-===//
//
// ThinLTO 架构: 编译期生成摘要, 链接期做决策, 后端期应用
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef QISWAVE_THINLTO_H
#define QISWAVE_THINLTO_H

#include "QISWaveLTO.h"

#include <map>
#include <set>
#include <string>
#include <vector>

namespace llvm {

// ── 摘要条目 ──
struct QISSummaryEntry {
  std::string ModuleId;
  std::string FunctionName;
  uint32_t    FunctionSize = 0;
  uint32_t    CallCount = 0;
  std::set<std::string> Callees;
  std::set<std::string> ReferencedGlobals;
  bool        IsExported = false;
  bool        IsPSIHelper = false;
  bool        IsQWTHelper = false;
  uint32_t    Hotness = 0;
};

struct QISThinLTOIndex {
  std::vector<QISSummaryEntry> Entries;
  std::map<std::string, std::vector<QISSummaryEntry *>> ByFunction;
  std::set<std::string> ExportedSymbols;
};

// ── 内联候选 ──
struct QISInlineCandidate {
  std::string Function;
  std::string Target;
  int Priority = 0;       // 优先级 (越大越优)
  std::string Reason;
};

class QISWaveThinLTO {
public:
  QISWaveThinLTO() = default;
  ~QISWaveThinLTO() = default;

  /// 编译阶段: 为每个模块生成摘要
  bool compile(const std::string &Path);

  /// 链接阶段: 合并所有摘要, 建立 cross-module index
  bool runIndex();

  /// 后端阶段: 应用摘要决策, 生成代码
  bool runBackend(QISOptLevel Level = QISOptLevel::O2);

  /// 发出最终输出
  QISLinkedOutput emit();

  // ── 配置 ──
  void setMaxInliningSize(uint32_t Bytes) { MaxInlineSize = Bytes; }
  void setThinLTOThreads(unsigned N) { Threads = N; }

  // ── 统计 ──
  size_t getNumModules() const { return Summaries.size(); }
  size_t getNumEntries() const { return Index.Entries.size(); }
  size_t getNumInlineCandidates() const { return InlineCandidates.size(); }
  uint32_t getNumDecidedInlines() const { return NumDecidedInlines; }

private:
  QISSummaryEntry parseSummary(const std::string &Path);
  void computeInlineCandidates();
  void emitCrossModuleImports(const QISSummaryEntry &S);

  std::vector<QISSummaryEntry> Summaries;
  QISThinLTOIndex               Index;
  std::vector<QISInlineCandidate> InlineCandidates;

  uint32_t MaxInlineSize = 100;
  unsigned Threads = 1;

  // 统计
  uint32_t NumDecidedInlines = 0;
};

} // namespace llvm

#endif // QISWAVE_THINLTO_H
