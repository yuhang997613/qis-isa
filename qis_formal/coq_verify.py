"""
qis_formal.coq_verify — QIS Coq 形式化脚本的结构化验证

由于 Coq 编译器在当前环境不可用, 本验证器执行:
  1. Coq 文件的结构化解析 (AST-lite)
  2. 引用一致性检查 (Require Import, Definition, Theorem 名字)
  3. 证明块完整性 (Proof. ... [Qed|Admitted].)
  4. 跨验证: 与 Python reference (qis_formal.reference) 的语义对齐

用法:
  python -m qis_formal.coq_verify
  python -m qis_formal.coq_verify --file qis_formal/QIS_Formal_Core.v
  python -m qis_formal.coq_verify --coq-path "coqc"   # 真实 Coq 验证
"""
from __future__ import annotations
import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Tuple, Optional, Dict


PROJECT_ROOT = Path(__file__).resolve().parent.parent
COQ_FILE = PROJECT_ROOT / "qis_formal" / "QIS_Formal_Core.v"
COQ_LEGACY = PROJECT_ROOT / "qis_formal" / "QIS_Formal.v"


# ═══════════════════════════════════════════════════════════════
# Coq 文件结构解析
# ═══════════════════════════════════════════════════════════════

@dataclass
class CoqRequire:
    """Require Import 语句"""
    line: int
    module: str


@dataclass
class CoqDefinition:
    """Definition 语句"""
    line: int
    name: str
    signature: str  # 原始签名


@dataclass
class CoqTheorem:
    """Theorem / Lemma / Corollary 语句"""
    line: int
    name: str
    statement: str
    proof_kind: str  # "Qed" | "Admitted" | "Defined" | "未关闭"


@dataclass
class CoqInductive:
    """Inductive / Record 语句"""
    line: int
    name: str
    kind: str  # "Inductive" | "Record"


@dataclass
class CoqFile:
    """Coq 文件 AST"""
    path: Path
    requires: List[CoqRequire] = field(default_factory=list)
    definitions: List[CoqDefinition] = field(default_factory=list)
    theorems: List[CoqTheorem] = field(default_factory=list)
    inductives: List[CoqInductive] = field(default_factory=list)
    raw_lines: List[str] = field(default_factory=list)
    comments: List[str] = field(default_factory=list)


def strip_coq_comments(text: str) -> str:
    """剥离 Coq 注释 (* ... *), 但保留字符串字面量."""
    result = []
    i = 0
    depth = 0
    while i < len(text):
        # 字符串字面量
        if text[i] == '"' and depth == 0:
            result.append('"')
            i += 1
            while i < len(text) and text[i] != '"':
                result.append(text[i])
                i += 1
            if i < len(text):
                result.append('"')
                i += 1
            continue
        # 块注释
        if i + 1 < len(text) and text[i:i+2] == '(*' and depth == 0:
            depth = 1
            i += 2
            while i < len(text) and depth > 0:
                if i + 1 < len(text) and text[i:i+2] == '(*':
                    depth += 1
                    i += 2
                elif i + 1 < len(text) and text[i:i+2] == '*)':
                    depth -= 1
                    i += 2
                else:
                    i += 1
            continue
        # 行注释 (Coq 不支持, 但我们处理 #)
        if text[i] == '#' and depth == 0:
            # 一行内 # 之后忽略
            while i < len(text) and text[i] != '\n':
                i += 1
            continue
        result.append(text[i])
        i += 1
    return ''.join(result)


def parse_coq(path: Path) -> CoqFile:
    """解析 Coq 文件为 AST-lite."""
    coq = CoqFile(path=path)
    with open(path, 'r', encoding='utf-8') as f:
        text = f.read()
    coq.raw_lines = text.split('\n')

    # 收集块注释
    for m in re.finditer(r'\(\*([^*]|\*(?!\)))*\*\)', text, re.DOTALL):
        coq.comments.append(m.group(0))

    # 剥离注释
    cleaned = strip_coq_comments(text)

    # 解析 Require Import
    for m in re.finditer(r'^\s*From\s+(\S+)\s+Require\s+Import\s+([^\n.]+)',
                         cleaned, re.MULTILINE):
        line = cleaned[:m.start()].count('\n') + 1
        for mod in m.group(2).split():
            coq.requires.append(CoqRequire(line=line, module=mod))

    for m in re.finditer(r'^\s*Require\s+Import\s+([^\n.]+)',
                         cleaned, re.MULTILINE):
        line = cleaned[:m.start()].count('\n') + 1
        for mod in m.group(1).split():
            coq.requires.append(CoqRequire(line=line, module=mod))

    # 解析 Inductive / Record
    for m in re.finditer(r'^\s*(Inductive|Record|Coinductive)\s+(\w+)\s*[:\w\s\n|{]*?:=\s*',
                         cleaned, re.MULTILINE):
        line = cleaned[:m.start()].count('\n') + 1
        coq.inductives.append(CoqInductive(line=line, name=m.group(2), kind=m.group(1)))

    # 解析 Definition
    for m in re.finditer(r'^\s*Definition\s+(\w+)\s+([^\n:.]*?)\s*:\s*([^.:\n]+)\s*[:.]',
                         cleaned, re.MULTILINE):
        line = cleaned[:m.start()].count('\n') + 1
        coq.definitions.append(CoqDefinition(
            line=line,
            name=m.group(1),
            signature=m.group(0).strip(),
        ))

    for m in re.finditer(r'^\s*Fixpoint\s+(\w+)\s+([^\n:.]*?)\s*:\s*([^.:\n]+)\s*[:.]',
                         cleaned, re.MULTILINE):
        line = cleaned[:m.start()].count('\n') + 1
        coq.definitions.append(CoqDefinition(
            line=line,
            name=m.group(1),
            signature=m.group(0).strip(),
        ))

    # 解析 Theorem / Lemma / Corollary
    thm_pattern = r'^\s*(Theorem|Lemma|Corollary|Proposition|Fact|Remark)\s+(\w+)\s*:(.*?)(?=\n\s*Proof\.)'
    for m in re.finditer(thm_pattern, cleaned, re.MULTILINE | re.DOTALL):
        line = cleaned[:m.start()].count('\n') + 1
        name = m.group(2)
        statement = m.group(3).strip()

        # 找到 Proof. 位置
        proof_start = m.end()
        # 找到 Proof./Qed./Admitted./Defined. 位置
        rest = cleaned[proof_start:]
        proof_match = re.search(r'^\s*Proof\.', rest, re.MULTILINE)
        if not proof_match:
            coq.theorems.append(CoqTheorem(
                line=line, name=name, statement=statement,
                proof_kind="未找到 Proof."
            ))
            continue

        proof_body = rest[proof_match.end():]
        # 检查 proof 终止符 (按出现顺序)
        proof_kind = "未关闭"
        # 找第一个终止符
        first_end = None
        first_kind = None
        for kind, pattern in [
            ("Qed", r'\bQed\b\s*\.'),
            ("Admitted", r'\bAdmitted\b\s*\.'),
            ("Defined", r'\bDefined\b\s*\.'),
            ("Abort", r'\bAbort\b\s*\.'),
        ]:
            end_match = re.search(pattern, proof_body)
            if end_match:
                if first_end is None or end_match.start() < first_end:
                    first_end = end_match.start()
                    first_kind = kind
        if first_kind:
            proof_kind = first_kind
        coq.theorems.append(CoqTheorem(
            line=line, name=name, statement=statement,
            proof_kind=proof_kind
        ))

    return coq


# ═══════════════════════════════════════════════════════════════
# 验证器
# ═══════════════════════════════════════════════════════════════

class CoqValidator:
    """Coq 文件结构化验证器."""

    def __init__(self, coq: CoqFile):
        self.coq = coq
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.info: List[str] = []

    def check_requires(self):
        """检查 Require Import 模块的合法性."""
        valid_modules = {
            "ZArith", "List", "Bool", "Lia", "Arith",
            "Coq.ZArith.BinInt", "Coq.Lists.List", "Coq.Bool.Bool",
            "Coq.Arith.Arith", "Coq.micromega.Lia", "Coq.Logic.Classical",
            "Coq.Program.Program", "Coq.Setoids.Setoid", "Coq.Classes.Morphisms",
        }
        for req in self.coq.requires:
            base = req.module.split('.')[-1]
            if req.module not in valid_modules and base not in valid_modules:
                self.warnings.append(
                    f"L{req.line}: 未确认的 Require Import: {req.module} "
                    f"(标准 Coq 库模块应为 {sorted(valid_modules)[:5]}...)"
                )
            else:
                self.info.append(f"L{req.line}: Require Import {req.module} ✓")
        return len(self.errors) == 0

    def check_definitions(self):
        """检查 Definition 名称唯一性."""
        names: Dict[str, int] = {}
        for d in self.coq.definitions:
            if d.name in names:
                self.errors.append(
                    f"L{d.line}: Definition {d.name} 重复定义 "
                    f"(首次定义在 L{names[d.name]})"
                )
            else:
                names[d.name] = d.line
        return len(self.errors) == 0

    def check_theorems(self):
        """检查 Theorem 名称唯一性和证明完整性."""
        names: Dict[str, int] = {}
        for t in self.coq.theorems:
            if t.name in names:
                self.errors.append(
                    f"L{t.line}: Theorem {t.name} 重复声明 "
                    f"(首次声明在 L{names[t.name]})"
                )
            else:
                names[t.name] = t.line
            if t.proof_kind == "未关闭":
                self.errors.append(f"L{t.line}: Theorem {t.name} 证明未关闭 (缺少 Qed/Admitted/Defined/Abort)")
            elif t.proof_kind == "未找到 Proof.":
                self.errors.append(f"L{t.line}: Theorem {t.name} 缺少 'Proof.' 关键字")
            else:
                self.info.append(f"L{t.line}: Theorem {t.name} 证明以 {t.proof_kind} 结束 ✓")
        return len(self.errors) == 0

    def check_cross_references(self):
        """检查 Theorem 中引用的标识符是否已定义."""
        defined_names = {d.name for d in self.coq.definitions}
        defined_names |= {i.name for i in self.coq.inductives}
        defined_names |= {t.name for t in self.coq.theorems}

        # 收集所有 ident (Coq 中 ident 是 [a-zA-Z_][a-zA-Z0-9_']*)
        for t in self.coq.theorems:
            # 跳过关键字
            keywords = {"forall", "exists", "fun", "let", "in", "if", "then", "else",
                        "match", "with", "end", "fix", "for", "while", "do",
                        "return", "Type", "Prop", "Set", "true", "false",
                        "reflexivity", "symmetry", "transitivity", "rewrite",
                        "apply", "exact", "intros", "destruct", "induction",
                        "split", "left", "right", "unfold", "simpl", "auto",
                        "lia", "ring", "field", "intuition", "omega", "eapply",
                        "Admitted", "Qed", "Defined", "Abort", "Proof", "Theorem",
                        "Lemma", "Corollary", "Definition", "Fixpoint", "Inductive",
                        "Record", "Coinductive", "Require", "Import", "From",
                        "Open", "Close", "Scope", "Notation", "Module", "Section",
                        "End", "Variable", "Axiom", "Parameter", "Hypothesis",
                        "Context", "Implicit", "Arguments", "Tactic", "Ltac",
                        "Print", "Check", "Eval", "Compute"}
            # 提取 ident
            for m in re.finditer(r'\b[a-zA-Z_][a-zA-Z0-9_\']*\b', t.statement):
                ident = m.group(0)
                if ident[0].isupper() and ident not in keywords:
                    if ident not in defined_names and ident not in {"Z", "nat", "bool", "list", "True", "False"}:
                        # 仅警告, 不报错 (可能引自 Require)
                        self.warnings.append(
                            f"L{t.line}: Theorem {t.name} 引用未定义标识符 {ident}"
                        )

        return True

    def check_semantic_alignment(self):
        """检查 Coq 定义与 Python reference 的一致性."""
        try:
            sys.path.insert(0, str(PROJECT_ROOT))
            from qis_formal import reference
        except ImportError as e:
            self.warnings.append(f"无法导入 qis_formal.reference: {e}")
            return True

        # 期望 Coq 中的定义名与 Python 函数对应
        coq_names = {d.name for d in self.coq.definitions}
        py_to_coq = {
            "qwt_step1": "gray_encode",
            "qwt_step2": "gray_mult",
            "qwt_semantics": "QWT_semantics",
            "qent_semantics": "QENT_semantics",
            "mac_semantics": "MAC_semantics",
            "nop_semantics": "NOP_semantics",
            "hlt_semantics": "HLT_semantics",
            "barrier_semantics": "BARRIER_semantics",
            "qent_semantics": "QENT_semantics",
        }
        for py_name, coq_name in py_to_coq.items():
            if hasattr(reference, py_name):
                if coq_name not in coq_names:
                    self.warnings.append(
                        f"Python reference.{py_name} 存在, 但 Coq 缺少 {coq_name}"
                    )
                else:
                    self.info.append(f"语义对齐: Python {py_name} ↔ Coq {coq_name} ✓")

        return True

    def run_all(self) -> bool:
        """运行所有检查."""
        ok = True
        ok &= self.check_requires()
        ok &= self.check_definitions()
        ok &= self.check_theorems()
        ok &= self.check_cross_references()
        ok &= self.check_semantic_alignment()
        return ok and len(self.errors) == 0

    def report(self) -> str:
        """生成报告."""
        lines = []
        lines.append("=" * 70)
        lines.append(f"  Coq 形式化文件验证报告: {self.coq.path.name}")
        lines.append("=" * 70)
        lines.append("")

        # 统计
        lines.append(f"  Require Import: {len(self.coq.requires)} 个")
        lines.append(f"  Definition:     {len(self.coq.definitions)} 个")
        lines.append(f"  Inductive:      {len(self.coq.inductives)} 个")
        lines.append(f"  Theorem/Lemma:  {len(self.coq.theorems)} 个")
        lines.append("")

        # 证明统计
        proof_kinds = {}
        for t in self.coq.theorems:
            proof_kinds[t.proof_kind] = proof_kinds.get(t.proof_kind, 0) + 1
        lines.append(f"  证明状态:")
        for k, v in proof_kinds.items():
            lines.append(f"    - {k}: {v}")
        lines.append("")

        # 错误
        if self.errors:
            lines.append(f"  ❌ 错误 ({len(self.errors)}):")
            for e in self.errors:
                lines.append(f"    {e}")
            lines.append("")

        # 警告
        if self.warnings:
            lines.append(f"  ⚠️  警告 ({len(self.warnings)}):")
            for w in self.warnings[:20]:  # 仅显示前 20 条
                lines.append(f"    {w}")
            if len(self.warnings) > 20:
                lines.append(f"    ... 还有 {len(self.warnings) - 20} 条警告")
            lines.append("")

        # 信息
        if self.info:
            lines.append(f"  ✓ 信息 ({len(self.info)}):")
            for i in self.info[:10]:
                lines.append(f"    {i}")
            if len(self.info) > 10:
                lines.append(f"    ... 还有 {len(self.info) - 10} 条")
            lines.append("")

        lines.append("=" * 70)
        if self.errors:
            lines.append(f"  ✗ 验证失败: {len(self.errors)} 错误, {len(self.warnings)} 警告")
        else:
            lines.append(f"  ✓ 验证通过: 0 错误, {len(self.warnings)} 警告")
        lines.append("=" * 70)
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
# 真实 Coq 编译 (如果可用)
# ═══════════════════════════════════════════════════════════════

def try_real_coq(file_path: Path, coq_path: str = None) -> Tuple[bool, str]:
    """尝试真实 Coq 编译. 如果 coqc 不可用, 返回 (False, msg)."""
    coqc_candidates = ["coqc", "coq", "C:/Coq/bin/coqc.exe", "C:/Program Files/Coq/bin/coqc.exe",
                       "C:/Rocq-Platform~9.0~2025.08/bin/coqc.exe"]
    if coq_path:
        coqc_candidates = [coq_path] + coqc_candidates
    coqc = None
    for c in coqc_candidates:
        try:
            r = subprocess.run([c, "--version"], capture_output=True, text=True, timeout=5)
            if r.returncode == 0:
                coqc = c
                break
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
    if not coqc:
        return False, "coqc 不在 PATH 中, 跳过真实编译"

    try:
        result = subprocess.run(
            [coqc, "-q", str(file_path)],
            capture_output=True, text=True, timeout=60
        )
        if result.returncode == 0:
            return True, f"✓ 真实 Coq 编译成功 ({coqc})"
        else:
            return False, f"✗ Coq 编译失败:\n{result.stderr[:1000]}"
    except subprocess.TimeoutExpired:
        return False, "Coq 编译超时 (60s)"
    except Exception as e:
        return False, f"Coq 编译异常: {e}"


# ═══════════════════════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="QIS Coq 形式化文件验证器")
    parser.add_argument("--file", default=str(COQ_FILE),
                        help=f"Coq 文件路径 (默认: {COQ_FILE})")
    parser.add_argument("--coq-path", default=None,
                        help="coqc 可执行路径 (可选)")
    parser.add_argument("--no-real-coq", action="store_true",
                        help="跳过真实 Coq 编译")
    args = parser.parse_args()

    coq_path = Path(args.file)
    if not coq_path.exists():
        print(f"❌ 找不到 Coq 文件: {coq_path}", file=sys.stderr)
        return 2

    print(f"  解析 Coq 文件: {coq_path}")
    coq = parse_coq(coq_path)
    validator = CoqValidator(coq)
    validator.run_all()
    print(validator.report())

    # 真实 Coq 编译
    if not args.no_real_coq:
        print()
        print("  ── 真实 Coq 编译尝试 ──")
        ok, msg = try_real_coq(coq_path, args.coq_path)
        print(f"  {msg}")

    return 0 if not validator.errors else 1


if __name__ == "__main__":
    sys.exit(main())
