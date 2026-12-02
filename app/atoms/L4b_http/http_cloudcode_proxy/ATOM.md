# ATOM: L4b_http/http_cloudcode_proxy

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_cloudcode_proxy.py
Verified At: 2026-12-02 15:22

## 1. Trách Nhiệm Nguyên Tử
Cung cấp FastAPI router cho CloudCode (`/v1internal:*`), AICode (`/v1alpha:*`, `/v1main:*`), và 2 endpoint Gemini cục bộ (`GET /v1beta/models`, `POST /v1beta/models/{model:path}:countTokens`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `router`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: none`, không import `sqlite3`, `<= 120` dòng (`Rule B1`, `B4`, `B6`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_cloudcode_proxy.py tests/atoms/test_arch_guard.py`
- Passed: `1/1` (`test_L4b_http_cloudcode_proxy.py`)
