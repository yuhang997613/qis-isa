//===- QISWaveLTO.h - QISWave Link-Time Optimization -*- C++ -*-===//
//
// 跨模块优化: 全程序可见的 IR 优化 + QIS 特有 Pass
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef QISWAVE_LTO_H
#define QISWAVE_LTO_H

#include "QISWaveLinker.h"

#include <cstdint>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace llvm {

// ── 优化级别 ──
enum class QISOptLevel {
  O0,    // 无优化
  O1,    // 基础
  O2,    // 标准
  O3,    // 激进
  Os,    // 尺寸
  Oz     // 最小尺寸
};

// ── 跨模块调用图 ──
struct QISCallEdge {
  std::string Caller;
  std::string Callee;
  int         CallSiteId = 0;
  bool        IsIndirect = false;
  uint32_t    Hotness = 0;  // profile-guided
};

// ── 内联决策 ──
struct QISInlineDecision {
  std::string Function;
  std::string InlinedInto;
  bool        ShouldInline = false;
  int         Reason = 0;  // 0=size, 1=hotness, 2=QIS_special, ...
  uint32_t    EstimatedSize = 0;
};

// ── 死代码信息 ──
struct QISDeadCodeInfo {
  std::set<std::string> LiveFunctions;
  std::set<std::string> LiveSections;
  std::set<std::string> DeadFunctions;
  std::set<std::string> DeadSections;
  uint32_t RemovedSize = 0;
};

// ═══════════════════════════════════════════════════════════
// QISWaveLTO
// ═══════════════════════════════════════════════════════════

class QISWaveLTO {
public:
  QISWaveLTO() = default;
  ~QISWaveLTO() = default;

  /// 添加模块 (LLVM bitcode 或 QIS ELF)
  bool addModule(const std::string &Path, QISOptLevel Level = QISOptLevel::O2);
  bool addModuleFromMemory(const void *Data, size_t Size,
                            const std::string &Name = "<lto_module>");

  /// 主入口: 运行 LTO 优化
  bool run(QISOptLevel Level = QISOptLevel::O2);

  /// 发出最终输出
  QISLinkedOutput emit();

  /// 启用 QIS 特定优化
  void enablePSISpecialization(bool On = true) { PSISpec = On; }
  void enableQWTFusion(bool On = true) { QWTFuse = On; }
  void enableWaveConstProp(bool On = true) { WaveConstProp = On; }
  void enableDeadFuncElim(bool On = true) { DeadFuncElim = On; }
  void enableCrossModuleInlining(bool On = true) { CrossInline = On; }

  // ── 访问器 ──
  const std::vector<QISCallEdge> &getCallGraph() const { return CallGraph; }
  const std::vector<QISInlineDecision> &getInlineDecisions() const {
    return InlineDecisions;
  }
  const QISDeadCodeInfo &getDeadCodeInfo() const { return DeadCode; }

  // ── 统计 ──
  uint32_t getNumInlined() const { return NumInlined; }
  uint32_t getNumSpecialized() const { return NumSpecialized; }
  uint32_t getNumDeadRemoved() const { return DeadCode.RemovedSize; }
  uint32_t getCodeSizeBefore() const { return CodeSizeBefore; }
  uint32_t getCodeSizeAfter() const { return CodeSizeAfter; }
  float getCodeReduction() const {
    if (CodeSizeBefore == 0) return 0;
    return 100.0f * (CodeSizeBefore - CodeSizeAfter) / CodeSizeBefore;
  }

private:
  // ── 内部 Pass ──
  bool buildCallGraph();
  bool runCrossModuleInlining();
  bool runPSISpecialization();
  bool runQWTFusion();
  bool runWaveConstProp();
  bool runDeadFuncElim();
  bool runIPAnalysis();

  // 数据
  std::vector<QISObject>          Modules;
  QISLinkedOutput                 Output;
  QISOptLevel                     OptLevel = QISOptLevel::O2;
  QISDeadCodeInfo                 DeadCode;

  std::vector<QISCallEdge>        CallGraph;
  std::vector<QISInlineDecision>  InlineDecisions;
  std::map<std::string, uint32_t> FunctionSizes;

  // 开关
  bool PSISpec = true;
  bool QWTFuse = true;
  bool WaveConstProp = true;
  bool DeadFuncElim = true;
  bool CrossInline = true;

  // 统计
  uint32_t NumInlined = 0;
  uint32_t NumSpecialized = 0;
  uint32_t CodeSizeBefore = 0;
  uint32_t CodeSizeAfter = 0;
};

} // namespace llvm

#endif // QISWAVE_LTO_H
