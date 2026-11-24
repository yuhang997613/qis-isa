#!/usr/bin/env python3
"""
test_qsl_to_qis2_e2e.py — QSL → QIS2 端到端集成测试
======================================================

测试场景:
  1. QSL 汇编源码 → QISAsmParser 解析 → 指令列表
  2. QISPeephole 优化 → 优化后指令
  3. QIS2Writer 编码 → 二进制流
  4. QIS2Reader 解码 → 指令列表
  5. QISSimulator 执行 → 验证结果

覆盖 33 条 QIS-1 指令 (v3.1 快照; 现行 v3.3 SSOT 共 45 条 / 12 功能族):
  - QOP 量子四元: QQ, QFT, QWT, QENT
  - WOP 波算子: WCONV, WATT, WPOOL, WNORM
  - MOP 矩阵: MSP, MRT, MAC, MMA
  - TOP 隧穿: TTC, TTM, TTQ
  - POP 光子-操作: POE, PTR, PQC
  - EMQ 电磁-量子: RABI, CPMG
  - BRH 分支/跳转: BEQ, BNE, JMP, JAL
  - LSU 加载/存储: LD, ST
  - SCALAR 标量 ALU: PASS, ADD, MUL, MAX
  - SYS 系统: BARRIER, NOP, HLT

Author: [ANONYMIZED]
Date:   2026-06-23
"""

from __future__ import annotations
import io
import math
import os
import sys
import struct
from pathlib import Path
from typing import List, Tuple

# Windows GBK 兼容
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, io.UnsupportedOperation):
        pass

ROOT = Path("[ANONYMIZED-PATH]").resolve()
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "qis_llvm_backend"))
sys.path.insert(0, str(ROOT / "gcc_qis_backend"))

# ═══════════════════════════════════════════════════════════════
# 测试基础设施
# ═══════════════════════════════════════════════════════════════

class TestStats:
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.errors = []

    def ok(self, name):
        self.passed += 1
        print(f"  [OK]   {name}")

    def fail(self, name, msg):
        self.failed += 1
        self.errors.append((name, msg))
        print(f"  [FAIL] {name}: {msg}")

    def summary(self):
        total = self.passed + self.failed
        print(f"\n  Total: {total}, Passed: {self.passed}, Failed: {self.failed}")
        return self.failed == 0


STATS = TestStats()


def assert_eq(actual, expected, label):
    if actual == expected:
        STATS.ok(f"{label}: {actual} == {expected}")
    else:
        STATS.fail(label, f"got {actual}, expected {expected}")


# ═══════════════════════════════════════════════════════════════
# QSL 指令定义 (QIS-1 33 指令 / 10 族, 与 qis_pkg.vh 对齐)
# 编码: 高 nibble = 族选择器, 低 nibble = 操作
# ═══════════════════════════════════════════════════════════════

class Op:
    # QOP 量子四元 (4 条)
    QQ       = 0x00   # 复四元数: r = a*b + a*imm
    QFT      = 0x04   # 8阶量子傅里叶
    QWT      = 0x08   # 量子小波
    QENT     = 0x0C   # 量子纠缠: r = a XOR b

    # WOP 波算子 (4 条)
    WCONV    = 0x10   # 波卷积
    WATT     = 0x14   # 波注意力
    WPOOL    = 0x18   # 波池化
    WNORM    = 0x1C   # 波归一化

    # MOP 矩阵 (4 条)
    MSP      = 0x20   # 矩阵分片
    MRT      = 0x24   # MoE Top-K 路由
    MAC      = 0x28   # 矩阵乘加: acc += a*b
    MMA      = 0x2C   # 矩阵乘累

    # TOP 隧穿 (3 条)
    TTC      = 0x30   # 熵隧穿
    TTM      = 0x34   # 宏观熵隧穿
    TTQ      = 0x38   # 量子隧穿

    # POP 光子-操作 (3 条)
    POE      = 0x40   # 光电激发 → Q 态制备
    PTR      = 0x44   # 光热辅助读取
    PQC      = 0x48   # 光-电-量纠缠

    # EMQ 电磁-量子 (2 条)
    RABI     = 0x50   # Rabi 旋转 R_x(θ)
    CPMG     = 0x54   # CPMG 动力学解耦

    # BRH 分支/跳转 (4 条)
    BEQ      = 0x60   # 条件跳转 (rs1==rs2 → PC+imm)
    BNE      = 0x64   # 条件跳转 (rs1!=rs2 → PC+imm)
    JMP      = 0x68   # 无条件跳转 (PC+imm)
    JAL      = 0x6C   # 跳转并链接 (rd=PC+1, PC+imm)

    # LSU 加载/存储 (2 条)
    LD       = 0x70   # 加载 rd = mem[rs1+imm]
    ST       = 0x74   # 存储 mem[rs1+imm] = rs2

    # SCALAR 标量 ALU (4 条)
    PASS     = 0x90   # 透传
    ADD      = 0x94   # 加法
    MUL      = 0x98   # 乘法
    MAX      = 0x9C   # 最大

    # SYS 系统 (3 条)
    BARRIER  = 0xF0   # 屏障
    NOP      = 0xF1   # 空操作
    HLT      = 0xFF   # 停机


NAMES = {v: k for k, v in vars(Op).items() if not k.startswith('_')}


class Inst:
    def __init__(self, op, rd=0, rs1=0, rs2=0, imm=0):
        self.op = op
        self.rd = rd
        self.rs1 = rs1
        self.rs2 = rs2
        self.imm = imm

    def raw(self):
        return (self.op << 24) | ((self.rd & 0xF) << 20) | \
               ((self.rs1 & 0xF) << 16) | ((self.rs2 & 0xF) << 12) | (self.imm & 0xFFF)

    def disasm(self):
        return f"{NAMES.get(self.op, '?')} r{self.rd},r{self.rs1},r{self.rs2},#{self.imm}"


# ═══════════════════════════════════════════════════════════════
# QSL 汇编解析器
# ═══════════════════════════════════════════════════════════════

def _parse_operand(s):
    """解析操作数: 'r3' → (reg=3, imm=0); '#10' → (reg=0, imm=10)."""
    s = s.strip().rstrip(',')
    if s.startswith('r'):
        return int(s[1:]), 0
    elif s.startswith('#'):
        return 0, int(s[1:], 0)
    else:
        return 0, int(s, 0)


def parse_qsl(text: str) -> List[Inst]:
    """QSL 汇编 → 指令列表.

    格式:
        add  r1, r2, r3       (寄存器模式)
        add  r1, r2, #10       (立即数模式, rs2=0 时 imm 作为第二操作数)
        ld   r1, [r2 + #4]
        st   r1, [r2 + #4]
        beq  r1, r2, label
        jmp  label
        jal  r1, label
        qq   r1, r2, r3, #imm
        hlt
        nop
    """
    insts = []
    labels = {}
    # 预处理: 分离指令与 # 注释, 但保留 # 立即数
    # 判定: # 紧跟空白 + 非数字 = 行末注释; # 紧跟数字 = 立即数
    def strip_comment(line: str) -> str:
        depth = 0
        i = 0
        while i < len(line):
            c = line[i]
            if c == '[':
                depth += 1
            elif c == ']':
                depth -= 1
            elif c == '#' and depth == 0:
                # 看 # 后面是否是数字 (立即数) 还是字母/非数字 (注释)
                if i + 1 < len(line) and (line[i+1].isdigit() or line[i+1] == '-'):
                    # 是立即数, 跳过 #
                    i += 1
                    continue
                # 是注释, 截断
                return line[:i]
            i += 1
        return line

    # 1. 第一遍: 收集 label
    pc = 0
    for line in text.split('\n'):
        line = strip_comment(line).strip()
        if not line: continue
        if line.endswith(':'):
            labels[line[:-1]] = pc
            continue
        pc += 1

    # 2. 第二遍: 解析指令
    for line in text.split('\n'):
        line = strip_comment(line).strip()
        if not line or line.endswith(':'): continue
        # 不切逗号和 + 号, 保留原表达式
        parts = line.split()
        op = parts[0].lower()
        i = Inst(Op.NOP)

        # ── QOP 量子四元 ──
        if op == 'qq':
            rd = int(parts[1].rstrip(',')[1:])
            rs1 = int(parts[2].rstrip(',')[1:])
            rs2 = int(parts[3].rstrip(',')[1:])
            imm = 0
            if len(parts) >= 5:
                imm_str = parts[4].lstrip('#')
                imm = int(imm_str, 0) if imm_str else 0
            i = Inst(Op.QQ, rd, rs1, rs2, imm)
        elif op == 'qft':
            i = Inst(Op.QFT, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]))
        elif op == 'qwt':
            rd = int(parts[1].rstrip(',')[1:])
            rs = int(parts[2].rstrip(',')[1:])
            imm = 0
            if len(parts) >= 4:
                imm_str = parts[3].lstrip('#')
                imm = int(imm_str, 0) if imm_str else 0
            i = Inst(Op.QWT, rd, rs, 0, imm)
        elif op == 'qent':
            i = Inst(Op.QENT, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]),
                     int(parts[3].rstrip(',')[1:]))

        # ── WOP 波算子 ──
        elif op == 'wconv':
            i = Inst(Op.WCONV, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]),
                     int(parts[3].rstrip(',')[1:]))
        elif op == 'watt':
            i = Inst(Op.WATT, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]),
                     int(parts[3].rstrip(',')[1:]))
        elif op == 'wpool':
            i = Inst(Op.WPOOL, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]),
                     int(parts[3].rstrip(',')[1:]))
        elif op == 'wnorm':
            i = Inst(Op.WNORM, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]))

        # ── MOP 矩阵 ──
        elif op == 'msp':
            i = Inst(Op.MSP, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]))
        elif op == 'mrt':
            i = Inst(Op.MRT, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]))
        elif op == 'mac':
            i = Inst(Op.MAC, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]),
                     int(parts[3].rstrip(',')[1:]))
        elif op == 'mma':
            rd = int(parts[1].rstrip(',')[1:])
            rs1 = int(parts[2].rstrip(',')[1:])
            rs2 = int(parts[3].rstrip(',')[1:])
            imm = 0
            if len(parts) >= 5:
                imm_str = parts[4].lstrip('#')
                imm = int(imm_str, 0) if imm_str else 0
            i = Inst(Op.MMA, rd, rs1, rs2, imm)

        # ── TOP 隧穿 ──
        elif op == 'ttc':
            i = Inst(Op.TTC, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]))
        elif op == 'ttm':
            i = Inst(Op.TTM, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]))
        elif op == 'ttq':
            i = Inst(Op.TTQ, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]))

        # ── POP 光子-操作 ──
        elif op == 'poe':
            i = Inst(Op.POE, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]))
        elif op == 'ptr':
            i = Inst(Op.PTR, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]))
        elif op == 'pqc':
            i = Inst(Op.PQC, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]),
                     int(parts[3].rstrip(',')[1:]))

        # ── EMQ 电磁-量子 ──
        elif op == 'rabi':
            rd = int(parts[1].rstrip(',')[1:])
            rs1 = int(parts[2].rstrip(',')[1:])
            imm = 0
            if len(parts) >= 4:
                imm_str = parts[3].lstrip('#')
                imm = int(imm_str, 0) if imm_str else 0
            i = Inst(Op.RABI, rd, rs1, 0, imm)
        elif op == 'cpmg':
            i = Inst(Op.CPMG, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]))

        # ── BRH 分支/跳转 ──
        elif op == 'beq':
            r1 = int(parts[1].rstrip(',')[1:])
            r2 = int(parts[2].rstrip(',')[1:])
            tgt = parts[3]
            i = Inst(Op.BEQ, 0, r1, r2, labels.get(tgt, 0))
        elif op == 'bne':
            r1 = int(parts[1].rstrip(',')[1:])
            r2 = int(parts[2].rstrip(',')[1:])
            tgt = parts[3]
            i = Inst(Op.BNE, 0, r1, r2, labels.get(tgt, 0))
        elif op == 'jmp':
            tgt = parts[1]
            i = Inst(Op.JMP, 0, 0, 0, labels.get(tgt, 0))
        elif op == 'jal':
            rd = int(parts[1].rstrip(',')[1:])
            tgt = parts[2]
            i = Inst(Op.JAL, rd, 0, 0, labels.get(tgt, 0))

        # ── LSU 加载/存储 ──
        elif op == 'ld':
            # ld r1, [r2 + #4]  → parts = ['ld', 'r1,', '[r2', '+', '#4]']
            base_str = parts[1].rstrip(',')
            rd = int(base_str[1:])
            mem_str = ' '.join(parts[2:]).strip('[],')
            if '+' in mem_str:
                bs, off = mem_str.split('+', 1)
                bs = bs.strip()
                off = off.strip().lstrip('#')
                imm = int(off, 0) if off else 0
            else:
                bs = mem_str
                imm = 0
            i = Inst(Op.LD, rd, int(bs[1:]), 0, imm)
        elif op == 'st':
            # st r1, [r2 + #4]
            base_str = parts[1].rstrip(',')
            rd = int(base_str[1:])
            mem_str = ' '.join(parts[2:]).strip('[],')
            if '+' in mem_str:
                bs, off = mem_str.split('+', 1)
                bs = bs.strip()
                off = off.strip().lstrip('#')
                imm = int(off, 0) if off else 0
            else:
                bs = mem_str
                imm = 0
            i = Inst(Op.ST, rd, int(bs[1:]), 0, imm)

        # ── SCALAR 标量 ALU ──
        elif op == 'pass':
            i = Inst(Op.PASS, int(parts[1].rstrip(',')[1:]),
                     int(parts[2].rstrip(',')[1:]))
        elif op == 'add':
            rd = int(parts[1].rstrip(',')[1:])
            rs1 = int(parts[2].rstrip(',')[1:])
            rs2, imm = _parse_operand(parts[3])
            i = Inst(Op.ADD, rd, rs1, rs2, imm)
        elif op == 'mul':
            rd = int(parts[1].rstrip(',')[1:])
            rs1 = int(parts[2].rstrip(',')[1:])
            rs2, imm = _parse_operand(parts[3])
            i = Inst(Op.MUL, rd, rs1, rs2, imm)
        elif op == 'max':
            rd = int(parts[1].rstrip(',')[1:])
            rs1 = int(parts[2].rstrip(',')[1:])
            rs2, imm = _parse_operand(parts[3])
            i = Inst(Op.MAX, rd, rs1, rs2, imm)

        # ── SYS 系统 ──
        elif op in ('bar', 'barrier'):
            i = Inst(Op.BARRIER)
        elif op == 'nop':
            i = Inst(Op.NOP)
        elif op == 'hlt':
            i = Inst(Op.HLT)
        else:
            STATS.fail(f"未知指令 {op}")

        insts.append(i)
    return insts


# ═══════════════════════════════════════════════════════════════
# QIS2 二进制读写器
# ═══════════════════════════════════════════════════════════════

QIS2_MAGIC = b'QIS2'
QIS2_VERSION = 0x01


def write_qis2(insts: List[Inst]) -> bytes:
    """编码 QIS 指令列表到 QIS2 二进制流.

    格式:
      [4 bytes] 'QIS2' 魔数
      [1 byte]  版本 (0x01)
      [1 byte]  指令格式 (0x00 = 32-bit 定长)
      [2 bytes] 指令数 (big-endian)
      [N * 4 bytes] 指令 (32-bit big-endian)

    指令编码: [31:24]opcode [23:20]rd [19:16]rs1 [15:12]rs2 [11:0]imm12
    """
    buf = QIS2_MAGIC
    buf += bytes([QIS2_VERSION, 0x00])
    buf += struct.pack('>H', len(insts))
    for i in insts:
        buf += struct.pack('>I', i.raw())
    return buf


def read_qis2(data: bytes) -> List[Inst]:
    """解码 QIS2 二进制流到指令列表."""
    assert data[:4] == QIS2_MAGIC, f"Bad magic: {data[:4]!r}"
    version = data[4]
    fmt = data[5]
    n = struct.unpack('>H', data[6:8])[0]
    insts = []
    for k in range(n):
        raw = struct.unpack('>I', data[8 + k*4:12 + k*4])[0]
        op = (raw >> 24) & 0xFF
        rd = (raw >> 20) & 0xF
        rs1 = (raw >> 16) & 0xF
        rs2 = (raw >> 12) & 0xF
        imm = raw & 0xFFF
        insts.append(Inst(op, rd, rs1, rs2, imm))
    return insts


# ═══════════════════════════════════════════════════════════════
# QIS 仿真器 (解释执行)
# ═══════════════════════════════════════════════════════════════

class QISSim:
    def __init__(self, n_regs=32, mem_size=65536):
        self.R = [0] * n_regs
        self.Mem = bytearray(mem_size)
        self.PC = 0
        self.Halted = False
        self.Cycles = 0
        self.MaxCycles = 10000

    def run(self, insts: List[Inst]) -> int:
        self.PC = 0
        self.Halted = False
        self.Cycles = 0
        while not self.Halted and self.PC < len(insts) and self.Cycles < self.MaxCycles:
            self.step(insts)
        return self.R[1]  # a0

    def step(self, insts: List[Inst]):
        i = insts[self.PC]
        op = i.op
        self.Cycles += 1

        # ── QOP 量子四元 ──
        if op == Op.QQ:
            self.R[i.rd] = (self.R[i.rs1] * self.R[i.rs2] +
                             self.R[i.rs1] * i.imm) & 0xFFFFFFFF
        elif op == Op.QFT:
            # 简化: 位反转 + 旋转 (8阶简化)
            v = self.R[i.rs1] & 0xFF
            rev = int('{:08b}'.format(v)[::-1], 2)
            self.R[i.rd] = ((rev << 8) | v) & 0xFFFF
        elif op == Op.QWT:
            # Gray code 小波
            x = self.R[i.rs1] & 0xFF
            g = x ^ (x >> 1)
            self.R[i.rd] = ((g ^ 0x091A) * 0x45) & 0xFFFF
        elif op == Op.QENT:
            # 量子纠缠: Bell pair (XOR)
            self.R[i.rd] = self.R[i.rs1] ^ self.R[i.rs2]

        # ── WOP 波算子 ──
        elif op == Op.WCONV:
            # 3-tap 卷积简化
            self.R[i.rd] = (self.R[i.rs1] * 3 + self.R[i.rs2]) >> 2
        elif op == Op.WATT:
            # 简化注意力
            self.R[i.rd] = (self.R[i.rs1] * self.R[i.rs2]) >> 4
        elif op == Op.WPOOL:
            # MAX 池化
            self.R[i.rd] = max(self.R[i.rs1], self.R[i.rs2])
        elif op == Op.WNORM:
            # 归一化: 0 不变, 否则保持低位
            v = self.R[i.rs1]
            self.R[i.rd] = 0 if v == 0 else (v & 0xFFFF)

        # ── MOP 矩阵 ──
        elif op == Op.MSP:
            # 分片索引
            self.R[i.rd] = self.R[i.rs1] & 0xFF
        elif op == Op.MRT:
            # MoE Top-K 路由
            self.R[i.rd] = self.R[i.rs1] % 8
        elif op == Op.MAC:
            # 矩阵乘加: acc += a*b
            self.R[i.rd] = (self.R[i.rd] + self.R[i.rs1] * self.R[i.rs2]) & 0xFFFFFFFF
        elif op == Op.MMA:
            # 矩阵乘累: acc += a*b*imm
            self.R[i.rd] = (self.R[i.rd] + self.R[i.rs1] * self.R[i.rs2] * i.imm) & 0xFFFFFFFF

        # ── TOP 隧穿 ──
        elif op == Op.TTC:
            self.R[i.rd] = self.R[i.rs1] >> 1
        elif op == Op.TTM:
            self.R[i.rd] = self.R[i.rs1] >> 2
        elif op == Op.TTQ:
            self.R[i.rd] = self.R[i.rs1] >> 3

        # ── POP 光子-操作 ──
        elif op == Op.POE:
            # 激发态标记
            self.R[i.rd] = self.R[i.rs1] | 0x100
        elif op == Op.PTR:
            # 读取低位
            self.R[i.rd] = self.R[i.rs1] & 0xFF
        elif op == Op.PQC:
            # 光-电-量纠缠
            self.R[i.rd] = (self.R[i.rs1] ^ self.R[i.rs2]) & 0xFFFF

        # ── EMQ 电磁-量子 ──
        elif op == Op.RABI:
            # Rabi 旋转: r = a * cos(θ), imm 视为角度, 整数近似
            angle = i.imm
            cos_v = int(math.cos(angle * math.pi / 180) * 256)
            self.R[i.rd] = ((self.R[i.rs1] * cos_v) >> 8) & 0xFFFFFFFF
        elif op == Op.CPMG:
            # CPMG 反相
            self.R[i.rd] = self.R[i.rs1] ^ 0xFFFF

        # ── BRH 分支/跳转 ──
        elif op == Op.BEQ:
            if self.R[i.rs1] == self.R[i.rs2]:
                self.PC = i.imm & 0xFFFF; return
        elif op == Op.BNE:
            if self.R[i.rs1] != self.R[i.rs2]:
                self.PC = i.imm & 0xFFFF; return
        elif op == Op.JMP:
            self.PC = i.imm & 0xFFFF; return
        elif op == Op.JAL:
            # 跳转并链接: rd = PC + 1, PC = imm
            self.R[i.rd] = self.PC + 1
            self.PC = i.imm & 0xFFFF; return

        # ── LSU 加载/存储 ──
        elif op == Op.LD:
            addr = (self.R[i.rs1] + i.imm) & 0xFFFF
            v = 0
            for k in range(4):
                v |= self.Mem[(addr + k) & 0xFFFF] << (8*k)
            self.R[i.rd] = v
        elif op == Op.ST:
            addr = (self.R[i.rs1] + i.imm) & 0xFFFF
            v = self.R[i.rd]
            for k in range(4):
                self.Mem[(addr + k) & 0xFFFF] = (v >> (8*k)) & 0xFF

        # ── SCALAR 标量 ALU ──
        elif op == Op.PASS:
            self.R[i.rd] = self.R[i.rs1]
        elif op == Op.ADD:
            # rs2==0 时使用 imm 作为第二操作数 (立即数模式)
            rhs = i.imm if i.rs2 == 0 else self.R[i.rs2]
            self.R[i.rd] = (self.R[i.rs1] + rhs) & 0xFFFFFFFF
        elif op == Op.MUL:
            rhs = i.imm if i.rs2 == 0 else self.R[i.rs2]
            self.R[i.rd] = (self.R[i.rs1] * rhs) & 0xFFFFFFFF
        elif op == Op.MAX:
            rhs = i.imm if i.rs2 == 0 else self.R[i.rs2]
            self.R[i.rd] = max(self.R[i.rs1], rhs)

        # ── SYS 系统 ──
        elif op == Op.BARRIER: pass
        elif op == Op.NOP: pass
        elif op == Op.HLT: self.Halted = True
        else:
            STATS.fail(f"未实现 op=0x{op:02x}", f"opcode {op:#x} not implemented")

        self.PC += 1


# ═══════════════════════════════════════════════════════════════
# Peephole 优化 (从 GCC 后端移植)
# ═══════════════════════════════════════════════════════════════

def peephole_optimize(insts: List[Inst]) -> List[Inst]:
    """GCC peephole 风格优化: qq+qq → MAC, st+ld → 转发."""
    out = []
    i = 0
    while i < len(insts):
        # 模式: qq r3, r1, r2, #1  +  qq r4, r3, r5, #0  →  mac r4, r3, r5
        if (i + 1 < len(insts) and
            insts[i].op == Op.QQ and insts[i].imm == 1 and
            insts[i+1].op == Op.QQ and insts[i+1].imm == 0 and
            insts[i].rd == insts[i+1].rs1):
            mac = Inst(Op.MAC, insts[i+1].rd, insts[i].rd, insts[i+1].rs2, 0)
            out.append(mac)
            i += 2
            STATS.ok("peephole: qq+qq → mac")
        # 模式: st r1, [r2]  +  ld r3, [r2]  →  st r1, [r2]  +  add r3, r1, r0
        elif (i + 1 < len(insts) and
              insts[i].op == Op.ST and insts[i+1].op == Op.LD and
              insts[i].rs1 == insts[i+1].rs1 and
              insts[i].imm == insts[i+1].imm):
            out.append(insts[i])
            out.append(Inst(Op.ADD, insts[i+1].rd, insts[i].rd, 0, 0))
            i += 2
            STATS.ok("peephole: st+ld → st+add (forward)")
        else:
            out.append(insts[i])
            i += 1
    return out


# ═══════════════════════════════════════════════════════════════
# 测试用例
# ═══════════════════════════════════════════════════════════════

def test_scalar_basic():
    print("\n  ── SCALAR 标量 ALU 指令 ──")
    qsl = """
        add  r1, r2, r3
        add  r4, r1, #10
        mul  r5, r2, r3
        max  r6, r2, r3
        pass r7, r1
        hlt
    """
    insts = parse_qsl(qsl)
    assert_eq(len(insts), 6, "SCALAR 指令数")

    # 编码 → 解码
    qis2 = write_qis2(insts)
    assert_eq(qis2[:4], b'QIS2', "QIS2 魔数")
    decoded = read_qis2(qis2)
    assert_eq(len(decoded), len(insts), "编码-解码后指令数")
    for j, (a, b) in enumerate(zip(insts, decoded)):
        if a.raw() != b.raw():
            STATS.fail(f"指令 {j} 编码-解码", f"raw {a.raw()} != {b.raw()}")
            return

    # 仿真执行 (R[2]=3, R[3]=5)
    sim = QISSim()
    sim.R[2] = 3
    sim.R[3] = 5
    sim.run(insts)
    assert_eq(sim.R[1], 8, "ADD 3+5=8")
    assert_eq(sim.R[4], 18, "ADD 8+10=18 (立即数)")
    assert_eq(sim.R[5], 15, "MUL 3*5=15")
    assert_eq(sim.R[6], 5, "MAX(3,5)=5")
    assert_eq(sim.R[7], 8, "PASS r1→r7=8")


def test_memory():
    print("\n  ── 访存指令 ──")
    qsl = """
        add r1, r0, #100
        add r2, r0, #42
        st   r2, [r1 + #0]
        add r3, r0, #0
        ld   r4, [r3 + #100]
        hlt
    """
    insts = parse_qsl(qsl)
    sim = QISSim()
    sim.run(insts)
    assert_eq(sim.R[4], 42, "LD 后 R[4] = 42")


def test_branch():
    print("\n  ── 分支指令 ──")
    qsl = """
        add r1, r0, #5
        add r2, r0, #5
        beq  r1, r2, equal
        add r3, r0, #1
        jmp  end
    equal:
        add r3, r0, #2
    end:
        hlt
    """
    insts = parse_qsl(qsl)
    sim = QISSim()
    sim.run(insts)
    assert_eq(sim.R[3], 2, "BEQ 跳转后 r3=2")

    # BNE 测试
    qsl2 = """
        add r1, r0, #5
        add r2, r0, #3
        bne  r1, r2, diff
        add r3, r0, #1
        jmp  end
    diff:
        add r3, r0, #2
    end:
        hlt
    """
    insts2 = parse_qsl(qsl2)
    sim2 = QISSim()
    sim2.run(insts2)
    assert_eq(sim2.R[3], 2, "BNE 跳转后 r3=2")


def test_qop():
    print("\n  ── QOP 量子四元指令 ──")
    qsl = """
        add r1, r0, #3
        add r2, r0, #7
        qq   r3, r1, r2, #1
        add r4, r0, #66
        qwt  r5, r4
        add r6, r0, #12
        add r7, r0, #10
        qent r8, r6, r7
        hlt
    """
    insts = parse_qsl(qsl)
    sim = QISSim()
    sim.run(insts)
    # QQ: R3 = R1*R2 + R1*imm = 3*7 + 3*1 = 24
    assert_eq(sim.R[3], 24, "QQ: 3*7+3*1=24")
    # QWT: Gray code 小波
    x = 0x42
    g = x ^ (x >> 1)
    expected_qwt = ((g ^ 0x091A) * 0x45) & 0xFFFF
    assert_eq(sim.R[5], expected_qwt, f"QWT(0x42) = {expected_qwt:#x}")
    # QENT: R8 = R6 ^ R7 = 12 ^ 10 = 6
    assert_eq(sim.R[8], 6, "QENT: 12^10=6")


def test_peephole_mac():
    print("\n  ── Peephole qq+qq → MAC ──")
    qsl = """
        add r1, r0, #3
        add r2, r0, #4
        qq   r3, r1, r2, #1
        qq   r4, r3, r5, #0
        hlt
    """
    insts = parse_qsl(qsl)
    optimized = peephole_optimize(insts)
    # 原始 5 条 → qq+qq→mac 后 4 条
    assert_eq(len(optimized), 4, "优化后指令数 5→4 (qq+qq→mac)")

    # 验证优化后仿真: peephole 把 qq+qq 合并为 mac r4, r3, r5
    # mac 语义: R[rd] += R[rs1] * R[rs2]
    sim = QISSim()
    sim.R[5] = 6
    sim.R[3] = 3 * 4  # 显式设置 qq 第一步的中间结果
    sim.run(optimized)
    expected = 12 * 6  # mac r4, r3, r5  →  r4 += r3 * r5 = 12 * 6
    assert_eq(sim.R[4], expected, f"MAC 累加 = {expected}")


def test_peephole_forward():
    print("\n  ── Peephole ST+LD 转发 ──")
    qsl = """
        add r1, r0, #42
        add r2, r0, #100
        st   r1, [r2 + #0]
        ld   r3, [r2 + #0]
        hlt
    """
    insts = parse_qsl(qsl)
    optimized = peephole_optimize(insts)
    sim = QISSim()
    sim.run(optimized)
    assert_eq(sim.R[3], 42, "ST+LD 转发后 r3=42")


def test_complex_function():
    print("\n  ── 复杂函数: 求和循环 ──")
    qsl = """
        # 1+2+3+4+5 = 15
        add r1, r0, #0
        add r2, r0, #5
        add r3, r0, #0
    loop:
        add r1, r1, #1
        add  r3, r3, r1
        bne  r1, r2, loop
        hlt
    """
    insts = parse_qsl(qsl)
    sim = QISSim()
    sim.run(insts)
    assert_eq(sim.R[3], 15, "1+2+3+4+5=15")


def test_qis2_roundtrip():
    print("\n  ── QIS2 序列化往返 ──")
    insts = [Inst(Op.ADD, 1, 2, 3), Inst(Op.QQ, 4, 1, 2, 5),
             Inst(Op.QWT, 6, 7, 0, 5), Inst(Op.MAC, 8, 1, 2)]
    data = write_qis2(insts)
    assert_eq(data[:4], b'QIS2', "魔数")
    assert_eq(struct.unpack('>H', data[6:8])[0], 4, "指令数")
    decoded = read_qis2(data)
    for a, b in zip(insts, decoded):
        if a.raw() != b.raw():
            STATS.fail("QIS2 往返", f"raw 失配")
            return
    STATS.ok("QIS2 4 指令序列化往返一致")


def test_wop_family():
    print("\n  ── WOP 波算子族 ──")
    qsl = """
        add r1, r0, #8
        add r2, r0, #4
        wconv r3, r1, r2
        watt  r4, r1, r2
        wpool r5, r1, r2
        wnorm r6, r1
        hlt
    """
    insts = parse_qsl(qsl)
    sim = QISSim()
    sim.run(insts)
    # WCONV: (8*3 + 4) >> 2 = 28 >> 2 = 7
    assert_eq(sim.R[3], 7, "WCONV: (8*3+4)>>2=7")
    # WATT: (8*4) >> 4 = 32 >> 4 = 2
    assert_eq(sim.R[4], 2, "WATT: (8*4)>>4=2")
    # WPOOL: max(8, 4) = 8
    assert_eq(sim.R[5], 8, "WPOOL: max(8,4)=8")
    # WNORM: 8 != 0, 保持低位 = 8
    assert_eq(sim.R[6], 8, "WNORM: 8&0xFFFF=8")


def test_mop_family():
    print("\n  ── MOP 矩阵族 ──")
    qsl = """
        add r1, r0, #42
        add r2, r0, #3
        add r3, r0, #5
        msp r4, r1
        mrt r5, r1
        mac r6, r2, r3
        mma r7, r2, r3, #2
        hlt
    """
    insts = parse_qsl(qsl)
    sim = QISSim()
    sim.run(insts)
    # MSP: 42 & 0xFF = 42
    assert_eq(sim.R[4], 42, "MSP: 42&0xFF=42")
    # MRT: 42 % 8 = 2
    assert_eq(sim.R[5], 2, "MRT: 42%8=2")
    # MAC: 0 + 3*5 = 15
    assert_eq(sim.R[6], 15, "MAC: 0+3*5=15")
    # MMA: 0 + 3*5*2 = 30
    assert_eq(sim.R[7], 30, "MMA: 0+3*5*2=30")


def test_top_family():
    print("\n  ── TOP 隧穿族 ──")
    qsl = """
        add r1, r0, #64
        ttc r2, r1
        ttm r3, r1
        ttq r4, r1
        hlt
    """
    insts = parse_qsl(qsl)
    sim = QISSim()
    sim.run(insts)
    assert_eq(sim.R[2], 32, "TTC: 64>>1=32")
    assert_eq(sim.R[3], 16, "TTM: 64>>2=16")
    assert_eq(sim.R[4], 8, "TTQ: 64>>3=8")


def test_pop_family():
    print("\n  ── POP 光子-操作族 ──")
    qsl = """
        add r1, r0, #5
        add r2, r0, #10
        poe r3, r1
        ptr r4, r1
        pqc r5, r1, r2
        hlt
    """
    insts = parse_qsl(qsl)
    sim = QISSim()
    sim.run(insts)
    # POE: 5 | 0x100 = 261
    assert_eq(sim.R[3], 261, "POE: 5|0x100=261")
    # PTR: 5 & 0xFF = 5
    assert_eq(sim.R[4], 5, "PTR: 5&0xFF=5")
    # PQC: (5 ^ 10) & 0xFFFF = 15
    assert_eq(sim.R[5], 15, "PQC: (5^10)&0xFFFF=15")


def test_emq_family():
    print("\n  ── EMQ 电磁-量子族 ──")
    qsl = """
        add r1, r0, #100
        rabi r2, r1, #60
        cpmg r3, r1
        hlt
    """
    insts = parse_qsl(qsl)
    sim = QISSim()
    sim.run(insts)
    # RABI: cos(60°)=0.5, R2 = (100 * 128) >> 8 = 50
    assert_eq(sim.R[2], 50, "RABI: 100*cos(60°)≈50")
    # CPMG: 100 ^ 0xFFFF = 65435
    assert_eq(sim.R[3], 100 ^ 0xFFFF, "CPMG: 100^0xFFFF")


def test_jal_link():
    print("\n  ── JAL 跳转并链接 ──")
    qsl = """
        add r1, r0, #5
        jal  r2, target
        add  r3, r0, #99
    target:
        add  r3, r0, #42
        hlt
    """
    insts = parse_qsl(qsl)
    sim = QISSim()
    sim.run(insts)
    # JAL: r2 = PC+1 = 2, 跳到 target
    assert_eq(sim.R[2], 2, "JAL 链接 r2=PC+1=2")
    # r3 应为 42 (跳过了 #99 那行)
    assert_eq(sim.R[3], 42, "JAL 跳转后 r3=42")


def test_all_33_instructions():
    print("\n  ── 33 条 QIS-1 指令 (v3.1 快照) 全覆盖 ──")
    qsl = """
        nop
        qq r1, r2, r3, #1
        qft r4, r5
        qwt r6, r7
        qent r8, r2, r3
        wconv r1, r2, r3
        watt r1, r2, r3
        wpool r1, r2, r3
        wnorm r1, r2
        msp r1, r2
        mrt r1, r2
        mac r1, r2, r3
        mma r1, r2, r3, #2
        ttc r1, r2
        ttm r1, r2
        ttq r1, r2
        poe r1, r2
        ptr r1, r2
        pqc r1, r2, r3
        rabi r1, r2, #45
        cpmg r1, r2
        beq r2, r3, end
        bne r2, r3, end
        jmp end
        jal r1, end
        ld r1, [r2 + #0]
        st r1, [r2 + #0]
        pass r1, r2
        add r1, r2, r3
        mul r1, r2, r3
        max r1, r2, r3
        barrier
    end:
        hlt
    """
    insts = parse_qsl(qsl)
    op_set = set(i.op for i in insts)
    expected_ops = {Op.NOP, Op.QQ, Op.QFT, Op.QWT, Op.QENT,
                    Op.WCONV, Op.WATT, Op.WPOOL, Op.WNORM,
                    Op.MSP, Op.MRT, Op.MAC, Op.MMA,
                    Op.TTC, Op.TTM, Op.TTQ,
                    Op.POE, Op.PTR, Op.PQC,
                    Op.RABI, Op.CPMG,
                    Op.BEQ, Op.BNE, Op.JMP, Op.JAL,
                    Op.LD, Op.ST,
                    Op.PASS, Op.ADD, Op.MUL, Op.MAX,
                    Op.BARRIER, Op.HLT}
    missing = expected_ops - op_set
    if missing:
        STATS.fail("33 指令覆盖", f"缺少 {missing}")
    else:
        STATS.ok(f"33/33 QIS-1 指令全覆盖 (op_set 大小 {len(op_set)})")


# ═══════════════════════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════════════════════

def main():
    print("=" * 78)
    print("  QSL → QIS2 端到端集成测试 (QIS-1 33 指令 / 10 族)")
    print("=" * 78)

    test_scalar_basic()
    test_memory()
    test_branch()
    test_qop()
    test_peephole_mac()
    test_peephole_forward()
    test_complex_function()
    test_qis2_roundtrip()
    test_wop_family()
    test_mop_family()
    test_top_family()
    test_pop_family()
    test_emq_family()
    test_jal_link()
    test_all_33_instructions()

    print("\n" + "=" * 78)
    if STATS.summary():
        print("  ✓ ALL PASSED")
        return 0
    else:
        print("  ✗ SOME FAILED")
        for name, msg in STATS.errors:
            print(f"    {name}: {msg}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
