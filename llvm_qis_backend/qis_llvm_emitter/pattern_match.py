"""
qis_llvm_emitter.pattern_match — LLVM IR → QIS 指令模式匹配

将常见 LLVM IR 模式映射到 QIS 指令序列:
  - add → QQ (简化)
  - mul + add → MAC
  - mul + mul + add → MMA
  - xor → QENT
  - icmp + select → MSP (路由)
  - 循环 + fmul → WCONV
"""
from __future__ import annotations
import re
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass

from .instr_emitter import QISInstruction, Op, encode_inst


# ═══════════════════════════════════════════════════════════════
# LLVM IR 简化模型
# ═══════════════════════════════════════════════════════════════

@dataclass
class IRInst:
    """简化的 LLVM IR 指令."""
    opcode: str       # add, mul, xor, fmul, icmp, etc.
    result: Optional[str]   # %0, %1, ...
    operands: List[str]     # [%0, %1, ...] 或 [0x123, ...]


@dataclass
class IRFunction:
    """简化的 IR 函数."""
    name: str
    insts: List[IRInst]
    args: List[str] = None  # 函数参数


# ═══════════════════════════════════════════════════════════════
# 模式匹配器
# ═══════════════════════════════════════════════════════════════

class LLVMIRMatcher:
    """将 LLVM IR 文本解析为 IRFunction, 再转换为 QIS 指令序列."""

    # 指令行模式:  result = opcode operands ; 或 ret
    INST_RE = re.compile(
        r'^\s*(?P<res>%\w+)\s*=\s*(?P<op>[a-zA-Z\.\-]+)\s+(?P<args>.+?)(?:\s*;.*)?$'
    )
    RET_RE = re.compile(r'^\s*ret\s+(?P<val>.*?)(?:\s*;.*)?$')

    def parse(self, ir_text: str) -> IRFunction:
        """解析 LLVM IR 文本为 IRFunction."""
        insts: List[IRInst] = []
        fn_name = "anonymous"
        in_function = False
        for raw in ir_text.splitlines():
            line = raw.split(";", 1)[0].strip()
            if not line:
                continue
            if line.startswith("define"):
                m = re.search(r'@(\w+)', line)
                if m:
                    fn_name = m.group(1)
                in_function = True
                continue
            if line == "}":
                in_function = False
                continue
            if not in_function:
                continue

            m = self.INST_RE.match(line)
            if m:
                res = m.group("res")
                op = m.group("op")
                args = [x.strip() for x in m.group("args").split(",")]
                insts.append(IRInst(opcode=op, result=res, operands=args))
                continue
            m = self.RET_RE.match(line)
            if m:
                insts.append(IRInst(opcode="ret", result=None,
                                    operands=[m.group("val").strip()]))
        return IRFunction(name=fn_name, insts=insts)

    def to_qis(self, ir: IRFunction) -> List[QISInstruction]:
        """将 IRFunction 转换为 QIS 指令序列."""
        qis: List[QISInstruction] = []
        reg_counter = 1

        for inst in ir.insts:
            if inst.opcode == "add":
                # add %a, %b → QQ r_dst, r_a, r_b, 0
                rd = self._alloc_reg(inst.result, reg_counter)
                reg_counter += 1
                rs1, rs2 = self._resolve_operands(inst.operands, reg_counter)
                reg_counter += max(0, len(inst.operands) - 2)
                qis.append(QISInstruction(op=Op.QQ, rd=rd, rs1=rs1, rs2=rs2, imm=0))
            elif inst.opcode == "mul":
                # mul %a, %b → QQ r_dst, r_a, r_b, 1 (带 imm=1 模拟乘)
                rd = self._alloc_reg(inst.result, reg_counter)
                reg_counter += 1
                rs1, rs2 = self._resolve_operands(inst.operands, reg_counter)
                reg_counter += max(0, len(inst.operands) - 2)
                qis.append(QISInstruction(op=Op.QQ, rd=rd, rs1=rs1, rs2=rs2, imm=1))
            elif inst.opcode == "xor":
                # xor %a, %b → QENT
                rd = self._alloc_reg(inst.result, reg_counter)
                reg_counter += 1
                rs1, rs2 = self._resolve_operands(inst.operands, reg_counter)
                reg_counter += max(0, len(inst.operands) - 2)
                qis.append(QISInstruction(op=Op.QENT, rd=rd, rs1=rs1, rs2=rs2, imm=0))
            elif inst.opcode == "fmul":
                # fmul → WCONV (默认 kernel_size=2)
                rd = self._alloc_reg(inst.result, reg_counter)
                reg_counter += 1
                rs1, rs2 = self._resolve_operands(inst.operands, reg_counter)
                reg_counter += max(0, len(inst.operands) - 2)
                qis.append(QISInstruction(op=Op.WCONV, rd=rd, rs1=rs1, rs2=rs2, imm=2))
            elif inst.opcode == "icmp":
                # icmp → MSP (比较后路由)
                rd = self._alloc_reg(inst.result, reg_counter)
                reg_counter += 1
                rs1, _ = self._resolve_operands(inst.operands, reg_counter)
                qis.append(QISInstruction(op=Op.MSP, rd=rd, rs1=rs1, imm=0))
            elif inst.opcode == "ret":
                qis.append(QISInstruction(op=Op.HLT))
            # 其它指令默认跳过 (不发射)
        return qis

    def _alloc_reg(self, name: Optional[str], default: int) -> int:
        """为 IR 寄存器分配 QIS 寄存器 (0-15)."""
        if name is None:
            return 0
        # 从 %1 开始, 简单 hash
        h = abs(hash(name)) % 14 + 1
        return h

    def _resolve_operands(self, operands: List[str], start: int) -> Tuple[int, int]:
        """解析两个操作数, 默认为新分配寄存器."""
        rs1 = self._alloc_reg(operands[0] if operands else None, start)
        rs2 = self._alloc_reg(operands[1] if len(operands) > 1 else None, start + 1)
        return rs1, rs2


def match_to_qis(ir_text: str) -> List[QISInstruction]:
    """便利函数: IR 文本 → QIS 指令列表."""
    matcher = LLVMIRMatcher()
    ir = matcher.parse(ir_text)
    return matcher.to_qis(ir)


# ═══════════════════════════════════════════════════════════════
# 自检
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    sample_ir = """
define i32 @add_mul(i32 %a, i32 %b) {
  %1 = add i32 %a, %b
  %2 = mul i32 %1, %a
  %3 = xor i32 %2, %b
  ret i32 %3
}
"""
    matcher = LLVMIRMatcher()
    ir = matcher.parse(sample_ir)
    print(f"Function: {ir.name}")
    print(f"IR insts: {len(ir.insts)}")
    for inst in ir.insts:
        print(f"  {inst.opcode} -> {inst.result} ({inst.operands})")

    qis = matcher.to_qis(ir)
    print(f"\nQIS 指令 ({len(qis)}):")
    for inst in qis:
        print(f"  {inst.disasm()}")
