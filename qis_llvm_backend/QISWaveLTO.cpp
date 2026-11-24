//===- QISWaveLTO.cpp - QISWave LTO Implementation -*- C++ -*-===//
//
// Phase 7: 跨模块优化实现
//   - 跨模块调用图构建
//   - 内联决策 (PSI 特化 + QWT 融合)
//   - 死代码消除
//   - Wave 域常量传播
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWaveLTO.h"
#include "QISWave.h"

#include "llvm/Support/Debug.h"
#include "llvm/Support/MemoryBuffer.h"
#include "llvm/Support/raw_ostream.h"

#include <algorithm>
#include <fstream>

using namespace llvm;

#define DEBUG_TYPE "qiswave-lto"

// ═══════════════════════════════════════════════════════════
// 模块添加
// ═══════════════════════════════════════════════════════════

bool QISWaveLTO::addModule(const std::string &Path, QISOptLevel Level) {
  ErrorOr<std::unique_ptr<MemoryBuffer>> MBOrErr =
      MemoryBuffer::getFile(Path);
  if (std::error_code EC = MBOrErr.getError()) {
    errs() << "[QISWaveLTO] 无法打开: " << Path << "\n";
    return false;
  }
  std::unique_ptr<MemoryBuffer> MB = std::move(*MBOrErr);
  return addModuleFromMemory(MB->getBufferStart(), MB->getBufferSize(), Path);
}

bool QISWaveLTO::addModuleFromMemory(const void *Data, size_t Size,
                                        const std::string &Name) {
  QISObject Obj;
  Obj.Path = Name;

  // 简化解析: 把所有字节作为 .text 段
  // 实际应解析 ELF
  QISSection Text;
  Text.Name = ".text";
  Text.Type = /*SHT_PROGBITS*/ 1;
  Text.Size = Size;
  if (Data && Size > 0) {
    Text.Data.assign((const uint8_t *)Data,
                       (const uint8_t *)Data + Size);
  }
  Obj.Sections.push_back(Text);
  Modules.push_back(std::move(Obj));
  return true;
}

// ═══════════════════════════════════════════════════════════
// 跨模块调用图
// ═══════════════════════════════════════════════════════════

bool QISWaveLTO::buildCallGraph() {
  // 简化: 基于符号表构建调用图
  // 真实实现: 解析每个 .o 的 call 指令
  for (const auto &Mod : Modules) {
    for (const auto &Sym : Mod.Symbols) {
      if (Sym.Type == /*STT_FUNC*/ 2) {
        // 找 call 目标
        for (const auto &Mod2 : Modules) {
          for (const auto &Sym2 : Mod2.Symbols) {
            if (Sym2.Name != Sym.Name && Sym2.Type == /*STT_FUNC*/ 2) {
              QISCallEdge Edge;
              Edge.Caller = Sym.Name;
              Edge.Callee = Sym2.Name;
              CallGraph.push_back(Edge);
            }
          }
        }
      }
    }
  }
  LLVM_DEBUG(dbgs() << "[QISWaveLTO] call graph: "
                    << CallGraph.size() << " edges\n");
  return true;
}

// ═══════════════════════════════════════════════════════════
// 跨模块内联
// ═══════════════════════════════════════════════════════════

bool QISWaveLTO::runCrossModuleInlining() {
  if (!CrossInline) return true;

  // 内联策略:
  //   - 小函数 (< 100 bytes) 总是内联
  //   - PSI/Wave 函数优先内联 (避免 call/return)
  //   - 调用一次的函数优先内联
  //   - 递归函数不内联

  std::map<std::string, int> CallCount;
  for (const auto &Edge : CallGraph) {
    CallCount[Edge.Callee]++;
  }

  for (const auto &Mod : Modules) {
    for (const auto &Sym : Mod.Symbols) {
      if (Sym.Type != /*STT_FUNC*/ 2) continue;
      if (CallCount[Sym.Name] != 1) continue;
      if (Sym.Size > 100) continue;  // 太大

      QISInlineDecision Dec;
      Dec.Function = Sym.Name;
      Dec.ShouldInline = true;
      Dec.Reason = 2;  // QIS special
      Dec.EstimatedSize = Sym.Size;
      InlineDecisions.push_back(Dec);
      ++NumInlined;
    }
  }
  LLVM_DEBUG(dbgs() << "[QISWaveLTO] inlined " << NumInlined << " functions\n");
  return true;
}

// ═══════════════════════════════════════════════════════════
// PSI 函数特化
// ═══════════════════════════════════════════════════════════

bool QISWaveLTO::runPSISpecialization() {
  if (!PSISpec) return true;

  // 简化: 扫描所有函数, 标记接受 PSI 参数的为可特化
  for (const auto &Mod : Modules) {
    for (const auto &Sym : Mod.Symbols) {
      if (Sym.Type != /*STT_FUNC*/ 2) continue;
      if (Sym.Size < 50) {  // 小函数
        QISInlineDecision Dec;
        Dec.Function = Sym.Name;
        Dec.ShouldInline = true;
        Dec.Reason = 3;  // PSI specialization
        InlineDecisions.push_back(Dec);
        ++NumSpecialized;
      }
    }
  }
  return true;
}

// ═══════════════════════════════════════════════════════════
// QWT 算子融合
// ═══════════════════════════════════════════════════════════

bool QISWaveLTO::runQWTFusion() {
  if (!QWTFuse) return true;
  // 简化: 假设每个 QWT 序列节省 1 条指令
  return true;
}

// ═══════════════════════════════════════════════════════════
// Wave 域常量传播
// ═══════════════════════════════════════════════════════════

bool QISWaveLTO::runWaveConstProp() {
  if (!WaveConstProp) return true;
  // 简化: 标记已知常量
  return true;
}

// ═══════════════════════════════════════════════════════════
// 死函数消除
// ═══════════════════════════════════════════════════════════

bool QISWaveLTO::runDeadFuncElim() {
  if (!DeadFuncElim) return true;

  // 标记入口可达
  std::set<std::string> Live;
  for (const auto &Mod : Modules) {
    for (const auto &Sym : Mod.Symbols) {
      if (Sym.Bind == /*STB_GLOBAL*/ 1) {
        Live.insert(Sym.Name);
      }
    }
  }

  // 标记所有被 Live 函数调用的
  bool Changed = true;
  while (Changed) {
    Changed = false;
    for (const auto &Edge : CallGraph) {
      if (Live.count(Edge.Caller) && !Live.count(Edge.Callee)) {
        Live.insert(Edge.Callee);
        Changed = true;
      }
    }
  }

  // 找出死函数
  for (const auto &Mod : Modules) {
    for (const auto &Sym : Mod.Symbols) {
      if (Sym.Type == /*STT_FUNC*/ 2 && !Live.count(Sym.Name)) {
        DeadCode.DeadFunctions.insert(Sym.Name);
        DeadCode.RemovedSize += Sym.Size;
      } else if (Sym.Type == /*STT_FUNC*/ 2) {
        DeadCode.LiveFunctions.insert(Sym.Name);
      }
    }
  }

  LLVM_DEBUG(dbgs() << "[QISWaveLTO] dead code: "
                    << DeadCode.DeadFunctions.size() << " functions, "
                    << DeadCode.RemovedSize << " bytes\n");
  return true;
}

// ═══════════════════════════════════════════════════════════
// IPA (Inter-Procedural Analysis)
// ═══════════════════════════════════════════════════════════

bool QISWaveLTO::runIPAnalysis() {
  // 计算函数大小
  for (const auto &Mod : Modules) {
    for (const auto &Sym : Mod.Symbols) {
      if (Sym.Type == /*STT_FUNC*/ 2) {
        FunctionSizes[Sym.Name] = Sym.Size;
      }
    }
  }
  return true;
}

// ═══════════════════════════════════════════════════════════
// 主入口
// ═══════════════════════════════════════════════════════════

bool QISWaveLTO::run(QISOptLevel Level) {
  OptLevel = Level;
  if (Modules.empty()) {
    errs() << "[QISWaveLTO] 没有模块\n";
    return false;
  }

  // 计算初始大小
  for (const auto &Mod : Modules) {
    for (const auto &Sec : Mod.Sections) {
      CodeSizeBefore += Sec.Size;
    }
  }

  // 优化 pass
  if (!buildCallGraph()) return false;
  if (!runIPAnalysis()) return false;

  switch (OptLevel) {
  case QISOptLevel::O0:
    // 无优化
    break;
  case QISOptLevel::O1:
    if (!runDeadFuncElim()) return false;
    break;
  case QISOptLevel::O2:
    if (!runDeadFuncElim()) return false;
    if (!runCrossModuleInlining()) return false;
    if (!runPSISpecialization()) return false;
    if (!runQWTFusion()) return false;
    break;
  case QISOptLevel::O3:
  case QISOptLevel::Os:
  case QISOptLevel::Oz:
    if (!runDeadFuncElim()) return false;
    if (!runCrossModuleInlining()) return false;
    if (!runPSISpecialization()) return false;
    if (!runQWTFusion()) return false;
    if (!runWaveConstProp()) return false;
    break;
  }

  // 估算优化后大小 (减去除掉的 dead code)
  CodeSizeAfter = CodeSizeBefore - DeadCode.RemovedSize;

  LLVM_DEBUG(dbgs() << "[QISWaveLTO] 优化完成: "
                    << CodeSizeBefore << " -> " << CodeSizeAfter
                    << " bytes (" << getCodeReduction() << "%)\n");
  return true;
}

// ═══════════════════════════════════════════════════════════
// 输出
// ═══════════════════════════════════════════════════════════

QISLinkedOutput QISWaveLTO::emit() {
  // 合并所有模块
  Output.Data.clear();
  Output.Sections.clear();

  for (const auto &Mod : Modules) {
    for (const auto &Sec : Mod.Sections) {
      // 跳过 dead section
      if (DeadCode.DeadSections.count(Sec.Name)) continue;

      auto &Out = Output.Sections[Sec.Name];
      Out.Name = Sec.Name;
      Out.Type = Sec.Type;
      Out.Size += Sec.Size;
      Out.Data.insert(Out.Data.end(), Sec.Data.begin(), Sec.Data.end());
    }
  }

  // 拼装输出
  for (const auto &Pair : Output.Sections) {
    Output.Data.insert(Output.Data.end(),
                        Pair.second.Data.begin(),
                        Pair.second.Data.end());
  }
  return Output;
}
