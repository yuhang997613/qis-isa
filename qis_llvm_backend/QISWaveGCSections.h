//===- QISWaveGCSections.h - QISWave --gc-sections -*- C++ -*-===//
//
// 未使用 section 裁剪: 标记-清扫式 (mark-and-sweep) 死代码消除
// 从链接后输出中移除无引用的 section, 减小可执行文件体积
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-23
//
//===----------------------------------------------------------------------===//

#ifndef QISWAVE_GCSECTIONS_H
#define QISWAVE_GCSECTIONS_H

#include "QISWaveELFSymbolParser.h"
#include "QISWaveLinker.h"

#include <cstdint>
#include <set>
#include <string>
#include <vector>

namespace llvm {

// ── 引用关系图 ──
struct QISSectionRef {
  std::string FromSection;   // 引用方
  std::string ToSection;     // 被引用方
  std::string Symbol;        // 引用的符号名
  uint32_t    Offset;        // 引用在 FromSection 中的偏移
  bool        IsCode;        // 来自代码段
};

// ── GC 报告 ──
struct QISGCSectionsReport {
  std::set<std::string>   LiveSections;
  std::set<std::string>   DeadSections;
  std::vector<QISSectionRef> Refs;
  uint64_t TotalBefore = 0;       // 输入总字节
  uint64_t TotalAfter  = 0;       // 输出总字节
  uint64_t RemovedSize = 0;       // 移除的字节数
  float    ReductionPct = 0.0f;  // 减小百分比
  uint32_t NumRefs = 0;           // 引用总数
};

// ── GC 配置 ──
struct QISGCConfig {
  // 是否保留 entry 函数所在 section
  bool KeepEntry = true;
  // 是否保留 .init/.fini
  bool KeepInit = true;
  // 是否保留所有 SHF_ALLOC (载入到内存的) 即使未引用
  bool KeepAlloc = false;
  // KEEP() 指令符号: 这些符号所在的 section 永不被 GC
  std::set<std::string> KeepSymbols;
  // 永不被 GC 的 section 名称 (前缀匹配)
  std::set<std::string> KeepSectionPrefixes;
  // 是否输出 verbose 日志
  bool Verbose = false;
};

// ═══════════════════════════════════════════════════════════
// QISWaveGCSections
// ═══════════════════════════════════════════════════════════

class QISWaveGCSections {
public:
  QISWaveGCSections() = default;
  ~QISWaveGCSections() = default;

  /// 主入口: 跑 GC, 返回裁剪后的输出
  QISLinkedOutput run(QISLinkedOutput &Input, const std::string &Entry,
                      const QISGCConfig &Cfg = {});

  /// 从 object 列表直接做 GC (先 merge, 再 GC)
  QISLinkedOutput runFromObjects(std::vector<QISObject> &Objects,
                                  const std::string &Entry,
                                  const QISGCConfig &Cfg = {});

  /// 标记入口可达 (对外暴露以便测试)
  std::set<std::string> markRootReachable(const QISLinkedOutput &Input,
                                          const std::string &Entry,
                                          const QISGCConfig &Cfg);

  /// 标记单符号可达
  void markReachable(const QISLinkedOutput &Input,
                     const std::string &SymName,
                     std::set<std::string> &Reachable,
                     const QISGCConfig &Cfg);

  /// 真实符号表驱动的 GC: 输入 ELF 字节流, 解析符号 + 重定位
  QISLinkedOutput runFromELF(const uint8_t *Data, size_t Size,
                              const std::string &Entry,
                              const QISGCConfig &Cfg = {});

  /// 真实符号表驱动的 GC: 输入 ELF 文件
  QISLinkedOutput runFromFile(const std::string &Path,
                                const std::string &Entry,
                                const QISGCConfig &Cfg = {});

  /// 访问器
  const QISGCSectionsReport &getReport() const { return Report; }
  QISGCSectionsReport &getReport() { return Report; }

private:
  /// 解析 section 间的引用关系
  void buildReferences(const QISLinkedOutput &Input,
                       const QISGCConfig &Cfg);

  /// 给定符号名, 找到所在 section
  std::string findSectionForSymbol(const QISLinkedOutput &Input,
                                    const std::string &Sym);

  QISGCSectionsReport Report;
  QISGCConfig Cfg;
};

} // namespace llvm

#endif // QISWAVE_GCSECTIONS_H
