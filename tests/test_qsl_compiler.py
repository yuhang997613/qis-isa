#!/usr/bin/env python3
"""
QSL 编译器端到端测试 — QSL 源码 → QIS2 二进制

测试场景:
1. 基础编译: 简单 QSL 程序 → QIS2 二进制
2. 指令编码: 各指令族 (QOP/WOP/MOP/TOP/POP/EMQ/BRH/LSU/SYS) 编码正确性
3. 词法分析: Lexer token 化
4. 语法分析: Parser AST 构建
5. 端到端: 真实 .qs 文件编译
6. 二进制格式: QIS2 magic + 指令流
7. 优化通道: compile_optimized
"""

import sys
import os
import struct

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from qsl_compiler_v2 import (
    QSLCompilerV2, QIS_MAGIC, Lexer, Parser,
    encode_qop, encode_wop, encode_mop, encode_top,
    encode_sys, encode_pop, encode_emq, encode_brh, encode_lsu,
    encode_op, encode_mop_2d, encode_ewop, encode_wop2d,
    OP_QLOAD, OP_QFFT, OP_QIFFT, OP_QFT, OP_QWT, OP_QENERGY, OP_QENT, OP_QQ,
    OP_WCONV2D, OP_WPOOL2D, OP_WNORM2D, OP_EWADD, OP_EWMUL, OP_EWSUM,
)

REPO_ROOT = os.path.join(os.path.dirname(__file__), '..')
QIS_PKG = os.path.join(REPO_ROOT, 'qis_rtl', 'qis_pkg.vh')


def _rtl_legal_opcodes():
    """从 qis_pkg.vh (RTL SSOT) 读出合法操作码集合.

    编码测试一律以 RTL SSOT 为准, 不在测试里硬编码期望字节 ——
    否则 ISA 扩族时测试会先于实现"过期", 或更糟: 把错发字节冻成"通过"。
    """
    import re
    with open(QIS_PKG, encoding='utf-8', errors='ignore') as f:
        text = f.read()
    ops = {int(v, 16) for v in
           re.findall(r"`define\s+OP_\w+\s+8'h([0-9A-Fa-f]{2})", text)}
    assert len(ops) >= 72, f"qis_pkg.vh 操作码过少 ({len(ops)}), 解析可能失败"
    return ops


# ─── 测试 1: 基础编译 ─────────────────────────────────────────

def test_compile_simple_program():
    """简单 QSL 程序应编译为 QIS2 二进制."""
    src = "wave x = load(0, 8)\nstore(x, 0x100)\nexport\n"
    c = QSLCompilerV2()
    binary = c.compile(src)
    assert binary[:4] == QIS_MAGIC, f"Missing QIS2 magic: {binary[:4]}"
    assert len(binary) > 4, "Binary too short"


def test_compile_empty_program():
    """空程序应至少产生 magic 头."""
    c = QSLCompilerV2()
    binary = c.compile("")
    assert binary[:4] == QIS_MAGIC


def test_compile_with_comments():
    """注释应被跳过不影响编译."""
    src = "// 这是注释\nwave x = load(0, 4)\n// 另一行注释\nstore(x, 0)\nexport\n"
    c = QSLCompilerV2()
    binary = c.compile(src)
    assert binary[:4] == QIS_MAGIC
    assert len(binary) > 4


# ─── 测试 2: 指令编码 ─────────────────────────────────────────

def test_encode_qop():
    """QOP v3.4: 波场语义各自有独立操作码, 且全部落在 0x0 族并存在于 SSOT.

    v2.1 用 encode_qop(subclass, quant, phase) 把 subclass 压进 bits[5:4] (即族
    半字节), 于是 load→QWT(0x08)、qft→MRT(0x24)、energy→TTC(0x30)、ifft→0x2A。
    这些都是"合法但译错"——比非法更危险, 因为扫描器看不出来。
    """
    legal = _rtl_legal_opcodes()
    for op in (OP_QQ, OP_QLOAD, OP_QFFT, OP_QIFFT, OP_QFT, OP_QWT, OP_QENERGY, OP_QENT):
        data = encode_op(op, b'\x01')
        assert data[0] == op, f"encode_op 未保持操作码: {data[0]:#04x} != {op:#04x}"
        assert data[0] >> 4 == 0x0, f"QOP 族位错误: {data[0]:#04x}"
        assert data[0] in legal, f"QOP 操作码不在 SSOT: {data[0]:#04x}"


def test_encode_qop_legacy_deprecated():
    """v2.1 的 encode_qop 必须发出 DeprecationWarning (防止新代码误用)."""
    import warnings
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        encode_qop(0, 1, 0, b'\x01')
    assert any(issubclass(w.category, DeprecationWarning) for w in caught), (
        "encode_qop 未发出 DeprecationWarning, 废弃标记可能被回退")


def test_encode_wop():
    """WOP v3.4: b0 只放操作码, 绝不随 head/tail/param 漂移.

    v2.1 把 head&3 塞进 b0 的 bits[1:0], 实测在 317 条真实指令里造成 65 条
    RTL 非法 (占全部非法指令的 52%) —— 这是本仓库最大的单一 ISA 故障,
    本测试即它的回归闸门: 同一 subclass 在任何操作数组合下 b0 必须唯一。
    """
    legal = _rtl_legal_opcodes()
    by_sub = {}
    for sub in range(4):
        for head in range(4):
            for tail in (0, 3, 15):
                for param in (0, 2, 9):
                    data = encode_wop(sub, head, tail, param)
                    assert len(data) >= 3, f"WOP 长度不足: {len(data)}"
                    assert data[0] >> 4 == 0x1, f"WOP 族位错误: {data[0]:#04x}"
                    assert data[0] in legal, f"WOP 操作码不在 SSOT: {data[0]:#04x}"
                    by_sub.setdefault(sub, set()).add(data[0])
    for sub, b0s in by_sub.items():
        assert len(b0s) == 1, (
            f"WOP sub={sub} 的 opcode 字节随操作数漂移: "
            f"{sorted(hex(x) for x in b0s)} —— 操作数不得压进 b0")


def test_encode_wop2d():
    """WOP 2D: rows 同样不得占用 b0 (与 encode_wop 同源故障)."""
    legal = _rtl_legal_opcodes()
    by_sub = {}
    for sub in range(4):
        for rows in range(4):
            data = encode_wop2d(sub, rows, 3, 3)
            assert data[0] >> 4 == 0x1, f"WOP2D 族位错误: {data[0]:#04x}"
            assert data[0] in legal, f"WOP2D 操作码不在 SSOT: {data[0]:#04x}"
            by_sub.setdefault(sub, set()).add(data[0])
    for sub, b0s in by_sub.items():
        assert len(b0s) == 1, f"WOP2D sub={sub} 的 b0 随 rows 漂移: {[hex(x) for x in b0s]}"


def test_encode_mop():
    """MOP v3.4: 按助记符取码; MOP 落 0x2 族, MOPX 扩展落 0xE 族.

    v2.1 用 (subclass&7)<<1 把子类放 bits[3:1], 与 SSOT 的 bits[3:2] 错位,
    MQX/MCL/MTR 落到 0x22/0x26/0x2A 等未定义字节, subclass 4/5 甚至跨进 TOP 族。
    """
    legal = _rtl_legal_opcodes()
    expected_fam = {'msp': 0x2, 'mrt': 0x2, 'mac': 0x2, 'mma': 0x2,
                    'mqx': 0xE, 'mmv': 0xE, 'mcl': 0xE, 'mtr': 0xE}
    for name, fam in expected_fam.items():
        for src, dst in ((0, 0), (1, 2), (63, 15)):
            data = encode_mop(name, src, dst, 0)
            assert data[0] >> 4 == fam, (
                f"MOP {name} 族位错误: {data[0]:#04x}, 期望 0x{fam:X}x")
            assert data[0] in legal, f"MOP {name} 操作码不在 SSOT: {data[0]:#04x}"


def test_encode_mop_2d():
    """2D 波场扶正到 WOPX (0xCx): 与 MAC/MMA 脱钩, 不再撞 QOP 的 ifft."""
    legal = _rtl_legal_opcodes()
    for sub, want in ((4, OP_WCONV2D), (5, OP_WPOOL2D), (6, OP_WNORM2D)):
        data = encode_mop_2d(sub, 8, 8, 3)
        assert data[0] == want, f"mop_2d sub={sub} 发出 {data[0]:#04x}, 期望 {want:#04x}"
        assert data[0] >> 4 == 0xC, f"WOPX 族位错误: {data[0]:#04x}"
        assert data[0] in legal, f"WOPX 操作码不在 SSOT: {data[0]:#04x}"


def test_encode_ewop():
    """EWOP 补全: 0xDx 族 3 条, 8B 定长 (较 4B 指令多一个字).

    v2.1 的 EWOP 用 0x2E (MOP subclass 7), 该字节只存在于 Python 解码面,
    RTL 与 qis_pkg.vh 均无 —— 真实产物里 13 条指令直接判非法。
    8B 定长意味着 qis_pipeline.v 的 IF 阶段必须 PC+2 (if_is_ewop)。
    """
    legal = _rtl_legal_opcodes()
    for sub, want in ((0, OP_EWADD), (1, OP_EWMUL), (2, OP_EWSUM)):
        # dim 两种写法 (int / (hi, lo)) 都必须能编码 —— 默认值曾为元组而实现按 int
        # 运算, 用默认参数调用直接 TypeError
        for dim in (0, 64, (4, 4)):
            data = encode_ewop(sub, 1, 2, 3, dim)
            assert data[0] == want, f"ewop sub={sub} 发出 {data[0]:#04x}, 期望 {want:#04x}"
            assert data[0] >> 4 == 0xD, f"EWOP 族位错误: {data[0]:#04x}"
            assert data[0] in legal, f"EWOP 操作码不在 SSOT: {data[0]:#04x}"
            assert len(data) == 8, f"EWOP 应为 8B 定长, 实得 {len(data)}B"
    # 默认参数必须可用 (回归: 默认值为元组时必崩)
    assert len(encode_ewop(0, 1, 2, 3)) == 8


def test_encode_sys():
    """SYS (系统操作) 编码."""
    data = encode_sys(0, 1, 2, 3, 0)
    assert len(data) >= 1


def test_encode_brh():
    """BRH (分支操作) 编码."""
    data = encode_brh(0, 1, 2, 3, 0)
    assert len(data) >= 1


def test_encode_lsu():
    """LSU (加载存储) 编码."""
    data = encode_lsu(0, 1, 2, 3, 0)
    assert len(data) >= 1


def test_encode_pop():
    """POP (光子操作) 编码."""
    data = encode_pop(0, 0)
    assert len(data) >= 1


def test_encode_emq():
    """EMQ (电磁量子) 编码."""
    data = encode_emq(0, 0)
    assert len(data) >= 1


# ─── 测试 3: 词法分析 ─────────────────────────────────────────

def test_lexer_tokenize():
    """Lexer 应正确 token 化基本 QSL 语句."""
    src = "wave x = load(0, 8)"
    lexer = Lexer(src)
    tokens = lexer.tokenize()
    assert len(tokens) > 0
    # 第一个 token 应是 'wave' 关键字
    assert tokens[0].value == 'wave' or str(tokens[0].value) == 'wave'


def test_lexer_skips_comments():
    """Lexer 应跳过注释."""
    src = "// comment\nwave x = 1"
    lexer = Lexer(src)
    tokens = lexer.tokenize()
    # 不应有 'comment' token
    values = [str(t.value) for t in tokens]
    assert 'comment' not in values


# ─── 测试 4: 语法分析 ─────────────────────────────────────────

def test_parser_basic():
    """Parser 应解析基本程序."""
    src = "wave x = load(0, 8)\nstore(x, 0)\n"
    tokens = Lexer(src).tokenize()
    parser = Parser(tokens)
    prog = parser.parse_program()
    assert prog is not None
    assert hasattr(prog, 'stmts') or hasattr(prog, 'statements')


# ─── 测试 5: 真实 .qs 文件编译 ────────────────────────────────

def test_compile_demo_qsl():
    """demo_qsl.qs 应成功编译."""
    c = QSLCompilerV2()
    qis = c.compile_file('demo_qsl.qs')
    assert qis[:4] == QIS_MAGIC
    assert len(qis) > 10, f"Binary too short: {len(qis)}"


def test_compile_weave_ai_demo():
    """weave_ai_demo.qs 应成功编译."""
    c = QSLCompilerV2()
    qis = c.compile_file('weave_ai_demo.qs')
    assert qis[:4] == QIS_MAGIC


def test_compile_test_lsu():
    """test_lsu.qs 为 BRH/LSU 汇编方言 (jal/st/ld/halt + 标签), 非 QSL 语法:
    解析器必须快速报 SyntaxError 而非挂起 (2026-08-15 恢复后加固)."""
    c = QSLCompilerV2()
    try:
        c.compile_file('test_lsu.qs')
        raise AssertionError("BRH/LSU 汇编方言不应被 QSL 解析器接受")
    except SyntaxError:
        pass


def test_compile_test_branch():
    """test_branch.qs 为 BRH 汇编方言 (jmp/beq/bne/jal + 标签), 非 QSL 语法:
    解析器必须快速报 SyntaxError 而非挂起 (2026-08-15 恢复后加固)."""
    c = QSLCompilerV2()
    try:
        c.compile_file('test_branch.qs')
        raise AssertionError("BRH 汇编方言不应被 QSL 解析器接受")
    except SyntaxError:
        pass


# ─── 测试 6: 二进制格式 ───────────────────────────────────────

def test_binary_magic_header():
    """编译输出应以 QIS2 magic 开头."""
    c = QSLCompilerV2()
    binary = c.compile("wave x = load(0, 4)\nexport\n")
    assert binary[:4] == b'QIS2'


def test_binary_has_instructions():
    """编译输出应在 magic 之后有指令字节."""
    c = QSLCompilerV2()
    binary = c.compile("wave x = load(0, 4)\nstore(x, 0)\nexport\n")
    assert len(binary) > 4, "No instructions after magic"


def test_compile_and_save():
    """compile + save_binary 应产生可读文件."""
    import tempfile
    c = QSLCompilerV2()
    c.compile("wave x = load(0, 4)\nexport\n")
    with tempfile.NamedTemporaryFile(suffix='.qis2', delete=False) as f:
        tmp = f.name
    c.save_binary(tmp)
    assert os.path.exists(tmp)
    with open(tmp, 'rb') as f:
        data = f.read()
    assert data[:4] == QIS_MAGIC
    os.unlink(tmp)


# ─── 测试 7: 优化通道 ─────────────────────────────────────────

def test_compile_optimized_level0():
    """level=0 应等价于普通编译."""
    src = "wave x = load(0, 4)\nstore(x, 0)\nexport\n"
    c = QSLCompilerV2()
    binary, opt_log = c.compile_optimized(src, level=0)
    assert binary[:4] == QIS_MAGIC


def test_compile_optimized_level2():
    """level=2 应尝试优化 (可能因依赖缺失而回退)."""
    src = "wave x = load(0, 4)\nstore(x, 0)\nexport\n"
    c = QSLCompilerV2()
    binary, opt_log = c.compile_optimized(src, level=2)
    assert binary[:4] == QIS_MAGIC


# ─── Main ──────────────────────────────────────────────────────

def run_all():
    tests = [
        test_compile_simple_program,
        test_compile_empty_program,
        test_compile_with_comments,
        test_encode_qop,
        test_encode_qop_legacy_deprecated,
        test_encode_wop,
        test_encode_wop2d,
        test_encode_mop,
        test_encode_mop_2d,
        test_encode_ewop,
        test_encode_sys,
        test_encode_brh,
        test_encode_lsu,
        test_encode_pop,
        test_encode_emq,
        test_lexer_tokenize,
        test_lexer_skips_comments,
        test_parser_basic,
        test_compile_demo_qsl,
        test_compile_weave_ai_demo,
        test_compile_test_lsu,
        test_compile_test_branch,
        test_binary_magic_header,
        test_binary_has_instructions,
        test_compile_and_save,
        test_compile_optimized_level0,
        test_compile_optimized_level2,
    ]
    passed = 0
    failed = 0
    for fn in tests:
        try:
            fn()
            print(f"  [OK ] {fn.__name__}")
            passed += 1
        except AssertionError as e:
            print(f"  [FAIL] {fn.__name__}: {e}")
            failed += 1
        except Exception as e:
            print(f"  [ERR ] {fn.__name__}: {type(e).__name__}: {e}")
            failed += 1
    print(f"\n  {passed}/{passed + failed} passed")
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(run_all())
