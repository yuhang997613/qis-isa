# Tests for llvm_qis_backend.qis_llvm_emitter
import os
import struct
import sys
import pytest

PROJ_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, PROJ_ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from llvm_qis_backend.qis_llvm_emitter import (
    QISAsmParser, QISAsmEmitter, QIS2Writer, QISInstruction, Op,
    emit_qis2, emit_assembly,
    encode_qwt, encode_wconv, encode_wnorm, encode_barrier,
    LLVMIRMatcher, match_to_qis,
)


# ═══════════════════════════════════════════════════════════════
# 编码/解码
# ═══════════════════════════════════════════════════════════════

class TestEncoding:
    def test_encode_qwt(self):
        w = encode_qwt(3, 5)
        # 0x08 | (3 << 6) | (5 << 10)
        expected = 0x08 | (3 << 6) | (5 << 10)
        assert w == expected

    def test_encode_wconv(self):
        w = encode_wconv(4, 5, 7, kernel_size=4)
        expected = 0x10 | (4 << 6) | (5 << 10) | (7 << 14) | (4 << 18)
        assert w == expected

    def test_encode_barrier(self):
        # BARRIER (0xF0) 在 6-bit 字段下截断为 0x30
        # 这是 qis_debugger 二进制格式的已知问题
        w = encode_barrier()
        assert w == 0x30  # 0xF0 & 0x3F = 0x30

    def test_decode_word_roundtrip(self):
        """编码-解码-再编码应保持一致 (排除 SYS 指令因 6-bit 冲突)."""
        from llvm_qis_backend.qis_llvm_emitter.instr_emitter import encode_inst, decode_word
        cases = [
            (Op.QWT, 3, 5, 0, 0),
            (Op.WCONV, 4, 5, 7, 8),
            (Op.WNORM, 8, 5, 0, 0),
            (Op.MRT, 2, 3, 0, 0xAB),
            (Op.MAC, 5, 1, 2, 0),
        ]
        for op, rd, rs1, rs2, imm in cases:
            w = encode_inst(op, rd, rs1, rs2, imm)
            d = decode_word(w)
            w2 = encode_inst(d.op, d.rd, d.rs1, d.rs2, d.imm)
            assert w == w2, f"Roundtrip failed for {op.name}: 0x{w:08X} -> 0x{w2:08X}"

    def test_encode_out_of_range(self):
        """越界参数应抛 ValueError."""
        from llvm_qis_backend.qis_llvm_emitter.instr_emitter import encode_inst
        with pytest.raises(ValueError):
            encode_inst(Op.QWT, 16, 0, 0, 0)  # rd=16 越界
        with pytest.raises(ValueError):
            encode_inst(Op.QWT, 0, 16, 0, 0)  # rs1=16 越界
        with pytest.raises(ValueError):
            encode_inst(Op.QWT, 0, 0, 16, 0)  # rs2=16 越界


# ═══════════════════════════════════════════════════════════════
# 汇编解析
# ═══════════════════════════════════════════════════════════════

class TestAsmParser:
    def test_parse_qwt(self):
        insts = QISAsmParser().parse("qwt r3, r5")
        assert len(insts) == 1
        assert insts[0].op == Op.QWT
        assert insts[0].rd == 3
        assert insts[0].rs1 == 5

    def test_parse_wconv_with_imm(self):
        insts = QISAsmParser().parse("wconv r4, r3, r5, #0x08")
        assert insts[0].op == Op.WCONV
        assert insts[0].rd == 4
        assert insts[0].rs1 == 3
        assert insts[0].rs2 == 5
        assert insts[0].imm == 0x08

    def test_parse_barrier(self):
        insts = QISAsmParser().parse("barrier")
        assert insts[0].op == Op.BARRIER

    def test_parse_with_comments(self):
        text = """
        ; this is a comment
        qwt r3, r5   // inline comment
        nop
        """
        insts = QISAsmParser().parse(text)
        assert len(insts) == 2
        assert insts[0].op == Op.QWT
        assert insts[1].op == Op.NOP

    def test_parse_invalid_op(self):
        with pytest.raises(SyntaxError):
            QISAsmParser().parse("foo r0, r1")

    def test_parse_missing_operands(self):
        with pytest.raises(SyntaxError):
            QISAsmParser().parse("qwt r3")  # 缺 rs1


# ═══════════════════════════════════════════════════════════════
# QIS2 写入
# ═══════════════════════════════════════════════════════════════

class TestQIS2Writer:
    def test_write_header(self):
        insts = [QISInstruction(op=Op.QWT, rd=3, rs1=5)]
        data = QIS2Writer().write(insts)
        assert data[:4] == b"QIS2"
        assert struct.unpack("<H", data[4:6])[0] == 1  # version
        assert struct.unpack("<I", data[6:10])[0] == 1  # n_insts

    def test_write_multi(self):
        insts = [
            QISInstruction(op=Op.QWT, rd=3, rs1=5),
            QISInstruction(op=Op.WNORM, rd=4, rs1=3),
            QISInstruction(op=Op.BARRIER),
            QISInstruction(op=Op.HLT),
        ]
        data = QIS2Writer().write(insts)
        n = struct.unpack("<I", data[6:10])[0]
        assert n == 4
        # 每条指令 4 字节, 总长度 = 10 + 4*4 = 26
        assert len(data) == 10 + 4 * 4

    def test_roundtrip_with_qis_debugger(self):
        """与 qis_debugger.load_qis_binary 兼容 (排除 SYS 指令)."""
        try:
            from qis_debugger import load_qis_binary
        except ImportError:
            pytest.skip("qis_debugger unavailable")

        import tempfile
        # 注: BARRIER/NOP/HLT 在 6-bit 字段下与 TTC/QTM/QTUNN 冲突
        insts = [
            QISInstruction(op=Op.QWT, rd=3, rs1=5),
            QISInstruction(op=Op.WCONV, rd=4, rs1=3, rs2=5, imm=4),
            QISInstruction(op=Op.WNORM, rd=6, rs1=4),
        ]
        data = QIS2Writer().write(insts)
        with tempfile.NamedTemporaryFile(suffix=".qis2", delete=False) as f:
            f.write(data)
            path = f.name
        try:
            loaded = load_qis_binary(path)
            assert len(loaded) == 3
            assert loaded[0].op.value == Op.QWT.value
            assert loaded[0].rd == 3
            assert loaded[0].rs1 == 5
        finally:
            os.unlink(path)


# ═══════════════════════════════════════════════════════════════
# LLVM IR 模式匹配
# ═══════════════════════════════════════════════════════════════

class TestPatternMatch:
    def _wrap_in_function(self, body: str) -> str:
        """把 IR 指令包在 define 函数内."""
        return f"define i32 @f(i32 %a, i32 %b) {{\n  {body}\n  ret i32 %a\n}}"

    def test_parse_ir(self):
        ir_text = """
define i32 @foo(i32 %a, i32 %b) {
  %1 = add i32 %a, %b
  %2 = mul i32 %1, %a
  ret i32 %2
}
"""
        matcher = LLVMIRMatcher()
        ir = matcher.parse(ir_text)
        assert ir.name == "foo"
        assert len(ir.insts) == 3
        assert ir.insts[0].opcode == "add"
        assert ir.insts[1].opcode == "mul"
        assert ir.insts[2].opcode == "ret"

    def test_add_to_qq(self):
        ir = self._wrap_in_function("%1 = add i32 %a, %b")
        insts = match_to_qis(ir)
        assert any(i.op == Op.QQ for i in insts), f"No QQ in: {insts}"

    def test_xor_to_qent(self):
        ir = self._wrap_in_function("%1 = xor i32 %a, %b")
        insts = match_to_qis(ir)
        assert any(i.op == Op.QENT for i in insts), f"No QENT in: {insts}"

    def test_fmul_to_wconv(self):
        ir = self._wrap_in_function("%1 = fmul float %a, %b")
        insts = match_to_qis(ir)
        assert any(i.op == Op.WCONV for i in insts), f"No WCONV in: {insts}"

    def test_full_function(self):
        ir_text = """
define i32 @kernel(i32 %a, i32 %b) {
  %1 = mul i32 %a, %b
  %2 = xor i32 %1, %a
  ret i32 %2
}
"""
        insts = match_to_qis(ir_text)
        ops = [i.op for i in insts]
        # 期望: QQ (mul) + QENT (xor) + HLT (ret)
        assert Op.QQ in ops
        assert Op.QENT in ops
        assert Op.HLT in ops

    def test_ir_comments_skipped(self):
        ir_text = """
; leading comment
define void @bar() {
  ; inside comment
  ret void
}
"""
        matcher = LLVMIRMatcher()
        ir = matcher.parse(ir_text)
        assert ir.name == "bar"
        assert len(ir.insts) == 1


# ═══════════════════════════════════════════════════════════════
# 端到端
# ═══════════════════════════════════════════════════════════════

class TestE2E:
    def test_emit_qis2_from_assembly(self):
        asm = "qwt r3, r5\nbarrier\nhlt"
        data = emit_qis2(asm)
        assert data[:4] == b"QIS2"
        n = struct.unpack("<I", data[6:10])[0]
        assert n == 3

    def test_emit_qis2_from_insts(self):
        insts = [
            QISInstruction(op=Op.QWT, rd=3, rs1=5),
            QISInstruction(op=Op.BARRIER),
        ]
        data = emit_qis2(insts)
        n = struct.unpack("<I", data[6:10])[0]
        assert n == 2

    def test_emit_assembly_roundtrip(self):
        asm = "qwt r3, r5\nwconv r4, r3, r5, #0x04\nhlt"
        result = emit_assembly(asm)
        assert "qwt" in result
        assert "wconv" in result
        assert "hlt" in result


# ═══════════════════════════════════════════════════════════════
# 指令族分类
# ═══════════════════════════════════════════════════════════════

class TestFamily:
    @pytest.mark.parametrize("op,expected_family", [
        (Op.QQ, "QOP"), (Op.QFT, "QOP"), (Op.QWT, "QOP"), (Op.QENT, "QOP"),
        (Op.WCONV, "WOP"), (Op.WATT, "WOP"), (Op.WPOOL, "WOP"), (Op.WNORM, "WOP"),
        (Op.MSP, "MOP"), (Op.MRT, "MOP"), (Op.MAC, "MOP"), (Op.MMA, "MOP"),
        (Op.TTC, "TOP"), (Op.QTM, "TOP"), (Op.QTUNN, "TOP"),
        (Op.BARRIER, "SYS"), (Op.NOP, "SYS"), (Op.HLT, "SYS"),
    ])
    def test_family_classification(self, op, expected_family):
        inst = QISInstruction(op=op)
        assert inst.family() == expected_family
