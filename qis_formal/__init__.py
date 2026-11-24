"""
qis_formal — QIS 指令集形式化参考实现

提供与 QIS_Formal.v 对应的 Python 实现:
  - Wave / RegisterFile 基础类型
  - QWT / WCONV / WNORM / BARRIER 语义
  - 6 条 Coq Theorem 的可执行验证
  - QIS_Formal_Core.v 编译验证入口 (coq_verify)

用法:
  python -m qis_formal
  python -m qis_formal.demo
  python -m qis_formal.coq_verify
"""
from .reference import (
    Wave,
    RegisterFile,
    MASK32,
    MASK64,
    i32_wrap,
    gray_encode,
    qwt_semantics,
    wconv_semantics,
    wnorm_semantics,
    barrier_semantics,
    prop_qwt_preserves_psi,
    prop_qwt_increments_pc,
    prop_qwt_bounded,
    prop_wconv_advances,
    prop_wnorm_magnitude_decreases,
    prop_barrier_terminates,
    prop_pc_monotonic,
    random_rf,
)

# Coq 验证入口 (QIS_Formal_Core.v)
try:
    from .coq_verify import (
        CoqValidator,
        parse_coq,
        try_real_coq,
        COQ_FILE,
        COQ_LEGACY,
    )
except ImportError:
    CoqValidator = None
    parse_coq = None
    try_real_coq = None
    COQ_FILE = None
    COQ_LEGACY = None

__version__ = "0.2.0"
__all__ = [
    "Wave",
    "RegisterFile",
    "qwt_semantics",
    "wconv_semantics",
    "wnorm_semantics",
    "barrier_semantics",
    "prop_qwt_preserves_psi",
    "prop_qwt_increments_pc",
    "prop_qwt_bounded",
    "prop_wconv_advances",
    "prop_wnorm_magnitude_decreases",
    "prop_barrier_terminates",
    "prop_pc_monotonic",
    "random_rf",
    "CoqValidator",
    "parse_coq",
    "try_real_coq",
    "COQ_FILE",
    "COQ_LEGACY",
    "__version__",
]
