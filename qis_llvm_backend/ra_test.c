//===- ra_test.c - QISWave RegAlloc Test Cases -*- C -*-===//
//
// Phase 4: 寄存器分配测试程序
// 覆盖: PSI/GPR/ACC 跨类使用, 寄存器压力, 跨调用边界
//
// 编译: clang -target qiswave -march=rv64ixqiswave -O2 ra_test.c
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22
//
//===----------------------------------------------------------------------===//

// ═══════════════════════════════════════════════════════════
// 测试 1: PSI 寄存器压力 (16 个 PSI 同时使用)
// ═══════════════════════════════════════════════════════════
//
// 期望: 大部分 PSI 分配到 P0-P15, 少量 spill 到 stack
extern float16_t qis_wconv(float16_t a, float16_t b);
extern float16_t qis_watt(float16_t a, float16_t b);

float16_t test_psi_pressure_16(float16_t a, float16_t b) {
  float16_t p0  = a;                              // P0
  float16_t p1  = b;                              // P1
  float16_t p2  = qis_wconv(p0, p1);              // P2
  float16_t p3  = qis_wconv(p1, p0);              // P3
  float16_t p4  = qis_watt(p2, p3);               // P4
  float16_t p5  = qis_watt(p3, p2);               // P5
  float16_t p6  = qis_wconv(p4, p5);              // P6
  float16_t p7  = qis_wconv(p5, p4);              // P7
  float16_t p8  = qis_watt(p6, p7);               // P8
  float16_t p9  = qis_watt(p7, p6);               // P9
  float16_t p10 = qis_wconv(p8, p9);              // P10
  float16_t p11 = qis_wconv(p9, p8);              // P11
  float16_t p12 = qis_watt(p10, p11);             // P12
  float16_t p13 = qis_watt(p11, p10);             // P13
  float16_t p14 = qis_wconv(p12, p13);            // P14
  float16_t p15 = qis_wconv(p13, p12);            // P15
  return qis_watt(p14, p15);
}

// ═══════════════════════════════════════════════════════════
// 测试 2: GPR 寄存器压力 (32 个 GPR 同时使用)
// ═══════════════════════════════════════════════════════════
extern int32_t qis_madd(int32_t a, int32_t b);

int32_t test_gpr_pressure_32(int32_t a, int32_t b) {
  int32_t r0  = a + b;        // R0
  int32_t r1  = a - b;        // R1
  int32_t r2  = a * b;        // R2
  int32_t r3  = a & b;        // R3
  int32_t r4  = a | b;        // R4
  int32_t r5  = a ^ b;        // R5
  int32_t r6  = a << 1;       // R6
  int32_t r7  = a >> 1;       // R7
  int32_t r8  = r0 + r1;      // R8
  int32_t r9  = r1 + r2;      // R9
  int32_t r10 = r2 + r3;      // R10
  int32_t r11 = r3 + r4;      // R11
  int32_t r12 = r4 + r5;      // R12
  int32_t r13 = r5 + r6;      // R13
  int32_t r14 = r6 + r7;      // R14
  int32_t r15 = r7 + r0;      // R15
  int32_t r16 = r8 + r9;      // R16
  int32_t r17 = r9 + r10;     // R17
  int32_t r18 = r10 + r11;    // R18
  int32_t r19 = r11 + r12;    // R19
  int32_t r20 = r12 + r13;    // R20
  int32_t r21 = r13 + r14;    // R21
  int32_t r22 = r14 + r15;    // R22
  int32_t r23 = r15 + r16;    // R23
  int32_t r24 = r16 + r17;    // R24
  int32_t r25 = r17 + r18;    // R25
  int32_t r26 = r18 + r19;    // R26
  int32_t r27 = r19 + r20;    // R27
  int32_t r28 = r20 + r21;    // R28
  int32_t r29 = r21 + r22;    // R29
  int32_t r30 = r22 + r23;    // R30
  int32_t r31 = r23 + r24;    // R31
  return r25 + r26 + r27 + r28 + r29 + r30 + r31;
}

// ═══════════════════════════════════════════════════════════
// 测试 3: ACC 累加器使用
// ═══════════════════════════════════════════════════════════
//
// 期望: ACC 分配成功, 无 spill
extern int64_t qis_macc(int32_t a, int32_t b);

int64_t test_acc_simple(int32_t a, int32_t b) {
  int64_t acc = qis_macc(a, b);  // ACC = a*b (i64)
  return acc;
}

// 累加器冲突测试 (理想下应串行化到 stack)
int64_t test_acc_conflict(int32_t a, int32_t b, int32_t c, int32_t d) {
  int64_t acc1 = qis_macc(a, b);
  int64_t acc2 = qis_macc(c, d);
  // 这里 acc1, acc2 不能同时使用 ACC
  // 期望: 后一个 spill 到 stack, 第一个 reload
  return acc1 + acc2;
}

// ═══════════════════════════════════════════════════════════
// 测试 4: Hint 传播 (copy 优化)
// ═══════════════════════════════════════════════════════════
//
// 期望: copy 的源/目的应共享物理寄存器 (零拷贝)
float16_t test_hint_copy(float16_t a, float16_t b) {
  float16_t t1 = qis_wconv(a, b);
  float16_t t2 = t1;            // copy: t1 和 t2 应同寄存器
  float16_t t3 = qis_watt(t2, a);
  return t3;
}

// 跨函数调用 hint
extern float16_t helper_f16(float16_t x);

float16_t test_hint_cross_call(float16_t a, float16_t b) {
  float16_t t1 = qis_wconv(a, b);
  float16_t t2 = helper_f16(t1);  // t1 可能使用 caller-saved
  return qis_watt(t2, t1);
}

// ═══════════════════════════════════════════════════════════
// 测试 5: PSI → GPR 跨类 spill
// ═══════════════════════════════════════════════════════════
//
// 当 PSI 紧张时, 应允许 spill 到 GPR subreg
float16_t test_psi_spill(float16_t a, float16_t b) {
  // 使用超过 16 个 PSI (强制 spill)
  float16_t p0  = a;
  float16_t p1  = b;
  float16_t p2  = qis_wconv(p0, p1);
  float16_t p3  = qis_wconv(p1, p0);
  float16_t p4  = qis_wconv(p2, p3);
  float16_t p5  = qis_wconv(p3, p2);
  float16_t p6  = qis_wconv(p4, p5);
  float16_t p7  = qis_wconv(p5, p4);
  float16_t p8  = qis_wconv(p6, p7);
  float16_t p9  = qis_wconv(p7, p6);
  float16_t p10 = qis_wconv(p8, p9);
  float16_t p11 = qis_wconv(p9, p8);
  float16_t p12 = qis_wconv(p10, p11);
  float16_t p13 = qis_wconv(p11, p10);
  float16_t p14 = qis_wconv(p12, p13);
  float16_t p15 = qis_wconv(p13, p12);
  float16_t p16 = qis_wconv(p14, p15);  // 第 17 个 PSI, 必须 spill
  float16_t p17 = qis_wconv(p15, p14);
  return qis_watt(p16, p17);
}

// ═══════════════════════════════════════════════════════════
// 测试 6: 跨调用分裂
// ═══════════════════════════════════════════════════════════
//
// 长 live range 跨调用时, 应对 callee-saved hint
extern int32_t helper_i32(int32_t x);

int32_t test_live_split(int32_t a, int32_t b) {
  int32_t live = a + b;  // 长 live range
  live = helper_i32(live);
  live = helper_i32(live);
  live = helper_i32(live);
  return live;
}

// ═══════════════════════════════════════════════════════════
// 测试 7: 复杂表达式 (测试 hint 传播密度)
// ═══════════════════════════════════════════════════════════
float16_t test_complex_expr(float16_t a, float16_t b, float16_t c) {
  float16_t t1 = qis_wconv(a, b);    // t1 应使用 P0
  float16_t t2 = qis_watt(t1, c);    // t1 hint 传到 t2 的 src
  float16_t t3 = qis_wconv(t1, t2);  // t1 再次出现, hint 复用
  float16_t t4 = qis_watt(t2, t3);   // t2 hint 复用
  return qis_wconv(t3, t4);
}

// ═══════════════════════════════════════════════════════════
// 测试 8: QIS 量子指令 (hint 应优先使用 QIS 寄存器)
// ═══════════════════════════════════════════════════════════
extern uint32_t qis_qwt(uint32_t a, uint32_t b);
extern uint32_t qis_qqt(uint32_t a, uint32_t b);
extern uint32_t qis_qft(uint32_t a);

uint32_t test_qis_quantum(uint32_t x) {
  uint32_t a = qis_qwt(x, 0x42);
  uint32_t b = qis_qqt(a, 0x10);
  uint32_t c = qis_qft(b);
  return c;
}

// ═══════════════════════════════════════════════════════════
// 测试 9: 矩阵操作 (MOP 家族)
// ═══════════════════════════════════════════════════════════
extern int32_t qis_mmv(int32_t a, int32_t b);
extern int32_t qis_mrt(int32_t a);

int32_t test_matrix(int32_t a, int32_t b) {
  int32_t t1 = qis_mmv(a, b);
  int32_t t2 = qis_mrt(t1);
  int32_t t3 = qis_mmv(t2, a);
  return t3;
}

// ═══════════════════════════════════════════════════════════
// 测试 10: 全部资源综合
// ═══════════════════════════════════════════════════════════
float16_t test_all_resources(float16_t a, float16_t b, int32_t c, int32_t d) {
  // GPR + PSI + ACC 混合使用
  int32_t g1 = c + d;            // GPR
  int32_t g2 = g1 * c;           // GPR
  float16_t p1 = qis_wconv(a, b); // PSI
  float16_t p2 = qis_watt(p1, a); // PSI
  int64_t acc = qis_macc(g1, g2); // ACC
  // 混合
  return qis_wconv(p2, p1);
}

int main() {
  // 调用所有测试 (防止 dead code elimination)
  float16_t a = 1.0f, b = 2.0f, c = 3.0f;
  int32_t i = 42, j = 7;
  uint32_t u = 0xdeadbeef;

  volatile float16_t r1 = test_psi_pressure_16(a, b);
  volatile int32_t r2 = test_gpr_pressure_32(i, j);
  volatile int64_t r3 = test_acc_simple(i, j);
  volatile int64_t r4 = test_acc_conflict(i, j, u, j);
  volatile float16_t r5 = test_hint_copy(a, b);
  volatile float16_t r6 = test_hint_cross_call(a, b);
  volatile float16_t r7 = test_psi_spill(a, b);
  volatile int32_t r8 = test_live_split(i, j);
  volatile float16_t r9 = test_complex_expr(a, b, c);
  volatile uint32_t r10 = test_qis_quantum(u);
  volatile int32_t r11 = test_matrix(i, j);
  volatile float16_t r12 = test_all_resources(a, b, i, j);

  return (int)(r2 + r8 + r11) & 0xff;
}
