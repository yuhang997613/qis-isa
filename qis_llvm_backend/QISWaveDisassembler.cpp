//===- QISWaveDisassembler.cpp - QISWave Disassembler Implementation -*- C++ -*-===//
//
// Phase 5: 32-bit 二进制 → MCInst 反汇编
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include "QISWaveDisassembler.h"
#include "QISWave.h"
#include "QISWaveEncoding.h"
#include "QISWaveInstrInfo.h"

#include "llvm/MC/MCContext.h"
#include "llvm/MC/MCInst.h"
#include "llvm/MC/MCInstrInfo.h"
#include "llvm/MC/MCSubtargetInfo.h"
#include "llvm/Support/Debug.h"
#include "llvm/Support/ErrorHandling.h"
#include "llvm/Support/TargetRegistry.h"
#include "llvm/Support/raw_ostream.h"

#include <cstring>

using namespace llvm;

#define DEBUG_TYPE "qiswave-disassembler"

extern "C" void LLVMInitializeQISWaveDisassembler() {
  RegisterMCDisassembler<QISWaveDisassembler> X(getTheQISWaveTarget());
}

// ═══════════════════════════════════════════════════════════
// 构造
// ═══════════════════════════════════════════════════════════

QISWaveDisassembler::QISWaveDisassembler(const MCSubtargetInfo &STI,
                                            MCContext &Ctx)
    : MCDisassembler(STI, Ctx) {}

// ═══════════════════════════════════════════════════════════
// 主入口
// ═══════════════════════════════════════════════════════════

MCDisassembler::DecodeStatus
QISWaveDisassembler::getInstruction(MCInst &Instr, uint64_t &Size,
                                      ArrayRef<uint8_t> Bytes,
                                      uint64_t Address,
                                      raw_ostream &CStream) const {
  // 至少需要 4 字节
  if (Bytes.size() < 4) {
    Size = 0;
    return MCDisassembler::Fail;
  }

  // 读取 32-bit little-endian
  uint32_t Bits = (uint32_t)Bytes[0] |
                  ((uint32_t)Bytes[1] << 8) |
                  ((uint32_t)Bytes[2] << 16) |
                  ((uint32_t)Bytes[3] << 24);
  Size = 4;

  // 提取操作数字段
  uint8_t Op = Bits & 0xFF;
  uint8_t F3 = (Bits >> 8) & 0x7;
  uint8_t F7 = (Bits >> 26) & 0xF;

  // HLT 特殊
  if (Op == QISWave::OP_HLT || Bits == 0xFFFFFFFF) {
    return decodeHLT(Instr);
  }

  // BARRIER 特殊
  if (Op == QISWave::OP_BARRIER) {
    return decodeBarrier(Instr, Bits);
  }

  // 按 F3 分派
  switch (F3) {
  case QISWave::F3_RR:      return decodeR(Instr, Bits, Address);
  case QISWave::F3_RI:      return decodeI(Instr, Bits, Address);
  case QISWave::F3_LD:      return decodeI(Instr, Bits, Address);
  case QISWave::F3_ST:      return decodeS(Instr, Bits, Address);
  case QISWave::F3_BRANCH:  return decodeB(Instr, Bits, Address);
  case QISWave::F3_JAL:     return decodeJ(Instr, Bits, Address);
  case QISWave::F3_BARRIER: return decodeBarrier(Instr, Bits);
  default:
    CStream << "[QISWave] 未知 funct3: " << (int)F3 << "\n";
    return MCDisassembler::Fail;
  }
}

// ═══════════════════════════════════════════════════════════
// R-type
// ═══════════════════════════════════════════════════════════

MCDisassembler::DecodeStatus
QISWaveDisassembler::decodeR(MCInst &Inst, uint32_t Bits, uint64_t Address) const {
  uint8_t Op  = Bits & 0xFF;
  uint8_t F3  = (Bits >> 8) & 0x7;
  uint8_t Rs2 = (Bits >> 11) & 0x1F;
  uint8_t Rs1 = (Bits >> 16) & 0x1F;
  uint8_t Rd  = (Bits >> 21) & 0x1F;
  uint8_t F7  = (Bits >> 26) & 0xF;

  unsigned LLVMOpcode = lookupLLVMOpcode(Op, F3, F7);
  if (LLVMOpcode == 0) {
    return MCDisassembler::Fail;
  }

  Inst.setOpcode(LLVMOpcode);
  Inst.addOperand(MCOperand::createReg(decodePhysReg(Rd)));
  Inst.addOperand(MCOperand::createReg(decodePhysReg(Rs1)));
  Inst.addOperand(MCOperand::createReg(decodePhysReg(Rs2)));
  return MCDisassembler::Success;
}

// ═══════════════════════════════════════════════════════════
// I-type
// ═══════════════════════════════════════════════════════════

MCDisassembler::DecodeStatus
QISWaveDisassembler::decodeI(MCInst &Inst, uint32_t Bits, uint64_t Address) const {
  uint8_t Op  = Bits & 0xFF;
  uint8_t F3  = (Bits >> 8) & 0x7;
  uint8_t Rd  = (Bits >> 16) & 0x1F;
  uint8_t Rs1 = (Bits >> 21) & 0x1F;
  uint8_t F7  = (Bits >> 26) & 0xF;
  int32_t Imm = (int32_t)(Bits >> 20) & 0xFFF;  // 12-bit signed
  // sign-extend
  if (Imm & 0x800) Imm |= 0xFFFFF000;

  unsigned LLVMOpcode = lookupLLVMOpcode(Op, F3, F7);
  if (LLVMOpcode == 0) {
    return MCDisassembler::Fail;
  }

  Inst.setOpcode(LLVMOpcode);
  Inst.addOperand(MCOperand::createReg(decodePhysReg(Rd)));
  Inst.addOperand(MCOperand::createReg(decodePhysReg(Rs1)));
  Inst.addOperand(MCOperand::createImm(Imm));
  return MCDisassembler::Success;
}

// ═══════════════════════════════════════════════════════════
// S-type
// ═══════════════════════════════════════════════════════════

MCDisassembler::DecodeStatus
QISWaveDisassembler::decodeS(MCInst &Inst, uint32_t Bits, uint64_t Address) const {
  uint8_t Op  = Bits & 0xFF;
  uint8_t F3  = (Bits >> 8) & 0x7;
  uint8_t Rs2 = (Bits >> 11) & 0x1F;
  uint8_t Rs1 = (Bits >> 16) & 0x1F;
  uint8_t F7  = (Bits >> 26) & 0xF;

  // 拼接 imm[11:5] | imm[4:0]
  uint32_t ImmLo = (Bits >> 7) & 0x1F;
  uint32_t ImmHi = (Bits >> 25) & 0x7F;
  int32_t Imm = (int32_t)((ImmHi << 5) | ImmLo);
  if (Imm & 0x800) Imm |= 0xFFFFF000;

  unsigned LLVMOpcode = lookupLLVMOpcode(Op, F3, F7);
  if (LLVMOpcode == 0) {
    return MCDisassembler::Fail;
  }

  Inst.setOpcode(LLVMOpcode);
  Inst.addOperand(MCOperand::createReg(decodePhysReg(Rs2)));
  Inst.addOperand(MCOperand::createReg(decodePhysReg(Rs1)));
  Inst.addOperand(MCOperand::createImm(Imm));
  return MCDisassembler::Success;
}

// ═══════════════════════════════════════════════════════════
// B-type
// ═══════════════════════════════════════════════════════════

MCDisassembler::DecodeStatus
QISWaveDisassembler::decodeB(MCInst &Inst, uint32_t Bits, uint64_t Address) const {
  uint8_t Op  = Bits & 0xFF;
  uint8_t F3  = (Bits >> 8) & 0x7;
  uint8_t Rs2 = (Bits >> 11) & 0x1F;
  uint8_t Rs1 = (Bits >> 16) & 0x1F;
  uint8_t F7  = (Bits >> 26) & 0xF;

  // 拼接 imm[12|10:5|4:1|11]
  uint32_t Bit11   = (Bits >> 7)  & 0x1;
  uint32_t Bits4_1 = (Bits >> 8)  & 0xF;
  uint32_t Bits10_5 = (Bits >> 25) & 0x3F;
  uint32_t Bit12   = (Bits >> 31) & 0x1;
  int32_t Imm = (int32_t)((Bit12 << 12) | (Bit11 << 11) | (Bits10_5 << 5) | (Bits4_1 << 1));
  if (Imm & 0x1000) Imm |= 0xFFFFE000;

  unsigned LLVMOpcode = lookupLLVMOpcode(Op, F3, F7);
  if (LLVMOpcode == 0) {
    return MCDisassembler::Fail;
  }

  Inst.setOpcode(LLVMOpcode);
  Inst.addOperand(MCOperand::createReg(decodePhysReg(Rs1)));
  Inst.addOperand(MCOperand::createReg(decodePhysReg(Rs2)));
  // Branch: PC-relative offset
  Inst.addOperand(MCOperand::createImm(Imm));
  return MCDisassembler::Success;
}

// ═══════════════════════════════════════════════════════════
// J-type
// ═══════════════════════════════════════════════════════════

MCDisassembler::DecodeStatus
QISWaveDisassembler::decodeJ(MCInst &Inst, uint32_t Bits, uint64_t Address) const {
  uint8_t Op  = Bits & 0xFF;
  uint8_t F3  = (Bits >> 8) & 0x7;
  uint8_t Rd  = (Bits >> 16) & 0x1F;
  uint8_t F7  = (Bits >> 26) & 0xF;

  // 拼接 imm[20|10:1|11|19:12]
  uint32_t Bit11     = (Bits >> 20) & 0x1;
  uint32_t Bits10_1  = (Bits >> 21) & 0x3FF;
  uint32_t Bits19_12 = (Bits >> 12) & 0xFF;
  uint32_t Bit20     = (Bits >> 31) & 0x1;
  int32_t Imm = (int32_t)((Bit20 << 20) | (Bits19_12 << 12) | (Bit11 << 11) | (Bits10_1 << 1));
  if (Imm & 0x100000) Imm |= 0xFFE00000;

  unsigned LLVMOpcode = lookupLLVMOpcode(Op, F3, F7);
  if (LLVMOpcode == 0) {
    return MCDisassembler::Fail;
  }

  Inst.setOpcode(LLVMOpcode);
  Inst.addOperand(MCOperand::createReg(decodePhysReg(Rd)));
  Inst.addOperand(MCOperand::createImm(Imm));
  return MCDisassembler::Success;
}

// ═══════════════════════════════════════════════════════════
// U-type
// ═══════════════════════════════════════════════════════════

MCDisassembler::DecodeStatus
QISWaveDisassembler::decodeU(MCInst &Inst, uint32_t Bits, uint64_t Address) const {
  uint8_t Op  = Bits & 0xFF;
  uint8_t Rd  = (Bits >> 16) & 0x1F;
  uint8_t F7  = (Bits >> 26) & 0xF;

  int32_t Imm = (int32_t)(Bits & 0xFFFFF000);  // upper 20 bits

  unsigned LLVMOpcode = lookupLLVMOpcode(Op, 0, F7);
  if (LLVMOpcode == 0) {
    return MCDisassembler::Fail;
  }

  Inst.setOpcode(LLVMOpcode);
  Inst.addOperand(MCOperand::createReg(decodePhysReg(Rd)));
  Inst.addOperand(MCOperand::createImm(Imm));
  return MCDisassembler::Success;
}

// ═══════════════════════════════════════════════════════════
// BARRIER
// ═══════════════════════════════════════════════════════════

MCDisassembler::DecodeStatus
QISWaveDisassembler::decodeBarrier(MCInst &Inst, uint32_t Bits) const {
  uint8_t Cnt = (Bits >> 8) & 0xFF;
  Inst.setOpcode(QISWave::BARRIER);
  Inst.addOperand(MCOperand::createImm(Cnt));
  return MCDisassembler::Success;
}

// ═══════════════════════════════════════════════════════════
// HLT
// ═══════════════════════════════════════════════════════════

MCDisassembler::DecodeStatus
QISWaveDisassembler::decodeHLT(MCInst &Inst) const {
  Inst.setOpcode(QISWave::HLT);
  return MCDisassembler::Success;
}

// ═══════════════════════════════════════════════════════════
// Opcode 查找
// ═══════════════════════════════════════════════════════════

unsigned QISWaveDisassembler::lookupLLVMOpcode(uint8_t Op, uint8_t F3, uint8_t F7) const {
  // 基础算术 (F7=NORMAL, F3=RR)
  if (F3 == QISWave::F3_RR && F7 == QISWave::F7_NORMAL) {
    switch (Op) {
    case QISWave::OP_QWT:   return QISWave::ADD;
    case QISWave::OP_QQT:   return QISWave::SUB;
    case QISWave::OP_QFT:   return QISWave::AND;
    case QISWave::OP_QRD:   return QISWave::OR;
    case QISWave::OP_WCONV: return QISWave::XOR;
    case QISWave::OP_WATT:  return QISWave::SLL;
    case QISWave::OP_WPOOL: return QISWave::SRL;
    }
  }
  if (F3 == QISWave::F3_RR && F7 == QISWave::F7_ALT) {
    switch (Op) {
    case QISWave::OP_QQT:   return QISWave::SUB;
    case QISWave::OP_WMIX:  return QISWave::SRA;
    }
  }
  // 立即数
  if (F3 == QISWave::F3_RI && F7 == QISWave::F7_NORMAL) {
    switch (Op) {
    case QISWave::OP_QWT:   return QISWave::ADDI;
    case QISWave::OP_QFT:   return QISWave::ANDI;
    case QISWave::OP_QRD:   return QISWave::ORI;
    case QISWave::OP_WCONV: return QISWave::XORI;
    }
  }
  // 内存
  if (F3 == QISWave::F3_LD) {
    switch (Op) {
    case QISWave::OP_LW: return QISWave::LW;
    case QISWave::OP_LH: return QISWave::LH;
    case QISWave::OP_LB: return QISWave::LB;
    }
  }
  if (F3 == QISWave::F3_ST) {
    switch (Op) {
    case QISWave::OP_SW: return QISWave::SW;
    case QISWave::OP_SH: return QISWave::SH;
    case QISWave::OP_SB: return QISWave::SB;
    }
  }
  // 分支
  if (F3 == QISWave::F3_BRANCH) {
    switch (Op) {
    case QISWave::OP_BEQ: return QISWave::BEQ;
    case QISWave::OP_BNE: return QISWave::BNE;
    case QISWave::OP_BLT: return QISWave::BLT;
    case QISWave::OP_BGE: return QISWave::BGE;
    }
  }
  // JAL
  if (F3 == QISWave::F3_JAL && Op == QISWave::OP_JAL) {
    return QISWave::JAL;
  }
  // U-type
  if (F3 == QISWave::F3_RR) {
    if (Op == QISWave::OP_LUI) return QISWave::LUI;
    if (Op == QISWave::OP_AUIPC) return QISWave::AUIPC;
    if (Op == QISWave::OP_RET) return QISWave::RET;
    if (Op == QISWave::OP_CALL) return QISWave::CALL;
  }
  // QIS 量子
  if (F7 == QISWave::F7_QIS && F3 == QISWave::F3_RR) {
    switch (Op) {
    case QISWave::OP_QWT: return QISWave::QWT;
    case QISWave::OP_QQT: return QISWave::QQT;
    case QISWave::OP_QFT: return QISWave::QFT;
    case QISWave::OP_QRD: return QISWave::QRD;
    }
  }
  // WOP 复数波
  if (F7 == QISWave::F7_WAVE && F3 == QISWave::F3_RR) {
    switch (Op) {
    case QISWave::OP_WCONV: return QISWave::WCONV;
    case QISWave::OP_WATT:  return QISWave::WATT;
    case QISWave::OP_WPOOL: return QISWave::WPOOL;
    case QISWave::OP_WMIX:  return QISWave::WMIX;
    }
  }
  // MOP 矩阵
  if (F7 == QISWave::F7_MOE && F3 == QISWave::F3_RR) {
    switch (Op) {
    case QISWave::OP_MRT:  return QISWave::MRT;
    case QISWave::OP_MQA:  return QISWave::MQA;
    case QISWave::OP_MMV:  return QISWave::MMV;
    case QISWave::OP_MCL:  return QISWave::MCL;
    case QISWave::OP_MCONV2D: return QISWave::MCONV2D;
    case QISWave::OP_MPOOL2D: return QISWave::MPOOL2D;
    case QISWave::OP_MNORM2D: return QISWave::MNORM2D;
    case QISWave::OP_MCPY:    return QISWave::MCP;
    }
  }
  // TOP
  if (F7 == QISWave::F7_TIME) {
    switch (Op) {
    case QISWave::OP_TTC: return QISWave::TTC;
    case QISWave::OP_TMR: return QISWave::TMR;
    case QISWave::OP_TQC: return QISWave::TQC;
    case QISWave::OP_SYS: return QISWave::SYSCALL;
    }
  }
  return 0;  // 未知
}

// ═══════════════════════════════════════════════════════════
// 物理寄存器解码
// ═══════════════════════════════════════════════════════════

unsigned QISWaveDisassembler::decodePhysReg(uint8_t Encoded) const {
  if (Encoded < 32) return QISWave::R0 + Encoded;  // GPR
  if (Encoded < 48) return QISWave::P0 + (Encoded - 32);  // PSI
  if (Encoded == 48) return QISWave::ACC;
  return 0;
}
