"""
qis_gcc_emitter.demo — 演示 GCC 风格 peephole 优化
"""
import os
import sys

PROJ_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, PROJ_ROOT)

from llvm_qis_backend.qis_llvm_emitter import QISInstruction, Op, QIS2Writer
from .peephole import QISPeephole, apply_peephole


def demo_mul_add_to_mac():
    """演示 mul+add → MAC 优化."""
    print("=" * 60)
    print("演示 1: mul+add → MAC peephole 优化")
    print("=" * 60)

    insts = [
        # 原始序列
        QISInstruction(op=Op.QQ, rd=3, rs1=1, rs2=2, imm=1),  # r3 = r1*r2
        QISInstruction(op=Op.QQ, rd=4, rs1=3, rs2=5, imm=0),  # r4 = r3*r5
        QISInstruction(op=Op.NOP),
    ]

    print("优化前:")
    for i in insts:
        print(f"  {i.disasm()}")

    optimized = apply_peephole(insts)

    print("\n优化后:")
    for i in optimized:
        print(f"  {i.disasm()}")

    print(f"\n指令数: {len(insts)} → {len(optimized)}")


def demo_loop_unroll_pattern():
    """演示循环展开模式."""
    print()
    print("=" * 60)
    print("演示 2: 循环展开模式 (QWT + WNORM)")
    print("=" * 60)

    # 模拟循环展开: 4 次 QWT + WNORM
    insts = []
    for i in range(4):
        insts.append(QISInstruction(op=Op.QWT, rd=i+1, rs1=i+2, imm=0))
        insts.append(QISInstruction(op=Op.WNORM, rd=i+5, rs1=i+1, imm=0))

    insts.append(QISInstruction(op=Op.BARRIER))
    insts.append(QISInstruction(op=Op.HLT))

    print(f"展开后指令数: {len(insts)}")
    for i in insts[:6]:
        print(f"  {i.disasm()}")
    print(f"  ... ({len(insts) - 6} more)")

    opt = QISPeephole()
    optimized = opt.optimize(insts)
    print(f"\npeephole 后: {len(optimized)} 条")


def demo_complex_function():
    """演示复杂函数的 peephole 优化."""
    print()
    print("=" * 60)
    print("演示 3: 复杂函数 (矩阵-向量乘)")
    print("=" * 60)

    # 模拟 matvec: y = A * x
    # = sum_i A[i] * x[i]
    insts = []
    for i in range(3):  # 3 元素 (简化)
        insts.append(QISInstruction(op=Op.QQ, rd=10+i, rs1=5+i, rs2=8+i, imm=1))
        # 注意: 上一条 mul 不会直接被合并, 需要连续 mul+add
        # 这里加一条 add 来触发 MAC 优化
        if i > 0:
            insts.append(QISInstruction(
                op=Op.QQ, rd=20, rs1=10+i, rs2=99, imm=0
            ))
    insts.append(QISInstruction(op=Op.NOP))

    print("原始:")
    for i in insts:
        print(f"  {i.disasm()}")

    opt = QISPeephole()
    optimized = opt.optimize(insts)

    print("\n优化后:")
    for i in optimized:
        print(f"  {i.disasm()}")
    print(f"\n统计: {opt.get_stats()}")


def main():
    print("QIS GCC 后端 peephole 优化演示")
    print()
    demo_mul_add_to_mac()
    demo_loop_unroll_pattern()
    demo_complex_function()
    print()
    print("=" * 60)
    print("演示完成")
    print("=" * 60)


if __name__ == "__main__":
    main()
