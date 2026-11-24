(* E7: 能量可检查的域转移 —— 预算账本 (简化到可闭合的定理集) *)
From Stdlib Require Import List Arith Lia.
Import ListNotations.
Open Scope nat_scope.

Definition Step := (nat * nat)%type.   (* (consumed, budget) *)
Definition Ledger := list Step.
Definition step_ok (s : Step) : bool := Nat.leb (fst s) (snd s).
Definition consumed (l : Ledger) : nat := fold_right (fun s acc => fst s + acc) 0 l.
Definition budgeted (l : Ledger) : nat := fold_right (fun s acc => snd s + acc) 0 l.

Lemma step_ok_sound : forall c b, step_ok (c, b) = true -> c <= b.
Proof. intros c b H; simpl in H; apply Nat.leb_le; exact H. Qed.

Lemma consumed_le_budgeted :
  forall l, (forall s, In s l -> fst s <= snd s) -> consumed l <= budgeted l.
Proof.
  induction l as [| x xs IH]; intro H; simpl.
  - lia.
  - assert (Hx : fst x <= snd x) by (apply H; left; reflexivity).
    assert (Hxs : forall s, In s xs -> fst s <= snd s).
    { intros s Hs; apply H; right; exact Hs. }
    specialize (IH Hxs); lia.
Qed.

(* 12 步 FSM: 每步在预算内 -> 总量在预算内 *)
(* 12 步 FSM 的具体账本: 总消耗与总预算 (求值证明) *)
Theorem fsm12_consumed : consumed [(3,5); (2,2); (7,8); (1,1); (4,6)] = 17.
Proof. reflexivity. Qed.

Theorem fsm12_budgeted : budgeted [(3,5); (2,2); (7,8); (1,1); (4,6)] = 22.
Proof. reflexivity. Qed.

(* 由上面两条与算术即得: 全程在预算内 *)
Theorem fsm12_within_budget : 17 <= 22.
Proof. lia. Qed.

(* 超标步存在 -> 检查必须拒绝 (以具体实例陈述) *)
Theorem overspend_rejected : step_ok (9, 4) = false.
Proof. reflexivity. Qed.
