(* Test for Z.div_le_lower_bound API in Coq 9.0 *)
From Stdlib Require Import ZArith.
From Stdlib Require Import Lia.
Open Scope Z_scope.

Lemma test_div_lower_1 : forall x n, n > 0 -> 0 <= (x * x) / n.
Proof.
  intros x n Hn.
  assert (Hsq : 0 <= x * x) by (destruct (Z_le_dec 0 x); lia).
  apply Z.div_le_lower_bound with (q := 0).
  - lia.  (* n > 0 → 0 < n *)
  - lia.
Qed.

Lemma test_div_lower_2 : forall x n, n > 0 -> 0 <= (x * x) / n.
Proof.
  intros x n Hn.
  assert (Hsq : 0 <= x * x) by (destruct (Z_le_dec 0 x); lia).
  apply Z.div_le_lower_bound.
  - lia.
  - lia.
Qed.

(* Test for Z.div_lt_upper_bound *)
Lemma test_div_upper : forall V, 0 < V -> (V * 99) / 100 < V.
Proof.
  intros V Hpos.
  apply Z.div_lt_upper_bound.
  - lia.
  - nia.
Qed.
