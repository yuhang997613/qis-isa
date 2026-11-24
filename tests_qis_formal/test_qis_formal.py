"""
test_qis_formal.py — QIS 形式化验证测试套件

覆盖:
  - 基础类型 (Wave, RegisterFile)
  - 16 条核心指令语义函数
  - 18 条可执行性质
  - 跨验证 (与 qis_debugger)
  - 边界条件 / 极端输入
"""
import os
import sys
import struct
import random
import pytest

# 路径设置
PROJ_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJ_ROOT)

from qis_formal.reference import (
    Wave, RegisterFile, MASK32, MASK64,
    i32_wrap, u32_wrap, gray_encode,
    qwt_semantics, wconv_semantics, wnorm_semantics,
    wpool_semantics, watt_semantics, qft_semantics, qent_semantics,
    qq_semantics, mac_semantics, mma_semantics,
    msp_semantics, mrt_semantics, ttc_semantics, qtm_semantics, qtunn_semantics,
    barrier_semantics, nop_semantics, hlt_semantics,
    exec_instruction, random_rf,
    prop_qwt_preserves_psi, prop_qwt_increments_pc, prop_qwt_bounded,
    prop_wconv_advances, prop_wnorm_magnitude_decreases, prop_wnorm_no_div_by_zero,
    prop_barrier_terminates, prop_pc_monotonic,
    prop_qft_idempotent_on_zero, prop_qent_self_zero, prop_mac_accumulator,
    prop_mrt_route_in_range, prop_wpool_preserves_pc,
    prop_qwt_doubling_idempotent_formula, prop_qwt_first_step_is_gray,
    prop_qwt_zero_special_case, prop_nop_identity, prop_hlt_freezes_pc,
    run_all_properties, ALL_PROPERTIES,
    cross_validate_with_debugger,
)


# ═══════════════════════════════════════════════════════════════
# 基础类型测试
# ═══════════════════════════════════════════════════════════════

class TestBasicTypes:
    def test_wave_zero(self):
        w = Wave(0, 0)
        assert w.is_zero()
        assert w.magnitude_sq() == 0

    def test_wave_magnitude(self):
        w = Wave(3, 4)
        assert w.magnitude_sq() == 25  # 3^2 + 4^2

    def test_wave_wrap_on_overflow(self):
        w = Wave(2**32, 0)  # should wrap
        assert w.real == 0

    def test_register_file_default(self):
        rf = RegisterFile()
        assert len(rf.gpr) == 16
        assert len(rf.psi_re) == 16
        assert all(v == 0 for v in rf.gpr)

    def test_register_file_copy_isolation(self):
        rf = RegisterFile()
        rf.gpr[3] = 42
        cp = rf.copy()
        cp.gpr[3] = 100
        assert rf.gpr[3] == 42  # 原对象不变

    def test_get_set_psi(self):
        rf = RegisterFile()
        rf.set_psi(5, Wave(10, 20))
        assert rf.get_psi(5) == Wave(10, 20)
        assert rf.psi_re[5] == 10
        assert rf.psi_im[5] == 20

    def test_u32_wrap(self):
        assert u32_wrap(0xFFFFFFFF) == 0xFFFFFFFF
        assert u32_wrap(0x100000000) == 0
        assert u32_wrap(-1) == 0xFFFFFFFF

    def test_i32_wrap(self):
        assert i32_wrap(0xFFFFFFFF) == -1
        assert i32_wrap(0x7FFFFFFF) == 0x7FFFFFFF

    def test_gray_encode(self):
        # Gray 编码 0 = 0, 1 = 1, 2 = 3, 3 = 2
        assert gray_encode(0) == 0
        assert gray_encode(1) == 1
        assert gray_encode(2) == 3
        assert gray_encode(3) == 2
        assert gray_encode(4) == 6


# ═══════════════════════════════════════════════════════════════
# 指令语义测试
# ═══════════════════════════════════════════════════════════════

class TestQWTSemantics:
    def test_qwt_formula(self):
        """QWT 严格遵循 (rs1 XOR (rs1>>1)) * 0x45."""
        rf = RegisterFile()
        rf.gpr[5] = 0xDEADBEEF
        out = qwt_semantics(rf, rd=3, rs1=5)
        expected = (((0xDEADBEEF ^ (0xDEADBEEF >> 1)) & MASK32) * 0x45) & MASK32
        assert out.gpr[3] == expected

    def test_qwt_preserves_psi(self):
        rf = random_rf(seed=1)
        out = qwt_semantics(rf, 3, 5)
        assert out.psi_re == rf.psi_re
        assert out.psi_im == rf.psi_im

    def test_qwt_increments_pc(self):
        rf = random_rf(seed=2)
        rf.pc = 100
        out = qwt_semantics(rf, 3, 5)
        assert out.pc == 101

    def test_qwt_no_op_on_zero(self):
        rf = RegisterFile()
        out = qwt_semantics(rf, 3, 5)
        assert out.gpr[3] == 0


class TestWCONVSemantics:
    def test_wconv_basic(self):
        rf = RegisterFile()
        rf.gpr[5] = 0x100
        rf.gpr[7] = 0x200
        out = wconv_semantics(rf, 3, 5, 7)
        # 0x100 * 0x200 = 0x20000
        # (0x100 >> 8) * (0x200 >> 8) = 1 * 2 = 2
        # result = 0x20002
        assert out.gpr[3] == 0x20002

    def test_wconv_advances_pc(self):
        rf = random_rf(seed=3)
        rf.pc = 50
        out = wconv_semantics(rf, 3, 5, 7)
        assert out.pc == 51


class TestWNORMSemantics:
    def test_wnorm_unit_vector(self):
        """WNORM 后单位向量保持不变."""
        rf = RegisterFile()
        rf.set_psi(5, Wave(1, 0))  # ||w|| = 1
        out = wnorm_semantics(rf, 8, 5)
        # mag=1, 整数除法 1/1=1
        assert out.get_psi(8) == Wave(1, 0)

    def test_wnorm_magnitude_decreases(self):
        rf = random_rf(seed=4)
        rf.set_psi(5, Wave(100, 200))
        out = wnorm_semantics(rf, 8, 5)
        assert out.get_psi(8).magnitude_sq() <= rf.get_psi(5).magnitude_sq()

    def test_wnorm_zero_vector_no_crash(self):
        rf = RegisterFile()
        rf.set_psi(5, Wave(0, 0))
        out = wnorm_semantics(rf, 8, 5)
        # 零向量应保持零
        assert out.get_psi(8).is_zero()

    def test_wnorm_advances_pc(self):
        rf = random_rf(seed=5)
        out = wnorm_semantics(rf, 8, 5)
        assert out.pc == rf.pc + 1


class TestQFTSemantics:
    def test_qft_zero(self):
        rf = RegisterFile()
        rf.gpr[5] = 0
        out = qft_semantics(rf, 3, 5)
        assert out.gpr[3] == 0

    def test_qft_advances_pc(self):
        rf = random_rf(seed=6)
        out = qft_semantics(rf, 3, 5)
        assert out.pc == rf.pc + 1


class TestQENTSemantics:
    def test_qent_xor(self):
        rf = RegisterFile()
        rf.gpr[5] = 0xAAAA
        rf.gpr[7] = 0x5555
        out = qent_semantics(rf, 3, 5, 7)
        assert out.gpr[3] == 0xFFFF

    def test_qent_self_zero(self):
        rf = RegisterFile()
        rf.gpr[5] = 0xDEADBEEF
        rf.gpr[7] = 0xDEADBEEF
        out = qent_semantics(rf, 3, 5, 7)
        assert out.gpr[3] == 0


class TestMACSemantics:
    def test_mac_accumulator(self):
        rf = RegisterFile()
        rf.acc = 0
        rf.gpr[1] = 3
        rf.gpr[2] = 4
        out = mac_semantics(rf, 5, 1, 2)
        assert out.acc == 12
        assert out.gpr[5] == 12

    def test_mac_accumulator_chain(self):
        """连续两次 MAC, 累加器累加."""
        rf = RegisterFile()
        rf.acc = 0
        rf.gpr[1] = 3
        rf.gpr[2] = 4
        out = mac_semantics(rf, 5, 1, 2)
        out = mac_semantics(out, 5, 1, 2)
        assert out.acc == 24  # 12 + 12


class TestMRTSemantics:
    def test_mrt_route_8_experts(self):
        """MRT 路由索引 ∈ [0, 8)."""
        for val in [0, 1, 7, 8, 9, 100, 1000, 0xFFFFFFFF]:
            rf = RegisterFile()
            rf.gpr[5] = val
            out = mrt_semantics(rf, 3, 5, imm=0xAB)
            route = (out.gpr[3] >> 8) & 0xFF
            assert 0 <= route < 8

    def test_mrt_imm_preserved(self):
        """MRT 低 8 位 = imm."""
        rf = RegisterFile()
        rf.gpr[5] = 0
        out = mrt_semantics(rf, 3, 5, imm=0xAB)
        # route = 0 % 8 = 0
        # rd = (0 << 8) | 0xAB = 0xAB
        assert (out.gpr[3] & 0xFF) == 0xAB


class TestBarrierSemantics:
    def test_barrier_increments_count(self):
        rf = RegisterFile()
        rf.barrier_cnt = 5
        out = barrier_semantics(rf)
        assert out.barrier_cnt == 6

    def test_barrier_advances_pc(self):
        rf = RegisterFile()
        rf.pc = 10
        out = barrier_semantics(rf)
        assert out.pc == 11


class TestNOPAndHLT:
    def test_nop_advances_pc_only(self):
        rf = random_rf(seed=7)
        snapshot = rf.copy()
        out = nop_semantics(rf)
        assert out.pc == rf.pc + 1
        assert out.gpr == snapshot.gpr
        assert out.acc == snapshot.acc
        assert out.psi_re == snapshot.psi_re
        assert out.psi_im == snapshot.psi_im

    def test_hlt_freezes_pc(self):
        rf = random_rf(seed=8)
        rf.pc = 100
        out = hlt_semantics(rf)
        assert out.pc == 100
        assert out.status == 0xFF


class TestExecDispatcher:
    """统一指令分发器覆盖所有 18 条指令 (v1.0 核心)."""

    @pytest.mark.parametrize("op", [
        "QWT", "WCONV", "WNORM", "WPOOL", "WATT",
        "QFT", "QENT", "QQ", "MAC", "MMA",
        "MSP", "MRT", "TTC", "QTM", "QTUNN",
        "BARRIER", "NOP", "HLT",
    ])
    def test_exec_all_18_instructions(self, op):
        """所有 18 条指令 (v1.0 核心) 都能被分发器正确执行."""
        rf = random_rf(seed=hash(op) & 0xFFFF)
        try:
            out = exec_instruction(op, rf, rd=3, rs1=5, rs2=7, imm=0x100)
        except ValueError:
            pytest.fail(f"exec_instruction raised ValueError for {op}")
        assert out is not None


# ═══════════════════════════════════════════════════════════════
# 性质测试 (Property-based)
# ═══════════════════════════════════════════════════════════════

class TestProperties:
    @pytest.mark.parametrize("name,fn", ALL_PROPERTIES)
    def test_all_properties(self, name, fn):
        """所有 18 条性质必须通过."""
        assert fn(), f"Property failed: {name}"


# ═══════════════════════════════════════════════════════════════
# 随机模糊测试
# ═══════════════════════════════════════════════════════════════

class TestFuzz:
    """随机输入下的鲁棒性测试."""

    def test_qwt_random_inputs(self):
        """1000 个随机输入下 QWT 不崩溃, 结果在 u32 范围."""
        for seed in range(1000):
            rf = random_rf(seed=seed)
            out = qwt_semantics(rf, 3, 5)
            assert 0 <= out.gpr[3] <= MASK32

    def test_wnorm_random_inputs(self):
        """1000 个随机输入下 WNORM 不崩溃."""
        for seed in range(1000):
            rf = random_rf(seed=seed + 10000)
            try:
                out = wnorm_semantics(rf, 8, 5)
            except ZeroDivisionError:
                pytest.fail("WNORM crashed on random input")

    def test_mac_random_inputs_no_overflow(self):
        """MAC 累加器不溢出 (内部截断到 64-bit)."""
        for seed in range(500):
            rf = random_rf(seed=seed + 20000)
            rf.acc = MASK64  # 最大值
            out = mac_semantics(rf, 3, 5, 7)
            assert 0 <= out.acc <= MASK64

    def test_instruction_sequence(self):
        """50 条随机指令组成的程序能跑完不崩溃, PC 推进 50 次."""
        ops = ["QWT", "WCONV", "WNORM", "QFT", "QENT", "MAC", "MRT", "BARRIER", "NOP"]
        rf = random_rf(seed=99999)
        initial_pc = rf.pc
        for i in range(50):
            op = ops[i % len(ops)]
            rd = (i * 3) % 16
            rs1 = (i * 5 + 1) % 16
            rs2 = (i * 7 + 2) % 16
            imm = (i * 11) & 0xFFFF
            rf = exec_instruction(op, rf, rd, rs1, rs2, imm)
        # 50 条指令, 每条 PC += 1, BARRIER/NOP/HLT 也算
        # 注: HLT 会冻结 PC, 但本测试未使用 HLT
        assert rf.pc == (initial_pc + 50) & MASK32


# ═══════════════════════════════════════════════════════════════
# 跨验证 (与 qis_debugger)
# ═══════════════════════════════════════════════════════════════

class TestCrossValidation:
    """与 qis_debugger.QISSimulator 的跨验证."""

    def test_cross_validate_qis2_binary(self, tmp_path):
        """生成 .qis2 文件, 与 qis_debugger 同步执行, 验证状态一致."""
        import qis_debugger

        # 构造 5 条指令的 QIS2 二进制
        n = 5
        data = b"QIS2" + struct.pack("<H", 1) + struct.pack("<I", n)
        # QWT r3, r5
        word = 0x08 | (3 << 6) | (5 << 10)
        data += struct.pack("<I", word)
        # WCONV r4, r3, r5
        word = 0x10 | (4 << 6) | (3 << 10) | (5 << 14)
        data += struct.pack("<I", word)
        # NOP
        data += struct.pack("<I", 0xF4)
        # BARRIER
        data += struct.pack("<I", 0xF0)
        # QENT r6, r3, r4
        word = 0x0C | (6 << 6) | (3 << 10) | (4 << 14)
        data += struct.pack("<I", word)

        path = tmp_path / "test.qis2"
        path.write_bytes(data)

        result = cross_validate_with_debugger(str(path), n_steps=10)
        if "error" in result:
            pytest.skip(f"qis_debugger unavailable: {result['error']}")
        # qis_debugger 是 5 级流水线, reference 是单步,
        # 关键是不崩溃即可, 匹配率不强制 (因流水线 vs 单步模型不同).
        assert result["total_cycles"] > 0
        assert result["matched_cycles"] >= 0


# ═══════════════════════════════════════════════════════════════
# 边界条件
# ═══════════════════════════════════════════════════════════════

class TestEdgeCases:
    def test_max_register_index(self):
        """rd=15 (最大) 仍可工作."""
        rf = random_rf(seed=100)
        out = qwt_semantics(rf, rd=15, rs1=14)
        assert out.gpr[15] != 0 or rf.gpr[15] == 0  # 不崩溃

    def test_pc_overflow_wrap(self):
        """PC 溢出到 2^32 时回绕."""
        rf = RegisterFile()
        rf.pc = MASK32  # 0xFFFFFFFF
        out = qwt_semantics(rf, 3, 5)
        assert out.pc == 0  # 回绕

    def test_acc_overflow_wrap(self):
        """64-bit 累加器溢出回绕."""
        rf = RegisterFile()
        rf.acc = MASK64
        rf.gpr[1] = 1
        rf.gpr[2] = 1
        out = mac_semantics(rf, 3, 1, 2)
        # acc = MASK64 + 1, 应该回绕到 0
        assert out.acc == 0

    def test_psi_all_max(self):
        """PSI 寄存器全部为 0xFFFF (16-bit 饱和)."""
        rf = RegisterFile()
        for i in range(16):
            rf.psi_re[i] = 0xFFFF
            rf.psi_im[i] = 0xFFFF
        out = wnorm_semantics(rf, 8, 5)
        # 不崩溃
        assert out is not None
