# ATOM: L3_protocol_bridge/replay_store
Status: IMPLEMENTED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_replay_route.py
Verified At: 2026-12-16 Asia/Saigon
Passed: tách từ `replay_route` ở bản vá hạ cấp replay `0.8.32` để giữ trần B1; hành vi không đổi, kiểm chứng qua cụm test của `replay_route` và `responses_replay` (mục 5 của kế hoạch hạ cấp). Chưa tự nâng `APPROVED` vì chưa có file test riêng `test_L3_replay_store.py`.

Lưu trữ owner của reasoning đã commit theo `(client, session)`: `AttemptStore` giai đoạn ghi sidecar và ghi digest của issuer cho từng ciphertext hoàn tất. Chỉ dùng digest (`digest_id`) để nhận diện, không ghi nội dung vào diagnostics. `replay_route` re-export `AttemptStore` để các caller cũ giữ nguyên đường dẫn import.
