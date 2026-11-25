# ATOM: L4a_cli/cli_tray_app

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: nhctl tray
Tool: none
Test File: tests/atoms/test_L4a_cli_tray_app.py
Verified At: 2026-11-25 09:26

## 1. Trách Nhiệm Nguyên Tử
Cung cấp ứng dụng System Tray (`TrayAppController`), menu hiển thị rõ phiên bản (`status_title` + dòng `Phiên bản:` + cảnh báo lệch Server ≠ Tray), đầy đủ thao tác cần thiết (Mở Web UI, Khởi động/Dừng/Khởi động lại Server, Tải lại Snapshot, Sao chép URL Proxy, Doctor báo cả phiên bản, Hộp thoại Cấu hình Host/Port/Log Level/Loopback/Auto-start, Mở thư mục `data/`, Mở file log, Bật/tắt tự khởi động cùng Windows, Thoát), tự cập nhật menu khi đổi version/routing_version, và lệnh CLI `nhctl tray`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `TrayAppController`
  - `run_tray`
  - `register_commands`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Lazy-import `pystray` bên trong `run()` để CLI thuần và unit test headless hoạt động sạch.
- `nhctl tray --export-logo-dir <dir>` cho phép xuất bộ logo SVG/PNG/ICO mà không chặn ở vòng lặp khay hệ thống.
- Khi `run_tray()` trả mã khác `0`, `_cmd_tray` ném `CliCommandError(EXIT_CONFLICT, "TRAY_START_FAILED", ...)` để `nhctl tray` thoát khác `0` đồng bộ với `nh-router-tray`.
- Thoát khay hệ thống luôn dừng `ManagedRouterProcess` và nhả `SingleInstanceGuard`; mở Settings dùng `_settings_lock` chống mở trùng cửa sổ.
- `atom.py <= 250` dòng, `<= 140` cột, không dùng `;`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_tray_app.py`
- Passed: `5/5` (`test_L4a_cli_tray_app.py`, `atom.py` `248` lines)
- Chưa verify: Vòng lặp GUI `pystray.Icon.run()` trên Windows desktop interactive session (đã test `build_menu`, toàn bộ callback `on_*` với fake icon & `nhctl tray --export-logo-dir`).
