"""
qis_gcc_emitter — GCC 风格 peephole 优化器 (Python 实现)

模拟 GCC 的 peephole pass:
  - 模式匹配: 识别 QIS 指令序列
  - 优化: 折叠 mul+add → MAC, xor+and → QENT 等

这是 GCC 机器描述的 Python 等价物, 可独立运行.
"""
from .peephole import (
    QISPeephole,
    PeepholePattern,
    match_mul_add_to_mac,
    match_xor_to_qent,
    match_repeated_qwt,
    rewrite_mul_add_to_mac,
    rewrite_xor_to_qent,
    rewrite_repeated_qwt,
    apply_peephole,
    DEFAULT_PATTERNS,
)

__version__ = "0.1.0"
__all__ = [
    "QISPeephole",
    "PeepholePattern",
    "match_mul_add_to_mac",
    "match_xor_to_qent",
    "match_repeated_qwt",
    "rewrite_mul_add_to_mac",
    "rewrite_xor_to_qent",
    "rewrite_repeated_qwt",
    "apply_peephole",
    "DEFAULT_PATTERNS",
    "__version__",
]
