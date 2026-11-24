//===- jit_api.c - C API for QISWaveJIT -*- C -*-===//
//
// C 接口封装, 供 C 测试和 FFI 使用
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-23
//
//===----------------------------------------------------------------------===//

#include <stdint.h>
#include <stdlib.h>
#include <string.h>

// 假设 QISWaveJIT 头文件按 C++ 编译
#ifdef __cplusplus
#include "QISWaveJIT.h"
using namespace llvm;
#endif

// ── 公共 C 接口 ──
#ifdef __cplusplus
extern "C" {
#endif

QISWaveJIT *qis_jit_create(void) {
#ifdef __cplusplus
    return (QISWaveJIT *)new QISWaveJIT();
#else
    return (QISWaveJIT *)malloc(256);  // 占位
#endif
}

void qis_jit_destroy(QISWaveJIT *J) {
#ifdef __cplusplus
    delete (QISWaveJIT *)J;
#else
    free(J);
#endif
}

int qis_jit_compile(QISWaveJIT *J, const char *Name, const char *IR) {
#ifdef __cplusplus
    QISWaveJIT *JIT = (QISWaveJIT *)J;
    QISJITFunction *F = JIT->compileFromIR(Name ? Name : "anon", IR ? IR : "");
    return F ? 0 : -1;
#else
    (void)J; (void)Name; (void)IR;
    return -1;
#endif
}

uint64_t qis_jit_call(QISWaveJIT *J, const char *Name,
                       uint64_t A0, uint64_t A1, uint64_t A2, uint64_t A3) {
#ifdef __cplusplus
    QISWaveJIT *JIT = (QISWaveJIT *)J;
    return JIT->call(Name, A0, A1, A2, A3);
#else
    (void)J; (void)Name;
    return 0;
#endif
}

int qis_jit_specialize_psi(QISWaveJIT *J, const char *Base, const char *NewName) {
#ifdef __cplusplus
    QISWaveJIT *JIT = (QISWaveJIT *)J;
    std::vector<uint8_t> Types = {0, 1, 2, 3};  // 默认 4 个 PSI 参数
    QISJITFunction *F = JIT->specializePSI(Base, Types);
    if (!F) return -1;
    F->Name = NewName ? NewName : F->Name;
    return 0;
#else
    (void)J; (void)Base; (void)NewName;
    return -1;
#endif
}

int qis_jit_fuse_qwt(QISWaveJIT *J, const char *Base, const char *NewName) {
#ifdef __cplusplus
    QISWaveJIT *JIT = (QISWaveJIT *)J;
    QISJITFunction *F = JIT->fuseQWT(Base);
    if (!F) return -1;
    F->Name = NewName ? NewName : F->Name;
    return 0;
#else
    (void)J; (void)Base; (void)NewName;
    return -1;
#endif
}

#ifdef __cplusplus
}
#endif
