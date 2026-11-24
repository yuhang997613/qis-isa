"""qis_spec_build 单元测试"""
import os
import sys
import subprocess
from pathlib import Path

_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "qis_spec"))

from qis_spec_build import (
    have_pandoc,
    run_pandoc,
    build_pdf_via_fpdf,
    build_html_simple,
    SPEC_MD,
)


# ============================================================
# 1. 工具检测
# ============================================================
class TestTools:
    def test_pandoc_available(self):
        """pandoc 必须可用 (HTML/EPUB/DOCX 都依赖)"""
        assert have_pandoc(), "pandoc 不可用, HTML/EPUB/DOCX 生成会失败"

    def test_spec_md_exists(self):
        assert SPEC_MD.exists(), f"源文件不存在: {SPEC_MD}"

    def test_spec_md_size(self):
        """规范应至少 10KB"""
        assert SPEC_MD.stat().st_size > 10_000, "源文件过小, 可能是空模板"


# ============================================================
# 2. Pandoc 生成
# ============================================================
class TestPandoc:
    def test_html_generated(self, tmp_path):
        dst = tmp_path / "test.html"
        ok = run_pandoc(SPEC_MD, dst, "html")
        assert ok
        assert dst.exists()
        assert dst.stat().st_size > 10_000
        content = dst.read_text(encoding="utf-8")
        assert "QIS-1" in content
        assert "Quantum-wavefield" in content or "量子" in content

    def test_epub_generated(self, tmp_path):
        dst = tmp_path / "test.epub"
        ok = run_pandoc(SPEC_MD, dst, "epub")
        if not have_pandoc():
            return
        assert ok
        assert dst.exists()
        # EPUB 是 zip 格式
        with open(dst, "rb") as f:
            magic = f.read(4)
        assert magic[:2] == b"PK", "EPUB 应是 ZIP 格式"

    def test_docx_generated(self, tmp_path):
        dst = tmp_path / "test.docx"
        ok = run_pandoc(SPEC_MD, dst, "docx")
        if not have_pandoc():
            return
        assert ok
        assert dst.exists()
        # DOCX 也是 zip
        with open(dst, "rb") as f:
            magic = f.read(4)
        assert magic[:2] == b"PK"


# ============================================================
# 3. fpdf PDF 生成
# ============================================================
class TestFPDF:
    def test_pdf_built(self, tmp_path):
        dst = tmp_path / "test.pdf"
        ok = build_pdf_via_fpdf(SPEC_MD, dst)
        assert ok, "PDF 生成失败"
        assert dst.exists()
        assert dst.stat().st_size > 5_000
        # 验证 PDF magic
        with open(dst, "rb") as f:
            magic = f.read(5)
        assert magic == b"%PDF-", f"不是有效 PDF: magic={magic}"


# ============================================================
# 4. HTML 备用生成
# ============================================================
class TestHtmlSimple:
    def test_html_simple_built(self, tmp_path):
        dst = tmp_path / "test.html"
        ok = build_html_simple(SPEC_MD, dst)
        if not ok:
            import pytest
            pytest.skip("markdown/pygments 不可用")
        assert dst.exists()
        content = dst.read_text(encoding="utf-8")
        assert "QIS-1" in content
        assert "Quantum-wavefield" in content or "量子" in content


# ============================================================
# 5. 端到端: 跑 CLI
# ============================================================
class TestCLI:
    def test_cli_runs(self, tmp_path):
        """跑完整 CLI 流程, 验证所有格式都生成"""
        result = subprocess.run(
            [sys.executable, str(_ROOT / "qis_spec" / "qis_spec_build.py"),
             "--output-dir", str(tmp_path)],
            capture_output=True, text=True, timeout=120,
        )
        # exit code 0
        assert result.returncode == 0, f"CLI 失败: {result.stderr}"

        # 至少 HTML 和 EPUB 应生成
        assert (tmp_path / "QIS-1_v1.0_spec.html").exists()
        if have_pandoc():
            assert (tmp_path / "QIS-1_v1.0_spec.epub").exists()
            assert (tmp_path / "QIS-1_v1.0_spec.docx").exists()

        # PDF: 由 fpdf 生成 (无 LaTeX 时)
        pdf = tmp_path / "QIS-1_v1.0_spec.pdf"
        if pdf.exists():
            assert pdf.stat().st_size > 5_000

    def test_cli_single_format(self, tmp_path):
        """测试 --format html"""
        result = subprocess.run(
            [sys.executable, str(_ROOT / "qis_spec" / "qis_spec_build.py"),
             "--format", "html",
             "--output-dir", str(tmp_path)],
            capture_output=True, text=True, timeout=60,
        )
        assert result.returncode == 0
        assert (tmp_path / "QIS-1_v1.0_spec.html").exists()
        # PDF/EPUB/DOCX 不应生成
        assert not (tmp_path / "QIS-1_v1.0_spec.pdf").exists()


# ============================================================
# 6. 报告完整性
# ============================================================
class TestReport:
    def test_html_contains_toc(self, tmp_path):
        """HTML 应包含目录 (TOC)"""
        dst = tmp_path / "test.html"
        run_pandoc(SPEC_MD, dst, "html")
        content = dst.read_text(encoding="utf-8")
        assert "TOC" in content or "nav" in content or "目录" in content.lower()

    def test_html_chinese(self, tmp_path):
        """HTML 应包含中文字符"""
        dst = tmp_path / "test.html"
        run_pandoc(SPEC_MD, dst, "html")
        content = dst.read_text(encoding="utf-8")
        # 检查常见中文字符
        for c in ["指令集", "量子", "波场", "标准"]:
            assert c in content, f"HTML 缺少关键字: {c}"

    def test_metadata_xml(self):
        """EPUB metadata 应存在"""
        meta = _ROOT / "qis_spec" / "metadata.xml"
        assert meta.exists()
        content = meta.read_text(encoding="utf-8")
        assert "QIS-1" in content or "Quantum" in content


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
