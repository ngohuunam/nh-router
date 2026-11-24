# ATOM: L4b_http/http_catalog_legs

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_catalog_legs.py
Verified At: 2026-11-24 18:46

## 1. Trách Nhiệm Nguyên Tử
Cung cấp helper `non_empty_patch` và các endpoint CRUD cho routing legs (`POST /api/legs` hỗ trợ `copy_keys_from_leg_id`/`copy_from_cred_ids`, `PATCH /api/legs/{leg_id}`, `DELETE /api/legs/{leg_id}`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `non_empty_patch`, `router`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`).
- Tự động clamp `allow_context_up_to` / `allow_output_up_to` khi giảm `max_*` và validate `protocol_capabilities` qua `make_catalog_caps_validator`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_catalog_legs.py`
- Passed: `5/5` PASS (`atom.py`: `110` lines)
