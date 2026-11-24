# QISWave LTO 高级优化设计文档 (Phase 7)

> WeaveSummer / MiniMax · 2026-06-22

## 1. 目标

实现 QISWave 工具链的**最高级优化能力**, 让编译器跨模块看到全程序:

1. **LTO (Link-Time Optimization)** — 跨模块内联/常量传播
2. **ThinLTO** — 可扩展的 LTO (适合大型程序)
3. **--gc-sections** — 未使用段裁剪
4. **JIT** — 运行时编译 (动态生成代码)
5. **IPA (Inter-Procedural Analysis)** — 跨函数分析
6. **DSE/DCE** — 死代码/死存储消除

## 2. LTO 架构

```
  ┌──────────────────────────────────────────────┐
  │                  QISWave LTO                  │
  └──────────────────────────────────────────────┘
            │                    │
            ▼                    ▼
  ┌────────────────┐   ┌────────────────┐
  │  Bitcode 输入   │   │  ELF .o 输入    │
  │  (跨模块 LLVM  │   │  (传统 .o)      │
  │   IR 优化)     │   │                │
  └────────────────┘   └────────────────┘
            │                    │
            ▼                    ▼
  ┌────────────────────────────────────────┐
  │           Whole Program IR             │
  │  (所有模块合并, 跨函数可见)            │
  └────────────────────────────────────────┘
            │
            ▼
  ┌────────────────────────────────────────┐
  │     QISWave 特定优化 Pass              │
  │  - 跨模块内联 (QIS 函数特化)           │
  │  - PSI 寄存器传播                       │
  │  - QWT 算子融合                         │
  │  - Wave 域常量传播                      │
  │  - 死代码消除 (未调用函数)              │
  └────────────────────────────────────────┘
            │
            ▼
  ┌────────────────────────────────────────┐
  │     重新指令选择 + RegAlloc             │
  │  (Phase 3 + Phase 4)                    │
  └────────────────────────────────────────┘
            │
            ▼
  ┌────────────────────────────────────────┐
  │     QIS 机器码发射                      │
  │  (Phase 5)                              │
  └────────────────────────────────────────┘
            │
            ▼
  ┌────────────────────────────────────────┐
  │     链接 + GC Sections                  │
  │  (Phase 6)                              │
  └────────────────────────────────────────┘
```

## 3. ThinLTO 架构 (可扩展)

```
  ┌────────────────────────────────────────────┐
  │              ThinLTO Compile                │
  └────────────────────────────────────────────┘
  步骤 1: 编译阶段
    - 编译每个 .c → .bc.thin (含摘要)
    - 摘要包含: 函数签名/调用图/内联候选
  步骤 2: 链接阶段
    - 合并所有摘要, 建立 cross-module index
    - 决定跨模块内联 (基于摘要, 不需要全部 IR)
  步骤 3: 后端优化
    - 单独编译每个 .bc.thin
    - 应用摘要决策, 进行跨模块内联
```

## 4. --gc-sections 算法

```python
def gc_sections(sections, symbols, entry):
  # 1. 标记入口可达
  reachable = mark_root_reachable(sections, entry)

  # 2. 迭代 mark-and-sweep
  changed = True
  while changed:
    changed = False
    for sec in sections:
      if sec in reachable:
        for ref in sec.references:
          if ref not in reachable:
            reachable.add(ref)
            changed = True

  # 3. 删除未引用的
  for sec in sections:
    if sec not in reachable:
      sec.drop()

  return sections
```

## 5. QISWave 特有优化

### 5.1 PSI 寄存器传播

当函数 A 接受 PSI 参数, 函数 B 调用 A 传入 PSI 字面值时,
LTO 可以在 B 内部直接使用字面值, 避免 A 的 call/return 开销。

```c
// 优化前
float16_t wconv(float16_t a, float16_t b) {
  return qis_wconv(a, b);
}
void use() {
  float16_t r = wconv(0.5f, 0.3f);  // call/return 开销
}

// 优化后 (PSI 传播)
void use() {
  float16_t r = qis_wconv(0.5f, 0.3f);  // 直接 inline
}
```

### 5.2 QWT 算子融合

将多个 QWT 调用合并为单条指令, 减少 dispatch 开销。

### 5.3 Wave 域常量传播

如果函数参数总为相同的复数常量, LTO 可以特化为常数版本。

## 6. JIT 架构

```
  ┌────────────────────────────────────────┐
  │              QISWave JIT                │
  └────────────────────────────────────────┘
            │
            ▼
  ┌────────────────────────────────────────┐
  │  源码 / LLVM IR / 汇编                  │
  │  输入: qis_jit_compile("foo", src)     │
  └────────────────────────────────────────┘
            │
            ▼
  ┌────────────────────────────────────────┐
  │  词法/语法分析                          │
  │  QISWaveLexer + QISWaveParser          │
  └────────────────────────────────────────┘
            │
            ▼
  ┌────────────────────────────────────────┐
  │  IR 构造 + QIS 优化                     │
  └────────────────────────────────────────┘
            │
            ▼
  ┌────────────────────────────────────────┐
  │  MC 发射 (复用 Phase 5)                │
  └────────────────────────────────────────┘
            │
            ▼
  ┌────────────────────────────────────────┐
  │  直接写入 eMRAM (mmap 48-bit 地址)      │
  │  qis_jit_call(handle)                  │
  └────────────────────────────────────────┘
```

## 7. API 设计

```cpp
// LTO
class QISWaveLTO {
public:
  bool addModule(LLVMModuleRef M);
  bool run(OptimizationLevel Level);
  QISLinkedOutput emit();
};

// ThinLTO
class QISWaveThinLTO {
public:
  bool addThinModule(const std::string &Path);
  bool runIndex();  // 索引阶段
  bool runBackend();  // 后端阶段
  QISLinkedOutput emit();
};

// GC Sections
class QISWaveGCSections {
public:
  QISLinkedOutput run(QISLinkedOutput &Input, const std::string &Entry);
};

// JIT
class QISWaveJIT {
public:
  QISWaveJIT();
  JITHandle compile(const std::string &Name, const std::string &Source);
  void *getCode(JITHandle H);
  void call(JITHandle H, ...);
  void release(JITHandle H);
};
```

## 8. 文件清单

| 文件 | 行数估计 | 角色 |
|------|----------|------|
| QISWAVE_LTO_DESIGN.md | 200 | LTO 设计文档 |
| QISWaveLTO.h | 120 | LTO 头 |
| QISWaveLTO.cpp | 400 | LTO 实现 |
| QISWaveThinLTO.h | 100 | ThinLTO 头 |
| QISWaveThinLTO.cpp | 350 | ThinLTO 实现 |
| QISWaveGCSections.h | 70 | GC 头 |
| QISWaveGCSections.cpp | 250 | GC 实现 |
| QISWaveJIT.h | 130 | JIT 头 |
| QISWaveJIT.cpp | 400 | JIT 实现 |
| lto_test.c | 200 | LTO 跨模块测试 |
| jit_test.c | 150 | JIT 编译测试 |
| qis_lto_validate.py | 300 | 验证器 |

## 9. 与 LLVM 集成

QISWave LTO 通过 LLVM 标准 LTO 框架:
- `llvm-lto2` 工具支持
- `libLTO` 库 C API
- 新增 `-flto` 和 `-flto=thin` 选项

QISWave 添加自定义 Pass:
- `QISWaveLTOFuncSpecialize` — PSI 函数特化
- `QISWaveLTOConstantFolding` — Wave 域常量折叠
- `QISWaveLTODeadFuncElim` — 死函数消除

## 10. 验证指标

| 指标 | 目标 |
|------|------|
| LTO 减少代码量 | 30%+ |
| ThinLTO 加速比 | 5x+ vs LTO |
| GC sections 减少 | 20%+ |
| JIT 启动延迟 | < 10ms |

---
> Phase 7 = 高级优化 (本设计)
> Phase 8 = 调试器 (DWARF + GDB)
