# LLVM Backend for -march=rv64ixqiswave

RISC-V 后端补丁, 在标准 `rv64i` 基础上增加 **Xqiswave** 扩展,
使 LLVM/Clang 能识别 QIS 指令集, 并直接编译为 .qis2 二进制.

## 目录结构

```
llvm_qis_backend/
├── README.md                       # 本文件
├── RISCV/                          # LLVM 主干补丁 (TableGen + C++)
│   ├── RISCVInstrInfoXqiswave.td   # 18 条 QIS 指令 (v1.0 核心) 的 TableGen 定义
│   ├── RISCVRegisterInfoXqiswave.td# 16 GPR + 16 PSI 复数寄存器
│   ├── RISCVSubtargetXqiswave.h    # 子目标头
│   └── RISCVSubtargetXqiswave.cpp  # 特性查询
├── clang/                          # Clang 前端补丁
│   └── RISCVXqiswave.cpp           # __riscv_xqiswave 宏与 target feature
├── qis_llvm_emitter/               # 独立 Python 发射器 (推荐起步)
│   ├── __init__.py
│   ├── instr_emitter.py            # 汇编/QIS2 发射器
│   ├── pattern_match.py            # LLVM IR → QIS 指令模式匹配
│   └── demo.py                     # 演示
└── tests/                          # 单元测试
    └── test_emit.py
```

## 快速开始 (推荐 qis_llvm_emitter)

```bash
python -m llvm_qis_backend.qis_llvm_emitter.demo
python -m pytest llvm_qis_backend/tests/
```

## 路线图

### P1 (当前) — 独立 Python 发射器
- [x] 18 条核心 QIS 指令的汇编器 (v1.0 核心; v3.3 SSOT 共 45 条, 详见 qis_pkg.vh)
- [x] LLVM IR → QIS 指令模式匹配 (针对常见算术/向量)
- [x] .qis2 二进制输出
- [x] 演示与单元测试

### P2 (未来) — LLVM 主干集成
- [ ] TableGen 文件合并到 llvm-project
- [ ] 子目标 hook 实现
- [ ] Clang `-march=rv64ixqiswave` 启用
- [ ] 完整 LLVM build 验证

### P3 (可选) — 寄存器分配器扩展
- [ ] PSI 复数寄存器的特殊处理 (类 X86 VR128)
- [ ] 16 寄存器窗口的压力管理

## 编译示例

```bash
clang -march=rv64ixqiswave -O2 wave_kernel.c -o wave_kernel.qis2
qis_run wave_kernel.qis2  # 用 qis_debugger 加载执行
```

## 参考

- QIS 规范: [qis_spec/QIS-1_v1.0_spec.md](../qis_spec/QIS-1_v1.0_spec.md)
- 形式化语义: [qis_formal/QIS_Formal.v](../qis_formal/QIS_Formal.v)
- 调试器: [../qis_debugger.py](../qis_debugger.py)
