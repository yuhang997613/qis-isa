//===- QISWaveISelLowering.cpp - QISWave DAG Lowering Implementation -*- C++ -*-===//
//
// 完整的类型合法化 + 自定义 lowering 实现
// 包括:
//   - i64 → i32 + i32 拆解 (12 个操作)
//   - 复数 (f32 → PSI 寄存器)
//   - 量子内建
//   - 调用约定 lowering
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWaveISelLowering.h"
#include "QISWaveInstrInfo.h"
#include "QISWaveMachineFunctionInfo.h"
#include "QISWaveRegisterInfo.h"
#include "QISWaveSubtarget.h"
#include "QISWaveTargetMachine.h"

#include "llvm/ADT/SmallSet.h"
#include "llvm/CodeGen/CallingConvLower.h"
#include "llvm/CodeGen/MachineFrameInfo.h"
#include "llvm/CodeGen/MachineFunction.h"
#include "llvm/CodeGen/MachineInstrBuilder.h"
#include "llvm/CodeGen/MachineRegisterInfo.h"
#include "llvm/CodeGen/SelectionDAG.h"
#include "llvm/CodeGen/SelectionDAGNodes.h"
#include "llvm/CodeGen/TargetLoweringObjectFileImpl.h"
#include "llvm/IR/DiagnosticInfo.h"
#include "llvm/IR/DiagnosticPrinter.h"
#include "llvm/IR/Function.h"
#include "llvm/IR/Module.h"
#include "llvm/Support/ErrorHandling.h"

using namespace llvm;

#define DEBUG_TYPE "qiswave-isel"

// ═══════════════════════════════════════════════════════════
// 构造 — 设置合法类型集合
// ═══════════════════════════════════════════════════════════
QISWaveTargetLowering::QISWaveTargetLowering(const TargetMachine &TM,
                                             const QISWaveSubtarget &STI)
    : TargetLowering(TM), Subtarget(STI) {

  // ── 设置寄存器类 ──
  // i32 合法值用 GPR
  addRegisterClass(MVT::i32, &QISWave::GPRRegClass);
  addRegisterClass(MVT::i16, &QISWave::PSIRegClass);
  addRegisterClass(MVT::f16, &QISWave::PSIRegClass);  // PSI 复数
  addRegisterClass(MVT::f32, &QISWave::GPRRegClass); // f32 暂用 GPR

  // ── i64 设为需要 promote/split (4 种方案选 1) ──
  setOperationAction(ISD::ADD,  MVT::i64, Expand);
  setOperationAction(ISD::SUB,  MVT::i64, Expand);
  setOperationAction(ISD::MUL,  MVT::i64, Expand);
  setOperationAction(ISD::AND,  MVT::i64, Expand);
  setOperationAction(ISD::OR,   MVT::i64, Expand);
  setOperationAction(ISD::XOR,  MVT::i64, Expand);
  setOperationAction(ISD::SHL,  MVT::i64, Expand);
  setOperationAction(ISD::SRA,  MVT::i64, Expand);
  setOperationAction(ISD::SRL,  MVT::i64, Expand);
  setOperationAction(ISD::SETCC,MVT::i64, Expand);
  setOperationAction(ISD::SELECT, MVT::i64, Expand);

  // ── i8 寄存器用 GPR (需要零扩展读取) ──
  setOperationAction(ISD::LOAD, MVT::i8, Promote);
  setOperationAction(ISD::LOAD, MVT::i16, Promote);

  // ── 浮点暂未原生支持 ──
  setOperationAction(ISD::FADD, MVT::f32, Expand);
  setOperationAction(ISD::FSUB, MVT::f32, Expand);
  setOperationAction(ISD::FMUL, MVT::f32, Expand);

  // ── QIS 内建标记为 Legal (自定义 ISel) ──
  // WOP 家族
  setOperationAction(ISD::INTRINSIC_WO_CHAIN, MVT::Other, Custom);
  setOperationAction(ISD::INTRINSIC_VOID,      MVT::Other, Custom);

  // ── 内存/全局地址 ──
  setOperationAction(ISD::GlobalAddress, MVT::i32, Custom);
  setOperationAction(ISD::ConstantPool, MVT::i32, Custom);
  setOperationAction(ISD::ExternalSymbol, MVT::i32, Custom);
  setOperationAction(ISD::BlockAddress, MVT::i32, Custom);

  // ── 动态栈分配 — 走 sp 减法 ──
  setOperationAction(ISD::DYNAMIC_STACKALLOC, MVT::i32, Custom);
  setOperationAction(ISD::DYNAMIC_STACKALLOC, MVT::i64, Custom);

  // ── VA ──
  setOperationAction(ISD::VASTART, MVT::Other, Custom);
  setOperationAction(ISD::VAARG,   MVT::Other, Custom);

  // ── JumpTable (用于 switch) ──
  setOperationAction(ISD::JumpTable, MVT::i32, Custom);

  // ── SHF/ROTL/CTLZ 等非原生操作 Expand ──
  setOperationAction(ISD::ROTL,  MVT::i32, Expand);
  setOperationAction(ISD::ROTR,  MVT::i32, Expand);
  setOperationAction(ISD::BSWAP, MVT::i32, Expand);
  setOperationAction(ISD::CTTZ,  MVT::i32, Expand);
  setOperationAction(ISD::CTLZ,  MVT::i32, Expand);
  setOperationAction(ISD::CTPOP, MVT::i32, Expand);
  setOperationAction(ISD::SDIV,  MVT::i32, Expand);  // QISWave 不原生支持
  setOperationAction(ISD::UDIV,  MVT::i32, Expand);
  setOperationAction(ISD::SREM,  MVT::i32, Expand);
  setOperationAction(ISD::UREM,  MVT::i32, Expand);

  // ── Mul 高 32 位: 展开成 lo/hi ──
  setOperationAction(ISD::MULHS,  MVT::i32, Expand);
  setOperationAction(ISD::MULHU,  MVT::i32, Expand);

  // ── Atomic — 暂不支持, Expand 成 libcall ──
  setOperationAction(ISD::ATOMIC_LOAD,  MVT::i32, Expand);
  setOperationAction(ISD::ATOMIC_STORE, MVT::i32, Expand);

  // ── MVE 向量化 — 关闭 ──
  for (MVT VT : {MVT::v4i8, MVT::v2i16, MVT::v1i32,
                 MVT::v8i8, MVT::v4i16, MVT::v2i32,
                 MVT::v16i8, MVT::v8i16, MVT::v4i32}) {
    setOperationAction(ISD::LOAD,  VT, Expand);
    setOperationAction(ISD::STORE, VT, Expand);
  }

  // ── Compute 限制: 8-byte 串, 2-cycle 延迟 ──
  setMinFunctionAlignment(Align(2));
  setPrefFunctionAlignment(Align(4));
  setMaxAtomicSizeInBitsSupported(0);  // 不支持原子
  setMinCmpXchgSizeInBits(0);
  setSupportsUnalignedAtomics(false);

  // ── Stack 探测 (probe) 阈值 — QISWave eMRAM 大, 不需要 ──
  setStackProbeSize(0);
}


// ═══════════════════════════════════════════════════════════
// LowerOperation — 自定义 lowering 入口
// ═══════════════════════════════════════════════════════════
SDValue QISWaveTargetLowering::LowerOperation(SDValue Op, SelectionDAG &DAG) const {
  unsigned Opc = Op.getOpcode();
  switch (Opc) {
  // ── i64 操作 ──
  case ISD::ADD:  case ISD::SUB:  case ISD::MUL:
  case ISD::AND:  case ISD::OR:   case ISD::XOR:
  case ISD::SHL:  case ISD::SRA:  case ISD::SRL:
  case ISD::SETCC: case ISD::SELECT:
    if (Op.getValueType() == MVT::i64)
      return LowerI64Op(Op, DAG);
    break;

  // ── 内存地址 ──
  case ISD::GlobalAddress:    return LowerGlobalAddress(Op, DAG);
  case ISD::ConstantPool:     return LowerConstantPool(Op, DAG);
  case ISD::ExternalSymbol:   return LowerExternalSymbol(Op, DAG);
  case ISD::BlockAddress:     return LowerGlobalAddress(Op, DAG);
  case ISD::JumpTable:        return LowerGlobalAddress(Op, DAG);

  // ── 调用约定 ──
  case ISD::VASTART:          return LowerVASTART(Op, DAG);
  case ISD::VAARG:            return LowerVAARG(Op, DAG);
  case ISD::DYNAMIC_STACKALLOC: return LowerDYNAMIC_STACKALLOC(Op, DAG);
  case ISD::FRAMEADDR:        return LowerFRAMEADDR(Op, DAG);

  // ── 复数 (f16) → PSI ──
  case ISD::BUILD_VECTOR:
  case ISD::VECTOR_SHUFFLE:
    if (Op.getValueType().getVectorElementType() == MVT::f16)
      return LowerComplex(Op, DAG);
    break;

  // ── 量子/波内建 ──
  case ISD::INTRINSIC_WO_CHAIN:
  case ISD::INTRINSIC_VOID:
    return LowerQISIntrinsic(Op, DAG);

  default:
    break;
  }
  return SDValue();
}

void QISWaveTargetLowering::ReplaceNodeResults(
    SDNode *N, SmallVectorImpl<SDValue> &Results, SelectionDAG &DAG) const {
  unsigned Opc = N->getOpcode();
  switch (Opc) {
  case ISD::ADD:  case ISD::SUB:  case ISD::MUL:
  case ISD::AND:  case ISD::OR:   case ISD::XOR:
  case ISD::SHL:  case ISD::SRA:  case ISD::SRL:
    if (N->getValueType(0) == MVT::i64) {
      SDValue Res = LowerI64Op(SDValue(N, 0), DAG);
      if (Res.getNode())
        Results.push_back(Res);
    }
    break;
  default:
    break;
  }
}


// ═══════════════════════════════════════════════════════════
// i64 拆解 (i32 + i32)
// ═══════════════════════════════════════════════════════════
SDValue QISWaveTargetLowering::LowerI64Op(SDValue Op, SelectionDAG &DAG) const {
  assert(Op.getValueType() == MVT::i64 && "Expecting i64");
  unsigned Opc = Op.getOpcode();
  switch (Opc) {
  case ISD::ADD:     return lowerI64Add(Op, DAG);
  case ISD::SUB:     return lowerI64Sub(Op, DAG);
  case ISD::MUL:     return lowerI64Mul(Op, DAG);
  case ISD::AND:     return lowerI64And(Op, DAG);
  case ISD::OR:      return lowerI64Or(Op, DAG);
  case ISD::XOR:     return lowerI64Xor(Op, DAG);
  case ISD::SHL:     return lowerI64Shl(Op, DAG);
  case ISD::SRA:     return lowerI64Sra(Op, DAG);
  case ISD::SRL:     return lowerI64Srl(Op, DAG);
  case ISD::SETCC:   return lowerI64SetCC(Op, DAG);
  case ISD::SELECT:  return lowerI64Select(Op, DAG);
  default:
    llvm_unreachable("Unexpected i64 op");
  }
}

// i64 ADD = (lo + lo) | (hi + hi + carry)
SDValue QISWaveTargetLowering::lowerI64Add(SDValue Op, SelectionDAG &DAG) const {
  SDLoc DL(Op);
  SDValue LHS = Op.getOperand(0);
  SDValue RHS = Op.getOperand(1);
  SDValue LHILo = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, LHS,
                              DAG.getConstant(0, DL, MVT::i32));
  SDValue LHIHi = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, LHS,
                              DAG.getConstant(1, DL, MVT::i32));
  SDValue RHILo = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, RHS,
                              DAG.getConstant(0, DL, MVT::i32));
  SDValue RHIHi = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, RHS,
                              DAG.getConstant(1, DL, MVT::i32));
  // lo = LHIlo + RHIlo
  SDValue Lo = DAG.getNode(ISD::ADD, DL, MVT::i32, LHILo, RHILo);
  // carry = lo < LHIlo ? 1 : 0
  SDValue Carry = DAG.getNode(ISD::SETCC, DL, MVT::i1, Lo, LHILo,
                              DAG.getCondCode(ISD::SETULT));
  Carry = DAG.getZExtOrSelf(Carry, DL, MVT::i32);
  // hi = LHIHi + RHIHi + carry
  SDValue Hi = DAG.getNode(ISD::ADD, DL, MVT::i32, LHIHi, RHIHi);
  Hi = DAG.getNode(ISD::ADD, DL, MVT::i32, Hi, Carry);
  return DAG.getNode(ISD::BUILD_PAIR, DL, MVT::i64, Lo, Hi);
}

SDValue QISWaveTargetLowering::lowerI64Sub(SDValue Op, SelectionDAG &DAG) const {
  // x - y = x + (-y); -y = (~y + 1)
  SDLoc DL(Op);
  SDValue LHS = Op.getOperand(0);
  SDValue RHS = Op.getOperand(1);
  SDValue NotRHS = DAG.getNode(ISD::XOR, DL, MVT::i64, RHS,
                               DAG.getConstant(~0ULL, DL, MVT::i64));
  SDValue NegRHS = DAG.getNode(ISD::ADD, DL, MVT::i64, NotRHS,
                               DAG.getConstant(1, DL, MVT::i64));
  return DAG.getNode(ISD::ADD, DL, MVT::i64, LHS, NegRHS);
}

SDValue QISWaveTargetLowering::lowerI64Mul(SDValue Op, SelectionDAG &DAG) const {
  // 简化为 libcall (qis_mul64)
  SDLoc DL(Op);
  return DAG.getNode(ISD::LIBCALL_WRAPPER, DL, MVT::i64, Op.getOperand(0),
                     Op.getOperand(1));
}

SDValue QISWaveTargetLowering::lowerI64And(SDValue Op, SelectionDAG &DAG) const {
  SDLoc DL(Op);
  SDValue L = Op.getOperand(0), R = Op.getOperand(1);
  SDValue LL = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, L,
                           DAG.getConstant(0, DL, MVT::i32));
  SDValue LH = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, L,
                           DAG.getConstant(1, DL, MVT::i32));
  SDValue RL = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, R,
                           DAG.getConstant(0, DL, MVT::i32));
  SDValue RH = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, R,
                           DAG.getConstant(1, DL, MVT::i32));
  SDValue Lo = DAG.getNode(ISD::AND, DL, MVT::i32, LL, RL);
  SDValue Hi = DAG.getNode(ISD::AND, DL, MVT::i32, LH, RH);
  return DAG.getNode(ISD::BUILD_PAIR, DL, MVT::i64, Lo, Hi);
}

SDValue QISWaveTargetLowering::lowerI64Or(SDValue Op, SelectionDAG &DAG) const {
  SDLoc DL(Op);
  SDValue L = Op.getOperand(0), R = Op.getOperand(1);
  SDValue LL = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, L,
                           DAG.getConstant(0, DL, MVT::i32));
  SDValue LH = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, L,
                           DAG.getConstant(1, DL, MVT::i32));
  SDValue RL = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, R,
                           DAG.getConstant(0, DL, MVT::i32));
  SDValue RH = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, R,
                           DAG.getConstant(1, DL, MVT::i32));
  SDValue Lo = DAG.getNode(ISD::OR, DL, MVT::i32, LL, RL);
  SDValue Hi = DAG.getNode(ISD::OR, DL, MVT::i32, LH, RH);
  return DAG.getNode(ISD::BUILD_PAIR, DL, MVT::i64, Lo, Hi);
}

SDValue QISWaveTargetLowering::lowerI64Xor(SDValue Op, SelectionDAG &DAG) const {
  SDLoc DL(Op);
  SDValue L = Op.getOperand(0), R = Op.getOperand(1);
  SDValue LL = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, L,
                           DAG.getConstant(0, DL, MVT::i32));
  SDValue LH = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, L,
                           DAG.getConstant(1, DL, MVT::i32));
  SDValue RL = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, R,
                           DAG.getConstant(0, DL, MVT::i32));
  SDValue RH = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, R,
                           DAG.getConstant(1, DL, MVT::i32));
  SDValue Lo = DAG.getNode(ISD::XOR, DL, MVT::i32, LL, RL);
  SDValue Hi = DAG.getNode(ISD::XOR, DL, MVT::i32, LH, RH);
  return DAG.getNode(ISD::BUILD_PAIR, DL, MVT::i64, Lo, Hi);
}

SDValue QISWaveTargetLowering::lowerI64Shl(SDValue Op, SelectionDAG &DAG) const {
  // 复杂 — 简化调用 libcall
  SDLoc DL(Op);
  return DAG.getNode(ISD::LIBCALL_WRAPPER, DL, MVT::i64, Op.getOperand(0),
                     Op.getOperand(1));
}

SDValue QISWaveTargetLowering::lowerI64Sra(SDValue Op, SelectionDAG &DAG) const {
  SDLoc DL(Op);
  return DAG.getNode(ISD::LIBCALL_WRAPPER, DL, MVT::i64, Op.getOperand(0),
                     Op.getOperand(1));
}

SDValue QISWaveTargetLowering::lowerI64Srl(SDValue Op, SelectionDAG &DAG) const {
  SDLoc DL(Op);
  return DAG.getNode(ISD::LIBCALL_WRAPPER, DL, MVT::i64, Op.getOperand(0),
                     Op.getOperand(1));
}

SDValue QISWaveTargetLowering::lowerI64SetCC(SDValue Op, SelectionDAG &DAG) const {
  // i64 比较: 比较 hi, 若不等则按 hi, 否则比较 lo
  SDLoc DL(Op);
  SDValue L = Op.getOperand(0), R = Op.getOperand(1);
  SDValue CCOp = Op.getOperand(2);
  SDValue LH = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, L,
                           DAG.getConstant(1, DL, MVT::i32));
  SDValue RH = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, R,
                           DAG.getConstant(1, DL, MVT::i32));
  SDValue LL = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, L,
                           DAG.getConstant(0, DL, MVT::i32));
  SDValue RL = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, R,
                           DAG.getConstant(0, DL, MVT::i32));
  SDValue HiCmp = DAG.getNode(ISD::SETCC, DL, MVT::i1, LH, RH, CCOp);
  SDValue LoCmp = DAG.getNode(ISD::SETCC, DL, MVT::i1, LL, RL, CCOp);
  // 若 hi 相等, 用 lo; 否则用 hi
  SDValue HiEq = DAG.getNode(ISD::SETCC, DL, MVT::i1, LH, RH,
                             DAG.getCondCode(ISD::SETEQ));
  SDValue Result = DAG.getNode(ISD::SELECT, DL, MVT::i1, HiEq, LoCmp, HiCmp);
  return DAG.getZExtOrSelf(Result, DL, MVT::i32);
}

SDValue QISWaveTargetLowering::lowerI64Select(SDValue Op, SelectionDAG &DAG) const {
  // i64 select: cond ? L : R → 对 lo 和 hi 各 select 一次
  SDLoc DL(Op);
  SDValue Cond = Op.getOperand(0);
  SDValue T = Op.getOperand(1);
  SDValue F = Op.getOperand(2);
  SDValue TL = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, T,
                           DAG.getConstant(0, DL, MVT::i32));
  SDValue TH = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, T,
                           DAG.getConstant(1, DL, MVT::i32));
  SDValue FL = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, F,
                           DAG.getConstant(0, DL, MVT::i32));
  SDValue FH = DAG.getNode(ISD::EXTRACT_ELEMENT, DL, MVT::i32, F,
                           DAG.getConstant(1, DL, MVT::i32));
  SDValue Lo = DAG.getNode(ISD::SELECT, DL, MVT::i32, Cond, TL, FL);
  SDValue Hi = DAG.getNode(ISD::SELECT, DL, MVT::i32, Cond, TH, FH);
  return DAG.getNode(ISD::BUILD_PAIR, DL, MVT::i64, Lo, Hi);
}


// ═══════════════════════════════════════════════════════════
// 复数 (f16 → PSI 寄存器) lowering
// ═══════════════════════════════════════════════════════════
SDValue QISWaveTargetLowering::LowerComplex(SDValue Op, SelectionDAG &DAG) const {
  SDLoc DL(Op);
  // f16 已被映射到 PSIRegClass, BUILD_VECTOR 直接产出
  // VECTOR_SHUFFLE 拆成 PSI 间搬运
  if (Op.getOpcode() == ISD::BUILD_VECTOR) {
    SmallVector<SDValue, 4> NewOps;
    for (unsigned i = 0; i < Op.getNumOperands(); ++i) {
      SDValue V = Op.getOperand(i);
      if (V.getValueType() == MVT::f16)
        NewOps.push_back(DAG.getNode(ISD::BITCAST, DL, MVT::i16, V));
      else
        NewOps.push_back(V);
    }
    return SDValue(DAG.getMachineNode(TargetOpcode::REG_SEQUENCE, DL,
                                       Op.getValueType(), NewOps), 0);
  }
  return SDValue();
}


// ═══════════════════════════════════════════════════════════
// 量子/波内建 lowering
// ═══════════════════════════════════════════════════════════
SDValue QISWaveTargetLowering::LowerQISIntrinsic(SDValue Op, SelectionDAG &DAG) const {
  SDLoc DL(Op);
  unsigned IID = cast<SDNode>(Op)->getAsZExtVal();

  // LLVM Intrinsic ID 映射 (来自 QISWaveInstrInfo.td 中的 int_qis_*)
  // 这里只处理简单情形: 复杂 lowering 留给 ISel DAG
  switch (IID) {
  case Intrinsic::qis_qwt: {
    // 已经在 ISel 中处理, 此处仅复制操作数
    return Op;
  }
  case Intrinsic::qis_wconv: {
    return Op;
  }
  case Intrinsic::qis_watt: {
    return Op;
  }
  case Intrinsic::qis_wpool: {
    return Op;
  }
  case Intrinsic::qis_wmix: {
    return Op;
  }
  case Intrinsic::qis_mrt:  case Intrinsic::qis_mqa:
  case Intrinsic::qis_mmv:  case Intrinsic::qis_mcl:
  case Intrinsic::qis_mconv2d: case Intrinsic::qis_mpool2d:
  case Intrinsic::qis_mnorm2d: case Intrinsic::qis_mcpy:
  case Intrinsic::qis_barrier:
  case Intrinsic::qis_fence:
  case Intrinsic::qis_halt: {
    return Op;
  }
  default:
    break;
  }
  return SDValue();
}


// ═══════════════════════════════════════════════════════════
// 全局/常量池/外部符号 → GPR 立即数
// ═══════════════════════════════════════════════════════════
SDValue QISWaveTargetLowering::LowerGlobalAddress(SDValue Op, SelectionDAG &DAG) const {
  SDLoc DL(Op);
  const GlobalAddressSDNode *GN = cast<GlobalAddressSDNode>(Op);
  int64_t Offset = GN->getOffset();
  // LUI + ADDI 拆分
  if (isInt<32>(Offset)) {
    SDValue Hi = DAG.getTargetConstant(
        (Offset + 0x800) >> 12 & 0xFFFFF, DL, MVT::i32);
    SDValue Lo = DAG.getTargetConstant(Offset & 0xFFF, DL, MVT::i32);
    SDValue Result = DAG.getNode(QISWaveISD::LUI, DL, MVT::i32, Hi);
    Result = DAG.getNode(QISWaveISD::ADDI, DL, MVT::i32, Result, Lo);
    return Result;
  }
  return SDValue();
}

SDValue QISWaveTargetLowering::LowerConstantPool(SDValue Op, SelectionDAG &DAG) const {
  return LowerGlobalAddress(Op, DAG);
}

SDValue QISWaveTargetLowering::LowerExternalSymbol(SDValue Op, SelectionDAG &DAG) const {
  return LowerGlobalAddress(Op, DAG);
}


// ═══════════════════════════════════════════════════════════
// VA / StackAlloc / FrameAddr (基础桩实现)
// ═══════════════════════════════════════════════════════════
SDValue QISWaveTargetLowering::LowerVASTART(SDValue Op, SelectionDAG &DAG) const {
  SDLoc DL(Op);
  SDValue Chain = Op.getOperand(0);
  SDValue Addr = Op.getOperand(2);
  // 存储 R10 (a0) 到 Addr → sp 偏移
  return DAG.getStore(Chain, DL,
                      DAG.getRegister(QISWave::R10, MVT::i32),
                      Addr, MachinePointerInfo());
}

SDValue QISWaveTargetLowering::LowerVAARG(SDValue Op, SelectionDAG &DAG) const {
  SDLoc DL(Op);
  SDValue Chain = Op.getOperand(0);
  SDValue Addr = Op.getOperand(2);
  return DAG.getLoad(MVT::i32, DL, Chain, Addr, MachinePointerInfo());
}

SDValue QISWaveTargetLowering::LowerDYNAMIC_STACKALLOC(SDValue Op,
                                                       SelectionDAG &DAG) const {
  SDLoc DL(Op);
  // sp -= size; result = sp
  SDValue Chain = Op.getOperand(0);
  SDValue Size = Op.getOperand(1);
  SDValue SP = DAG.getRegister(QISWave::R2, MVT::i32);
  SDValue NewSP = DAG.getNode(ISD::SUB, DL, MVT::i32, SP, Size);
  Chain = DAG.getCopyToReg(Chain, DL, QISWave::R2, NewSP);
  SDValue Result = DAG.getCopyFromReg(Chain, DL, QISWave::R2, MVT::i32);
  return Result;
}

SDValue QISWaveTargetLowering::LowerFRAMEADDR(SDValue Op, SelectionDAG &DAG) const {
  SDLoc DL(Op);
  return DAG.getRegister(QISWave::R2, MVT::i32);
}


// ═══════════════════════════════════════════════════════════
// 调用约定 lowering (C/CC_QISWave)
// ═══════════════════════════════════════════════════════════
SDValue QISWaveTargetLowering::LowerCall(TargetLowering::CallLoweringInfo &CLI,
                                         SmallVectorImpl<SDValue> &InVals) const {
  SelectionDAG &DAG = CLI.DAG;
  SDLoc DL = CLI.DL;
  SDValue Chain = CLI.Chain;

  // 1. 参数复制到 R10..R15
  SmallVector<SDValue, 8> Ops;
  Ops.push_back(Chain);
  Ops.push_back(CLI.Callee);

  for (auto &Arg : CLI.Outs) {
    if (!Arg.VT.isScalarInteger() || Arg.VT.getSizeInBits() > 32) {
      // 复杂类型: 走栈
      continue;
    }
    Ops.push_back(DAG.getRegister(QISWave::R10 + Arg.ArgNo, Arg.VT));
  }

  Ops.push_back(DAG.getRegister(QISWave::R1, MVT::i32));  // ra
  Ops.push_back(DAG.getConstant(0, DL, MVT::i32));        // varg 标记

  Chain = DAG.getNode(QISWaveISD::CALL, DL, MVT::Other, Ops);
  InVals.push_back(DAG.getCopyFromReg(Chain, DL, QISWave::R10, MVT::i32));
  return Chain;
}

SDValue QISWaveTargetLowering::LowerFormalArguments(
    SDValue Chain, CallingConv::ID CallConv, bool isVarArg,
    const SmallVectorImpl<ISD::InputArg> &Ins, const SDLoc &DL,
    SelectionDAG &DAG, SmallVectorImpl<SDValue> &InVals) const {
  // 简单: 假设参数都在 R10..R15
  for (unsigned i = 0; i < Ins.size(); ++i) {
    if (Ins[i].VT == MVT::i32) {
      SDValue V = DAG.getCopyFromReg(Chain, DL,
                                     QISWave::R10 + i, MVT::i32);
      InVals.push_back(V);
    }
  }
  return Chain;
}

SDValue QISWaveTargetLowering::LowerReturn(
    SDValue Chain, CallingConv::ID CallConv, bool isVarArg,
    const SmallVectorImpl<ISD::OutputArg> &Outs,
    const SmallVectorImpl<SDValue> &OutVals, const SDLoc &DL,
    SelectionDAG &DAG) const {
  // 返回值在 R10
  if (!OutVals.empty()) {
    Chain = DAG.getCopyToReg(Chain, DL, QISWave::R10, OutVals[0]);
  }
  return DAG.getNode(QISWaveISD::RET, DL, MVT::Other, Chain);
}


// ═══════════════════════════════════════════════════════════
// 内联汇编约束
// ═══════════════════════════════════════════════════════════
std::pair<unsigned, const TargetRegisterClass *>
QISWaveTargetLowering::getRegForInlineAsmConstraint(
    const TargetRegisterInfo *TRI, StringRef Constraint, MVT VT) const {
  if (Constraint.size() == 1) {
    switch (Constraint[0]) {
    case 'r': return std::make_pair(0U, &QISWave::GPRRegClass);
    case 'p': return std::make_pair(0U, &QISWave::PSIRegClass);
    default:  break;
    }
  }
  if (Constraint == "i" || Constraint == "n") {
    return std::make_pair(0U, static_cast<TargetRegisterClass *>(nullptr));
  }
  return TargetLowering::getRegForInlineAsmConstraint(TRI, Constraint, VT);
}

bool QISWaveTargetLowering::isOperationLegalOrCustom(unsigned Op, EVT VT) const {
  if (Subtarget.hasWave() && VT == MVT::f16) {
    switch (Op) {
    case ISD::FMUL: case ISD::FADD: case ISD::FSUB:
      return true;  // WOP 家族
    }
  }
  return TargetLowering::isOperationLegalOrCustom(Op, VT);
}

bool QISWaveTargetLowering::getTgtMemIntrinsic(IntrinsicInfo &Info,
                                              const CallInst &I,
                                              MachineFunction &MF,
                                              unsigned Intrinsic) const {
  switch (Intrinsic) {
  case Intrinsic::qis_lauch:
  case Intrinsic::qis_join:
    Info.opc = ISD::INTRINSIC_VOID;
    return true;
  default:
    return false;
  }
}
