From Stdlib Require Import ZArith Lia List.

Open Scope Z_scope.

Fixpoint gpr_get_aux (l : list Z) (i : Z) : Z :=
  match l with
  | nil => 0
  | (x :: xs)%list => if Z.eqb i 0 then x else gpr_get_aux xs (i - 1)
  end.

Fixpoint gpr_set_aux (l : list Z) (i : Z) (v : Z) : list Z :=
  match l with
  | nil => nil
  | (x :: xs)%list => if Z.eqb i 0 then v :: xs else x :: gpr_set_aux xs (i - 1) v
  end.

Inductive RegisterFile : Type :=
  mkRegFile : list Z -> RegisterFile.

Definition gpr (rf : RegisterFile) : list Z :=
  match rf with mkRegFile l => l end.

Definition update_gpr (rf : RegisterFile) (new_gpr : list Z) : RegisterFile :=
  mkRegFile new_gpr.

Definition gpr_set (rf : RegisterFile) (i : Z) (v : Z) : RegisterFile :=
  update_gpr rf (gpr_set_aux (gpr rf) i v).

Definition gpr_get (rf : RegisterFile) (i : Z) : Z :=
  gpr_get_aux (gpr rf) i.

Lemma gpr_set_get_eq_test : forall l i v,
  0 <= i -> i < Z.of_nat (length l) ->
  gpr_get_aux (gpr_set_aux l i v) i = v.
Admitted.

(* Test *)
Example test_rewrite : forall (rf : RegisterFile) (rd : Z),
  0 <= rd -> rd < Z.of_nat (length (gpr rf)) ->
  gpr_get (gpr_set rf rd 42) rd = 42.
Proof.
  intros.
  unfold gpr_set, update_gpr, gpr_get.
  (* Goal: gpr_get_aux (gpr_set_aux (gpr rf) rd 42) rd = 42 *)
  apply gpr_set_get_eq_test.
  - lia.
  - lia.
Qed.
