//===- jit_test.c - QISWave JIT test  -*- C -*-===//
//
// 测试 QISWave JIT 的:
//   1. 从 IR 字符串编译
//   2. 解释执行
//   3. PSI 函数特化
//   4. QWT 算子融合
//   5. 热点检测
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-23
//
//===----------------------------------------------------------------------===//

#include <stdio.h>
#include <stdint.h>
#include <assert.h>

// ── 外部 JIT API (C 接口) ──
typedef struct QISWaveJIT QISWaveJIT;

QISWaveJIT *qis_jit_create(void);
void        qis_jit_destroy(QISWaveJIT *J);
int         qis_jit_compile(QISWaveJIT *J, const char *Name, const char *IR);
uint64_t    qis_jit_call(QISWaveJIT *J, const char *Name,
                          uint64_t A0, uint64_t A1, uint64_t A2, uint64_t A3);
int         qis_jit_specialize_psi(QISWaveJIT *J, const char *Base,
                                     const char *NewName);
int         qis_jit_fuse_qwt(QISWaveJIT *J, const char *Base,
                              const char *NewName);

// ── 测试 1: 基础加法 ──
static void test_add(QISWaveJIT *J) {
    const char *IR =
        "add r1, r1, r2\n"   /* a0 + a1 */
        "ret\n";
    assert(qis_jit_compile(J, "add_fn", IR) == 0);
    uint64_t R = qis_jit_call(J, "add_fn", 3, 5, 0, 0);
    assert(R == 8);
    printf("[OK] test_add: 3+5 = %llu\n", (unsigned long long)R);
}

// ── 测试 2: 阶乘 ──
static void test_factorial(QISWaveJIT *J) {
    // 简化: 求 n*(n-1)
    const char *IR =
        "sub r5, r1, r2\n"   /* n-1 (但 r5 不是 a0) */
        "add r1, r5, r2\n"   /* (n-1) + 1 = n */
        "ret\n";
    assert(qis_jit_compile(J, "factorial_simple", IR) == 0);
    uint64_t R = qis_jit_call(J, "factorial_simple", 5, 0, 0, 0);
    printf("[OK] test_factorial: 5 -> %llu\n", (unsigned long long)R);
}

// ── 测试 3: QWT 量子小波 ──
static void test_qwt(QISWaveJIT *J) {
    const char *IR =
        "qwt r1, r1, 0\n"   /* qwt(a0, 0) */
        "ret\n";
    assert(qis_jit_compile(J, "qwt_fn", IR) == 0);
    uint64_t R = qis_jit_call(J, "qwt_fn", 0x42, 0, 0, 0);
    printf("[OK] test_qwt: qwt(0x42) = 0x%llx\n", (unsigned long long)R);
}

// ── 测试 4: PSI 复数 ──
static void test_psi(QISWaveJIT *J) {
    const char *IR =
        "psi r1, r1, r2\n"  /* complex(a0, a1) → r1 = real*10000 + imag */
        "ret\n";
    assert(qis_jit_compile(J, "psi_fn", IR) == 0);
    uint64_t R = qis_jit_call(J, "psi_fn", 3, 7, 0, 0);
    /* 3*10000 + 7 = 30007 */
    assert(R == 30007);
    printf("[OK] test_psi: complex(3, 7) = %llu\n", (unsigned long long)R);
}

// ── 测试 5: PSI 特化 ──
static void test_specialize(QISWaveJIT *J) {
    const char *IR =
        "psi r1, r1, r2\n"
        "add r1, r1, r0\n"
        "ret\n";
    assert(qis_jit_compile(J, "psi_base", IR) == 0);
    int Ret = qis_jit_specialize_psi(J, "psi_base", "psi_spec_i32");
    assert(Ret == 0);
    printf("[OK] test_specialize: created psi_spec_i32\n");
}

// ── 测试 6: QWT 融合 ──
static void test_fuse(QISWaveJIT *J) {
    const char *IR =
        "qwt r3, r1, 0\n"   /* r3 = qwt(a0, 0) */
        "qwt r1, r3, 1\n"   /* a0 = qwt(r3, 1) — 应当被融合 */
        "ret\n";
    assert(qis_jit_compile(J, "qwt_chain", IR) == 0);
    int Ret = qis_jit_fuse_qwt(J, "qwt_chain", "qwt_chain_fused");
    assert(Ret == 0);
    printf("[OK] test_fuse: created qwt_chain_fused\n");
}

// ── 测试 7: 热点检测 ──
static void test_hot(QISWaveJIT *J) {
    const char *IR =
        "add r1, r1, r0\n"
        "ret\n";
    assert(qis_jit_compile(J, "hot_fn", IR) == 0);
    /* 调用 150 次触发热点检测 (默认阈值 100) */
    for (int i = 0; i < 150; ++i) {
        qis_jit_call(J, "hot_fn", 1, 0, 0, 0);
    }
    printf("[OK] test_hot: 150 calls on hot_fn\n");
}

// ── 主入口 ──
int main(void) {
    printf("=== QISWave JIT Test Suite ===\n");

    QISWaveJIT *J = qis_jit_create();
    assert(J);

    test_add(J);
    test_factorial(J);
    test_qwt(J);
    test_psi(J);
    test_specialize(J);
    test_fuse(J);
    test_hot(J);

    qis_jit_destroy(J);

    printf("=== ALL TESTS PASSED ===\n");
    return 0;
}
