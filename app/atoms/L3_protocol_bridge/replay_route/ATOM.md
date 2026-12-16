# ATOM: L3_protocol_bridge/replay_route
Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_replay_route.py
Verified At: 2026-12-16 Asia/Saigon
Passed: `82/82` trong cụm replay_route/replay_store chạy lại ngày 2026-12-16 (20.97s), chỉ chuẩn hóa định dạng biên nhận cho B9, không sửa code replay. Lịch sử: bước 5 đạt `382 passed, 1 deselected`; bước 7 trên `d07b114` (`0.8.34`) đạt `2840 passed, 1 deselected`, gồm test atom và B1–B9; B10 chạy riêng `1 passed`. Bước 8 đối chiếu trên `171d8d9` (`0.8.35`): source/test atom không đổi từ `d07b114`; không chạy lại full suite, chưa kiểm upstream thật.

Kết quả cũ bước 4: cụm replay/store/ngân sách/issuer/guard đạt `200 passed, 1 deselected`; B10 khi đó loại do đồng bộ version UI. Bước 5–7 đã bổ sung integration và kiểm B10 trên cây tích hợp sạch, là cơ sở chuyển `APPROVED`. Lệnh và giới hạn lưu trong [kế hoạch](../../../../docs/backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md). `atom.py` hiện 218 dòng.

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
- Fallback không yêu cầu client thuộc danh sách cold-resume; danh sách đó chỉ điều khiển đường phục hồi giới hạn khi đầu dây tắt và thiếu dấu nguồn. `available_credentials()` ưu tiên key đúng issuer trong cùng leg sau gate, không phải trường cấu hình `issuer_lock`. Chưa có sự kiện `NH_ISSUER_UNAVAILABLE`; nếu không dựng được bản sao hợp lệ, nhánh kết thúc vẫn có thể trả `400 replay_blocked`.
