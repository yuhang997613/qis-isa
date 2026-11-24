//===- QISWaveMCCodeEmitter.cpp - QISWave Binary Code Emitter Implementation -*- C++ -*-===//
//
// Phase 5: MCInst → 32-bit 二进制编码
//
// 编码方案:
//   - R-type: opcode[7:0] | funct3[10:8] | rs2[15:11] | rs1[20:16] | rd[25:21] | funct7[29:26] | op_top[31:30]
//   - I-type: opcode[7:0] | funct3[10:8] | rd[20:16] | rs1[25:21] | imm[11:0]@bits[11:31] | funct7[29:26]
//   - S-type: opcode[7:0] | funct3[10:8] | rs2[15:11] | rs1[20:16] | imm_lo[6:2]@7 | imm_hi[11:5]@25-31
//   - U-type: opcode[7:0] | rd[20:16] | imm[11:31] | funct7[29:26]
//   - J-type: opcode[7:0] | rd[20:16] | imm_complex[11:31] | funct7[29:26]
//   - BARRIER: opcode[7:0] | cnt[8:15]
//   - HLT: 0xFFFFFF?? (signature)
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWaveMCCodeEmitter.h"
#include "QISWaveEncoding.h"
#include "QISWave.h"
#include "QISWaveInstrInfo.h"

#include "llvm/MC/MCAsmInfo.h"
#include "llvm/MC/MCContext.h"
#include "llvm/MC/MCExpr.h"
#include "llvm/MC/MCInst.h"
#include "llvm/MC/MCInstrInfo.h"
#include "llvm/MC/MCRegisterInfo.h"
#include "llvm/MC/MCSymbol.h"
#include "llvm/MC/MCSubtargetInfo.h"
#include "llvm/Support/Debug.h"
#include "llvm/Support/ErrorHandling.h"
#include "llvm/Support/LEB128.h"
#include "llvm/Support/raw_ostream.h"

#include <cassert>
#include <cstring>

using namespace llvm;

#define DEBUG_TYPE "qiswave-mccode-emitter"

// ═══════════════════════════════════════════════════════════
// 构造 / 析构
// ═══════════════════════════════════════════════════════════

QISWaveMCCodeEmitter::QISWaveMCCodeEmitter(const MCInstrInfo &MCII,
                                              MCContext &Ctx)
    : MCII(MCII) {}

// ═══════════════════════════════════════════════════════════
// 主入口
// ═══════════════════════════════════════════════════════════

void QISWaveMCCodeEmitter::encodeInstruction(const MCInst &Inst,
                                              raw_ostream &OS,
                                              SmallVectorImpl<MCFixup> &Fixups,
                                              const MCSubtargetInfo &STI) const {
  uint32_t Bits = getBinaryCodeForInstr(Inst, Fixups, STI);

  // little-endian 输出 4 bytes
  for (unsigned I = 0; I < 4; ++I) {
    OS << static_cast<uint8_t>((Bits >> (I * 8)) & 0xFF);
  }

  LLVM_DEBUG(dbgs() << "[QISWave] emit 0x" << Twine::utohexstr(Bits)
                    << " for " << Inst);
}

// ═══════════════════════════════════════════════════════════
// 32-bit 编码
// ═══════════════════════════════════════════════════════════

uint64_t QISWaveMCCodeEmitter::getBinaryCodeForInstr(
    const MCInst &Inst, SmallVectorImpl<MCFixup> &Fixups,
    const MCSubtargetInfo &STI) const {

  unsigned Opcode = Inst.getOpcode();
  uint8_t Op = QISWave::OP_NOP;
  uint8_t F3 = 0;
  uint8_t F7 = 0;

  // 从 LLVM opcode 映射到 QIS OpCode
  switch (Opcode) {
  // 基础算术 — 借用 QWT 编码
  case QISWave::ADD:    Op = QISWave::OP_QWT;  F3 = QISWave::F3_RR; F7 = QISWave::F7_NORMAL; break;
  case QISWave::SUB:    Op = QISWave::OP_QQT;  F3 = QISWave::F3_RR; F7 = QISWave::F7_ALT;   break;
  case QISWave::AND:    Op = QISWave::OP_QFT;  F3 = QISWave::F3_RR; F7 = QISWave::F7_NORMAL; break;
  case QISWave::OR:     Op = QISWave::OP_QRD;  F3 = QISWave::F3_RR; F7 = QISWave::F7_NORMAL; break;
  case QISWave::XOR:    Op = QISWave::OP_WCONV;F3 = QISWave::F3_RR; F7 = QISWave::F7_NORMAL; break;
  case QISWave::SLL:    Op = QISWave::OP_WATT; F3 = QISWave::F3_RR; F7 = QISWave::F7_NORMAL; break;
  case QISWave::SRL:    Op = QISWave::OP_WPOOL;F3 = QISWave::F3_RR; F7 = QISWave::F7_NORMAL; break;
  case QISWave::SRA:    Op = QISWave::OP_WMIX; F3 = QISWave::F3_RR; F7 = QISWave::F7_ALT;   break;
  // 立即数
  case QISWave::ADDI:   Op = QISWave::OP_QWT;  F3 = QISWave::F3_RI; F7 = QISWave::F7_NORMAL; break;
  case QISWave::ANDI:   Op = QISWave::OP_QFT;  F3 = QISWave::F3_RI; F7 = QISWave::F7_NORMAL; break;
  case QISWave::ORI:    Op = QISWave::OP_QRD;  F3 = QISWave::F3_RI; F7 = QISWave::F7_NORMAL; break;
  case QISWave::XORI:   Op = QISWave::OP_WCONV;F3 = QISWave::F3_RI; F7 = QISWave::F7_NORMAL; break;
  // 内存
  case QISWave::LW:     Op = QISWave::OP_LW;   F3 = QISWave::F3_LD; F7 = QISWave::F7_NORMAL; break;
  case QISWave::SW:     Op = QISWave::OP_SW;   F3 = QISWave::F3_ST; F7 = QISWave::F7_NORMAL; break;
  case QISWave::LH:     Op = QISWave::OP_LH;   F3 = QISWave::F3_LD; F7 = QISWave::F7_NORMAL; break;
  case QISWave::SH:     Op = QISWave::OP_SH;   F3 = QISWave::F3_ST; F7 = QISWave::F7_NORMAL; break;
  case QISWave::LB:     Op = QISWave::OP_LB;   F3 = QISWave::F3_LD; F7 = QISWave::F7_NORMAL; break;
  case QISWave::SB:     Op = QISWave::OP_SB;   F3 = QISWave::F3_ST; F7 = QISWave::F7_NORMAL; break;
  // 控制
  case QISWave::JAL:    Op = QISWave::OP_JAL;  F3 = QISWave::F3_JAL;F7 = QISWave::F7_NORMAL; break;
  case QISWave::BEQ:    Op = QISWave::OP_BEQ;  F3 = QISWave::F3_BRANCH; F7 = QISWave::F7_NORMAL; break;
  case QISWave::BNE:    Op = QISWave::OP_BNE;  F3 = QISWave::F3_BRANCH; F7 = QISWave::F7_NORMAL; break;
  case QISWave::BLT:    Op = QISWave::OP_BLT;  F3 = QISWave::F3_BRANCH; F7 = QISWave::F7_NORMAL; break;
  case QISWave::BGE:    Op = QISWave::OP_BGE;  F3 = QISWave::F3_BRANCH; F7 = QISWave::F7_NORMAL; break;
  // 长立即数
  case QISWave::LUI:    Op = QISWave::OP_LUI;  F3 = QISWave::F3_RR; F7 = QISWave::F7_NORMAL; break;
  case QISWave::AUIPC:  Op = QISWave::OP_AUIPC;F3 = QISWave::F3_RR; F7 = QISWave::F7_NORMAL; break;
  // QIS 量子操作
  case QISWave::QWT:    Op = QISWave::OP_QWT;  F3 = QISWave::F3_RR; F7 = QISWave::F7_QIS;  break;
  case QISWave::QQT:    Op = QISWave::OP_QQT;  F3 = QISWave::F3_RR; F7 = QISWave::F7_QIS;  break;
  case QISWave::QFT:    Op = QISWave::OP_QFT;  F3 = QISWave::F3_RR; F7 = QISWave::F7_QIS;  break;
  case QISWave::QRD:    Op = QISWave::OP_QRD;  F3 = QISWave::F3_RR; F7 = QISWave::F7_QIS;  break;
  // WOP 复数波
  case QISWave::WCONV:  Op = QISWave::OP_WCONV;F3 = QISWave::F3_RR; F7 = QISWave::F7_WAVE; break;
  case QISWave::WATT:   Op = QISWave::OP_WATT; F3 = QISWave::F3_RR; F7 = QISWave::F7_WAVE; break;
  case QISWave::WPOOL:  Op = QISWave::OP_WPOOL;F3 = QISWave::F3_RR; F7 = QISWave::F7_WAVE; break;
  case QISWave::WMIX:   Op = QISWave::OP_WMIX; F3 = QISWave::F3_RR; F7 = QISWave::F7_WAVE; break;
  // MOP 矩阵
  case QISWave::MRT:    Op = QISWave::OP_MRT;  F3 = QISWave::F3_RR; F7 = QISWave::F7_MOE;  break;
  case QISWave::MQA:    Op = QISWave::OP_MQA;  F3 = QISWave::F3_RR; F7 = QISWave::F7_MOE;  break;
  case QISWave::MMV:    Op = QISWave::OP_MMV;  F3 = QISWave::F3_RR; F7 = QISWave::F7_MOE;  break;
  case QISWave::MCL:    Op = QISWave::OP_MCL;  F3 = QISWave::F3_RR; F7 = QISWave::F7_MOE;  break;
  case QISWave::MCONV2D:Op = QISWave::OP_MCONV2D;F3 = QISWave::F3_RR;F7 = QISWave::F7_MOE;break;
  case QISWave::MPOOL2D:Op = QISWave::OP_MPOOL2D;F3 = QISWave::F3_RR;F7 = QISWave::F7_MOE;break;
  case QISWave::MNORM2D:Op = QISWave::OP_MNORM2D;F3 = QISWave::F3_RR;F7 = QISWave::F7_MOE;break;
  case QISWave::MCP:    Op = QISWave::OP_MCPY; F3 = QISWave::F3_RR; F7 = QISWave::F7_MOE;  break;
  // TOP 时间
  case QISWave::TTC:    Op = QISWave::OP_TTC;  F3 = QISWave::F3_RI; F7 = QISWave::F7_TIME; break;
  case QISWave::TMR:    Op = QISWave::OP_TMR;  F3 = QISWave::F3_RR; F7 = QISWave::F7_TIME; break;
  case QISWave::TQC:    Op = QISWave::OP_TQC;  F3 = QISWave::F3_RI; F7 = QISWave::F7_TIME; break;
  case QISWave::SYSCALL:Op = QISWave::OP_SYS;  F3 = QISWave::F3_RI; F7 = QISWave::F7_TIME; break;
  // 同步
  case QISWave::BARRIER:Op = QISWave::OP_BARRIER;F3 = QISWave::F3_BARRIER;F7 = QISWave::F7_BARRIER; break;
  case QISWave::FENCE:  Op = QISWave::OP_FENCE;F3 = QISWave::F3_BARRIER;F7 = QISWave::F7_BARRIER; break;
  // 控制
  case QISWave::RET:    Op = QISWave::OP_RET;  F3 = QISWave::F3_RR; F7 = QISWave::F7_NORMAL; break;
  case QISWave::CALL:   Op = QISWave::OP_CALL; F3 = QISWave::F3_RR; F7 = QISWave::F7_NORMAL; break;
  case QISWave::HLT:    return QISWave::encodeHLT();
  case QISWave::NOP:    return 0x00000013;  // ADDI x0, x0, 0 (standard NOP)
  default:
    errs() << "[QISWave] 未知 opcode: " << Opcode << "\n";
    return 0;
  }

  // 提取操作数
  uint8_t Rd = 0, Rs1 = 0, Rs2 = 0;
  int32_t Imm = 0;

  for (unsigned I = 0; I < Inst.getNumOperands(); ++I) {
    const MCOperand &Op = Inst.getOperand(I);
    if (Op.isReg()) {
      uint8_t RegID = encodePhysReg(Op.getReg());
      if (I == 0) Rd = RegID;
      else if (I == 1) Rs1 = RegID;
      else if (I == 2) Rs2 = RegID;
    } else if (Op.isImm()) {
      Imm = Op.getImm();
    } else if (Op.isExpr()) {
      // 符号表达式, 添加 fixup
      const MCExpr *Expr = Op.getExpr();
      unsigned FixupKind;
      switch (F3) {
      case QISWave::F3_BRANCH: FixupKind = QISWave::fixup_qiswave_branch; break;
      case QISWave::F3_JAL:    FixupKind = QISWave::fixup_qiswave_jal;    break;
      default:                  FixupKind = QISWave::fixup_qiswave_call;   break;
      }
      Fixups.push_back(MCFixup::create(0, Expr, (MCFixupKind)FixupKind));
    }
  }

  // 按格式编码
  switch (F3) {
  case QISWave::F3_RR:       return QISWave::encodeR(Op, F3, Rs2, Rs1, Rd, F7);
  case QISWave::F3_RI:       return QISWave::encodeI(Op, F3, Rd, Rs1, Imm, F7);
  case QISWave::F3_LD:       return QISWave::encodeI(Op, F3, Rd, Rs1, Imm, F7);
  case QISWave::F3_ST:       return QISWave::encodeS(Op, F3, Rs2, Rs1, Imm);
  case QISWave::F3_BRANCH:   return QISWave::encodeB(Op, F3, Rs2, Rs1, Imm);
  case QISWave::F3_JAL:      return QISWave::encodeJ(Op, F3, Rs1, Imm);
  case QISWave::F3_BARRIER:  return QISWave::encodeBarrier(Op, (uint8_t)Imm);
  default:
    return QISWave::encodeR(Op, F3, Rs2, Rs1, Rd, F7);
  }
}

// ═══════════════════════════════════════════════════════════
// 寄存器编码
// ═══════════════════════════════════════════════════════════

uint8_t QISWaveMCCodeEmitter::encodePhysReg(unsigned Reg) const {
  // GPR 0-31: 编码 0-31
  if (Reg >= QISWave::R0 && Reg <= QISWave::R31) {
    return Reg - QISWave::R0;
  }
  // PSI 32-47: 编码 0-15 (压缩)
  if (Reg >= QISWave::P0 && Reg <= QISWave::P15) {
    return Reg - QISWave::P0;
  }
  // ACC 48
  if (Reg == QISWave::ACC) {
    return 48;
  }
  return 0;
}

// ═══════════════════════════════════════════════════════════
// 占位: R/I/S/U 编码器 (使用 Encoding.h 中的实现)
// ═══════════════════════════════════════════════════════════

uint32_t QISWaveMCCodeEmitter::encodeR(const MCInst &Inst, unsigned OpNo,
                                          SmallVectorImpl<MCFixup> &Fixups,
                                          const MCSubtargetInfo &STI) const {
  return 0;  // 已通过 getBinaryCodeForInstr 路径处理
}

uint32_t QISWaveMCCodeEmitter::encodeI(const MCInst &Inst, unsigned OpNo,
                                          SmallVectorImpl<MCFixup> &Fixups,
                                          const MCSubtargetInfo &STI) const {
  return 0;
}

uint32_t QISWaveMCCodeEmitter::encodeS(const MCInst &Inst, unsigned OpNo,
                                          SmallVectorImpl<MCFixup> &Fixups,
                                          const MCSubtargetInfo &STI) const {
  return 0;
}

uint32_t QISWaveMCCodeEmitter::encodeU(const MCInst &Inst, unsigned OpNo,
                                          SmallVectorImpl<MCFixup> &Fixups,
                                          const MCSubtargetInfo &STI) const {
  return 0;
}

// ═══════════════════════════════════════════════════════════
// Fixup
// ═══════════════════════════════════════════════════════════

void QISWaveMCCodeEmitter::getFixupForOperand(const MCInst &Inst,
                                                  unsigned OpIdx,
                                                  unsigned Kind,
                                                  uint64_t Offset,
                                                  SmallVectorImpl<MCFixup> &Fixups) const {
  const MCOperand &MO = Inst.getOperand(OpIdx);
  if (!MO.isExpr()) return;
  Fixups.push_back(MCFixup::create(Offset, MO.getExpr(), (MCFixupKind)Kind));
}
