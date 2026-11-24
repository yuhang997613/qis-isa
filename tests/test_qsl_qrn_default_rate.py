#!/usr/bin/env python3
"""QRN 缺省率定案 (P0, 2026-10-08): 单参 ``qrn(f)`` 必须落到 ISA 的"未指定"编码 ``imm = 0``。

背景（全部取自源码/SSOT, 不猜）:

* ``qrn`` 的重整化率**就是**编码字段 ``imm[7:0]`` —— SSOT ``qis_rtl/qis_pkg.vh:62``
  写明 "rate 为操作数字段"; ``qis_rtl/qis_qext.v:36`` 与 ``qslc/src/sim.rs`` 的 QRN 执行臂
  都取 ``imm`` 低 8 位做除数, 且 ``imm[7:0] == 0`` ⇒ ``rate = 1``。
* ISA 对"省略率"**没有**定义: 硬件永远看到一条 ``imm``, 所以"省略"纯粹是前端概念。
  硬件唯一指定的"未指定"编码就是 ``imm = 0``（⇒ rate 1）。
* 前端过去用共享的 ``imm = args.len()`` 当缺省, 对 ``qrn(f)`` 得到 ``2`` —— 那是把内建名
  也算作操作数的产物, 没有任何 ISA 依据, 而且会让 ``qrn(f)`` **静默变成"除以 2"**,
  与硬件默认恰好相反。

定案: 率取不到字面量 ⇒ ``imm = 0``。显式率（字面量 / HConst 别名）路径不变。

反向对照（本文件自己证明不是空转）:
* ``qrn(f, 2)`` 与 ``qrn(f, 4)`` 必须分别得到 ``#2`` / ``#4`` —— 同一个探针能区分，
  所以"``qrn(f)`` 得到 0"不是因为探针读不出率。
* 把编译产物的 imm 字段就地改成别的值，解码器必须跟着变 —— 证明读的是真 imm。
* 语义侧: ``qload(7); qrn(f)`` 的 ``psi[0]`` 应保持 7（rate 1），``qrn(f, 2)`` 应得 3。
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
_EXE = REPO / "target" / "release" / ("qslc.exe" if sys.platform == "win32" else "qslc")


def _load_qis2():
    """复用独立仿真器自带的 QIS2 解码器（不复写一份容器解析）。"""
    path = REPO / "qslc" / "tests" / "independent_sim" / "qis2.py"
    spec = importlib.util.spec_from_file_location("_qis2_qrn_default_rate", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_qis2_qrn_default_rate"] = mod   # dataclass 需要模块已在 sys.modules 里
    spec.loader.exec_module(mod)
    return mod


QIS2 = _load_qis2()


def _require_binary() -> Path:
    if not _EXE.is_file():
        # skipped 不算通过: 缺编译器就是缺证据, 直接红。
        pytest.fail(f"qslc release 二进制不存在: {_EXE}\n先跑: cargo build -p qslc --release")
    return _EXE


def _prog(qrn_call: str) -> str:
    return (
        "fn main() {\n"
        "    let a: wave = qload(7);\n"
        f"    let b: wave = {qrn_call};\n"
        "    let e: scalar = qenergy(b);\n"
        "    return e;\n"
        "}\n"
    )


def _compile_and_decode(tmp_path: Path, qrn_call: str):
    tmp_path.mkdir(parents=True, exist_ok=True)
    exe = _require_binary()
    src = tmp_path / "probe.qs"
    out = tmp_path / "probe.qis2"
    src.write_text(_prog(qrn_call), encoding="utf-8")
    cp = subprocess.run([str(exe), "compile", str(src), "-o", str(out)],
                        cwd=REPO, capture_output=True, text=True,
                        encoding="utf-8", errors="replace", timeout=60)
    assert cp.returncode == 0, f"编译失败: {cp.stdout}\n{cp.stderr}"
    image = QIS2.load(str(out))
    qrn = [i for i in image.instructions if i.mnemonic == "qrn"]
    assert len(qrn) == 1, f"期望恰好一条 qrn, 实得 {len(qrn)}"
    return qrn[0], out


def _psi0_re(out: Path) -> int:
    exe = _require_binary()
    cp = subprocess.run([str(exe), "sim", str(out), "--dump"],
                        cwd=REPO, capture_output=True, text=True,
                        encoding="utf-8", errors="replace", timeout=60)
    assert cp.returncode == 0, f"仿真失败: {cp.stdout}\n{cp.stderr}"
    m = re.search(r"psi\[\s*0\]:\s*re=0x([0-9A-Fa-f]+)", cp.stdout)
    assert m, "仿真输出里找不到 psi[0] 的 re 值"
    return int(m.group(1), 16)


# ── 主断言 ────────────────────────────────────────────────────────────

def test_omitted_rate_encodes_isa_unspecified_imm_zero(tmp_path):
    """单参 ``qrn(f)`` ⇒ ``imm = 0``（ISA 的"未指定"编码, 硬件 ⇒ rate 1）。"""
    ins, _ = _compile_and_decode(tmp_path, "qrn(a)")
    assert ins.imm == 0, (
        f"qrn(f) 的 imm 应为 0（硬件未指定编码）, 实得 {ins.imm}。"
        "若退回 `imm = args.len()`(=2) 本测试必须红。"
    )


def test_explicit_rate_still_reaches_imm(tmp_path):
    """显式率路径不受影响: ``qrn(f, 2)`` ⇒ 2, ``qrn(f, 4)`` ⇒ 4, ``qrn(f, 0)`` ⇒ 0。"""
    assert _compile_and_decode(tmp_path / "r2", "qrn(a, 2)")[0].imm == 2
    assert _compile_and_decode(tmp_path / "r4", "qrn(a, 4)")[0].imm == 4
    assert _compile_and_decode(tmp_path / "r0", "qrn(a, 0)")[0].imm == 0


def test_probe_is_sensitive_not_vacuous(tmp_path):
    """反向对照: 同一探针能区分 #2 与 #4 —— 否则上面的 0 可能只是"读不出率"。"""
    i2 = _compile_and_decode(tmp_path / "a", "qrn(a, 2)")[0].imm
    i4 = _compile_and_decode(tmp_path / "b", "qrn(a, 4)")[0].imm
    assert i2 != i4, "探针对显式率不敏感, 无法支撑缺省率断言"
    assert {i2, i4} == {2, 4}


def test_decoder_actually_reads_the_imm_field(tmp_path):
    """守卫自身: 就地改掉产物里 QRN 的 imm, 解码器必须跟着变。

    若解码器其实在读一个常量（或读错字段）, 这个对照会红。
    """
    ins, out = _compile_and_decode(tmp_path, "qrn(a, 4)")
    assert ins.imm == 4
    data = bytearray(out.read_bytes())
    offset = QIS2.HEADER_LEN + 4 * ins.addr
    word = int.from_bytes(data[offset:offset + 4], "little")
    word = (word & ~(0xFFF << 20)) | (7 << 20)   # imm 字段 = 位 20..31
    data[offset:offset + 4] = word.to_bytes(4, "little")
    data[-4:] = sum(data[:-4]).to_bytes(4, "little")   # 重算尾部校验和
    patched = out.with_name("patched.qis2")
    patched.write_bytes(data)
    qrn = [i for i in QIS2.load(str(patched)).instructions if i.mnemonic == "qrn"]
    assert len(qrn) == 1, "改 imm 后解码器应仍能解出恰好一条 qrn"
    assert qrn[0].imm == 7, "解码器没有跟着 imm 字段变 —— 读的不是真 imm"


def test_omitted_rate_means_rate_one_semantically(tmp_path):
    """语义侧: ``qload(7); qrn(f)`` 不改变 psi[0]（rate 1）, 而 ``qrn(f, 2)`` 得 7//2=3。"""
    _, out_one = _compile_and_decode(tmp_path / "one", "qrn(a)")
    _, out_two = _compile_and_decode(tmp_path / "two", "qrn(a, 2)")
    assert _psi0_re(out_one) == 7, "缺省率应为 1（不改动车道）, 实测 psi[0] != 7"
    assert _psi0_re(out_two) == 3, "rate=2 应把 7 整除成 3"
