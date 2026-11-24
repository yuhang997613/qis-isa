#!/usr/bin/env python3
"""
qis_debugger.py 测试 — QIS 周期精确调试仿真器

测试场景:
1. QISOpCode 枚举值范围 (0x00-0xFF) 与 qis_pkg.vh 对齐
2. decode_qis_word 解码有效操作码及字段
3. QISSimulator 加载并执行 QIS2 二进制 (NOP 序列)
4. RegFile 读写操作 / SimState 流水线阶段
5. load_qis_binary 处理有效二进制格式
6. 边界情况: 非法操作码 / 空二进制 / 错误魔数
7. VCDWriter / QISWaveform 波形生成
"""

import sys
import os
import struct
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from qis_debugger import (
    QISOpCode, QISInstruction, PipelineStage, RegFile, SimState,
    QISSimulator, VCDWriter, QISWaveform,
    decode_qis_word, load_qis_binary, run_test_suite,
)


# ─── 辅助: 构造 QIS 指令 (与 run_test_suite 编码一致) ─────────
def _make_inst(op, rd, rs1, rs2, imm, addr=0):
    raw = ((op.value & 0x3F) |
           ((rd & 0xF) << 6) |
           ((rs1 & 0xF) << 10) |
           ((rs2 & 0xF) << 14) |
           ((imm & 0x3FFF) << 18))
    return QISInstruction(op=op, rd=rd, rs1=rs1, rs2=rs2, imm=imm, raw=raw, addr=addr)


def _write_temp_bytes(data, suffix='.qis2'):
    """写入临时二进制文件, 返回路径 (调用方负责删除)."""
    fd, path = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(fd, 'wb') as f:
        f.write(data)
    return path


def _temp_path(suffix='.vcd'):
    """申请一个临时路径 (文件可被覆写)."""
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    return path


# ─── 测试 1: 操作码枚举值范围 ─────────────────────────────────
def test_opcode_values_in_range():
    """所有 QISOpCode 值应在 8-bit 编码空间 0x00-0xFF 内."""
    for op in QISOpCode:
        assert 0x00 <= op.value <= 0xFF, f"{op.name}={op.value:#x} 超出 8-bit 范围"
    # 至少覆盖 QQ(0x00) 与 HLT(0xFF) 两端点
    assert QISOpCode.QQ.value == 0x00
    assert QISOpCode.HLT.value == 0xFF


# ─── 测试 2: 操作码与 qis_pkg.vh 对齐 ─────────────────────────
def test_opcode_match_qis_pkg_vh():
    """关键操作码应与 qis_rtl/qis_pkg.vh 的 `define OP_xxx 严格一致."""
    expected = {
        QISOpCode.QQ: 0x00, QISOpCode.QFT: 0x04, QISOpCode.QWT: 0x08, QISOpCode.QENT: 0x0C,
        QISOpCode.WCONV: 0x10, QISOpCode.WATT: 0x14, QISOpCode.WPOOL: 0x18, QISOpCode.WNORM: 0x1C,
        QISOpCode.MSP: 0x20, QISOpCode.MRT: 0x24, QISOpCode.MAC: 0x28, QISOpCode.MMA: 0x2C,
        QISOpCode.TTC: 0x30, QISOpCode.TTM: 0x34, QISOpCode.TTQ: 0x38,
        QISOpCode.POP_POE: 0x40, QISOpCode.POP_PTR: 0x44, QISOpCode.POP_PQC: 0x48,
        QISOpCode.EMQ_RABI: 0x50, QISOpCode.EMQ_CPMG: 0x54,
        QISOpCode.BEQ: 0x60, QISOpCode.BNE: 0x64, QISOpCode.JMP: 0x68, QISOpCode.JAL: 0x6C,
        QISOpCode.BARRIER: 0xF0, QISOpCode.NOP: 0xF1, QISOpCode.HLT: 0xFF,
    }
    for op, val in expected.items():
        assert op.value == val, f"{op.name}: 期望 {val:#x}, 实际 {op.value:#x}"


# ─── 测试 3: from_value / 非法操作码 ──────────────────────────
def test_opcode_from_value_and_invalid():
    """from_value 应返回正确操作码; 非法值回落为 NOP."""
    assert QISOpCode.from_value(0x00) == QISOpCode.QQ
    assert QISOpCode.from_value(0x2C) == QISOpCode.MMA
    assert QISOpCode.from_value(0xFF) == QISOpCode.HLT
    assert QISOpCode.from_value(0xF0) == QISOpCode.BARRIER
    # 非法操作码 (不在枚举中) → NOP
    assert QISOpCode.from_value(0x3F) == QISOpCode.NOP
    assert QISOpCode.from_value(0x01) == QISOpCode.NOP
    assert QISOpCode.from_value(0x77) == QISOpCode.NOP


# ─── 测试 4: 操作码族分类 ─────────────────────────────────────
def test_opcode_family_classification():
    """family() 应根据高 4 位返回正确族名."""
    assert QISOpCode.family(QISOpCode.QQ) == 'QOP'
    assert QISOpCode.family(QISOpCode.WCONV) == 'WOP'
    assert QISOpCode.family(QISOpCode.MAC) == 'MOP'
    assert QISOpCode.family(QISOpCode.TTC) == 'TOP'
    assert QISOpCode.family(QISOpCode.POP_POE) == 'POP'
    assert QISOpCode.family(QISOpCode.EMQ_RABI) == 'EMQ'
    assert QISOpCode.family(QISOpCode.BEQ) == 'BRH'
    assert QISOpCode.family(QISOpCode.BARRIER) == 'SYS'
    assert QISOpCode.family(QISOpCode.NOP) == 'SYS'
    assert QISOpCode.family(QISOpCode.HLT) == 'SYS'
    # 未知族 (0x70 区段, 无对应操作码)
    assert QISOpCode.family(0x70) == 'UNK'
    # latency 应为正整数
    assert QISOpCode.latency(QISOpCode.MMA) == 16
    assert QISOpCode.latency(QISOpCode.NOP) == 1


# ─── 测试 5: decode_qis_word 解码有效操作码 ───────────────────
def test_decode_qis_word_valid_opcodes():
    """decode_qis_word 应正确解码操作码 (< 0x40 可完整往返) 及 rd/rs1/rs2/imm 字段."""
    for op in [QISOpCode.QQ, QISOpCode.WCONV, QISOpCode.MAC, QISOpCode.TTQ]:
        word = ((op.value & 0x3F) |
                (0x1 << 6) | (0x2 << 10) | (0x3 << 14) | (0x1234 << 18))
        inst = decode_qis_word(word)
        assert inst.op == op, f"解码 {op.name} 失败, 得到 {inst.op.name}"
        assert inst.rd == 1
        assert inst.rs1 == 2
        assert inst.rs2 == 3
        assert inst.imm == 0x1234
        assert inst.raw == word


# ─── 测试 6: QISInstruction.disasm ────────────────────────────
def test_qis_instruction_disasm():
    """disasm 应生成正确的汇编字符串."""
    assert _make_inst(QISOpCode.BARRIER, 0, 0, 0, 0).disasm() == "barrier"
    assert _make_inst(QISOpCode.NOP, 0, 0, 0, 0).disasm() == "nop"
    assert _make_inst(QISOpCode.HLT, 0, 0, 0, 0).disasm() == "hlt"
    # 带立即数
    assert _make_inst(QISOpCode.QQ, 1, 2, 3, 0x42).disasm() == "qq r1, r2, r3, #0x0042"
    # 立即数为 0 时省略
    assert _make_inst(QISOpCode.QQ, 1, 2, 3, 0).disasm() == "qq r1, r2, r3"


# ─── 测试 7: RegFile 读写 ─────────────────────────────────────
def test_regfile_read_write():
    """RegFile 应支持 GPR / 波场寄存器读写, dump 返回字符串."""
    rf = RegFile()
    assert len(rf.gpr) == 16
    assert len(rf.psi_re) == 16 and len(rf.psi_im) == 16
    # GPR 写入并读回
    rf.gpr[3] = 0xDEADBEEF
    assert rf.gpr[3] == 0xDEADBEEF
    # 波场寄存器读写
    rf.psi_re[5] = 0x1234
    rf.psi_im[5] = 0x5678
    assert rf.psi_re[5] == 0x1234
    assert rf.psi_im[5] == 0x5678
    # 特殊寄存器
    rf.pc = 0x10
    assert rf.pc == 0x10
    rf.acc = 0x1122334455667788
    assert rf.acc == 0x1122334455667788
    rf.barrier_cnt = 2
    assert rf.barrier_cnt == 2
    # dump 输出
    assert isinstance(rf.dump(), str) and "Register Dump" in rf.dump()
    assert isinstance(rf.dump_psi(), str) and "Wavefield" in rf.dump_psi()


# ─── 测试 8: SimState 流水线阶段与快照 ────────────────────────
def test_simstate_pipeline_and_snapshot():
    """SimState 默认 IDLE, PipelineStage 6 阶段, snapshot 返回字典."""
    # PipelineStage 应有 6 个阶段
    assert len(list(PipelineStage)) == 6
    names = {s.name for s in PipelineStage}
    assert names == {'IDLE', 'BARRIER', 'COMPUTE', 'TUNNEL', 'SCHED', 'WBACK'}

    st = SimState()
    assert st.pipeline == PipelineStage.IDLE
    assert st.cycle == 0
    assert st.inst_retired == 0
    # 切换阶段并快照
    st.pipeline = PipelineStage.COMPUTE
    snap = st.snapshot()
    assert isinstance(snap, dict)
    assert snap['pipeline'] == PipelineStage.COMPUTE.value
    assert snap['cycle'] == 0
    assert 'gpr' in snap and len(snap['gpr']) == 16
    assert 'psi_re' in snap and 'psi_im' in snap
    assert 'pc' in snap and 'status' in snap and 'acc' in snap


# ─── 测试 9: 仿真器执行 NOP 序列 (直接构造, 含 HLT) ──────────
def test_simulator_nop_sequence_execution():
    """QISSimulator 应能执行 NOP 序列并停机.

    注: HLT 在 execute 阶段置 halted, step() 顶部的 `if self.halted: return False`
    会在下一周期短路, HLT 自身不进入 WB, 故不退役 — 退役数 = NOP 条数。
    """
    insts = [
        _make_inst(QISOpCode.NOP, 0, 0, 0, 0, addr=0),
        _make_inst(QISOpCode.NOP, 0, 0, 0, 0, addr=1),
        _make_inst(QISOpCode.HLT, 0, 0, 0, 0, addr=2),
    ]
    sim = QISSimulator(insts)
    cycles = sim.run()
    assert sim.halted is True
    assert sim.state.inst_retired == 2  # 2 条 NOP 退役, HLT 不退役
    assert cycles > 0
    assert sim.state.cycle == cycles
    # trace 应记录了每个周期
    assert len(sim.trace) == cycles


# ─── 测试 10: 仿真器执行 QQ 计算指令 ─────────────────────────
def test_simulator_qq_compute():
    """QQ 指令应计算 rd = rs1*rs2 + rs1*imm 并累加到 ACC, 最终停机."""
    insts = [
        _make_inst(QISOpCode.QQ, 1, 0, 0, 0x42, addr=0),  # r1 = r0*r0 + r0*0x42
        _make_inst(QISOpCode.HLT, 0, 0, 0, 0, addr=1),
    ]
    sim = QISSimulator(insts)
    sim.state.regs.gpr[0] = 5
    sim.run()
    expected = (5 * 5 + 5 * 0x42) & 0xFFFFFFFF  # 25 + 330 = 355
    assert sim.state.regs.gpr[1] == expected
    # ACC 应累加该结果
    assert sim.state.regs.acc == expected
    assert sim.halted is True


# ─── 测试 11: load_qis_binary 有效格式 ────────────────────────
def test_load_qis_binary_valid_format():
    """load_qis_binary 应解析 QIS2 头部 (magic+version+n_insts) 并解码指令."""
    nop_word = 0xF1                      # 0xF1 & 0x3F = 0x31, 非法 → NOP
    qq_word = (QISOpCode.QQ.value & 0x3F) | (1 << 6) | (2 << 10) | (3 << 14) | (0x42 << 18)
    data = (b'QIS2' + struct.pack('<H', 1) + struct.pack('<I', 2)
            + struct.pack('<I', nop_word) + struct.pack('<I', qq_word))
    path = _write_temp_bytes(data)
    try:
        insts = load_qis_binary(path)
        assert len(insts) == 2
        assert insts[0].op == QISOpCode.NOP
        assert insts[0].addr == 0
        assert insts[1].op == QISOpCode.QQ
        assert insts[1].rd == 1
        assert insts[1].rs1 == 2
        assert insts[1].rs2 == 3
        assert insts[1].imm == 0x42
        assert insts[1].addr == 1
    finally:
        os.remove(path)


# ─── 测试 12: load_qis_binary 边界 (错误魔数 / 空二进制) ──────
def test_load_qis_binary_invalid_magic_and_empty():
    """错误魔数应抛 ValueError; n_insts=0 应返回空列表."""
    # 错误魔数
    bad = _write_temp_bytes(b'XXXX' + struct.pack('<H', 1) + struct.pack('<I', 0))
    try:
        try:
            load_qis_binary(bad)
            assert False, "错误魔数应抛出 ValueError"
        except ValueError:
            pass
    finally:
        os.remove(bad)
    # 空二进制 (仅头部, n_insts=0)
    empty = _write_temp_bytes(b'QIS2' + struct.pack('<H', 1) + struct.pack('<I', 0))
    try:
        insts = load_qis_binary(empty)
        assert insts == []
    finally:
        os.remove(empty)


# ─── 测试 13: 仿真器加载并执行 NOP 二进制 ────────────────────
def test_simulator_load_execute_nop_binary():
    """从 QIS2 二进制加载 NOP 序列并执行 (无 HLT, 按 max_cycles 停止)."""
    n = 4
    data = (b'QIS2' + struct.pack('<H', 1) + struct.pack('<I', n)
            + (struct.pack('<I', 0xF1) * n))
    path = _write_temp_bytes(data)
    try:
        insts = load_qis_binary(path)
        assert len(insts) == n
        # 0xF1 解码后回落为 NOP
        assert all(i.op == QISOpCode.NOP for i in insts)
        sim = QISSimulator(insts)
        cycles = sim.run(max_cycles=100)
        assert cycles > 0
        # 流水线排空后所有 NOP 应已退役
        assert sim.state.inst_retired == n
        assert sim.halted is False  # 无 HLT, 不会停机
    finally:
        os.remove(path)


# ─── 测试 14: VCDWriter / QISWaveform ─────────────────────────
def test_vcd_writer_and_waveform():
    """VCDWriter 应写出 VCD 头部; QISWaveform 应从 trace 生成波形文件."""
    # VCDWriter 直接测试
    vcd_path = _temp_path()
    vcd = VCDWriter(vcd_path)
    vcd.add_signal("test_sig", 8, initial=0)
    vcd.change("test_sig", 5, 10)
    vcd.close()
    try:
        with open(vcd_path, 'r', encoding='utf-8') as f:
            content = f.read()
        assert "$timescale" in content
        assert "$var wire 8" in content
        assert "test_sig" in content
    finally:
        os.remove(vcd_path)

    # QISWaveform 从仿真 trace 生成
    insts = [_make_inst(QISOpCode.NOP, 0, 0, 0, 0, addr=0),
             _make_inst(QISOpCode.HLT, 0, 0, 0, 0, addr=1)]
    sim = QISSimulator(insts)
    sim.run()
    wf_path = _temp_path()
    QISWaveform(sim).generate(wf_path)
    try:
        assert os.path.exists(wf_path)
        assert os.path.getsize(wf_path) > 0
        with open(wf_path, 'r', encoding='utf-8') as f:
            wf_content = f.read()
        assert "$timescale" in wf_content
        assert "gpr[0]" in wf_content
        assert "pc" in wf_content
    finally:
        os.remove(wf_path)


# ─── 测试 15: run_test_suite ──────────────────────────────────
def test_run_test_suite():
    """run_test_suite 应运行内建测试程序且不抛异常."""
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        run_test_suite()
    out = buf.getvalue()
    assert "QIS Simulator — Test Suite" in out
    assert "cycles" in out
    # 四个内建程序应均输出
    assert "basic_qq" in out
    assert "pipeline_stress" in out


# ─── Main ──────────────────────────────────────────────────────

def run_all():
    tests = [
        test_opcode_values_in_range,
        test_opcode_match_qis_pkg_vh,
        test_opcode_from_value_and_invalid,
        test_opcode_family_classification,
        test_decode_qis_word_valid_opcodes,
        test_qis_instruction_disasm,
        test_regfile_read_write,
        test_simstate_pipeline_and_snapshot,
        test_simulator_nop_sequence_execution,
        test_simulator_qq_compute,
        test_load_qis_binary_valid_format,
        test_load_qis_binary_invalid_magic_and_empty,
        test_simulator_load_execute_nop_binary,
        test_vcd_writer_and_waveform,
        test_run_test_suite,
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
