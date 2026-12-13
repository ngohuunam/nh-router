# ATOM: L4b_http/http_singleflight

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_singleflight.py
Verified At: 2026-12-13 15:25

## 1. Trách nhiệm
Điều phối yêu cầu trùng đã xác thực trong cùng ứng dụng HTTP. Chỉ leader gọi vào bridge. Người theo có thể đợi JSON hoàn tất hoặc nhận lỗi rõ ràng.

## 2. Hợp đồng
- `await singleflight(request, client, snapshot, raw_body, stream, headers, dispatch, remaining=budget.remaining())` trả Starlette `Response`. `headers` là correlation của lần gọi hiện tại. `dispatch` tạo response khi được gọi.
- HTTP 400 khóa sai, 409 khác phạm vi hoặc chưa thể chia sẻ, 503 hết chỗ. Kết quả phát lại mang `x-nh-singleflight: replay` và correlation riêng, không phát lại header upstream.

## 3. Bất biến
- Giới hạn 64 mục đang chạy hoặc đã hoàn tất trong mỗi ứng dụng, mỗi body tối đa 64 KiB (4 MiB tổng), TTL 30 giây kể từ hoàn tất. Không loại leader đang chạy để nhường chỗ. Tối đa 4 người theo mỗi leader, đợi tối đa `min(10s, remaining)` và theo dõi disconnect, không tách task upstream chạy nền. Khi các request dùng event loop khác nhau, chỉ chia sẻ kết quả đã hoàn tất.
- Lỗi HTTP hoặc hủy trước khi tạo response đánh thức người theo và thu hồi chỗ. Với `2xx` không đủ điều kiện replay (kể cả tool, quá lớn) chỉ giữ dấu vết hash trong TTL và trả 409. Giữ slot streaming cho đến cuối `Response.__call__`, trả 409 cho cuộc gọi trùng đang stream, sau đó chỉ giữ dấu vết hash kể cả khi bị ngắt. Không đoán cursor hoặc nối lại SSE.
- Phạm vi RAM của một ứng dụng. Các worker, lần khởi động lại và yêu cầu mới sau TTL có thể dispatch lại. Giới hạn áp dụng cho số lần vào bridge, retry nội bộ của bridge vẫn theo policy riêng.

## 4. Kiểm chứng
- Command: `python -m pytest -q tests/atoms/test_L4b_http_singleflight.py tests/integration/test_continuity_flight.py tests/atoms/test_arch_guard.py`
- Passed: `10/10` (RED do thiếu module, sau đó GREEN).
- Guard B1–B9 `9 passed, 1 deselected` (`-k 'not test_b10_ui_untouched'` vì UI đã có thay đổi từ trước và cần đồng bộ version).
- `atom.py` 119 dòng. Ruff PASS. `tests/integration/test_continuity_flight.py` đạt `6/6` với MockTransport và SQLite tạm. Một yêu cầu JSON đang chạy và hai lần gọi trùng chỉ gửi một lần và ghi một log. Kiểm tra tách principal, header, payload, key riêng tư, tool, SSE thường và heartbeat. Chưa rollout live, chưa kiểm chứng nhiều worker.
