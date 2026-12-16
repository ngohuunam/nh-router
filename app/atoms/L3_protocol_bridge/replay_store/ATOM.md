# ATOM: L3_protocol_bridge/replay_store
Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_replay_store.py
Verified At: 2026-12-16 Asia/Saigon
Passed: `82/82` trong cụm replay_route/replay_store chạy lại ngày 2026-12-16 (20.97s), chỉ chuẩn hóa định dạng biên nhận cho B9, không sửa code replay. Lịch sử: bước 4 có `14/14` ca riêng và cụm `200 passed, 1 deselected` (B10 khi đó loại do đồng bộ version); bước 5 đạt `382 passed, 1 deselected`; bước 7 trên `d07b114` (`0.8.34`) đạt `2840 passed, 1 deselected`, B10 riêng `1 passed`. Bước 8 đối chiếu `171d8d9` (`0.8.35`): source/test atom không đổi từ `d07b114`; không chạy lại full suite. Tách từ `replay_route` ở `0.8.32` để giữ B1; `atom.py` hiện 56 dòng.

Lưu trữ owner của reasoning đã commit theo `(client, session)`: `AttemptStore` giai đoạn ghi sidecar và ghi digest của issuer cho từng ciphertext hoàn tất. Chỉ dùng digest (`digest_id`) để nhận diện, không ghi nội dung vào diagnostics. `replay_route` re-export `AttemptStore` để các caller cũ giữ nguyên đường dẫn import.

Test riêng khóa re-export, digest ổn định (kể cả surrogate), staging trước commit và TTL, scope client/session cho cả client bật/tắt replay, bỏ ghi chưa commit khi attempt thất bại, invalidation staged chỉ với client replay và không bịa owner cho bản ghi lỗi/dạng không hỗ trợ. Không import ngược `replay_route` từ atom này, giữ DAG một chiều.
