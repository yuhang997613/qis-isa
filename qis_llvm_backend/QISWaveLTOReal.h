//===- QISWaveLTOReal.h - QISWave 真实 LTO (基于 ELF 解析) -*- C++ -*-===//
//
// 与 QISWaveLTO (启发式) 互补:
//   - QISWaveLTO: 轻量级, 直接扫描字节, 适合快速估算
//   - QISWaveLTOReal: 重量级, 解析完整 ELF, 重建真实调用图
//
// 真实 LTO API (类 llvm-lto2):
//   1. parseModules(Paths[])  → 解析所有 ELF
//   2. resolveCalls()         → 跨模块 CALL 重定位 → 真实调用图
//   3. crossModuleInline()    → 基于真实调用图内联
//   4. deadCodeElim()         → 基于真实 symbol resolution
//   5. emit()                 → 输出优化后的合并 ELF
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-23
//
//===----------------------------------------------------------------------===//

#ifndef QISWAVE_LTO_REAL_H
#define QISWAVE_LTO_REAL_H

#include "QISWaveELFSymbolParser.h"
#include "QISWaveLinker.h"

#include <cstdint>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace llvm {

// ── 真实调用图边 ──
struct QISRealCallEdge {
  std::string Caller;         // 调用方函数名
  std::string CallerSection;  // 调用方所在 section
  uint64_t    CallerOffset;   // 调用指令的偏移
  std::string Callee;         // 被调用方函数名
  std::string CalleeSection;  // 被调用方所在 section (resolved)
  bool        IsExternal;     // 是否跨模块
  bool        IsDirect;       // 是否直接调用 (PC-relative resolved)
};

// ── 真实内联决策 ──
struct QISRealInlineDecision {
  std::string Function;
  std::string InlinedInto;
  std::string Reason;         // "small", "single-call", "psi-helper", "qwt-helper"
  uint32_t    OriginalSize;
  uint32_t    AfterSize;
};

// ── 真实 GC 报告 ──
struct QISRealGCInfo {
  std::set<std::string>   LiveFunctions;
  std::set<std::string>   DeadFunctions;
  std::set<std::string>   LiveSymbols;
  std::set<std::string>   DeadSymbols;
  uint32_t RemovedFunctions = 0;
  uint32_t RemovedBytes = 0;
};

// ── 真实 LTO 报告 ──
struct QISRealLTOResult {
  std::vector<QISRealCallEdge>        CallGraph;
  std::vector<QISRealInlineDecision>  Inlines;
  QISRealGCInfo                       GC;
  uint32_t NumModulesIn = 0;
  uint32_t NumModulesOut = 0;
  uint32_t FunctionsIn = 0;
  uint32_t FunctionsOut = 0;
  uint64_t SizeIn = 0;
  uint64_t SizeOut = 0;
  float    ReductionPct = 0.0f;
};

// ═══════════════════════════════════════════════════════════
// QISWaveLTOReal
// ═══════════════════════════════════════════════════════════

class QISWaveLTOReal {
public:
  QISWaveLTOReal() = default;
  ~QISWaveLTOReal() = default;

  // ── 输入 ──
  bool addModuleFromFile(const std::string &Path);
  bool addModuleFromMemory(const std::string &Name,
                            const uint8_t *Data, size_t Size);

  // ── Pipeline ──
  bool resolveSymbols();
  bool buildCallGraph();
  bool crossModuleInline(uint32_t MaxInlineSize = 100);
  bool deadCodeElim(const std::string &Entry = "main");
  QISLinkedOutput emit();

  // ── 访问器 ──
  const std::vector<QISParsedELF> &getModules() const { return Modules; }
  const QISRealLTOResult &getResult() const { return Result; }

  // ── 配置 ──
  void setMaxInlineSize(uint32_t Bytes) { MaxInlineSize = Bytes; }
  void setKeepSymbols(const std::set<std::string> &S) { KeepSymbols = S; }

private:
  // 数据
  std::vector<QISParsedELF> Modules;
  std::map<std::string, const QISParsedSymbol *> SymbolTable;  // 全局符号表
  QISRealLTOResult Result;
  uint32_t MaxInlineSize = 100;
  std::set<std::string> KeepSymbols;
};

} // namespace llvm

#endif // QISWAVE_LTO_REAL_H
