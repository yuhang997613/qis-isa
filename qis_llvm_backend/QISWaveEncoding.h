//===- QISWaveEncoding.h - QISWave Instruction Encoding Tables -*- C++ -*-===//
//
// 18+ 指令编码表 + Fixup 类型定义
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#ifndef LLVM_LIB_TARGET_QISWAVE_QISWAVEENCODING_H
#define LLVM_LIB_TARGET_QISWAVE_QISWAVEREGISTERINFOENCODING_H

#include "llvm/Support/MathExtras.h"

namespace llvm {
namespace QISWave {

// ═══════════════════════════════════════════════════════════
// Opcode 编码 (8-bit)
// ═══════════════════════════════════════════════════════════

enum OpCode : uint8_t {
  OP_NOP      = 0x00,
  // QOP 家族 (量子操作)
  OP_QWT      = 0x10,
  OP_QQT      = 0x11,
  OP_QFT      = 0x12,
  OP_QRD      = 0x13,
  // WOP 家族 (复数波)
  OP_WCONV    = 0x20,
  OP_WATT     = 0x21,
  OP_WPOOL    = 0x22,
  OP_WMIX     = 0x23,
  // MOP 家族 (矩阵/MoE)
  OP_MRT      = 0x30,
  OP_MQA      = 0x31,
  OP_MMV      = 0x32,
  OP_MCL      = 0x33,
  OP_MCONV2D  = 0x34,
  OP_MPOOL2D  = 0x35,
  OP_MNORM2D  = 0x36,
  OP_MCPY     = 0x37,
  // TOP 家族 (时间触发)
  OP_TTC      = 0x40,
  OP_TMR      = 0x41,
  OP_TQC      = 0x42,
  OP_SYS      = 0x43,
  // 同步
  OP_BARRIER  = 0x50,
  OP_FENCE    = 0x51,
  // 控制
  OP_RET      = 0x60,
  OP_CALL     = 0x61,
  OP_JAL      = 0x62,
  OP_BEQ      = 0x63,
  OP_BNE      = 0x64,
  OP_BLT      = 0x65,
  OP_BGE      = 0x66,
  // 内存
  OP_LW       = 0x70,
  OP_SW       = 0x71,
  OP_LH       = 0x72,
  OP_SH       = 0x73,
  OP_LB       = 0x74,
  OP_SB       = 0x75,
  // 长立即数
  OP_LUI      = 0x80,
  OP_AUIPC    = 0x81,
  // 停机
  OP_HLT      = 0xFF
};

// ═══════════════════════════════════════════════════════════
// Funct3 编码 (3-bit) — QIS 自定义
// ═══════════════════════════════════════════════════════════

enum Funct3 : uint8_t {
  F3_RR       = 0x0,   // 寄存器-寄存器
  F3_RI       = 0x1,   // 寄存器-立即数
  F3_RRI      = 0x2,   // 寄存器-寄存器-立即数
  F3_LD       = 0x3,   // 内存加载
  F3_ST       = 0x4,   // 内存存储
  F3_BARRIER  = 0x5,   // 屏障
  F3_JAL      = 0x6,   // 跳转
  F3_BRANCH   = 0x7    // 分支
};

// ═══════════════════════════════════════════════════════════
// Funct7 编码 (4-bit) — 算术扩展
// ═══════════════════════════════════════════════════════════

enum Funct7 : uint8_t {
  F7_NORMAL   = 0x0,
  F7_ALT      = 0x1,   // SUB vs ADD, SRA vs SRL
  F7_QIS      = 0x2,   // QIS 扩展操作
  F7_WAVE     = 0x3,   // Wave 域操作
  F7_MOE      = 0x4,   // MoE 操作
  F7_TIME     = 0x5,   // 时间触发
  F7_BARRIER  = 0x6,
  F7_HALT     = 0xF
};

// ═══════════════════════════════════════════════════════════
// 寄存器 ID 编码 (5-bit)
// ═══════════════════════════════════════════════════════════

constexpr unsigned REG_GPR_BASE = 0;
constexpr unsigned REG_PSI_BASE = 32;
constexpr unsigned REG_ACC      = 48;

inline uint8_t encodeGPR(unsigned N) { return REG_GPR_BASE + (N & 0x1F); }
inline uint8_t encodePSI(unsigned N) { return REG_PSI_BASE + (N & 0x1F); }
inline uint8_t encodeACC()           { return REG_ACC; }

// ═══════════════════════════════════════════════════════════
// Fixup 类型
// ═══════════════════════════════════════════════════════════

enum FixupKind {
  fixup_qiswave_call         = 0,    // 32-bit PC 相对调用
  fixup_qiswave_branch       = 1,    // 12-bit B-type
  fixup_qiswave_jal          = 2,    // 20-bit JAL
  fixup_qiswave_pcrel_hi20   = 3,    // 20-bit AUIPC
  fixup_qiswave_pcrel_lo12_i = 4,    // 12-bit I-type lo
  fixup_qiswave_pcrel_lo12_s = 5,    // 12-bit S-type lo
  fixup_qiswave_48bit_addr   = 6,    // 48-bit eMRAM
  fixup_qiswave_relax        = 7,    // linker relaxation hint
  NumTargetFixupKinds
};

// ═══════════════════════════════════════════════════════════
// 编码辅助函数
// ═══════════════════════════════════════════════════════════

/// R-type: opcode(8) | funct3(3) | rs2(5) | rs1(5) | rd(5) | funct7(4) | op(2)
inline uint32_t encodeR(uint8_t op, uint8_t f3, uint8_t rs2,
                          uint8_t rs1, uint8_t rd, uint8_t f7) {
  return ((op & 0xFF) << 0) |
         ((f3 & 0x7)  << 8) |
         ((rs2 & 0x1F) << 11) |
         ((rs1 & 0x1F) << 16) |
         ((rd & 0x1F)  << 21) |
         ((f7 & 0xF)  << 26) |
         ((op & 0x3)  << 30);
}

/// I-type: opcode(8) | funct3(3) | rd(5) | rs1(5) | imm(11) | top2
inline uint32_t encodeI(uint8_t op, uint8_t f3, uint8_t rd,
                          uint8_t rs1, int32_t imm, uint8_t f7) {
  uint32_t Imm12 = static_cast<uint32_t>(imm) & 0xFFF;
  return ((op & 0xFF) << 0) |
         ((f3 & 0x7)  << 8) |
         ((rd & 0x1F) << 16) |
         ((rs1 & 0x1F) << 21) |
         (Imm12 << 11) |  // imm[11:0] 占位
         ((f7 & 0xF) << 26);
}

/// S-type: opcode(8) | funct3(3) | rs2(5) | rs1(5) | imm[4:0](5) | imm[11:5](7)
inline uint32_t encodeS(uint8_t op, uint8_t f3, uint8_t rs2,
                          uint8_t rs1, int32_t imm) {
  uint32_t Imm = static_cast<uint32_t>(imm) & 0xFFF;
  uint32_t ImmLow5  = Imm & 0x1F;
  uint32_t ImmHigh7 = (Imm >> 5) & 0x7F;
  return ((op & 0xFF) << 0) |
         ((f3 & 0x7)  << 8) |
         ((rs2 & 0x1F) << 11) |
         ((rs1 & 0x1F) << 16) |
         (ImmLow5 << 7) |
         (ImmHigh7 << 25);
}

/// B-type: opcode(8) | funct3(3) | rs2(5) | rs1(5) | imm[4:1|11](5) | imm[12|10:5](7)
inline uint32_t encodeB(uint8_t op, uint8_t f3, uint8_t rs2,
                          uint8_t rs1, int32_t imm) {
  uint32_t Imm = static_cast<uint32_t>(imm) & 0x1FFE;  // 13-bit
  uint32_t Bit11   = (Imm >> 11) & 0x1;
  uint32_t Bits4_1 = (Imm >> 1)  & 0xF;
  uint32_t Bits10_5 = (Imm >> 5) & 0x3F;
  uint32_t Bit12   = (Imm >> 12) & 0x1;
  return ((op & 0xFF) << 0) |
         ((f3 & 0x7)  << 8) |
         ((rs2 & 0x1F) << 11) |
         ((rs1 & 0x1F) << 16) |
         (Bits4_1 << 8) |
         (Bit11 << 7)  |
         (Bits10_5 << 25) |
         (Bit12 << 31);
}

/// U-type: opcode(8) | rd(5) | imm[31:12](20) | top4
inline uint32_t encodeU(uint8_t op, uint8_t rd, int32_t imm) {
  uint32_t Imm20 = (static_cast<uint32_t>(imm) >> 12) & 0xFFFFF;
  return ((op & 0xFF) << 0) |
         ((rd & 0x1F) << 16) |
         (Imm20 << 11);
}

/// J-type: opcode(8) | rd(5) | imm[20|10:1|11|19:12](20) | top4
inline uint32_t encodeJ(uint8_t op, uint8_t rd, int32_t imm) {
  uint32_t Imm = static_cast<uint32_t>(imm) & 0x1FFFFE;  // 21-bit
  uint32_t Bits10_1  = (Imm >> 1)  & 0x3FF;
  uint32_t Bit11     = (Imm >> 11) & 0x1;
  uint32_t Bits19_12 = (Imm >> 12) & 0xFF;
  uint32_t Bit20     = (Imm >> 20) & 0x1;
  return ((op & 0xFF) << 0) |
         ((rd & 0x1F) << 16) |
         (Bits10_1 << 11) |
         (Bit11 << 20)    |
         (Bits19_12 << 12) |
         (Bit20 << 31);
}

/// Barrier: opcode(8) | funct3(3) | cnt(8) | reserved(13)
inline uint32_t encodeBarrier(uint8_t op, uint8_t cnt) {
  return ((op & 0xFF) << 0) | ((cnt & 0xFF) << 8);
}

/// HLT: opcode(8) | 0xFFF... (24-bit signature)
inline uint32_t encodeHLT() {
  return 0xFFFFFF00 | OP_HLT;
}

// ═══════════════════════════════════════════════════════════
// 指令助记符表
// ═══════════════════════════════════════════════════════════

struct MnemonicInfo {
  const char *Name;
  uint8_t Op;
  uint8_t F3;
  uint8_t F7;
  bool IsQIS;   // 标记 QIS 自定义指令
};

constexpr MnemonicInfo MNEMONIC_TABLE[] = {
  // 基础算术
  {"add",   OP_QWT,  F3_RR,  F7_NORMAL, false},  // 借用 QWT 编码
  {"sub",   OP_QQT,  F3_RR,  F7_ALT,    false},
  {"and",   OP_QFT,  F3_RR,  F7_NORMAL, false},
  {"or",    OP_QRD,  F3_RR,  F7_NORMAL, false},
  {"xor",   OP_WCONV,F3_RR,  F7_NORMAL, false},
  {"sll",   OP_WATT, F3_RR,  F7_NORMAL, false},
  {"srl",   OP_WPOOL,F3_RR,  F7_NORMAL, false},
  {"sra",   OP_WMIX, F3_RR,  F7_ALT,    false},
  // 立即数
  {"addi",  OP_QWT,  F3_RI,  F7_NORMAL, false},
  {"andi",  OP_QFT,  F3_RI,  F7_NORMAL, false},
  {"ori",   OP_QRD,  F3_RI,  F7_NORMAL, false},
  {"xori",  OP_WCONV,F3_RI,  F7_NORMAL, false},
  // 内存
  {"lw",    OP_LW,   F3_LD,  F7_NORMAL, false},
  {"sw",    OP_SW,   F3_ST,  F7_NORMAL, false},
  {"lh",    OP_LH,   F3_LD,  F7_NORMAL, false},
  {"sh",    OP_SH,   F3_ST,  F7_NORMAL, false},
  {"lb",    OP_LB,   F3_LD,  F7_NORMAL, false},
  {"sb",    OP_SB,   F3_ST,  F7_NORMAL, false},
  // 跳转
  {"jal",   OP_JAL,  F3_JAL, F7_NORMAL, false},
  {"beq",   OP_BEQ,  F3_BRANCH, F7_NORMAL, false},
  {"bne",   OP_BNE,  F3_BRANCH, F7_NORMAL, false},
  {"blt",   OP_BLT,  F3_BRANCH, F7_NORMAL, false},
  {"bge",   OP_BGE,  F3_BRANCH, F7_NORMAL, false},
  // 立即数高位
  {"lui",   OP_LUI,  F3_RR,  F7_NORMAL, false},
  {"auipc", OP_AUIPC,F3_RR,  F7_NORMAL, false},
  // 控制
  {"ret",   OP_RET,  F3_RR,  F7_NORMAL, false},
  {"call",  OP_CALL, F3_RR,  F7_NORMAL, false},
  {"hlt",   OP_HLT,  F3_RR,  F7_HALT,   false},
  // QIS 量子操作
  {"qwt",   OP_QWT,  F3_RR,  F7_QIS,    true},
  {"qqt",   OP_QQT,  F3_RR,  F7_QIS,    true},
  {"qft",   OP_QFT,  F3_RR,  F7_QIS,    true},
  {"qrd",   OP_QRD,  F3_RR,  F7_QIS,    true},
  // WOP 复数波操作
  {"wconv", OP_WCONV,F3_RR,  F7_WAVE,   true},
  {"watt",  OP_WATT, F3_RR,  F7_WAVE,   true},
  {"wpool", OP_WPOOL,F3_RR,  F7_WAVE,   true},
  {"wmix",  OP_WMIX, F3_RR,  F7_WAVE,   true},
  // MOP 矩阵操作
  {"mrt",   OP_MRT,  F3_RR,  F7_MOE,    true},
  {"mqa",   OP_MQA,  F3_RR,  F7_MOE,    true},
  {"mmv",   OP_MMV,  F3_RR,  F7_MOE,    true},
  {"mcl",   OP_MCL,  F3_RR,  F7_MOE,    true},
  {"mconv2d",OP_MCONV2D,F3_RR,F7_MOE,   true},
  {"mpool2d",OP_MPOOL2D,F3_RR,F7_MOE,   true},
  {"mnorm2d",OP_MNORM2D,F3_RR,F7_MOE,   true},
  {"mcp",   OP_MCPY, F3_RR,  F7_MOE,    true},
  // TOP 时间操作
  {"ttc",   OP_TTC,  F3_RI,  F7_TIME,   true},
  {"tmr",   OP_TMR,  F3_RR,  F7_TIME,   true},
  {"tqc",   OP_TQC,  F3_RI,  F7_TIME,   true},
  {"sys",   OP_SYS,  F3_RI,  F7_TIME,   true},
  // 同步
  {"barrier",OP_BARRIER,F3_BARRIER,F7_BARRIER,true},
  {"fence", OP_FENCE,F3_BARRIER,F7_BARRIER,true},
};

constexpr unsigned MNEMONIC_COUNT = sizeof(MNEMONIC_TABLE) / sizeof(MNemonicInfo);

/// 通过助记符查找 OpCode
inline const MnemonicInfo *findMnemonic(const char *Name) {
  for (unsigned I = 0; I < MNEMONIC_COUNT; ++I) {
    if (std::strcmp(MNEMONIC_TABLE[I].Name, Name) == 0) {
      return &MNEMONIC_TABLE[I];
    }
  }
  return nullptr;
}

} // namespace QISWave
} // namespace llvm

#endif // LLVM_LIB_TARGET_QISWAVE_QISWAVEENCODING_H
