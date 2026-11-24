#!/usr/bin/env python3
"""tests/test_isa_encoder_crosscheck.py — 两套 ISA 编码器的交叉对拍。

═══ 为什么必须有这个文件 ═══

本仓库的 ISA 操作码有**两个独立的定义点**，各自有一套测试，但**互不看一眼**：

  ① `qsl_compiler_v2.py` —— Python 侧发射器。
     `OP_*` 常量 40 个，加上 `_POP_BY_SUB` / `_EMQ_BY_SUB` / `_LSU_BY_SUB`
     三个**裸十六进制字面量字典**，以及 `encode_top` 里的内联 `0x30/0x34/0x38`、
     `encode_brh` 里的 `0x60 | sub<<2`。由 `tests/test_qsl_compiler.py` 覆盖。

  ② `qis_rtl/qis_pkg.vh` —— RTL 侧 SSOT（73 个 `OP_*` 宏）。
     经 `nostos/isa/ssot.py` 解析。由 `tests/test_nostos_isa_matrix.py` /
     `test_nostos_isa_v4.py` 覆盖。

实测两者之间**零交叉引用**：`test_nostos_isa_matrix.py` 里 grep 不到
`qsl_compiler_v2`，`test_qsl_compiler.py` 也从不 import `nostos.isa`。
于是"两边各改各的、全部测试仍绿"是完全可能的静默漂移路径。

═══ 光有现有测试不够，差在哪 ═══

`tests/test_qsl_compiler.py` 已经用 `_rtl_legal_opcodes()` 做过**集合成员**
检查（`data[0] in legal`）。这挡住了"发出 RTL 非法字节"，但挡不住
**"发出另一个合法字节"**——那更危险：译错而不报错。

更实在的洞是：该文件里 `test_encode_sys` / `test_encode_brh` /
`test_encode_lsu` / `test_encode_pop` / `test_encode_emq` 五个测试
**只断言 `len(data) >= 1`**。九个族里的五个，操作码本身根本没被断言过。
而偏偏就是这五个族，操作码藏在裸字典和内联字面量里，是唯一没有
`OP_*` 常量名、因此**名字比对看不见**的部分。

所以本文件做三件现有测试不做的事：

  1. **常量 ↔ RTL 值相等**（不是集合成员，是逐个数值相等）—— 挡漂移；
  2. **裸字典 / 内联字面量 ↔ RTL** —— 补上名字比对看不见的盲区；
  3. **意图一致性**：每个 (族, 子类) 的 b0 必须等于**指定的那个** RTL 宏，
     而不是"某个合法宏"—— 挡译错。

═══ 反向对照（本文件的核心，不是装饰）═══

一个对拍如果**不能**在漂移发生时变红，它就是装饰品。所以下面有三条
反向对照，分别把漂移注入三条不同通道，每条都必须被 `find_drift()` 抓到：

  * `test_..._catches_mutated_named_constant` —— 改 `OP_*` 常量（通道 ①）
  * `test_..._catches_mutated_dict_table`     —— 改裸字典（通道 ②）
  * `test_..._catches_mutated_rtl_side`       —— 改 RTL 侧解析结果（通道 ③，
    这一条同时证明我们读的是**活的** ssot，不是冻在测试里的副本）

外加 `test_crosscheck_is_not_vacuous` —— 对拍项数有下限，防止"什么都没比
但全绿"这种最坏的假绿。

═══ 曾经的静默回落点（已修复，本文件转为守卫）═══

`encode_mop` / `encode_mop_2d` / `encode_ewop` / `encode_top` 曾对未知输入
**静默回落**到某个默认操作码（`OP_MSP` / `OP_WCONV2D` / `OP_EWADD` / TTC），
`encode_wop` / `encode_wop2d` / `encode_brh` 的 `& 3`、`_sub_op` / `encode_sys`
的 `& 3` / `& 15` 掩码也会让越界选择子静默别名成一条合法指令。
这与 `_sub_op` / `encode_sys` 已采用的"未定义直接 raise"不一致，
属"降级不假装"原则的例外 —— 译错而不报错比发出非法字节更难发现。

现已全部改为**按原值白名单校验 + 未定义即 `ValueError`**。
`test_silent_fallback_sites_are_fixed_and_guarded` 反转为守卫：
旧回落输入必须 raise、合法输入照旧、`encode_*` 内不得再有带默认值的 `.get(`。

（更正：早前本文件称 `scripts/qis_sim.py:200` 依赖 `encode_mop` 的回落 ——
实为误记。`scripts/qis_sim.py:184` 从 `qsl_compiler`（A 链编译器）import，
与 `qsl_compiler_v2`（B 链）无关，故不受本改动影响。）
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import qsl_compiler_v2 as qc  # noqa: E402
from nostos.isa import ssot  # noqa: E402

# ── 实测量（2026-09-30），用作"不许变空"的下限，不是拍脑袋 ──────────
#: RTL SSOT 里的 `OP_*` 宏总数（含 OP_V4_PREFIX）
N_RTL_OPCODES = 73
#: 编译器侧 `OP_*` 命名常量总数
N_PY_CONSTANTS = 40
#: 各族编码器实际能发出的不同 b0 个数（实测 37，见模块 docstring 的族枚举）
N_DISTINCT_EMITTED = 37
#: 意图一致性表的条目数
N_EXPECTED_ROWS = 37


def _rtl() -> dict:
    """RTL SSOT 的操作码表 —— 每次现读，保证反向对照能改到它。"""
    return ssot.opcodes()


def _py_constants() -> dict:
    """编译器模块里所有 `OP_*` 命名常量（现读 `vars`，不冻副本）。"""
    return {n: v for n, v in vars(qc).items()
            if n.startswith("OP_") and isinstance(v, int)}


# ── 意图一致性表：(族, 子类, 取编码字节的函数, 期望的 RTL 宏名) ──────────
# "期望"一律写成 **RTL 宏名**，不写字面量字节 —— 否则 RTL 改了这里还在
# 用旧字节把错值冻成通过，那就成了第二个 SSOT。
def _expected_rows():
    c = qc
    return [
        # SYS 族：0xF4 是 v4 前缀保留码点，subclass 4 必须 raise，
        # HLT 在 0xFF 而不是线性外推的 0xF7 —— 这是最容易漂的一族。
        ("sys/barrier", lambda: c.encode_sys(0), "OP_BARRIER"),
        ("sys/nop", lambda: c.encode_sys(1), "OP_NOP"),
        ("sys/nuke", lambda: c.encode_sys(2), "OP_NUKE"),
        ("sys/dump", lambda: c.encode_sys(3), "OP_DUMP"),
        ("sys/assert", lambda: c.encode_sys(5), "OP_ASSERT"),
        ("sys/verify", lambda: c.encode_sys(6), "OP_VERIFY"),
        ("sys/hlt", lambda: c.encode_sys(7), "OP_HLT"),
        # POP 族：裸字典 _POP_BY_SUB，无命名常量，名字比对看不见
        ("pop/poe", lambda: c.encode_pop(0), "OP_POP_POE"),
        ("pop/ptr", lambda: c.encode_pop(1), "OP_POP_PTR"),
        ("pop/pqc", lambda: c.encode_pop(2), "OP_POP_PQC"),
        # EMQ 族：同样裸字典
        ("emq/rabi", lambda: c.encode_emq(0), "OP_EMQ_RABI"),
        ("emq/cpmg", lambda: c.encode_emq(1), "OP_EMQ_CPMG"),
        # LSU 族：同样裸字典
        ("lsu/ld", lambda: c.encode_lsu(0), "OP_LD"),
        ("lsu/st", lambda: c.encode_lsu(1), "OP_ST"),
        # BRH 族：0x60 | sub<<2 现算，v2.1 曾外推出未定义码点
        ("brh/beq", lambda: c.encode_brh(0), "OP_BEQ"),
        ("brh/bne", lambda: c.encode_brh(1), "OP_BNE"),
        ("brh/jmp", lambda: c.encode_brh(2), "OP_JMP"),
        ("brh/jal", lambda: c.encode_brh(3), "OP_JAL"),
        # TOP 族：encode_top 里内联 0x30/0x34/0x38 三个裸字面量
        ("top/ttc", lambda: c.encode_top(0, 0), "OP_TTC"),
        ("top/ttm", lambda: c.encode_top(1, 0x41), "OP_TTM"),
        ("top/ttq", lambda: c.encode_top(2, 3), "OP_TTQ"),
        # WOP 族：0x10 | sub<<2；v2.1 的 head 占位曾造成 65/126 条 RTL 非法
        ("wop/conv", lambda: c.encode_wop(0, 1, 2, 3), "OP_WCONV"),
        ("wop/att", lambda: c.encode_wop(1, 1, 2, 3), "OP_WATT"),
        ("wop/pool", lambda: c.encode_wop(2, 1, 2, 3), "OP_WPOOL"),
        ("wop/norm", lambda: c.encode_wop(3, 1, 2, 3), "OP_WNORM"),
        # WOPX 2D 族
        ("wopx/conv2d", lambda: c.encode_mop_2d(4, 8, 8, 3), "OP_WCONV2D"),
        ("wopx/pool2d", lambda: c.encode_mop_2d(5, 8, 8, 2), "OP_WPOOL2D"),
        ("wopx/norm2d", lambda: c.encode_mop_2d(6, 8, 8, 0), "OP_WNORM2D"),
        # MOP / MOPX：按助记符查表
        ("mop/msp", lambda: c.encode_mop("msp", 1, 2), "OP_MSP"),
        ("mop/mrt", lambda: c.encode_mop("mrt", 1, 2), "OP_MRT"),
        ("mopx/mqx", lambda: c.encode_mop("mqx", 1, 2), "OP_MQX"),
        ("mopx/mmv", lambda: c.encode_mop("mmv", 1, 2), "OP_MMV"),
        ("mopx/mcl", lambda: c.encode_mop("mcl", 1, 2), "OP_MCL"),
        ("mopx/mtr", lambda: c.encode_mop("mtr", 1, 2), "OP_MTR"),
        # EWOP：8B 定长，0xDx
        ("ewop/add", lambda: c.encode_ewop(0, 1, 2, 3), "OP_EWADD"),
        ("ewop/mul", lambda: c.encode_ewop(1, 1, 2, 3), "OP_EWMUL"),
        ("ewop/sum", lambda: c.encode_ewop(2, 1, 2, 0), "OP_EWSUM"),
    ]


def _all_emitted_first_bytes() -> dict:
    """把每个族的**全部合法子类**都跑一遍，收集 {族: {子类: b0}}。

    只跑"合法子类"，非法子类由 `test_illegal_subclass_raises_...` 单独覆盖
    —— 因为对拍关心的是"发出来的字节对不对"，不是"该不该报错"。
    """
    c = qc
    return {
        "sys": {s: c.encode_sys(s)[0] for s in (0, 1, 2, 3, 5, 6, 7)},
        "pop": {s: c.encode_pop(s)[0] for s in range(3)},
        "emq": {s: c.encode_emq(s)[0] for s in range(2)},
        "lsu": {s: c.encode_lsu(s)[0] for s in range(2)},
        "brh": {s: c.encode_brh(s)[0] for s in range(4)},
        "top": {s: c.encode_top(s, 0)[0] for s in range(3)},
        "wop": {s: c.encode_wop(s, 1, 2, 3)[0] for s in range(4)},
        "wop2d": {s: c.encode_wop2d(s, 2, 2, 1)[0] for s in range(4)},
        "wopx2d": {s: c.encode_mop_2d(s, 2, 2, 1)[0] for s in (4, 5, 6)},
        "mop": {n: c.encode_mop(n, 1, 2)[0]
                for n in ("msp", "mrt", "mqx", "mmv", "mcl", "mtr")},
        "ewop": {s: c.encode_ewop(s, 1, 2, 3)[0] for s in range(3)},
    }


#: 裸字典表 ↔ RTL 宏（通道 ② 的输入）
_DICT_TABLES = (
    ("_POP_BY_SUB", "_POP_BY_SUB",
     {0: "OP_POP_POE", 1: "OP_POP_PTR", 2: "OP_POP_PQC"}),
    ("_EMQ_BY_SUB", "_EMQ_BY_SUB", {0: "OP_EMQ_RABI", 1: "OP_EMQ_CPMG"}),
    ("_LSU_BY_SUB", "_LSU_BY_SUB", {0: "OP_LD", 1: "OP_ST"}),
)


def find_drift() -> list:
    """**唯一的**对拍实现，返回漂移记录列表（空 = 两侧一致）。

    ═══ 为什么全文件只有这一个比对实现 ═══

    第一版写成了两套管：这里一个 `find_drift()`，下面 parametrize 测试里
    又各写一遍 `assert b0 == rtl[macro]`。那是本仓库反复踩的坑 ——
    **同一个判定被复制成多个判定点**，于是"改一处忘一处"成为可能：
    反向对照只证明了 `find_drift()` 有牙，真正跑在门禁里的却是另一份
    没被验证过的副本。

    所以现在 parametrize 测试一律**只**调用本函数并按 key 取自己那条，
    不再自带比对逻辑。反向对照因而真正覆盖到门禁里跑的那份代码。

    返回 `[{"channel": ①②③, "key": 定位键, "msg": 人话}]`。
    """
    rtl = _rtl()
    py = _py_constants()
    drift = []

    def add(channel, key, msg):
        drift.append({"channel": channel, "key": key, "msg": msg})

    # 通道 ①：命名常量
    for name in sorted(set(py) & set(rtl)):
        if py[name] != rtl[name]:
            add(1, name, "%s: 编译器 0x%02X vs RTL SSOT 0x%02X"
                % (name, py[name], rtl[name]))
    for name in sorted(set(py) - set(rtl)):
        add(1, name, "%s 只存在于编译器侧 (0x%02X)，RTL SSOT 无此宏"
            % (name, py[name]))

    # 通道 ②：裸字典（无命名常量，按名字比对看不见）
    for key, attr, want in _DICT_TABLES:
        table = getattr(qc, attr)
        for sub, macro in want.items():
            if macro not in rtl:
                add(2, key, "RTL 缺宏 %s，%s 无法对拍" % (macro, key))
                continue
            if table.get(sub) != rtl[macro]:
                add(2, key,
                    "%s[%d]=%s 与 RTL %s=0x%02X 不一致"
                    % (attr, sub,
                       ("0x%02X" % table[sub]) if sub in table else "缺失",
                       macro, rtl[macro]))

    # 通道 ③：真的跑一遍编码器，比对 b0 与意图宏
    for label, fn, macro in _expected_rows():
        if macro not in rtl:
            add(3, label, "RTL 缺宏 %s，%s 无法对拍" % (macro, label))
            continue
        b0 = fn()[0]
        if b0 != rtl[macro]:
            got = [n for n, v in rtl.items() if v == b0]
            add(3, label,
                "%s 发出 0x%02X (%s)，期望 %s=0x%02X"
                % (label, b0, "/".join(got) or "RTL 无此码点", macro, rtl[macro]))
    return drift


def _drift_for(*keys) -> list:
    """取 `find_drift()` 里 key 属于 `keys` 的那些记录（单一判定点的取用口）。"""
    return [d for d in find_drift() if d["key"] in keys]


# ────────────────────────────────────────────────────────────────
# 1. 两侧表本身都要读得到，且不为空
# ────────────────────────────────────────────────────────────────
def test_rtl_ssot_is_readable_and_complete():
    """RTL 侧必须真的解析出操作码表，否则后面所有对拍都是空转。"""
    rtl = _rtl()
    assert len(rtl) >= N_RTL_OPCODES, (
        "qis_pkg.vh 只解析出 %d 个 OP_* 宏，低于实测 %d —— SSOT 可能被改动或失联"
        % (len(rtl), N_RTL_OPCODES))
    # 这几个是线性外推最容易踩的坑，单独钉住
    assert rtl["OP_HLT"] == 0xFF, "HLT 必须是 0xFF，不是 0xF7"
    assert rtl["OP_V4_PREFIX"] == 0xF4, "v4 前缀必须是 0xF4"
    for reserved in (0xF7, 0xF8, 0xF9, 0xFA, 0xFB, 0xFC, 0xFD, 0xFE):
        assert reserved not in set(rtl.values()), (
            "0x%02X 应为空缺码点，却在 SSOT 里被定义了" % reserved)


def test_python_side_has_the_constants_we_think_it_has():
    """编译器侧常量数量有下限：少了说明有人删常量，多了要人工确认。"""
    py = _py_constants()
    assert len(py) >= N_PY_CONSTANTS, (
        "只找到 %d 个 OP_* 常量，低于实测 %d" % (len(py), N_PY_CONSTANTS))


# ────────────────────────────────────────────────────────────────
# 2. 命名常量 ↔ RTL（通道 ①）
# ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("name", sorted(set(_py_constants()) & set(_rtl())))
def test_named_constant_matches_rtl(name):
    """逐个数值相等，不是"在合法集合里"—— 后者挡不住译错。

    判定一律走 `find_drift()`（单一判定点），本函数只负责取自己那条并翻译消息。
    """
    hits = _drift_for(name)
    assert not hits, "; ".join(d["msg"] for d in hits)


def test_no_python_only_opcode_constants():
    """编译器不许发明 RTL 里没有的操作码。

    反向看：这条就是"两套表可以各写各的"的直接检测 —— 只要有人在
    `qsl_compiler_v2.py` 加一个 RTL 没定义的 `OP_*`，这里立刻红。
    """
    py, rtl = _py_constants(), _rtl()
    extra = sorted(set(py) - set(rtl))
    assert not extra, (
        "编译器有 RTL SSOT 未定义的操作码常量: %s" %
        ", ".join("%s=0x%02X" % (n, py[n]) for n in extra))


# ────────────────────────────────────────────────────────────────
# 3. 裸字典 ↔ RTL（通道 ②：命名常量看不见的盲区）
# ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("key,attr,want", _DICT_TABLES,
                         ids=[k for k, _, _ in _DICT_TABLES])
def test_bare_dict_tables_match_rtl(key, attr, want):
    """POP/EMQ/LSU 三族的操作码是**裸十六进制字面量**，没有 `OP_*` 常量名。

    这是本文件最要紧的一条：`tests/test_qsl_compiler.py` 对这三族只断言
    `len(data) >= 1`，而任何"按名字比对常量"的方案都看不见裸字典。
    """
    rtl = _rtl()
    for macro in want.values():
        assert macro in rtl, "RTL 缺宏 %s，无法对拍" % macro
    table = getattr(qc, attr)
    for sub in want:
        assert sub in table, "%s 缺 subclass %d" % (attr, sub)
    hits = _drift_for(key)
    assert not hits, "; ".join(d["msg"] for d in hits)


# ────────────────────────────────────────────────────────────────
# 4. 意图一致性（通道 ③：真跑编码器）
# ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "label,fn,macro",
    [(l, f, m) for l, f, m in _expected_rows()],
    ids=[l for l, _, _ in _expected_rows()],
)
def test_encoder_first_byte_is_the_intended_rtl_opcode(label, fn, macro):
    """发出的 b0 必须等于**指定的那个**宏。

    与 `test_qsl_compiler.py` 的 `data[0] in legal` 的差别就在这里：
    如果     `encode_lsu(0)` 哪天发成 0x50（EMQ_RABI），集合检查照样通过，
    而这里会红 —— "合法但译错"比"非法"更难发现。
    """
    rtl = _rtl()
    assert macro in rtl, "RTL 缺宏 %s" % macro
    hits = _drift_for(label)
    assert not hits, "; ".join(d["msg"] for d in hits)


def test_every_legal_subclass_emits_a_legal_rtl_codepoint():
    """把每个族的合法子类全扫一遍，不许有任何一条落到 RTL 未定义码点。"""
    rtl_values = set(_rtl().values())
    emitted = _all_emitted_first_bytes()
    bad = []
    for fam, subs in emitted.items():
        for sub, b0 in subs.items():
            if b0 not in rtl_values:
                bad.append("%s[%s]=0x%02X" % (fam, sub, b0))
    assert not bad, "以下编码落到 RTL 未定义码点: %s" % ", ".join(bad)


def test_no_two_families_share_a_first_byte():
    """不同族不许共用 b0 —— 共用即意味着至少一族译错。

    注意口径：WOP 与 WOP2D 共用 0x10|sub<<2 是**同族两种写法**，属预期，
    故只比"不同族之间"，且显式排除 wop/wop2d 这一对。
    """
    emitted = _all_emitted_first_bytes()
    owner = {}
    clashes = []
    for fam, subs in emitted.items():
        for sub, b0 in subs.items():
            if fam == "wop2d":
                continue          # 与 wop 同源，故意共用
            if b0 in owner and owner[b0][0] != fam:
                clashes.append("0x%02X 同时被 %s[%s] 和 %s[%s] 发出"
                               % (b0, owner[b0][0], owner[b0][1], fam, sub))
            owner.setdefault(b0, (fam, sub))
    assert not clashes, "族间 b0 撞车: " + "; ".join(clashes)


# ────────────────────────────────────────────────────────────────
# 5. 非法子类必须报错，不许静默外推出保留码点
# ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("call,sub,want_byte,kind", [
    # 0xF4 的坑比"未定义"更阴：它在 RTL 里**是**有定义的，但定义成
    # OP_V4_PREFIX（v4 前缀字节），不是 SYS 的第 4 号指令。所以线性外推
    # 出来的不是"非法字节"而是"合法但语义完全错误的字节"—— 译码器会把
    # 后面的指令当前缀扩展来读。第一版这条测试写成"0xF4 未定义"，实测打脸。
    ("sys", 4, 0xF4, "v4_prefix"),
    ("sys", 8, 0xF8, "undefined"),
    ("pop", 3, 0x4C, "undefined"),     # POP 只有 3 个子类
    ("emq", 2, 0x58, "undefined"),
    ("lsu", 2, 0x78, "undefined"),
])
def test_illegal_subclass_raises_instead_of_emitting(call, sub, want_byte, kind):
    """未定义子类必须 raise，不许外推出保留/错义字节。

    这些字节 emit 出去不会有任何告警，直到 RTL 判非法才暴露 ——
    `_sub_op` 和 `encode_sys` 已经是白名单 + raise 的写法，本测试是它的闸门。
    """
    rtl = _rtl()
    if kind == "v4_prefix":
        # 前提：0xF4 确实被定义成了 v4 前缀（所以"未定义"的说法不成立）
        assert rtl.get("OP_V4_PREFIX") == want_byte, (
            "前提失效: 0x%02X 已不是 v4 前缀，本用例的前提要重写" % want_byte)
    else:
        assert want_byte not in set(rtl.values()), (
            "前提失效: 0x%02X 已在 RTL 中定义，不再是外推陷阱" % want_byte)
    fn = {"sys": qc.encode_sys, "pop": qc.encode_pop,
          "emq": qc.encode_emq, "lsu": qc.encode_lsu}[call]
    with pytest.raises(ValueError):
        fn(sub)


# ────────────────────────────────────────────────────────────────
# 6. 反向对照：三条通道各注入一次漂移，对拍必须变红
# ────────────────────────────────────────────────────────────────
def test_crosscheck_catches_mutated_named_constant(monkeypatch):
    """通道 ①：改一个 `OP_*` 常量，`find_drift()` 必须抓到。

    这条对照存在的理由：如果 `find_drift()` 只是把两份表各自读一遍而不比，
    或者比对写反了，它会永远返回空，上面 40 个 parametrize 也就永远绿 ——
    那就成了假绿。改坏一个值，它必须红。
    """
    assert not find_drift(), "前提失效: 对拍在改动前就已报漂移"
    monkeypatch.setattr(qc, "OP_QWT", 0x09, raising=True)
    drift = find_drift()
    assert drift, "把 OP_QWT 改成 0x09 后对拍仍是空的 —— 对拍没在真比对"
    assert any(d["key"] == "OP_QWT" for d in drift), (
        "抓到了漂移但不是 OP_QWT 那条: %r" % [d["msg"] for d in drift])


def test_crosscheck_catches_mutated_dict_table(monkeypatch):
    """通道 ②：改裸字典，`find_drift()` 必须抓到。

    这条专门覆盖"名字比对看不见"的部分 —— 只查命名常量的对拍在这里会漏。
    """
    assert not find_drift(), "前提失效: 对拍在改动前就已报漂移"
    mutated = dict(qc._LSU_BY_SUB)
    mutated[0] = 0x78          # LD → 未定义的 LSU sub2 码点
    monkeypatch.setattr(qc, "_LSU_BY_SUB", mutated, raising=True)
    drift = find_drift()
    assert drift, "把 _LSU_BY_SUB[0] 改成 0x78 后对拍仍是空的 —— 裸字典是盲区"
    assert any(d["key"] in ("_LSU_BY_SUB", "lsu/ld") for d in drift), (
        "抓到的漂移没指向 LSU: %r" % [d["msg"] for d in drift])


def test_crosscheck_catches_mutated_rtl_side(monkeypatch):
    """通道 ③：改 RTL 侧解析结果，`find_drift()` 必须抓到。

    这一条有独立价值：它证明 `_rtl()` 读的是**活的** `ssot.opcodes()`，
    而不是把 RTL 表冻成测试里的一个副本。冻副本的话，RTL 真改了这里不红，
    交叉对拍就退化成"和两个硬编码表互相点头"。
    """
    assert not find_drift(), "前提失效: 对拍在改动前就已报漂移"
    real = ssot.opcodes

    def mutated(*a, **kw):
        t = dict(real(*a, **kw))
        t["OP_HLT"] = 0xF7     # RTL 若把 HLT 挪到 0xF7，编译器必须跟着变
        return t

    monkeypatch.setattr(ssot, "opcodes", mutated, raising=True)
    drift = find_drift()
    assert drift, "RTL 侧把 OP_HLT 改成 0xF7 后对拍仍是空的 —— 可能读了冻结副本"
    assert any(d["key"] in ("OP_HLT", "sys/hlt") for d in drift), (
        "抓到的漂移没指向 HLT: %r" % [d["msg"] for d in drift])


# ────────────────────────────────────────────────────────────────
# 7. 不许空转
# ────────────────────────────────────────────────────────────────
def test_crosscheck_is_not_vacuous():
    """对拍项数有下限，防止"什么都没比但全绿"。

    这是本文件最容易被骗过去的地方：`find_drift()` 若因为某个 import 失败
    而退化成空循环，三条反向对照也会一起绿（它们只断言"改坏后非空"）。
    所以必须单独断言"正常情况下比了多少项"。
    """
    rows = _expected_rows()
    assert len(rows) >= N_EXPECTED_ROWS, (
        "意图一致性表只有 %d 条，低于实测 %d —— 族被删了还是表被改小了"
        % (len(rows), N_EXPECTED_ROWS))

    emitted = _all_emitted_first_bytes()
    distinct = {b for subs in emitted.values() for b in subs.values()}
    assert len(distinct) >= N_DISTINCT_EMITTED, (
        "各族只发出 %d 个不同 b0，低于实测 %d —— 有族没能跑起来"
        % (len(distinct), N_DISTINCT_EMITTED))

    # 每个族的子类数也不许塌缩成 0
    for fam, subs in emitted.items():
        assert subs, "族 %s 一个子类都没跑出来" % fam


# ────────────────────────────────────────────────────────────────
# 8. 第三处真源：RTL 的**两个解析器**
# ────────────────────────────────────────────────────────────────
def _second_rtl_parser():
    """取 `tests/test_qsl_compiler.py::_rtl_legal_opcodes` —— RTL 的**第二个**解析器。

    为什么按路径加载而不是 import：它是另一个测试模块里的私有函数，
    但**必须比对的正是那一份真代码** —— 在这里重写一遍就又成了副本比对副本。
    """
    import importlib.util
    path = os.path.join(os.path.dirname(__file__), "test_qsl_compiler.py")
    spec = importlib.util.spec_from_file_location("_tqc_for_crosscheck", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)          # 顶层只有 import 与常量定义，无副作用
    return mod._rtl_legal_opcodes


def test_both_rtl_parsers_agree():
    r"""`qis_pkg.vh` 有两个独立解析器，此前互不对拍 —— 这是第三处真源分裂。

    * `nostos/isa/ssot.py::opcodes()` —— 返回 `{宏名: 值}`（文档/工具链用）
    * `tests/test_qsl_compiler.py::_rtl_legal_opcodes()` —— 返回 `{值}`（编码器测试用）

    两个正则**写法不同**（一个捕获宏名、一个只取值），今天恰好都解析出 73 条且
    完全一致。但只要有人改了其中一条的正则是 `8'hXX` 还是 `8'hXXXX`，或改了
    `OP_\w+` 的边界，两边就会静默分叉 —— 而各自那套测试仍然全绿。

    所以这里把两边对齐一遍。反向对照由 `test_crosscheck_catches_mutated_rtl_side`
    覆盖（改 RTL 侧解析结果 ⇒ 必须红）。
    """
    second = _second_rtl_parser()
    from_test = second()
    from_ssot = set(_rtl().values())
    assert len(from_test) >= N_RTL_OPCODES - 1, (
        "第二个解析器只解出 %d 条，低于 %d" % (len(from_test), N_RTL_OPCODES - 1))
    assert from_test == from_ssot, (
        "两个 RTL 解析器结果不一致 —— 仅测试侧 %s；仅 ssot 侧 %s"
        % (sorted(hex(x) for x in from_test - from_ssot),
           sorted(hex(x) for x in from_ssot - from_test)))


# ────────────────────────────────────────────────────────────────
# 9. 静默回落点：已修复，本文件转为守卫
# ────────────────────────────────────────────────────────────────
def test_silent_fallback_sites_are_fixed_and_guarded():
    """曾经的静默回落点必须改为 raise，且不得再新增回落。

    这些输入此前会**静默返回一个默认操作码**（合法但译错）：

      * `encode_mop` 未知助记符 / 非字符串  -> OP_MSP
      * `encode_mop_2d` 越界 subclass        -> OP_WCONV2D
      * `encode_ewop` 越界 opcode            -> OP_EWADD
      * `encode_top` 越界 subclass           -> TTC(0x30)
      * 掩码别名: `encode_pop(4)->POP_POE`、`encode_lsu(-4)->LD`、
        `encode_sys(16)->BARRIER`、`encode_wop(4,...)->WCONV`

    本测试把契约钉死：每一条都必须 `ValueError`；合法输入（含新补的
    `mac`/`mma`）照旧工作；`encode_*` 内不得再有带默认值的 `.get(`。

    （更正：早前本测试称 `scripts/qis_sim.py:200` 靠 `encode_mop` 的回落 ——
    实为误记。该文件第 184 行从 `qsl_compiler`（A 链）import，与
    `qsl_compiler_v2`（B 链）无关。）
    """
    raising = {
        "encode_mop/unknown": lambda: qc.encode_mop("definitely_not_a_mnemonic", 0, 0),
        "encode_mop/int": lambda: qc.encode_mop(0, 0, 0),
        "encode_mop_2d/0": lambda: qc.encode_mop_2d(0, 1, 1, 1),
        "encode_mop_2d/12": lambda: qc.encode_mop_2d(12, 1, 1, 1),
        "encode_ewop/3": lambda: qc.encode_ewop(3, 0, 0, 0),
        "encode_ewop/-1": lambda: qc.encode_ewop(-1, 0, 0, 0),
        "encode_top/3": lambda: qc.encode_top(3, 0),
        "encode_pop/4": lambda: qc.encode_pop(4),
        "encode_lsu/-4": lambda: qc.encode_lsu(-4),
        "encode_sys/16": lambda: qc.encode_sys(16),
        "encode_wop/4": lambda: qc.encode_wop(4, 1, 2, 3),
        "encode_wop2d/4": lambda: qc.encode_wop2d(4, 2, 2, 1),
        "encode_brh/4": lambda: qc.encode_brh(4),
    }
    for label, fn in raising.items():
        with pytest.raises(ValueError):
            fn()

    # 合法输入照旧工作；mac/mma 一度缺失，现补入 _MOP_BY_NAME
    assert qc.encode_mop("mac", 1, 2)[0] == qc.OP_MAC
    assert qc.encode_mop("mma", 1, 2)[0] == qc.OP_MMA
    assert qc.encode_mop_2d(4, 1, 1, 1)[0] == qc.OP_WCONV2D
    assert qc.encode_ewop(0, 0, 0, 0)[0] == qc.OP_EWADD
    assert qc.encode_top(0, 0)[0] == 0x30

    # AST 扫描：`encode_*` 里**带第二个参数**的 `.get(` 是静默回落的固定形态，
    # 必须一处都不剩。（早前用 src.count(".get(") 当代理指标是坏指标：全模块
    # 74 处 .get( 绝大多数是正常字典取值，阈值只能拍脑袋。）
    import ast
    import inspect

    tree = ast.parse(inspect.getsource(qc))
    fallbacks = {
        fn.name
        for fn in tree.body
        if isinstance(fn, ast.FunctionDef) and fn.name.startswith("encode_")
        for call in ast.walk(fn)
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
        and call.func.attr == "get" and len(call.args) == 2
    }
    assert fallbacks == set(), (
        "encode_* 里仍有带默认值的 .get( 静默回落: %s —— 未定义输入必须 raise"
        % sorted(fallbacks))
