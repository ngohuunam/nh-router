# ATOM: L3_protocol_bridge/upstream_model_probe

Status: IMPLEMENTED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_upstream_model_probe.py
Verified At: 2026-12-20

## 1. Trách Nhiệm Nguyên Tử
Gửi một lượt gọi thật tối thiểu tới model của leg (`check_model_http`) để xác nhận model hoạt động, không chỉ liệt kê `/models`. Hỗ trợ `openai`, `openai_responses`, `anthropic`, `gemini_v1beta` và Codex OAuth (stream SSE). Dùng chung đường SSRF pinning, provider headers, User-Agent và auth với probe hiện hữu.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `check_model_http(prov, leg, cred, secret, timeout_s=30.0) -> dict`: `{ok, protocol, model, latency_ms, reply, error}`.
- `build_model_check_payload(proto, model, prompt=MODEL_CHECK_PROMPT) -> dict`
- `extract_model_reply(body, proto) -> str`, `extract_model_sse_text(raw) -> str`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 250` dòng (`Rule B1`), `Tx: none` (`Rule B6`): không ghi DB, không đổi credential/cooldown/last_ping.
- Payload tối thiểu: Chat chỉ `model/messages/stream:false` (không `max_tokens` để tránh 400 với dòng reasoning); Anthropic bắt buộc `max_tokens:16`; Gemini không đặt `generationConfig`.
- Dùng `build_probe_request(..., require_secret=bool(secret))` cho headers, `build_upstream_url` cho URL đích.
- HTTP >= 300 trả `ok:false` kèm `HTTP <status>: ...`; lỗi được `redact_secrets` với secret hiện tại. Phản hồi vượt `MAX_PROBE_BYTES` (5 MiB) bị từ chối.
- Reply rỗng (không có nội dung văn bản) là `ok:false`. Không follow redirect (`SAFE_HTTP_FOLLOW_REDIRECTS=False`).
- Codex: dùng `adapt_codex_responses_wire` (stream, store=false, header account) và đọc SSE; không tự refresh token ở atom này.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -q tests/atoms/test_L3_upstream_model_probe.py`
- Passed: `6/6` PASS (`MockTransport`, không gọi upstream thật).
