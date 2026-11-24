#!/usr/bin/env python3
"""verify_target.py - QSL 形式化验证目标的机器可查证据.

对 qis_formal/ 下的 6 个目标文件逐一:
  * 用本地 Rocq (coqc) 真编译, 记录退出码
  * 统计 Theorem/Lemma 声明数 (先剥离 Coq 注释, 避免把文档里的
    "0 admitted" 字样误判为证明空洞 -- 这正是本仓审计发现的计数器缺陷)
  * 统计真实的 admit 策略 / Admitted 命令 / Axiom / Parameter
  * 记录 sha256
输出 VERIFIED_TARGET.json, 供论文与 artifact 评测直接引用.
"""
import hashlib, json, os, re, subprocess

ROOT = os.path.dirname(os.path.abspath(__file__))
COQC = os.environ.get("COQC", r"C:\Rocq-Platform~9.0~2025.08\bin\coqc.exe")
TARGET = ["QIS_Formal_Core.v", "QIS_Full_ISA_Coq.v", "QIS_Extension_Instructions_Coq.v",
          "QIS_5Domain_Invariance.v", "QIS_Hybrid_Coq.v", "QIS_Energy_Budget.v", "QIS_Contract_Predicates.v", "QIS_Qext_Semantics.v",     "PEMQT_Domain_Folding_Coq.v",
          # 本轮新增: 分层失败契约的机械化 + 降级序列的精化证明
          "QSL_Failure_Contract.v", "QSL_Lowering_Refinement.v",
          # 本轮新增: 文本规范本身机械化 (原为不可编译的骨架, 含 admit/伪公理)
          os.path.join("spec", "QIS_Formal_text_spec.v")]

def strip_comments(text):
    out, depth, i = [], 0, 0
    while i < len(text):
        if text.startswith("(*", i):
            depth += 1; i += 2; continue
        if text.startswith("*)", i) and depth:
            depth -= 1; i += 2; continue
        if depth == 0:
            out.append(text[i])
        i += 1
    return "".join(out)

def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]

rows, tot_t, tot_a, tot_ax, ok = [], 0, 0, 0, 0
for f in TARGET:
    p = os.path.join(ROOT, f)
    if not os.path.exists(p):
        rows.append({"file": f, "status": "MISSING"}); continue
    r = subprocess.run([COQC, "-q", f], cwd=ROOT, capture_output=True, text=True, timeout=1800)
    code = strip_comments(open(p, encoding="utf-8").read())
    thm = len(re.findall(r"^\s*(?:Theorem|Lemma|Corollary|Proposition)\s", code, re.M))
    adm = len(re.findall(r"^\s*(?:admit|Admitted)\b", code, re.M))
    ax  = len(re.findall(r"^\s*(?:Axiom|Parameter|Conjecture)\s", code, re.M))
    qed = len(re.findall(r"^\s*Qed\.", code, re.M))
    tot_t += thm; tot_a += adm; tot_ax += ax; ok += (r.returncode == 0)
    rows.append({"file": f, "compiles": r.returncode == 0, "theorems_lemmas": thm,
                 "qed_closures": qed, "admit_sites": adm, "axioms": ax,
                 "sha256_16": sha(p)})

ver = subprocess.run([COQC, "--version"], capture_output=True, text=True).stdout.strip().splitlines()[:1]
res = {"rocq_version": ver, "target_files": rows, "files_compiling": ok, "files_total": len(TARGET),
       "theorems_lemmas_total": tot_t, "admit_sites_total": tot_a, "axioms_total": tot_ax,
       "note": "comment text is stripped before counting; earlier naive counter reported 2 phantom admits from the phrase '0 admitted' in documentation comments",
       "claim": "verified target = the %d files above; every number machine-checked by this script" % len(TARGET)}
json.dump(res, open(os.path.join(ROOT, "VERIFIED_TARGET.json"), "w"), indent=2, ensure_ascii=False)
print(json.dumps({k: res[k] for k in ("rocq_version","files_compiling","files_total","theorems_lemmas_total","admit_sites_total","axioms_total")}, indent=2, ensure_ascii=False))
for r_ in rows:
    print(" ", r_["file"], "|", "PASS" if r_.get("compiles") else "FAIL", "| thm", r_.get("theorems_lemmas"), "| qed", r_.get("qed_closures"), "| admit", r_.get("admit_sites"), "| ax", r_.get("axioms"))
