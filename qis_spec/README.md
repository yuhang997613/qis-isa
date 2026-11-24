# qis_spec — QIS-1 标准规范文档

> 18 指令 / 48-bit 寻址 / 5 阶段编译 / 8 CraneVariant (v1.0 历史口径)

**v1.0** — 2026-06-21 — 提交标准化版本 (历史发布)

---

> ⚠️ **版本状态 (2026-09-06)**: 本目录为 QIS-1 **v1.0 历史出版文档** (18 条 / 变长编码 4-1032bit 愿景)。现行 SSOT = **QIS-1 v3.3: 45 条指令 / 12 功能族, 定长 4B 编码 + 2-word 宽立即数** — 指令编码见 qis_rtl/qis_pkg.vh (RTL SSOT), 现行规格见 docs/QIS_ISA_SPEC.md, 计数口径见 docs/ISA_CONSISTENCY_CHECKLIST.md。pdf/epub/docx/html 产物为 v1.0 快照, 不再代表现行 ISA。

## 概览

`qis_spec/` 包含 QIS-1 指令集标准规范的**全套源文件与生成产物**:

| 文件 | 大小 | 描述 |
|---|---|---|
| `QIS-1_v1.0_spec.md` | 源 | Markdown 源文件 |
| `QIS-1_v1.0_spec.html` | 37.7 KB | 高亮 HTML |
| `QIS-1_v1.0_spec.epub` | 28.7 KB | 电子书 (Kindle/iBooks) |
| `QIS-1_v1.0_spec.pdf` | 261.2 KB | 打印友好 PDF (msyh.ttc 中文字体) |
| `QIS-1_v1.0_spec.docx` | 20.4 KB | Word 格式 |
| `qis_spec.css` | 样式 | HTML 自定义 CSS |
| `metadata.xml` | 元数据 | EPUB 标题/作者/语言 |
| `qis_spec_build.py` | 工具 | 多格式生成器 |

---

## 快速生成

```bash
# 一键生成所有格式
python qis_spec/qis_spec_build.py

# 单格式
python qis_spec/qis_spec_build.py --format pdf
python qis_spec/qis_spec_build.py --format epub
python qis_spec/qis_spec_build.py --format html

# 自定义输出目录
python qis_spec/qis_spec_build.py --output-dir ./dist
```

---

## 工具链依赖

| 工具 | 必需 | 用途 |
|---|---|---|
| `pandoc` ≥ 2.12 | ✅ | HTML/EPUB/DOCX 生成 |
| `fpdf2` ≥ 2.5 | ⚠️ 备用 | PDF 生成 (无 LaTeX 时) |
| `pdfLaTeX/XeLaTeX` | ⚠️ 可选 | 高质量 PDF |
| 中文字体 (msyh.ttc) | ⚠️ PDF | CJK 显示 (Windows 自带) |

### 安装

```bash
# pandoc
# Windows: choco install pandoc
# Linux:   apt install pandoc
# macOS:   brew install pandoc

# fpdf2
pip install fpdf2
```

---

## PDF 字体回退策略

| 优先级 | 字体 | 平台 |
|---|---|---|
| 1 | NotoSansSC-Regular.ttf | Linux/跨平台 |
| 2 | msyh.ttc (微软雅黑) | Windows |
| 3 | simsun.ttc (宋体) | Windows |
| 4 | simhei.ttf (黑体) | Windows |

如全部不可用, 则跳过 PDF 生成, 其他格式仍可生成。

---

## 内容大纲

```
摘要 (Abstract)
1. 引言 (背景/目标/范围)
2. 指令集总览 (4+1 族, 18 指令)
3. QOP — 量子操作 (4 指令)
4. WOP — 波场操作 (4 指令)
5. MOP — 专家/矩阵操作 (4 指令)
6. TOP — 隧穿操作 (3 指令)
7. SYS — 系统操作 (3 指令)
8. 寄存器约定
9. 内存模型
10. 编程模型: QSL
11. 验证与一致性测试
12. 与其他标准的关系
13. 安全性
14. 性能特征
15. 知识产权
16. 后续工作
附录 A: 指令编码详情
附录 B: 错误码
附录 C: 参考资源
版本历史
```

---

## 运行测试

```bash
python -m pytest tests_qis_spec/ -v
```

测试覆盖:
- 工具检测 (pandoc/源文件)
- Pandoc 生成 (HTML/EPUB/DOCX)
- fpdf PDF 生成
- HTML 备用生成
- CLI 端到端
- 报告完整性 (TOC/中文字符/元数据)
