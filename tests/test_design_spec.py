"""Kiểm thử baseline cho bộ tài liệu đặc tả và design tokens của NH Router."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_core_docs_exist_and_non_empty() -> None:
    """Bộ 3 tài liệu cốt lõi và tài liệu thiết kế nền tảng đều tồn tại."""
    required = [
        ROOT / "README.md",
        ROOT / "SPEC.md",
        ROOT / "CHANGELOG.md",
        ROOT / "docs" / "DESIGN.md",
        ROOT / "docs" / "BACKEND-AUDIT-2026-11-20.md",
        ROOT / "docs" / "UI-AUDIT-2026-11-20.md",
        ROOT / "docs" / "design" / "UI-SPEC.md",
        ROOT / "docs" / "design" / "COMPONENTS.md",
        ROOT / "docs" / "design" / "tokens.css",
        ROOT / "skills" / "routing-studio-agent" / "SKILL.md",
    ]
    for path in required:
        assert path.is_file(), f"Thiếu tài liệu bắt buộc: {path}"
        assert path.read_text(encoding="utf-8").strip(), f"File rỗng: {path}"


def test_mockup_index_and_current_svgs_exist() -> None:
    """Thư mục mockups có mục lục INDEX.md và đầy đủ 59 bản SVG chuẩn (-current)."""
    mockups_dir = ROOT / "docs" / "design" / "mockups"
    index_file = mockups_dir / "INDEX.md"
    assert index_file.is_file()
    current_svgs = list(mockups_dir.rglob("*-current.svg"))
    assert len(current_svgs) == 59


def test_ui_audit_report_documents_all_items() -> None:
    """Báo cáo audit UI ghi đủ 10 mã hạng mục C1-C4 và M1-M6."""
    audit_text = (ROOT / "docs" / "UI-AUDIT-2026-11-20.md").read_text(encoding="utf-8")
    for code in ("C1", "C2", "C3", "C4", "M1", "M2", "M3", "M4", "M5", "M6"):
        assert f"**{code}**" in audit_text, f"Thiếu hạng mục {code} trong UI-AUDIT-2026-11-20.md"


def test_tokens_css_has_base_semantic_tokens() -> None:
    """tokens.css định nghĩa các biến màu nền tảng của UI-SPEC."""
    css = (ROOT / "docs" / "design" / "tokens.css").read_text(encoding="utf-8")
    for token in (
        "--bg:",
        "--surface:",
        "--surface-muted:",
        "--border:",
        "--text:",
        "--muted:",
        "--faint:",
        "--accent:",
        "--success:",
        "--error:",
        "--warning:",
        "--cache:",
        "--scrollbar-thumb:",
    ):
        assert token in css, f"Thiếu token {token} trong tokens.css"
