(* ====================================================================== *)
(*  QIS_FSM_v4.v - the 12-work-state FSM_5D, generated from the RTL        *)
(*                                                                           *)
(*  Source of truth: runs/fsm/fsm.json, produced by                          *)
(*  tools/n8/fsm_extract.py from qis_fsm_5d_pipelined.v.  Do not edit by      *)
(*  hand: regenerate with `python tools/n8/gen_fsm_coq.py`.                   *)
(*                                                                           *)
(*  Proved here: the round has 12 distinct work states, the next-state map is *)
(*  a 12-cycle with no self loops, the 4/8 stage split holds, every state is  *)
(*  reached within one round from any start, and the P->E->M->Q->Th coupling  *)
(*  chain appears in that order.                                              *)
(* ====================================================================== *)

Require Import Coq.Lists.List.
Require Import Coq.Arith.Arith.
Require Import Coq.Bool.Bool.
Import ListNotations.

(* states, in RTL work order *)
Inductive St : Type :=
| P_ABSORB
| E_TUNNEL
| M_VCMA
| Q_INIT
| TH_MEASURE
| P_TO_E
| E_TO_M
| M_TO_Q
| Q_TO_TH
| TH_TO_P
| COUPLE
| CHECKPOINT.

Definition all_states : list St := [P_ABSORB; E_TUNNEL; M_VCMA; Q_INIT; TH_MEASURE; P_TO_E; E_TO_M; M_TO_Q; Q_TO_TH; TH_TO_P; COUPLE; CHECKPOINT].

Definition next (s : St) : St :=
  match s with
  | P_ABSORB => E_TUNNEL
  | E_TUNNEL => M_VCMA
  | M_VCMA => Q_INIT
  | Q_INIT => TH_MEASURE
  | TH_MEASURE => P_TO_E
  | P_TO_E => E_TO_M
  | E_TO_M => M_TO_Q
  | M_TO_Q => Q_TO_TH
  | Q_TO_TH => TH_TO_P
  | TH_TO_P => COUPLE
  | COUPLE => CHECKPOINT
  | CHECKPOINT => P_ABSORB
  end.

(* decidable helpers (proofs below are by computation) *)
Definition St_eqb (a b : St) : bool :=
  match a, b with
  | P_ABSORB, P_ABSORB => true
  | E_TUNNEL, E_TUNNEL => true
  | M_VCMA, M_VCMA => true
  | Q_INIT, Q_INIT => true
  | TH_MEASURE, TH_MEASURE => true
  | P_TO_E, P_TO_E => true
  | E_TO_M, E_TO_M => true
  | M_TO_Q, M_TO_Q => true
  | Q_TO_TH, Q_TO_TH => true
  | TH_TO_P, TH_TO_P => true
  | COUPLE, COUPLE => true
  | CHECKPOINT, CHECKPOINT => true
  | _, _ => false
  end.

Fixpoint containsb (x : St) (l : list St) : bool :=
  match l with
  | [] => false
  | y :: ys => St_eqb x y || containsb x ys
  end.

Fixpoint nodupb (l : list St) : bool :=
  match l with
  | [] => true
  | x :: xs => negb (containsb x xs) && nodupb xs
  end.

Definition orbit (s : St) (n : nat) : list St :=
  map (fun k => Nat.iter k next s) (seq 0 n).

Definition is_stage0 (s : St) : bool :=
  match s with P_ABSORB | E_TUNNEL | M_VCMA | Q_INIT => true | _ => false end.

(* 1. the round has twelve work states *)
Lemma fsm_count_12 : length all_states = 12.
Proof. reflexivity. Qed.

(* 2. no state is its own successor *)
Lemma fsm_no_self : forall s, next s <> s.
Proof. destruct s; discriminate. Qed.

(* 3. the successor map is a 12-cycle *)
Lemma fsm_cycle_12 : forall s, Nat.iter 12 next s = s.
Proof. destruct s; reflexivity. Qed.

(* 4. one round visits twelve distinct states *)
Lemma fsm_orbit_len : forall s, length (orbit s 12) = 12.
Proof. destruct s; reflexivity. Qed.

Lemma fsm_orbit_nodup : forall s, nodupb (orbit s 12) = true.
Proof. destruct s; vm_compute; reflexivity. Qed.

(* 5. every state is reached within one round from any start *)
Lemma fsm_orbit_contains_all :
  forall s x, containsb x (orbit s 12) = true.
Proof. destruct s; destruct x; vm_compute; reflexivity. Qed.

(* 6. the 4/8 split of the (4+8) two-stage pipeline *)
Definition count_stage0 (l : list St) : nat :=
  length (filter is_stage0 l).

Lemma fsm_split_4_8 : count_stage0 all_states = 4 /\
                      length all_states - count_stage0 all_states = 8.
Proof. vm_compute. split; reflexivity. Qed.

(* 7. the coupling chain appears in the stated order *)
Lemma fsm_coupling_order :
  next P_TO_E = E_TO_M /\ next E_TO_M = M_TO_Q /\
  next M_TO_Q = Q_TO_TH /\ next Q_TO_TH = TH_TO_P.
Proof. repeat split; reflexivity. Qed.

(* 8. printed assumptions *)
Print Assumptions fsm_count_12.
Print Assumptions fsm_cycle_12.
Print Assumptions fsm_split_4_8.
Print Assumptions fsm_coupling_order.
