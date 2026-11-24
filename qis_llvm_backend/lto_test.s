//===- lto_test.s - QISWave LTO/GCSections test  -*- QISWave-asm -*-===//
//
// 测试场景:
//   1. 多个 .o 文件, 其中 unused_func 未被引用
//   2. 验证 LTO 跨模块内联 + GC 段裁剪
//
// 编译:
//   qis-clang -c main.s -o main.o
//   qis-clang -c helper.s -o helper.o
//   qis-clang -c unused.s -o unused.o
//   qis-lto main.o helper.o unused.o -o combined.o --gc-sections --lto
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-23
//
//===----------------------------------------------------------------------===//

        .text
        .globl  main
        .type   main, @function
main:
        # 加载参数
        add     r1, r0, r1           # 保留 a0
        # 调用 helper_add
        call    helper_add
        # 返回
        ret

        .size   main, .-main


// ── helper_add: 被 main 调用, 应当被内联 ──
        .text
        .globl  helper_add
        .type   helper_add, @function
helper_add:
        add     r1, r1, r2           # a0 + a1
        ret

        .size   helper_add, .-helper_add


// ── unused_func: 不应被保留 (GC 测试) ──
        .text
        .globl  unused_func
        .type   unused_func, @function
unused_func:
        # 大量无意义指令
        add     r3, r1, r2
        add     r4, r3, r2
        add     r5, r4, r2
        add     r6, r5, r2
        add     r7, r6, r2
        ret

        .size   unused_func, .-unused_func


// ── 调试段: 应当被 GC 保留 (因为有 .debug_info) ──
        .section .debug_info,"",@progbits
        .byte   0x01, 0x02, 0x03, 0x04

        .section .debug_str,"",@progbits
        .ascii  "test_string\000"


// ── 死数据段: 应当被 GC 移除 ──
        .section .dead_data,"",@progbits
        .byte   0xDE, 0xAD, 0xBE, 0xEF
        .byte   0xCA, 0xFE, 0xBA, 0xBE
