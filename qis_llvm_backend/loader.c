// loader.c — QISWave ELF/QIS2 加载器
// =====================================
//
// 运行时把可执行文件加载到内存 (eMRAM/RAM)
//
// 职责:
//   1. 解析 QIS2 / ELF 头
//   2. 验证 magic 和 version
//   3. 把 .text 复制到 RAM
//   4. 把 .data 复制到 RAM
//   5. 清零 .bss
//   6. 把 .emram 复制到 eMRAM
//   7. 跳转入口点
//
// Author: WeaveSummer / MiniMax
// Date:   2026-06-22

#include <stddef.h>
#include <stdint.h>
#include <string.h>

// ═══════════════════════════════════════════════════════════
// 头格式定义
// ═══════════════════════════════════════════════════════════

#define QIS2_MAGIC   0x32534951  // "QIS2" little-endian
#define QIS2_VERSION 0x00010000  // v1.0

// ELF 64-bit 头 (简化)
typedef struct {
  uint8_t  e_ident[16];
  uint16_t e_type;
  uint16_t e_machine;
  uint32_t e_version;
  uint64_t e_entry;
  uint64_t e_phoff;
  uint64_t e_shoff;
  uint32_t e_flags;
  uint16_t e_ehsize;
  uint16_t e_phentsize;
  uint16_t e_phnum;
  uint16_t e_shentsize;
  uint16_t e_shnum;
  uint16_t e_shstrndx;
} Elf64_Ehdr;

typedef struct {
  uint32_t sh_name;
  uint32_t sh_type;
  uint64_t sh_flags;
  uint64_t sh_addr;
  uint64_t sh_offset;
  uint64_t sh_size;
  uint32_t sh_link;
  uint32_t sh_info;
  uint64_t sh_addralign;
  uint64_t sh_entsize;
} Elf64_Shdr;

// ELF 标识
#define ELFMAG0 0x7F
#define ELFMAG1 'E'
#define ELFMAG2 'L'
#define ELFMAG3 'F'

// Section 类型
#define SHT_NULL     0
#define SHT_PROGBITS 1
#define SHT_SYMTAB   2
#define SHT_STRTAB   3
#define SHT_RELA     4
#define SHT_NOBITS   8
#define SHT_QIS_META 0x7FF0  // QIS 私有

// ═══════════════════════════════════════════════════════════
// QIS2 简化头
// ═══════════════════════════════════════════════════════════

typedef struct {
  uint32_t magic;            // 0x32534951 = "QIS2"
  uint32_t version;          // 0x00010000 = v1.0
  uint64_t flags;            // 标志位
  uint16_t n_sections;       // section 数
  uint16_t reserved;
  uint64_t entry;            // 入口点
  uint64_t stack_top;        // 栈顶
  uint64_t emram_base;       // eMRAM 基址
} QIS2_Header;

typedef struct {
  char     name[16];         // section 名 (e.g. ".text")
  uint32_t type;             // SHT_*
  uint64_t vma;              // 虚拟地址
  uint64_t lma;              // 加载地址
  uint64_t size;             // 大小
  uint64_t offset;           // 文件偏移
  uint32_t flags;            // 标志
  uint32_t reserved;
} QIS2_Section;

// ═══════════════════════════════════════════════════════════
// 加载结果
// ═══════════════════════════════════════════════════════════

typedef struct {
  uint64_t entry;            // 入口点
  uint64_t stack_top;        // 栈顶
  uint64_t emram_base;       // eMRAM 基址
  uint64_t text_size;        // .text 大小
  uint64_t data_size;        // .data 大小
  uint64_t bss_size;         // .bss 大小
  uint64_t emram_size;       // .emram 大小
  int      n_sections;       // section 数
  int      success;          // 加载是否成功
} qis_load_info_t;

// ═══════════════════════════════════════════════════════════
// 内存写入辅助
// ═══════════════════════════════════════════════════════════

static void *memcpy_to(void *dst, const void *src, size_t n) {
  unsigned char *d = (unsigned char *)dst;
  const unsigned char *s = (const unsigned char *)src;
  while (n--) *d++ = *s++;
  return dst;
}

static void *memset_to(void *dst, int c, size_t n) {
  unsigned char *d = (unsigned char *)dst;
  while (n--) *d++ = (unsigned char)c;
  return dst;
}

// ═══════════════════════════════════════════════════════════
// QIS2 加载
// ═══════════════════════════════════════════════════════════

int qis_load_qis2(const void *data, size_t size, qis_load_info_t *info) {
  if (size < sizeof(QIS2_Header)) return -1;

  const QIS2_Header *hdr = (const QIS2_Header *)data;
  if (hdr->magic != QIS2_MAGIC) return -2;  // magic 不匹配
  if (hdr->version != QIS2_VERSION) return -3;

  info->entry      = hdr->entry;
  info->stack_top  = hdr->stack_top;
  info->emram_base = hdr->emram_base;
  info->n_sections = hdr->n_sections;
  info->text_size  = 0;
  info->data_size  = 0;
  info->bss_size   = 0;
  info->emram_size = 0;

  // 解析 section 表
  size_t off = sizeof(QIS2_Header);
  for (int i = 0; i < hdr->n_sections; ++i) {
    if (off + sizeof(QIS2_Section) > size) return -4;
    const QIS2_Section *sec = (const QIS2_Section *)((const uint8_t *)data + off);
    off += sizeof(QIS2_Section);

    if (off + sec->size > size) return -5;

    const void *src = (const uint8_t *)data + sec->offset;
    void *dst = (void *)(uintptr_t)sec->lma;

    if (sec->type == SHT_PROGBITS) {
      memcpy_to(dst, src, sec->size);
      if (strcmp(sec->name, ".text") == 0) {
        info->text_size = sec->size;
      } else if (strcmp(sec->name, ".data") == 0) {
        info->data_size = sec->size;
      } else if (strcmp(sec->name, ".emram") == 0) {
        info->emram_size = sec->size;
      }
    } else if (sec->type == SHT_NOBITS) {
      memset_to(dst, 0, sec->size);
      if (strcmp(sec->name, ".bss") == 0) {
        info->bss_size = sec->size;
      }
    }

    off += sec->size;
  }

  info->success = 1;
  return 0;
}

// ═══════════════════════════════════════════════════════════
// ELF 加载 (简化: 只处理程序头)
// ═══════════════════════════════════════════════════════════

int qis_load_elf(const void *data, size_t size, qis_load_info_t *info) {
  if (size < sizeof(Elf64_Ehdr)) return -1;

  const Elf64_Ehdr *hdr = (const Elf64_Ehdr *)data;
  if (hdr->e_ident[0] != ELFMAG0 ||
      hdr->e_ident[1] != ELFMAG1 ||
      hdr->e_ident[2] != ELFMAG2 ||
      hdr->e_ident[3] != ELFMAG3) {
    return -2;  // 不是 ELF
  }

  info->entry = hdr->e_entry;
  info->n_sections = hdr->e_shnum;
  info->text_size = 0;
  info->data_size = 0;
  info->bss_size  = 0;
  info->emram_size = 0;

  // 解析 section 表
  if (hdr->e_shoff + hdr->e_shnum * sizeof(Elf64_Shdr) > size) {
    return -3;
  }

  const Elf64_Shdr *shdrs = (const Elf64_Shdr *)((const uint8_t *)data + hdr->e_shoff);
  for (int i = 0; i < hdr->e_shnum; ++i) {
    const Elf64_Shdr *sh = &shdrs[i];
    if (sh->sh_type == SHT_NOBITS) {
      // BSS: 清零
      memset_to((void *)(uintptr_t)sh->sh_addr, 0, sh->sh_size);
      info->bss_size += sh->sh_size;
    } else if (sh->sh_type == SHT_PROGBITS && sh->sh_size > 0) {
      if (sh->sh_offset + sh->sh_size > size) return -4;
      memcpy_to((void *)(uintptr_t)sh->sh_addr,
                (const uint8_t *)data + sh->sh_offset,
                sh->sh_size);
    }
  }

  info->success = 1;
  return 0;
}

// ═══════════════════════════════════════════════════════════
// 自动检测 (QIS2 优先)
// ═══════════════════════════════════════════════════════════

int qis_load(const void *data, size_t size, qis_load_info_t *info) {
  if (size < 8) return -1;

  // 检查 magic
  uint32_t magic;
  memcpy_to(&magic, data, 4);
  if (magic == QIS2_MAGIC) {
    return qis_load_qis2(data, size, info);
  }

  // 检查 ELF magic
  const uint8_t *ident = (const uint8_t *)data;
  if (ident[0] == ELFMAG0 && ident[1] == ELFMAG1 &&
      ident[2] == ELFMAG2 && ident[3] == ELFMAG3) {
    return qis_load_elf(data, size, info);
  }

  return -1;
}

// ═══════════════════════════════════════════════════════════
// 启动入口 (由 _start 调用)
// ═══════════════════════════════════════════════════════════

typedef int (*main_fn_t)(int, char **, char **);
extern main_fn_t main;

void qis_run(const void *elf_data, size_t size) {
  qis_load_info_t info;
  info.success = 0;

  if (qis_load(elf_data, size, &info) != 0) {
    return;
  }

  // 跳转到入口
  typedef void (*entry_fn_t)(void);
  entry_fn_t entry = (entry_fn_t)(uintptr_t)info.entry;
  if (entry) {
    entry();
  }
}
