Require Import QIS_Formal_Core.
From Stdlib Require Import ZArith Lia.

Open Scope Z_scope.

(* Test what lemmas exist for Z.land *)
Lemma test_land_idem : forall x, Z.land x x = x.
Proof.
  intros. apply Z.land_diag.
Qed.

Lemma test_land_0_l : Z.land 0 5 = 0.
Proof. apply Z.land_0_l. Qed.

Lemma test_land_0_r : Z.land 5 0 = 0.
Proof. apply Z.land_0_r. Qed.

Lemma test_land_assoc : forall a b c, Z.land a (Z.land b c) = Z.land (Z.land a b) c.
Proof. intros. apply Z.land_assoc. Qed.

Lemma test_land_comm : forall a b, Z.land a b = Z.land b a.
Proof. intros. apply Z.land_comm. Qed.

(* Test the property we want *)
Lemma test_land_lt_pow2 : forall x, Z.land x (2 ^ 32 - 1) < 2 ^ 32.
Proof. intros. pose proof (u32_wrap_lt_mask x). unfold u32_wrap, MASK32 in H. lia. Qed.
  assert (H2 : 0 <= 2 ^ 32 - 1) by lia.
  lia.
