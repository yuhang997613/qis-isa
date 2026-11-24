/*===-- riscv-qiswave.c - GCC target hook implementation ---------*- C -*-===*/
//
// 注入位置: gcc/config/riscv/riscv-qiswave.c
//===----------------------------------------------------------------------===*/

#include "config.h"
#include "system.h"
#include "coretypes.h"
#include "tm.h"
#include "rtl.h"
#include "insn-codes.h"

/* 指令族名 */
static const char *qis_family_names[] = {
  "qop", "wop", "mop", "top", "pop", "emq", "sys", "brh", "unknown"
};

/* 指令延迟表 */
static const int qis_latency_table[] = {
  /* QOP */ 3, 8, 6, 2,
  /* WOP */ 4, 8, 3, 2,
  /* MOP */ 5, 4, 12, 16,
  /* TOP */ 4, 6, 8,
  /* POP */ 3, 2, 4,
  /* EMQ */ 5, 6,
  /* SYS */ 1, 1, 1,
  /* BRH */ 1, 1, 1, 1
};

const char *qis_get_family_name(int op) {
  if (op < 0 || op > 26) return "unknown";
  /* 按高 4 位分类 */
  int nibble = (op >> 4) & 0xF;
  if (nibble <= 0) return "qop";
  if (nibble == 1) return "wop";
  if (nibble == 2) return "mop";
  if (nibble == 3) return "top";
  if (nibble == 4) return "pop";
  if (nibble == 5) return "emq";
  if (nibble == 6) return "brh";
  if (nibble == 0xF) return "sys";
  return "unknown";
}

int qis_get_latency(int op) {
  if (op < 0 || op > 26) return 1;
  return qis_latency_table[op];
}

/* 调度器钩子: QIS 指令调度成本 */
int qis_target_insn_ok(rtx insn) {
  /* 默认接受所有 QIS 指令 */
  return 1;
}

/* ═══════════════════════════════════════════════════════════ */
/*  QIS 指令发射函数 (peephole 模式辅助)                        */
/* ═══════════════════════════════════════════════════════════ */

/* 发射 ADD 指令 — R 型 3 操作数 */
int qis_emit_add(rtx *operands) {
  /* operands[0] = rd, operands[1] = rs1, operands[2] = rs2 */
  fprintf(asm_out_file, "add\t%d, %d, %d\n",
          REGNO (operands[0]), REGNO (operands[1]), REGNO (operands[2]));
  return 1;
}

/* 发射 ADDI 指令 — I 型 立即数 */
int qis_emit_addi(rtx *operands) {
  fprintf(asm_out_file, "addi\t%d, %d, %d\n",
          REGNO (operands[0]), REGNO (operands[1]),
          (int)INTVAL (operands[2]));
  return 1;
}

/* 发射 SUB 指令 */
int qis_emit_sub(rtx *operands) {
  fprintf(asm_out_file, "sub\t%d, %d, %d\n",
          REGNO (operands[0]), REGNO (operands[1]), REGNO (operands[2]));
  return 1;
}

/* 发射 LD 指令 */
int qis_emit_ld(rtx *operands) {
  fprintf(asm_out_file, "ld\t%d, %d(%d)\n",
          REGNO (operands[0]), (int)INTVAL (operands[2]),
          REGNO (operands[1]));
  return 1;
}

/* 发射 ST 指令 */
int qis_emit_st(rtx *operands) {
  fprintf(asm_out_file, "st\t%d, %d(%d)\n",
          REGNO (operands[2]), (int)INTVAL (operands[1]),
          REGNO (operands[0]));
  return 1;
}

/* 发射 BEQ 指令 */
int qis_emit_beq(rtx *operands) {
  fprintf(asm_out_file, "beq\t%d, %d, %%l%d\n",
          REGNO (operands[0]), REGNO (operands[1]),
          CODE_LABEL_NUMBER (operands[2]));
  return 1;
}

/* 发射 MAC 指令 (mul+add 融合) */
int qis_emit_mac(rtx *operands) {
  fprintf(asm_out_file, "mac\t%d, %d, %d\n",
          REGNO (operands[0]), REGNO (operands[1]), REGNO (operands[2]));
  return 1;
}

/* 发射 QWT 指令 */
int qis_emit_qwt(rtx *operands) {
  fprintf(asm_out_file, "qwt\t%d, %d\n",
          REGNO (operands[0]), REGNO (operands[1]));
  return 1;
}

/* 发射 PSI 指令 (复数) */
int qis_emit_psi(rtx *operands) {
  fprintf(asm_out_file, "psi\t%d, %d, %d\n",
          REGNO (operands[0]), REGNO (operands[1]), REGNO (operands[2]));
  return 1;
}

/* 发射 BARRIER 指令 */
int qis_emit_barrier(rtx *operands) {
  (void)operands;
  fprintf(asm_out_file, "barrier\n");
  return 1;
}

/* 发射 TTM 指令 */
int qis_emit_ttm(rtx *operands) {
  fprintf(asm_out_file, "ttm\t%d, %d\n",
          REGNO (operands[0]), REGNO (operands[1]));
  return 1;
}

/* 发射 TTQ 指令 */
int qis_emit_ttq(rtx *operands) {
  fprintf(asm_out_file, "ttq\t%d, %d\n",
          REGNO (operands[0]), REGNO (operands[1]));
  return 1;
}

/* 发射 POP_POE 指令 */
int qis_emit_pop_poe(rtx *operands) {
  fprintf(asm_out_file, "pop_poe\t%d, %d\n",
          REGNO (operands[0]), REGNO (operands[1]));
  return 1;
}

/* 发射 POP_PTR 指令 */
int qis_emit_pop_ptr(rtx *operands) {
  fprintf(asm_out_file, "pop_ptr\t%d, %d\n",
          REGNO (operands[0]), REGNO (operands[1]));
  return 1;
}

/* 发射 POP_PQC 指令 */
int qis_emit_pop_pqc(rtx *operands) {
  fprintf(asm_out_file, "pop_pqc\t%d, %d\n",
          REGNO (operands[0]), REGNO (operands[1]));
  return 1;
}

/* 发射 EMQ_RABI 指令 */
int qis_emit_emq_rabi(rtx *operands) {
  fprintf(asm_out_file, "emq_rabi\t%d, %d\n",
          REGNO (operands[0]), REGNO (operands[1]));
  return 1;
}

/* 发射 EMQ_CPMG 指令 */
int qis_emit_emq_cpmg(rtx *operands) {
  fprintf(asm_out_file, "emq_cpmg\t%d, %d\n",
          REGNO (operands[0]), REGNO (operands[1]));
  return 1;
}

/* 发射 BEQ 指令 (QIS 专用) */
int riscv_emit_qis_beq(rtx *operands) {
  fprintf(asm_out_file, "beq\t%d, %d, %%l%d\n",
          REGNO (operands[0]), REGNO (operands[1]),
          CODE_LABEL_NUMBER (operands[2]));
  return 1;
}

/* 发射 BNE 指令 (QIS 专用) */
int riscv_emit_qis_bne(rtx *operands) {
  fprintf(asm_out_file, "bne\t%d, %d, %%l%d\n",
          REGNO (operands[0]), REGNO (operands[1]),
          CODE_LABEL_NUMBER (operands[2]));
  return 1;
}

/* 发射 JMP 指令 (QIS 专用) */
int riscv_emit_qis_jmp(rtx *operands) {
  fprintf(asm_out_file, "jmp\t%%l%d\n",
          CODE_LABEL_NUMBER (operands[0]));
  return 1;
}

/* 发射 JAL 指令 (QIS 专用) */
int riscv_emit_qis_jal(rtx *operands) {
  fprintf(asm_out_file, "jal\t%d, %%l%d\n",
          REGNO (operands[0]),
          CODE_LABEL_NUMBER (operands[1]));
  return 1;
}

/* ═══════════════════════════════════════════════════════════ */
/*  QIS Peephole 优化器 (C 版本, 配合 .md 描述)               */
/* ═══════════════════════════════════════════════════════════ */

/* 模式 1: mul+add → MAC
   检测两条相邻的 qis_qq (imm=1) + qis_qq (imm=0)  → 合并为 qis_mac */
int qis_peephole_mul_add(rtx insn) {
  /* 简化: 实际由 .md 文件的 define_peephole2 控制 */
  return 0;
}

/* 模式 2: 冗余 add rX, rY, 0 → 归一化
   add rX, rY, 0  ≡  add rX, rX, rY  (交换 rs1/rs2) */
int qis_peephole_redundant_add(rtx insn) {
  /* 简化: 实际由 .md 文件的 define_peephole2 控制 */
  (void)insn;
  return 0;
}

/* 模式 3: 连续 QWT 检测 (标记, 不优化) */
int qis_peephole_qwt_seq(rtx insn) {
  (void)insn;
  return 0;
}
