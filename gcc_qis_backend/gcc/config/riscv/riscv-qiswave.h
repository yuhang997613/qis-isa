/*===-- riscv-qiswave.h - GCC target hook header -----------------*- C -*-===*/
//
// 注入位置: gcc/config/riscv/riscv-qiswave.h
//===----------------------------------------------------------------------===*/

#ifndef GCC_RISCV_QISWAVE_H
#define GCC_RISCV_QISWAVE_H

/* 启用 Xqiswave 扩展的 TARGET_* 宏 */
#ifndef TARGET_XQISWAVE
#define TARGET_XQISWAVE 0
#endif

/* 27 条 QIS 指令的 UNSPEC 常量 */
enum qis_unspec {
  UNSPEC_QFT,
  UNSPEC_WATT,
  UNSPEC_WPOOL,
  UNSPEC_WNORM,
  UNSPEC_MRT,
  UNSPEC_TTM,
  UNSPEC_TTQ,
  UNSPEC_POP_POE,
  UNSPEC_POP_PTR,
  UNSPEC_POP_PQC,
  UNSPEC_EMQ_RABI,
  UNSPEC_EMQ_CPMG,
  UNSPEC_BARRIER,
  UNSPEC_HLT,
  UNSPEC_BEQ,
  UNSPEC_BNE,
  UNSPEC_JMP,
  UNSPEC_JAL,
};

/* 虚拟寄存器: QIS 熵寄存器 */
#define QIS_ENTROPY_S 9000
#define QIS_ENTROPY_T 9001
#define QIS_ENTROPY_M 9002

/* 函数声明 */
extern const char *qis_get_family_name(int op);
extern int qis_get_latency(int op);
extern int qis_target_insn_ok(rtx insn);

/* 指令发射函数 (peephole 模式辅助) */
extern int qis_emit_add(rtx *operands);
extern int qis_emit_addi(rtx *operands);
extern int qis_emit_sub(rtx *operands);
extern int qis_emit_ld(rtx *operands);
extern int qis_emit_st(rtx *operands);
extern int qis_emit_beq(rtx *operands);
extern int qis_emit_mac(rtx *operands);
extern int qis_emit_qwt(rtx *operands);
extern int qis_emit_psi(rtx *operands);
extern int qis_emit_barrier(rtx *operands);
extern int qis_emit_ttm(rtx *operands);
extern int qis_emit_ttq(rtx *operands);
extern int qis_emit_pop_poe(rtx *operands);
extern int qis_emit_pop_ptr(rtx *operands);
extern int qis_emit_pop_pqc(rtx *operands);
extern int qis_emit_emq_rabi(rtx *operands);
extern int qis_emit_emq_cpmg(rtx *operands);
extern int riscv_emit_qis_beq(rtx *operands);
extern int riscv_emit_qis_bne(rtx *operands);
extern int riscv_emit_qis_jmp(rtx *operands);
extern int riscv_emit_qis_jal(rtx *operands);

/* Peephole 优化函数 (C 版本钩子) */
extern int qis_peephole_mul_add(rtx insn);
extern int qis_peephole_redundant_add(rtx insn);
extern int qis_peephole_qwt_seq(rtx insn);

#endif /* GCC_RISCV_QISWAVE_H */
