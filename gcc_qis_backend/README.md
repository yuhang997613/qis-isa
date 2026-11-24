# GCC Backend for -march=rv64ixqiswave

GCC 后端补丁, 在标准 RISC-V 后端基础上增加 **Xqiswave** 扩展.

## 目录结构

```
gcc_qis_backend/
├── README.md                       # 本文件
├── gcc/                            # GCC 主干补丁
│   ├── config/
│   │   └── riscv/
│   │       ├── riscv-qiswave.md    # 机器描述 (18 条指令, v1.0 核心)
│   │       ├── riscv-qiswave.h     # 目标 hook 头
│   │       └── riscv-qiswave.c     # 目标 hook 实现
│   └── common/
│       └── config/
│           └── riscv/
│               └── riscv-qiswave-c.c  # 公共运行时
├── qis_gcc_emitter/                # 独立 Python 发射器 (起步推荐)
│   ├── __init__.py
│   ├── peephole.py                 # GCC peephole 优化模式
│   └── demo.py                     # 演示
└── tests/                          # 单元测试
    └── test_peephole.py
```

## 与 LLVM 后端的关系

| 维度 | LLVM | GCC |
|---|---|---|
| 集成方式 | TableGen (.td) | machine_desc (.md) |
| 目标钩子 | C++ 子类 | C target hook |
| 汇编格式 | MCInst | RTL expander |
| 主要文件 | `RISCVInstrInfoXqiswave.td` | `riscv-qiswave.md` |

## 编译示例

```bash
riscv64-unknown-elf-gcc -march=rv64ixqiswave -O2 wave_kernel.c -o wave_kernel.qis2
qis_run wave_kernel.qis2
```

## 快速开始 (推荐 qis_gcc_emitter)

```bash
python -m gcc_qis_backend.qis_gcc_emitter.demo
python -m pytest gcc_qis_backend/tests/
```

## 路线图

### P1 (当前) — 机器描述规范
- [x] 18 条核心 QIS 指令的 RTL 模式 (v1.0 核心; v3.3 SSOT 共 45 条, 详见 qis_pkg.vh)
- [x] Peephole 优化 (乘法折叠到 MAC)
- [x] 单元测试
- [x] 演示脚本

### P2 (未来) — GCC 主干集成
- [ ] 合并到 gcc/config/riscv/
- [ ] 完整的 reload 规则
- [ ] 调度模型

## 参考

- QIS 规范: [qis_spec/QIS-1_v1.0_spec.md](../qis_spec/QIS-1_v1.0_spec.md)
- LLVM 等价物: [../llvm_qis_backend/](../llvm_qis_backend/)
- 调试器: [../qis_debugger.py](../qis_debugger.py)
