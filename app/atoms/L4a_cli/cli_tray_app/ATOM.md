# ATOM: L4a_cli/cli_tray_app

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: nhctl tray
Tool: none
Test File: tests/atoms/test_L4a_cli_tray_app.py
Verified At: 2026-12-03

## 1. Trách Nhiệm Nguyên Tử
Cung cấp ứng dụng System Tray (`TrayAppController`), menu hiển thị rõ phiên bản (`status_title` + dòng `Phiên bản:` + cảnh báo lệch Server ≠ Tray), đầy đủ thao tác cần thiết (Mở Web UI, Khởi động/Dừng/Khởi động lại Server, Tải lại Snapshot, Sao chép URL Proxy, Doctor báo cả phiên bản, Hộp thoại Cấu hình Host/Port/Log Level/Loopback/Auto-start, Mở thư mục `data/`, Mở file log, Mở cửa sổ Log nổi (tiến trình GUI riêng, singleton theo endpoint), Bật/tắt tự khởi động cùng Windows, Thoát), tự cập nhật menu khi đổi version/routing_version, và lệnh CLI `nhctl tray`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `TrayAppController`
  - `run_tray`
  - `register_commands`

## Native launcher contract (0.7.1)
- FlyingLogProcess gets a callable resolving current managed process `ui_url`, including after Settings host/port edits.
- Log menu callback catches NativeLaunchError and notifies a useful fixed message; missing/broken executable must not escape the tray callback. Owned-child quit cleanup remains unchanged.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Lazy-import `pystray` bên trong `run()` để CLI thuần và unit test headless hoạt động sạch.
- `nhctl tray --export-logo-dir <dir>` cho phép xuất bộ logo SVG/PNG/ICO mà không chặn ở vòng lặp khay hệ thống.
- Khi `run_tray()` trả mã khác `0`, `_cmd_tray` ném `CliCommandError(EXIT_CONFLICT, "TRAY_START_FAILED", ...)` để `nhctl tray` thoát khác `0` đồng bộ với `nh-router-tray`.
- Thoát khay hệ thống luôn dừng `ManagedRouterProcess` và nhả `SingleInstanceGuard`; mở Settings dùng `_settings_lock` chống mở trùng cửa sổ.
- `atom.py <= 250` dòng, `<= 140` cột, không dùng `;`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_tray_app.py`
- Passed: `8/8` (`test_L4a_cli_tray_app.py`, `atom.py` `250` lines), 2026-12-03; gồm regression FL-AUD-04 qua controller và process wrapper thật, child còn sống khi đổi endpoint.
- Lịch sử 0.7.1: native/app/tray + architecture `39 passed, 1 deselected` (B10 dirty UI). Kiểm chứng bản vá 0.7.2 và giới hạn tại `docs/BUG-AUDIT-0.7.1.md`.
- Chưa verify: Vòng lặp GUI `pystray.Icon.run()` trên Windows desktop interactive session (đã test `build_menu`, toàn bộ callback `on_*` với fake icon & `nhctl tray --export-logo-dir`).
