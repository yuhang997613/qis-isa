# -*- coding: utf-8 -*-
"""
WRL v1 · 配方语言编译器原型 (wrl_compiler.py)
==============================================
定位：WAP-OS L3 配方引擎（11 章）的可运行语法原型。
架构对齐 qsl_compiler.py：Phase 化 + dataclass AST + 纯标准库（Python 3.8+）。

语言文法（对应 11 章 §3.2 示例）：
  program  := 'JOB' IDENT '{' decl* step* accept? '}'
  decl     := 'WAFER' IDENT '=' value ';' | 'CHAMBER' IDENT ';'
  step     := 'STEP' NUMBER IDENT '{' param* '}'
  param    := IDENT '=' value ';'
  value    := PLUSMINUS? NUMBER UNIT? | IDENT
  accept   := 'ACCEPT' '{' cond* '}'
  cond     := IDENT OP value ';'      (OP: <= >= < > =)

流水线：
  Phase 0  单位/腔体/工艺窗口注册表
  Phase 1  词法分析（注释/±/复合单位/标识符）
  Phase 2  语法分析 → AST
  Phase 3  语义校验（腔体·参数窗口·步骤顺序·ACCEPT 断言·量测可实现性）
  Phase 4  数字孪生预演（固定种子蒙特卡洛：预测指标 + ACCEPT 通过率）
  Phase 5  发射（JSON runcard + 预演摘要）

用法：
  python wrl_compiler.py scripts/wrl_recipes/c04_mtj_pillar.wrl [--out outputs/wrl_compiled]
"""

from __future__ import annotations

import json
import math
import random
import re
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Phase 0 · 注册表
# ---------------------------------------------------------------------------

CHAMBERS: Dict[str, str] = {
    "CH-Q": "量子势垒腔（ALD/2D外延/ALE, UHV 1e-8）",
    "CH-M": "磁器件腔（MTJ溅射/磁场退火/IBE/ALE）",
    "CH-O": "光子器件腔（Ge外延/波导刻蚀）",
    "CH-T": "热器件腔（微流道 DRIE/密封）",
    "CH-E": "电逻辑腔（高k ALD/ICP-RIE/Cu ECD）",
    "CH-L": "光刻模块（193i 定制 stepper）",
    "CH-B": "电子束直写（冷场发射）",
    "CH-MET": "量测模块（CD-SEM/OCD/AFM）",
    "CH-TH": "热处理腔（RTP/钉扎退火）",
    "CH-GAS": "气柜（MFC/前驱体输送）",
}

WAFER_TYPES = {"300mm", "200mm", "150mm"}

# 每腔允许的步骤（严格校验）
CHAMBER_STEPS: Dict[str, set] = {
    "CH-M": {"HARDMASK_ETCH", "IBE_MAIN", "ALE_FINISH", "SPUTTER_REF", "SPUTTER_FREE", "ALD_MGO", "ANNEAL_MAGNETIC"},
    "CH-Q": {"ALD_MGO", "ALD_AL2O3", "ALE_FINISH", "ANNEAL_VACUUM"},
    "CH-L": {"EXPOSE", "PEB", "DEVELOP"},
    "CH-E": {"ALD_HFO2", "ICP_ETCH", "ECD_CU", "CMP_FLAT"},
    "CH-O": {"EPI_GE", "WG_ETCH", "GRATING_ETCH"},
    "CH-T": {"DRIE_MICROCHANNEL", "SEAL_ALD"},
    "CH-TH": {"RTP_ANNEAL", "MAGNETIC_ANNEAL"},
    "CH-B": {"EBDW_WRITE"},
    "CH-MET": {"MEASURE_CD", "MEASURE_OVERLAY"},
}

# 数值参数工艺窗口（超出=错误；距边缘≤15%=警告）
PARAM_WINDOWS: Dict[str, Dict[str, Tuple[float, float]]] = {
    "energy": (100.0, 600.0),        # V（IBE）
    "angle": (0.0, 15.0),            # deg
    "bias": (50.0, 300.0),           # W（ICP 偏压）
    "cycles": (1, 1000),
    "temperature": (20.0, 450.0),   # °C（含室温溅射）
    "field": (1.0, 2.0),             # kOe
    "dose": (20.0, 50.0),            # mJ/cm2
    "focus": (-0.5, 0.5),            # um
    "target": (0.1, 5.0),            # nm（目标厚度）
    "pressure": (0.1, 20.0),         # Torr
}

# 每步骤允许的参数（严格校验）
STEP_PARAMS: Dict[str, set] = {
    "HARDMASK_ETCH": {"chemistry", "bias"},
    "IBE_MAIN": {"energy", "angle", "endpoint"},
    "ALE_FINISH": {"cycles", "mod", "remove"},
    "ALD_MGO": {"cycles", "temperature", "target", "chemistry"},
    "ALD_AL2O3": {"cycles", "temperature"},
    "SPUTTER_REF": {"temperature"},
    "SPUTTER_FREE": {"temperature"},
    "ANNEAL_MAGNETIC": {"temperature", "field"},
    "ANNEAL_VACUUM": {"temperature"},
    "EXPOSE": {"dose", "focus"},
    "PEB": {"temperature"},
    "DEVELOP": {"chemistry"},
}

# 数字孪生支持的指标（ACCEPT 只能引用这些；否则警告）
KNOWN_METRICS = {
    "cd_3s", "cd", "overlay", "thickness", "coverage", "tmr", "tmr_retain",
    "sidewall_damage", "remaining", "uniformity",
}

# ACCEPT 指标名 → 数字孪生状态键 别名映射
METRIC_ALIAS = {
    "cd": "cd_nm", "overlay": "overlay_nm", "thickness": "thickness_nm",
    "coverage": "coverage_pct", "tmr": "tmr_pct", "tmr_retain": "tmr_retain",
    "sidewall_damage": "sidewall_damage_nm", "remaining": "remaining_nm",
    "cd_3s": "cd_3s",
}

# ---------------------------------------------------------------------------
# Phase 1 · 词法分析
# ---------------------------------------------------------------------------

@dataclass
class Token:
    kind: str          # IDENT NUMBER UNIT OP PLUSMINUS LBRACE RBRACE SEMI EQ KEYWORD
    text: str
    line: int
    col: int
    value: Optional[float] = None


KEYWORDS = {"JOB", "WAFER", "CHAMBER", "STEP", "ACCEPT"}
OP_CHARS = {"<=", ">=", "<", ">", "="}

_NUM_RE = re.compile(r"[+-]?\d+(?:\.\d+)?")
_UNIT_RE = re.compile(r"[A-Za-zμ°/%0-9]+")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_\-/.]*")


class Lexer:
    def __init__(self, text: str):
        self.text = text
        self.pos = 0
        self.line = 1
        self.col = 1
        self.tokens: List[Token] = []

    def _advance(self, n: int = 1) -> str:
        s = self.text[self.pos:self.pos + n]
        for ch in s:
            if ch == "\n":
                self.line += 1
                self.col = 1
            else:
                self.col += 1
        self.pos += n
        return s

    def _peek(self, n: int = 1) -> str:
        return self.text[self.pos:self.pos + n]

    def _skip_ws_comments(self) -> None:
        while self.pos < len(self.text):
            ch = self._peek()
            if ch in " \t\r\n":
                self._advance()
            elif ch == "/" and self._peek(2) == "//":
                while self.pos < len(self.text) and self._peek() != "\n":
                    self._advance()
            elif ch == "/" and self._peek(2) == "/*":
                self._advance(2)
                while self.pos < len(self.text) and self._peek(2) != "*/":
                    self._advance()
                self._advance(2)
            else:
                break

    def tokenize(self) -> List[Token]:
        while self.pos < len(self.text):
            self._skip_ws_comments()
            if self.pos >= len(self.text):
                break
            line, col = self.line, self.col
            ch = self._peek()
            two = self._peek(2)
            if two in OP_CHARS:
                self.tokens.append(Token("OP", two, line, col))
                self._advance(2)
            elif ch in "<>=":
                self.tokens.append(Token("OP", ch, line, col))
                self._advance()
            elif ch == "±":
                self.tokens.append(Token("PLUSMINUS", ch, line, col))
                self._advance()
            elif ch == "{":
                self.tokens.append(Token("LBRACE", ch, line, col)); self._advance()
            elif ch == "}":
                self.tokens.append(Token("RBRACE", ch, line, col)); self._advance()
            elif ch == ";":
                self.tokens.append(Token("SEMI", ch, line, col)); self._advance()
            elif ch.isdigit() or (ch in "+-" and self._peek(2)[1].isdigit()):
                m = _NUM_RE.match(self.text, self.pos)
                tok = Token("NUMBER", m.group(0), line, col, float(m.group(0)))
                self.tokens.append(tok)
                self._advance(len(m.group(0)))
                # 复合单位（紧邻数字，无空格）：nm / % / mJ/cm2 / deg ...
                um = _UNIT_RE.match(self.text, self.pos)
                if um and um.group(0) and not um.group(0)[0].isspace():
                    self.tokens.append(Token("UNIT", um.group(0), line, col))
                    self._advance(len(um.group(0)))
            else:
                m = _IDENT_RE.match(self.text, self.pos)
                if m:
                    txt = m.group(0)
                    kind = "KEYWORD" if txt in KEYWORDS else "IDENT"
                    self.tokens.append(Token(kind, txt, line, col))
                    self._advance(len(txt))
                else:
                    raise SyntaxError(f"WRL 词法错误 L{line}C{col}: 无法识别字符 {ch!r}")
        self.tokens.append(Token("EOF", "", self.line, self.col))
        return self.tokens


# ---------------------------------------------------------------------------
# Phase 2 · 语法分析 → AST
# ---------------------------------------------------------------------------

@dataclass
class ParamVal:
    number: Optional[float]
    unit: str = ""
    plusminus: bool = False
    ident: str = ""

    def __str__(self) -> str:
        if self.number is not None:
            pm = "±" if self.plusminus else ""
            return f"{pm}{self.number}{self.unit}"
        return self.ident


@dataclass
class Param:
    key: str
    val: ParamVal


@dataclass
class Step:
    index: int
    name: str
    params: List[Param] = field(default_factory=list)

    def get(self, key: str) -> Optional[ParamVal]:
        for p in self.params:
            if p.key == key:
                return p.val
        return None


@dataclass
class AcceptCond:
    metric: str
    op: str
    val: ParamVal


@dataclass
class Job:
    name: str
    wafer_type: str = "300mm"
    chamber: str = ""
    steps: List[Step] = field(default_factory=list)
    accepts: List[AcceptCond] = field(default_factory=list)
    src: str = ""


class Parser:
    def __init__(self, tokens: List[Token]):
        self.toks = tokens
        self.i = 0

    def _peek(self) -> Token:
        return self.toks[self.i]

    def _next(self) -> Token:
        t = self.toks[self.i]
        self.i += 1
        return t

    def _expect(self, kind: str, what: str) -> Token:
        t = self._next()
        if t.kind != kind:
            raise SyntaxError(f"WRL 语法错误 L{t.line}C{t.col}: 期望 {what}，得到 {t.text!r} ({t.kind})")
        return t

    def parse_value(self) -> ParamVal:
        pm = False
        t = self._peek()
        if t.kind == "PLUSMINUS":
            pm = True
            self._next()
            t = self._peek()
        if t.kind == "NUMBER":
            self._next()
            unit = ""
            u = self._peek()
            if u.kind == "UNIT":
                unit = u.text
                self._next()
            return ParamVal(number=t.value, unit=unit, plusminus=pm)
        if t.kind == "IDENT":
            self._next()
            return ParamVal(number=None, ident=t.text, plusminus=pm)
        raise SyntaxError(f"WRL 语法错误 L{t.line}C{t.col}: 期望数值或标识符")

    def parse(self) -> Job:
        t = self._expect("KEYWORD", "'JOB'")
        if t.text != "JOB":
            raise SyntaxError(f"WRL 语法错误 L{t.line}C{t.col}: 期望 JOB")
        name = self._expect("IDENT", "作业名").text
        self._expect("LBRACE", "'{'")
        job = Job(name=name)
        while True:
            t = self._peek()
            if t.kind == "RBRACE":
                self._next()
                break
            if t.kind == "KEYWORD" and t.text == "WAFER":
                self._next()
                self._expect("IDENT", "WAFER 键")
                self._expect("OP", "'='")
                v = self.parse_value()
                if v.ident:
                    job.wafer_type = v.ident
                elif v.number is not None:
                    n = int(v.number) if v.number.is_integer() else v.number
                    job.wafer_type = f"{n}{v.unit}"
                self._expect("SEMI", "';'")
            elif t.kind == "KEYWORD" and t.text == "CHAMBER":
                self._next()
                job.chamber = self._expect("IDENT", "腔体名").text
                self._expect("SEMI", "';'")
            elif t.kind == "KEYWORD" and t.text == "STEP":
                self._next()
                idx = self._expect("NUMBER", "步骤序号")
                sname = self._expect("IDENT", "步骤名")
                self._expect("LBRACE", "'{'")
                step = Step(index=int(idx.value), name=sname.text)
                while self._peek().kind != "RBRACE":
                    k = self._expect("IDENT", "参数名").text
                    self._expect("OP", "'='")
                    val = self.parse_value()
                    self._expect("SEMI", "';'")
                    step.params.append(Param(k, val))
                self._next()
                job.steps.append(step)
            elif t.kind == "KEYWORD" and t.text == "ACCEPT":
                self._next()
                self._expect("LBRACE", "'{'")
                while self._peek().kind != "RBRACE":
                    m = self._expect("IDENT", "指标名").text
                    op = self._expect("OP", "比较符").text
                    v = self.parse_value()
                    self._expect("SEMI", "';'")
                    job.accepts.append(AcceptCond(m, op, v))
                self._next()
            else:
                raise SyntaxError(f"WRL 语法错误 L{t.line}C{t.col}: 意外记号 {t.text!r}")
        self._expect("EOF", "文件结束")
        return job


# ---------------------------------------------------------------------------
# Phase 3 · 语义校验
# ---------------------------------------------------------------------------

@dataclass
class Validation:
    ok: bool
    errors: List[str]
    warnings: List[str]


def validate(job: Job) -> Validation:
    errs: List[str] = []
    warns: List[str] = []

    if not job.chamber:
        errs.append(f"[{job.name}] 缺少 CHAMBER 声明")
    elif job.chamber not in CHAMBERS:
        errs.append(f"[{job.name}] 未知腔体 {job.chamber}（可用：{', '.join(sorted(CHAMBERS))}）")
    else:
        allowed = CHAMBER_STEPS.get(job.chamber, set())
        names = [s.name for s in job.steps]
        for s in job.steps:
            if s.name not in allowed:
                errs.append(f"[{job.name}] 腔体 {job.chamber} 不允许步骤 {s.name}")
            for p in s.params:
                if p.key not in STEP_PARAMS.get(s.name, set()):
                    errs.append(f"[{job.name}] 步骤 {s.name} 不允许参数 {p.key}")
                w = PARAM_WINDOWS.get(p.key)
                if w and p.val.number is not None and not p.val.plusminus:
                    lo, hi = w
                    v = p.val.number
                    if v < lo or v > hi:
                        errs.append(f"[{job.name}] {s.name}.{p.key}={v} 超出窗口 [{lo},{hi}]")
                    else:
                        inside = v > lo + 1e-9 and v < hi - 1e-9
                        margin = min(v - lo, hi - v) / max(abs(v), 1e-9)
                        if inside and margin <= 0.10:
                            warns.append(f"[{job.name}] {s.name}.{p.key}={v} 距窗口边缘 ≤10%（窗口 [{lo},{hi}]）")

    if job.wafer_type not in WAFER_TYPES:
        errs.append(f"[{job.name}] 未知晶圆规格 {job.wafer_type}")

    idxs = [s.index for s in job.steps]
    if idxs != sorted(set(idxs)) or (idxs and idxs[0] != 1):
        errs.append(f"[{job.name}] 步骤序号必须从 1 连续递增（得到 {idxs}）")
    sname_list = [s.name for s in job.steps]
    if len(set(sname_list)) != len(sname_list):
        errs.append(f"[{job.name}] 步骤名重复")

    if not job.steps:
        errs.append(f"[{job.name}] 至少需要 1 个 STEP")
    if not job.accepts:
        errs.append(f"[{job.name}] 缺少 ACCEPT 验收断言（验收标准必须内嵌）")
    else:
        for c in job.accepts:
            if c.metric not in KNOWN_METRICS:
                warns.append(f"[{job.name}] ACCEPT 指标 {c.metric} 数字孪生暂未实现（量测未建模）")

    return Validation(ok=not errs, errors=errs, warnings=warns)


# ---------------------------------------------------------------------------
# Phase 4 · 数字孪生预演（固定种子蒙特卡洛，原型级模型）
# ---------------------------------------------------------------------------

@dataclass
class PreviewResult:
    trials: int
    pass_rate: float
    metrics: Dict[str, Dict[str, float]]   # metric -> {mean, sigma3, pass_rate}
    state: Dict[str, float]
    note: str = ""


def _noise(rng: random.Random, sigma: float) -> float:
    return rng.gauss(0.0, sigma)


def simulate(job: Job, trials: int = 300, seed: int = 42) -> PreviewResult:
    rng = random.Random(seed)
    metric_samples: Dict[str, List[float]] = {c.metric: [] for c in job.accepts}
    pass_cnt = 0

    for _ in range(trials):
        st: Dict[str, float] = {
            "cd_nm": 70.0, "thickness_nm": 0.0, "tmr_pct": 100.0,
            "coverage_pct": 99.5, "remaining_nm": 0.0, "overlay_nm": 4.5,
            "sidewall_damage_nm": 0.0, "cd_3s_nm": 0.0,
        }
        for s in job.steps:
            p = {x.key: x.val for x in s.params}
            n = s.name
            if n == "EXPOSE":
                st["cd_nm"] = 25.0 + _noise(rng, 0.5) + (p.get("dose").number - 32.0) * 0.5 if p.get("dose") else 25.0 + _noise(rng, 0.5)
                st["overlay_nm"] = 4.5 + _noise(rng, 0.6)
                st["cd_3s_nm"] += 0.98
            elif n == "HARDMASK_ETCH":
                st["cd_3s_nm"] += 0.56
            elif n == "IBE_MAIN":
                energy = p.get("energy").number if p.get("energy") else 300.0
                angle = p.get("angle").number if p.get("angle") else 0.0
                st["sidewall_damage_nm"] = max(0.1, 0.3 + (energy - 300.0) * 0.002
                                               + max(0.0, angle - 5.0) * 0.02)
                st["cd_3s_nm"] += 0.70
            elif n == "ALE_FINISH":
                cyc = p.get("cycles").number if p.get("cycles") else 4.0
                st["sidewall_damage_nm"] = max(0.05, st["sidewall_damage_nm"] - cyc * 0.02)
                st["remaining_nm"] = st["thickness_nm"] - cyc * 0.1 if st["thickness_nm"] else 0.9 - cyc * 0.1
                st["cd_3s_nm"] += 0.245
            elif n == "ALD_MGO":
                cyc = p.get("cycles").number if p.get("cycles") else 9.0
                target = p.get("target").number if p.get("target") else cyc * 0.1
                # 噪声 = Cpk 1.67 目标（08 章：MgO 厚度 ±1% @ 6σ → σ=0.167%）
                st["thickness_nm"] = target * (1.0 + _noise(rng, 0.00167))
                st["coverage_pct"] = 99.7 + _noise(rng, 0.05)
            elif n in ("SPUTTER_REF", "SPUTTER_FREE"):
                st["tmr_pct"] = 150.0 + _noise(rng, 10.0)
            elif n == "ANNEAL_MAGNETIC":
                t = st["thickness_nm"]
                st["tmr_pct"] = (220.0 + _noise(rng, 8.0)) if 0.8 <= t <= 1.1 else 150.0 + _noise(rng, 10.0)
            elif n == "ANNEAL_VACUUM":
                pass
        st["tmr_retain"] = 100.0 - st["sidewall_damage_nm"] * 3.0
        st["cd_3s"] = st["cd_3s_nm"] / st["cd_nm"] * 100.0 if st["cd_nm"] else 0.0

        ok = True
        for c in job.accepts:
            key = METRIC_ALIAS.get(c.metric, c.metric)
            val = st.get(key)
            if val is None:
                continue
            metric_samples[c.metric].append(val)
            limit = c.val.number if c.val.number is not None else 0.0
            if c.val.plusminus:
                limit = abs(limit)
            passed = {
                "<=": val <= limit, ">=": val >= limit,
                "<": val < limit, ">": val > limit,
                "=": abs(val - limit) < 1e-9,
            }[c.op]
            ok = ok and passed
        if ok:
            pass_cnt += 1

    summary: Dict[str, Dict[str, float]] = {}
    for m, samples in metric_samples.items():
        if not samples:
            continue
        mean = sum(samples) / len(samples)
        var = sum((s - mean) ** 2 for s in samples) / len(samples)
        sigma3 = 3.0 * math.sqrt(var)
        rate = sum(1 for s in samples if _cond_pass(m, s, job)) / len(samples)
        summary[m] = {"mean": round(mean, 4), "sigma3": round(sigma3, 4), "pass_rate": round(rate, 4)}
    st_final = {k: round(v, 4) for k, v in st.items()}
    return PreviewResult(trials=trials, pass_rate=round(pass_cnt / trials, 4), metrics=summary, state=st_final)


def _cond_pass(metric: str, value: float, job: Job) -> bool:
    for c in job.accepts:
        if c.metric != metric:
            continue
        limit = c.val.number if c.val.number is not None else 0.0
        if c.val.plusminus:
            limit = abs(limit)
        if not {"<=": value <= limit, ">=": value >= limit,
                "<": value < limit, ">": value > limit,
                "=": abs(value - limit) < 1e-9}[c.op]:
            return False
    return True


# ---------------------------------------------------------------------------
# Phase 5 · 发射与主流程
# ---------------------------------------------------------------------------

def compile_recipe(src_text: str, src_name: str = "") -> dict:
    """完整流水线：词法→语法→语义→预演→发射。返回可 JSON 化的编译结果。"""
    job = Parser(Lexer(src_text).tokenize()).parse()
    job.src = src_name
    val = validate(job)
    preview = simulate(job) if val.ok else None
    result = {
        "job": job.name,
        "source": src_name,
        "wafer": job.wafer_type,
        "chamber": job.chamber,
        "steps": [{"index": s.index, "name": s.name,
                   "params": {p.key: str(p.val) for p in s.params}} for s in job.steps],
        "accept": [{"metric": c.metric, "op": c.op, "value": str(c.val)} for c in job.accepts],
        "validation": {"ok": val.ok, "errors": val.errors, "warnings": val.warnings},
        "preview": asdict(preview) if preview else None,
    }
    return result


def main(argv: List[str]) -> int:
    if len(argv) < 2:
        print("用法: python wrl_compiler.py <配方.wrl> [--out <输出目录>]")
        return 2
    src_path = Path(argv[0])
    out_dir = Path(argv[2]) if len(argv) > 2 and argv[1] == "--out" else Path("outputs/wrl_compiled")
    out_dir.mkdir(parents=True, exist_ok=True)

    text = src_path.read_text(encoding="utf-8")
    try:
        res = compile_recipe(text, src_name=src_path.name)
    except SyntaxError as e:
        print(f"[wrl] ✗ {src_path.name}: {e}")
        return 1

    ok = res["validation"]["ok"] and res["preview"] and res["preview"]["pass_rate"] >= 0.95
    status = "✅ 通过" if ok else "❌ 失败"
    print(f"[wrl] {status} {res['job']} ({src_path.name}) 腔体={res['chamber']} "
          f"步骤={len(res['steps'])} 断言={len(res['accept'])}")
    for e in res["validation"]["errors"]:
        print(f"  [错误] {e}")
    for w in res["validation"]["warnings"]:
        print(f"  [警告] {w}")
    if res["preview"]:
        p = res["preview"]
        print(f"  [预演] 蒙特卡洛 n={p['trials']} 通过率={p['pass_rate']:.1%}")
        for m, s in p["metrics"].items():
            print(f"    {m}: mean={s['mean']} 3σ={s['sigma3']} 断言通过率={s['pass_rate']:.0%}")

    (out_dir / f"{res['job']}.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
