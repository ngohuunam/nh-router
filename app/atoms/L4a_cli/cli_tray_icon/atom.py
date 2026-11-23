"""[ATOM] L4a_cli/cli_tray_icon — Vector SVG logo and Pillow high-DPI status icon renderer for system tray
Layer: L4a_cli
CLI: none | Tool: none
Tx: none | Inputs: status, size, out_dir -> Outputs: PIL.Image | dict[str, Path]
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

VALID_TRAY_STATUSES: tuple[str, ...] = (
    "running",
    "running_external",
    "starting",
    "stopped",
    "error",
)

LOGO_SVG: str = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" fill="none">
  <defs>
    <linearGradient id="nhBg" x1="40" y1="32" x2="472" y2="480" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#0f172a"/>
      <stop offset="55%" stop-color="#1e3a8a"/>
      <stop offset="100%" stop-color="#2563eb"/>
    </linearGradient>
    <linearGradient id="nhBridge" x1="154" y1="138" x2="358" y2="374" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#38bdf8"/>
      <stop offset="50%" stop-color="#e0f2fe"/>
      <stop offset="100%" stop-color="#34d399"/>
    </linearGradient>
  </defs>
  <rect x="20" y="20" width="472" height="472" rx="112" fill="url(#nhBg)"/>
  <rect x="20" y="20" width="472" height="472" rx="112" stroke="#60a5fa" stroke-opacity="0.55" stroke-width="10"/>
  <path d="M154 138 H358 V374" stroke="#60a5fa" stroke-opacity="0.55" stroke-width="18"
        stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M154 374 V138" stroke="#f8fafc" stroke-width="44" stroke-linecap="round"/>
  <path d="M358 138 V374" stroke="#f8fafc" stroke-width="44" stroke-linecap="round"/>
  <path d="M154 138 L358 374" stroke="url(#nhBridge)" stroke-width="48" stroke-linecap="round"/>
  <circle cx="154" cy="138" r="42" fill="#0f172a"/>
  <circle cx="154" cy="138" r="28" fill="#38bdf8"/>
  <circle cx="358" cy="138" r="36" fill="#0f172a"/>
  <circle cx="358" cy="138" r="22" fill="#93c5fd"/>
  <circle cx="358" cy="374" r="42" fill="#0f172a"/>
  <circle cx="358" cy="374" r="28" fill="#34d399"/>
</svg>
"""

_PALETTES: dict[str, dict[str, Any]] = {
    "running": {
        "c0": (15, 23, 42),
        "c1": (37, 99, 235),
        "rim": (96, 165, 250, 175),
        "out_node": (52, 211, 153, 255),
        "badge": (16, 185, 129, 255),
    },
    "running_external": {
        "c0": (15, 23, 42),
        "c1": (29, 78, 216),
        "rim": (56, 189, 248, 195),
        "out_node": (52, 211, 153, 255),
        "badge": (16, 185, 129, 255),
    },
    "starting": {
        "c0": (15, 23, 42),
        "c1": (37, 99, 235),
        "rim": (251, 191, 36, 190),
        "out_node": (251, 191, 36, 255),
        "badge": (245, 158, 11, 255),
    },
    "stopped": {
        "c0": (15, 23, 42),
        "c1": (71, 85, 105),
        "rim": (148, 163, 184, 165),
        "out_node": (203, 213, 225, 255),
        "badge": (148, 163, 184, 255),
    },
    "error": {
        "c0": (42, 18, 21),
        "c1": (127, 29, 29),
        "rim": (248, 113, 113, 210),
        "out_node": (248, 113, 113, 255),
        "badge": (239, 68, 68, 255),
    },
}


def _lerp_color(c0: tuple[int, int, int], c1: tuple[int, int, int], t: float) -> tuple[int, int, int, int]:
    return (
        int(c0[0] + (c1[0] - c0[0]) * t),
        int(c0[1] + (c1[1] - c0[1]) * t),
        int(c0[2] + (c1[2] - c0[2]) * t),
        255,
    )


def _diagonal_gradient(image_cls: Any, side: int, c0: tuple[int, int, int], c1: tuple[int, int, int]) -> Any:
    grid = 64
    small = image_cls.new("RGBA", (grid, grid))
    denom = float((grid - 1) * 2)
    pixels = [_lerp_color(c0, c1, (x + y) / denom) for y in range(grid) for x in range(grid)]
    small.putdata(pixels)
    return small.resize((side, side), image_cls.Resampling.BICUBIC)


def _draw_round_segment(
    draw: Any,
    p0: tuple[float, float],
    p1: tuple[float, float],
    width: int,
    fill: tuple[int, int, int, int],
) -> None:
    draw.line([p0, p1], fill=fill, width=width)
    rad = width / 2.0
    for px, py in (p0, p1):
        draw.ellipse([px - rad, py - rad, px + rad, py + rad], fill=fill)


def _draw_node(
    draw: Any,
    center: tuple[float, float],
    ring_r: float,
    dot_r: float,
    dot_fill: tuple[int, int, int, int],
) -> None:
    cx, cy = center
    draw.ellipse([cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r], fill=(15, 23, 42, 255))
    draw.ellipse([cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r], fill=dot_fill)


def render_tray_icon(status: str = "running", size: int = 64, *, show_badge: bool = True) -> Any:
    """Render a crisp RGBA NH Router tray/logo icon for the given status and pixel size."""
    if status not in _PALETTES:
        raise ValueError(f"Unsupported tray icon status: {status!r}")
    if isinstance(size, bool) or not isinstance(size, int) or size < 16 or size > 1024:
        raise ValueError(f"Icon size must be an integer in 16..1024, got {size!r}")

    from PIL import Image, ImageDraw

    pal = _PALETTES[status]
    side = max(256, min(1024, size * 4))
    pad = round(side * 0.04)
    radius = round(side * 0.22)

    grad = _diagonal_gradient(Image, side, pal["c0"], pal["c1"])
    rim_w = max(2, round(side * 0.022))
    rim_draw = ImageDraw.Draw(grad, "RGBA")
    rim_off = pad + rim_w // 2 + 1
    rim_draw.rounded_rectangle(
        [rim_off, rim_off, side - rim_off, side - rim_off],
        radius=radius - rim_w // 2 - 1,
        outline=pal["rim"],
        width=rim_w,
    )

    mask = Image.new("L", (side, side), 0)
    ImageDraw.Draw(mask).rounded_rectangle([pad, pad, side - pad, side - pad], radius=radius, fill=255)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas = Image.composite(grad, canvas, mask)

    draw = ImageDraw.Draw(canvas, "RGBA")
    x0, x1 = side * (0.26 if show_badge else 0.30), side * (0.63 if show_badge else 0.70)
    y0, y1 = side * (0.26 if show_badge else 0.27), side * (0.64 if show_badge else 0.73)
    _draw_round_segment(draw, (x0, y0), (x1, y0), max(2, round(side * 0.036)), (96, 165, 250, 155))
    _draw_round_segment(draw, (x1, y0), (x1, y1), max(3, round(side * 0.082)), (248, 250, 252, 255))
    _draw_round_segment(draw, (x0, y1), (x0, y0), max(3, round(side * 0.082)), (248, 250, 252, 255))
    _draw_round_segment(draw, (x0, y0), (x1, y1), max(3, round(side * 0.088)), (56, 189, 248, 255))
    _draw_round_segment(draw, (x0, y0), (x1, y1), max(2, round(side * 0.038)), (224, 242, 254, 255))

    _draw_node(draw, (x0, y0), side * (0.074 if show_badge else 0.082), side * (0.048 if show_badge else 0.055), (56, 189, 248, 255))
    _draw_node(draw, (x1, y0), side * (0.060 if show_badge else 0.068), side * (0.038 if show_badge else 0.043), (147, 197, 253, 255))
    _draw_node(draw, (x1, y1), side * (0.062 if show_badge else 0.082), side * (0.038 if show_badge else 0.055), pal["out_node"])
    if show_badge:
        _draw_node(draw, (side * 0.81, side * 0.81), side * 0.140, side * 0.100, pal["badge"])

    return canvas.resize((size, size), Image.Resampling.LANCZOS)


def export_logo_assets(out_dir: Path) -> dict[str, Path]:
    """Write master SVG, 512x512 PNG logo, and multi-resolution Windows ICO into out_dir."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    svg_path = target / "nh-router-logo.svg"
    png_path = target / "nh-router-logo.png"
    ico_path = target / "nh-router-icon.ico"

    svg_path.write_text(LOGO_SVG, encoding="utf-8")
    master_png = render_tray_icon("running", size=512, show_badge=False)
    master_png.save(png_path, format="PNG")
    ico_master = render_tray_icon("running", size=256, show_badge=False)
    ico_master.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    return {"svg": svg_path, "png": png_path, "ico": ico_path}
