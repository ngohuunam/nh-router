# ATOM: L4b_http/http_control_support

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_control_support.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Cung cấp các helper dùng chung cho tầng `L4b_http`: truy cập `app.state` (`get_db_path`, `get_snapshot_store`, `get_sse_hub`, `get_sse_tickets`), chuẩn hóa lỗi `to_http_error`, xác thực `require_control_ctx`, phát SSE `emit_sse_event`, và wrapper `run_ro` / `run_rw`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `get_db_path`, `get_snapshot_store`, `get_sse_hub`, `get_sse_tickets`
- `to_http_error`, `no_store_json`, `require_control_ctx`, `emit_sse_event`, `run_ro`, `run_rw`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 118` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3`.
- Khi `NH_ADMIN_TOKEN` chưa đặt, `require_control_ctx` từ chối (`403`) request mang header proxy/agent.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_control_support.py`
- Passed: `3/3` PASS (`atom.py`: `108` lines)
