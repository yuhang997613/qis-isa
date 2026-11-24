//===- QISWaveISelLowering.h - QISWave DAG Lowering Interface -*- C++ -*-===//
//
// 类型合法化 + 操作 lowering 接口定义
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVEISELLOWERING_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVEISELLOWERING_H

#include "QISWave.h"
#include "QISWaveSubtarget.h"
#include "llvm/CodeGen/TargetLowering.h"
#include <vector>

namespace llvm {

class QISWaveTargetMachine;

// ═══════════════════════════════════════════════════════════
// QISWaveTargetLowering — 类型合法化 + 操作 lowering
// ═══════════════════════════════════════════════════════════
class QISWaveTargetLowering : public TargetLowering {
public:
  explicit QISWaveTargetLowering(const TargetMachine &TM,
                                 const QISWaveSubtarget &STI);

  /// LowerOperation - 自定义操作 lowering 入口
  SDValue LowerOperation(SDValue Op, SelectionDAG &DAG) const override;

  /// ReplaceNodeResults - 替换节点结果
  void ReplaceNodeResults(SDNode *N, SmallVectorImpl<SDValue> &Results,
                          SelectionDAG &DAG) const override;

  // ── 类型合法化 (Type Legalization) ──
  bool getTgtMemIntrinsic(IntrinsicInfo &Info, const CallInst &I,
                          MachineFunction &MF,
                          unsigned Intrinsic) const override;

  // ── 调用约定 lowering ──
  SDValue LowerCall(TargetLowering::CallLoweringInfo &CLI,
                    SmallVectorImpl<SDValue> &InVals) const override;

  SDValue LowerFormalArguments(SDValue Chain, CallingConv::ID CallConv,
                               bool isVarArg,
                               const SmallVectorImpl<ISD::InputArg> &Ins,
                               const SDLoc &DL, SelectionDAG &DAG,
                               SmallVectorImpl<SDValue> &InVals) const override;

  SDValue LowerReturn(SDValue Chain, CallingConv::ID CallConv,
                      bool isVarArg,
                      const SmallVectorImpl<ISD::OutputArg> &Outs,
                      const SmallVectorImpl<SDValue> &OutVals,
                      const SDLoc &DL, SelectionDAG &DAG) const override;

  // ── 算术 lowering ──
  SDValue LowerGlobalAddress(SDValue Op, SelectionDAG &DAG) const override;
  SDValue LowerConstantPool(SDValue Op, SelectionDAG &DAG) const override;
  SDValue LowerExternalSymbol(SDValue Op, SelectionDAG &DAG) const override;
  SDValue LowerVASTART(SDValue Op, SelectionDAG &DAG) const override;
  SDValue LowerVAARG(SDValue Op, SelectionDAG &DAG) const override;
  SDValue LowerDYNAMIC_STACKALLOC(SDValue Op, SelectionDAG &DAG) const override;
  SDValue LowerFRAMEADDR(SDValue Op, SelectionDAG &DAG) const override;

  /// 自定义 i64 操作 — 拆成 i32 + i32
  SDValue LowerI64Op(SDValue Op, SelectionDAG &DAG) const;

  /// 复数 (f32 → PSI) lowering
  SDValue LowerComplex(SDValue Op, SelectionDAG &DAG) const;

  /// 量子内建 lowering
  SDValue LowerQISIntrinsic(SDValue Op, SelectionDAG &DAG) const;

  // ── ISD 节点到 PSI/ACC 寄存器类的强制映射 ──
  bool isLegalAddImmediate(int64_t Imm) const override {
    // 12-bit 立即数 (-2048..2047) 直接合法
    return isInt<12>(Imm);
  }
  bool isLegalICmpImmediate(int64_t Imm) const override {
    return isInt<12>(Imm);
  }
  bool isShuffleMaskLegal(ArrayRef<int> M, EVT VT) const override {
    return false;  // 不支持 shuffle
  }
  bool isFMAFasterThanFMulAndFAdd(const MachineFunction &MF,
                                  EVT VT) const override {
    return false;
  }

  // ── 启用/禁用向量化 ──
  bool isOperationLegalOrCustom(unsigned Op, EVT VT) const override;

  // ── 寄存器类约束 ──
  std::pair<unsigned, const TargetRegisterClass *>
  getRegForInlineAsmConstraint(const TargetRegisterInfo *TRI,
                                StringRef Constraint, MVT VT) const override;

  // ── Stack 偏移约束 ──
  bool isLegalAddressingMode(const DataLayout &DL, const GlobalAddressSDNode *N,
                             Type *Ty, unsigned AS,
                             Instruction *I) const override {
    // 12-bit 有符号立即数偏移
    return N->getOffset() >= -2048 && N->getOffset() < 2048;
  }

private:
  const QISWaveSubtarget &Subtarget;

  // 内部辅助: i64 加法分解
  SDValue lowerI64Add(SDValue Op, SelectionDAG &DAG) const;
  SDValue lowerI64Sub(SDValue Op, SelectionDAG &DAG) const;
  SDValue lowerI64Mul(SDValue Op, SelectionDAG &DAG) const;
  SDValue lowerI64And(SDValue Op, SelectionDAG &DAG) const;
  SDValue lowerI64Or(SDValue Op, SelectionDAG &DAG) const;
  SDValue lowerI64Xor(SDValue Op, SelectionDAG &DAG) const;
  SDValue lowerI64Shl(SDValue Op, SelectionDAG &DAG) const;
  SDValue lowerI64Sra(SDValue Op, SelectionDAG &DAG) const;
  SDValue lowerI64Srl(SDValue Op, SelectionDAG &DAG) const;
  SDValue lowerI64SetCC(SDValue Op, SelectionDAG &DAG) const;
  SDValue lowerI64Select(SDValue Op, SelectionDAG &DAG) const;
};

// ── QISWaveDAGToDAGISel — 自定义 DAG ISel ──
class QISWaveDAGToDAGISel : public SelectionDAGISel {
public:
  QISWaveDAGToDAGISel(QISWaveTargetMachine &TM, CodeGenOptLevel OptLevel);

  StringRef getPassName() const override {
    return "QISWave DAG->DAG Pattern Instruction Selection";
  }

  bool runOnMachineFunction(MachineFunction &MF) override;

  bool SelectInlineAsmMemoryOperand(const SDNode *N, unsigned ConstraintID,
                                    std::vector<SDValue> &OutOps) override;

private:
  // 自定义 Select 节点 (复数/量子/IM 特殊指令)
  bool SelectAddrFI(SDValue Addr, SDValue &Base);
  bool SelectAddr(SDValue N, SDValue &Base, SDValue &Offset);
  bool SelectWCONV(SDNode *N);
  bool SelectWATT(SDNode *N);
  bool SelectWPOOL(SDNode *N);
  bool SelectWMIX(SDNode *N);
  bool SelectQWT(SDNode *N);
  bool SelectMMV(SDNode *N);
  bool SelectMCONV2D(SDNode *N);
  bool SelectMQA(SDNode *N);
  bool SelectBARRIER(SDNode *N);

  // ── P0-5 §5.6 / §7 future work (2) ──
  // 15 条 ISel pattern 中的复杂 pattern 手动 SelectCode.
  // 简单 pattern (POP/LSU/SCALAR/BRH_JMP/BRH_JAL/EMQ 简单形式)
  // 由 TableGen 自动生成的 SelectCode 处理 (来自 QISWaveISelPatterns.td).
  //
  // 复杂 pattern 列表:
  //   SelectEMQ_RABI  — fmul + fsin + fadd → EMQ_RABI (raw DAG 形式)
  //   SelectEMQ_CPMG  — fnot + fmul        → EMQ_CPMG (raw DAG 形式)
  //   SelectBRH_BEQ   — brcond + seteq     → BRH_BEQ  (raw brcond 形式)
  //   SelectBRH_BNE   — brcond + setne     → BRH_BNE  (raw brcond 形式)
  bool SelectEMQ_RABI(SDNode *N);
  bool SelectEMQ_CPMG(SDNode *N);
  bool SelectBRH_BEQ(SDNode *N);
  bool SelectBRH_BNE(SDNode *N);

  // 包含自动生成的 Selector 表格
  #include "QISWaveGenDAGISel.inc"
};

} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVEISELLOWERING_H
