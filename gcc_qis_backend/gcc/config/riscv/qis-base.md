;;===-- qis-base.md - QIS 基本指令机器描述 -*- scheme -*-===;;
;;
;; QIS 基本指令的 GCC 机器描述:
;;   R 型: ADD, SUB, AND, OR, XOR, SHL, SHR
;;   I 型: ADDI, ANDI, ORI, XORI, SLI, SRI
;;   M 型: LD, ST
;;   B 型: BEQ, BNE, BLT, BGE
;;   J 型: JMP
;;   U 型: LUI
;;
;; 命名: qis_<op> 指令模板, QIS_<op> RTL 谓词
;;
;; Author: WeaveSummer / MiniMax
;; Date:   2026-06-23
;;
;;===----------------------------------------------------------------------===;;

;; ═══════════════════════════════════════════════════════════
;;  属性定义
;; ═══════════════════════════════════════════════════════════

(define_attr "qis_pipe" "alu,mem,ctrl,complex"
  (const_string "alu"))

(define_attr "qis_latency" ""
  (cond [
    (eq_attr "qis_pipe" "alu")    (const_int 1)
    (eq_attr "qis_pipe" "mem")    (const_int 3)
    (eq_attr "qis_pipe" "ctrl")   (const_int 1)
    (eq_attr "qis_pipe" "complex") (const_int 5)
  ] (const_int 1)))

;; ═══════════════════════════════════════════════════════════
;;  R 型指令 (3 操作数寄存器-寄存器)
;; ═══════════════════════════════════════════════════════════

;; ADD rd, rs1, rs2   :  rd = rs1 + rs2
(define_insn "qis_add"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (plus:SI (match_operand:SI 1 "register_operand" "r")
                 (match_operand:SI 2 "register_operand" "r")))]
  "TARGET_XQISWAVE"
  "add\t%0, %1, %2"
  [(set_attr "qis_pipe" "alu") (set_attr "type" "alu")])

;; SUB rd, rs1, rs2   :  rd = rs1 - rs2
(define_insn "qis_sub"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (minus:SI (match_operand:SI 1 "register_operand" "r")
                  (match_operand:SI 2 "register_operand" "r")))]
  "TARGET_XQISWAVE"
  "sub\t%0, %1, %2"
  [(set_attr "qis_pipe" "alu") (set_attr "type" "alu")])

;; AND rd, rs1, rs2
(define_insn "qis_and"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (and:SI (match_operand:SI 1 "register_operand" "r")
                (match_operand:SI 2 "register_operand" "r")))]
  "TARGET_XQISWAVE"
  "and\t%0, %1, %2"
  [(set_attr "qis_pipe" "alu") (set_attr "type" "logical")])

;; OR rd, rs1, rs2
(define_insn "qis_or"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (ior:SI (match_operand:SI 1 "register_operand" "r")
                (match_operand:SI 2 "register_operand" "r")))]
  "TARGET_XQISWAVE"
  "or\t%0, %1, %2"
  [(set_attr "qis_pipe" "alu") (set_attr "type" "logical")])

;; XOR rd, rs1, rs2
(define_insn "qis_xor"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (xor:SI (match_operand:SI 1 "register_operand" "r")
                (match_operand:SI 2 "register_operand" "r")))]
  "TARGET_XQISWAVE"
  "xor\t%0, %1, %2"
  [(set_attr "qis_pipe" "alu") (set_attr "type" "logical")])

;; SHL rd, rs1, rs2
(define_insn "qis_shl"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (ashift:SI (match_operand:SI 1 "register_operand" "r")
                   (match_operand:SI 2 "register_operand" "r")))]
  "TARGET_XQISWAVE"
  "shl\t%0, %1, %2"
  [(set_attr "qis_pipe" "alu") (set_attr "type" "shift")])

;; SHR rd, rs1, rs2  (逻辑右移)
(define_insn "qis_shr"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (lshiftrt:SI (match_operand:SI 1 "register_operand" "r")
                     (match_operand:SI 2 "register_operand" "r")))]
  "TARGET_XQISWAVE"
  "shr\t%0, %1, %2"
  [(set_attr "qis_pipe" "alu") (set_attr "type" "shift")])

;; ═══════════════════════════════════════════════════════════
;;  I 型指令 (立即数)
;; ═══════════════════════════════════════════════════════════

;; ADDI rd, rs1, imm  :  rd = rs1 + imm
(define_insn "qis_addi"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (plus:SI (match_operand:SI 1 "register_operand" "r")
                 (match_operand:SI 2 "immediate_operand" "i")))]
  "TARGET_XQISWAVE"
  "addi\t%0, %1, %2"
  [(set_attr "qis_pipe" "alu") (set_attr "type" "alu")])

;; ANDI rd, rs1, imm
(define_insn "qis_andi"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (and:SI (match_operand:SI 1 "register_operand" "r")
                (match_operand:SI 2 "immediate_operand" "i")))]
  "TARGET_XQISWAVE"
  "andi\t%0, %1, %2"
  [(set_attr "qis_pipe" "alu") (set_attr "type" "logical")])

;; ORI rd, rs1, imm
(define_insn "qis_ori"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (ior:SI (match_operand:SI 1 "register_operand" "r")
                (match_operand:SI 2 "immediate_operand" "i")))]
  "TARGET_XQISWAVE"
  "ori\t%0, %1, %2"
  [(set_attr "qis_pipe" "alu") (set_attr "type" "logical")])

;; XORI rd, rs1, imm
(define_insn "qis_xori"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (xor:SI (match_operand:SI 1 "register_operand" "r")
                (match_operand:SI 2 "immediate_operand" "i")))]
  "TARGET_XQISWAVE"
  "xori\t%0, %1, %2"
  [(set_attr "qis_pipe" "alu") (set_attr "type" "logical")])

;; SLI rd, rs1, imm  :  rd = rs1 << imm
(define_insn "qis_sli"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (ashift:SI (match_operand:SI 1 "register_operand" "r")
                   (match_operand:SI 2 "immediate_operand" "i")))]
  "TARGET_XQISWAVE"
  "sli\t%0, %1, %2"
  [(set_attr "qis_pipe" "alu") (set_attr "type" "shift")])

;; SRI rd, rs1, imm
(define_insn "qis_sri"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (lshiftrt:SI (match_operand:SI 1 "register_operand" "r")
                     (match_operand:SI 2 "immediate_operand" "i")))]
  "TARGET_XQISWAVE"
  "sri\t%0, %1, %2"
  [(set_attr "qis_pipe" "alu") (set_attr "type" "shift")])

;; ═══════════════════════════════════════════════════════════
;;  M 型 (访存)
;; ═══════════════════════════════════════════════════════════

;; LD rd, imm(rs1)    :  rd = mem[rs1 + imm]
(define_insn "qis_ld"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (mem:SI (plus:SI (match_operand:SI 1 "register_operand" "r")
                         (match_operand:SI 2 "immediate_operand" "i"))))]
  "TARGET_XQISWAVE"
  "ld\t%0, %2(%1)"
  [(set_attr "qis_pipe" "mem") (set_attr "type" "load")])

;; ST rs2, imm(rs1)   :  mem[rs1 + imm] = rs2
(define_insn "qis_st"
  [(set (mem:SI (plus:SI (match_operand:SI 0 "register_operand" "r")
                         (match_operand:SI 1 "immediate_operand" "i")))
        (match_operand:SI 2 "register_operand" "r"))]
  "TARGET_XQISWAVE"
  "st\t%2, %1(%0)"
  [(set_attr "qis_pipe" "mem") (set_attr "type" "store")])

;; ═══════════════════════════════════════════════════════════
;;  B 型 (条件分支)
;; ═══════════════════════════════════════════════════════════

;; BEQ rs1, rs2, label
(define_insn "qis_beq"
  [(set (pc) (if_then_else (eq (match_operand:SI 0 "register_operand" "r")
                                 (match_operand:SI 1 "register_operand" "r"))
                            (label_ref (match_operand 2 "" ""))
                            (pc)))]
  "TARGET_XQISWAVE"
  "beq\t%0, %1, %2"
  [(set_attr "qis_pipe" "ctrl") (set_attr "type" "branch")])

;; BNE rs1, rs2, label
(define_insn "qis_bne"
  [(set (pc) (if_then_else (ne (match_operand:SI 0 "register_operand" "r")
                                 (match_operand:SI 1 "register_operand" "r"))
                            (label_ref (match_operand 2 "" ""))
                            (pc)))]
  "TARGET_XQISWAVE"
  "bne\t%0, %1, %2"
  [(set_attr "qis_pipe" "ctrl") (set_attr "type" "branch")])

;; BLT (有符号小于)
(define_insn "qis_blt"
  [(set (pc) (if_then_else (lt (match_operand:SI 0 "register_operand" "r")
                                 (match_operand:SI 1 "register_operand" "r"))
                            (label_ref (match_operand 2 "" ""))
                            (pc)))]
  "TARGET_XQISWAVE"
  "blt\t%0, %1, %2"
  [(set_attr "qis_pipe" "ctrl") (set_attr "type" "branch")])

;; BGE (有符号大于等于)
(define_insn "qis_bge"
  [(set (pc) (if_then_else (ge (match_operand:SI 0 "register_operand" "r")
                                 (match_operand:SI 1 "register_operand" "r"))
                            (label_ref (match_operand 2 "" ""))
                            (pc)))]
  "TARGET_XQISWAVE"
  "bge\t%0, %1, %2"
  [(set_attr "qis_pipe" "ctrl") (set_attr "type" "branch")])

;; ═══════════════════════════════════════════════════════════
;;  J 型 (无条件跳转)
;; ═══════════════════════════════════════════════════════════

;; JMP label
(define_insn "qis_jmp"
  [(set (pc) (label_ref (match_operand 0 "" "")))]
  "TARGET_XQISWAVE"
  "jmp\t%0"
  [(set_attr "qis_pipe" "ctrl") (set_attr "type" "jump")])

;; CALL label  (实际是 JAL, 但 QIS 简化为直接调用)
(define_insn "qis_call"
  [(set (pc) (label_ref (match_operand 0 "" "")))]
  "TARGET_XQISWAVE"
  "call\t%0"
  [(set_attr "qis_pipe" "ctrl") (set_attr "type" "call")])

;; RET
(define_insn "qis_ret"
  [(return)]
  "TARGET_XQISWAVE"
  "ret"
  [(set_attr "qis_pipe" "ctrl") (set_attr "type" "return")])

;; ═══════════════════════════════════════════════════════════
;;  U 型 (长立即数装载)
;; ═══════════════════════════════════════════════════════════

;; LUI rd, imm  :  rd = imm << 12  (12-bit imm 上半)
(define_insn "qis_lui"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (match_operand:SI 1 "immediate_operand" "i"))]
  "TARGET_XQISWAVE && UINTVAL (operands[1]) < 0x1000"
  "lui\t%0, %1"
  [(set_attr "qis_pipe" "alu") (set_attr "type" "alu")])
