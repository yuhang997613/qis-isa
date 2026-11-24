//===- QISWaveJIT.h - QISWave Just-In-Time Compiler -*- C++ -*-===//
//
// 运行时动态编译 + 执行 QIS 指令
// 支持:
//   1. 函数级 JIT (从 IR/字节码到可执行 QIS 指令)
//   2. 类型特化 JIT (按调用参数类型特化)
//   3. 内联缓存 (缓存已编译函数)
//   4. 运行时优化 (热路径 PSI 特化 + QWT 融合)
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-23
//
//===----------------------------------------------------------------------===//

#ifndef QISWAVE_JIT_H
#define QISWAVE_JIT_H

#include "QISWaveLinker.h"
#include "QISWaveLTO.h"

#include <cstdint>
#include <functional>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

namespace llvm {

// ── QIS 操作码 (与 RTL 一致) ──
enum class QISOpcode : uint8_t {
  NOP     = 0x00,
  HLT     = 0x01,
  ADD     = 0x10,
  SUB     = 0x11,
  AND     = 0x12,
  OR      = 0x13,
  XOR     = 0x14,
  SHL     = 0x15,
  SHR     = 0x16,
  LD      = 0x20,
  ST      = 0x21,
  JMP     = 0x30,
  BEQ     = 0x31,
  BNE     = 0x32,
  CALL    = 0x40,
  RET     = 0x41,
  PSI     = 0x50,   // 复数寄存器操作
  QWT     = 0x51,   // 量子小波变换
  MOE     = 0x60,   // MoE 路由
  BAR     = 0x70,   // 屏障同步
};

// ── QIS 指令 (32-bit 定长) ──
// 格式: [31:24] opcode [23:20] rd [19:16] rs1 [15:12] rs2 [11:0] imm
struct QISInst {
  uint8_t  Opcode;
  uint8_t  Rd;
  uint8_t  Rs1;
  uint8_t  Rs2;
  uint16_t Imm;
  uint16_t Flags;   // 额外标记 (如 PSI 的实/虚部)
  uint32_t Raw() const;

  std::string Disasm() const;
};

// ── 编译函数签名 ──
using QISCompiledFn = uint64_t (*)(uint64_t Arg0, uint64_t Arg1,
                                    uint64_t Arg2, uint64_t Arg3);

// ── JIT 函数描述 ──
struct QISJITFunction {
  std::string          Name;
  std::vector<QISInst> Code;
  std::vector<uint8_t> Encoded;       // 编码后字节
  uint64_t             ExecAddr = 0; // 运行时地址 (若已 mmap)
  QISCompiledFn        Fn = nullptr;
  uint32_t             NumCalls = 0;
  bool                 IsHot = false;
  double               LastExecUs = 0.0;
};

// ── JIT 配置 ──
struct QISJITConfig {
  bool   EnableOpt = true;       // 启用编译时优化
  bool   EnableInline = true;    // 启用内联
  bool   EnableHotDetection = true; // 热点检测
  uint32_t HotThreshold = 100;   // 调用次数阈值
  uint32_t CodeCacheSize = 4096; // 指令缓存大小
  bool   AllowExec = false;      // 真正执行 (mmap RWX) — 默认关闭, 仅生成字节码
  size_t HeapSize = 65536;       // 16-bit 寻址堆大小
};

// ── 字节码输入 (简化: 自己定义 IL) ──
struct QISBytecode {
  std::string Name;
  std::vector<QISInst> Insts;
  // 元数据: 参数类型 / 返回类型 / 调用约定
  std::vector<std::string> ParamTypes;
  std::string              RetType;
};

// ═══════════════════════════════════════════════════════════
// QISWaveJIT
// ═══════════════════════════════════════════════════════════

class QISWaveJIT {
public:
  QISWaveJIT();
  ~QISWaveJIT();

  // ── 编译入口 ──
  /// 从字节码编译
  QISJITFunction *compile(const QISBytecode &BC);
  /// 从 IR 字符串 (简化文本) 编译
  QISJITFunction *compileFromIR(const std::string &Name, const std::string &IR);
  /// 从 LLVM Module (假设已 setup) 编译
  // QISJITFunction *compileFromModule(llvm::Module &M, const std::string &Name);

  // ── 执行 ──
  /// 调用已编译函数 (模拟执行, 不真正 mmap)
  uint64_t call(const std::string &Name, uint64_t A0 = 0, uint64_t A1 = 0,
                uint64_t A2 = 0, uint64_t A3 = 0);

  // ── 内联缓存 ──
  QISJITFunction *lookup(const std::string &Name);
  void            invalidate(const std::string &Name);
  void            clearCache();

  // ── 优化 ──
  /// PSI 函数特化 (按参数类型)
  QISJITFunction *specializePSI(const std::string &BaseName,
                                 const std::vector<uint8_t> &PSITypes);
  /// QWT 算子融合
  QISJITFunction *fuseQWT(const std::string &BaseName);
  /// 跨函数内联
  bool            inlineCallees(QISJITFunction &F);

  // ── 统计 ──
  size_t getNumCompiled() const { return Functions.size(); }
  size_t getNumHot() const;
  uint64_t getTotalCalls() const { return TotalCalls; }
  double  getTotalCompileMs() const { return TotalCompileMs; }
  const QISJITConfig &getConfig() const { return Cfg; }
  void   setConfig(const QISJITConfig &C) { Cfg = C; }

  // ── 访问器 ──
  const std::map<std::string, std::unique_ptr<QISJITFunction>> &
  getFunctions() const { return Functions; }

private:
  // ── 内部: 编译 Pipeline ──
  bool parseIR(QISBytecode &BC, const std::string &IR);
  bool optimize(QISBytecode &BC);
  bool encode(QISJITFunction &F);
  bool link(QISJITFunction &F);

  // ── 内部: 执行引擎 (interpret) ──
  uint64_t interpret(const QISJITFunction &F, uint64_t A0, uint64_t A1,
                     uint64_t A2, uint64_t A3);

  // ── 内部: 热点检测 ──
  void detectHot(QISJITFunction &F);

  // ── 内部: 类型特化 ──
  QISJITFunction *doSpecializePSI(QISJITFunction &Base,
                                   const std::vector<uint8_t> &PSITypes);

  // ── 内部: QWT 融合 ──
  QISJITFunction *doFuseQWT(QISJITFunction &Base);

  // ── 内部: 通过 imm 字段查目标函数 (CALL 指令的 Imm 是目标 hash) ──
  QISJITFunction *lookup_uint_by_addr(uint64_t Addr);

  // 数据
  std::map<std::string, std::unique_ptr<QISJITFunction>> Functions;
  QISJITConfig Cfg;
  std::mutex  Mutex;

  // 统计
  uint64_t TotalCalls = 0;
  double   TotalCompileMs = 0.0;
};

} // namespace llvm

#endif // QISWAVE_JIT_H
