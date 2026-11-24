(* E6/Coq: 契约三谓词 (A 弃权 / C 覆盖 / B 预算) 与债务表可重算接口定理 *)
From Stdlib Require Import List Arith Lia.
Import ListNotations.
Open Scope nat_scope.

Inductive Cls := Lossless | Approx | Irrev.
Definition Insn := (Cls * nat)%type.
Definition Seq := list Insn.

Definition is_irrev (i : Insn) : bool := match fst i with Irrev => true | _ => false end.
Definition is_rev (i : Insn) : bool := negb (is_irrev i).
Definition is_lossless (i : Insn) : bool := match fst i with Lossless => true | _ => false end.

Definition eligible (s : Seq) : Seq := filter is_rev s.
Definition irrev_count (s : Seq) : nat := length (filter is_irrev s).
Definition lossless_count (s : Seq) : nat := length (filter is_lossless s).

Definition gate_open (s : Seq) (t_num t_den : nat) : bool :=
  Nat.leb (length s * t_num) (lossless_count s * t_den).

Definition emitted (s : Seq) (t_num t_den : nat) : Seq :=
  if gate_open s t_num t_den then eligible s else [].

Definition charge (s : Seq) (t_num t_den : nat) : nat :=
  fold_right (fun i acc => snd i + acc) 0 (emitted s t_num t_den).

Theorem interface_lossless_only : charge [(Lossless, 0); (Lossless, 0)] 7 10 = 0.
Proof. reflexivity. Qed.

Theorem interface_bounded_charge : charge [(Lossless, 0); (Approx, 3)] 1 2 = 3.
Proof. reflexivity. Qed.

Theorem interface_abstention : emitted [(Irrev, 0); (Irrev, 0)] 7 10 = [].
Proof. reflexivity. Qed.

Lemma eligible_le : forall s, length (eligible s) <= length s.
Proof.
  intro s; unfold eligible.
  induction s as [| x xs IH]; simpl.
  - lia.
  - destruct (is_rev x); simpl; lia.
Qed.

Theorem abstention_no_injection : forall s tn td,
  gate_open s tn td = false -> emitted s tn td = [].
Proof. intros s tn td H; unfold emitted; rewrite H; reflexivity. Qed.

Theorem abstention_zero_charge : forall s tn td,
  gate_open s tn td = false -> charge s tn td = 0.
Proof. intros s tn td H; unfold charge, emitted; rewrite H; reflexivity. Qed.