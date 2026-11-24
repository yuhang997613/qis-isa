//===-- RISCVSubtargetXqiswave.cpp - Xqiswave implementation ---*- C++ -*-===//
//
// 注入位置: llvm/lib/Target/RISCV/RISCVSubtarget.cpp
//===----------------------------------------------------------------------===//

#include "RISCVSubtarget.h"
#include "llvm/MC/SubtargetFeature.h"

using namespace llvm;

bool RISCVSubtarget::isPSIRegister(unsigned Reg) const {
  // PSI0-PSI15
  return Reg >= RISCV::PSI0 && Reg <= RISCV::PSI15;
}

unsigned RISCVSubtarget::getQISLatency(unsigned Opcode) const {
  switch (Opcode) {
  case RISCV::QQ:    return 3;
  case RISCV::QFT:   return 8;
  case RISCV::QWT:   return 6;
  case RISCV::QENT:  return 2;
  case RISCV::WCONV: return 4;
  case RISCV::WATT:  return 8;
  case RISCV::WPOOL: return 3;
  case RISCV::WNORM: return 2;
  case RISCV::MSP:   return 5;
  case RISCV::MRT:   return 4;
  case RISCV::MAC:   return 12;
  case RISCV::MMA:   return 16;
  case RISCV::TTC:   return 6;
  case RISCV::QTM:   return 10;
  case RISCV::QTUNN: return 8;
  case RISCV::BARRIER: return 1;
  case RISCV::NOP:   return 1;
  case RISCV::HLT:   return 1;
  default: return 1;
  }
}

unsigned RISCVSubtarget::getQISFamily(unsigned Opcode) const {
  // 0=QOP, 1=WOP, 2=MOP, 3=TOP, 0xF=SYS
  if (Opcode >= RISCV::QQ && Opcode <= RISCV::QENT)  return 0;
  if (Opcode >= RISCV::WCONV && Opcode <= RISCV::WNORM) return 1;
  if (Opcode >= RISCV::MSP && Opcode <= RISCV::MMA)    return 2;
  if (Opcode >= RISCV::TTC && Opcode <= RISCV::QTUNN)  return 3;
  if (Opcode >= RISCV::BARRIER && Opcode <= RISCV::HLT) return 0xF;
  return 0xFF;  // unknown
}

// 解析 -march=rv64ixqiswave
void RISCVSubtarget::ParseSubtargetFeatures(StringRef CPU, StringRef FS) {
  HasXqiswave = FS.contains("xqiswave");
  // ... 原有 RV64I 解析
}
