# ATOM: L4a_cli/cli_tray_app

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: nhctl tray
Tool: none
Test File: tests/atoms/test_L4a_cli_tray_app.py
Verified At: 2026-12-13

## 1. Trách Nhiệm Nguyên Tử
Cung cấp ứng dụng System Tray (`TrayAppController`), menu hiển thị rõ phiên bản (`status_title` + dòng `Phiên bản:` + cảnh báo lệch Server ≠ Tray), đầy đủ thao tác cần thiết (Mở Web UI, Khởi động/Dừng/Khởi động lại Server, Tải lại Snapshot, Sao chép URL Proxy, Doctor báo cả phiên bản, Hộp thoại Cấu hình Host/Port/Log Level/Loopback/Auto-start, Mở thư mục `data/`, Mở file log, Mở NH Logs, Bật/tắt tự khởi động cùng Windows, Thoát), tự cập nhật menu khi đổi version/routing_version, và lệnh CLI `nhctl tray`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `TrayAppController`
  - `run_tray`
  - `register_commands`

## Mở NH Logs (0.7.16)
- Menu mở trực tiếp `%APPDATA%\nh-logs\nh-logs.exe` bằng Windows, không truyền tham số. NH Logs tự quản lý cấu hình và vòng đời.
- Thiếu file hoặc lỗi mở thì thông báo qua Tray. CLI `nhctl flying-logs` giữ nguyên.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Lazy-import `pystray` bên trong `run()` để CLI thuần và unit test headless hoạt động sạch.
- `nhctl tray --export-logo-dir <dir>` cho phép xuất bộ logo SVG/PNG/ICO mà không chặn ở vòng lặp khay hệ thống.
- Khi `run_tray()` trả mã khác `0`, `_cmd_tray` ném `CliCommandError(EXIT_CONFLICT, "TRAY_START_FAILED", ...)` để `nhctl tray` thoát khác `0` đồng bộ với `nh-router-tray`.
- Thoát khay hệ thống luôn dừng `ManagedRouterProcess` và nhả `SingleInstanceGuard`; mở Settings dùng `_settings_lock` chống mở trùng cửa sổ.
- `atom.py <= 250` dòng, `<= 140` cột, không dùng `;`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_tray_app.py`
- Passed: `9/9` ngày 2026-12-13, gồm mở đúng đường dẫn, thiếu APPDATA, thiếu tệp và lỗi quyền truy cập. Đã đối chiếu tham số `os.startfile` giả lập với đường dẫn thực trên máy.
- Lịch sử 0.7.1: native/app/tray + architecture `39 passed, 1 deselected` (B10 dirty UI). Kiểm chứng bản vá 0.7.2 và giới hạn tại `docs/BUG-AUDIT-0.7.1.md`.
- Chưa verify: Vòng lặp GUI `pystray.Icon.run()` trên Windows desktop interactive session (đã test `build_menu`, toàn bộ callback `on_*` với fake icon & `nhctl tray --export-logo-dir`).
