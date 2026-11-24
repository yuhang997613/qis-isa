"""
qis_llvm_emitter — QIS 指令发射器 (独立 Python 实现)

功能:
  - LLVM IR (text format) → QIS 汇编
  - QIS 汇编 → .qis2 二进制 (与 qis_debugger 兼容)
  - 常见 IR 模式自动匹配 (加法/乘法/卷积/注意力)

用法:
  from llvm_qis_backend.qis_llvm_emitter import emit_qis2
  qis2_bytes = emit_qis2("llvm_ir.ll")

这是 LLVM 后端 -march=rv64ixqiswave 的轻量级实现,
完整版在 RISCV/ 目录的 TableGen 文件中.
"""
from .instr_emitter import (
    Op,
    QISAsmParser,
    QISAsmEmitter,
    QIS2Writer,
    emit_qis2,
    emit_assembly,
    QISInstruction,
    encode_qwt, encode_wconv, encode_wnorm, encode_barrier,
    QIS_OPCODES,
    LATENCY,
)
from .pattern_match import LLVMIRMatcher, match_to_qis

__version__ = "0.1.0"
__all__ = [
    "Op",
    "QISAsmParser",
    "QISAsmEmitter",
    "QIS2Writer",
    "emit_qis2",
    "emit_assembly",
    "QISInstruction",
    "encode_qwt",
    "encode_wconv",
    "encode_wnorm",
    "encode_barrier",
    "QIS_OPCODES",
    "LATENCY",
    "LLVMIRMatcher",
    "match_to_qis",
    "__version__",
]
