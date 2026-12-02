# ATOM: L3_protocol_bridge/gemini_replay_cache

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_gemini_replay_cache.py
Verified At: 2026-12-02 15:22

## 1. Trách Nhiệm Nguyên Tử
Quản lý `GeminiReplayCache` trong RAM (LRU có giới hạn dung lượng & TTL, không ghi đĩa), tách hậu tố `@<effort>`, chuẩn hóa `PLACEHOLDER_THOUGHT_SIGNATURE` base64 hợp lệ, lọc fail-open chữ ký synthetic cũ trên CloudCode passthrough, và ước lượng `:countTokens` cục bộ.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `PLACEHOLDER_THOUGHT_SIGNATURE`, `GeminiReplayCache`, `get_default_replay_cache`, `split_model_effort`, `is_placeholder_thought_signature`, `is_byom_synthetic_thought_signature`, `ensure_gemini_wire_thought_signature`, `sanitize_cloudcode_request_body`, `estimate_gemini_count_tokens`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `sanitize_cloudcode_request_body` luôn fail-open nếu gzip/JSON lỗi và **tuyệt đối không** sửa chữ ký native của Google.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_gemini_replay_cache.py tests/atoms/test_arch_guard.py`
- Passed: `3/3` (`test_L3_gemini_replay_cache.py`)
