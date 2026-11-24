//===- QISWaveAsmPrinter.h - QISWave Assembly Printer -*- C++ -*-===//
//
// MachineInstr → MCInst → 汇编文本
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVEASMPRINTER_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVEASMPRINTER_H

#include "QISWaveMCInstLower.h"
#include "QISWaveSubtarget.h"

#include "llvm/CodeGen/AsmPrinter.h"
#include "llvm/CodeGen/SelectionDAG.h"
#include "llvm/IR/Module.h"
#include "llvm/MC/MCStreamer.h"
#include "llvm/Support/Compiler.h"

#include <memory>

namespace llvm {

class MCStreamer;
class MCSymbol;
class MachineBasicBlock;
class MachineInstr;
class MachineModuleInfo;

/// QISWaveAsmPrinter — QIS 汇编打印器
class LLVM_LIBRARY_VISIBILITY QISWaveAsmPrinter : public AsmPrinter {
public:
  explicit QISWaveAsmPrinter(TargetMachine &TM,
                              std::unique_ptr<MCStreamer> Streamer);

  StringRef getPassName() const override {
    return "QISWave Assembly Printer";
  }

  /// 主入口: 打印 MachineInstr
  void EmitInstruction(const MachineInstr *MI) override;

  /// 打印 MachineBasicBlock
  void EmitFunctionBodyStart() override;
  void EmitFunctionBodyEnd() override;

  /// 块名
  void EmitFunctionEntryLabel() override;

  /// 全局变量发射
  void EmitGlobalVariable(const GlobalVariable *GV) override;

  /// QIS 特有的 emit 函数
  void EmitStartOfAsmFile(Module &M) override;
  void EmitEndOfAsmFile() override;
  void EmitModuleFlags(Module &M) override;

  // ── 工具 ──
  QISWaveMCInstLower &getMCInstLower() { return MCInstLowering; }
  const QISWaveSubtarget &getSubtarget() const { return *Subtarget; }
  const QISWaveSubtarget *Subtarget = nullptr;

private:
  QISWaveMCInstLower MCInstLowering;
  std::unique_ptr<MCStreamer> OwnedStreamer;

  void emitQISDirective(const MachineInstr *MI);

public:
  /// 注入 Subtarget (在 emitFile 阶段调用)
  void setSubtarget(QISWaveSubtarget &STI);
};

} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVEASMPRINTER_H
