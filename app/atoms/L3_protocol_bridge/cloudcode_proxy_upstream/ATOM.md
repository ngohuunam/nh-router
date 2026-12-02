# ATOM: L3_protocol_bridge/cloudcode_proxy_upstream

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_cloudcode_proxy_upstream.py
Verified At: 2026-12-02 21:29 (Asia/Saigon)

## 1. Trách Nhiệm Nguyên Tử
Chuyển tiếp CloudCode/AICode chỉ tới allowlist host Google (`daily-cloudcode-pa.googleapis.com`, `cloudcode-pa.googleapis.com`, `aicode.googleapis.com`), chỉ mutate đúng 3 metadata endpoints và giữ passthrough fail-open cho toàn bộ traffic còn lại.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `CLOUDCODE_DAILY_UPSTREAM`, `CLOUDCODE_PROD_UPSTREAM`, `AICODE_DEFAULT_UPSTREAM`, `CloudCodeProxyResponse`, `CloudCodeUpstreamClient`, `get_cloudcode_upstream_client`, `is_cloudcode_generation_request`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Tuyệt đối không nhận host upstream từ header/query của request.
- Metadata-mutating requests explicitly advertise `Accept-Encoding: gzip, deflate`, matching guaranteed HTTPX decoders. HTTPX decodes singleton `gzip` and `deflate` responses exactly once; drop `content-encoding` and upstream `content-length` when forwarding decoded bytes. For unsupported or stacked content encodings, forward raw bytes and preserve `content-encoding` plus `content-length`; metadata responses in this case bypass mutation.
- Metadata JSON objects are injected only on HTTP 200; invalid JSON and other JSON types remain unchanged.
- Close upstream streams after completion, early iterator close, cancellation and read errors.

## 4. Kết Quả Kiểm Chứng
- Command: `python -m pytest -v tests/atoms/test_L3_cloudcode_proxy_upstream.py`
- Passed: `24/24`, including gzip metadata mutation/error handling, gzip/deflate/plain passthrough, Brotli decoder-absent/simulated-available and stacked encoding raw passthrough, metadata raw fallback plus decoder negotiation, and stream cleanup.
- RED before fix: `python -m pytest -q tests/atoms/test_L3_cloudcode_proxy_upstream.py -k unsupported_encoded_wire_bytes` exited `1` (`2 failed`): Brotli headers were stripped and HTTPX tried gzip decoding for `br, gzip`, raising `httpx.DecodingError`.
- GREEN: `python -m pytest -v tests/atoms/test_L3_cloudcode_proxy_upstream.py` exited `0` (`24 passed`).
- Combined atom + architecture command exited `1` (`29 passed, 3 failed`): unrelated pre-existing failures were B1 (`outbound_translator/atom.py` is 251 lines), B8 (`tests/atoms/test_L2_antigravity_surface_sync.py` uses `pytest.skip()`), and B10 (pre-existing dirty `ui/` files). CloudCode atom tests and architecture checks B4/B5/B6/B7/B9 passed.
- Not verified: live Google upstream or desktop client; repo-wide version/docs/build are owned by the parent integration task.
