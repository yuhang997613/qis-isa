From Stdlib Require Import ZArith.
From Stdlib Require Import Lia.
From Stdlib Require Import List.
Open Scope Z_scope.
Import ListNotations.

Require Import QIS_Formal_Core.
Require Import QIS_Full_ISA_Coq.

(* Debug WATT_zero_shift *)
Theorem WATT_zero_shift_test : forall rf rd rs1 rs2,
  gpr rf <> [] ->
  0 <= rd ->
  rd < Z.of_nat (length (gpr rf)) ->
  gpr_get rf rs2 = 0 ->
  gpr_get (WATT_semantics rf rd rs1 rs2) rd = u32_wrap (gpr_get rf rs1).
Proof.
  intros rf rd rs1 rs2 Hne HiB HiL Heq.
  rewrite WATT_sets_rd by assumption.
  match goal with | [ |- ?G ] => idtac "After rewrite WATT_sets_rd:" G end.
  rewrite Heq.
  match goal with | [ |- ?G ] => idtac "After rewrite Heq:" G end.
  rewrite Z.mod_0_l.
  match goal with | [ |- ?G ] => idtac "After rewrite Z.mod_0_l:" G end.
  rewrite Z.shiftl_0_r.
  match goal with | [ |- ?G ] => idtac "After rewrite Z.shiftl_0_r:" G end.
  all: reflexivity.
Qed.
