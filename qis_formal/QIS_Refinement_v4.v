(* =====================================================================
   QIS_Refinement_v4.v — RCM v4 形式化核（WP1 + WP2，0 admit）
   ---------------------------------------------------------------------
   与 QIS_5Domain_Invariance.v 的关系：
     - 不 import 旧文件，独立自洽，可单独 coqc；
     - 保留旧矩阵为 K_legacy，并**证明它的结构性缺陷**（Q 为纯汇点、
       不可达），这是 v4 重定义耦合矩阵的依据；
     - 旧文件 convergence_rate_bound 只证到 V_{N+1} <= V_0；
       这里的 decay_geom 给出真闭式  V_n * 100^n <= V0 * 99^n。

   v4 矩阵的设计约束（三条，全部机器检查）：
     C-a 含 RTL 实际连的 5 条环边 P→E→M→Q→Th→P
     C-b 无纯汇点（每个域至少有一条出边）
     C-c 边数仍为 10（与本机位宽/表项一致）

   编译：
     tools\coq\rocq\bin\coqc.exe qis_formal\QIS_Refinement_v4.v
   ===================================================================== *)

From Stdlib Require Import ZArith Lia List Bool.
Import ListNotations.
Open Scope Z_scope.

(* =====================================================================
   Part 1 — Coupling Algebra
   ===================================================================== *)

Inductive Domain := D_P | D_E | D_M | D_Q | D_Th.

Definition all_domains : list Domain := [D_P; D_E; D_M; D_Q; D_Th].

Definition beq_dom (a b : Domain) : bool :=
  match a, b with
  | D_P, D_P => true | D_E, D_E => true | D_M, D_M => true
  | D_Q, D_Q => true | D_Th, D_Th => true | _, _ => false
  end.

Lemma beq_dom_true : forall a b, beq_dom a b = true <-> a = b.
Proof. intros a b; destruct a, b; simpl; intuition discriminate. Qed.

(* ---- 旧矩阵（= 论文 Table 3 / QIS_5Domain_Invariance.v 的 10 向）---- *)
Definition K_legacy (a b : Domain) : bool :=
  match a, b with
  | D_P,  D_E  => true | D_P,  D_Q  => true | D_P,  D_Th => true
  | D_E,  D_M  => true | D_E,  D_Q  => true | D_E,  D_Th => true
  | D_M,  D_E  => true | D_M,  D_Q  => true
  | D_Th, D_M  => true | D_Th, D_Q  => true
  | _, _ => false
  end.

(* ---- 旧矩阵的结构缺陷：Q 没有任何出边 ---- *)
Theorem legacy_Q_is_sink : forall b, K_legacy D_Q b = false.
Proof. intros b; destruct b; reflexivity. Qed.

(* ---- v4 矩阵：把环闭合，保持 10 条，并消除纯汇点 ----
   变更（相对 legacy）：
     + Q→Th   （RTL 有，旧矩阵缺）
     + Th→P   （RTL 有，旧矩阵缺）
     - P→Q    （Q 的入度由 4 降到 2，均衡）
     - E→Q
   结果：环 P→E→M→Q→Th→P 全部在矩阵内，Q 出度 1。            *)
Definition K (a b : Domain) : bool :=
  match a, b with
  | D_P,  D_E  => true | D_P,  D_Th => true
  | D_E,  D_M  => true | D_E,  D_Th => true
  | D_M,  D_E  => true | D_M,  D_Q  => true
  | D_Q,  D_Th => true
  | D_Th, D_P  => true | D_Th, D_M  => true | D_Th, D_Q => true
  | _, _ => false
  end.

Definition all_pairs : list (Domain * Domain) :=
  [(D_P,D_P);(D_P,D_E);(D_P,D_M);(D_P,D_Q);(D_P,D_Th);
   (D_E,D_P);(D_E,D_E);(D_E,D_M);(D_E,D_Q);(D_E,D_Th);
   (D_M,D_P);(D_M,D_E);(D_M,D_M);(D_M,D_Q);(D_M,D_Th);
   (D_Q,D_P);(D_Q,D_E);(D_Q,D_M);(D_Q,D_Q);(D_Q,D_Th);
   (D_Th,D_P);(D_Th,D_E);(D_Th,D_M);(D_Th,D_Q);(D_Th,D_Th)].

Definition K_edges (f : Domain -> Domain -> bool) : list (Domain * Domain) :=
  filter (fun p => f (fst p) (snd p)) all_pairs.

(* T2 —— 真计数定理（把 10 数出来，不是排中律） *)
Theorem K_edge_count_10 : length (K_edges K) = (10)%nat.
Proof. vm_compute. reflexivity. Qed.

Theorem K_legacy_edge_count_10 : length (K_edges K_legacy) = (10)%nat.
Proof. vm_compute. reflexivity. Qed.

(* T3 —— 无自耦合 *)
Theorem K_no_self : forall d, K d d = false.
Proof. intros d; destruct d; reflexivity. Qed.

(* C-a —— 环 P→E→M→Q→Th→P 全部在矩阵内（旧矩阵不满足） *)
Theorem K_ring : andb (K D_P D_E)
                       (andb (K D_E D_M)
                             (andb (K D_M D_Q)
                                   (andb (K D_Q D_Th) (K D_Th D_P)))) = true.
Proof. vm_compute. reflexivity. Qed.

Theorem K_legacy_ring_broken :
  andb (K_legacy D_Q D_Th) (K_legacy D_Th D_P) = false.
Proof. vm_compute. reflexivity. Qed.

(* C-b —— 无纯汇点：每域至少一条出边（给出见证） *)
Theorem K_no_sink :
  (exists b, K D_P b = true) /\ (exists b, K D_E b = true) /\
  (exists b, K D_M b = true) /\ (exists b, K D_Q b = true) /\
  (exists b, K D_Th b = true).
Proof.
  repeat split;
    try (exists D_E; reflexivity);
    try (exists D_M; reflexivity);
    try (exists D_E; reflexivity);
    try (exists D_Th; reflexivity);
    (exists D_P; reflexivity).
Qed.

(* 布尔可达（≤ n 跳），对任意关系参数化，便于同时处理 legacy/v4 *)
Fixpoint reach_n (f : Domain -> Domain -> bool) (n : nat) (a b : Domain) : bool :=
  match n with
  | O => beq_dom a b
  | S k => orb (beq_dom a b)
              (existsb (fun c => andb (f a c) (reach_n f k c b)) all_domains)
  end.

(* T6 —— 强连通：任意域到任意域 ≤3 跳 *)
Theorem K_strongly_connected : forall a b, reach_n K 3 a b = true.
Proof. intros a b. destruct a, b; vm_compute; reflexivity. Qed.

(* 旧矩阵连 Q 都出不去：结构性反例 *)
Theorem legacy_not_strong : reach_n K_legacy 4 D_Q D_P = false.
Proof. vm_compute. reflexivity. Qed.

(* =====================================================================
   Part 2 — Quantized Refinement（整数几何衰减）
   ===================================================================== *)

Fixpoint zp (b : Z) (n : nat) : Z :=
  match n with O => 1 | S k => b * zp b k end.

Lemma zp_nonneg : forall b n, 0 <= b -> 0 <= zp b n.
Proof. intros b n H. induction n; cbn; [lia|nia]. Qed.

(* V_{n+1} = (V_n * 99) / 100，floor 除法，与旧文件同一递推 *)
Fixpoint decay (M0 : Z) (n : nat) : Z :=
  match n with O => M0 | S k => (decay M0 k * 99) / 100 end.

Lemma decay_nonneg : forall M0 n, 0 <= M0 -> 0 <= decay M0 n.
Proof.
  intros M0 n H. induction n as [|k IH]; cbn [decay].
  - lia.
  - apply Z.div_pos; [nia|lia].
Qed.

Lemma decay_step_le : forall x, 0 <= x -> (x * 99) / 100 <= x.
Proof. intros x H. apply Z.div_le_upper_bound; [lia|nia]. Qed.

(* T8 —— 一步严格下降 *)
Lemma decay_strict : forall x, 0 < x -> (x * 99) / 100 < x.
Proof. intros x H. apply Z.div_lt_upper_bound; [lia|nia]. Qed.

(* 整数离散性：正数一步至少减 1 *)
Lemma decay_step_pred : forall x, 0 < x -> (x * 99) / 100 <= x - 1.
Proof. intros x H. pose proof (decay_strict x H). lia. Qed.

(* T7 —— 真几何闭式（旧文件只在注释里写过） *)
Theorem decay_geom : forall M0 n, 0 <= M0 ->
  decay M0 n * zp 100 n <= M0 * zp 99 n.
Proof.
  intros M0 n H. induction n as [|k IH].
  - cbn [decay zp]. lia.
  - cbn [decay zp].
    pose proof (decay_nonneg M0 k H) as Hd.
    pose proof (zp_nonneg 100 k ltac:(lia)) as Hz.
    assert (Hs : (decay M0 k * 99 / 100) * 100 <= decay M0 k * 99).
    { rewrite Z.mul_comm. apply Z.mul_div_le. lia. }
    assert (Hstep :
      (decay M0 k * 99 / 100) * (100 * zp 100 k) <=
      decay M0 k * 99 * zp 100 k).
    { replace ((decay M0 k * 99 / 100) * (100 * zp 100 k))
        with (((decay M0 k * 99 / 100) * 100) * zp 100 k) by ring.
      replace (decay M0 k * 99 * zp 100 k)
        with ((decay M0 k * 99) * zp 100 k) by ring.
      apply Z.mul_le_mono_nonneg_r; [lia|exact Hs]. }
    eapply Z.le_trans; [exact Hstep|].
    replace (decay M0 k * 99 * zp 100 k)
      with ((decay M0 k * zp 100 k) * 99) by ring.
    replace (M0 * (99 * zp 99 k)) with ((M0 * zp 99 k) * 99) by ring.
    apply Z.mul_le_mono_nonneg_r; [lia|exact IH].
Qed.

(* 有限步：n 步后 <= M0 - n（n <= M0） *)
Lemma decay_le_sub : forall M0 n, 0 <= M0 -> Z.of_nat n <= M0 ->
  decay M0 n <= M0 - Z.of_nat n.
Proof.
  intros M0 n H. induction n as [|k IH]; intro Hk.
  - cbn [decay]. lia.
  - cbn [decay].
    destruct (Z.eq_dec (decay M0 k) 0) as [Hz|Hnz].
    + rewrite Hz. cbn. lia.
    + assert (Hpos : 0 < decay M0 k)
        by (pose proof (decay_nonneg M0 k H); lia).
      pose proof (decay_step_pred (decay M0 k) Hpos) as Hp.
      assert (Hk' : Z.of_nat k <= M0) by lia.
      specialize (IH Hk').
      lia.
Qed.

(* n >= M0 之后衰减归零 *)
Lemma decay_zero_ge : forall n M0, 0 <= M0 ->
  M0 <= Z.of_nat n -> decay M0 n = 0.
Proof.
  intros n. induction n as [|k IH]; intros M0 HM Hle.
  - assert (M0 = 0) by lia. subst. cbn [decay]. lia.
  - destruct (Z.eq_dec M0 (Z.of_nat (S k))) as [Heq|Hne].
    + subst M0.
      pose proof (decay_le_sub (Z.of_nat (S k)) (S k) ltac:(lia) ltac:(lia)) as H1.
      pose proof (decay_nonneg (Z.of_nat (S k)) (S k) ltac:(lia)) as H2.
      lia.
    + assert (Hk : M0 <= Z.of_nat k) by lia.
      specialize (IH M0 HM Hk).
      cbn [decay]. rewrite IH. cbn. lia.
Qed.

(* T9 —— 有限步收敛 *)
Theorem decay_reaches_zero : forall M0, 0 <= M0 ->
  decay M0 (Z.to_nat M0) = 0.
Proof.
  intros M0 H.
  apply decay_zero_ge; [exact H|].
  rewrite Z2Nat.id by lia. lia.
Qed.

(* 递推平移：decay M (S k) = decay (step M) k *)
Lemma decay_shift : forall M k, decay M (S k) = decay ((M * 99) / 100) k.
Proof.
  intros M k. induction k as [|j IH].
  - cbn [decay]. reflexivity.
  - change ((decay M (S j) * 99) / 100 =
            (decay ((M * 99) / 100) j * 99) / 100).
    rewrite IH. reflexivity.
Qed.

(* =====================================================================
   Part 3 — 五域 Lyapunov（量化状态）
   ===================================================================== *)

Definition State := Domain -> Z.

Definition valid (s : State) : Prop := forall d, 0 <= s d.

Definition V (s : State) : Z :=
  s D_P * s D_P + s D_E * s D_E + s D_M * s D_M +
  s D_Q * s D_Q + s D_Th * s D_Th.

Definition step (s : State) : State := fun d => (s d * 99) / 100.

Fixpoint stepn (s : State) (n : nat) : State :=
  match n with O => s | S k => stepn (step s) k end.

Lemma stepn_apply : forall s n d, stepn s n d = decay (s d) n.
Proof.
  intros s n. revert s.
  induction n as [|k IH]; intros s d.
  - cbn [stepn decay]. reflexivity.
  - cbn [stepn]. rewrite (IH (step s) d).
    rewrite (decay_shift (s d) k). unfold step. reflexivity.
Qed.

Lemma sq_le_sq_nonneg : forall a b, 0 <= a -> a <= b -> a * a <= b * b.
Proof. intros a b Ha Hab. apply Z.mul_le_mono_nonneg; lia. Qed.

(* T10 —— V 不增 *)
Theorem V_step_le : forall s, valid s -> V (step s) <= V s.
Proof.
  intros s Hv. unfold V, step.
  pose proof (Hv D_P) as N1. pose proof (Hv D_E) as N2.
  pose proof (Hv D_M) as N3. pose proof (Hv D_Q) as N4.
  pose proof (Hv D_Th) as N5.
  pose proof (decay_step_le (s D_P) N1) as H1.
  pose proof (decay_step_le (s D_E) N2) as H2.
  pose proof (decay_step_le (s D_M) N3) as H3.
  pose proof (decay_step_le (s D_Q) N4) as H4.
  pose proof (decay_step_le (s D_Th) N5) as H5.
  assert (S1 : (s D_P * 99 / 100) * (s D_P * 99 / 100) <= s D_P * s D_P)
    by (apply sq_le_sq_nonneg; [apply Z.div_pos; nia|exact H1]).
  assert (S2 : (s D_E * 99 / 100) * (s D_E * 99 / 100) <= s D_E * s D_E)
    by (apply sq_le_sq_nonneg; [apply Z.div_pos; nia|exact H2]).
  assert (S3 : (s D_M * 99 / 100) * (s D_M * 99 / 100) <= s D_M * s D_M)
    by (apply sq_le_sq_nonneg; [apply Z.div_pos; nia|exact H3]).
  assert (S4 : (s D_Q * 99 / 100) * (s D_Q * 99 / 100) <= s D_Q * s D_Q)
    by (apply sq_le_sq_nonneg; [apply Z.div_pos; nia|exact H4]).
  assert (S5 : (s D_Th * 99 / 100) * (s D_Th * 99 / 100) <= s D_Th * s D_Th)
    by (apply sq_le_sq_nonneg; [apply Z.div_pos; nia|exact H5]).
  lia.
Qed.

(* T11 —— 有限步收敛：V0 步后 V = 0 *)
Theorem V_finite : forall s, valid s -> V (stepn s (Z.to_nat (V s))) = 0.
Proof.
  intros s Hv.
  assert (Hd : forall d, s d <= V s).
  { intro d. pose proof (Hv d). unfold V. destruct d; nia. }
  assert (Hzero : forall d, decay (s d) (Z.to_nat (V s)) = 0).
  { intro d. apply decay_zero_ge.
    - apply Hv.
    - rewrite Z2Nat.id by (pose proof (Hv d); pose proof (Hd d); lia).
      apply Hd. }
  unfold V. rewrite !stepn_apply. rewrite !Hzero. ring.
Qed.

(* =====================================================================
   Part 4 — Update-Count Semantics（模式语义与 RTL 对齐）
   ---------------------------------------------------------------------
   RTL 的模式控制不是"步长"，而是"每轮耦合更新次数"：
     FASTFEEDBACK +2/轮 · FINE +1/轮 · COARSE 每 2 轮 +1
   因此模型以"2 轮内的更新次数"为单位：
     FAST = 4 · FINE = 2 · COARSE = 1
   模式定理随之从"三个整数的字面比较"变成"收敛轮数的支配关系"。
   ===================================================================== *)

Inductive Mode := M_FINE | M_COARSE | M_FAST.

Definition updates (m : Mode) : nat :=
  match m with
  | M_FAST   => 4
  | M_FINE   => 2
  | M_COARSE => 1
  end.

(* 与 RTL 的一致性：+2/+1/+1-per-2-rounds 恰好对应 4/2/1 *)
Theorem updates_match_rtl :
  updates M_FAST = (4)%nat /\ updates M_FINE = (2)%nat /\
  updates M_COARSE = (1)%nat.
Proof. repeat split; reflexivity. Qed.

(* 模式序：FAST > FINE > COARSE *)
Theorem updates_order :
  (updates M_COARSE < updates M_FINE)%nat /\
  (updates M_FINE < updates M_FAST)%nat.
Proof. cbn [updates]. split; lia. Qed.

(* decay 对步数单调不增（步数越多，衰减越多） *)
Lemma decay_antitone : forall M a b, 0 <= M -> (a <= b)%nat ->
  decay M b <= decay M a.
Proof.
  intros M a b HM. revert a.
  induction b as [|b' IH]; intros a Hab.
  - assert (a = 0)%nat by lia. subst. lia.
  - destruct (Nat.eq_dec a (S b')) as [Heq|Hne].
    + subst. lia.
    + assert (Ha : (a <= b')%nat) by lia.
      specialize (IH a Ha).
      eapply Z.le_trans; [| exact IH].
      apply decay_step_le. apply decay_nonneg. exact HM.
Qed.

(* N 轮后的 V（每轮 updates m 次更新，每次收缩 99/100） *)
Definition V_after (V0 : Z) (m : Mode) (N : nat) : Z :=
  decay V0 (updates m * N).

(* T12 —— 逐点支配：更新次数多的模式，其 V 在任意轮数下都不更大 *)
Theorem mode_pointwise_domination : forall V0 m1 m2 N,
  0 <= V0 -> (updates m2 <= updates m1)%nat ->
  V_after V0 m1 N <= V_after V0 m2 N.
Proof.
  intros V0 m1 m2 N HV Hle. unfold V_after.
  apply decay_antitone; [exact HV|].
  apply Nat.mul_le_mono_r. exact Hle.
Qed.

(* 收敛判定：N 轮后 V <= eps *)
Definition converged (V0 : Z) (m : Mode) (N : nat) (eps : Z) : Prop :=
  V_after V0 m N <= eps.

(* T13 —— 收敛轮数支配：较快的模式在**同一轮数**内必先达标 *)
Theorem rounds_to_eps_monotone : forall V0 m1 m2 N eps,
  0 <= V0 -> (updates m2 <= updates m1)%nat ->
  converged V0 m2 N eps -> converged V0 m1 N eps.
Proof.
  intros V0 m1 m2 N eps HV Hle Hc. unfold converged in *.
  eapply Z.le_trans; [| exact Hc].
  apply mode_pointwise_domination; assumption.
Qed.

(* 推论：FAST 在同一轮数内不慢于 FINE 与 COARSE（不需要知道具体 eps） *)
Corollary fast_dominates_fine : forall V0 N, 0 <= V0 ->
  V_after V0 M_FAST N <= V_after V0 M_FINE N.
Proof.
  intros V0 N HV. apply mode_pointwise_domination; [exact HV|].
  cbn. lia.
Qed.
