# ATOM: L4a_cli/cli_tray_icon

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4a_cli_tray_icon.py
Verified At: 2026-11-24 00:17

## 1. Trách Nhiệm Nguyên Tử
Thiết kế và render logo chính thức của NH Router (`512×512` vector SVG + high-DPI PNG + multi-resolution Windows `.ico`) và biểu tượng khay hệ thống (system tray) sắc nét theo trạng thái (`running`, `running_external`, `starting`, `stopped`, `error`) bằng Pillow (`4×` supersampling + LANCZOS).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `LOGO_SVG`: chuỗi SVG chuẩn `viewBox="0 0 512 512"` với bo tròn squircle, đường bridge chữ `N`, nhánh failover phụ và 3 nút định tuyến.
  - `VALID_TRAY_STATUSES`: `("running", "running_external", "starting", "stopped", "error")`.
  - `render_tray_icon(status="running", size=64, *, show_badge=True) -> PIL.Image.Image` (RGBA, kích thước `(size, size)`).
  - `export_logo_assets(out_dir: Path) -> dict[str, Path]` xuất `nh-router-logo.svg`, `nh-router-logo.png` (`512×512`), và `nh-router-icon.ico` đa phân giải `(16, 24, 32, 48, 64, 128, 256)`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Kiểm tra `status in VALID_TRAY_STATUSES` và `16 <= size <= 1024`; sai tham số ném `ValueError`.
- Lazy-import `PIL` bên trong hàm render để không ép CLI thuần (`nhctl map/doctor/serve`) phải nạp thư viện đồ họa khi không cần.
- `atom.py <= 250` dòng, `<= 140` cột, không dùng `;`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_tray_icon.py`
- Passed: `3/3` (`test_L4a_cli_tray_icon.py`, `atom.py` `195` lines)
- Visual Check: Đã kiểm tra trực quan `assets/logo/nh-router-logo.png` (`512x512`) và contact sheet 4 trạng thái `running/starting/stopped/error`.
