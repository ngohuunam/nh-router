# ATOM: L3_protocol_bridge/cloudcode_proxy_upstream

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_cloudcode_proxy_upstream.py
Verified At: 2026-12-02 15:22

## 1. Trách Nhiệm Nguyên Tử
Chuyển tiếp CloudCode/AICode chỉ tới allowlist host Google (`daily-cloudcode-pa.googleapis.com`, `cloudcode-pa.googleapis.com`, `aicode.googleapis.com`), chỉ mutate đúng 3 metadata endpoints và giữ passthrough fail-open cho toàn bộ traffic còn lại.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `CLOUDCODE_DAILY_UPSTREAM`, `CLOUDCODE_PROD_UPSTREAM`, `AICODE_DEFAULT_UPSTREAM`, `CloudCodeProxyResponse`, `CloudCodeUpstreamClient`, `get_cloudcode_upstream_client`, `is_cloudcode_generation_request`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Tuyệt đối không nhận host upstream từ header/query của request.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_cloudcode_proxy_upstream.py tests/atoms/test_arch_guard.py`
- Passed: `1/1` (`test_L3_cloudcode_proxy_upstream.py`)
