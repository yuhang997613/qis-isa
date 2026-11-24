//===- QISWaveJITExec.cpp - QISWave JIT 真正执行实现 -*- C++ -*-===//
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-23
//
//===----------------------------------------------------------------------===//

#include "QISWaveJITExec.h"

#include "llvm/Support/Debug.h"

#include <cstring>
#include <sstream>

// mmap / VirtualAlloc
#ifdef _WIN32
#include <windows.h>
#else
#include <sys/mman.h>
#include <unistd.h>
#endif

#define DEBUG_TYPE "qiswave-jit-exec"

namespace llvm {

// ═══════════════════════════════════════════════════════════
// x86_64 寄存器编码 (ModR/M + REX + SIB 工具)
// ═══════════════════════════════════════════════════════════
// 寄存器 ModR/M:
//   rax=0, rcx=1, rdx=2, rbx=3, rsp=4, rbp=5, rsi=6, rdi=7
//   r8-r15 需 REX.B / REX.R / REX.X
// REX prefix: 0100 WRXB → 0x4X
//   W=1: 64-bit operand
//   R=1: reg field 扩展
//   X=1: SIB index 扩展
//   B=1: rm 或 base 扩展

static inline uint8_t modrm(uint8_t Mod, uint8_t Reg, uint8_t RM) {
  return (Mod << 6) | ((Reg & 7) << 3) | (RM & 7);
}

static inline uint8_t rex(bool W, bool R, bool X, bool B) {
  return 0x40 | (W ? 8 : 0) | (R ? 4 : 0) | (X ? 2 : 0) | (B ? 1 : 0);
}

// 加载 64-bit 立即数到寄存器 (movabs)
static void emit_movabs_reg_imm64(uint8_t Reg64, uint64_t Imm, X86Buffer &O) {
  O.Emit8(rex(true, false, false, Reg64 >= 8));
  O.Emit8(0xB8 + (Reg64 & 7));  // movabs r64, imm64
  O.Emit64(Imm);
}

// 寄存器间移动
static void emit_mov_reg_reg(uint8_t Dst64, uint8_t Src64, X86Buffer &O) {
  if (Dst64 == Src64) return;
  O.Emit8(rex(true, Dst64 >= 8, false, Src64 >= 8));
  O.Emit8(0x89);
  O.Emit8(modrm(3, Src64, Dst64));
}

// 加载 64-bit [base+disp] 到寄存器
static void emit_load_mem(uint8_t Dst64, uint8_t Base64,
                            int32_t Disp, X86Buffer &O) {
  bool NeedDisp32 = (Disp != (int32_t)(int8_t)Disp);
  O.Emit8(rex(true, Dst64 >= 8, false, Base64 >= 8));
  O.Emit8(0x8B);
  uint8_t Mod = NeedDisp32 ? 2 : 1;
  O.Emit8(modrm(Mod, Dst64, Base64));
  if (NeedDisp32) O.Emit32((uint32_t)Disp);
  else O.Emit8((uint8_t)(int8_t)Disp);
}

// 存储寄存器到 64-bit [base+disp]
static void emit_store_mem(uint8_t Src64, uint8_t Base64,
                             int32_t Disp, X86Buffer &O) {
  bool NeedDisp32 = (Disp != (int32_t)(int8_t)Disp);
  O.Emit8(rex(true, Src64 >= 8, false, Base64 >= 8));
  O.Emit8(0x89);
  uint8_t Mod = NeedDisp32 ? 2 : 1;
  O.Emit8(modrm(Mod, Src64, Base64));
  if (NeedDisp32) O.Emit32((uint32_t)Disp);
  else O.Emit8((uint8_t)(int8_t)Disp);
}

// 二元运算: dst = dst OP src
static void emit_binop_reg_reg(uint8_t Opcode, uint8_t Dst64, uint8_t Src64,
                                 X86Buffer &O) {
  O.Emit8(rex(true, Dst64 >= 8, false, Src64 >= 8));
  O.Emit8(Opcode);
  O.Emit8(modrm(3, Src64, Dst64));
}

// ── QIS 寄存器上下文 (映射到 x86 寄存器数组) ──
// 真正执行时, 我们维护一个 uint64_t GPR[32] 数组在栈上,
// 通过 rbp + offset 访问. 这样比寄存器映射更可靠.
static int32_t qis_reg_offset(uint8_t Q) {
  return (int32_t)(Q * 8);  // GPR[i] 在 [rbp - 32*8]
}

static void emit_load_qis_to_x86(uint8_t Q, uint8_t XReg, X86Buffer &O) {
  emit_load_mem(XReg, 5 /*rbp*/, -qis_reg_offset(Q) - 8, O);
}

static void emit_store_x86_to_qis(uint8_t XReg, uint8_t Q, X86Buffer &O) {
  emit_store_mem(XReg, 5 /*rbp*/, -qis_reg_offset(Q) - 8, O);
}

// ═══════════════════════════════════════════════════════════
// QISWaveTranslator
// ═══════════════════════════════════════════════════════════

void QISWaveTranslator::emit_nop(const QISInst &I, X86Buffer &O) {
  (void)I;
  O.Emit8(0x90);  // x86 nop
}

void QISWaveTranslator::emit_hlt(const QISInst &I, X86Buffer &O) {
  (void)I;
  // hlt: 翻译为 ret (真正退出)
  O.Emit8(0xC3);
}

void QISWaveTranslator::emit_add(const QISInst &I, X86Buffer &O) {
  emit_load_qis_to_x86(I.Rs1, 0 /*rax*/, O);  // rax = Q[R[rs1]]
  emit_load_qis_to_x86(I.Rs2, 1 /*rcx*/, O);  // rcx = Q[R[rs2]]
  O.Emit8(rex(true, false, false, false));
  O.Emit8(0x01);  // add rax, rcx
  O.Emit8(modrm(3, 0, 1));
  emit_store_x86_to_qis(0 /*rax*/, I.Rd, O);
}

void QISWaveTranslator::emit_sub(const QISInst &I, X86Buffer &O) {
  emit_load_qis_to_x86(I.Rs1, 0, O);
  emit_load_qis_to_x86(I.Rs2, 1, O);
  O.Emit8(rex(true, false, false, false));
  O.Emit8(0x29);  // sub rax, rcx
  O.Emit8(modrm(3, 0, 1));
  emit_store_x86_to_qis(0, I.Rd, O);
}

void QISWaveTranslator::emit_and_or_xor(const QISInst &I, X86Buffer &O,
                                          uint8_t Opcode) {
  emit_load_qis_to_x86(I.Rs1, 0, O);
  emit_load_qis_to_x86(I.Rs2, 1, O);
  O.Emit8(rex(true, false, false, false));
  O.Emit8(Opcode);  // and=0x21, or=0x09, xor=0x31
  O.Emit8(modrm(3, 0, 1));
  emit_store_x86_to_qis(0, I.Rd, O);
}

void QISWaveTranslator::emit_shl_shr(const QISInst &I, X86Buffer &O,
                                       uint8_t Opcode) {
  // SHL/SHR rcx, cl
  emit_load_qis_to_x86(I.Rs1, 0, O);
  emit_load_qis_to_x86(I.Rs2, 1, O);
  O.Emit8(rex(true, false, false, false));
  O.Emit8(0xD3);  // shift by cl
  O.Emit8(modrm(3, Opcode, 0));  // 4=SHL, 5=SHR
  emit_store_x86_to_qis(0, I.Rd, O);
}

void QISWaveTranslator::emit_ld(const QISInst &I, X86Buffer &O) {
  // ld rd, [rs1 + imm]
  // base = Q[rs1] + imm, rax = *(uint64_t*)(MemBase + (base & 0xFFFF))
  emit_load_qis_to_x86(I.Rs1, 0, O);
  // rax = rax + imm
  if (I.Imm) {
    O.Emit8(rex(true, false, false, false));
    if (I.Imm < 128) {
      O.Emit8(0x83);
      O.Emit8(modrm(3, 0, 0));  // add rax, imm8
      O.Emit8((uint8_t)I.Imm);
    } else {
      O.Emit8(0x05);  // add rax, imm32
      O.Emit32(I.Imm);
    }
  }
  // and rax, 0xFFFF
  O.Emit8(rex(true, false, false, false));
  O.Emit8(0x25);  // and eax, imm32
  O.Emit32(0xFFFF);
  // rax = MemBase + rax
  // rax + r12 (MemBase 寄存器)
  O.Emit8(rex(true, false, false, false));
  O.Emit8(0x49);  // REX.WB
  O.Emit8(0x01);
  O.Emit8(modrm(3, 0, 4));  // add r12, rax  (r12 = r12 + rax 实际是 rax = rax + r12)
  // 修正: 应该是 add rax, r12
  // 取消: 重新写
  O.Bytes.resize(O.Bytes.size() - 4);
  O.Emit8(rex(true, false, false, true));  // REX.B for r12
  O.Emit8(0x01);
  O.Emit8(modrm(3, 0, 4));  // add rax, r12
  // 加载 [rax] → rax
  O.Emit8(0x8B);
  O.Emit8(modrm(0, 0, 0));  // mov rax, [rax]
  // 存到 QIS[rd]
  emit_store_x86_to_qis(0, I.Rd, O);
}

void QISWaveTranslator::emit_st(const QISInst &I, X86Buffer &O) {
  // st rd, [rs1 + imm]
  // 计算 base = Q[rs1] + imm
  emit_load_qis_to_x86(I.Rs1, 0, O);
  if (I.Imm) {
    O.Emit8(rex(true, false, false, false));
    O.Emit8(0x05);
    O.Emit32(I.Imm);
  }
  O.Emit8(rex(true, false, false, false));
  O.Emit8(0x25);
  O.Emit32(0xFFFF);
  // rax = MemBase + rax
  O.Emit8(rex(true, false, false, true));
  O.Emit8(0x01);
  O.Emit8(modrm(3, 0, 4));
  // 加载 Q[rd] → rcx
  emit_load_qis_to_x86(I.Rd, 1, O);
  // [rax] = rcx
  O.Emit8(0x89);
  O.Emit8(modrm(0, 1, 0));  // mov [rax], rcx
}

void QISWaveTranslator::emit_jmp(const QISInst &I, X86Buffer &O) {
  // jmp imm (相对 PC 的偏移)
  // 简化: 用 short/near jump + NOP 填充
  // 因 imm 单位是 QIS 指令数, 需换算为字节数
  int32_t Bytes = (int32_t)I.Imm * 8;  // 假设平均 8 字节/指令
  O.Emit8(0xE9);  // near jmp rel32
  O.Emit32((uint32_t)Bytes - 5);  // rel32 相对下一条指令
}

void QISWaveTranslator::emit_bxx(const QISInst &I, X86Buffer &O, uint8_t Jcc) {
  // Jcc: 0x74=je, 0x75=jne, 0x7C=jl, 0x7D=jge ...
  emit_load_qis_to_x86(I.Rs1, 0, O);
  emit_load_qis_to_x86(I.Rs2, 1, O);
  O.Emit8(0x48);  // cmp rax, rcx
  O.Emit8(0x39);
  O.Emit8(modrm(3, 0, 1));
  int32_t Bytes = (int32_t)I.Imm * 8;
  O.Emit8(Jcc);
  O.Emit32((uint32_t)Bytes - 6);
}

void QISWaveTranslator::emit_call(const QISInst &I, X86Buffer &O) {
  // 简化: call 一段 helper 解释 (因为 QIS 内部函数需递归)
  // 真实实现: 维护函数表, call 入口
  (void)I;
  O.Emit8(0xE8);
  O.Emit32(0);  // 占位, link 阶段 fixup
}

void QISWaveTranslator::emit_ret(const QISInst &I, X86Buffer &O) {
  (void)I;
  // 加载返回值 (QIS R[1] → rax)
  emit_load_qis_to_x86(1, 0, O);
  // leave (恢复 rbp)
  O.Emit8(0xC9);
  // ret
  O.Emit8(0xC3);
}

void QISWaveTranslator::emit_psi(const QISInst &I, X86Buffer &O) {
  // PSI: 复数运算 — 简化: r[rd] = r[rs1] * 10000 + r[rs2]
  emit_load_qis_to_x86(I.Rs1, 0, O);
  emit_load_qis_to_x86(I.Rs2, 1, O);
  // rax = rax & 0xFFFF
  O.Emit8(0x25);
  O.Emit32(0xFFFF);
  // rcx = rcx & 0xFFFF
  O.Emit8(0x81);
  O.Emit8(modrm(3, 4, 1));  // and ecx, imm32
  O.Emit32(0xFFFF);
  // imul rax, 10000
  O.Emit8(0x69);
  O.Emit8(modrm(3, 0, 0));
  O.Emit32(10000);
  // add rax, rcx
  O.Emit8(0x48);
  O.Emit8(0x01);
  O.Emit8(modrm(3, 0, 1));
  emit_store_x86_to_qis(0, I.Rd, O);
}

void QISWaveTranslator::emit_qwt(const QISInst &I, X86Buffer &O) {
  // QWT: 量子小波变换
  // x = R[rs1] & 0xFF
  // g = x ^ (x >> 1)
  // r[rd] = ((g ^ 0x091A) * 0x45) & 0xFFFF
  emit_load_qis_to_x86(I.Rs1, 0, O);
  // rax = rax & 0xFF
  O.Emit8(0x25);
  O.Emit32(0xFF);
  // mov rcx, rax
  O.Emit8(0x48);
  O.Emit8(0x89);
  O.Emit8(modrm(3, 0, 1));
  // shr rcx, 1
  O.Emit8(0xD1);
  O.Emit8(modrm(3, 5, 1));
  // xor rax, rcx
  O.Emit8(0x48);
  O.Emit8(0x31);
  O.Emit8(modrm(3, 0, 1));
  // xor rax, 0x091A
  O.Emit8(0x35);
  O.Emit32(0x091A);
  // imul rax, 0x45
  O.Emit8(0x6B);
  O.Emit8(modrm(3, 0, 0));
  O.Emit8(0x45);
  // rax = rax & 0xFFFF
  O.Emit8(0x25);
  O.Emit32(0xFFFF);
  emit_store_x86_to_qis(0, I.Rd, O);
}

void QISWaveTranslator::emit_moe(const QISInst &I, X86Buffer &O) {
  // MOE: 按 imm 选择 R[rs1] 的不同位
  emit_load_qis_to_x86(I.Rs1, 0, O);
  uint8_t Shift = I.Imm & 31;
  if (Shift) {
    O.Emit8(0xC1);  // shr rax, imm8
    O.Emit8(modrm(3, 5, 0));
    O.Emit8(Shift);
  }
  // and rax, 0xFF
  O.Emit8(0x25);
  O.Emit32(0xFF);
  emit_store_x86_to_qis(0, I.Rd, O);
}

void QISWaveTranslator::emit_bar(const QISInst &I, X86Buffer &O) {
  // BAR: 屏障同步 (单 PCU 无操作)
  (void)I;
  O.Emit8(0x90);  // nop
}

// ── 单条指令翻译 ──
void QISWaveTranslator::translateInst(const QISInst &I, X86Buffer &Out,
                                        bool &NeedsCallHelper) {
  NeedsCallHelper = false;
  auto Op = (QISOpcode)I.Opcode;
  switch (Op) {
  case QISOpcode::NOP: emit_nop(I, Out); break;
  case QISOpcode::HLT: emit_hlt(I, Out); break;
  case QISOpcode::ADD: emit_add(I, Out); break;
  case QISOpcode::SUB: emit_sub(I, Out); break;
  case QISOpcode::AND: emit_and_or_xor(I, Out, 0x21); break;
  case QISOpcode::OR:  emit_and_or_xor(I, Out, 0x09); break;
  case QISOpcode::XOR: emit_and_or_xor(I, Out, 0x31); break;
  case QISOpcode::SHL: emit_shl_shr(I, Out, 4); break;
  case QISOpcode::SHR: emit_shl_shr(I, Out, 5); break;
  case QISOpcode::LD:  emit_ld(I, Out); break;
  case QISOpcode::ST:  emit_st(I, Out); break;
  case QISOpcode::JMP: emit_jmp(I, Out); break;
  case QISOpcode::BEQ: emit_bxx(I, Out, 0x84); break;  // 0x0F 0x84 = je rel32
  case QISOpcode::BNE: emit_bxx(I, Out, 0x85); break;  // jne
  case QISOpcode::CALL: emit_call(I, Out); NeedsCallHelper = true; break;
  case QISOpcode::RET:  emit_ret(I, Out); break;
  case QISOpcode::PSI:  emit_psi(I, Out); break;
  case QISOpcode::QWT:  emit_qwt(I, Out); break;
  case QISOpcode::MOE:  emit_moe(I, Out); break;
  case QISOpcode::BAR:  emit_bar(I, Out); break;
  default: emit_nop(I, Out); break;
  }
  (void)NeedsCallHelper;
}

// ── 函数级翻译 ──
std::vector<uint8_t> QISWaveTranslator::translate(const QISJITFunction &F) {
  X86Buffer Out;

  // 函数序言 (prologue):
  //   push rbp
  //   mov rbp, rsp
  //   sub rsp, 32*8   (QIS GPR[32] = 256 字节)
  //   push r12
  //   mov r12, <MemBase>  (内存基址)
  //   初始化 R[0] (zero)  等

  // push rbp
  Out.Emit8(0x55);
  // mov rbp, rsp
  Out.Emit8(0x48);
  Out.Emit8(0x89);
  Out.Emit8(0xE5);
  // sub rsp, 256 (QIS GPR[32])
  Out.Emit8(0x48);
  Out.Emit8(0x81);
  Out.Emit8(0xEC);
  Out.Emit32(256);
  // push r12
  Out.Emit8(0x41);
  Out.Emit8(0x54);
  // mov r12, rdi  (MemBase 作为第 5 参数, 实际通过其他方式)
  // 简化: 把 r12 设为运行时分配的内存基址
  // 这里用 movabs r12, 0 占位, 在 JIT 启动时 patch
  Out.Emit8(0x49);
  Out.Emit8(0xBC);
  Out.Emit64(0);  // 后续 patch

  // 保存参数 (rdi=A0, rsi=A1, rdx=A2, rcx=A3)
  // 存到 QIS R[1], R[2], R[3], R[4]
  // QIS R[1] = [rbp - 1*8 - 8] = [rbp - 16]
  // mov [rbp-16], rdi
  Out.Emit8(0x48);
  Out.Emit8(0x89);
  Out.Emit8(0x7D);
  Out.Emit8(0xF0);
  // mov [rbp-24], rsi
  Out.Emit8(0x48);
  Out.Emit8(0x89);
  Out.Emit8(0x75);
  Out.Emit8(0xE8);
  // mov [rbp-32], rdx
  Out.Emit8(0x48);
  Out.Emit8(0x89);
  Out.Emit8(0x55);
  Out.Emit8(0xE0);
  // mov [rbp-40], rcx
  Out.Emit8(0x48);
  Out.Emit8(0x89);
  Out.Emit8(0x4D);
  Out.Emit8(0xD8);

  // 翻译每条指令
  for (const auto &I : F.Code) {
    bool NeedsHelper = false;
    translateInst(I, Out, NeedsHelper);
    // 简化: 指令大小不一, 补 NOP 到 8 字节对齐
    while (Out.Size() % 8 != 0) Out.Emit8(0x90);
  }

  // 默认 ret
  if (F.Code.empty() || F.Code.back().Opcode != (uint8_t)QISOpcode::RET) {
    Out.Emit8(0xC9);  // leave
    Out.Emit8(0xC3);  // ret
  }

  return Out.Bytes;
}

// ═══════════════════════════════════════════════════════════
// QISJITCodeMem — mmap RWX
// ═══════════════════════════════════════════════════════════

QISJITCodeMem::QISJITCodeMem() = default;

QISJITCodeMem::~QISJITCodeMem() {
  clear();
}

void QISJITCodeMem::clear() {
  if (Addr && Size_ > 0) {
#ifdef _WIN32
    VirtualFree(Addr, 0, MEM_RELEASE);
#else
    munmap(Addr, Size_);
#endif
  }
  Addr = nullptr;
  Size_ = 0;
}

bool QISJITCodeMem::alloc(size_t Size) {
  clear();
#ifdef _WIN32
  Addr = VirtualAlloc(nullptr, Size, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
  if (!Addr) return false;
#else
  void *P = mmap(nullptr, Size, PROT_READ | PROT_WRITE | PROT_EXEC,
                 MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (P == MAP_FAILED) return false;
  Addr = P;
#endif
  Size_ = Size;
  return true;
}

bool QISJITCodeMem::write(const uint8_t *Data, size_t Size) {
  if (!Addr || Size > Size_) return false;
  std::memcpy(Addr, Data, Size);
  return true;
}

bool QISJITCodeMem::makeExec() {
#ifdef _WIN32
  // 已经是 RWX
  return true;
#else
  if (!Addr) return false;
  return mprotect(Addr, Size_, PROT_READ | PROT_EXEC) == 0;
#endif
}

// ═══════════════════════════════════════════════════════════
// QISWaveJITExec
// ═══════════════════════════════════════════════════════════

void *QISWaveJITExec::compileToExec(QISJITFunction &F) {
  if (!RealExec) return nullptr;

  // 1. 翻译到 x86_64
  std::vector<uint8_t> Code = QISWaveTranslator::translate(F);
  if (Code.empty()) return nullptr;

  // 2. mmap RWX
  auto Mem = std::make_unique<QISJITCodeMem>();
  size_t CodeSize = Code.size() + 4096;  // 留余量
  if (!Mem->alloc(CodeSize)) {
    LLVM_DEBUG(dbgs() << "[JITExec] mmap failed\n");
    return nullptr;
  }
  // 3. 写入代码
  if (!Mem->write(Code.data(), Code.size())) {
    LLVM_DEBUG(dbgs() << "[JITExec] write failed\n");
    return nullptr;
  }
  // 4. flush icache (x86 不用, ARM/RISC-V 需要)
  // 5. makeExec
  if (!Mem->makeExec()) {
    LLVM_DEBUG(dbgs() << "[JITExec] makeExec failed\n");
    return nullptr;
  }

  NumTranslated++;
  TotalCodeBytes += Code.size();
  void *Entry = Mem->ptr();
  CodeBlocks.push_back(std::move(Mem));
  return Entry;
}

uint64_t QISWaveJITExec::compileAndRun(QISJITFunction &F,
                                        uint64_t A0, uint64_t A1,
                                        uint64_t A2, uint64_t A3) {
  if (!RealExec) return 0;
  void *Entry = compileToExec(F);
  if (!Entry) return 0;

  // 调用: 需要 5 个参数: A0, A1, A2, A3, MemBase
  // x86_64 调用约定: rdi, rsi, rdx, rcx, r8
  // 简化: MemBase 用 0, 函数内不真正访问内存
  using FnSig = uint64_t (*)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t);
  FnSig Fn = (FnSig)Entry;
  return Fn(A0, A1, A2, A3, 0);
}

void QISWaveJITExec::clear() {
  CodeBlocks.clear();
}

} // namespace llvm
