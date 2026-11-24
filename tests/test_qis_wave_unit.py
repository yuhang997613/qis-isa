"""U9 — v3.4 波场执行单元 (qis_wave_unit) 的交叉验证。

做法: RTL 跑 tb_wave_unit.v 打印结果，本文件用**独立写的 Python 参考模型**
逐 lane 比对。两套实现对不上就是 bug —— 与仓库既有的 cross_validate_qiskit.py
同一范式。

⚠️ 语义来源: WOPX/EWOP 是 v3.4 **新增族**, 没有既有 golden(不像 WOP 有 sim.rs)。
   参考模型里的语义是**本仓库的定义**, 写在 qis_wave_unit.v 头部。
   因此本测试证明的是"RTL 实现了它所声明的语义", 不是"与某个外部标准一致"。
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RTL = os.path.join(ROOT, "qis_rtl")
TB = os.path.join(RTL, "tb_wave_unit.v")
SRC = os.path.join(RTL, "qis_wave_unit.v")

IVERILOG = shutil.which("iverilog") or r"D:\iverilog\bin\iverilog.exe"
VVP = shutil.which("vvp") or r"D:\iverilog\bin\vvp.exe"

MASK = 0xFFFF
GRID = 4
N = 16


def _run_rtl() -> dict:
    if not (os.path.exists(IVERILOG) and os.path.exists(VVP)):
        pytest.skip("iverilog/vvp 不可用")
    d = tempfile.mkdtemp(prefix="wave_unit_")
    try:
        exe = os.path.join(d, "tb.vvp")
        r = subprocess.run([IVERILOG, "-g2012", "-o", exe, "-s", "tb", TB, SRC],
                           capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        assert r.returncode == 0, "编译失败: %s" % (
            (r.stdout or "") + (r.stderr or ""))[-600:]
        run = subprocess.run([VVP, exe], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=120)
        out = {}
        for line in (run.stdout or "").splitlines():
            m = re.match(r"RESULT (\d+) re=(.*?) \| im=(.*?) \| we=(\d) gpr=(\w+) gprwe=(\d)",
                         line)
            if not m:
                continue
            tag = int(m.group(1))
            re_l = [int(x, 16) for x in m.group(2).split()]
            im_l = [int(x, 16) for x in m.group(3).split()]
            out[tag] = {"re": re_l, "im": im_l,
                        "we": m.group(4) == "1",
                        "gpr": int(m.group(5), 16),
                        "gprwe": m.group(6) == "1"}
        assert len(out) == 8, "testbench 应输出 8 组, 实到 %d" % len(out)
        return out
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ── 独立参考模型 (故意按 RTL 头部声明的语义重写, 不照抄 Verilog) ──
def _lanes():
    return ([0x0100 * (i + 1) for i in range(N)],
            [0x0020 * (i + 1) for i in range(N)])


def ref_wconv2d(re_l, im_l):
    out = []
    for gy in range(GRID):
        for gx in range(GRID):
            s = 0
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    sy = (gy + dy) % GRID
                    sx = (gx + dx) % GRID
                    s += re_l[sy * GRID + sx]
            out.append(s & MASK)
    return out, list(im_l)


def ref_wpool2d(re_l, im_l):
    o_re = [0] * N
    o_im = [0] * N
    for gy in range(0, GRID, 2):
        for gx in range(0, GRID, 2):
            blk = [(gy + dy) * GRID + (gx + dx) for dy in (0, 1) for dx in (0, 1)]
            o_re[gy * GRID + gx] = max(re_l[i] for i in blk)
            o_im[gy * GRID + gx] = (sum(im_l[i] for i in blk) >> 2) & MASK
    return o_re, o_im


def ref_wnorm2d(re_l, im_l):
    norm = sum(v * v for v in re_l)
    if norm == 0:
        return list(re_l), list(im_l)
    scale = (0x10000 << 8) // norm          # 整数除法, 会截断
    return ([(v * scale) >> 8 & MASK for v in re_l],
            [(v * scale) >> 8 & MASK for v in im_l])


def ref_wmix(re_l, im_l, w):
    return ([((a * w + b * (16 - w)) >> 4) & MASK for a, b in zip(re_l, im_l)],
            list(im_l))


def ref_ewadd(re_l, im_l):
    return [(a + b) & MASK for a, b in zip(re_l, im_l)], [0] * N


def ref_ewmul(re_l, im_l):
    return [((a * b) >> 8) & MASK for a, b in zip(re_l, im_l)], [0] * N


def ref_ewsum(re_l, im_l):
    return [0] * N, [0] * N, sum(re_l)


# ── 用例 ────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def rtl():
    return _run_rtl()


def test_wconv2d_matches_reference(rtl):
    re_l, im_l = _lanes()
    er, ei = ref_wconv2d(re_l, im_l)
    assert rtl[0]["re"] == er
    assert rtl[0]["im"] == ei
    assert rtl[0]["we"]


def test_wpool2d_matches_reference(rtl):
    re_l, im_l = _lanes()
    er, ei = ref_wpool2d(re_l, im_l)
    assert rtl[1]["re"] == er
    assert rtl[1]["im"] == ei


def test_wnorm2d_matches_reference(rtl):
    """这条同时记录一个真实特性: 输入幅值大时 scale 会被整数除法截断成 0。

    这不是 bug 而不是 —— 是"归一化"在定标 2^16 下的固有行为, 与既有 WNORM
    的 golden 口径同源。把它固化下来, 免得以后有人以为是硬件错。
    """
    re_l, im_l = _lanes()
    er, ei = ref_wnorm2d(re_l, im_l)
    assert rtl[2]["re"] == er
    assert rtl[2]["im"] == ei
    # 本用例的输入幅值确实导致 scale=0 —— 显式断言这一事实
    norm = sum(v * v for v in re_l)
    assert (0x10000 << 8) // norm == 0


def test_wmix_matches_reference(rtl):
    re_l, im_l = _lanes()
    er, ei = ref_wmix(re_l, im_l, 8)
    assert rtl[3]["re"] == er
    assert rtl[3]["im"] == ei


def test_ewop_matches_reference(rtl):
    re_l, im_l = _lanes()
    assert rtl[4]["re"] == ref_ewadd(re_l, im_l)[0]
    assert rtl[5]["re"] == ref_ewmul(re_l, im_l)[0]
    # EWSUM 归约进 gpr
    assert rtl[6]["gprwe"]
    assert rtl[6]["gpr"] == sum(re_l)
    assert not rtl[6]["we"]


def test_no_write_when_not_wave_op(rtl):
    """反向对照: 非波场指令时不得写任何东西。

    若这条不成立, 说明单元会污染 psi —— 那比不实现更糟。
    """
    assert not rtl[7]["we"]
    assert not rtl[7]["gprwe"]
    assert rtl[7]["re"] == [0] * N


# ── 接入流水线后: LAT_* 必须真被占用 ────────────────────────────
def _run_words(words, rtl=None):
    """跑任意指令序列 + HLT（`_run_prog` 只会拼 [op, (pad), nop, hlt]）。"""
    from nostos.backend import get_backend
    b = rtl or get_backend("qis_rtl")
    from nostos.isa.ssot import opcodes
    hlt = (opcodes()["OP_HLT"] & 0xFF) << 24
    return b.run_words(list(words) + [hlt], timeout=60)


def _run_prog(opcode: int, pad: int = 0, rtl=None):
    from nostos.backend import get_backend
    b = rtl or get_backend("qis_rtl")
    from nostos.isa.ssot import opcodes
    words = [(opcode & 0xFF) << 24]
    if pad:
        words.append(0)
    hlt = (opcodes()["OP_HLT"] & 0xFF) << 24
    nop = (opcodes()["OP_NOP"] & 0xFF) << 24
    return b.run_words(words + [nop, hlt], timeout=60)


@pytest.mark.skipif(not __import__("nostos.isa.rtl_check", fromlist=["iverilog_available"]).iverilog_available(),
                    reason="iverilog 不可用")
def test_wave_ops_consume_latency_on_real_core():
    """接入流水线后: cycles 必须 = 基线 + (LAT-1)。

    这是"波场指令不再空转"的硬证据 —— 集成前所有波场指令都与 NOP 同周期
    (说明什么都没算、延迟也没兑现)。

    ⚠️ **基线不硬编码**。基线是**流水线深度**的函数
    （实测 N 条 NOP + HLT → cycles = 11 + N），会随 RTL 流水级数变化。
    曾写死 `assert baseline == 7`，流水线加深后变成假红（实到 13）——
    而"每条波场指令比 NOP 多 LAT-1"这条**真正要守的不变式一直成立**。
    故这里改为：基线由 NOP 实测得出，另用「再加一条 NOP 必须恰好 +1 周期」
    守住"线性流水线"这个**形状**（形状变了才是真该报警的事）。
    """
    from nostos.backend import get_backend
    from nostos.isa.ssot import latencies, opcodes

    b = get_backend("qis_rtl")
    ops = opcodes()
    lat = latencies()
    nop = (ops["OP_NOP"] & 0xFF) << 24

    base = _run_prog(ops["OP_NOP"], rtl=b)          # = [nop, nop, hlt]
    assert base.data.get("halted") == 1
    baseline = int(base.data["cycles"])
    assert baseline > 0

    # 形状守卫：线性流水线 ⇒ 3 条 NOP 应比 2 条 NOP 恰好多 1 周期。
    plus1 = _run_words([nop, nop, nop], rtl=b)
    assert plus1.data.get("halted") == 1
    assert int(plus1.data["cycles"]) == baseline + 1, (
        "流水线形状变了：3 条 NOP 期望 %d 周期，实到 %s"
        % (baseline + 1, plus1.data.get("cycles")))

    for name in ("WCONV2D", "WPOOL2D", "WNORM2D", "WMIX", "EWADD", "EWMUL"):
        pad = 1 if name.startswith("EW") else 0
        r = _run_prog(ops["OP_" + name], pad=pad, rtl=b)
        assert r.data.get("halted") == 1, "%s 未停机" % name
        got = int(r.data["cycles"])
        want = baseline + int(lat["LAT_" + name]) - 1
        assert got == want, "%s: cycles=%d, 期望 %d (基线%d + LAT%d-1)" % (
            name, got, want, baseline, lat["LAT_" + name])


@pytest.mark.skipif(not __import__("nostos.isa.rtl_check", fromlist=["iverilog_available"]).iverilog_available(),
                    reason="iverilog 不可用")
def test_wop_1d_is_unaffected_by_wave_unit():
    """反向对照: 1D WOP 走 ALU, 不受波场单元影响 —— 周期不应变。

    若这条不成立, 说明我把 WOP 也误接到波场单元了。
    """
    from nostos.backend import get_backend
    from nostos.isa.ssot import opcodes

    b = get_backend("qis_rtl")
    ops = opcodes()
    nop = _run_prog(ops["OP_NOP"], rtl=b)
    wop = _run_prog(ops["OP_WCONV"], rtl=b)
    assert int(wop.data["cycles"]) == int(nop.data["cycles"])
