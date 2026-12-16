# ATOM: L3_protocol_bridge/replay_store
Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_replay_store.py
Verified At: 2026-12-16 Asia/Saigon
Passed: 14/14 ca riêng; cụm test cộng `test_arch_guard.py` đạt 200 passed, 1 deselected (B10 loại do đồng bộ version). Tách từ `replay_route` ở bản vá hạ cấp replay `0.8.32` để giữ trần B1, không đổi hành vi.

Lưu trữ owner của reasoning đã commit theo `(client, session)`: `AttemptStore` giai đoạn ghi sidecar và ghi digest của issuer cho từng ciphertext hoàn tất. Chỉ dùng digest (`digest_id`) để nhận diện, không ghi nội dung vào diagnostics. `replay_route` re-export `AttemptStore` để các caller cũ giữ nguyên đường dẫn import.

Test riêng khóa re-export, digest ổn định (kể cả surrogate), staging trước commit và TTL, scope client/session cho cả client bật/tắt replay, bỏ ghi chưa commit khi attempt thất bại, invalidation staged chỉ với client replay và không bịa owner cho bản ghi lỗi/dạng không hỗ trợ. Không import ngược `replay_route` từ atom này, giữ DAG một chiều.
