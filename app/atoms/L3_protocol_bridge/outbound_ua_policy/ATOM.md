# ATOM: L3_protocol_bridge/outbound_ua_policy

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_outbound_ua_policy.py
Verified At: 2026-11-25

## 1. Trách Nhiệm Nguyên Tử
Thực thi chính sách User-Agent 3 chế độ (`passthrough`, `fallback`, `override`), nhận diện chuỗi User-Agent của SDK/HTTP client thô (`RAW_SDK_UA_SUBSTRINGS`), chuẩn hóa và lọc header tùy chỉnh từ `provider.extra` và chain hook (`hook_ua_mode`, `hook_user_agent`, `hook_headers`), hợp nhất header không phân biệt hoa thường (`anthropic-beta` union không trùng), và dựng `base_headers` theo thứ tự ưu tiên chuẩn cho từng attempt cũng như probe request.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Hằng số: `UA_MODES`, `RAW_SDK_UA_SUBSTRINGS`, `HDR_TOKEN_RE`, `_HDR_TOKEN_RE`, `AUTH_HEADER_KEYS`, `STRIP_OUTBOUND_HDRS`, `_STRIP_PROV_HDRS`
- Hàm thuần:
  - `val`, `is_clean_ascii`, `set_header_ci`, `sanitize_custom_headers`
  - `extract_provider_headers`, `extract_provider_ua_config`, `extract_inbound_user_agent`
  - `is_raw_sdk_user_agent`, `resolve_outbound_ua`, `resolve_effective_ua_policy`, `resolve_probe_user_agent`
  - `build_attempt_base_headers`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Pure leaf trong `L3_protocol_bridge` (0 import nội tầng `L3`).
- Loại bỏ toàn bộ header xác thực cạnh tranh, hop-by-hop, tên header không hợp lệ theo RFC token, ký tự điều khiển (`< 32` hoặc `127`), và giá trị non-ASCII (`>= 127`).
- Thứ tự ưu tiên trong `build_attempt_base_headers`: `provider extra_headers` < `resolved User-Agent` (provider/hook policy) < `hook_headers` < `extra_base_headers` < `auth_headers`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_outbound_ua_policy.py`
- Passed: `5/5` PASS (`2026-11-25`, `atom.py`: `230` lines)
