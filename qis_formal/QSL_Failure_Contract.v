(** ============================================================
    QSL_Failure_Contract.v — 分层失败契约的机械化

    对应论文 §4 的定义与 §6 的自查结论。目标: 把"静默接受"从口头定义
    变成可证明的性质, 并把 blame 健全性的类比写清楚。

    依赖: Coq/Rocq 标准库 (ZArith / Lia / List / String)
    ============================================================ *)

From Stdlib Require Import ZArith Lia List Bool String.
Import ListNotations.
Open Scope Z_scope.

(* ── 1. 层 ────────────────────────────────────────────── *)

Inductive Layer : Type :=
  | L_Lex | L_Syntax | L_Lowering | L_Output | L_Integrity | L_Encoding.

Definition layer_name (l : Layer) : string :=
  match l with
  | L_Lex => "lexical" | L_Syntax => "syntax and attribute"
  | L_Lowering => "semantic lowering" | L_Output => "output"
  | L_Integrity => "binary integrity" | L_Encoding => "instruction encoding"
  end.

(* ── 2. 结果与诊断 ────────────────────────────────────── *)

Record Diagnostic : Type := {
  d_layer : Layer;
  d_line : Z;
  d_pos_known : bool;
  d_message : string
}.

Inductive Outcome (A : Type) : Type :=
  | Ok (v : A)
  | Fail (d : Diagnostic).

Arguments Ok {A} _.
Arguments Fail {A} _.

(* ── 3. 层契约: must-fail 谓词 + 两条义务 + 诊断义务 ──── *)

Record LayerContract (I A : Type) : Type := {
  my_layer : Layer;
  from_source : I -> Prop;
  must_fail : I -> Prop;
  decide : I -> Outcome A;
  (* 义务 1: must-fail 的输入必须失败 *)
  fails_when_required : forall i, must_fail i -> exists d, decide i = Fail d;
  (* 义务 2: 成功即意味着该输入不在 must-fail 里 (没有"丢了信息还说成功") *)
  succeeds_when_allowed : forall i v, decide i = Ok v -> ~ must_fail i;
  (* 诊断义务: 源输入上的失败必须带位置, 且只报本层的失败 (blame 自归属) *)
  position_obligation : forall i d, decide i = Fail d -> from_source i -> d_pos_known d = true;
  owns_its_failures : forall i d, decide i = Fail d -> d_layer d = my_layer
}.

(* 投影的参数设为隐式, 便于书写 *)
Arguments my_layer {I A} _.
Arguments from_source {I A} _ _.
Arguments must_fail {I A} _ _.
Arguments decide {I A} _ _.
Arguments fails_when_required {I A} _ _ _.
Arguments succeeds_when_allowed {I A} _ _ _ _.
Arguments position_obligation {I A} _ _ _ _ _.
Arguments owns_its_failures {I A} _ _ _ _.

(* ── 4. 静默接受 ──────────────────────────────────────── *)

Definition silent_acceptance {I A} (c : LayerContract I A) (i : I) : Prop :=
  must_fail c i /\ exists v, decide c i = Ok v.

(* 核心定理: 合规的层不存在静默接受 *)
Theorem compliant_has_no_silent_acceptance :
  forall {I A} (c : LayerContract I A) i,
    ~ silent_acceptance c i.
Proof.
  intros I A c i [Hf [v Ho]].
  destruct (fails_when_required c i Hf) as [d Hd].
  rewrite Ho in Hd. discriminate.
Qed.

(* 逻辑刻画: 合规 <=> 每个 must-fail 输入都不成功 *)
Theorem compliant_iff_no_success_on_must_fail :
  forall {I A} (c : LayerContract I A) i,
    ~ silent_acceptance c i <-> (must_fail c i -> ~ exists v, decide c i = Ok v).
Proof.
  intros I A c i. split.
  - intros Hns Hf [v Ho]. apply Hns. split; [assumption | exists v; assumption].
  - intros H [Hf [v Ho]]. apply (H Hf). exists v. assumption.
Qed.

(* ── 5. blame 健全性的类比 ────────────────────────────── *)

(* 拒绝被归属到该诊断声明的层 *)
Definition rejection_attributed_to {I A} (c : LayerContract I A) (l : Layer) (i : I) : Prop :=
  exists d, decide c i = Fail d /\ d_layer d = l.

(* 健全性: 一个层的失败永远记在它自己名下 (不会把责任推给别的层) *)
Theorem blame_is_self_attributed :
  forall {I A} (c : LayerContract I A) i d,
    decide c i = Fail d -> rejection_attributed_to c (my_layer c) i.
Proof.
  intros I A c i d Hd. unfold rejection_attributed_to.
  exists d. split; [assumption | apply (owns_its_failures c i d Hd)].
Qed.

(* 义务按层、按该层自己的输入陈述: 早期层的 must-fail 不改变晚期层的义务 *)
Theorem obligations_are_layer_local :
  forall {I J A B} (early : LayerContract I A) (late : LayerContract J B) (i : I) (j : J),
    must_fail late j -> must_fail early i -> exists d, decide late j = Fail d.
Proof.
  intros I J A B early late i j Hlate _.
  apply fails_when_required. assumption.
Qed.

(* 诊断完备性: 源输入上的失败一定带位置 *)
Theorem source_failures_carry_positions :
  forall {I A} (c : LayerContract I A) i d,
    from_source c i -> decide c i = Fail d -> d_pos_known d = true.
Proof.
  intros I A c i d Hsrc Hd. apply (position_obligation c i d Hd Hsrc).
Qed.

(* ── 6. 空洞合规: 不设 must-fail 的层"合规"但什么也不保证 ── *)

Definition always_ok {I A} (f : I -> A) : LayerContract I A.
Proof.
  refine {| my_layer := L_Lowering; from_source := fun _ => False;
            must_fail := fun _ => False; decide := fun i => Ok (f i) |}.
  - intros i Hf. destruct Hf.
  - intros i v Ho Hf. destruct Hf.
  - intros i d Ho Hsrc. destruct Hsrc.
  - intros i d Ho. discriminate.
Defined.

(* 空洞的层没有静默接受 —— 这正是"契约必须被真实谓语填充"的理由 *)
Theorem vacuous_layer_has_no_obligations :
  forall {I A} (f : I -> A) i, ~ silent_acceptance (always_ok f) i.
Proof. intros. apply compliant_has_no_silent_acceptance. Qed.

(* 计数: 本文件声明 *)
(* Theorem/Lemma 计数由 verify_target.py 统计 *)
