# ATOM: L3_protocol_bridge/replay_route
Status: IMPLEMENTED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_replay_route.py
Verified At: 2026-12-15 13:25 Asia/Saigon
Passed: `57/57` (ngoại tuyến, gồm 9 ca BUG-02, 12 ca ZCode và 12 ca DSH). B1–B9 đạt, chờ kiểm lại [B10](../../../../docs/backend/ROUTING-FIX-STATUS-0.8.15.md#nhật-ký-bàn-giao) trên cây tích hợp sạch. Chưa thử trên upstream thật.

Chỉ truyền `resume_interrupted=True` khi `cli-dsh` đã bật replay và cần dựng lại lịch sử độc lập.

Một kế hoạch replay cho mỗi request. Đầu vào là InboundContext bất biến, cấu hình và sidecar. Xác định issuer trước dịch, giữ issuer khi cùng tuyến, kiểm tra lại gate, protocol và wire trước khi gửi bản độc lập. Không đọc sidecar khi dựng bản dự phòng. Chỉ dùng digest để nhận diện ciphertext từ những response đã commit. Không ghi nội dung vào diagnostics. Ngân sách dùng chung bao gồm chi phí chuyển đổi.

## BUG-02 · Chọn nguồn đã biết trong cùng leg

`available_credentials(cand, creds, *, record=False)` nhận các key đã qua gate của một leg, loại key đang pause và trả tuple mới cho request. Chỉ khi mọi dấu nguồn khớp một issuer đã xác minh, đưa key khả dụng đầu tiên khớp `issuer_scope` lên đầu. Giữ thứ tự các key còn lại. Không sửa snapshot, thử gửi từng key hay chuyển quyền sở hữu khi key gốc không dùng được. `context` và `prepare` vẫn kiểm tra từng lần gửi.

## Sửa lỗi INV-20261214-008

- Lưu bằng chứng nguồn của Responses đã hoàn tất theo client và phiên, kể cả khi chưa bật chuyển tuyến. Chỉ dùng nguyên bản khi khớp nguồn đã biết. Tuyến bị tắt không được cấp quyền gửi cho tuyến khác.
- Khi mất bằng chứng và đầu dây đã tắt, bỏ qua tuyến tắt khi chọn mốc. Chỉ cho phục hồi bằng lịch sử độc lập đã qua `compatible_payload` và kiểm tra wire. ZCode mặc định được phép phục hồi tình huống này trên tuyến đầu còn bật. Tôn trọng cấu hình tắt tường minh. Giữ nguyên deadline và giới hạn gửi.
- Phân biệt tuyến bị tắt với cooldown, quota và gate tạm thời. Giữ từ chối khi có dữ liệu không thể dựng lại. Không đổi giao thức, DB hay API.
