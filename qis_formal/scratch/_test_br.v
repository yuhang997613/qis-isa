From Stdlib Require Import ZArith.
From Stdlib Require Import Lia.
Open Scope Z_scope.

Definition bit_reverse_4 (x : Z) : Z :=
  let b0 := Z.land (Z.shiftr x 0) 1 in
  let b1 := Z.land (Z.shiftr x 1) 1 in
  let b2 := Z.land (Z.shiftr x 2) 1 in
  let b3 := Z.land (Z.shiftr x 3) 1 in
  Z.lor (Z.shiftl b3 0) (Z.lor (Z.shiftl b2 1) (Z.lor (Z.shiftl b1 2) (Z.shiftl b0 3))).

(* proj2 gives the backward direction: (0<=a /\ 0<=b) -> 0<=Z.lor a b *)
(* proj1 gives the forward direction:  0<=Z.lor a b -> 0<=a /\ 0<=b    *)
(* apply needs the conclusion to match the goal, so we need proj2.     *)

Theorem bit_reverse_4_nonneg : forall x, 0 <= bit_reverse_4 x.
Proof.
  intros x. unfold bit_reverse_4. cbv zeta.
  repeat match goal with
  | [ |- 0 <= Z.lor ?a ?b ] => apply (proj2 (Z.lor_nonneg a b)); split
  | [ |- 0 <= Z.shiftl ?a ?n ] => apply (proj2 (Z.shiftl_nonneg a n))
  | [ |- 0 <= Z.land ?a ?b ] => apply (proj2 (Z.land_nonneg a b)); right; lia
  end.
Qed.
