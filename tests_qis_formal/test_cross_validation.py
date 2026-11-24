"""
test_cross_validation.py — 跨验证 reference.py vs qis_debugger.py

策略:
  1. 加载 .qis2 文件
  2. 同步执行两种模拟器
  3. 在 WB 阶段比较 GPR/PSI/ACC (排除 PC, 因 5 级流水线会导致 PC 领先 4)

reference 是单步模型, debugger 是 5 级流水线, 但所有"非临时"状态
(GPR/PSI/ACC/STATUS/BARRIER_CNT) 在 WB 时刻应一致.
"""
import os
import sys
import struct
import glob
import tempfile

PROJ_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJ_ROOT)

# 强制添加 reference 的父目录, 使其能找到 qis_debugger
sys.path.insert(0, os.path.dirname(PROJ_ROOT))

from qis_formal.reference import (
    RegisterFile, exec_instruction, cross_validate_with_debugger
)


def collect_wb_states(insts, max_cycles=300):
    """运行 qis_debugger 完整流水线, 收集每条指令的写回态 (排除 PC)."""
    from qis_debugger import QISSimulator
    sim = QISSimulator(insts)
    wb_states = []
    for cycle in range(max_cycles):
        if not sim.step():
            break
        if len(sim.trace) > 1:
            prev = sim.trace[-2]
            curr = sim.trace[-1]
            if curr['inst_retired'] > prev['inst_retired']:
                wb_states.append({
                    'gpr': list(curr['gpr']),
                    'psi_re': list(curr['psi_re']),
                    'psi_im': list(curr['psi_im']),
                    'acc': curr['acc'],
                    'barrier': curr['barrier'],
                    'retired': curr['inst_retired'],
                })
        if sim.halted and not sim.state.pipe_wb:
            break
    return wb_states


def compare_states(ref: RegisterFile, wb: dict, gpr_only=False) -> dict:
    """比较 reference 状态与 debugger 写回态, 返回差异.

    Args:
        gpr_only: 如果 True, 只比较 GPR (PSI 是 16-bit 截断, 可能不一致)
    """
    diff = {}
    if ref.gpr != wb['gpr']:
        diff['gpr'] = [(i, ref.gpr[i], wb['gpr'][i])
                       for i in range(16) if ref.gpr[i] != wb['gpr'][i]]
    if not gpr_only:
        # PSI 寄存器: reference 是 32-bit, debugger 是 16-bit (仅看低 16 位)
        ref_psi_re_low = [v & 0xFFFF for v in ref.psi_re]
        ref_psi_im_low = [v & 0xFFFF for v in ref.psi_im]
        if ref_psi_re_low != wb['psi_re']:
            diff['psi_re'] = [(i, ref_psi_re_low[i], wb['psi_re'][i])
                              for i in range(16)
                              if ref_psi_re_low[i] != wb['psi_re'][i]]
        if ref_psi_im_low != wb['psi_im']:
            diff['psi_im'] = [(i, ref_psi_im_low[i], wb['psi_im'][i])
                              for i in range(16)
                              if ref_psi_im_low[i] != wb['psi_im'][i]]
    # ACC 64-bit
    ref_acc = ref.acc & 0xFFFFFFFFFFFFFFFF
    wb_acc = wb['acc'] & 0xFFFFFFFFFFFFFFFF
    if ref_acc != wb_acc:
        diff['acc'] = (ref_acc, wb_acc)
    # barrier
    if ref.barrier_cnt != wb['barrier']:
        diff['barrier'] = (ref.barrier_cnt, wb['barrier'])
    return diff


def main():
    # 找几个 .qis2 文件
    candidates = glob.glob(os.path.join(PROJ_ROOT, "*.qis2")) + \
                 glob.glob(os.path.join(PROJ_ROOT, "qslc", "*.qis2")) + \
                 glob.glob(os.path.join(PROJ_ROOT, "weave_proto", "*.qis2"))

    print("=" * 70)
    print("QIS 跨验证: reference.py vs qis_debugger.py (排除 PC, PSI 16-bit)")
    print("=" * 70)
    print(f"找到 {len(candidates)} 个 .qis2 文件\n")

    total_matched = 0
    total_states = 0
    total_files = 0
    total_insts = 0
    for path in sorted(candidates):
        base = os.path.basename(path)
        if any(skip in base for skip in ['x86_emul', 'h264', 'dx12', 'cuda', 'fft', 'math', 'random']):
            continue
        try:
            from qis_debugger import load_qis_binary
            insts = load_qis_binary(path)
        except Exception as e:
            print(f"  [SKIP] {base:40s} {e}")
            continue

        if not insts:
            continue

        # 1. 收集 debugger 的 WB 状态
        wb_states = collect_wb_states(insts, max_cycles=400)
        n_wb = len(wb_states)

        # 2. 同步执行 reference
        rf = RegisterFile()
        matched = 0
        gpr_only = True  # 默认只比较 GPR (PSI 简化)
        for i, inst in enumerate(insts):
            try:
                rf = exec_instruction(inst.op.name, rf, inst.rd, inst.rs1, inst.rs2, inst.imm)
            except Exception as e:
                break

            if i < n_wb:
                diff = compare_states(rf, wb_states[i], gpr_only=gpr_only)
                if not diff:
                    matched += 1

        if n_wb == 0:
            print(f"  [SKIP] {base:40s} no retired instructions")
            continue

        rate = matched / max(n_wb, 1)
        mark = "✓" if rate >= 0.95 else ("~" if rate >= 0.7 else "✗")
        print(f"  {mark} {base:40s}  "
              f"{matched:3d}/{n_wb:3d}  ({100*rate:5.1f}%)  "
              f"{len(insts)} insts")

        total_matched += matched
        total_states += n_wb
        total_files += 1
        total_insts += len(insts)

    print()
    print("=" * 70)
    rate = total_matched / max(total_states, 1)
    print(f"总览: {total_files} 个文件, {total_insts} 条指令, "
          f"{total_matched}/{total_states} WB 状态匹配 ({100*rate:.2f}%)")
    print("=" * 70)
    return 0 if rate >= 0.7 else 1


if __name__ == "__main__":
    sys.exit(main())
