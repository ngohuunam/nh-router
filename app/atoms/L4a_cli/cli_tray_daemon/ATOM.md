# ATOM: L4a_cli/cli_tray_daemon

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4a_cli_tray_daemon.py
Verified At: 2026-11-25 07:42

## 1. Trách Nhiệm Nguyên Tử
Quản lý vòng đời tiến trình con `uvicorn app.main:app` chạy nền không cửa sổ console (`CREATE_NO_WINDOW`), nạp/lưu `tray_config.json`, tạo và giữ nguyên khóa Fernet `.secret_key` trên đĩa, probe `/health` & `/api/internal/reload-snapshot`, xoay vòng file log (`logs/nh-router.log`), và chuẩn hóa nhãn trạng thái/phiên bản (`STATUS_TEXT`, cảnh báo lệch phiên bản Server ≠ Tray).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `STATUS_TEXT`, `format_tray_status_title`, `format_tray_version_line`
  - `TrayConfig`, `load_tray_config`, `save_tray_config`
  - `ensure_persistent_secret_key`
  - `ManagedRouterProcess` (`start`, `stop`, `restart`, `probe_health`, `reload_snapshot`, `status_snapshot`, `build_env`, `ui_url`, `proxy_url`, `log_file`)

## 3. Bất Biến & Các Trường Hợp Lỗi
- Kiểm tra hợp lệ `port` trong `1..65535`, `bridge_log_level` thuộc `_LOG_LEVELS`, `host` không rỗng.
- Không bao giờ ghi `NH_ROUTER_SECRET_KEY` ra stdout/stderr hay file log.
- Dùng `httpx.Client(trust_env=False)` khi gọi loopback `/health` và `/api/internal/reload-snapshot`.
- Tự phát hiện server đang chạy sẵn (`running_external`) để không đụng port, và tuyệt đối không dừng process ngoài tầm quản lý.
- `atom.py <= 250` dòng, `<= 140` cột, không dùng `;`; `ui_url` tự động bọc ngoặc vuông cho IPv6 (`[::1]`) và `build_uvicorn_cmd` bỏ `[]` cho `--host`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_tray_daemon.py`
- Passed: `5/5` (`test_L4a_cli_tray_daemon.py`, `atom.py` `245` lines)
- Live Smoke: Khởi chạy `uvicorn app.main:app` qua `ManagedRouterProcess` trên port `19105` -> `/health` `200`, `reload_snapshot()` `True`, `.secret_key` & `logs/nh-router.log` hợp lệ, `stop()` thoát sạch.
