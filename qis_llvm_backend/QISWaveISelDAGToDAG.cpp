//===- QISWaveISelDAGToDAG.cpp - QISWave DAG Pattern ISel -*- C++ -*-===//
//
// 自定义 DAG ISel: 处理 QIS 特殊节点 (WOP/QOP/MOP 家族)
// 包含:
//   - 复数 (PSI 寄存器) 寻址
//   - 量子内建节点
//   - BARRIER / 同步
//   - PSI 寄存器选择规则
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWave.h"
#include "QISWaveISelLowering.h"
#include "QISWaveInstrInfo.h"
#include "QISWaveMachineFunctionInfo.h"
#include "QISWaveRegisterInfo.h"
#include "QISWaveSubtarget.h"
#include "QISWaveTargetMachine.h"

#include "llvm/CodeGen/MachineFunction.h"
#include "llvm/CodeGen/MachineInstrBuilder.h"
#include "llvm/CodeGen/MachineRegisterInfo.h"
#include "llvm/CodeGen/SelectionDAG.h"
#include "llvm/CodeGen/SelectionDAGISel.h"
#include "llvm/IR/Function.h"
#include "llvm/IR/Intrinsics.h"
#include "llvm/IR/Type.h"
#include "llvm/Support/Debug.h"
#include "llvm/Support/ErrorHandling.h"
#include "llvm/Support/raw_ostream.h"

using namespace llvm;

#define DEBUG_TYPE "qiswave-dagisel"

QISWaveDAGToDAGISel::QISWaveDAGToDAGISel(QISWaveTargetMachine &TM,
                                           CodeGenOptLevel OptLevel)
    : SelectionDAGISel(TM, OptLevel) {}

bool QISWaveDAGToDAGISel::runOnMachineFunction(MachineFunction &MF) {
  Subtarget = &MF.getSubtarget<QISWaveSubtarget>();
  return SelectionDAGISel::runOnMachineFunction(MF);
}

bool QISWaveDAGToDAGISel::SelectInlineAsmMemoryOperand(
    const SDNode *N, unsigned ConstraintID, std::vector<SDValue> &OutOps) {
  SDValue Op(N, 0);
  SDValue Base, Offset;
  if (SelectAddr(Op, Base, Offset)) {
    OutOps.push_back(Base);
    OutOps.push_back(Offset);
    return false;
  }
  return true;
}


// ═══════════════════════════════════════════════════════════
// 寻址模式选择
// ═══════════════════════════════════════════════════════════
bool QISWaveDAGToDAGISel::SelectAddr(SDValue N, SDValue &Base, SDValue &Offset) {
  // 类型 1: FI (栈帧偏移)
  if (SelectAddrFI(N, Base))
    return true;

  // 类型 2: 寄存器 + 12-bit 立即数
  if (N.getOpcode() == ISD::ADD &&
      N.getOperand(1).getOpcode() == ISD::Constant &&
      isa<FrameIndexSDNode>(N.getOperand(0))) {
    return SelectAddrFI(N.getOperand(0), Base);
  }

  // 类型 3: 全局地址 (GPR + 12-bit)
  if (N.getOpcode() == QISWaveISD::LUI ||
      (N.getOpcode() == ISD::TargetGlobalAddress)) {
    Base = N;
    Offset = CurDAG->getTargetConstant(0, SDLoc(N), MVT::i32);
    return true;
  }

  // 默认: base = N, offset = 0
  Base = N;
  Offset = CurDAG->getTargetConstant(0, SDLoc(N), MVT::i32);
  return true;
}

bool QISWaveDAGToDAGISel::SelectAddrFI(SDValue Addr, SDValue &Base) {
  if (auto *FIN = dyn_cast<FrameIndexSDNode>(Addr)) {
    Base = CurDAG->getTargetFrameIndex(FIN->getIndex(), MVT::i32);
    return true;
  }
  // ADD ri, FI
  if (Addr.getOpcode() == ISD::ADD &&
      isa<FrameIndexSDNode>(Addr.getOperand(0))) {
    auto *FIN = cast<FrameIndexSDNode>(Addr.getOperand(0));
    SDValue Imm = Addr.getOperand(1);
    if (ConstantSDNode *CN = dyn_cast<ConstantSDNode>(Imm)) {
      if (isInt<12>(CN->getSExtValue())) {
        Base = CurDAG->getTargetFrameIndex(FIN->getIndex(), MVT::i32);
        return true;
      }
    }
  }
  return false;
}


// ═══════════════════════════════════════════════════════════
// QIS 自定义指令选择
// ═══════════════════════════════════════════════════════════
bool QISWaveDAGToDAGISel::SelectWCONV(SDNode *N) {
  // WCONV 接受两个 PSI 寄存器
  SDValue Op0 = N->getOperand(0);
  SDValue Op1 = N->getOperand(1);
  if (Op0.getValueType() != MVT::f16 || Op1.getValueType() != MVT::f16) {
    errs() << "[QISWave] WCONV 操作数类型错误: 必须为 f16 (PSI)\n";
    return false;
  }
  SDValue RD = CurDAG->getRegister(0, MVT::f16);  // placeholder
  SDNode *Res = CurDAG->getMachineNode(QISWave::WCONV_RR, SDLoc(N),
                                        MVT::f16, RD, Op0, Op1);
  ReplaceNode(N, Res);
  return true;
}

bool QISWaveDAGToDAGISel::SelectWATT(SDNode *N) {
  SDValue Op0 = N->getOperand(0);
  SDValue Op1 = N->getOperand(1);
  SDNode *Res = CurDAG->getMachineNode(QISWave::WATT_RR, SDLoc(N),
                                        MVT::f16,
                                        CurDAG->getRegister(0, MVT::f16),
                                        Op0, Op1);
  ReplaceNode(N, Res);
  return true;
}

bool QISWaveDAGToDAGISel::SelectWPOOL(SDNode *N) {
  SDValue Op0 = N->getOperand(0);
  SDValue Op1 = N->getOperand(1);
  SDNode *Res = CurDAG->getMachineNode(QISWave::WPOOL_RI, SDLoc(N),
                                        MVT::f16,
                                        CurDAG->getRegister(0, MVT::f16),
                                        Op0, Op1);
  ReplaceNode(N, Res);
  return true;
}

bool QISWaveDAGToDAGISel::SelectWMIX(SDNode *N) {
  SDValue Op0 = N->getOperand(0);
  SDValue Op1 = N->getOperand(1);
  SDNode *Res = CurDAG->getMachineNode(QISWave::WMIX_RR, SDLoc(N),
                                        MVT::f16,
                                        CurDAG->getRegister(0, MVT::f16),
                                        Op0, Op1);
  ReplaceNode(N, Res);
  return true;
}

bool QISWaveDAGToDAGISel::SelectQWT(SDNode *N) {
  // QWT 接受 i32 → 产生 i32 (Gray 编码)
  SDValue Op0 = N->getOperand(0);
  SDValue Op1 = N->getOperand(1);
  SDNode *Res;
  if (Op1.getOpcode() == ISD::Constant) {
    // 立即数版本: QWT_RI
    int64_t Imm = cast<ConstantSDNode>(Op1)->getSExtValue();
    if (isInt<12>(Imm)) {
      Res = CurDAG->getMachineNode(QISWave::QWT_RI, SDLoc(N),
                                    MVT::i32,
                                    CurDAG->getRegister(0, MVT::i32),
                                    Op0, Op1);
    } else {
      errs() << "[QISWave] QWT 立即数超 12-bit 范围: " << Imm << "\n";
      return false;
    }
  } else {
    // 寄存器版本: QWT_RR
    Res = CurDAG->getMachineNode(QISWave::QWT_RR, SDLoc(N),
                                  MVT::i32,
                                  CurDAG->getRegister(0, MVT::i32),
                                  Op0, Op1);
  }
  ReplaceNode(N, Res);
  return true;
}

bool QISWaveDAGToDAGISel::SelectMMV(SDNode *N) {
  SDValue Op0 = N->getOperand(0);
  SDValue Op1 = N->getOperand(1);
  SDNode *Res = CurDAG->getMachineNode(QISWave::MMV_RR, SDLoc(N),
                                        MVT::i32,
                                        CurDAG->getRegister(0, MVT::i32),
                                        Op0, Op1);
  ReplaceNode(N, Res);
  return true;
}

bool QISWaveDAGToDAGISel::SelectMCONV2D(SDNode *N) {
  if (!Subtarget->hasMOPConv2D()) {
    errs() << "[QISWave] MCONV2D 不可用 (需要 +mop-conv2d)\n";
    return false;
  }
  SDValue Op0 = N->getOperand(0);
  SDValue Op1 = N->getOperand(1);
  SDNode *Res = CurDAG->getMachineNode(QISWave::MCONV2D_RR, SDLoc(N),
                                        MVT::i32,
                                        CurDAG->getRegister(0, MVT::i32),
                                        Op0, Op1);
  ReplaceNode(N, Res);
  return true;
}

bool QISWaveDAGToDAGISel::SelectMQA(SDNode *N) {
  SDValue Op0 = N->getOperand(0);
  SDValue Op1 = N->getOperand(1);
  SDNode *Res = CurDAG->getMachineNode(QISWave::MQA_RI, SDLoc(N),
                                        MVT::i32,
                                        CurDAG->getRegister(0, MVT::i32),
                                        Op0, Op1);
  ReplaceNode(N, Res);
  return true;
}

bool QISWaveDAGToDAGISel::SelectBARRIER(SDNode *N) {
  if (!Subtarget->needsBarrier()) {
    // 单 PCU 不需要屏障 — 直接消除
    ReplaceNode(N, N->getOperand(0));
    return true;
  }
  SDValue Op0 = N->getOperand(0);
  SDNode *Res = CurDAG->getMachineNode(QISWave::BARRIER, SDLoc(N),
                                        MVT::Other, Op0);
  ReplaceNode(N, Res);
  return true;
}


// ═══════════════════════════════════════════════════════════
// P0-5 §5.6 / §7 future work (2) — 复杂 ISel pattern 手动 SelectCode
// ═══════════════════════════════════════════════════════════
//
// 简单 pattern (POP/LSU/SCALAR/BRH_JMP/BRH_JAL/EMQ 内建形式) 由
// TableGen Pat (QISWaveISelPatterns.td) 自动生成 SelectCode 处理.
//
// 此处仅处理 raw DAG 形式的复杂 pattern, 这些 pattern 在 TableGen
// 中难以直接表达 (涉及非标准节点 fsin/fnot, 或 brcond + setcc 复合形式):
//   EMQ_RABI  — (fadd (fsin (fmul a, b)), imm) → EMQ_RABI
//   EMQ_CPMG  — (fmul (xor a, -1), b)         → EMQ_CPMG  (fnot = xor -1)
//   BRH_BEQ   — (brcond (setcc a, b, SETEQ), bb) → BRH_BEQ
//   BRH_BNE   — (brcond (setcc a, b, SETNE), bb) → BRH_BNE
//

// SelectEMQ_RABI: fmul + fsin + fadd → EMQ_RABI 单条指令
//
//   原始 DAG:   (fadd (fsin (fmul $rs1, $rs2)), $imm)
//   降低为:     EMQ_RABI $rd, $rs1, $rs2, $imm
//
// 注意: QISWave 默认将 f32 的 FMUL/FADD 设为 Expand, 因此该 raw
//       形式仅在浮点扩展启用 (Subtarget->hasWave() 且操作数为 f32)
//       时才会出现在 DAG 中. 未启用时该函数返回 false, 由 SelectCode
//       走默认展开路径.
bool QISWaveDAGToDAGISel::SelectEMQ_RABI(SDNode *N) {
  if (N->getOpcode() != ISD::FADD)
    return false;

  SDValue FAddNode(N, 0);
  SDValue SinOp = FAddNode.getOperand(0);
  SDValue ImmOp = FAddNode.getOperand(1);

  // 检查 operand(0) 是否为 fsin
  if (SinOp.getOpcode() != ISD::FSIN)
    return false;

  // 检查 fsin 的输入是否为 fmul
  SDValue FMul = SinOp.getOperand(0);
  if (FMul.getOpcode() != ISD::FMUL)
    return false;

  // 检查 ImmOp 是否为 12-bit 立即数
  ConstantSDNode *CN = dyn_cast<ConstantSDNode>(ImmOp);
  if (!CN)
    return false;
  int64_t Imm = CN->getSExtValue();
  if (!isInt<12>(Imm))
    return false;

  // 匹配成功, 发射 EMQ_RABI 单条指令
  SDValue Rs1 = FMul.getOperand(0);
  SDValue Rs2 = FMul.getOperand(1);
  SDValue ImmVal = CurDAG->getTargetConstant(Imm, SDLoc(N), MVT::i32);
  SDValue Rd = CurDAG->getRegister(0, MVT::i32);

  SDNode *Res = CurDAG->getMachineNode(QISWave::EMQ_RABI, SDLoc(N),
                                        MVT::i32, Rd, Rs1, Rs2, ImmVal);
  ReplaceNode(N, Res);
  return true;
}

// SelectEMQ_CPMG: fnot + fmul → EMQ_CPMG 单条指令
//
//   原始 DAG:   (fmul (xor $rs1, -1), $rs2)   // fnot(a) = ~a = xor(a, -1)
//   降低为:     EMQ_CPMG $rd, $rs1, $rs2
//
// 说明: fnot 在 generic LLVM ISD 中无对应节点, 故识别为 (xor X, -1).
bool QISWaveDAGToDAGISel::SelectEMQ_CPMG(SDNode *N) {
  if (N->getOpcode() != ISD::FMUL)
    return false;

  SDValue FMulNode(N, 0);
  SDValue Op0 = FMulNode.getOperand(0);
  SDValue Rs2 = FMulNode.getOperand(1);

  // 检查 Op0 是否为 (xor X, -1) 即 ~X
  if (Op0.getOpcode() != ISD::XOR)
    return false;

  SDValue XorLHS = Op0.getOperand(0);
  SDValue XorRHS = Op0.getOperand(1);

  // 找到 -1 常量, 另一边为 Rs1
  SDValue Rs1;
  bool Matched = false;
  if (ConstantSDNode *CR = dyn_cast<ConstantSDNode>(XorRHS)) {
    if (CR->getAPIntValue().isAllOnesValue()) {  // -1 = 0xFF...F
      Rs1 = XorLHS;
      Matched = true;
    }
  }
  if (!Matched) {
    if (ConstantSDNode *CL = dyn_cast<ConstantSDNode>(XorLHS)) {
      if (CL->getAPIntValue().isAllOnesValue()) {
        Rs1 = XorRHS;
        Matched = true;
      }
    }
  }
  if (!Matched)
    return false;

  // 匹配成功, 发射 EMQ_CPMG 单条指令
  SDValue Rd = CurDAG->getRegister(0, MVT::i32);
  SDNode *Res = CurDAG->getMachineNode(QISWave::EMQ_CPMG, SDLoc(N),
                                        MVT::i32, Rd, Rs1, Rs2);
  ReplaceNode(N, Res);
  return true;
}

// SelectBRH_BEQ: brcond + seteq → BRH_BEQ 单条指令
//
//   原始 DAG:   (brcond (setcc $rs1, $rs2, SETEQ), $dst)
//   降低为:     BRH_BEQ $rs1, $rs2, $dst
//
// 对应 isel_patterns.py 中的 "sub + beq" 序列.
bool QISWaveDAGToDAGISel::SelectBRH_BEQ(SDNode *N) {
  if (N->getOpcode() != ISD::BRCOND)
    return false;

  SDValue BrNode(N, 0);
  // BRCOND 操作数: Chain, Cond, Dest
  SDValue Cond = BrNode.getOperand(1);
  SDValue Dest = BrNode.getOperand(2);

  // 检查 Cond 是否为 setcc
  if (Cond.getOpcode() != ISD::SETCC)
    return false;

  SDValue LHS = Cond.getOperand(0);
  SDValue RHS = Cond.getOperand(1);
  SDValue CC = Cond.getOperand(2);

  // 检查条件码是否为 SETEQ
  auto *CCNode = dyn_cast<CondCodeSDNode>(CC);
  if (!CCNode || CCNode->get() != ISD::SETEQ)
    return false;

  // 匹配成功, 发射 BRH_BEQ 单条指令
  SDNode *Res = CurDAG->getMachineNode(QISWave::BRH_BEQ, SDLoc(N),
                                        MVT::Other, LHS, RHS, Dest);
  ReplaceNode(N, Res);
  return true;
}

// SelectBRH_BNE: brcond + setne → BRH_BNE 单条指令
//
//   原始 DAG:   (brcond (setcc $rs1, $rs2, SETNE), $dst)
//   降低为:     BRH_BNE $rs1, $rs2, $dst
//
// 对应 isel_patterns.py 中的 "sub + bne" 序列.
bool QISWaveDAGToDAGISel::SelectBRH_BNE(SDNode *N) {
  if (N->getOpcode() != ISD::BRCOND)
    return false;

  SDValue BrNode(N, 0);
  SDValue Cond = BrNode.getOperand(1);
  SDValue Dest = BrNode.getOperand(2);

  if (Cond.getOpcode() != ISD::SETCC)
    return false;

  SDValue LHS = Cond.getOperand(0);
  SDValue RHS = Cond.getOperand(1);
  SDValue CC = Cond.getOperand(2);

  // 检查条件码是否为 SETNE
  auto *CCNode = dyn_cast<CondCodeSDNode>(CC);
  if (!CCNode || CCNode->get() != ISD::SETNE)
    return false;

  // 匹配成功, 发射 BRH_BNE 单条指令
  SDNode *Res = CurDAG->getMachineNode(QISWave::BRH_BNE, SDLoc(N),
                                        MVT::Other, LHS, RHS, Dest);
  ReplaceNode(N, Res);
  return true;
}


// ═══════════════════════════════════════════════════════════
// 主入口: Select
// ═══════════════════════════════════════════════════════════
bool QISWaveDAGToDAGISel::Select(SDNode *N) {
  unsigned Opc = N->getOpcode();
  SDLoc DL(N);

  // ── QIS 内建 ──
  if (Opc == ISD::INTRINSIC_WO_CHAIN || Opc == ISD::INTRINSIC_VOID) {
    unsigned IID = N->getAsZExtVal();
    switch (IID) {
    case Intrinsic::qis_qwt:    return SelectQWT(N);
    case Intrinsic::qis_wconv:  return SelectWCONV(N);
    case Intrinsic::qis_watt:   return SelectWATT(N);
    case Intrinsic::qis_wpool:  return SelectWPOOL(N);
    case Intrinsic::qis_wmix:   return SelectWMIX(N);
    case Intrinsic::qis_mmv:    return SelectMMV(N);
    case Intrinsic::qis_mconv2d: return SelectMCONV2D(N);
    case Intrinsic::qis_mqa:    return SelectMQA(N);
    case Intrinsic::qis_barrier: return SelectBARRIER(N);
    // ── P0-5 §5.6: 15 条 ISel pattern 的内建形式 ──
    // 简单形式由 TableGen Pat 自动处理 (走 SelectCode), 此处显式列出
    // 便于调试与未来扩展 (例如对 EMQ_RABI 增加 Subtarget 检查).
    case Intrinsic::qis_prob_expect:
    case Intrinsic::qis_prob_mutual_info:
    case Intrinsic::qis_prob_entropy:
    case Intrinsic::qis_emq_rabi:
    case Intrinsic::qis_emq_cpmg:
    case Intrinsic::qis_brh_beq:
    case Intrinsic::qis_brh_bne:
    case Intrinsic::qis_brh_jmp:
    case Intrinsic::qis_brh_jal:
    case Intrinsic::qis_lsu_ld:
    case Intrinsic::qis_lsu_st:
    case Intrinsic::qis_scalar_pass:
    case Intrinsic::qis_scalar_add:
    case Intrinsic::qis_scalar_mul:
    case Intrinsic::qis_scalar_max:
      // 走 TableGen 自动生成的 SelectCode (QISWaveISelPatterns.td 中的 Pat)
      return SelectCode(N);
    default:
      break;
    }
  }

  // ── P0-5 §5.6: 复杂 raw DAG pattern 手动 SelectCode ──
  // 这些 pattern 涉及非标准 ISD 节点 (fsin) 或复合形式 (brcond + setcc),
  // 在 TableGen 中难以直接表达, 故在此手动识别.
  switch (Opc) {
  case ISD::FADD:
    // EMQ_RABI raw: (fadd (fsin (fmul a, b)), imm)
    if (SelectEMQ_RABI(N))
      return true;
    break;
  case ISD::FMUL:
    // EMQ_CPMG raw: (fmul (xor a, -1), b)  // fnot + fmul
    if (SelectEMQ_CPMG(N))
      return true;
    break;
  case ISD::BRCOND:
    // BRH_BEQ raw: (brcond (setcc a, b, SETEQ), dst)
    // BRH_BNE raw: (brcond (setcc a, b, SETNE), dst)
    if (SelectBRH_BEQ(N))
      return true;
    if (SelectBRH_BNE(N))
      return true;
    break;
  default:
    break;
  }

  // ── 自动生成的选择 (来自 .inc 表格) ──
  return SelectCode(N);
}
