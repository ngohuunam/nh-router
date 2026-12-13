# L3_protocol_bridge/issuer_fence

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_issuer_fence.py
Verified At: 2026-12-13 15:17 Asia/Saigon
Passed: 7/7

## Hợp đồng

`IssuerFence(payload: Mapping[str, Any])` nhận payload gốc một lần cho mỗi request. `restricted: bool` bật khi phần tử trực tiếp của `input[]` mang `encrypted_content` khác rỗng, gồm reasoning và compaction. `include`, nội dung văn bản và dữ liệu nằm trong tool output không bật khóa. Dữ liệu khôi phục từ sidecar vẫn theo quy tắc issuer của bộ dịch.

`allow(issuer_id: str) -> bool` chạy trước khi gửi theo thứ tự các attempt. Khi có ciphertext, chỉ nhận issuer hợp lệ đầu tiên và những lần sau cùng định danh chính xác, kể cả scope provider và hậu tố org. Issuer trống bị chặn và không giữ chỗ. Không có ciphertext thì cho qua. Không ghi log, giữ payload hay chỉnh sửa input.

## Giới hạn

Khóa chỉ có hiệu lực trong một request. Router không suy ra issuer đã tạo ciphertext từ các lượt trước. Bên gọi dùng `issuer_id` hiệu lực do bộ dịch tạo và xử lý việc bỏ qua candidate.

## Kiểm chứng

`python -m pytest -q tests/atoms/test_L3_issuer_fence.py` từng báo lỗi import khi chưa có implementation. Sau khi triển khai, cả 7 ca đều đạt, gồm issuer trống, đổi key hoặc leg, scope provider khác org, payload gốc bất biến và request không mang ciphertext.

Kiểm thử tích hợp với `httpx.MockTransport` và SQLite tạm xác nhận HTTP 404 chỉ gửi một lần nếu issuer kế tiếp khác. Lỗi relay thoáng qua vẫn thử lại cùng issuer với payload byte-identical trên JSON, SSE live và buffered. Kiểm tra kiến trúc B1–B9 và nhóm issuer đạt 20/20. Chưa kiểm chứng trên ứng dụng hoặc upstream thật.
