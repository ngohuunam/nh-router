# ATOM: L3_protocol_bridge/upstream_model_probe

Status: IMPLEMENTED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_upstream_model_probe.py
Verified At: 2026-12-22

## 1. Trách Nhiệm Nguyên Tử
Gửi lượt gọi thật tối thiểu tới model của leg (`check_model_http`) để xác nhận model hoạt động, không chỉ liệt kê `/models`. Hỗ trợ `openai`, `openai_responses`, `anthropic`, `gemini_v1beta` và Codex OAuth (stream SSE). Nếu OpenAI-compatible probe nhận HTTP 400 có mã/message báo stream bắt buộc, thử lại đúng một lần với `stream:true`, rồi trích xuất SSE. Dùng chung đường SSRF pinning, provider headers, User-Agent và auth với probe hiện hữu.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `check_model_http(prov, leg, cred, secret, timeout_s=30.0) -> dict`: `{ok, protocol, model, latency_ms, reply, error}`.
- `build_model_check_payload(proto, model, prompt=MODEL_CHECK_PROMPT, instructions=MODEL_CHECK_INSTRUCTIONS) -> dict`
- `MODEL_CHECK_INSTRUCTIONS = "You are ZCode, an interactive agent."`: system prompt probe (Responses `instructions`, Chat `system`, Anthropic `system`, Gemini `systemInstruction`). Relay Xingchi Claude chỉ nhận system prompt chứa `You are ZCode` (phân biệt hoa thường), xem `docs/investigations/cases/INV-20261222-001-xing9-zcode-fingerprint.md`.
- `extract_model_reply(body, proto) -> str`, `extract_model_sse_text(raw) -> str`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 250` dòng (`Rule B1`), `Tx: none` (`Rule B6`): không ghi DB, không đổi credential/cooldown/last_ping.
- Payload tối thiểu, luôn kèm system prompt ZCode: Chat ban đầu `stream:false` (không `max_tokens` để tránh 400 với dòng reasoning); chỉ retry `stream:true` khi upstream báo rõ stream bắt buộc. Anthropic bắt buộc `max_tokens:16`; Gemini không đặt `generationConfig`.
- Dùng `build_probe_request(..., require_secret=bool(secret))` cho headers, `build_upstream_url` cho URL đích.
- HTTP >= 300 trả `ok:false` kèm `HTTP <status>: ...`; lỗi được `redact_secrets` với secret hiện tại. Phản hồi vượt `MAX_PROBE_BYTES` (5 MiB) bị từ chối.
- Reply rỗng (không có nội dung văn bản) là `ok:false`. Không follow redirect (`SAFE_HTTP_FOLLOW_REDIRECTS=False`).
- Codex: dùng `adapt_codex_responses_wire` (stream, store=false, header account) và đọc SSE; không tự refresh token ở atom này. OpenAI Chat SSE đọc `choices[0].delta.content`.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -q tests/atoms/test_L3_upstream_model_probe.py`
- Passed: `9/9` PASS (2026-12-22, assert system prompt ZCode ở 4 protocol, Codex batch cap fail-closed, HTTP 200 error envelope, stream-required retry) (`MockTransport`, không gọi upstream thật).
