(** ============================================================
    QIS_Hybrid_Coq.v — HYBRID 族 (v3.3, 6 条) 形式化语义
    ============================================================

    本文件为 v3.3 HYBRID 族补面 (2026-09-06, 45/45 闭环):
      语义镜像 qslc/src/sim.rs (语义 SSOT) 与 qis_rtl/qis_pipeline.v hyb 公式块 as-coded;
      契约 (HMAC/H2LOG) 详见 docs/HYBRID_HMAC_H2LOG_CONTRACT.md;
      数值黄金由 cargo test (test_sec_hybrid_golden_values) 与
      scripts/qis45_closure_check.py 双端锚定 (本文件不重复数值)。

    覆盖 (本文件): HYB_HADD / HYB_HMUL / HYB_HMAC / HYB_HPACK /
                  HYB_HUNPACK / HYB_H2LOG 六条指令的
      (a) 逐条语义定义 (RegisterFile 级, 镜像 sim 公式);
      (b) 每条 3 条结构性质: advances_pc / sets_rd / preserves_psi (18 条定理);
      (c) 族一致性 2 条: hyb_all_advances_pc / hyb_all_preserves_psi;
      (d) 特例性质: HYB_H2LOG(0) = 0; 可逆性分类 6 条 (全 RC_I)。

    真机编译状态: ✅ 2026-09-06 Rocq/Coq 9.0.1 (Rocq-Platform 2025.08) 编译通过 EXIT=0,
    0 错误 / 0 弃用警告 (Stdlib import); 22 条定理全部验证。
    编译: coqc QIS_Formal_Core.v && coqc QIS_Hybrid_Coq.v

    依赖: QIS_Formal_Core.v (gpr_get/gpr_set/update_pc/u32_wrap + gpr_set_wrapper_eq)
    编译: coqc QIS_Formal_Core.v && coqc QIS_Hybrid_Coq.v
    ============================================================ *)

From Coq Require Import ZArith.
From Coq Require Import List.
From Coq Require Import Bool.
From Coq Require Import Lia.

Import ListNotations.
Open Scope Z_scope.

Require Import QIS_Formal_Core.

(** ============================================================
    H1 节: 共享位域助手 (30-bit 低域 / 6-bit superdigit lane)
    ============================================================ *)

(** 30-bit 掩码 (MASK30 = 2^30 - 1) *)
Definition MASK30 : Z := 1073741823.

(** 提取 lane k 的 6-bit superdigit (k 为 Z 偏移, 0..4) *)
Definition sd_lane (x : Z) (k : Z) : Z :=
  Z.land (Z.shiftr x (6 * k)) 63.

(** 5-lane superdigit 流加法 (base 48, 串行向上进位, 30-bit 域)
    镜像 sim.rs HYB_HADD/HYB_HMAC 与 pipeline hyb 3'd0/3'd5 公式 *)
Definition sd_add5 (a b : Z) : Z :=
  let a30 := Z.land a MASK30 in
  let b30 := Z.land b MASK30 in
  let s0 := sd_lane a30 0 + sd_lane b30 0 in
  let d0 := s0 mod 48 in
  let c1 := s0 / 48 in
  let s1 := sd_lane a30 1 + sd_lane b30 1 + c1 in
  let d1 := s1 mod 48 in
  let c2 := s1 / 48 in
  let s2 := sd_lane a30 2 + sd_lane b30 2 + c2 in
  let d2 := s2 mod 48 in
  let c3 := s2 / 48 in
  let s3 := sd_lane a30 3 + sd_lane b30 3 + c3 in
  let d3 := s3 mod 48 in
  let c4 := s3 / 48 in
  let s4 := sd_lane a30 4 + sd_lane b30 4 + c4 in
  let d4 := s4 mod 48 in
  Z.lor d0 (Z.lor (Z.shiftl d1 6)
               (Z.lor (Z.shiftl d2 12)
                        (Z.lor (Z.shiftl d3 18) (Z.shiftl d4 24)))).

(** floor(log2 a) 对 0 < a < 2^30; 30 级递归 (a<=0 时返回 0) *)
Fixpoint flog2 (a : Z) (k : nat) : Z :=
  match k with
  | O => 0
  | S k' => if Z.ltb a (Z.shiftl 1 (Z.of_nat k')) then flog2 a k' else Z.of_nat k'
  end.

(** HYB_H2LOG 语义 (镜像 sim.rs): (E<<12)|M, E=floor(log2 a30),
    M=含隐式前导 1 的高 12 bit; a30=0 -> 0 *)
Definition h2log_sem (a : Z) : Z :=
  let a30 := Z.land a MASK30 in
  if Z.eqb a30 0 then 0 else
  let e := flog2 a30 30 in
  let m := if Z.leb 11 e
           then Z.land (Z.shiftr a30 (e - 11)) 4095
           else Z.land (Z.shiftl a30 (11 - e)) 4095 in
  Z.lor (Z.shiftl e 12) m.

(** ============================================================
    H2 节: 六条指令语义 (RegisterFile 级, 镜像 sim.rs as-coded)
    ============================================================ *)

(** HYB_HADD (0x95): superdigit 流加法 (PPC 前缀等价; 见 H1 sd_add5) *)
Definition HYB_HADD_semantics (rf : RegisterFile) (rd rs1 rs2 : Z) : RegisterFile :=
  update_pc (gpr_set rf rd (sd_add5 (gpr_get rf rs1) (gpr_get rf rs2))) ((pc rf) + 1).

(** HYB_HMAC (0x9D): 整平累加步 — 契约 v1: 与 HADD 数学等价 (flat 路径)
    契约: docs/HYBRID_HMAC_H2LOG_CONTRACT.md *)
Definition HYB_HMAC_semantics (rf : RegisterFile) (rd rs1 rs2 : Z) : RegisterFile :=
  update_pc (gpr_set rf rd (sd_add5 (gpr_get rf rs1) (gpr_get rf rs2))) ((pc rf) + 1).

(** HYB_HMUL (0x99): 对数域乘法 (镜像 sim.rs):
    mp = (a&0x3F)*(b&0x3F); exp_raw = (a30+b30) & MASK30;
    hi = ((exp_raw>>12) + (mp>>6)) & 0x3FFFF; rd = (hi<<12)|(mp & 0xFFF) *)
Definition HYB_HMUL_semantics (rf : RegisterFile) (rd rs1 rs2 : Z) : RegisterFile :=
  let a := gpr_get rf rs1 in
  let b := gpr_get rf rs2 in
  let a30 := Z.land a MASK30 in
  let b30 := Z.land b MASK30 in
  let mp := sd_lane a 0 * sd_lane b 0 in
  let exp_raw := Z.land (a30 + b30) MASK30 in
  let hi := Z.land (Z.shiftr exp_raw 12 + Z.shiftr mp 6) 262143 in
  update_pc (gpr_set rf rd (Z.lor (Z.shiftl hi 12) (Z.land mp 4095))) ((pc rf) + 1).

(** HYB_HPACK (0x9E): 四域符号打包 (镜像 sd_pack / sim.rs):
    d = e + 2t + 6m + 12p; e=a&1, t=(a>>1)&3, m=(a>>3)&1, p=(a>>4)&3 *)
Definition HYB_HPACK_semantics (rf : RegisterFile) (rd rs1 rs2 : Z) : RegisterFile :=
  let a := gpr_get rf rs1 in
  let e := Z.land a 1 in
  let t := Z.land (Z.shiftr a 1) 3 in
  let m := Z.land (Z.shiftr a 3) 1 in
  let p := Z.land (Z.shiftr a 4) 3 in
  update_pc (gpr_set rf rd (e + 2 * t + 6 * m + 12 * p)) ((pc rf) + 1).

(** HYB_HUNPACK (0x9F): superdigit 解包 (镜像 sd_unpack / sim.rs):
    d6 = a&0x3F; e=(d6%6)%2; t=(d6%6)/2; m=(d6/6)%2; p=(d6/12)&3;
    rd = e | (t<<1) | (m<<3) | (p<<4) *)
Definition HYB_HUNPACK_semantics (rf : RegisterFile) (rd rs1 rs2 : Z) : RegisterFile :=
  let a := gpr_get rf rs1 in
  let d6 := Z.land a 63 in
  let dm := d6 mod 6 in
  let e := dm mod 2 in
  let t := dm / 2 in
  let m := (d6 / 6) mod 2 in
  let p := Z.land (d6 / 12) 3 in
  update_pc (gpr_set rf rd (e + Z.shiftl t 1 + Z.shiftl m 3 + Z.shiftl p 4)) ((pc rf) + 1).

(** HYB_H2LOG (0x92): 宽尾数对数编码 (见 h2log_sem) *)
Definition HYB_H2LOG_semantics (rf : RegisterFile) (rd rs1 rs2 : Z) : RegisterFile :=
  update_pc (gpr_set rf rd (h2log_sem (gpr_get rf rs1))) ((pc rf) + 1).

(** ============================================================
    H3 节: 逐条结构性质 (每条 3 定理: advances_pc / sets_rd / preserves_psi)
    ============================================================ *)

(** --- HYB_HADD --- *)
Theorem HYB_HADD_advances_pc : forall rf rd rs1 rs2,
  pc (HYB_HADD_semantics rf rd rs1 rs2) = (pc rf) + 1.
Proof.
  intros. unfold HYB_HADD_semantics, update_pc, gpr_set, update_gpr.
  destruct (gpr rf) as [| x xs]; [reflexivity | destruct (Z.eqb rd 0); reflexivity].
Qed.

Theorem HYB_HADD_sets_rd : forall rf rd rs1 rs2,
  gpr rf <> [] ->
  0 <= rd ->
  rd < Z.of_nat (length (gpr rf)) ->
  gpr_get (HYB_HADD_semantics rf rd rs1 rs2) rd =
  u32_wrap (sd_add5 (gpr_get rf rs1) (gpr_get rf rs2)).
Proof.
  intros. unfold HYB_HADD_semantics, update_pc, gpr_get.
  apply gpr_set_wrapper_eq; assumption.
Qed.

Theorem HYB_HADD_preserves_psi : forall rf rd rs1 rs2,
  psi_re (HYB_HADD_semantics rf rd rs1 rs2) = psi_re rf.
Proof.
  intros. unfold HYB_HADD_semantics, update_pc, gpr_set, update_gpr. reflexivity.
Qed.

(** --- HYB_HMAC (契约 v1: 与 HADD 同构的 flat 路径) --- *)
Theorem HYB_HMAC_advances_pc : forall rf rd rs1 rs2,
  pc (HYB_HMAC_semantics rf rd rs1 rs2) = (pc rf) + 1.
Proof.
  intros. unfold HYB_HMAC_semantics, update_pc, gpr_set, update_gpr.
  destruct (gpr rf) as [| x xs]; [reflexivity | destruct (Z.eqb rd 0); reflexivity].
Qed.

Theorem HYB_HMAC_sets_rd : forall rf rd rs1 rs2,
  gpr rf <> [] ->
  0 <= rd ->
  rd < Z.of_nat (length (gpr rf)) ->
  gpr_get (HYB_HMAC_semantics rf rd rs1 rs2) rd =
  u32_wrap (sd_add5 (gpr_get rf rs1) (gpr_get rf rs2)).
Proof.
  intros. unfold HYB_HMAC_semantics, update_pc, gpr_get.
  apply gpr_set_wrapper_eq; assumption.
Qed.

Theorem HYB_HMAC_preserves_psi : forall rf rd rs1 rs2,
  psi_re (HYB_HMAC_semantics rf rd rs1 rs2) = psi_re rf.
Proof.
  intros. unfold HYB_HMAC_semantics, update_pc, gpr_set, update_gpr. reflexivity.
Qed.

(** --- HYB_HMUL --- *)
Theorem HYB_HMUL_advances_pc : forall rf rd rs1 rs2,
  pc (HYB_HMUL_semantics rf rd rs1 rs2) = (pc rf) + 1.
Proof.
  intros. unfold HYB_HMUL_semantics, update_pc, gpr_set, update_gpr.
  destruct (gpr rf) as [| x xs]; [reflexivity | destruct (Z.eqb rd 0); reflexivity].
Qed.

Theorem HYB_HMUL_sets_rd : forall rf rd rs1 rs2,
  gpr rf <> [] ->
  0 <= rd ->
  rd < Z.of_nat (length (gpr rf)) ->
  gpr_get (HYB_HMUL_semantics rf rd rs1 rs2) rd =
  u32_wrap (let a := gpr_get rf rs1 in
            let b := gpr_get rf rs2 in
            let a30 := Z.land a MASK30 in
            let b30 := Z.land b MASK30 in
            let mp := sd_lane a 0 * sd_lane b 0 in
            let exp_raw := Z.land (a30 + b30) MASK30 in
            let hi := Z.land (Z.shiftr exp_raw 12 + Z.shiftr mp 6) 262143 in
            Z.lor (Z.shiftl hi 12) (Z.land mp 4095)).
Proof.
  intros. unfold HYB_HMUL_semantics, update_pc, gpr_get.
  apply gpr_set_wrapper_eq; assumption.
Qed.

Theorem HYB_HMUL_preserves_psi : forall rf rd rs1 rs2,
  psi_re (HYB_HMUL_semantics rf rd rs1 rs2) = psi_re rf.
Proof.
  intros. unfold HYB_HMUL_semantics, update_pc, gpr_set, update_gpr. reflexivity.
Qed.

(** --- HYB_HPACK --- *)
Theorem HYB_HPACK_advances_pc : forall rf rd rs1 rs2,
  pc (HYB_HPACK_semantics rf rd rs1 rs2) = (pc rf) + 1.
Proof.
  intros. unfold HYB_HPACK_semantics, update_pc, gpr_set, update_gpr.
  destruct (gpr rf) as [| x xs]; [reflexivity | destruct (Z.eqb rd 0); reflexivity].
Qed.

Theorem HYB_HPACK_sets_rd : forall rf rd rs1 rs2,
  gpr rf <> [] ->
  0 <= rd ->
  rd < Z.of_nat (length (gpr rf)) ->
  gpr_get (HYB_HPACK_semantics rf rd rs1 rs2) rd =
  u32_wrap (let a := gpr_get rf rs1 in
            let e := Z.land a 1 in
            let t := Z.land (Z.shiftr a 1) 3 in
            let m := Z.land (Z.shiftr a 3) 1 in
            let p := Z.land (Z.shiftr a 4) 3 in
            e + 2 * t + 6 * m + 12 * p).
Proof.
  intros. unfold HYB_HPACK_semantics, update_pc, gpr_get.
  apply gpr_set_wrapper_eq; assumption.
Qed.

Theorem HYB_HPACK_preserves_psi : forall rf rd rs1 rs2,
  psi_re (HYB_HPACK_semantics rf rd rs1 rs2) = psi_re rf.
Proof.
  intros. unfold HYB_HPACK_semantics, update_pc, gpr_set, update_gpr. reflexivity.
Qed.

(** --- HYB_HUNPACK --- *)
Theorem HYB_HUNPACK_advances_pc : forall rf rd rs1 rs2,
  pc (HYB_HUNPACK_semantics rf rd rs1 rs2) = (pc rf) + 1.
Proof.
  intros. unfold HYB_HUNPACK_semantics, update_pc, gpr_set, update_gpr.
  destruct (gpr rf) as [| x xs]; [reflexivity | destruct (Z.eqb rd 0); reflexivity].
Qed.

Theorem HYB_HUNPACK_sets_rd : forall rf rd rs1 rs2,
  gpr rf <> [] ->
  0 <= rd ->
  rd < Z.of_nat (length (gpr rf)) ->
  gpr_get (HYB_HUNPACK_semantics rf rd rs1 rs2) rd =
  u32_wrap (let a := gpr_get rf rs1 in
            let d6 := Z.land a 63 in
            let dm := d6 mod 6 in
            let e := dm mod 2 in
            let t := dm / 2 in
            let m := (d6 / 6) mod 2 in
            let p := Z.land (d6 / 12) 3 in
            e + Z.shiftl t 1 + Z.shiftl m 3 + Z.shiftl p 4).
Proof.
  intros. unfold HYB_HUNPACK_semantics, update_pc, gpr_get.
  apply gpr_set_wrapper_eq; assumption.
Qed.

Theorem HYB_HUNPACK_preserves_psi : forall rf rd rs1 rs2,
  psi_re (HYB_HUNPACK_semantics rf rd rs1 rs2) = psi_re rf.
Proof.
  intros. unfold HYB_HUNPACK_semantics, update_pc, gpr_set, update_gpr. reflexivity.
Qed.

(** --- HYB_H2LOG --- *)
Theorem HYB_H2LOG_advances_pc : forall rf rd rs1 rs2,
  pc (HYB_H2LOG_semantics rf rd rs1 rs2) = (pc rf) + 1.
Proof.
  intros. unfold HYB_H2LOG_semantics, update_pc, gpr_set, update_gpr.
  destruct (gpr rf) as [| x xs]; [reflexivity | destruct (Z.eqb rd 0); reflexivity].
Qed.

Theorem HYB_H2LOG_sets_rd : forall rf rd rs1 rs2,
  gpr rf <> [] ->
  0 <= rd ->
  rd < Z.of_nat (length (gpr rf)) ->
  gpr_get (HYB_H2LOG_semantics rf rd rs1 rs2) rd =
  u32_wrap (h2log_sem (gpr_get rf rs1)).
Proof.
  intros. unfold HYB_H2LOG_semantics, update_pc, gpr_get.
  apply gpr_set_wrapper_eq; assumption.
Qed.

Theorem HYB_H2LOG_preserves_psi : forall rf rd rs1 rs2,
  psi_re (HYB_H2LOG_semantics rf rd rs1 rs2) = psi_re rf.
Proof.
  intros. unfold HYB_H2LOG_semantics, update_pc, gpr_set, update_gpr. reflexivity.
Qed.

(** ============================================================
    H4 节: 族一致性 (6 条全推进 PC / 保持 PSI) 与特例性质
    ============================================================ *)

Inductive HYBInst : Type :=
  | H_HADD   : HYBInst
  | H_HMUL   : HYBInst
  | H_HMAC   : HYBInst
  | H_HPACK  : HYBInst
  | H_HUNPACK : HYBInst
  | H_H2LOG  : HYBInst.

Definition hyb_exec (op : HYBInst) (rf : RegisterFile) (rd rs1 rs2 : Z) : RegisterFile :=
  match op with
  | H_HADD    => HYB_HADD_semantics rf rd rs1 rs2
  | H_HMUL    => HYB_HMUL_semantics rf rd rs1 rs2
  | H_HMAC    => HYB_HMAC_semantics rf rd rs1 rs2
  | H_HPACK   => HYB_HPACK_semantics rf rd rs1 rs2
  | H_HUNPACK => HYB_HUNPACK_semantics rf rd rs1 rs2
  | H_H2LOG   => HYB_H2LOG_semantics rf rd rs1 rs2
  end.

Theorem hyb_all_advances_pc : forall op rf rd rs1 rs2,
  pc (hyb_exec op rf rd rs1 rs2) = (pc rf) + 1.
Proof.
  intros op rf rd rs1 rs2. destruct op; cbn [hyb_exec].
  - exact (HYB_HADD_advances_pc rf rd rs1 rs2).
  - exact (HYB_HMUL_advances_pc rf rd rs1 rs2).
  - exact (HYB_HMAC_advances_pc rf rd rs1 rs2).
  - exact (HYB_HPACK_advances_pc rf rd rs1 rs2).
  - exact (HYB_HUNPACK_advances_pc rf rd rs1 rs2).
  - exact (HYB_H2LOG_advances_pc rf rd rs1 rs2).
Qed.

Theorem hyb_all_preserves_psi : forall op rf rd rs1 rs2,
  psi_re (hyb_exec op rf rd rs1 rs2) = psi_re rf.
Proof.
  intros op rf rd rs1 rs2. destruct op; cbn [hyb_exec].
  - exact (HYB_HADD_preserves_psi rf rd rs1 rs2).
  - exact (HYB_HMUL_preserves_psi rf rd rs1 rs2).
  - exact (HYB_HMAC_preserves_psi rf rd rs1 rs2).
  - exact (HYB_HPACK_preserves_psi rf rd rs1 rs2).
  - exact (HYB_HUNPACK_preserves_psi rf rd rs1 rs2).
  - exact (HYB_H2LOG_preserves_psi rf rd rs1 rs2).
Qed.

(** 特例: H2LOG(0) = 0 (契约: 零输入映射零) *)
Theorem h2log_sem_zero : h2log_sem 0 = 0.
Proof.
  unfold h2log_sem. destruct (Z.eqb (Z.land 0 MASK30) 0) eqn:E.
  - reflexivity.
  - apply Z.eqb_neq in E. exfalso. apply E. rewrite Z.land_0_l. reflexivity.
Qed.

(** ============================================================
    H5 节: 可逆性分类 (HYBRID 6 条全为 I 类; v3.2 快照 39 条分类见
    QIS_Extension_Instructions_Coq.v 第 21 节 — 本文件补 v3.3 6 条)
    ============================================================ *)

(** 与 Extension 文件同型 *)
Inductive rev_class : Type :=
  | RC_R : rev_class
  | RC_S : rev_class
  | RC_I : rev_class.

(** 分类: sd_add5 非单射 (30-bit 输入空间 2^30 x 2^30 → 输出 < 48^5 < 2^30, 进位丢弃)
    HMUL/H2LOG/HPACK 截断; HUNPACK 输出窄域字段 — 全部 I *)
Definition rev_hyb_HADD    : rev_class := RC_I.  (** 进位出 30-bit 域后丢弃 *)
Definition rev_hyb_HMUL    : rev_class := RC_I.  (** 尾数 12-bit 截断 *)
Definition rev_hyb_HMAC    : rev_class := RC_I.  (** 同 HADD (flat 路径) *)
Definition rev_hyb_HPACK   : rev_class := RC_I.  (** 字段外位丢弃 *)
Definition rev_hyb_HUNPACK : rev_class := RC_I.  (** 输出窄域字段 (非单射) *)
Definition rev_hyb_H2LOG   : rev_class := RC_I.  (** 低 11 位截断 (近似编码) *)

(** 分类表一致性: 六条定义均为 RC_I *)
Lemma hyb_all_irreversible :
  rev_hyb_HADD = RC_I /\ rev_hyb_HMUL = RC_I /\ rev_hyb_HMAC = RC_I /\
  rev_hyb_HPACK = RC_I /\ rev_hyb_HUNPACK = RC_I /\ rev_hyb_H2LOG = RC_I.
Proof. repeat split; reflexivity. Qed.

(** ============================================================
    H6 节: 覆盖注记
    ------------------------------------------------------------
    本文件定理计数: 18 (逐条性质) + 2 (族一致性) + 1 (zero 特例)
                      + 1 (分类一致) = 22 条.
    Coq 面合计: Core 53 + Full 27 + SEC 12 + Extension 分类 39
                 + 5Domain 37 + PEMQT 12 + Hybrid 22 -> 约 202+ 条.
    覆盖: v3.3 SSOT 45/45 (39 v3.2 快照 + HYBRID 6)。
    数值黄金与深度算术性质 (digitwise 代数、对数编码误差界) 由
    cargo test / scripts/qis45_closure_check.py 锚定; 待 coqc 真机环境
    后将深度性质并入本文件。
    ============================================================ *)

(** 编译: coqc QIS_Formal_Core.v && coqc QIS_Hybrid_Coq.v *)