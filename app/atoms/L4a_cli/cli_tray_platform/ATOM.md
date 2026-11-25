# ATOM: L4a_cli/cli_tray_platform

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4a_cli_tray_platform.py
Verified At: 2026-11-25 09:26

## 1. Trách Nhiệm Nguyên Tử
Cung cấp các tích hợp hệ điều hành và giao diện bản địa cho System Tray: bật/tắt tự khởi động Windows (`HKCU\...\Run`), khóa chống mở trùng (`SingleInstanceGuard`), sao chép clipboard, mở thư mục/tệp tin bằng trình mặc định OS, hộp thoại `tkinter` cấu hình Host/Port/Log Level/Loopback/Auto-start gắn biểu tượng `.ico` và hiển thị rõ phiên bản `v{ver}`, và logging lỗi khay `NH_TRAY_CRASH`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `AUTOSTART_RUN_KEY`, `AUTOSTART_VALUE_NAME`
  - `resolve_gui_python`, `build_autostart_command`, `is_autostart_enabled`, `set_autostart`
  - `SingleInstanceGuard`
  - `copy_to_clipboard`, `open_path_in_os`, `open_settings_dialog`, `configure_tray_logging`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `SingleInstanceGuard.acquire()` cấu hình rõ `argtypes`/`restype` (`c_void_p`) cho `CreateMutexW`/`CloseHandle` trên Windows 64-bit, đóng ngay handle nếu gặp `ERROR_ALREADY_EXISTS` (`183`), và dùng `fcntl.flock(..., LOCK_EX | LOCK_NB)` trên POSIX để không bị khóa chết bởi lockfile cũ sau crash.
- `configure_tray_logging()` dùng `_NhTrayExcepthook` với sentinel `_nh_prev_hook` để gỡ hook khay trước đó (tránh chồng hook khi gọi lặp lại) và chỉ gọi `write_system_event_sync` khi `Path(db_path).is_file()` (tránh tạo file DB rỗng `0` bảng khi crash sớm trước lúc khởi tạo DB).
- Cho phép tiêm `reg_backend` trong unit test; trên non-Windows `is_autostart_enabled`/`set_autostart` trả về `False` an toàn.
- `atom.py <= 250` dòng, `<= 140` cột, không dùng `;`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_tray_platform.py`
- Passed: `8/8` (`test_L4a_cli_tray_platform.py`, `atom.py` `241` lines)
- Chưa verify: Tương tác click thực trên hộp thoại `tkinter` `open_settings_dialog` và key Registry Windows thật (đã kiểm qua mock `reg_backend` và cấu trúc `tkinter`).
