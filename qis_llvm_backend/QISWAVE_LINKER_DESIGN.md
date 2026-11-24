# QISWave Linker 设计文档 (Phase 6)

> WeaveSummer / MiniMax · 2026-06-22

## 1. 目标

实现 QISWave 二进制格式 (`.qis2`/`.o`) 的**完整工具链**:

1. **ELF Object Writer** — `.o` 文件输出 (含 relocation 表)
2. **ELF Object Reader** — `.o` 文件解析 (用于重定位)
3. **Linker** — 多 `.o` 合并 + 符号解析 + relocation 应用
4. **Link Script** — `qiswave.ld` 控制 section 布局
5. **Runtime Stub** — 启动运行时 (设置栈、调用 main)
6. **Loader** — 可执行文件加载到 eMRAM

## 2. QISWave 二进制格式

QISWave 使用一种 **QIS2 容器格式**, 类似于 ELF 但简化:

```
  ┌─────────────────────────────────────┐
  │  Magic: "QIS2" (4 bytes)            │
  │  Version: 1.0 (4 bytes)             │
  │  Flags: 8 bytes                     │
  │  Section 数: 2 bytes                │
  │  Entry: 8 bytes (entry PC)          │
  ├─────────────────────────────────────┤
  │  Section Table (N * 24 bytes)       │
  │    [0] name, offset, size, flags    │
  │    [1] ...                          │
  ├─────────────────────────────────────┤
  │  Section Data                       │
  │    .text:    指令流                  │
  │    .data:    初始化数据              │
  │    .bss:     零初始化 (无内容)        │
  │    .emram:   48-bit eMRAM 数据       │
  │    .qismeta: QIS 元数据              │
  │    .rela:    重定位表                │
  │    .symtab:  符号表                  │
  │    .strtab:  字符串表                │
  └─────────────────────────────────────┘
```

## 3. Section 布局

| Section   | 类型 | 访问 | 用途 |
|-----------|------|------|------|
| .text     | PROGBITS | RX | 指令流 (32-bit 对齐) |
| .rodata   | PROGBITS | R  | 只读数据 |
| .data     | PROGBITS | RW | 初始化数据 |
| .bss      | NOBITS   | RW | 零初始化 (运行时分配) |
| .emram    | PROGBITS | RW | 48-bit eMRAM 数据 |
| .qismeta  | PROGBITS | R  | QIS 元信息 (指令计数等) |
| .rela.text| RELA     | -  | .text 重定位表 |
| .symtab   | SYMTAB   | -  | 符号表 |
| .strtab   | STRTAB   | -  | 字符串表 |

## 4. 链接脚本 (qiswave.ld)

```ld
SECTIONS
{
  . = 0x00000000;        /* 代码段基址 */

  .text : ALIGN(4) {
    *(.text.startup)     /* 启动代码 */
    *(.text .text.*)     /* 全部 .text* */
    . = ALIGN(4);
  }

  .rodata : ALIGN(4) { *(.rodata .rodata.*) }

  .data : ALIGN(4) { *(.data .data.*) }

  .bss : ALIGN(4) {
    __bss_start = .;
    *(.bss .bss.*)
    . = ALIGN(4);
    __bss_end = .;
  }

  .emram 0x1000000000 : { *(.emram .emram.*) }  /* 48-bit */

  .qismeta : { *(.qismeta .qismeta.*) }

  /DISCARD/ : { *(.comment .note.*) }
}
```

## 5. 重定位类型

| Type | 名称 | 字段 | 修正方式 |
|------|------|------|----------|
| 0 | R_QISWAVE_NONE | - | 无 |
| 1 | R_QISWAVE_32 | word32 | S + A |
| 2 | R_QISWAVE_CALL | word32 | (S + A - P) >> 1 |
| 3 | R_QISWAVE_BRANCH | word16 | (S + A - P) >> 1 |
| 4 | R_QISWAVE_JAL | word32 | (S + A - P) >> 1 |
| 5 | R_QISWAVE_HI20 | word32 | (S + A) >> 12 |
| 6 | R_QISWAVE_LO12_I | word32 | (S + A) & 0xFFF |
| 7 | R_QISWAVE_LO12_S | word32 | (S + A) & 0xFFF |
| 8 | R_QISWAVE_48BIT | word64 | S + A |
| 9 | R_QISWAVE_RELAX | - | linker relaxation hint |

## 6. 符号表 (SymTab)

```c
struct QISWaveSymbol {
  uint32_t st_name;     // 字符串表偏移
  uint8_t  st_info;     // type(4) | bind(4)
  uint8_t  st_other;    // visibility
  uint8_t  st_shndx;    // section index
  uint64_t st_value;    // 符号值 (地址)
  uint64_t st_size;     // 符号大小
};

// 绑定类型
#define STB_LOCAL   0
#define STB_GLOBAL  1
#define STB_WEAK    2

// 类型
#define STT_NOTYPE  0
#define STT_OBJECT  1
#define STT_FUNC    2
#define STT_SECTION 3
```

## 7. 启动运行时 (Runtime Stub)

`crt0.qis2` 提供:
1. **栈初始化** — `sp = __stack_top`
2. **数据段复制** — `.data` 从 LMA → VMA
3. **BSS 清零** — `.bss` 段清零
4. **构造/析构** — 调用 `__init_array_start` ~ `__init_array_end`
5. **调用 main** — `main(argc, argv, envp)`
6. **退出** — `exit(returned)`

## 8. ELF Loader (运行时)

```c
typedef struct {
  uint32_t magic;            // 0x32534951 = "QIS2"
  uint32_t version;
  uint64_t flags;
  uint16_t n_sections;
  uint64_t entry;
  /* section table ... */
} QIS2_Header;

// 加载到 eMRAM 的函数
int qis_load(const void *elf_data, size_t size,
              qis_context_t *ctx);
```

## 9. 文件清单

| 文件 | 行数估计 | 角色 |
|------|----------|------|
| QISWAVE_LINKER_DESIGN.md | 150 | 设计文档 |
| QISWaveELFObjectWriter.h | ~100 | ELF 输出头 |
| QISWaveELFObjectWriter.cpp | ~250 | ELF 输出实现 |
| QISWaveELFObjectReader.h | ~80 | ELF 读取头 |
| QISWaveELFObjectReader.cpp | ~250 | ELF 读取实现 |
| QISWaveLinker.h | ~90 | 链接器头 |
| QISWaveLinker.cpp | ~300 | 链接器实现 |
| qiswave.ld | ~80 | 链接脚本 |
| runtime_stub.c | ~150 | 启动运行时 |
| loader.c | ~200 | ELF 加载器 |
| link_test.s | ~100 | 链接测试 |
| qis_linker_validate.py | ~280 | 验证器 |

## 10. 与 LLVM 集成

```cpp
class QISWaveELFObjectWriter : public MCELFObjectTargetWriter {
public:
  QISWaveELFObjectWriter(uint8_t OSABI, uint16_t EMachine);
  unsigned getRelocType(MCContext &Ctx, const MCRelocation &Rel,
                        const MCValue &Target, FixupKind Kind) const override;
};
```

## 11. 验证指标

| 指标 | 目标 |
|------|------|
| .o 文件可被链接 | 100% |
| 重定位正确性 | 100% |
| 启动 stub 跑通 | 100% |
| eMRAM 加载 | 100% |

---
> Phase 6 = MC 层 + linker 集成 (本设计)
> Phase 7 = 高级链接 (LTO, ThinLTO, --gc-sections)
