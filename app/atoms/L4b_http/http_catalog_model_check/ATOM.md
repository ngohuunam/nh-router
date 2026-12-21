# ATOM: L4b_http/http_catalog_model_check

Status: IMPLEMENTED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_catalog_model_check.py
Verified At: 2026-12-20

## 1. Trách Nhiệm Nguyên Tử
Cung cấp `POST /api/legs/{leg_id}/check-model` để Inspector của leg kiểm tra model có hoạt động thực không bằng một lượt gọi thật qua `check_model_http`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `parse_check_timeout(body) -> float` (mặc định `30.0`, hữu hạn trong `(0, 300]`).
- `load_model_check_context(rx, leg_id, cred_id) -> (provider, leg, credential, secret)`: chọn `cred_id` chỉ định (phải thuộc leg) hoặc credential hạng cao nhất của leg (api_key active trước, dead sau cùng).
- `POST /api/legs/{leg_id}/check-model`, body `{cred_id?: str, timeout?: number}` → `{ok, leg_id, provider_id, model_id, protocol, cred_id, cred_label, latency_ms, reply, error?}`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`): endpoint chỉ đọc catalog qua `run_ro`, không ghi DB, không cập nhật `last_ping_*`, không đổi trạng thái credential.
- Cần quyền `Permission.CATALOG_MUTATE` (cùng mức với provider probe/key test).
- Leg không tồn tại → 404; leg không có credential hoặc `cred_id` không thuộc leg → 400; timeout sai → 400.
- Lỗi upstream trả HTTP 200 với `ok:false` và `error` đã khử secret; không lộ secret trong response.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -q tests/atoms/test_L4b_http_catalog_model_check.py`
- Passed: `3/3` PASS (SQLite tạm + `httpx.MockTransport`).
