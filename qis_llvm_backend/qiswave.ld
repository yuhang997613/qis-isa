/* qiswave.ld - QISWave 链接脚本
 * =====================================
 *
 * 控制 .text/.data/.bss/.emram/.qismeta 的内存布局
 *
 * Author: WeaveSummer / MiniMax
 * Date:   2026-06-22
 */

/* ── 内存区域定义 ── */
MEMORY
{
  /* 主代码/数据 SRAM: 4MB */
  RAM (rwx) : ORIGIN = 0x00000000, LENGTH = 4M

  /* 48-bit eMRAM: 1TB (地址空间 0x1000000000) */
  EMRAM (rw) : ORIGIN = 0x1000000000, LENGTH = 1T

  /* 启动 ROM */
  BOOTROM (rx) : ORIGIN = 0xFFF00000, LENGTH = 1M

  /* 栈: 紧跟在 BSS 之后, 512KB */
  STACK (rw) : ORIGIN = 0x00400000, LENGTH = 512K
}

/* ── 入口点 ── */
ENTRY(_start)

/* ── 最高栈地址 (提供给 runtime) ── */
__stack_top = ORIGIN(STACK) + LENGTH(STACK);

/* ── 段定义 ── */
SECTIONS
{
  /* .text 段: 代码 */
  .text : ALIGN(4)
  {
    KEEP(*(.text.startup))    /* 启动代码优先 */
    KEEP(*crt0.o(.text))      /* C runtime startup */
    *(.text .text.*)
    *(.plt)
    . = ALIGN(4);
  } > RAM

  /* .rodata 段: 只读数据 */
  .rodata : ALIGN(4)
  {
    *(.rodata .rodata.*)
    *(.rodata1)
    . = ALIGN(4);
  } > RAM

  /* .data 段: 已初始化数据 (需要从 LMA 复制到 VMA) */
  .data : ALIGN(4)
  {
    __data_start = .;
    *(.data .data.*)
    *(.data1)
    . = ALIGN(4);
    __data_end = .;
  } > RAM AT > BOOTROM  /* LMA 在 bootrom, VMA 在 RAM */

  /* .sdata 段: 小数据优化 (可选) */
  .sdata : ALIGN(4)
  {
    __sdata_start = .;
    *(.sdata .sdata.*)
    . = ALIGN(4);
    __sdata_end = .;
  } > RAM

  /* .bss 段: 零初始化 (运行时清零) */
  .bss (NOLOAD) : ALIGN(4)
  {
    __bss_start = .;
    *(.bss .bss.*)
    *(.sbss .sbss.*)
    *(COMMON)
    . = ALIGN(4);
    __bss_end = .;
  } > RAM

  /* .emram 段: 48-bit eMRAM 数据 (大模型/常量) */
  .emram : ALIGN(16)
  {
    __emram_start = .;
    KEEP(*(.emram .emram.*))
    __emram_end = .;
  } > EMRAM

  /* .qismeta 段: QIS 元信息 (指令计数、PCU 配置等) */
  .qismeta : ALIGN(4)
  {
    KEEP(*(.qismeta .qismeta.*))
  } > RAM

  /* .init_array / .fini_array: C++ 构造/析构 */
  .init_array : ALIGN(4)
  {
    KEEP(*(.init_array .init_array.*))
    PROVIDE_HIDDEN(__init_array_start = .);
    PROVIDE_HIDDEN(__init_array_end = .);
  } > RAM

  .fini_array : ALIGN(4)
  {
    KEEP(*(.fini_array .fini_array.*))
    PROVIDE_HIDDEN(__fini_array_start = .);
    PROVIDE_HIDDEN(__fini_array_end = .);
  } > RAM

  /* .qis 段: QIS 自定义数据 */
  .qis : ALIGN(4)
  {
    *(.qis .qis.*)
    *(.qis_features)
  } > RAM

  /* 调试段 */
  .stab 0 (NOLOAD) : { *(.stab) }
  .stabstr 0 (NOLOAD) : { *(.stabstr) }
  .stab.excl 0 (NOLOAD) : { *(.stab.excl) }
  .stab.exclstr 0 (NOLOAD) : { *(.stab.exclstr) }
  .stab.index 0 (NOLOAD) : { *(.stab.index) }
  .stab.indexstr 0 (NOLOAD) : { *(.stab.indexstr) }
  .comment 0 (NOLOAD) : { *(.comment) }

  /* 抛弃不需要的段 */
  /DISCARD/ :
  {
    *(.note .note.*)
    *(.eh_frame .eh_frame.*)
    *(.ARM.exidx .ARM.exidx.*)
  }
}

/* ── 符号导出 ── */
PROVIDE(__global_pointer$ = .);

/* _edata / _end 用于 sbrk */
PROVIDE(_edata = __data_end);
PROVIDE(_end = __bss_end);
