;;===-- riscv-qiswave.md - QIS machine description -*- scheme -*-===;;
;;
;; QIS 指令集 GCC 机器描述 (注入到 gcc/config/riscv/riscv-qiswave.md)
;;
;; 命名约定:
;;   qis_<op>  — 指令模板名
;;   QIS_      — RTL 表达式谓词
;;
;; 注: 这是机器描述规范, 不是可执行 .md 文件. 实际集成需要
;; 合并到 riscv.md 并提供 .c 实现.
;;
;;===----------------------------------------------------------------------===;;

;; ═══════════════════════════════════════════════════════════
;;  属性定义
;; ═══════════════════════════════════════════════════════════

(define_attr "qis_family" "qop,wop,mop,top,sys,brh,unknown"
  (const_string "unknown"))

(define_attr "qis_latency" ""
  (cond [
    ;; QOP 族
    (eq_attr "qis_family" "qop")
      (cond [(eq_attr "qis_op" "qq")    (const_int 3)
             (eq_attr "qis_op" "qft")   (const_int 8)
             (eq_attr "qis_op" "qwt")   (const_int 6)
             (eq_attr "qis_op" "qent")  (const_int 2)]
            (const_int 1))
    ;; WOP 族
    (eq_attr "qis_family" "wop")
      (cond [(eq_attr "qis_op" "wconv") (const_int 4)
             (eq_attr "qis_op" "watt")  (const_int 8)
             (eq_attr "qis_op" "wpool") (const_int 3)
             (eq_attr "qis_op" "wnorm") (const_int 2)]
            (const_int 1))
    ;; MOP 族
    (eq_attr "qis_family" "mop")
      (cond [(eq_attr "qis_op" "msp")   (const_int 5)
             (eq_attr "qis_op" "mrt")   (const_int 4)
             (eq_attr "qis_op" "mac")   (const_int 12)
             (eq_attr "qis_op" "mma")   (const_int 16)]
            (const_int 1))
    ;; TOP 族
    (eq_attr "qis_family" "top")
      (cond [(eq_attr "qis_op" "ttc")   (const_int 6)
             (eq_attr "qis_op" "qtm")   (const_int 10)
             (eq_attr "qis_op" "qtunn") (const_int 8)]
            (const_int 1))
    ;; SYS 族
    (eq_attr "qis_family" "sys")
      (const_int 1)
  ] (const_int 1)))


;; ═══════════════════════════════════════════════════════════
;;  指令定义
;; ═══════════════════════════════════════════════════════════

;; ─── QOP 族 (4 条) ───

(define_insn "qis_qq"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (plus:SI (mult:SI (match_operand:SI 1 "register_operand" "r")
                          (match_operand:SI 2 "register_operand" "r"))
                 (mult:SI (match_dup 1)
                          (match_operand:SI 3 "immediate_operand" "i"))))]
  "TARGET_XQISWAVE"
  "qq\t%0, %1, %2, %3"
  [(set_attr "qis_family" "qop")
   (set_attr "qis_op" "qq")
   (set_attr "type" "imul")])

(define_insn "qis_qft"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (unspec:SI [(match_operand:SI 1 "register_operand" "r")]
                   UNSPEC_QFT))]
  "TARGET_XQISWAVE"
  "qft\t%0, %1"
  [(set_attr "qis_family" "qop")
   (set_attr "qis_op" "qft")
   (set_attr "type" "imul")])

(define_insn "qis_qwt"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (mult:SI (xor:SI (match_operand:SI 1 "register_operand" "r")
                         (ashiftrt:SI (match_dup 1) (const_int 1)))
                 (const_int 69)))]  ;; 0x45
  "TARGET_XQISWAVE"
  "qwt\t%0, %1"
  [(set_attr "qis_family" "qop")
   (set_attr "qis_op" "qwt")
   (set_attr "type" "imul")])

(define_insn "qis_qent"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (xor:SI (match_operand:SI 1 "register_operand" "r")
                (match_operand:SI 2 "register_operand" "r")))]
  "TARGET_XQISWAVE"
  "qent\t%0, %1, %2"
  [(set_attr "qis_family" "qop")
   (set_attr "qis_op" "qent")
   (set_attr "type" "logical")])

;; ─── WOP 族 (4 条) ───

(define_insn "qis_wconv"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (plus:SI (mult:SI (match_operand:SI 1 "register_operand" "r")
                          (match_operand:SI 2 "register_operand" "r"))
                 (mult:SI (ashiftrt:SI (match_dup 1) (const_int 8))
                          (ashiftrt:SI (match_dup 2) (const_int 8)))))]
  "TARGET_XQISWAVE"
  "wconv\t%0, %1, %2"
  [(set_attr "qis_family" "wop")
   (set_attr "qis_op" "wconv")
   (set_attr "type" "imul")])

(define_insn "qis_watt"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (unspec:SI [(match_operand:SI 1 "register_operand" "r")]
                   UNSPEC_WATT))]
  "TARGET_XQISWAVE"
  "watt\t%0, %1"
  [(set_attr "qis_family" "wop")
   (set_attr "qis_op" "watt")
   (set_attr "type" "imul")])

(define_insn "qis_wpool"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (unspec:SI [(match_operand:SI 1 "register_operand" "r")
                    (match_operand:SI 2 "immediate_operand" "i")]
                   UNSPEC_WPOOL))]
  "TARGET_XQISWAVE"
  "wpool\t%0, %1, %2"
  [(set_attr "qis_family" "wop")
   (set_attr "qis_op" "wpool")
   (set_attr "type" "imul")])

(define_insn "qis_wnorm"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (unspec:SI [(match_operand:SI 1 "register_operand" "r")]
                   UNSPEC_WNORM))]
  "TARGET_XQISWAVE"
  "wnorm\t%0, %1"
  [(set_attr "qis_family" "wop")
   (set_attr "qis_op" "wnorm")
   (set_attr "type" "imul")])

;; ─── MOP 族 (4 条) ───

(define_insn "qis_msp"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (plus:SI (match_operand:SI 1 "register_operand" "r")
                 (match_operand:SI 2 "immediate_operand" "i")))]
  "TARGET_XQISWAVE"
  "msp\t%0, %1, %2"
  [(set_attr "qis_family" "mop")
   (set_attr "qis_op" "msp")
   (set_attr "type" "alu")])

(define_insn "qis_mrt"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (unspec:SI [(match_operand:SI 1 "register_operand" "r")
                    (match_operand:SI 2 "immediate_operand" "i")]
                   UNSPEC_MRT))]
  "TARGET_XQISWAVE"
  "mrt\t%0, %1, %2"
  [(set_attr "qis_family" "mop")
   (set_attr "qis_op" "mrt")
   (set_attr "type" "alu")])

(define_insn "qis_mac"
  [(set (match_operand:DI 0 "register_operand" "=r")  ;; acc 是 64-bit
        (plus:DI (match_dup 0)
                 (mult:DI (sign_extend:DI
                            (match_operand:SI 1 "register_operand" "r"))
                          (sign_extend:DI
                            (match_operand:SI 2 "register_operand" "r")))))]
  "TARGET_XQISWAVE"
  "mac\t%0, %1, %2"
  [(set_attr "qis_family" "mop")
   (set_attr "qis_op" "mac")
   (set_attr "type" "imul")])

(define_insn "qis_mma"
  [(set (match_operand:DI 0 "register_operand" "=r")
        (plus:DI (match_dup 0)
                 (mult:DI
                   (mult:DI
                     (sign_extend:DI (match_operand:SI 1 "register_operand" "r"))
                     (sign_extend:DI (match_operand:SI 2 "register_operand" "r")))
                   (match_operand:SI 3 "immediate_operand" "i"))))]
  "TARGET_XQISWAVE"
  "mma\t%0, %1, %2, %3"
  [(set_attr "qis_family" "mop")
   (set_attr "qis_op" "mma")
   (set_attr "type" "imul")])

;; ─── TOP 族 (3 条) ───

(define_insn "qis_ttc"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (mult:SI (reg:SI QIS_ENTROPY_S)  ;; 占位, 实际从 CSR
                 (match_operand:SI 1 "immediate_operand" "i")))]
  "TARGET_XQISWAVE"
  "ttc\t%0, %1"
  [(set_attr "qis_family" "top")
   (set_attr "qis_op" "ttc")
   (set_attr "type" "alu")])

(define_insn "qis_qtm"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (mult:SI (match_operand:SI 1 "register_operand" "r")
                 (reg:SI QIS_ENTROPY_T)))]
  "TARGET_XQISWAVE"
  "qtm\t%0, %1"
  [(set_attr "qis_family" "top")
   (set_attr "qis_op" "qtm")
   (set_attr "type" "imul")])

(define_insn "qis_qtunn"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (mult:SI (match_operand:SI 1 "register_operand" "r")
                 (minus:SI (const_int 256)
                           (reg:SI QIS_ENTROPY_M))))]
  "TARGET_XQISWAVE"
  "qtunn\t%0, %1"
  [(set_attr "qis_family" "top")
   (set_attr "qis_op" "qtunn")
   (set_attr "type" "imul")])

;; ─── SYS 族 (3 条) ───

(define_insn "qis_barrier"
  [(unspec_volatile [(const_int 0)] UNSPEC_BARRIER)]
  "TARGET_XQISWAVE"
  "barrier"
  [(set_attr "qis_family" "sys")
   (set_attr "qis_op" "barrier")
   (set_attr "type" "sync")])

(define_insn "qis_nop"
  [(const_int 0)]
  "TARGET_XQISWAVE"
  "nop"
  [(set_attr "qis_family" "sys")
   (set_attr "qis_op" "nop")
   (set_attr "type" "nop")])

(define_insn "qis_hlt"
  [(unspec_volatile [(const_int 0)] UNSPEC_HLT)]
  "TARGET_XQISWAVE"
  "hlt"
  [(set_attr "qis_family" "sys")
   (set_attr "qis_op" "hlt")
   (set_attr "type" "control")])

;; ─── POP 族 (3 条) ───

(define_insn "qis_pop_poe"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (unspec:SI [(match_operand:SI 1 "register_operand" "r")]
                   UNSPEC_POP_POE))]
  "TARGET_XQISWAVE"
  "pop_poe\t%0, %1"
  [(set_attr "qis_family" "pop")
   (set_attr "qis_op" "pop_poe")
   (set_attr "type" "imul")])

(define_insn "qis_pop_ptr"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (unspec:SI [(match_operand:SI 1 "register_operand" "r")]
                   UNSPEC_POP_PTR))]
  "TARGET_XQISWAVE"
  "pop_ptr\t%0, %1"
  [(set_attr "qis_family" "pop")
   (set_attr "qis_op" "pop_ptr")
   (set_attr "type" "imul")])

(define_insn "qis_pop_pqc"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (unspec:SI [(match_operand:SI 1 "register_operand" "r")]
                   UNSPEC_POP_PQC))]
  "TARGET_XQISWAVE"
  "pop_pqc\t%0, %1"
  [(set_attr "qis_family" "pop")
   (set_attr "qis_op" "pop_pqc")
   (set_attr "type" "imul")])

;; ─── EMQ 族 (2 条) ───

(define_insn "qis_emq_rabi"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (unspec:SI [(match_operand:SI 1 "register_operand" "r")]
                   UNSPEC_EMQ_RABI))]
  "TARGET_XQISWAVE"
  "emq_rabi\t%0, %1"
  [(set_attr "qis_family" "emq")
   (set_attr "qis_op" "emq_rabi")
   (set_attr "type" "imul")])

(define_insn "qis_emq_cpmg"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (unspec:SI [(match_operand:SI 1 "register_operand" "r")]
                   UNSPEC_EMQ_CPMG))]
  "TARGET_XQISWAVE"
  "emq_cpmg\t%0, %1"
  [(set_attr "qis_family" "emq")
   (set_attr "qis_op" "emq_cpmg")
   (set_attr "type" "imul")])

;; ─────── BRH 族 (4 条) ───────

(define_insn "qis_beq"
  [(set (pc)
        (if_then_else (eq:SI (match_operand:SI 0 "register_operand" "r")
                             (match_operand:SI 1 "register_operand" "r"))
                      (label_ref (match_operand 2 "" ""))
                      (pc)))]
  "TARGET_XQISWAVE"
  "beq\t%0, %1, %2"
  [(set_attr "qis_family" "brh")
   (set_attr "qis_op" "beq")
   (set_attr "type" "branch")])

(define_insn "qis_bne"
  [(set (pc)
        (if_then_else (ne:SI (match_operand:SI 0 "register_operand" "r")
                             (match_operand:SI 1 "register_operand" "r"))
                      (label_ref (match_operand 2 "" ""))
                      (pc)))]
  "TARGET_XQISWAVE"
  "bne\t%0, %1, %2"
  [(set_attr "qis_family" "brh")
   (set_attr "qis_op" "bne")
   (set_attr "type" "branch")])

(define_insn "qis_jmp"
  [(set (pc)
        (label_ref (match_operand 0 "" "")))]
  "TARGET_XQISWAVE"
  "jmp\t%0"
  [(set_attr "qis_family" "brh")
   (set_attr "qis_op" "jmp")
   (set_attr "type" "branch")])

(define_insn "qis_jal"
  [(parallel
    [(set (match_operand:SI 0 "register_operand" "=r")
          (unspec:SI [(label_ref (match_operand 1 "" ""))]
                     UNSPEC_JAL))
     (set (pc) (label_ref (match_dup 1)))])]
  "TARGET_XQISWAVE"
  "jal\t%0, %1"
  [(set_attr "qis_family" "brh")
   (set_attr "qis_op" "jal")
   (set_attr "type" "branch")])
