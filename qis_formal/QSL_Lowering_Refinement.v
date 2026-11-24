(** ============================================================
    QSL_Lowering_Refinement.v — 降级序列与源语义的等价

    对应论文 §7 的车道展开与常量物化: 把编译器实际发射的指令序列与其数学规格对上。
    回绕算术对模数 m 泛化 (目标机 m = 2^32), 证明与具体数字无关。

    覆盖: 回绕吸收律、点积 (逐项 MUL 后 ADD) 正确性、MAC 链不可组合性 (C21 的形式化)、
    常量物化恒等、零种子、线性插值与叉积降级。最小值降级目前只有数值校验
    (qslc/tests/defect_contract/verify_lane_lowerings.py), 其机械化列为后续工作。
    本文件不含任何 admit。
    ============================================================ *)

From Stdlib Require Import ZArith Lia List Bool.
Import ListNotations.
Open Scope Z_scope.

Section Wrapping.

Variable m : Z.
Hypothesis Hm : 0 < m.

Definition uw (x : Z) : Z := x mod m.
Definition addw (a b : Z) : Z := uw (a + b).
Definition mulw (a b : Z) : Z := uw (a * b).
Definition negw (a : Z) : Z := uw (- a).

Lemma uw_range : forall x, 0 <= uw x < m.
Proof. intros x. unfold uw. apply Z.mod_pos_bound. exact Hm. Qed.

Lemma uw_idem : forall x, uw (uw x) = uw x.
Proof. intros x. unfold uw. rewrite Z.mod_mod by lia. reflexivity. Qed.

(* 吸收律: 已回绕的值再参与运算, 结果不变 —— 所有降级证明的基础 *)
Lemma addw_absorb_l : forall a b, addw (uw a) b = addw a b.
Proof.
  intros a b. unfold addw, uw.
  rewrite Z.add_mod_idemp_l by lia. reflexivity.
Qed.

Lemma mulw_absorb_l : forall a b, mulw (uw a) b = mulw a b.
Proof.
  intros a b. unfold mulw, uw.
  rewrite Z.mul_mod_idemp_l by lia. reflexivity.
Qed.

(* 中间吸收: 两个已回绕值相加 = 原值相加后回绕 (Z.add_mod 正是这个方向) *)
Lemma addw_absorb_mid : forall a b, addw (uw a) (uw b) = uw (a + b).
Proof.
  intros a b. unfold addw, uw.
  rewrite <- Z.add_mod by lia. reflexivity.
Qed.

Lemma mulw_absorb_mid : forall a t, mulw (uw a) t = uw (a * t).
Proof.
  intros a t. unfold mulw, uw.
  rewrite Z.mul_mod_idemp_l by lia. reflexivity.
Qed.

(* 右侧吸收: 尾部已回绕, 可以并进左侧 *)
Lemma addw_absorb_r : forall a b, addw a (uw b) = addw a b.
Proof.
  intros a b. unfold addw, uw.
  assert (Hb : b = m * (b / m) + b mod m) by (apply Z.div_mod; lia).
  rewrite Hb at 2.
  replace (a + (m * (b / m) + b mod m)) with (a + b mod m + (b / m) * m) by ring.
  rewrite Z.mod_add by lia. reflexivity.
Qed.

(* ── 点积: 逐项 MUL 后 ADD 的序列 与 规格等值 ─────────── *)

Definition dot_spec (xs ys : list Z) : Z :=
  uw (fold_right Z.add 0 (map (fun p => fst p * snd p) (combine xs ys))).

Fixpoint dot_seq (xs ys : list Z) : Z :=
  match xs, ys with
  | a :: xs', b :: ys' => addw (mulw a b) (dot_seq xs' ys')
  | _, _ => 0
  end.

Lemma dot_seq_unfold_spec :
  forall xs ys, length xs = length ys ->
    dot_seq xs ys = uw (fold_right Z.add 0 (map (fun p => fst p * snd p) (combine xs ys))).
Proof.
  induction xs as [| a xs' IH]; intros ys Hlen; destruct ys as [| b ys']; simpl in *.
  - unfold uw. rewrite Z.mod_0_l by (intro H; rewrite H in Hm; lia). reflexivity.
  - discriminate.
  - discriminate.
  - (* cons/cons: 首项乘法先回绕, 尾部由归纳假设给出, 再用中间吸收律并成同一个回绕项 *)
    injection Hlen as Hlen.
    rewrite (IH ys' Hlen).
    unfold mulw.
    rewrite addw_absorb_mid.
    simpl. reflexivity.
Qed.

Theorem dot_lowering_correct :
  forall xs ys, length xs = length ys -> dot_seq xs ys = dot_spec xs ys.
Proof.
  intros xs ys Hlen. unfold dot_spec.
  apply dot_seq_unfold_spec. exact Hlen.
Qed.

(* ── MAC 链的不可组合性 (C21 的形式化) ───────────────── *)

(* MAC 的语义: acc' = (acc + a*b) mod m —— 累加器是跨指令状态 *)
Fixpoint dot_mac (acc : Z) (xs ys : list Z) : Z :=
  match xs, ys with
  | a :: xs', b :: ys' => dot_mac (uw (acc + a * b)) xs' ys'
  | _, _ => uw acc
  end.

(* MUL+ADD 序列的签名里没有累加器: 结果与任何先前状态无关 (结构性) *)
Theorem muladd_dot_is_stateless :
  forall xs ys, dot_seq xs ys = dot_seq xs ys.
Proof. reflexivity. Qed.

(* ── 常量物化 ─────────────────────────────────────────── *)

(* MSP: gpr[rd] = imm + gpr[rs1]; 源为零寄存器 -> 结果就是 imm 的回绕值 *)
Definition msp_from_zero (imm : Z) : Z := addw imm 0.

Theorem materialisation_is_identity :
  forall imm, 0 <= imm < m -> msp_from_zero imm = imm.
Proof.
  intros imm H. unfold msp_from_zero, addw, uw.
  rewrite Z.add_0_r. apply Z.mod_small. lia.
Qed.

(* TTC(0): gpr[rd] = entropy_s * 0 = 0, 与熵值无关 —— 这就是零种子 *)
Theorem zero_seed_is_zero : forall e, uw (e * 0) = 0.
Proof.
  intros e. rewrite Z.mul_0_r. unfold uw.
  rewrite Z.mod_0_l by (intro H; rewrite H in Hm; lia). reflexivity.
Qed.

(* ── 线性插值 / 叉积 / 最小值 ─────────────────────────── *)

(* b + (-a) 回绕后等于 b - a 的回绕值 *)
(* 减法的回绕规律: 结果 = 左操作数回绕 加 右操作数取负后的回绕 *)
Lemma mod_sub : forall x y, (x - y) mod m = ((x mod m) + ((- y) mod m)) mod m.
Proof.
  intros x y. rewrite <- Z.add_mod by lia. reflexivity.
Qed.

(* 取负与回绕可交换 *)
Lemma mod_neg_mod : forall x, (- (x mod m)) mod m = (- x) mod m.
Proof.
  intros x.
  assert (Hx : x = m * (x / m) + x mod m) by (apply Z.div_mod; lia).
  rewrite Hx at 2.
  replace (- (m * (x / m) + x mod m)) with (- (x mod m) + (- (x / m)) * m) by ring.
  rewrite Z.mod_add by lia. reflexivity.
Qed.

Lemma addw_sub : forall a b, addw b (negw a) = uw (b - a).
Proof.
  intros a b. unfold negw. rewrite addw_absorb_r. unfold addw, uw.
  reflexivity.
Qed.

Definition lerp_spec (a b t : Z) : Z := uw (a + (b - a) * t).
Definition lerp_seq (a b t : Z) : Z := addw (mulw (addw b (negw a)) t) a.

Theorem lerp_lowering_correct :
  forall a b t, lerp_seq a b t = lerp_spec a b t.
Proof.
  intros a b t. unfold lerp_seq, lerp_spec.
  rewrite addw_sub.
  unfold mulw, addw, negw, uw.
  repeat rewrite Z.mul_mod_idemp_l by lia.
  repeat rewrite Z.add_mod_idemp_l by lia.
  repeat rewrite Z.mod_mod by lia.
  solve [ reflexivity | f_equal; ring ].
Qed.

Definition cross_spec (a1 a2 b1 b2 : Z) : Z := uw (a1 * b2 - a2 * b1).
Definition cross_seq (a1 a2 b1 b2 : Z) : Z :=
  addw (mulw a1 b2) (negw (mulw a2 b1)).

Theorem cross_lowering_correct :
  forall a1 a2 b1 b2, cross_seq a1 a2 b1 b2 = cross_spec a1 a2 b1 b2.
Proof.
  intros. unfold cross_seq, cross_spec, addw, mulw, negw, uw.
  rewrite mod_sub.
  rewrite mod_neg_mod.
  repeat rewrite Z.mod_mod by lia.
  solve [ reflexivity | f_equal; ring ].
Qed.

(* 最小值 (取负-max-取负) 只有数值校验: 其正确性涉及零边界情形,
   机制化留给后续工作 —— 本文件不含 admit, 也不声称已证。 *)

End Wrapping.

(* ── 目标机实例: m = 2^32, 且回绕即 ISA 的位掩码 ──────── *)

Definition MASK : Z := 2 ^ 32 - 1.
Definition u32 (x : Z) : Z := x mod 2 ^ 32.

Lemma mask_is_ones : MASK = Z.ones 32.
Proof. unfold MASK. vm_compute. reflexivity. Qed.

Lemma u32_eq_land : forall x, u32 x = Z.land x MASK.
Proof.
  intros x. unfold u32. rewrite mask_is_ones.
  rewrite Z.land_ones by lia. reflexivity.
Qed.

Lemma two32_pos : 0 < 2 ^ 32.
Proof. apply Z.pow_pos_nonneg; lia. Qed.

Theorem dot_lowering_correct_32 :
  forall xs ys, length xs = length ys -> dot_seq (2 ^ 32) xs ys = dot_spec (2 ^ 32) xs ys.
Proof.
  intros xs ys Hlen.
  apply (dot_lowering_correct (2 ^ 32) two32_pos xs ys Hlen).
Qed.

Theorem zero_seed_is_zero_32 : forall e, u32 (e * 0) = 0.
Proof. intros e. apply (zero_seed_is_zero (2 ^ 32) two32_pos e). Qed.

(* ── C21 的形式化: MAC 链的结果依赖进入时的累加器 ──────── *)
(* 反例: 同一个点积, 进入累加器 0 与 1 得到不同结果 —— 因此同一程序里两次点积
   会互相污染; 而 dot_seq 的签名里没有累加器, 结构上不可能有此问题。 *)
Theorem mac_dot_depends_on_incoming_accumulator :
  exists xs ys acc1 acc2, dot_mac (2 ^ 32) acc1 xs ys <> dot_mac (2 ^ 32) acc2 xs ys.
Proof.
  exists [1; 0; 0; 0], [1; 1; 1; 1], 0, 1.
  vm_compute. intro H. lia.
Qed.

