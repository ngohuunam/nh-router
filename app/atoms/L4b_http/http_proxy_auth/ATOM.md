# ATOM: L4b_http/http_proxy_auth

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_proxy_auth.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Xác thực token client mặt phẳng dữ liệu (`ProxyAuthError`, `extract_proxy_token`, `authenticate_proxy_client`), tạo `err_json_response` (có `redact_secrets`), dựng header phản hồi `build_proxy_resp_headers`, chặn hằng JSON lạ (`reject_json_const`), và generator `iter_proxy_sse` có `CancelScope(shield=True)`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `ProxyAuthError`, `_AUTH_HDRS`, `_AUTH_HDRS_BYTES`, `_HOP_HDRS`
- `err_json_response`, `extract_proxy_token`, `authenticate_proxy_client`, `reject_json_const`, `build_proxy_resp_headers`, `iter_proxy_sse`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 119` dòng (`Rule B1`), `Tx: none` (`Rule B6`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_proxy_auth.py`
- Passed: `3/3` PASS (`atom.py`: `109` lines)
