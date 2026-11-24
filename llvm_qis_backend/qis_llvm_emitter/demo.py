"""
qis_llvm_emitter.demo — 端到端演示

展示完整的 LLVM IR → QIS 汇编 → QIS2 二进制流水线,
并验证用 qis_debugger 可以加载生成的 .qis2 文件.
"""
import os
import sys
import struct
import tempfile

# 路径: 让 qis_debugger 可导入
PROJ_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, PROJ_ROOT)

from .instr_emitter import (
    QISAsmParser, QISAsmEmitter, QIS2Writer, Op, QISInstruction,
    emit_qis2, emit_assembly, encode_inst,
)
from .pattern_match import LLVMIRMatcher, match_to_qis


# ═══════════════════════════════════════════════════════════════
# 演示 1: 手写汇编 → QIS2
# ═══════════════════════════════════════════════════════════════

def demo_asm_to_qis2():
    """手写汇编 → QIS2 二进制."""
    print("=" * 60)
    print("演示 1: 手写汇编 → QIS2 二进制")
    print("=" * 60)

    asm = """
    # QIS 汇编: 计算 dst = (a XOR (a>>1)) * 0x45 然后归一化
    qwt   r3, r5           # r3 = Gray(a) * 0x45
    wconv r4, r3, r5, #0x4 # r4 = 干涉卷积
    wnorm r6, r4           # r6 = 归一化
    barrier                # 同步屏障
    hlt                    # 停机
    """
    insts = QISAsmParser().parse(asm)
    print("解析后的指令:")
    for inst in insts:
        print(f"  [{inst.addr:02d}] {inst.disasm():<40}  ({inst.family()})")

    qis2_bytes = QIS2Writer().write(insts)
    print(f"\nQIS2 二进制 ({len(qis2_bytes)} bytes):")
    print(f"  Magic: {qis2_bytes[:4]}")
    print(f"  Version: {struct.unpack('<H', qis2_bytes[4:6])[0]}")
    print(f"  N_insts: {struct.unpack('<I', qis2_bytes[6:10])[0]}")
    print(f"  Hex: {qis2_bytes[10:10+8].hex()} ... (first 2 insts)")

    return qis2_bytes


# ═══════════════════════════════════════════════════════════════
# 演示 2: LLVM IR → QIS 指令
# ═══════════════════════════════════════════════════════════════

def demo_ir_to_qis():
    """LLVM IR → QIS 指令序列."""
    print()
    print("=" * 60)
    print("演示 2: LLVM IR 模式匹配 → QIS")
    print("=" * 60)

    sample_ir = """
; 计算 y = a * b + (a XOR b) + norm
define i32 @kernel(i32 %a, i32 %b) {
  %1 = mul i32 %a, %b           ; %1 = a*b
  %2 = xor i32 %a, %b           ; %2 = a^b
  %3 = add i32 %1, %2           ; %3 = a*b + a^b
  ret i32 %3
}
"""
    matcher = LLVMIRMatcher()
    ir = matcher.parse(sample_ir)
    print(f"函数: @{ir.name}")
    print(f"原始 IR ({len(ir.insts)} 指令):")
    for inst in ir.insts:
        print(f"  {inst.result} = {inst.opcode} {inst.operands}")

    qis = matcher.to_qis(ir)
    print(f"\n转换的 QIS 指令 ({len(qis)}):")
    for inst in qis:
        print(f"  {inst.disasm()}")

    # 转为 QIS2
    qis2_bytes = QIS2Writer().write(qis)
    print(f"\nQIS2 二进制: {len(qis2_bytes)} bytes")
    return qis2_bytes


# ═══════════════════════════════════════════════════════════════
# 演示 3: 与 qis_debugger 集成验证
# ═══════════════════════════════════════════════════════════════

def demo_qis_debugger_load(qis2_bytes: bytes):
    """用 qis_debugger 加载并执行生成的 QIS2 二进制."""
    print()
    print("=" * 60)
    print("演示 3: 与 qis_debugger 集成")
    print("=" * 60)

    try:
        from qis_debugger import QISSimulator, load_qis_binary
    except ImportError as e:
        print(f"  ! qis_debugger 不可用: {e}")
        return

    # 写入临时文件
    tmpdir = tempfile.mkdtemp()
    path = os.path.join(tmpdir, "demo.qis2")
    with open(path, "wb") as f:
        f.write(qis2_bytes)

    # 加载
    insts = load_qis_binary(path)
    print(f"加载: {len(insts)} 条指令")
    for inst in insts[:5]:
        print(f"  [{inst.addr:02d}] {inst.disasm()}")

    # 执行
    sim = QISSimulator(insts)
    cycles = sim.run(max_cycles=100)
    print(f"\n执行结果:")
    print(f"  周期数: {cycles}")
    print(f"  完成指令: {sim.state.inst_retired}")
    print(f"  PC: 0x{sim.state.regs.pc:04X}")
    print(f"  GPR[3]: 0x{sim.state.regs.gpr[3]:08X}")


# ═══════════════════════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════════════════════

def main():
    print("QIS LLVM 后端演示 (-march=rv64ixqiswave)")
    print()

    qis2_a = demo_asm_to_qis2()
    qis2_b = demo_ir_to_qis()
    demo_qis_debugger_load(qis2_a)

    print()
    print("=" * 60)
    print("演示完成")
    print("=" * 60)


if __name__ == "__main__":
    main()
