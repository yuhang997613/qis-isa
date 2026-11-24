// runtime_stub.c — QISWave 启动运行时 (C runtime startup)
// ===========================================================
//
// 职责:
//   1. 初始化栈指针 (sp)
//   2. 复制 .data 段 (LMA → VMA)
//   3. 清零 .bss 段
//   4. 调用 __init_array 中的构造函数
//   5. 调用 main(argc, argv, envp)
//   6. 调用 exit(returned_value)
//
// 编译目标: qiswave-unknown-unknown-elf
// 入口符号: _start
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22

// ── 链接器提供的符号 ──
extern unsigned long __data_start;     // .data VMA
extern unsigned long __data_end;       // .data VMA 结束
extern unsigned long _data_lma_start;  // .data LMA 起始
extern unsigned long __bss_start;      // .bss 起始
extern unsigned long __bss_end;        // .bss 结束
extern unsigned long __stack_top;      // 栈顶
extern unsigned long __emram_start;    // eMRAM 起始
extern unsigned long __emram_end;

// ── 构造/析构数组 ──
typedef void (*init_fn_t)(void);
extern init_fn_t __init_array_start[];
extern init_fn_t __init_array_end[];
extern init_fn_t __fini_array_start[];
extern init_fn_t __fini_array_end[];

// ── 弱引用 main ──
extern int main(int argc, char **argv, char **envp) __attribute__((weak));

// ── 退出函数 ──
extern void exit(int status) __attribute__((noreturn));

// ═══════════════════════════════════════════════════════════
// 内存初始化
// ═══════════════════════════════════════════════════════════

static void copy_data(void) {
  const unsigned long *src = &_data_lma_start;
  unsigned long *dst = &__data_start;
  while (dst < &__data_end) {
    *dst++ = *src++;
  }
}

static void clear_bss(void) {
  unsigned long *p = &__bss_start;
  while (p < &__bss_end) {
    *p++ = 0;
  }
}

// ═══════════════════════════════════════════════════════════
// 构造/析构
// ═══════════════════════════════════════════════════════════

static void call_init_array(void) {
  for (init_fn_t *fn = __init_array_start; fn < __init_array_end; ++fn) {
    if (*fn) (*fn)();
  }
}

static void call_fini_array(void) {
  // 反向调用
  init_fn_t *fn = __fini_array_end;
  while (fn > __fini_array_start) {
    --fn;
    if (*fn) (*fn)();
  }
}

// ═══════════════════════════════════════════════════════════
// _start — 入口点
// ═══════════════════════════════════════════════════════════
//
// 入口时:
//   - sp 已被内核/加载器设置为 __stack_top
//   - 所有寄存器未定义
//   - 栈内容: [argc, argv[0], argv[1], ..., argv[argc-1], NULL, envp[0], ...]
//
// _start 职责:
//   1. 设置 GP (全局指针, 用于寻址 .sdata/.sbss)
//   2. 清零 BSS
//   3. 复制 .data
//   4. 调用 init_array
//   5. 调用 main
//   6. 调用 exit

void _start(void) {
  // 设置 GP
  register unsigned long gp __asm__("r3");
  gp = (unsigned long)&__global_pointer$;

  // 内存初始化
  clear_bss();
  copy_data();

  // 调用构造函数
  call_init_array();

  // 读取 argc/argv/envp 从栈
  register int argc __asm__("r10");
  register char **argv __asm__("r11");
  register char **envp __asm__("r12");

  // 如果 main 未定义, 默认返回 0
  int ret = 0;
  if (main) {
    ret = main(argc, argv, envp);
  }

  // 调用 exit
  exit(ret);
}

// ═══════════════════════════════════════════════════════════
// 默认 exit 实现
// ═══════════════════════════════════════════════════════════

void exit(int status) {
  // 调用析构函数
  call_fini_array();

  // 无限循环 (QISWave 没有真正的进程退出概念)
  // 可以通过系统调用关闭
  __asm__ volatile("hlt");
  __builtin_unreachable();
}

// ═══════════════════════════════════════════════════════════
// 栈溢出检测 (可选)
// ═══════════════════════════════════════════════════════════

void __stack_chk_fail(void) {
  // 栈溢出
  __asm__ volatile("hlt");
  __builtin_unreachable();
}

// ═══════════════════════════════════════════════════════════
// eMRAM 初始化辅助
// ═══════════════════════════════════════════════════════════

// 把 eMRAM 段内容预取到 L2
void qis_emram_prefetch(void) {
  const unsigned long *src = &__emram_start;
  const unsigned long *end = &__emram_end;
  while (src < end) {
    // 触发读
    volatile unsigned long v = *src++;
    (void)v;
  }
}

// 获取 eMRAM 基址
unsigned long qis_get_emram_base(void) {
  return (unsigned long)&__emram_start;
}

// 获取 eMRAM 容量
unsigned long qis_get_emram_size(void) {
  return (unsigned long)&__emram_end - (unsigned long)&__emram_start;
}
