# ATOM: L4b_http/http_catalog_probe

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_catalog_probe.py
Verified At: 2026-11-25 07:42

## 1. Trách Nhiệm Nguyên Tử
Cung cấp endpoint `POST /api/providers/{provider_id}/probe` cùng `parse_probe_timeout` và `load_probe_context` (chọn `cred_id` chỉ định hoặc credential đầu tiên theo thứ hạng ưu tiên `api_key` `active`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `parse_probe_timeout`, `load_probe_context`, `router`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`).
- Kiểm tra `timeout > 0` hữu hạn (`400`), cập nhật `last_ping_status`, `last_ping_ms` (cả thành công lẫn thất bại) và `record_wallet_snapshot` qua `run_rw`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_catalog_probe.py`
- Passed: `3/3` PASS (`atom.py`: `103` lines)
