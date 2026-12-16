# ATOM: L3_protocol_bridge/replay_route
Status: IMPLEMENTED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_replay_route.py
Verified At: 2026-12-16 Asia/Saigon
Passed: cụm tập trung `test_L3_replay_route.py`, `test_L3_responses_replay.py`, `test_L3_replay_store.py`, `test_L2_session_continuity.py`, `test_L3_continuity_route.py`, `test_L3_issuer_fence.py` và `test_arch_guard.py` đạt `200 passed, 1 deselected` ngoại tuyến. B10 được loại do đồng bộ version chạm `ui/AGENTS.md` và `ui/package.json`; `ui/src/` không đổi. Chưa chạy đủ integration bước 5 hoặc kiểm tra upstream thật.

Chỉ truyền `resume_interrupted=True` khi `cli-dsh` đã bật replay và cần dựng lại lịch sử độc lập.

Một kế hoạch replay cho mỗi request. Đầu vào là InboundContext bất biến, cấu hình và sidecar. Xác định issuer trước dịch, giữ issuer khi cùng tuyến, kiểm tra lại gate, protocol và wire trước khi gửi bản độc lập. Không đọc sidecar khi dựng bản dự phòng. Chỉ dùng digest để nhận diện ciphertext từ những response đã commit. Không ghi nội dung vào diagnostics. Ngân sách dùng chung bao gồm chi phí chuyển đổi.

## BUG-02 · Chọn nguồn đã biết trong cùng leg

`available_credentials(cand, creds, *, record=False)` nhận các key đã qua gate của một leg, loại key đang pause và trả tuple mới cho request. Chỉ khi mọi dấu nguồn khớp một issuer đã xác minh, đưa key khả dụng đầu tiên khớp `issuer_scope` lên đầu. Giữ thứ tự các key còn lại. Không sửa snapshot, thử gửi từng key hay chuyển quyền sở hữu khi key gốc không dùng được. `context` và `prepare` vẫn kiểm tra từng lần gửi.

## Sửa lỗi INV-20261214-008

- Lưu bằng chứng nguồn của Responses đã hoàn tất theo client và phiên, kể cả khi chưa bật chuyển tuyến. Chỉ dùng nguyên bản khi khớp nguồn đã biết. Tuyến bị tắt không được cấp quyền gửi cho tuyến khác.
- Khi mất bằng chứng và đầu dây đã tắt, bỏ qua tuyến tắt khi chọn mốc. Chỉ cho phục hồi bằng lịch sử độc lập đã qua `compatible_payload` và kiểm tra wire. ZCode mặc định được phép phục hồi tình huống này trên tuyến đầu còn bật. Tôn trọng cấu hình tắt tường minh. Giữ nguyên deadline và giới hạn gửi.
- Phân biệt tuyến bị tắt với cooldown, quota và gate tạm thời. Giữ từ chối khi có dữ liệu không thể dựng lại. Không đổi giao thức, DB hay API.

## Bản vá 0.8.32–0.8.33 · Hạ cấp cold-resume khi replay bị từ chối

- `context()` giữ nguyên toàn bộ điều kiện cũ; chỉ khi bản thường trả `None`, `self.enabled` và client thuộc `responses_replay_fallback_clients` thì gọi lại `compatible_payload(..., drop_ciphertext=True)` (cùng `resume_interrupted`). Có payload thì đặt `self.reason='cold_resume'`, lưu mã gốc vào `self.degraded_from`. Hạ cấp vẫn `None` thì chặn bằng mã của lần hạ cấp. Fallback không tự bật replay cho client ngoài danh sách replay.
- `prepare()` phát đúng một `NH_REPLAY_DEGRADED` severity `WARNING` (`replay_blocked_reason=self.degraded_from`, `degraded_to='cold_resume'`) khi bản hạ cấp thật sự qua chốt issuer/wire, có cờ `self.degraded_emitted` chống trùng. Không phát trong `context()` vì `can_backup()` gọi `context()` để dò tuyến. `NH_ISSUER_REPLAY` vẫn phát như cũ với `replay_mode='cold_resume'`.
- `AttemptStore` và `digest_id` đã tách sang atom mới `L3_protocol_bridge/replay_store` để giữ trần B1; gói `replay_route` re-export `AttemptStore` cho caller hiện tại.
- `0.8.33`: nếu payload fallback cũng bị từ chối, `context()` nay giữ mã lỗi trả về bởi lần kiểm tra `drop_ciphertext=True`. History vừa thiếu ciphertext vừa thiếu kết quả công cụ vì vậy trả `invalid_tool_history` (0 lần gửi), không giữ nhầm `invalid_history`; không phát telemetry hạ cấp khi chưa có payload.
