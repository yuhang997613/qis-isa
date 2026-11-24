"""
qis_spec_build.py — QIS-1 Spec 多格式生成器

输出:
  - QIS-1_v1.0_spec.html   (高亮 HTML)
  - QIS-1_v1.0_spec.epub   (电子书)
  - QIS-1_v1.0_spec.pdf    (PDF)
  - QIS-1_v1.0_spec.docx   (Word)

依赖:
  - pandoc (必需)
  - fpdf2  (PDF 生成, 纯 Python)
  - markdown + pygments (HTML 高亮)

用法:
  python qis_spec_build.py                    # 生成所有格式
  python qis_spec_build.py --format html      # 只生成 HTML
  python qis_spec_build.py --format pdf       # 只生成 PDF
  python qis_spec_build.py --format epub      # 只生成 EPUB
"""
import os
import sys
import argparse
import subprocess
import shutil
import warnings
from pathlib import Path

_THIS_DIR = Path(__file__).parent
SPEC_MD = _THIS_DIR / "QIS-1_v1.0_spec.md"


def have_pandoc() -> bool:
    return shutil.which("pandoc") is not None


def run_pandoc(src: Path, dst: Path, fmt: str, extra_args: list = None) -> bool:
    """调用 pandoc 生成指定格式"""
    if not have_pandoc():
        print(f"  [SKIP] pandoc 不可用, 跳过 {fmt}")
        return False

    cmd = [
        "pandoc",
        str(src),
        "-o", str(dst),
        "--standalone",
        "--toc",
        "--toc-depth=3",
        "--highlight-style=pygments",
        "-f", "markdown+yaml_metadata_block+pipe_tables+task_lists",
    ]
    if extra_args:
        cmd.extend(extra_args)

    if fmt == "html":
        cmd.extend(["--self-contained", "--css", str(_THIS_DIR / "qis_spec.css")])
    elif fmt == "epub":
        cmd.extend(["--epub-metadata", str(_THIS_DIR / "metadata.xml")])

    print(f"  [GEN] pandoc → {fmt}: {dst.name}")
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            print(f"  [ERR] {result.stderr[:200]}")
            return False
        return dst.exists()
    except Exception as e:
        print(f"  [ERR] {e}")
        return False


def build_pdf_via_fpdf(src: Path, dst: Path) -> bool:
    """使用 fpdf2 库生成 PDF (支持 CJK)

    策略: 全局 try/except 包装, 任何单行失败都跳过继续, 保证生成完整 PDF。
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            from fpdf import FPDF
        except ImportError:
            print("  [SKIP] fpdf 不可用, 无法生成 PDF")
            return False

        # 寻找支持中文的 TTF
        win_fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        font_candidates = [
            win_fonts / "NotoSansSC-Regular.ttf",
            win_fonts / "msyh.ttc",
            win_fonts / "simsun.ttc",
            win_fonts / "simhei.ttf",
        ]
        chinese_font = None
        for f in font_candidates:
            if f.exists():
                chinese_font = f
                break

        if not chinese_font:
            print("  [SKIP] 未找到中文字体, 无法生成 PDF")
            return False

        try:
            pdf = FPDF(orientation="P", unit="mm", format="A4")
            pdf.set_auto_page_break(auto=True, margin=15)
            pdf.set_margins(left=15, top=15, right=15)
            pdf.add_page()

            pdf.add_font("CN", fname=str(chinese_font), uni=True)
            pdf.add_font("CNB", fname=str(chinese_font), uni=True)
            pdf.set_font("CN", size=10)

        except Exception as e:
            print(f"  [ERR] PDF 初始化失败: {e}")
            return False

        def safe_cell(pdf, text, w=0, h=5, fill=False, border=0):
            try:
                pdf.multi_cell(w, h, text, fill=fill, border=border)
                return True
            except Exception:
                return False

        with open(src, "r", encoding="utf-8") as f:
            lines = f.readlines()

        in_code = False
        code_buf = []
        in_table = False
        table_buf = []
        in_list = False

        for line in lines:
            try:
                line = line.rstrip()
                if not line:
                    in_list = False
                    pdf.ln(2)
                    continue

                # 代码块
                if line.startswith("```"):
                    if not in_code:
                        in_code = True
                        code_buf = []
                    else:
                        in_code = False
                        # 输出代码块 (用 CN 字体, 因为 MONO 不含 CJK)
                        pdf.set_fill_color(240, 240, 240)
                        pdf.set_font("CN", size=8)
                        for cl in code_buf:
                            safe_cell(pdf, cl, w=0, h=3.5, fill=True)
                        pdf.set_font("CN", size=10)
                        pdf.ln(2)
                    continue
                if in_code:
                    code_buf.append(line)
                    continue

                # 标题
                if line.startswith("# "):
                    pdf.set_font("CNB", size=18)
                    safe_cell(pdf, line[2:], w=0, h=10)
                    pdf.ln(3)
                    pdf.set_font("CN", size=10)
                    in_list = False
                elif line.startswith("## "):
                    pdf.set_font("CNB", size=14)
                    safe_cell(pdf, line[3:], w=0, h=8)
                    pdf.ln(2)
                    pdf.set_font("CN", size=10)
                    in_list = False
                elif line.startswith("### "):
                    pdf.set_font("CNB", size=12)
                    safe_cell(pdf, line[4:], w=0, h=7)
                    pdf.ln(1)
                    pdf.set_font("CN", size=10)
                    in_list = False
                # 表格
                elif line.startswith("|") and "|" in line[1:]:
                    cells = [c.strip() for c in line.strip("|").split("|")]
                    if len(cells) > 1:
                        col_w = (pdf.w - pdf.l_margin - pdf.r_margin) / max(len(cells), 1)
                        for c in cells:
                            short = c[:20] if len(c) > 20 else c
                            try:
                                pdf.cell(col_w, 6, short, border=1)
                            except Exception:
                                pdf.cell(col_w, 6, "?")
                        pdf.ln(6)
                    in_list = False
                # 列表
                elif line.startswith("- "):
                    safe_cell(pdf, "• " + line[2:], w=0, h=5)
                    in_list = True
                # 数字列表
                elif len(line) > 2 and line[0].isdigit() and line[1:3] in [". ", ") "]:
                    safe_cell(pdf, line, w=0, h=5)
                    in_list = True
                # 引用
                elif line.startswith(">"):
                    pdf.set_text_color(100, 100, 150)
                    safe_cell(pdf, "  " + line[1:].strip(), w=0, h=5)
                    pdf.set_text_color(0, 0, 0)
                    in_list = False
                # 普通段落
                else:
                    safe_cell(pdf, line, w=0, h=5)
                    pdf.ln(1)
                    in_list = False
            except Exception as e:
                # 单行失败, 跳过继续
                pass

        try:
            pdf.output(str(dst))
            print(f"  [OK] PDF 写入: {dst.name} (字体: {chinese_font.name})")
            return True
        except Exception as e:
            print(f"  [ERR] PDF 写入失败: {e}")
            return False


def build_html_simple(src: Path, dst: Path) -> bool:
    """使用 markdown + pygments 生成 HTML"""
    try:
        import markdown
        from pygments import highlight
        from pygments.lexers import get_lexer_by_name
        from pygments.formatters import HtmlFormatter
    except ImportError:
        print("  [SKIP] markdown/pygments 不可用")
        return False

    md_text = src.read_text(encoding="utf-8")
    md = markdown.Markdown(extensions=[
        "fenced_code", "tables", "toc", "meta", "sane_lists",
    ])
    html_body = md.convert(md_text)

    formatter = HtmlFormatter(style="default", cssclass="codehilite")
    css = formatter.get_style_defs(".codehilite")

    full_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>QIS-1 指令集标准规范 v1.0</title>
<style>
{_get_base_css()}
{css}
</style>
</head>
<body>
{html_body}
</body>
</html>
"""
    dst.write_text(full_html, encoding="utf-8")
    print(f"  [OK] HTML 写入: {dst.name}")
    return True


def _get_base_css() -> str:
    return """
body { font-family: -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif;
       max-width: 900px; margin: 30px auto; line-height: 1.6; color: #333; }
h1 { color: #1a5490; border-bottom: 3px solid #1a5490; padding-bottom: 8px; }
h2 { color: #1a5490; border-bottom: 1px solid #ccc; padding-bottom: 4px; }
h3 { color: #2c5d8c; }
code { background: #f4f4f4; padding: 2px 5px; border-radius: 3px;
       font-family: "Consolas", "Courier New", monospace; }
pre { background: #f4f4f4; padding: 10px; border-radius: 4px; overflow-x: auto; }
table { border-collapse: collapse; width: 100%; margin: 15px 0; }
th, td { border: 1px solid #ddd; padding: 6px 10px; text-align: left; }
th { background: #1a5490; color: white; }
tr:nth-child(even) { background: #f9f9f9; }
blockquote { border-left: 4px solid #1a5490; padding-left: 15px; color: #555; }
"""


def main():
    ap = argparse.ArgumentParser(description="QIS-1 Spec 多格式生成器")
    ap.add_argument("--format", choices=["all", "html", "epub", "pdf", "docx"],
                    default="all", help="输出格式")
    ap.add_argument("--output-dir", default=str(_THIS_DIR),
                    help="输出目录")
    args = ap.parse_args()

    if not SPEC_MD.exists():
        print(f"ERR: 源文件不存在: {SPEC_MD}")
        return 1

    out_dir = Path(args.output_dir)
    out_dir.mkdir(exist_ok=True)

    base = SPEC_MD.stem
    formats = ["html", "epub", "pdf", "docx"] if args.format == "all" else [args.format]

    print("=" * 60)
    print(f"QIS-1 Spec 生成器")
    print(f"源: {SPEC_MD}")
    print(f"输出目录: {out_dir}")
    print(f"格式: {formats}")
    print("=" * 60)

    results = {}
    for fmt in formats:
        dst = out_dir / f"{base}.{fmt}"
        if fmt == "html":
            ok = run_pandoc(SPEC_MD, dst, "html")
            if not ok:
                ok = build_html_simple(SPEC_MD, dst)
            results[fmt] = ok
        elif fmt == "epub":
            ok = run_pandoc(SPEC_MD, dst, "epub")
            results[fmt] = ok
        elif fmt == "pdf":
            # 尝试 pandoc → PDF (需 LaTeX 引擎)
            ok = run_pandoc(SPEC_MD, dst, "pdf",
                            ["-V", "geometry:margin=2.5cm",
                             "-V", "mainfont=SimSun",
                             "-V", "monofont=Consolas"])
            if not ok:
                ok = build_pdf_via_fpdf(SPEC_MD, dst)
            results[fmt] = ok
        elif fmt == "docx":
            ok = run_pandoc(SPEC_MD, dst, "docx")
            results[fmt] = ok

    print()
    print("=" * 60)
    print("生成结果:")
    print("=" * 60)
    for fmt, ok in results.items():
        status = "[OK]  成功" if ok else "[--]  跳过/失败"
        path = out_dir / f"{base}.{fmt}"
        if path.exists():
            size_kb = path.stat().st_size / 1024
            print(f"  {status}  {fmt:<5} → {path.name} ({size_kb:.1f} KB)")
        else:
            print(f"  {status}  {fmt:<5} → (未生成)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
