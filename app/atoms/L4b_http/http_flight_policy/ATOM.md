# ATOM: L4b_http/http_flight_policy

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_flight_policy.py
Verified At: 2026-12-13 15:25

## 1. Trách nhiệm
Xác định phạm vi single-flight sau xác thực và giới hạn JSON được phát lại.

## 2. Hợp đồng
- `flight_identity(request, client, snapshot, raw_body)` trả `None` khi tắt, hoặc hai SHA-256 cho (principal, khóa) và (revision, URL, header, payload). `ValueError` nếu khóa đã gửi khi bật sai định dạng.
- `replay_body(response)` trả `bytes` gốc hoặc `None`. Chỉ nhận JSON HTTP 200 hoàn tất, một câu trả lời assistant thuần văn bản của Chat, Responses, Anthropic hay Gemini, tối đa 64 KiB.

## 3. Bất biến
- Client enabled và đúng một `X-NH-Singleflight: 1` kèm một `Idempotency-Key` hoặc `X-NH-Idempotency-Key`, giá trị khớp `[A-Za-z0-9._:~-]{1,128}`. Thiếu khóa thì đi đường thường, không suy từ session, turn hoặc prefix. Không lưu/log giá trị khóa hay nội dung request. `http_proxy` loại ba header điều khiển trước khi gọi L3 ở mọi mode.
- Phân vùng theo client ID, token hash, vai trò nội bộ và khóa. Trong cùng phân vùng, nếu khác URL (gồm query), phiên bản routing/catalog, bytes của body hoặc header ngữ nghĩa thì trả 409. Giữ thứ tự giá trị khi header lặp. Bỏ qua `x-request-id`, `x-trace-id` và ba header điều khiển single-flight. Không phát lại lỗi, tool, media, reasoning hay stream.

## 4. Kiểm chứng
- Command: `python -m pytest -q tests/atoms/test_L4b_http_flight_policy.py tests/atoms/test_arch_guard.py`
- Passed: `38/38` (RED do thiếu `flight_identity`, bổ sung ca RED về tool và trạng thái chưa hoàn tất trước khi sửa).
- Guard B1–B9 `9 passed, 1 deselected` (`-k 'not test_b10_ui_untouched'` vì UI đã có thay đổi từ trước và cần đồng bộ version).
- `atom.py` 90 dòng. Ruff PASS. Bộ M7 gồm hai atom và integration đạt `54/54` offline. Chưa kiểm chứng client thật hoặc triển khai live.
