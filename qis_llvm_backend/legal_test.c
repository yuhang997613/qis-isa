//===- legal_test.c - QISWave 合法化测试 (C 源码 → LLVM IR → QISWave MCInst) -*- C -*-===//
//
// 覆盖: i64 拆解, 复数 PSI 操作, 量子/QOP/WOP/MOP/TOP 调用
//
// 编译: clang -march=rv64ixqiswave -O2 -S -emit-llvm legal_test.c -o legal_test.ll
// 编译: llc -march=rv64ixqiswave legal_test.ll -o legal_test.s
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

#include <stdint.h>

// ═══════════════════════════════════════════════════════════
// QOP 家族 (量子操作) — 期望产生 QWT 指令
// ═══════════════════════════════════════════════════════════
extern uint32_t qis_qwt(uint32_t a, uint32_t b);
extern uint32_t qis_qqt(uint32_t a, uint32_t b);
extern uint32_t qis_qft(uint32_t a, uint32_t b);
extern uint32_t qis_qrd(uint32_t a);

uint32_t test_qwt(uint32_t x) {
    return qis_qwt(x, 0x42);  // 期望: QWT ri, rs, 0x42
}

// ═══════════════════════════════════════════════════════════
// WOP 家族 (复数 PSI 操作) — 期望产生 WCONV/WATT 指令
// ═══════════════════════════════════════════════════════════
extern float16_t qis_wconv(float16_t a, float16_t b);  // h = half (16-bit)
extern float16_t qis_watt(float16_t a, float16_t b);
extern float16_t qis_wpool(float16_t a, uint32_t mode);
extern float16_t qis_wmix(uint32_t gate, float16_t x);

float16_t test_wconv(float16_t a, float16_t b) {
    return qis_wconv(a, b);  // 期望: WCONV
}

float16_t test_watt_chain(float16_t a, float16_t b, float16_t c) {
    // 期望: WATT + WCONV (运算符融合)
    float16_t t = qis_watt(a, b);
    return qis_wconv(t, c);
}

// ═══════════════════════════════════════════════════════════
// MOP 家族 (矩阵操作) — 期望产生 MRT/MMV/MQA 指令
// ═══════════════════════════════════════════════════════════
extern uint32_t qis_mrt(uint32_t a, uint32_t b);
extern uint32_t qis_mqa(uint32_t a, uint32_t b);
extern uint32_t qis_mmv(uint32_t a, uint32_t b);
extern void     qis_mcl(uint32_t a, uint32_t b);
extern uint32_t qis_mconv2d(uint32_t a, uint32_t b);
extern uint32_t qis_mpool2d(uint32_t a, uint32_t mode);
extern uint32_t qis_mnorm2d(uint32_t a, uint32_t mode);
extern void     qis_mcpy(uint32_t a, uint32_t b);

uint32_t test_mmv_chain(uint32_t a, uint32_t b) {
    // 期望: MMV (权重矩阵 * 激活)
    return qis_mmv(a, b);
}

// ═══════════════════════════════════════════════════════════
// TOP 家族 (时间触发)
// ═══════════════════════════════════════════════════════════
extern uint32_t qis_ttc(uint32_t period);
extern uint32_t qis_tmr(void);
extern uint32_t qis_tqc(uint32_t quantum);

uint32_t test_timing(void) {
    uint32_t t0 = qis_tmr();          // 读计时器
    uint32_t p = qis_ttc(100);        // 设置周期 100ns
    uint32_t t1 = qis_tmr();
    return t1 - t0 + p;
}

// ═══════════════════════════════════════════════════════════
// 屏障同步 — 期望产生 BARRIER 指令 (多 PCU 才有)
// ═══════════════════════════════════════════════════════════
extern void qis_barrier(uint32_t cnt);
extern void qis_fence(uint32_t mode);
extern void qis_halt(uint32_t code);

void test_barrier(void) {
    qis_fence(0xF);  // 内存屏障
    qis_barrier(4);  // 4 PCU 同步
}

// ═══════════════════════════════════════════════════════════
// i64 拆解测试 (lowering → i32 + i32)
// ═══════════════════════════════════════════════════════════
uint64_t test_i64_add(uint64_t a, uint64_t b) {
    // 期望: i64 ADD 拆成 4 条指令 (lo/hi ADD + carry)
    return a + b;
}

uint64_t test_i64_sub(uint64_t a, uint64_t b) {
    // 期望: i64 SUB 拆成 NOT + ADD
    return a - b;
}

uint64_t test_i64_and(uint64_t a, uint64_t b) {
    return a & b;  // 期望: 2 条 AND (lo/hi)
}

uint64_t test_i64_xor(uint64_t a, uint64_t b) {
    return a ^ b;  // 期望: 2 条 XOR
}

uint64_t test_i64_shl(uint64_t a, int n) {
    return a << n;  // 期望: 调用 libcall 或 SHL
}

int test_i64_cmp(uint64_t a, uint64_t b) {
    return a < b ? -1 : 0;  // 期望: i64 SETCC 拆解 (hi 比较 + lo)
}

// ═══════════════════════════════════════════════════════════
// WavePacket 跨子系统 (期望产生 QIS_WAVE_PACK 伪指令)
// ═══════════════════════════════════════════════════════════
extern uint32_t qis_wave_pack(uint32_t freq, uint32_t phase,
                              uint32_t amp, uint32_t entropy);

uint32_t test_wave_pack(uint32_t f, uint32_t p, uint32_t a) {
    return qis_wave_pack(f, p, a, 0);  // entropy = 0
}

// ═══════════════════════════════════════════════════════════
// 调用约定测试 (R10..R15 参数寄存器, R10 返回)
// ═══════════════════════════════════════════════════════════
extern uint32_t qis_wconv(uint32_t a, uint32_t b);
extern uint32_t qis_mqa(uint32_t a, uint32_t b);

uint32_t test_calling_convention(uint32_t a, uint32_t b, uint32_t c,
                                   uint32_t d, uint32_t e) {
    // 5 个参数, 走 R10..R14
    uint32_t t1 = qis_mqa(a, b);
    uint32_t t2 = qis_mqa(c, d);
    return t1 + t2 + e;
}

// ═══════════════════════════════════════════════════════════
// 内联汇编 (内嵌 QIS 指令)
// ═══════════════════════════════════════════════════════════
uint32_t test_inline_asm(uint32_t a) {
    uint32_t result;
    __asm__ volatile (
        "qwt  %0, %1, 0x42\n"   // 立即数 QWT
        : "=r"(result)
        : "r"(a)
    );
    return result;
}

// ═══════════════════════════════════════════════════════════
// 入口: 用于测试多函数链接
// ═══════════════════════════════════════════════════════════
int main(void) {
    uint32_t r = test_qwt(0xDEAD);
    r += test_mmv_chain(r, r >> 4);
    r += test_i64_add(r, r);
    return (int)r;
}
