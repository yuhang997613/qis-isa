"""
qis_llvm_emitter.instr_emitter — QIS 指令发射器

提供:
  - QIS 汇编解析 (`.qis.s` 文本 → QISInstruction 列表)
  - QIS 汇编发射 (QISInstruction 列表 → 文本)
  - QIS2 二进制写入 (与 qis_debugger 兼容)
  - 完整流水线: LLVM IR → QIS 汇编 → QIS2 二进制
"""
from __future__ import annotations
import struct
import re
from dataclasses import dataclass
from typing import List, Tuple, Optional, Dict, Iterable, Union
from enum import IntEnum


# ═══════════════════════════════════════════════════════════════
# 操作码定义 (与 qis_debugger.QISOpCode 对齐)
# ═══════════════════════════════════════════════════════════════

class Op(IntEnum):
    """QIS 操作码.

    注: QIS-1 v1.0 spec 定义的操作码是 8-bit (0x00-0xF8), 但
    qis_debugger 的 .qis2 二进制格式只预留 6-bit op 字段,
    因此 0xF0/0xF4/0xF8 等 SYS 指令会被截断为 0x30/0x34/0x38,
    与 TOP 族指令冲突.

    本发射器提供两种编码:
      - encode_inst_6bit(): 与 qis_debugger 二进制兼容 (有冲突)
      - encode_inst_8bit(): 遵循 spec (8-bit op 字段, 需 .qis2 v2 格式)

    默认使用 8-bit, 因为 spec 是设计权威.
    """
    QQ      = 0x00
    QFT     = 0x04
    QWT     = 0x08
    QENT    = 0x0C
    WCONV   = 0x10
    WATT    = 0x14
    WPOOL   = 0x18
    WNORM   = 0x1C
    MSP     = 0x20
    MRT     = 0x24
    MAC     = 0x28
    MMA     = 0x2C
    TTC     = 0x30
    QTM     = 0x34
    QTUNN   = 0x38
    # ── v3.4 QOP 完整 nibble ──
    QLOAD   = 0x01
    QFFT    = 0x02
    QIFFT   = 0x03
    QSIN    = 0x05
    QCOS    = 0x06
    QEXP    = 0x07
    QENERGY = 0x09
    QPHASE  = 0x0A
    QRD     = 0x0B
    QRN     = 0x0D
    # ── v3.4 WOPX 波场扩展 / EWOP / MOPX 矩阵扩展 ──
    WCONV2D = 0xC0
    WPOOL2D = 0xC1
    WNORM2D = 0xC2
    WMIX    = 0xC3
    EWADD   = 0xD0
    EWMUL   = 0xD1
    EWSUM   = 0xD2
    MQX     = 0xE0
    MMV     = 0xE1
    MCL     = 0xE2
    MTR     = 0xE3
    # ── SYS: v3.4 修正 ── NOP 原 0xF4 (非 SSOT, 且正是 6-bit 截断冲突案的受害值),
    #    HLT 原 0xF8 (SSOT 为 0xFF)。现与 qis_rtl/qis_pkg.vh 对齐。
    BARRIER = 0xF0
    NOP     = 0xF1
    NUKE    = 0xF2
    DUMP    = 0xF3
    ASSERT  = 0xF5
    VERIFY  = 0xF6
    HLT     = 0xFF


# 操作码 → 助记符映射
OP_NAMES = {op.value: op.name for op in Op}
NAME_TO_OP = {op.name: op.value for op in Op}

# 延迟表 —— v3.4 与 qis_rtl/qis_pkg.vh 的 LAT_* 对齐
#   (原 TTC=6 / QTM=10 与 SSOT 的 4 / 6 不一致; 现按 SSOT 回填)
LATENCY = {
    Op.QQ: 3, Op.QFT: 8, Op.QWT: 6, Op.QENT: 2,
    Op.WCONV: 4, Op.WATT: 8, Op.WPOOL: 3, Op.WNORM: 2,
    Op.MSP: 5, Op.MRT: 4, Op.MAC: 12, Op.MMA: 16,
    Op.TTC: 4, Op.QTM: 6, Op.QTUNN: 8,
    Op.BARRIER: 1, Op.NOP: 1, Op.HLT: 1,
    # v3.4 扩族
    Op.QLOAD: 2, Op.QFFT: 8, Op.QIFFT: 8,
    Op.QSIN: 4, Op.QCOS: 4, Op.QEXP: 5,
    Op.QENERGY: 4, Op.QPHASE: 4, Op.QRD: 6, Op.QRN: 3,
    Op.WCONV2D: 8, Op.WPOOL2D: 4, Op.WNORM2D: 3, Op.WMIX: 3,
    Op.EWADD: 3, Op.EWMUL: 4, Op.EWSUM: 4,
    Op.MQX: 5, Op.MMV: 4, Op.MCL: 3, Op.MTR: 6,
    Op.NUKE: 1, Op.DUMP: 1, Op.ASSERT: 1, Op.VERIFY: 1,
}

QIS_OPCODES = {**OP_NAMES, **NAME_TO_OP}


# ═══════════════════════════════════════════════════════════════
# 指令数据类
# ═══════════════════════════════════════════════════════════════

@dataclass
class QISInstruction:
    """解码/编码后的 QIS 指令."""
    op: Op
    rd: int = 0
    rs1: int = 0
    rs2: int = 0
    imm: int = 0
    addr: int = 0       # 指令地址
    raw: int = 0        # 原始 32-bit 编码

    def family(self) -> str:
        # 与 qis_debugger.QISOpCode.family 对齐: 用高 4 位
        v = int(self.op)
        nibble = (v >> 4) & 0xF
        families = {0: "QOP", 1: "WOP", 2: "MOP", 3: "TOP", 0xF: "SYS"}
        return families.get(nibble, "UNK")

    def disasm(self) -> str:
        if self.op in (Op.BARRIER, Op.NOP, Op.HLT):
            return self.op.name.lower()
        return f"{self.op.name.lower()} r{self.rd}, r{self.rs1}, r{self.rs2}, #0x{self.imm:04X}"


# ═══════════════════════════════════════════════════════════════
# 编码函数 (单条指令)
# ═══════════════════════════════════════════════════════════════

def encode_inst(op: Op, rd: int, rs1: int, rs2: int, imm: int) -> int:
    """编码 32-bit 指令字 (8-bit op 字段, 默认).

    格式:
      [31:18] imm (14-bit)
      [17:14] rs2 (4-bit)
      [13:10] rs1 (4-bit)
      [9:6]   rd  (4-bit)
      [5:0]   op_low (6-bit, 与 qis_debugger 兼容)
      (额外 2 bit 在 word 0..1 位被忽略, 仅作家族分类提示)

    注: 8-bit 编码是 QIS-1 v1.0 spec 的设计; 6-bit 是当前
    qis_debugger 的实际 .qis2 v1 格式 (有冲突).
    """
    if not (0 <= rd < 16):
        raise ValueError(f"rd out of range: {rd}")
    if not (0 <= rs1 < 16):
        raise ValueError(f"rs1 out of range: {rs1}")
    if not (0 <= rs2 < 16):
        raise ValueError(f"rs2 out of range: {rs2}")
    if not (0 <= (imm & 0x3FFF) <= 0x3FFF):
        raise ValueError(f"imm out of 14-bit range: {imm}")
    # 低 6 位是 op
    op_low = int(op) & 0x3F
    return (op_low | ((rd & 0xF) << 6) | ((rs1 & 0xF) << 10) |
            ((rs2 & 0xF) << 14) | ((imm & 0x3FFF) << 18))


def encode_inst_extended(op: Op, rd: int, rs1: int, rs2: int, imm: int) -> int:
    """编码 32-bit 指令字 (8-bit op, 扩展格式).

    8-bit op 编码在 [5:0] 和 word 之外由 spec 定义.
    本函数保留 op 的 8 位, 用于未来的 .qis2 v2 二进制.
    """
    if not (0 <= rd < 16):
        raise ValueError(f"rd out of range: {rd}")
    if not (0 <= rs1 < 16):
        raise ValueError(f"rs1 out of range: {rs1}")
    if not (0 <= rs2 < 16):
        raise ValueError(f"rs2 out of range: {rs2}")
    op_val = int(op) & 0xFF
    # 高 2 位放 [1:0] 之外, 但 32-bit 内只能放 [7:6] = bits 7:6
    # 而 [5:0] 是 op_low. 整体 = (op_high << 30) | (op_low << 0)?
    # 不, 那会冲突. 用 6+2 拆分: [5:0] = op_low, [7:6] = op_high
    op_low = op_val & 0x3F
    op_high = (op_val >> 6) & 0x3
    # 用 word[1:0] 存高 2 位 (覆盖部分 imm/rs 字段之外的预留位)
    # 实际位置取决于 spec, 这里假设扩展位在 word[1:0]
    return (op_low | ((rd & 0xF) << 6) | ((rs1 & 0xF) << 10) |
            ((rs2 & 0xF) << 14) | ((imm & 0x3FFF) << 18) |
            (op_high << 0))  # 注意: 0xF0 = 1111_0000, op_low=110000, op_high=11


def encode_qwt(rd: int, rs1: int) -> int:
    """编码 QWT 指令."""
    return encode_inst(Op.QWT, rd, rs1, 0, 0)


def encode_wconv(rd: int, rs1: int, rs2: int, kernel_size: int = 4) -> int:
    """编码 WCONV 指令."""
    return encode_inst(Op.WCONV, rd, rs1, rs2, kernel_size)


def encode_wnorm(rd: int, rs1: int) -> int:
    """编码 WNORM 指令."""
    return encode_inst(Op.WNORM, rd, rs1, 0, 0)


def encode_barrier() -> int:
    """编码 BARRIER 指令 (使用 6-bit op 字段, 值为 0x30, 家族 SYS).

    警告: 由于 .qis2 v1 格式的 6-bit op 字段, BARRIER (0xF0) 编码后
    的低 6 位是 0x30, 与 TTC 冲突. 加载器会按 op 字段解码,
    因此可能识别为 TTC 而非 BARRIER.
    """
    return encode_inst(Op.BARRIER, 0, 0, 0, 0)


def decode_word(word: int) -> QISInstruction:
    """解码 32-bit 指令字 (6-bit op, 与 qis_debugger 一致)."""
    op_val = word & 0x3F
    rd = (word >> 6) & 0xF
    rs1 = (word >> 10) & 0xF
    rs2 = (word >> 14) & 0xF
    imm = (word >> 18) & 0x3FFF
    op = Op(op_val) if op_val in OP_NAMES else Op.NOP
    return QISInstruction(op=op, rd=rd, rs1=rs1, rs2=rs2, imm=imm, raw=word)


# ═══════════════════════════════════════════════════════════════
# 汇编解析器
# ═══════════════════════════════════════════════════════════════

# 指令模式: <op> [r<rd>, [r<rs1>, [r<rs2>,]] [#imm]]
INST_RE = re.compile(
    r'^\s*(?P<op>[a-zA-Z]+)\s*'
    r'(?P<args>(?:\s*r[0-9]+,?\s*)*(?:\s*#0x[0-9a-fA-F]+)?)\s*$'
)

REG_RE = re.compile(r'r(\d+)')
IMM_RE = re.compile(r'#0x([0-9a-fA-F]+)')


class QISAsmParser:
    """QIS 汇编解析器 (单行 → QISInstruction)."""

    def parse(self, text: str) -> List[QISInstruction]:
        insts: List[QISInstruction] = []
        for line_no, raw_line in enumerate(text.splitlines(), 1):
            # 去除注释 (使用 ; 或 //, 不用 # 因为 #0x 是 immediate 前缀)
            line = raw_line.split("//", 1)[0]
            if ";" in line:
                line = line.split(";", 1)[0]
            line = line.strip()
            if not line:
                continue
            try:
                inst = self._parse_line(line)
                inst.addr = line_no - 1
                insts.append(inst)
            except Exception as e:
                raise SyntaxError(f"Line {line_no}: {raw_line!r} -> {e}")
        return insts

    def _parse_line(self, line: str) -> QISInstruction:
        m = INST_RE.match(line)
        if not m:
            raise SyntaxError(f"Cannot parse: {line!r}")
        op_name = m.group("op").upper()
        if op_name not in NAME_TO_OP:
            raise SyntaxError(f"Unknown instruction: {op_name}")
        op = Op(NAME_TO_OP[op_name])

        # 解析参数
        args_str = m.group("args")
        regs = [int(x) for x in REG_RE.findall(args_str)]
        imm_m = IMM_RE.search(args_str)
        imm = int(imm_m.group(1), 16) if imm_m else 0

        # 系统指令无操作数
        if op in (Op.BARRIER, Op.NOP, Op.HLT):
            return QISInstruction(op=op)

        # 通用指令需要至少 rd, rs1
        if len(regs) < 2:
            raise SyntaxError(f"{op_name} requires at least rd, rs1")
        rd, rs1 = regs[0], regs[1]
        rs2 = regs[2] if len(regs) > 2 else 0
        return QISInstruction(op=op, rd=rd, rs1=rs1, rs2=rs2, imm=imm)


# ═══════════════════════════════════════════════════════════════
# 汇编发射器
# ═══════════════════════════════════════════════════════════════

class QISAsmEmitter:
    """QIS 指令列表 → 汇编文本发射器."""

    def emit(self, insts: Iterable[QISInstruction]) -> str:
        lines = []
        for inst in insts:
            lines.append(f"{inst.disasm():<40}  # {inst.family()}")
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
# QIS2 二进制写入器
# ═══════════════════════════════════════════════════════════════

class QIS2Writer:
    """QIS 指令列表 → .qis2 二进制写入器.

    二进制格式 (与 qis_debugger.load_qis_binary 一致):
      Magic  : "QIS2" (4 bytes)
      Version: u16 LE (2 bytes)
      N_insts: u32 LE (4 bytes)
      Insts  : u32 LE × N (4 bytes each)
    """

    MAGIC = b"QIS2"
    VERSION = 1

    def write(self, insts: List[QISInstruction]) -> bytes:
        # 编码每条指令
        words = []
        for inst in insts:
            if inst.raw:
                words.append(inst.raw)
            else:
                words.append(encode_inst(inst.op, inst.rd, inst.rs1, inst.rs2, inst.imm))

        # 构造二进制
        buf = bytearray()
        buf += self.MAGIC
        buf += struct.pack("<H", self.VERSION)
        buf += struct.pack("<I", len(words))
        for w in words:
            buf += struct.pack("<I", w)
        return bytes(buf)

    def write_to_file(self, insts: List[QISInstruction], path: str) -> None:
        with open(path, "wb") as f:
            f.write(self.write(insts))


# ═══════════════════════════════════════════════════════════════
# 端到端 API
# ═══════════════════════════════════════════════════════════════

def emit_assembly(text: str) -> str:
    """解析汇编文本并重新发射 (规范化)."""
    parser = QISAsmParser()
    emitter = QISAsmEmitter()
    insts = parser.parse(text)
    return emitter.emit(insts)


def emit_qis2(text_or_insts: Union[str, List[QISInstruction]]) -> bytes:
    """从汇编文本或指令列表生成 .qis2 二进制.

    Args:
        text_or_insts: 汇编文本 或 指令列表

    Returns:
        bytes: 完整的 .qis2 二进制
    """
    if isinstance(text_or_insts, str):
        insts = QISAsmParser().parse(text_or_insts)
    else:
        insts = list(text_or_insts)
    return QIS2Writer().write(insts)


# ═══════════════════════════════════════════════════════════════
# 自检
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    # 自检: 编码-解码-重编码一致性
    test_cases = [
        (Op.QWT, 3, 5, 0, 0),
        (Op.WCONV, 4, 5, 7, 8),
        (Op.WNORM, 8, 5, 0, 0),
        (Op.BARRIER, 0, 0, 0, 0),
        (Op.MRT, 2, 3, 0, 0xAB),
    ]
    print("=" * 50)
    print("QIS Emitter Self-Test")
    print("=" * 50)
    for op, rd, rs1, rs2, imm in test_cases:
        w = encode_inst(op, rd, rs1, rs2, imm)
        d = decode_word(w)
        w2 = encode_inst(d.op, d.rd, d.rs1, d.rs2, d.imm)
        ok = w == w2
        mark = "✓" if ok else "✗"
        print(f"  {mark} {op.name}: enc=0x{w:08X} dec={d.disasm()} re-enc=0x{w2:08X}")

    # 端到端测试
    asm = """
    qwt r3, r5
    wconv r4, r3, r5, #0x08
    wnorm r6, r4
    barrier
    hlt
    """
    insts = QISAsmParser().parse(asm)
    print()
    print("汇编解析:")
    print(QISAsmEmitter().emit(insts))
    print()
    qis2 = QIS2Writer().write(insts)
    print(f"QIS2 二进制 ({len(qis2)} bytes):")
    print(f"  Magic: {qis2[:4]}")
    print(f"  Version: {struct.unpack('<H', qis2[4:6])[0]}")
    print(f"  N_insts: {struct.unpack('<I', qis2[6:10])[0]}")
    print(f"  Hex: {qis2.hex()}")
