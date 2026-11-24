//===- QISWaveJIT.cpp - QISWave Just-In-Time Compiler -*- C++ -*-===//
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-23
//
//===----------------------------------------------------------------------===//

#include "QISWaveJIT.h"

#include "llvm/Support/Debug.h"

#include <chrono>
#include <cstring>
#include <iostream>
#include <sstream>

#define DEBUG_TYPE "qiswave-jit"

namespace llvm {

// ═══════════════════════════════════════════════════════════
// QISInst
// ═══════════════════════════════════════════════════════════
uint32_t QISInst::Raw() const {
  // 32-bit 定长: [31:24] opcode [23:20] rd [19:16] rs1 [15:12] rs2 [11:0] imm
  uint32_t Op = (uint32_t)Opcode;
  uint32_t R  = (uint32_t)Rd & 0xF;
  uint32_t S1 = (uint32_t)Rs1 & 0xF;
  uint32_t S2 = (uint32_t)Rs2 & 0xF;
  uint32_t I  = Imm & 0xFFF;
  return (Op << 24) | (R << 20) | (S1 << 16) | (S2 << 12) | I;
}

std::string QISInst::Disasm() const {
  static const char *Names[] = {
      "nop", "hlt", "?", "?", "?", "?", "?", "?",   // 0x00-0x07
      "?",   "?",   "?", "?", "?", "?", "?", "?",   // 0x08-0x0F
      "add", "sub", "and","or", "xor","shl","shr","?", // 0x10-0x17
      "?",   "?",   "?", "?", "?", "?", "?", "?",   // 0x18-0x1F
      "ld",  "st",  "?", "?", "?", "?", "?", "?",   // 0x20-0x27
      "?",   "?",   "?", "?", "?", "?", "?", "?",   // 0x28-0x2F
      "jmp", "beq", "bne","?", "?", "?", "?", "?",   // 0x30-0x37
      "?",   "?",   "?", "?", "?", "?", "?", "?",   // 0x38-0x3F
      "call","ret", "?", "?", "?", "?", "?", "?",   // 0x40-0x47
      "?",   "?",   "?", "?", "?", "?", "?", "?",   // 0x48-0x4F
      "psi", "qwt", "?", "?", "?", "?", "?", "?",   // 0x50-0x57
      "?",   "?",   "?", "?", "?", "?", "?", "?",   // 0x58-0x5F
      "moe", "?",   "?", "?", "?", "?", "?", "?",   // 0x60-0x67
      "?",   "?",   "?", "?", "?", "?", "?", "?",   // 0x68-0x6F
      "bar", "?",   "?", "?", "?", "?", "?", "?",   // 0x70-0x77
  };
  const char *Name = (Opcode <= 0x77) ? Names[Opcode] : "?";
  std::ostringstream OS;
  OS << Name << " ";
  if (Opcode == (uint8_t)QISOpcode::ADD ||
      Opcode == (uint8_t)QISOpcode::SUB ||
      Opcode == (uint8_t)QISOpcode::AND ||
      Opcode == (uint8_t)QISOpcode::OR  ||
      Opcode == (uint8_t)QISOpcode::XOR ||
      Opcode == (uint8_t)QISOpcode::SHL ||
      Opcode == (uint8_t)QISOpcode::SHR) {
    OS << "r" << (int)Rd << ", r" << (int)Rs1 << ", r" << (int)Rs2;
  } else if (Opcode == (uint8_t)QISOpcode::LD ||
             Opcode == (uint8_t)QISOpcode::ST) {
    OS << "r" << (int)Rd << ", [r" << (int)Rs1 << " + " << Imm << "]";
  } else if (Opcode == (uint8_t)QISOpcode::BEQ ||
             Opcode == (uint8_t)QISOpcode::BNE ||
             Opcode == (uint8_t)QISOpcode::JMP) {
    OS << "r" << (int)Rs1 << ", r" << (int)Rs2 << ", " << Imm;
  } else if (Opcode == (uint8_t)QISOpcode::CALL) {
    OS << "0x" << std::hex << Imm << std::dec;
  } else if (Opcode == (uint8_t)QISOpcode::PSI) {
    OS << "r" << (int)Rd << " = (" << (int)Rs1 << ", " << (int)Rs2 << ")";
  } else if (Opcode == (uint8_t)QISOpcode::QWT) {
    OS << "r" << (int)Rd << " = qwt(r" << (int)Rs1 << ", " << Imm << ")";
  } else if (Opcode == (uint8_t)QISOpcode::MOE) {
    OS << "r" << (int)Rd << " = moe(r" << (int)Rs1 << ", " << Imm << ")";
  } else if (Opcode == (uint8_t)QISOpcode::BAR) {
    OS << "barrier " << Imm;
  }
  return OS.str();
}

// ═══════════════════════════════════════════════════════════
// QISWaveJIT
// ═══════════════════════════════════════════════════════════
QISWaveJIT::QISWaveJIT() = default;
QISWaveJIT::~QISWaveJIT() = default;

// ── parseIR — 解析自定义 IL 文本 ──
bool QISWaveJIT::parseIR(QISBytecode &BC, const std::string &IR) {
  std::istringstream ISS(IR);
  std::string Line;
  while (std::getline(ISS, Line)) {
    // 去除前导空格
    size_t Start = Line.find_first_not_of(" \t");
    if (Start == std::string::npos) continue;
    Line = Line.substr(Start);
    // 去除行尾注释
    auto Hash = Line.find('#');
    if (Hash != std::string::npos) Line = Line.substr(0, Hash);
    if (Line.empty()) continue;

    std::istringstream LS(Line);
    std::string Op;
    LS >> Op;

    // 小写
    for (auto &c : Op) c = std::tolower(c);

    QISInst Inst{};
    Inst.Opcode = 0;

    auto parseReg = [](const std::string &S) -> int {
      if (S.empty()) return 0;
      if (S[0] == 'r' || S[0] == 'R') {
        try { return std::stoi(S.substr(1)); } catch (...) { return 0; }
      }
      try { return std::stoi(S); } catch (...) { return 0; }
    };

    if (Op == "add")      { Inst.Opcode = (uint8_t)QISOpcode::ADD; LS >> Inst.Rd; LS.ignore(1); LS >> Inst.Rs1; LS.ignore(1); LS >> Inst.Rs2; }
    else if (Op == "sub") { Inst.Opcode = (uint8_t)QISOpcode::SUB; LS >> Inst.Rd; LS.ignore(1); LS >> Inst.Rs1; LS.ignore(1); LS >> Inst.Rs2; }
    else if (Op == "and") { Inst.Opcode = (uint8_t)QISOpcode::AND; LS >> Inst.Rd; LS.ignore(1); LS >> Inst.Rs1; LS.ignore(1); LS >> Inst.Rs2; }
    else if (Op == "or")  { Inst.Opcode = (uint8_t)QISOpcode::OR;  LS >> Inst.Rd; LS.ignore(1); LS >> Inst.Rs1; LS.ignore(1); LS >> Inst.Rs2; }
    else if (Op == "xor") { Inst.Opcode = (uint8_t)QISOpcode::XOR; LS >> Inst.Rd; LS.ignore(1); LS >> Inst.Rs1; LS.ignore(1); LS >> Inst.Rs2; }
    else if (Op == "shl") { Inst.Opcode = (uint8_t)QISOpcode::SHL; LS >> Inst.Rd; LS.ignore(1); LS >> Inst.Rs1; LS.ignore(1); LS >> Inst.Rs2; }
    else if (Op == "shr") { Inst.Opcode = (uint8_t)QISOpcode::SHR; LS >> Inst.Rd; LS.ignore(1); LS >> Inst.Rs1; LS.ignore(1); LS >> Inst.Rs2; }
    else if (Op == "ld")  { Inst.Opcode = (uint8_t)QISOpcode::LD; LS >> Inst.Rd; LS.ignore(1); LS >> Inst.Rs1; LS.ignore(1); LS >> Inst.Imm; }
    else if (Op == "st")  { Inst.Opcode = (uint8_t)QISOpcode::ST; LS >> Inst.Rd; LS.ignore(1); LS >> Inst.Rs1; LS.ignore(1); LS >> Inst.Imm; }
    else if (Op == "jmp") { Inst.Opcode = (uint8_t)QISOpcode::JMP; LS >> Inst.Imm; }
    else if (Op == "beq") { Inst.Opcode = (uint8_t)QISOpcode::BEQ; LS >> Inst.Rs1; LS.ignore(1); LS >> Inst.Rs2; LS.ignore(1); LS >> Inst.Imm; }
    else if (Op == "bne") { Inst.Opcode = (uint8_t)QISOpcode::BNE; LS >> Inst.Rs1; LS.ignore(1); LS >> Inst.Rs2; LS.ignore(1); LS >> Inst.Imm; }
    else if (Op == "call"){ Inst.Opcode = (uint8_t)QISOpcode::CALL; LS >> std::hex >> Inst.Imm; }
    else if (Op == "ret") { Inst.Opcode = (uint8_t)QISOpcode::RET; }
    else if (Op == "psi") { Inst.Opcode = (uint8_t)QISOpcode::PSI; LS >> Inst.Rd; LS.ignore(1); LS >> Inst.Rs1; LS.ignore(1); LS >> Inst.Rs2; }
    else if (Op == "qwt") { Inst.Opcode = (uint8_t)QISOpcode::QWT; LS >> Inst.Rd; LS.ignore(1); LS >> Inst.Rs1; LS.ignore(1); LS >> Inst.Imm; }
    else if (Op == "moe") { Inst.Opcode = (uint8_t)QISOpcode::MOE; LS >> Inst.Rd; LS.ignore(1); LS >> Inst.Rs1; LS.ignore(1); LS >> Inst.Imm; }
    else if (Op == "bar") { Inst.Opcode = (uint8_t)QISOpcode::BAR; LS >> Inst.Imm; }
    else if (Op == "hlt") { Inst.Opcode = (uint8_t)QISOpcode::HLT; }
    else if (Op == "nop") { Inst.Opcode = (uint8_t)QISOpcode::NOP; }
    else {
      LLVM_DEBUG(dbgs() << "[QISWaveJIT] unknown op: " << Op << "\n");
      continue;
    }

    BC.Insts.push_back(Inst);
  }
  return !BC.Insts.empty();
}

// ── optimize — 编译时优化 ──
bool QISWaveJIT::optimize(QISBytecode &BC) {
  if (!Cfg.EnableOpt) return true;

  // 简单优化 Pass:
  //  1. 死代码消除 (RET 后的指令)
  //  2. NOP 折叠
  //  3. 连续 ADD rX, r0, r0 → NOP

  std::vector<QISInst> Opt;
  bool AfterRet = false;
  for (size_t i = 0; i < BC.Insts.size(); ++i) {
    const auto &I = BC.Insts[i];
    if (AfterRet && I.Opcode != (uint8_t)QISOpcode::HLT) {
      continue;  // 死代码
    }
    if (I.Opcode == (uint8_t)QISOpcode::NOP) {
      continue;  // 折叠 NOP
    }
    if (I.Opcode == (uint8_t)QISOpcode::ADD &&
        I.Rs1 == I.Rs2 && I.Rd == I.Rs1) {
      // add rX, rX, rX → 已经是恒等, 可保留 (避免误删)
    }
    Opt.push_back(I);
    if (I.Opcode == (uint8_t)QISOpcode::RET) AfterRet = true;
  }
  BC.Insts = std::move(Opt);
  return true;
}

// ── encode — 32-bit 定长编码 ──
bool QISWaveJIT::encode(QISJITFunction &F) {
  F.Encoded.clear();
  F.Encoded.reserve(F.Code.size() * 4);
  for (const auto &I : F.Code) {
    uint32_t Raw = I.Raw();
    F.Encoded.push_back((Raw >> 24) & 0xFF);
    F.Encoded.push_back((Raw >> 16) & 0xFF);
    F.Encoded.push_back((Raw >>  8) & 0xFF);
    F.Encoded.push_back(Raw & 0xFF);
  }
  return true;
}

// ── link — 链接到可执行区域 (占位) ──
bool QISWaveJIT::link(QISJITFunction &F) {
  if (!Cfg.AllowExec) {
    // 不真正 mmap, 仅标记
    F.ExecAddr = 0;
    F.Fn = nullptr;
    return true;
  }
  // 真正执行需要 mmap RWX 区域, 这里简化不实现
  // 因为 QIS 指令没有原生 x86 映射, 即使 mmap 也无法直接执行
  // 真正的执行需要 QIS 处理器或仿真器
  return true;
}

// ── compile ──
QISJITFunction *QISWaveJIT::compile(const QISBytecode &BC) {
  auto T0 = std::chrono::steady_clock::now();
  std::lock_guard<std::mutex> Lock(Mutex);

  auto F = std::make_unique<QISJITFunction>();
  F->Name = BC.Name;
  F->Code = BC.Insts;

  if (Cfg.EnableOpt) {
    QISBytecode Mutable = BC;
    optimize(Mutable);
    F->Code = Mutable.Insts;
  }
  encode(*F);
  link(*F);

  auto T1 = std::chrono::steady_clock::now();
  TotalCompileMs += std::chrono::duration<double, std::milli>(T1 - T0).count();

  LLVM_DEBUG(dbgs() << "[QISWaveJIT] compiled " << F->Name
                    << " (" << F->Code.size() << " insts, "
                    << F->Encoded.size() << " bytes)\n");

  QISJITFunction *Raw = F.get();
  Functions[F->Name] = std::move(F);
  return Raw;
}

QISJITFunction *QISWaveJIT::compileFromIR(const std::string &Name,
                                            const std::string &IR) {
  QISBytecode BC;
  BC.Name = Name;
  if (!parseIR(BC, IR)) {
    LLVM_DEBUG(dbgs() << "[QISWaveJIT] failed to parse IR for " << Name << "\n");
    return nullptr;
  }
  return compile(BC);
}

// ── interpret — 解释执行 (仿真) ──
uint64_t QISWaveJIT::interpret(const QISJITFunction &F, uint64_t A0,
                                uint64_t A1, uint64_t A2, uint64_t A3) {
  // 32 个 32-bit 寄存器
  uint64_t R[32] = {0};
  R[1] = A0;  // a0
  R[2] = A1;  // a1
  R[3] = A2;  // a2
  R[4] = A3;  // a3

  // 仿真用 64KB 内存
  std::vector<uint8_t> Mem(Cfg.HeapSize, 0);

  size_t PC = 0;
  size_t NInst = F.Code.size();
  uint64_t RetVal = 0;
  uint32_t CycleLimit = (uint32_t)(NInst * 100 + 1000);  // 防无限循环

  while (PC < NInst && CycleLimit-- > 0) {
    const auto &I = F.Code[PC];
    auto Op = (QISOpcode)I.Opcode;

    switch (Op) {
    case QISOpcode::NOP: break;
    case QISOpcode::HLT: PC = NInst; break;
    case QISOpcode::ADD: R[I.Rd] = R[I.Rs1] + R[I.Rs2]; break;
    case QISOpcode::SUB: R[I.Rd] = R[I.Rs1] - R[I.Rs2]; break;
    case QISOpcode::AND: R[I.Rd] = R[I.Rs1] & R[I.Rs2]; break;
    case QISOpcode::OR:  R[I.Rd] = R[I.Rs1] | R[I.Rs2]; break;
    case QISOpcode::XOR: R[I.Rd] = R[I.Rs1] ^ R[I.Rs2]; break;
    case QISOpcode::SHL: R[I.Rd] = R[I.Rs1] << (R[I.Rs2] & 31); break;
    case QISOpcode::SHR: R[I.Rd] = R[I.Rs1] >> (R[I.Rs2] & 31); break;
    case QISOpcode::LD: {
      uint64_t Addr = (R[I.Rs1] + I.Imm) % Mem.size();
      uint64_t V = 0;
      std::memcpy(&V, &Mem[Addr], sizeof(uint64_t));
      R[I.Rd] = V;
      break;
    }
    case QISOpcode::ST: {
      uint64_t Addr = (R[I.Rs1] + I.Imm) % Mem.size();
      std::memcpy(&Mem[Addr], &R[I.Rd], sizeof(uint64_t));
      break;
    }
    case QISOpcode::JMP: PC = (PC + I.Imm) % NInst; continue;
    case QISOpcode::BEQ: if (R[I.Rs1] == R[I.Rs2]) { PC = (PC + I.Imm) % NInst; continue; } break;
    case QISOpcode::BNE: if (R[I.Rs1] != R[I.Rs2]) { PC = (PC + I.Imm) % NInst; continue; } break;
    case QISOpcode::CALL: {
      // 简化: 查 JIT 缓存
      auto *Target = lookup_uint_by_addr(I.Imm);
      if (Target) {
        uint64_t A = R[1], B = R[2], C = R[3], D = R[4];
        RetVal = interpret(*Target, A, B, C, D);
        R[1] = RetVal;
      }
      break;
    }
    case QISOpcode::RET: RetVal = R[1]; PC = NInst; break;
    case QISOpcode::PSI: {
      // PSI: 复数运算 (实/虚分开)
      // r[rd].real = r[rs1]; r[rd].imag = r[rs2]
      // 简化为: r[rd] = r[rs1] * 10000 + r[rs2]
      R[I.Rd] = (R[I.Rs1] & 0xFFFF) * 10000ULL + (R[I.Rs2] & 0xFFFF);
      break;
    }
    case QISOpcode::QWT: {
      // 量子小波变换 (与 RTL 一致)
      uint32_t x = (uint32_t)R[I.Rs1] & 0xFF;
      uint32_t g = x ^ (x >> 1);
      R[I.Rd] = ((g ^ 0x091A) * 0x45) & 0xFFFF;
      break;
    }
    case QISOpcode::MOE: {
      // MoE 路由 (简化: 按 imm 选择 R[rs1] 的不同位)
      R[I.Rd] = (R[I.Rs1] >> (I.Imm & 31)) & 0xFF;
      break;
    }
    case QISOpcode::BAR:
      // 单 PCU 无操作
      break;
    default: break;
    }
    ++PC;
  }
  return RetVal;
}

// 辅助: 查找符号 (private)
namespace {
struct LookupHelper {
  static QISJITFunction *find_by_addr(QISWaveJIT &J, uint64_t Addr) {
    // 简化: Addr 作为 hash, 在 Functions 中查找
    for (auto &P : J.getFunctions()) {
      // 简易 hash 映射: 函数名首字符 + size
      if ((uint64_t)(P.first[0]) * 256 + (uint64_t)P.second->Code.size() == Addr) {
        return P.second.get();
      }
    }
    return nullptr;
  }
};
} // namespace

QISJITFunction *QISWaveJIT::lookup_uint_by_addr(uint64_t Addr) {
  return LookupHelper::find_by_addr(*this, Addr);
}

// ── call — 调用已编译函数 ──
uint64_t QISWaveJIT::call(const std::string &Name, uint64_t A0, uint64_t A1,
                           uint64_t A2, uint64_t A3) {
  std::lock_guard<std::mutex> Lock(Mutex);
  ++TotalCalls;

  auto It = Functions.find(Name);
  if (It == Functions.end()) {
    LLVM_DEBUG(dbgs() << "[QISWaveJIT] function not found: " << Name << "\n");
    return 0;
  }
  auto &F = *It->second;
  F.NumCalls++;

  auto T0 = std::chrono::steady_clock::now();
  uint64_t Ret = interpret(F, A0, A1, A2, A3);
  auto T1 = std::chrono::steady_clock::now();
  F.LastExecUs =
      std::chrono::duration<double, std::micro>(T1 - T0).count();

  if (Cfg.EnableHotDetection) detectHot(F);

  return Ret;
}

// ── detectHot ──
void QISWaveJIT::detectHot(QISJITFunction &F) {
  if ((uint32_t)F.NumCalls >= Cfg.HotThreshold && !F.IsHot) {
    F.IsHot = true;
    LLVM_DEBUG(dbgs() << "[QISWaveJIT] function is now hot: " << F.Name
                      << " (calls=" << F.NumCalls << ")\n");
  }
}

// ── lookup / invalidate / clearCache ──
QISJITFunction *QISWaveJIT::lookup(const std::string &Name) {
  auto It = Functions.find(Name);
  if (It == Functions.end()) return nullptr;
  return It->second.get();
}

void QISWaveJIT::invalidate(const std::string &Name) {
  Functions.erase(Name);
}

void QISWaveJIT::clearCache() {
  Functions.clear();
}

// ── specializePSI ──
QISJITFunction *QISWaveJIT::doSpecializePSI(QISJITFunction &Base,
                                             const std::vector<uint8_t> &PSITypes) {
  // 生成特化名
  std::string SpecName = Base.Name + "_psi_spec_";
  for (auto T : PSITypes) SpecName += std::to_string(T) + "_";

  // 复制函数
  QISBytecode BC;
  BC.Name = SpecName;
  BC.Insts = Base.Code;

  // 标记: 把 PSI 指令的 imm 字段设为特化 ID
  for (auto &I : BC.Insts) {
    if (I.Opcode == (uint8_t)QISOpcode::PSI) {
      I.Flags = 0xCAFE;
    }
  }

  return compile(BC);
}

QISJITFunction *QISWaveJIT::specializePSI(const std::string &BaseName,
                                            const std::vector<uint8_t> &PSITypes) {
  auto It = Functions.find(BaseName);
  if (It == Functions.end()) return nullptr;
  return doSpecializePSI(*It->second, PSITypes);
}

// ── fuseQWT — 把相邻的 QWT 融合 ──
QISJITFunction *QISWaveJIT::doFuseQWT(QISJITFunction &Base) {
  std::string NewName = Base.Name + "_qwt_fused";
  QISBytecode BC;
  BC.Name = NewName;
  BC.Insts.reserve(Base.Code.size());

  for (size_t i = 0; i < Base.Code.size(); ++i) {
    QISInst I = Base.Code[i];

    // 检测: 两个连续 QWT 作用于同一寄存器 → 融合
    if (I.Opcode == (uint8_t)QISOpcode::QWT && i + 1 < Base.Code.size()) {
      const auto &Next = Base.Code[i + 1];
      if (Next.Opcode == (uint8_t)QISOpcode::QWT && Next.Rs1 == I.Rd) {
        // 融合: 把第二个 QWT 的 imm 与第一个合并
        I.Imm = (I.Imm + Next.Imm) & 0xFFF;
        BC.Insts.push_back(I);
        ++i;  // 跳过下一个
        continue;
      }
    }

    BC.Insts.push_back(I);
  }
  return compile(BC);
}

QISJITFunction *QISWaveJIT::fuseQWT(const std::string &BaseName) {
  auto It = Functions.find(BaseName);
  if (It == Functions.end()) return nullptr;
  return doFuseQWT(*It->second);
}

// ── inlineCallees ──
bool QISWaveJIT::inlineCallees(QISJITFunction &F) {
  if (!Cfg.EnableInline) return true;

  // 简单实现: 展开小函数 (<= 4 指令) 的 CALL
  // 真实实现需要构建调用图
  size_t Before = F.Code.size();
  std::vector<QISInst> Opt;
  for (size_t i = 0; i < F.Code.size(); ++i) {
    const auto &I = F.Code[i];
    if (I.Opcode == (uint8_t)QISOpcode::CALL) {
      // 尝试查找目标函数
      // 简化: 跳过 (需要符号名→函数映射)
    }
    Opt.push_back(I);
  }
  F.Code = std::move(Opt);
  return true;
}

// ── getNumHot ──
size_t QISWaveJIT::getNumHot() const {
  size_t N = 0;
  for (const auto &P : Functions) {
    if (P.second->IsHot) ++N;
  }
  return N;
}

} // namespace llvm
