# Tests for gcc_qis_backend.qis_gcc_emitter
import os
import sys
import pytest

PROJ_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, PROJ_ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from llvm_qis_backend.qis_llvm_emitter import QISInstruction, Op
from gcc_qis_backend.qis_gcc_emitter import (
    QISPeephole, PeepholePattern,
    match_mul_add_to_mac, match_xor_to_qent, match_repeated_qwt,
    rewrite_mul_add_to_mac, rewrite_xor_to_qent, apply_peephole,
    DEFAULT_PATTERNS,
)


# ═══════════════════════════════════════════════════════════════
# 模式匹配
# ═══════════════════════════════════════════════════════════════

class TestPatternMatching:
    def test_match_mul_add(self):
        window = [
            QISInstruction(op=Op.QQ, rd=3, rs1=1, rs2=2, imm=1),
            QISInstruction(op=Op.QQ, rd=4, rs1=3, rs2=5, imm=0),
        ]
        assert match_mul_add_to_mac(window)

    def test_no_match_mul_add_wrong_imm(self):
        window = [
            QISInstruction(op=Op.QQ, rd=3, rs1=1, rs2=2, imm=2),  # imm != 1
            QISInstruction(op=Op.QQ, rd=4, rs1=3, rs2=5, imm=0),
        ]
        assert not match_mul_add_to_mac(window)

    def test_no_match_mul_add_dependence(self):
        """依赖不满足时不匹配."""
        window = [
            QISInstruction(op=Op.QQ, rd=3, rs1=1, rs2=2, imm=1),
            QISInstruction(op=Op.QQ, rd=4, rs1=99, rs2=5, imm=0),  # rs1 != 3
        ]
        assert not match_mul_add_to_mac(window)

    def test_match_xor_to_qent(self):
        window = [QISInstruction(op=Op.QQ, rd=3, rs1=1, rs2=2, imm=0)]
        assert match_xor_to_qent(window)

    def test_match_repeated_qwt(self):
        window = [
            QISInstruction(op=Op.QWT, rd=3, rs1=5, imm=0),
            QISInstruction(op=Op.QWT, rd=4, rs1=5, imm=0),  # 同 rs1
        ]
        assert match_repeated_qwt(window)


# ═══════════════════════════════════════════════════════════════
# 重写
# ═══════════════════════════════════════════════════════════════

class TestRewriting:
    def test_rewrite_mul_add_to_mac(self):
        window = [
            QISInstruction(op=Op.QQ, rd=3, rs1=1, rs2=2, imm=1),
            QISInstruction(op=Op.QQ, rd=4, rs1=3, rs2=5, imm=0),
        ]
        result = rewrite_mul_add_to_mac(window)
        assert len(result) == 1
        assert result[0].op == Op.MAC
        assert result[0].rd == 4
        assert result[0].rs1 == 3
        assert result[0].rs2 == 5

    def test_rewrite_xor_to_qent(self):
        window = [QISInstruction(op=Op.QQ, rd=3, rs1=1, rs2=2, imm=0)]
        result = rewrite_xor_to_qent(window)
        assert len(result) == 1
        assert result[0].op == Op.QENT


# ═══════════════════════════════════════════════════════════════
# 优化器
# ═══════════════════════════════════════════════════════════════

class TestOptimizer:
    def test_optimize_mul_add(self):
        insts = [
            QISInstruction(op=Op.QQ, rd=3, rs1=1, rs2=2, imm=1),
            QISInstruction(op=Op.QQ, rd=4, rs1=3, rs2=5, imm=0),
        ]
        opt = QISPeephole()
        result = opt.optimize(insts)
        # 2 条 → 1 条
        assert len(result) == 1
        assert result[0].op == Op.MAC

    def test_optimize_no_change_for_unrelated(self):
        insts = [
            QISInstruction(op=Op.QWT, rd=3, rs1=5, imm=0),
            QISInstruction(op=Op.WNORM, rd=4, rs1=3, imm=0),
        ]
        opt = QISPeephole()
        result = opt.optimize(insts)
        # 不应改变
        assert len(result) == 2

    def test_optimize_stats(self):
        insts = [
            QISInstruction(op=Op.QQ, rd=3, rs1=1, rs2=2, imm=1),
            QISInstruction(op=Op.QQ, rd=4, rs1=3, rs2=5, imm=0),
        ]
        opt = QISPeephole()
        opt.optimize(insts)
        stats = opt.get_stats()
        assert "applied" in stats
        assert stats["applied"] >= 1
        assert "mul+add → MAC" in stats["by_pattern"]

    def test_optimize_terminates(self):
        """优化器应在有限步内终止."""
        insts = [QISInstruction(op=Op.QQ, rd=3, rs1=1, rs2=2, imm=1) for _ in range(20)]
        insts.append(QISInstruction(op=Op.QQ, rd=4, rs1=3, rs2=5, imm=0))
        opt = QISPeephole()
        result = opt.optimize(insts)
        # 至少不崩溃
        assert isinstance(result, list)

    def test_apply_peephole_helper(self):
        insts = [
            QISInstruction(op=Op.QQ, rd=3, rs1=1, rs2=2, imm=1),
            QISInstruction(op=Op.QQ, rd=4, rs1=3, rs2=5, imm=0),
        ]
        result = apply_peephole(insts)
        assert len(result) == 1
        assert result[0].op == Op.MAC


# ═══════════════════════════════════════════════════════════════
# 端到端: 与 LLVM 发射器协作
# ═══════════════════════════════════════════════════════════════

class TestE2EWithLLVMEmitter:
    def test_emit_after_peephole(self):
        """peephole 优化后仍能生成 QIS2 二进制."""
        from llvm_qis_backend.qis_llvm_emitter import QIS2Writer

        insts = [
            QISInstruction(op=Op.QQ, rd=3, rs1=1, rs2=2, imm=1),
            QISInstruction(op=Op.QQ, rd=4, rs1=3, rs2=5, imm=0),
        ]
        optimized = apply_peephole(insts)
        data = QIS2Writer().write(optimized)
        assert data[:4] == b"QIS2"

    def test_parse_optimize_emit(self):
        """汇编 → 解析 → peephole → 重新发射 → QIS2."""
        from llvm_qis_backend.qis_llvm_emitter import QISAsmParser, QISAsmEmitter, QIS2Writer
        asm = """
        qq r3, r1, r2, #0x01
        qq r4, r3, r5, #0x00
        barrier
        hlt
        """
        insts = QISAsmParser().parse(asm)
        optimized = apply_peephole(insts)
        emitted = QISAsmEmitter().emit(optimized)
        assert "mac" in emitted
        data = QIS2Writer().write(optimized)
        assert data[:4] == b"QIS2"
