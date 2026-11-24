//===- QISWaveJITExec.h - QISWave JIT 真正执行 (mmap + QIS→x86) -*- C++ -*-===//
//
// 实现:
//   1. 跨架构翻译: QIS 指令 → x86_64 指令序列
//   2. mmap RWX 内存 + 写入翻译结果
//   3. 真实函数调用 (通过 JIT 入口 stub)
//
// 翻译策略:
//   - GPR (r0-r31) 映射到 x86 通用寄存器 (rax, rbx, rcx, rdx, r8-r15)
//   - PSI (16×16-bit) 映射到 x86 XMM 寄存器 (低/高 16-bit)
//   - ACC (1×64-bit) 映射到 x86 rax
//   - 内存访问: 64KB 数组基址 → x86 寄存器
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-23
//
//===----------------------------------------------------------------------===//

#ifndef QISWAVE_JIT_EXEC_H
#define QISWAVE_JIT_EXEC_H

#include "QISWaveJIT.h"

#include <cstdint>
#include <string>
#include <vector>

namespace llvm {

// ── x86_64 编码辅助 ──
struct X86Buffer {
  std::vector<uint8_t> Bytes;
  void Emit8(uint8_t B) { Bytes.push_back(B); }
  void Emit16(uint16_t W) {
    Bytes.push_back(W & 0xFF);
    Bytes.push_back((W >> 8) & 0xFF);
  }
  void Emit32(uint32_t D) {
    Bytes.push_back(D & 0xFF);
    Bytes.push_back((D >> 8) & 0xFF);
    Bytes.push_back((D >> 16) & 0xFF);
    Bytes.push_back((D >> 24) & 0xFF);
  }
  void Emit64(uint64_t Q) {
    for (int i = 0; i < 8; ++i) Emit8((Q >> (8*i)) & 0xFF);
  }
  size_t Size() const { return Bytes.size(); }
};

// ── QIS → x86 翻译器 ──
class QISWaveTranslator {
public:
  /// 翻译 QIS 函数到 x86_64 机器码, 返回字节流
  static std::vector<uint8_t> translate(const QISJITFunction &F);

  /// 翻译单条 QIS 指令
  static void translateInst(const QISInst &I, X86Buffer &Out,
                             bool &NeedsCallHelper);

  // ── 指令发射器 (按 opcode) ──
  static void emit_add(const QISInst &I, X86Buffer &O);
  static void emit_sub(const QISInst &I, X86Buffer &O);
  static void emit_and_or_xor(const QISInst &I, X86Buffer &O, uint8_t Opcode);
  static void emit_shl_shr(const QISInst &I, X86Buffer &O, uint8_t Opcode);
  static void emit_ld(const QISInst &I, X86Buffer &O);
  static void emit_st(const QISInst &I, X86Buffer &O);
  static void emit_jmp(const QISInst &I, X86Buffer &O);
  static void emit_bxx(const QISInst &I, X86Buffer &O, uint8_t Jcc);
  static void emit_call(const QISInst &I, X86Buffer &O);
  static void emit_ret(const QISInst &I, X86Buffer &O);
  static void emit_psi(const QISInst &I, X86Buffer &O);
  static void emit_qwt(const QISInst &I, X86Buffer &O);
  static void emit_moe(const QISInst &I, X86Buffer &O);
  static void emit_bar(const QISInst &I, X86Buffer &O);
  static void emit_nop(const QISInst &I, X86Buffer &O);
  static void emit_hlt(const QISInst &I, X86Buffer &O);

  // ── 寄存器映射 ──
  /// QIS r0-r15 → x86 GPR (按 QIS 调用约定)
  static uint8_t qisRegToX86(uint8_t Q) {
    // r0 → rax, r1 → rcx (QIS a0), r2 → rdx (QIS a1), r3 → rsi, r4 → rdi
    // r5-r15 → r8-r15 + rbx
    static const uint8_t Map[16] = {
      /*r0*/  0,  // rax
      /*r1*/  1,  // rcx
      /*r2*/  2,  // rdx
      /*r3*/  6,  // rsi
      /*r4*/  7,  // rdi
      /*r5*/  3,  // rbx
      /*r6*/  8,  // r8
      /*r7*/  9,  // r9
      /*r8*/  10, // r10
      /*r9*/  11, // r11
      /*r10*/ 12, // r12
      /*r11*/ 13, // r13
      /*r12*/ 14, // r14
      /*r13*/ 15, // r15
      /*r14*/ 5,  // rbp (sp)
      /*r15*/ 4,  // rsp
    };
    return Q < 16 ? Map[Q] : 0;
  }
};

// ── mmap 内存块 ──
class QISJITCodeMem {
public:
  QISJITCodeMem();
  ~QISJITCodeMem();
  bool alloc(size_t Size);
  bool write(const uint8_t *Data, size_t Size);
  bool makeExec();
  void *ptr() const { return Addr; }
  size_t size() const { return Size_; }
  bool valid() const { return Addr != nullptr; }
private:
  void *Addr = nullptr;
  size_t Size_ = 0;
};

// ── 真正执行入口 ──
class QISWaveJITExec {
public:
  /// 编译并真正执行
  uint64_t compileAndRun(QISJITFunction &F,
                          uint64_t A0, uint64_t A1, uint64_t A2, uint64_t A3);

  /// 编译到可执行内存, 返回入口地址
  void *compileToExec(QISJITFunction &F);

  /// 释放所有 mmap 内存
  void clear();

  /// 访问器
  bool isRealExec() const { return RealExec; }
  void setRealExec(bool B) { RealExec = B; }
  size_t getNumTranslated() const { return NumTranslated; }
  size_t getCodeBytes() const { return TotalCodeBytes; }

private:
  std::vector<std::unique_ptr<QISJITCodeMem>> CodeBlocks;
  bool RealExec = true;
  size_t NumTranslated = 0;
  size_t TotalCodeBytes = 0;
};

} // namespace llvm

#endif // QISWAVE_JIT_EXEC_H
