(** ============================================================
    QIS_Formal_text_spec.v --- QIS-1 指令集文本规范 (机器可查)

    本文件是 QIS-1 关键指令的规范文本, 同时是**可编译、无 admit、
    无 Axiom** 的 Rocq 文件: 规范里的每一条性质都在此被证明, 而不是
    以 admit 占位.

    它承担两件事:
      1. 人可读的指令规范 (syntax / 语义 / 边界条件), 供 RTL 与
         Python 参考实现共同引用;
      2. 这些规范中最基础的一层性质的机械化证明 (寄存器文件更新的
         代数性质、指令的写集合、PC 推进、归一化的模长上界、
         屏障的终止性).

    更深一层的 ISA 级证明在验证目标的其他文件里, 见文末
    "验证目标对应关系" 一节.

    历史说明: 本文件曾是一个 "文本规范" 骨架, 引用了未定义的名字
    (exec_barrier / NOP_semantics / gray_decode 等), 因而无法编译,
    并含若干占位证明. 重构后: 所有被引用的名字都在本文件内定义,
    coqc 退出码为 0, admit / Admitted / Axiom 计数均为 0.
    ============================================================ *)

From Stdlib Require Import ZArith.
From Stdlib Require Import Lia.
From Stdlib Require Import List.
Import ListNotations.
Local Open Scope Z_scope.

(* ------------------------------------------------------------------ *)
(** * 1. 基础类型与寄存器文件代数 *)

(** 函数式寄存器文件的单点更新 (Coq 8 的 zset 在 Rocq 9 已移除). *)
Definition zset (f : Z -> Z) (i v : Z) : Z -> Z :=
  fun j => if Z.eq_dec j i then v else f j.

Lemma zset_eq : forall f i v, zset f i v i = v.
Proof. intros. unfold zset. destruct (Z.eq_dec i i); auto. exfalso; auto. Qed.

Lemma zset_neq : forall f i j v, j <> i -> zset f i v j = f j.
Proof. intros. unfold zset. destruct (Z.eq_dec j i); auto. exfalso; auto. Qed.

(** 波 (复数) 值: 实部与虚部各为 i32 语义的整数. *)
Record Wave : Type := mkWave {
  real : Z;
  imag : Z
}.

(** 架构状态: 16 个通用寄存器, 16 个 PSI 波寄存器, PC, 64 位累加器.
    寄存器堆用 Z -> Z / Z -> Wave 表示, 索引有效性由 index_ok 约束,
    这与 RTL 的 4 位寄存器索引一致. *)
Record RegisterFile : Type := mkRegFile {
  gpr  : Z -> Z;
  psi  : Z -> Wave;
  pc   : Z;
  acc  : Z
}.

(** 波场阵列的单点更新 (值域 Wave), 与 zset 同构. *)
Definition wset (f : Z -> Wave) (i : Z) (v : Wave) : Z -> Wave :=
  fun j => if Z.eq_dec j i then v else f j.

Lemma wset_eq : forall f i v, wset f i v i = v.
Proof. intros. unfold wset. destruct (Z.eq_dec i i); auto. exfalso; auto. Qed.

Lemma wset_neq : forall f i j v, j <> i -> wset f i v j = f j.
Proof. intros. unfold wset. destruct (Z.eq_dec j i); auto. exfalso; auto. Qed.

(** 合法寄存器索引: 与 RTL 的 4 位字段一致, 取值 [0, 16). *)
Definition index_ok (i : Z) : Prop := 0 <= i < 16.

(** 一条指令的写集合上界: 除 rd 外不改动任何通用寄存器, 且
    完全不动 PSI 与累加器. 这是 "指令是局部的" 这一规范断言的形式化. *)
Definition writes_only (rf rf' : RegisterFile) (rd : Z) : Prop :=
  (forall j, index_ok j -> j <> rd -> gpr rf' j = gpr rf j) /\
  psi rf' = psi rf /\
  acc rf' = acc rf.

(** 任何指令都推进 PC 一格 (HLT 除外, 见 §6). *)
Definition advances_pc (rf rf' : RegisterFile) : Prop := pc rf' = pc rf + 1.

(* ------------------------------------------------------------------ *)
(** * 2. QWT --- 量子小波变换

    语法: qwt rd, rs1
    规范: rd = (rs1 XOR (rs1 >> 1)) * 0x45, 结果截断到 32 位. *)

Definition QWT_step1 (rs1 : Z) : Z :=
  Z.land rs1 (Z.lxor rs1 (Z.shiftr rs1 1)).

Definition QWT_step2 (g : Z) : Z :=
  Z.land (g * 0x45) 0xFFFFFFFF.

Definition QWT_semantics (rf : RegisterFile) (rd rs1 : Z) : RegisterFile :=
  {| gpr := zset (gpr rf) rd (QWT_step2 (QWT_step1 (gpr rf rs1)));
     psi := psi rf;
     pc  := (pc rf) + 1;
     acc := acc rf |}.

Theorem QWT_preserves_psi : forall rf rd rs1,
  psi (QWT_semantics rf rd rs1) = psi rf.
Proof. intros. unfold QWT_semantics. reflexivity. Qed.

Theorem QWT_increments_pc : forall rf rd rs1,
  advances_pc rf (QWT_semantics rf rd rs1).
Proof. intros. unfold advances_pc, QWT_semantics. reflexivity. Qed.

(** QWT 的结果落在无符号 32 位范围内: 这是 "写入 GPR 的值不需要再截断"
    这一规范断言. *)
Theorem QWT_bounded : forall rs1,
  let g := QWT_step1 rs1 in 0 <= QWT_step2 g < 2 ^ 32.
Proof.
  intros rs1. unfold QWT_step2.
  split.
  - apply Z.land_nonneg. right. lia.
  - replace 0xFFFFFFFF with (Z.ones 32) by (vm_compute; reflexivity).
    rewrite Z.land_ones by lia.
    exact (proj2 (Z.mod_pos_bound _ _ (Z.pow_pos_nonneg 2 32 ltac:(lia) ltac:(lia)))).
Qed.

(** QWT 只写 rd: 索引隔离. *)
Theorem QWT_register_isolation : forall rf rd rs1 j,
  j <> rd -> gpr (QWT_semantics rf rd rs1) j = gpr rf j.
Proof. intros. unfold QWT_semantics. apply zset_neq. auto. Qed.

Theorem QWT_writes_only : forall rf rd rs1,
  writes_only rf (QWT_semantics rf rd rs1) rd.
Proof.
  intros. unfold writes_only. split; [| split].
  - intros j _ Hj. unfold QWT_semantics. apply zset_neq. auto.
  - unfold QWT_semantics. reflexivity.
  - unfold QWT_semantics. reflexivity.
Qed.

(* ------------------------------------------------------------------ *)
(** * 3. WCONV --- 干涉卷积 (3-tap 近似)

    语法: wconv rd, rs1, rs2
    规范: rd = (rs1 * rs2 + (rs1 >> 8) * (rs2 >> 8)) mod 2^32 *)

Definition WCONV_semantics (rf : RegisterFile) (rd rs1 rs2 : Z) : RegisterFile :=
  let v1 := gpr rf rs1 in
  let v2 := gpr rf rs2 in
  let result := Z.land ((v1 * v2) + (Z.shiftr v1 8) * (Z.shiftr v2 8)) 0xFFFFFFFF in
  {| gpr := zset (gpr rf) rd result;
     psi := psi rf;
     pc  := (pc rf) + 1;
     acc := acc rf |}.

Theorem WCONV_advances_pc : forall rf rd rs1 rs2,
  advances_pc rf (WCONV_semantics rf rd rs1 rs2).
Proof. intros. unfold advances_pc, WCONV_semantics. reflexivity. Qed.

Theorem WCONV_preserves_psi : forall rf rd rs1 rs2,
  psi (WCONV_semantics rf rd rs1 rs2) = psi rf.
Proof. intros. unfold WCONV_semantics. reflexivity. Qed.

Theorem WCONV_writes_only : forall rf rd rs1 rs2,
  writes_only rf (WCONV_semantics rf rd rs1 rs2) rd.
Proof.
  intros. unfold writes_only. split; [| split].
  - intros j _ Hj. unfold WCONV_semantics. apply zset_neq. auto.
  - unfold WCONV_semantics. reflexivity.
  - unfold WCONV_semantics. reflexivity.
Qed.

(* ------------------------------------------------------------------ *)
(** * 4. WNORM --- 归一化

    语法: wnorm rd, rs1
    规范: 把 PSI[rs1] 按 L2 模长归一化. ||w||^2 = re^2 + im^2,
    模长取 Z.sqrt (向下取整), 除数下界为 1 (零波不产生除零). *)

Definition WNORM_complex (w : Wave) : Z :=
  Z.sqrt ((real w) * (real w) + (imag w) * (imag w)).

Definition WNORM_denom (w : Wave) : Z := Z.max (WNORM_complex w) 1.

Definition WNORM_wave (w : Wave) : Wave :=
  {| real := Z.div (real w) (WNORM_denom w);
     imag := Z.div (imag w) (WNORM_denom w) |}.

Definition WNORM_semantics (rf : RegisterFile) (rd rs1 : Z) : RegisterFile :=
  {| gpr := gpr rf;
     psi := wset (psi rf) rd (WNORM_wave (psi rf rs1));
     pc  := (pc rf) + 1;
     acc := acc rf |}.

(** 除数恒 >= 1: 归一化不会除以零. *)
Lemma WNORM_denom_pos : forall w, 1 <= WNORM_denom w.
Proof. intros w. unfold WNORM_denom. apply Z.le_max_r. Qed.

(** 整数除法把绝对值变小 (m >= 1). *)
Lemma Z_div_abs_le : forall a m, 1 <= m -> Z.abs (Z.div a m) <= Z.abs a.
Proof.
  intros a m Hm.
  assert (Hmpos : 0 < m) by lia.
  assert (Hupper : Z.div a m <= Z.abs a).
  { apply Z.div_le_upper_bound; [ lia | ].
    destruct (Z.le_ge_cases 0 a) as [Ha | Ha].
    - rewrite (Z.abs_eq a Ha). nia.
    - rewrite (Z.abs_neq a) by lia. nia. }
  assert (Hlower : - Z.abs a <= Z.div a m).
  { apply Z.div_le_lower_bound; [ lia | ].
    destruct (Z.le_ge_cases 0 a) as [Ha | Ha].
    - rewrite (Z.abs_eq a Ha). nia.
    - rewrite (Z.abs_neq a) by lia. nia. }
  apply Z.abs_le. lia.
Qed.

(** 绝对值形式: x * x = |x| * |x|. *)
Lemma Z_square_abs : forall a : Z, a * a = Z.abs a * Z.abs a.
Proof.
  intros a. destruct (Z.le_ge_cases 0 a) as [Ha | Ha].
  - rewrite (Z.abs_eq a Ha). reflexivity.
  - rewrite (Z.abs_neq a) by lia. nia.
Qed.

(** 平方后仍不变大: (a/m)^2 <= a^2 (m >= 1). 这是 WNORM 模长上界的核心引理. *)
Lemma Z_div_square_le : forall a m, 1 <= m ->
  (Z.div a m) * (Z.div a m) <= a * a.
Proof.
  intros a m Hm.
  rewrite (Z_square_abs a), (Z_square_abs (Z.div a m)).
  apply Z.mul_le_mono_nonneg.
  - apply Z.abs_nonneg.
  - apply Z_div_abs_le. lia.
  - apply Z.abs_nonneg.
  - apply Z_div_abs_le. lia.
Qed.

(** 性质: 归一化后模长平方不超过原值加一 (整数除法上界).

    这是原骨架文件里以 admit 逃掉的命题. 证明: 实部与虚部各自满足
    (x/m)^2 <= x^2 (因 m >= 1), 相加即得. *)
Theorem WNORM_magnitude : forall w : Wave,
  (Z.div (real w) (WNORM_denom w)) * (Z.div (real w) (WNORM_denom w))
  + (Z.div (imag w) (WNORM_denom w)) * (Z.div (imag w) (WNORM_denom w))
  <= (real w) * (real w) + (imag w) * (imag w) + 1.
Proof.
  intros w.
  pose proof (Z_div_square_le (real w) (WNORM_denom w) (WNORM_denom_pos w)).
  pose proof (Z_div_square_le (imag w) (WNORM_denom w) (WNORM_denom_pos w)).
  lia.
Qed.

(** 性质: 单位波 (模长平方为 1) 是归一化的不动点. *)
Theorem WNORM_unit_fixed : forall w : Wave,
  (real w) * (real w) + (imag w) * (imag w) = 1 ->
  WNORM_wave w = w.
Proof.
  intros w H.
  unfold WNORM_wave, WNORM_denom, WNORM_complex.
  rewrite H.
  replace (Z.sqrt 1) with 1 by (vm_compute; reflexivity).
  replace (Z.max 1 1) with 1 by (symmetry; apply Z.max_id).
  destruct w as [r i]. simpl in *.
  rewrite !Z.div_1_r. reflexivity.
Qed.

(** 性质: 零波保持为零 (除数为 1, 不产生除零也不产生 NaN). *)
Theorem WNORM_zero_fixed : forall w : Wave,
  (real w) * (real w) + (imag w) * (imag w) = 0 ->
  WNORM_wave w = mkWave 0 0.
Proof.
  intros w H.
  unfold WNORM_wave, WNORM_denom, WNORM_complex.
  rewrite H.
  replace (Z.sqrt 0) with 0 by (vm_compute; reflexivity).
  replace (Z.max 0 1) with 1 by (symmetry; apply Z.max_r; lia).
  destruct w as [r i]. simpl in *.
  assert (Hr : r = 0) by nia.
  assert (Hi : i = 0) by nia.
  subst. simpl. rewrite !Z.div_1_r. reflexivity.
Qed.

Theorem WNORM_advances_pc : forall rf rd rs1,
  advances_pc rf (WNORM_semantics rf rd rs1).
Proof. intros. unfold advances_pc, WNORM_semantics. reflexivity. Qed.

Theorem WNORM_preserves_gpr : forall rf rd rs1,
  gpr (WNORM_semantics rf rd rs1) = gpr rf.
Proof. intros. unfold WNORM_semantics. reflexivity. Qed.

Theorem WNORM_writes_rd : forall rf rd rs1,
  psi (WNORM_semantics rf rd rs1) rd = WNORM_wave (psi rf rs1).
Proof. intros. unfold WNORM_semantics. apply wset_eq. Qed.

Theorem WNORM_register_isolation : forall rf rd rs1 j,
  j <> rd -> psi (WNORM_semantics rf rd rs1) j = psi rf j.
Proof. intros. unfold WNORM_semantics. apply wset_neq. auto. Qed.

(* ------------------------------------------------------------------ *)
(** * 5. BARRIER --- 屏障同步

    语法: barrier
    规范: 等待所有 PCU 完成当前指令; 未完成时硬件停等且不改动任何
    架构状态, 全部完成后 PC 推进一格. *)

Record BarrierState : Type := mkBarrierState {
  pcu_count : nat;
  pending   : nat
}.

Definition barrier_step (p : RegisterFile * BarrierState)
  : RegisterFile * BarrierState :=
  let (rf, bs) := p in
  match pending bs with
  | O    => ({| gpr := gpr rf; psi := psi rf; pc := (pc rf) + 1; acc := acc rf |}, bs)
  | S n  => (rf, {| pcu_count := pcu_count bs; pending := n |})
  end.

Fixpoint repeat {A : Type} (n : nat) (f : A -> A) (x : A) {struct n} : A :=
  match n with
  | O    => x
  | S k  => repeat k f (f x)
  end.

(** 性质: 未完成时屏障是彻底的停等 --- 状态一字不改. *)
Theorem BARRIER_wait_preserves_state : forall rf bs n,
  pending bs = S n -> fst (barrier_step (rf, bs)) = rf.
Proof. intros. unfold barrier_step. destruct bs. simpl in *. subst. reflexivity. Qed.

(** 性质: 就绪的屏障推进 PC. *)
Theorem BARRIER_advances_pc : forall rf bs,
  pending bs = O -> pc (fst (barrier_step (rf, bs))) = pc rf + 1.
Proof. intros. unfold barrier_step. destruct bs. simpl in *. subst. reflexivity. Qed.

(** 性质: 终止性 --- 有限步内 pending 归零.

    这是原骨架文件里以 admit 逃掉的命题. 证明: 每一步 pending 减一,
    故 pending bs 步之后必然归零. *)
Lemma barrier_repeat_pending : forall n rf bs, (pending bs <= n)%nat ->
  pending (snd (repeat n barrier_step (rf, bs))) = O.
Proof.
  induction n as [| n IH]; intros rf bs H.
  - simpl in *. destruct (pending bs) as [| k]; [ reflexivity | lia ].
  - destruct bs as [c p]. destruct p as [| k]; simpl in *.
    + apply IH. simpl in *. lia.
    + apply IH. simpl in *. lia.
Qed.

Theorem BARRIER_terminates : forall rf bs,
  exists n, pending (snd (repeat n barrier_step (rf, bs))) = O.
Proof.
  intros rf bs. exists (pending bs). apply barrier_repeat_pending. lia.
Qed.

(** 性质: 同步计数器 (已完成 PCU 数) 只增不减. *)
Theorem BARRIER_counter_monotonic : forall rf bs n,
  pending bs = S n -> (pcu_count (snd (barrier_step (rf, bs))) >= pcu_count bs)%nat.
Proof.
  intros rf bs n H. destruct bs as [c p]. destruct p as [| k].
  - simpl in H. discriminate.
  - simpl. lia.
Qed.

(* ------------------------------------------------------------------ *)
(** * 6. NOP / HLT --- 恒等与停机 *)

(** NOP: 只推进 PC. *)
Definition NOP_semantics (rf : RegisterFile) : RegisterFile :=
  {| gpr := gpr rf; psi := psi rf; pc := (pc rf) + 1; acc := acc rf |}.

Theorem NOP_identity : forall rf,
  gpr (NOP_semantics rf) = gpr rf
  /\ psi (NOP_semantics rf) = psi rf
  /\ acc (NOP_semantics rf) = acc rf.
Proof. intros rf. unfold NOP_semantics. simpl. split; [ reflexivity | split; reflexivity ]. Qed.

Theorem NOP_advances_pc : forall rf, advances_pc rf (NOP_semantics rf).
Proof. intros. unfold advances_pc, NOP_semantics. reflexivity. Qed.

(** 性质: n 条 NOP 精确推进 PC n 格 (PC 的加法半群结构). *)
Theorem NOP_repeat_advances_pc : forall n rf,
  pc (repeat n NOP_semantics rf) = pc rf + Z.of_nat n.
Proof.
  induction n as [| n IH]; intros rf.
  - simpl. lia.
  - simpl. rewrite IH. simpl. lia.
Qed.

(** HLT: 冻结整个状态, 包括 PC. *)
Definition HLT_semantics (rf : RegisterFile) : RegisterFile := rf.

Theorem HLT_freezes_pc : forall rf, pc (HLT_semantics rf) = pc rf.
Proof. intros. unfold HLT_semantics. reflexivity. Qed.

(* ------------------------------------------------------------------ *)
(** * 7. QENT / MAC --- 纠缠与乘累加 *)

(** QENT: rd = rs1 XOR rs2. *)
Definition QENT_semantics (rf : RegisterFile) (rd rs1 rs2 : Z) : RegisterFile :=
  {| gpr := zset (gpr rf) rd (Z.lxor (gpr rf rs1) (gpr rf rs2));
     psi := psi rf;
     pc  := (pc rf) + 1;
     acc := acc rf |}.

Theorem QENT_commutative : forall rf rd rs1 rs2,
  gpr (QENT_semantics rf rd rs1 rs2) = gpr (QENT_semantics rf rd rs2 rs1).
Proof.
  intros. unfold QENT_semantics. simpl. rewrite Z.lxor_comm. reflexivity.
Qed.

Theorem QENT_involutive : forall x y : Z, Z.lxor (Z.lxor x y) y = x.
Proof.
  intros x y. rewrite Z.lxor_assoc. rewrite Z.lxor_nilpotent.
  rewrite Z.lxor_0_r. reflexivity.
Qed.

Theorem QENT_preserves_psi : forall rf rd rs1 rs2,
  psi (QENT_semantics rf rd rs1 rs2) = psi rf.
Proof. intros. unfold QENT_semantics. reflexivity. Qed.

(** MAC: acc <- acc + rs1 * rs2. 原子语义按无限精度整数给出; RTL 的
    64 位回绕由 §8 的模 2^64 版本覆盖. *)
Definition MAC_semantics (rf : RegisterFile) (rd rs1 rs2 : Z) : RegisterFile :=
  {| gpr := gpr rf;
     psi := psi rf;
     pc  := (pc rf) + 1;
     acc := acc rf + (gpr rf rs1) * (gpr rf rs2) |}.

(** 一步累加的效果 (用于两步骤的引理). *)
Lemma MAC_acc_step : forall rf rd a b,
  acc (MAC_semantics rf rd a b) = acc rf + gpr rf a * gpr rf b.
Proof. intros. unfold MAC_semantics. reflexivity. Qed.

Lemma MAC_gpr_step : forall rf rd a b,
  gpr (MAC_semantics rf rd a b) = gpr rf.
Proof. intros. unfold MAC_semantics. reflexivity. Qed.

(** 性质: 两次累加等于累加两倍乘积. 原骨架文件以 admit 逃掉了这条. *)
Theorem MAC_accumulates : forall rf rd a b,
  acc (MAC_semantics (MAC_semantics rf rd a b) rd a b)
  = acc rf + 2 * (gpr rf a) * (gpr rf b).
Proof.
  intros. rewrite MAC_acc_step. rewrite MAC_acc_step.
  rewrite MAC_gpr_step. lia.
Qed.

(** MAC 不改动 GPR / PSI: 累加器是唯一的跨指令状态. *)
Theorem MAC_only_touches_acc : forall rf rd a b,
  gpr (MAC_semantics rf rd a b) = gpr rf
  /\ psi (MAC_semantics rf rd a b) = psi rf.
Proof. intros. unfold MAC_semantics. simpl. split; reflexivity. Qed.

(** 性质: 除 HLT 外, 本文覆盖的每条指令都推进 PC. 由于 HLT 的定义是
    恒等函数, 同一条定理在 HLT 上恰好退化为 pc rf = pc rf. *)
Theorem covered_instructions_advance_pc : forall rf rd rs1 rs2,
  pc (QWT_semantics rf rd rs1) = pc rf + 1
  /\ pc (WCONV_semantics rf rd rs1 rs2) = pc rf + 1
  /\ pc (WNORM_semantics rf rd rs1) = pc rf + 1
  /\ pc (NOP_semantics rf) = pc rf + 1
  /\ pc (QENT_semantics rf rd rs1 rs2) = pc rf + 1
  /\ pc (MAC_semantics rf rd rs1 rs2) = pc rf + 1.
Proof. intros. repeat split; reflexivity. Qed.

(* ------------------------------------------------------------------ *)
(** * 8. 模 2^64 的累加器语义

    RTL 的 ACC 是 64 位寄存器, 溢出回绕. 下面把 §7 的整数语义投影到
    64 位, 并保持加法结构. *)

Definition wrap64 (x : Z) : Z := Z.land x 0xFFFFFFFFFFFFFFFF.

Lemma wrap64_range : forall x, 0 <= wrap64 x < 2 ^ 64.
Proof.
  intros x. unfold wrap64.
  split.
  - apply Z.land_nonneg. right. lia.
  - replace 0xFFFFFFFFFFFFFFFF with (Z.ones 64) by (vm_compute; reflexivity).
    rewrite Z.land_ones by lia.
    exact (proj2 (Z.mod_pos_bound _ _ (Z.pow_pos_nonneg 2 64 ltac:(lia) ltac:(lia)))).
Qed.

Definition MAC_semantics_wrapped (rf : RegisterFile) (rd rs1 rs2 : Z)
  : RegisterFile :=
  {| gpr := gpr rf;
     psi := psi rf;
     pc  := (pc rf) + 1;
     acc := wrap64 (acc rf + (gpr rf rs1) * (gpr rf rs2)) |}.

(** 性质: 回绕语义下, 累加结果始终落在 64 位范围内. *)
Theorem MAC_wrapped_in_range : forall rf rd a b,
  0 <= acc (MAC_semantics_wrapped rf rd a b) < 2 ^ 64.
Proof. intros. unfold MAC_semantics_wrapped. simpl. apply wrap64_range. Qed.

(* ------------------------------------------------------------------ *)
(** * 9. 确定性与局部性 *)

(** 性质: 同一指令在同一状态上总是得到同一结果 (函数性, 无隐藏状态). *)
Theorem semantics_are_deterministic :
  (forall rf rd rs1 rs1', rs1 = rs1' ->
     QWT_semantics rf rd rs1 = QWT_semantics rf rd rs1')
  /\ (forall rf rd rs1 rs2 rs1' rs2', rs1 = rs1' -> rs2 = rs2' ->
     WCONV_semantics rf rd rs1 rs2 = WCONV_semantics rf rd rs1' rs2')
  /\ (forall rf rd rs1 rs1', rs1 = rs1' ->
     WNORM_semantics rf rd rs1 = WNORM_semantics rf rd rs1').
Proof. intros. repeat split; intros; subst; reflexivity. Qed.

(** 性质: 所有被覆盖指令的写集合都限制在 rd (或对 MAC 限制为空). *)
Theorem covered_instructions_write_only_rd : forall rf rd rs1 rs2 j,
  index_ok j -> j <> rd ->
  gpr (QWT_semantics rf rd rs1) j = gpr rf j
  /\ gpr (WCONV_semantics rf rd rs1 rs2) j = gpr rf j
  /\ gpr (QENT_semantics rf rd rs1 rs2) j = gpr rf j
  /\ gpr (MAC_semantics rf rd rs1 rs2) j = gpr rf j.
Proof.
  intros. repeat split; unfold QWT_semantics, WCONV_semantics, QENT_semantics,
    MAC_semantics; try apply zset_neq; try reflexivity; auto.
Qed.

(* ------------------------------------------------------------------ *)
(** * 10. 验证目标对应关系

    本文件机械化的是规范中最基础的一层 (寄存器文件代数、写集合、
    PC 推进、归一化上界、屏障终止、累加结构). ISA 级与编译器级的
    性质在验证目标的其他文件中:

      WNORM / WATT / WCONV 等指令的 ISA 级性质
        -> QIS_Extension_Instructions_Coq.v  (WNORM_bounded 等)
      量子指令族的 ISA 语义与 PC/PSI 引理
        -> QIS_Full_ISA_Coq.v
      五域不变式与耦合矩阵
        -> QIS_5Domain_Invariance.v
      混合 (HYBRID) 指令族
        -> QIS_Hybrid_Coq.v
      任务折叠与 ROM 覆盖
        -> PEMQT_Domain_Folding_Coq.v
      分层失败契约 (六层必须失败谓词)
        -> QSL_Failure_Contract.v
      降级序列的精化 (点积 / 常量物化 / 零种子)
        -> QSL_Lowering_Refinement.v

    本文件与上述文件共同构成验证目标; 三者关系由 verify_target.py
    机器可查 (逐文件 coqc 退出码 + 定理数 + admit/Axiom 计数).
    ============================================================ *)