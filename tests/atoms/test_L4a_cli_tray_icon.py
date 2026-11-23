"""Unit tests for L4a_cli/cli_tray_icon (logo design and status icon rendering)."""
from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from app.atoms.L4a_cli.cli_tray_icon import (
    LOGO_SVG,
    VALID_TRAY_STATUSES,
    export_logo_assets,
    render_tray_icon,
)


def test_logo_svg_contains_valid_brand_vector_markup() -> None:
    assert "<svg" in LOGO_SVG
    assert 'viewBox="0 0 512 512"' in LOGO_SVG
    assert "<linearGradient" in LOGO_SVG
    assert "#0f172a" in LOGO_SVG
    assert "#38bdf8" in LOGO_SVG


def test_render_tray_icon_supports_all_statuses_and_validates_inputs() -> None:
    rendered_bytes: dict[str, bytes] = {}
    for st in VALID_TRAY_STATUSES:
        img = render_tray_icon(st, size=64)
        assert img.mode == "RGBA"
        assert img.size == (64, 64)
        rendered_bytes[st] = img.tobytes()

    assert len({rendered_bytes["running"], rendered_bytes["starting"], rendered_bytes["stopped"], rendered_bytes["error"]}) == 4

    small = render_tray_icon("running", size=16, show_badge=False)
    assert small.size == (16, 16)

    with pytest.raises(ValueError):
        render_tray_icon("unknown_status", size=64)
    with pytest.raises(ValueError):
        render_tray_icon("running", size=8)
    with pytest.raises(ValueError):
        render_tray_icon("running", size=2048)


def test_export_logo_assets_creates_svg_png_and_multires_ico(tmp_path: Path) -> None:
    out = export_logo_assets(tmp_path)
    assert set(out.keys()) == {"svg", "png", "ico"}

    svg_path = out["svg"]
    png_path = out["png"]
    ico_path = out["ico"]
    assert svg_path.is_file() and "<svg" in svg_path.read_text(encoding="utf-8")

    with Image.open(png_path) as im_png:
        assert im_png.format == "PNG"
        assert im_png.size == (512, 512)

    with Image.open(ico_path) as im_ico:
        assert im_ico.format == "ICO"
        ico_sizes = getattr(im_ico, "ico").sizes()
        assert (16, 16) in ico_sizes
        assert (64, 64) in ico_sizes
        assert (256, 256) in ico_sizes
