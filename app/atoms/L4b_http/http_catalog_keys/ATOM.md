# ATOM: L4b_http/http_catalog_keys

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_catalog_keys.py
Verified At: 2026-11-25 13:45

## 1. Trách Nhiệm Nguyên Tử
Cung cấp các endpoint quản trị credential (`POST /api/legs/{leg_id}/keys` hỗ trợ cả `copy_from_cred_id`, `PATCH /api/keys/{cred_id}`, `DELETE /api/keys/{cred_id}`, `POST /api/keys/{cred_id}/reveal` kèm `Cache-Control: no-store`, và `POST /api/keys/{cred_id}/test`) cùng `_load_key_probe_ctx`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `_load_key_probe_ctx`, `router`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`).
- `reveal` yêu cầu `confirmed=True` và trả `Cache-Control: no-store`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_catalog_keys.py`
- Passed: `5/5` PASS (`atom.py`: `105` lines)
