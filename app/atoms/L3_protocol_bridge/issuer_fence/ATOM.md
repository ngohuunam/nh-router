# L3_protocol_bridge/issuer_fence

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_issuer_fence.py
Verified At: 2026-12-14 15:50 Asia/Saigon
Passed: 15/15

## Hợp đồng

`IssuerFence(payload: Mapping[str, Any])` nhận payload gốc một lần cho mỗi request. `restricted: bool` bật khi có tham chiếu trạng thái hoặc `encrypted_content` khác rỗng, kể cả trong cấu trúc lồng của `input[]`. `include`, nội dung văn bản và giá trị nghiệp vụ trong kết quả công cụ không bật khóa. Dữ liệu khôi phục từ sidecar vẫn theo quy tắc issuer của bộ dịch.

`allow(issuer_id: str) -> bool` chạy trước khi gửi theo thứ tự các attempt. Khi `restricted` bật, chỉ nhận issuer hợp lệ đầu tiên và những lần sau cùng định danh chính xác, kể cả scope provider và hậu tố org. Issuer trống bị chặn và không giữ chỗ. Không ghi log, giữ payload hay chỉnh sửa input.

`previous_response_id`, `conversation`, `item_reference`, `compaction` và `file_id` của khối nội dung cũng bật khóa. `function_call.id` đứng riêng vẫn theo quy tắc cũ. [Kiểm tra bản phát lại](../responses_replay/ATOM.md) hoạt động độc lập và không thay đổi kết quả `allow()`.

## Giới hạn

Khóa chỉ có hiệu lực trong một request. Router không suy ra issuer đã tạo ciphertext từ các lượt trước. Bên gọi dùng `issuer_id` hiệu lực do bộ dịch tạo và xử lý việc bỏ qua candidate.

## Kiểm chứng

Ngày 14/12, 7 ca mới xác nhận khóa chưa nhận ra các dạng tham chiếu và mã hóa lồng nhau. Sau bản sửa, cả 15 ca đều đạt. Bản sao tạm từ `2b8542d` chỉ thêm thay đổi của hai atom đạt 87 ca gồm 15 ca khóa, 57 ca phát lại, 5 ca tích hợp hành vi cũ và 10 kiểm tra kiến trúc.

### Kết quả cũ ngày 13/12

`python -m pytest -q tests/atoms/test_L3_issuer_fence.py` từng báo lỗi import khi chưa có implementation. Sau khi triển khai, cả 7 ca đều đạt, gồm issuer trống, đổi key hoặc leg, scope provider khác org, payload gốc bất biến và request không mang ciphertext.

Kiểm thử tích hợp với `httpx.MockTransport` và SQLite tạm xác nhận HTTP 404 chỉ gửi một lần nếu issuer kế tiếp khác. Lỗi relay thoáng qua vẫn thử lại cùng issuer với payload byte-identical trên JSON, SSE live và buffered. Kiểm tra kiến trúc B1–B9 và nhóm issuer đạt 20/20. Chưa kiểm chứng trên ứng dụng hoặc upstream thật.
