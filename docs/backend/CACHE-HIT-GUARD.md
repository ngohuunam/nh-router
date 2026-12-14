# Chặn leg khi cache hit thấp · 0.8.5

Trong **Routing Studio → + Hook → Chặn khi cache hit thấp**, kéo hook từ cuối dây tới ngay trước leg cần bảo vệ rồi kiểm tra và lưu bản nháp. Nên bố trí một leg dự phòng có báo số token cache. Hook chỉ áp dụng cho leg kế tiếp sau khi mở rộng dây con, kể cả khi leg đó đang tắt. Thứ tự ưu tiên model không đổi đích của hook. UA và header vẫn cộng dồn.

## Thêm hook trước leg đầu qua CLI

```powershell
nhctl draft hook add <draft_id> --template <tid> --hook-type cache_hit_guard --pos 0 --json
nhctl draft validate <draft_id> --json
nhctl draft simulate <draft_id> --client <cid> --type TEXT_TOOL --json
nhctl draft diff <draft_id> --json
```

JSON tương ứng là `{"type":"hook","hook_type":"cache_hit_guard","id":"guard-a"}`. Có thể đặt `label`. Hai quy tắc là cố định.

| Cửa sổ trượt trên leg đích | Bắt đầu chặn | Đặt lại cửa sổ và bộ đếm về 0 |
|---|---|---|
| 5 request hợp lệ gần nhất | Dưới 30% | 8 request hợp lệ liên tiếp, mỗi request trên 50% |
| 8 request hợp lệ gần nhất | Dưới 40% | 10 request hợp lệ liên tiếp, mỗi request trên 50% |

Router tính `sum(cached_tokens) / sum(input_tokens)` khi đủ mẫu. Đúng 30% hoặc 40% không kích hoạt quy tắc tương ứng. Sau khi một trong hai quy tắc kích hoạt, router bỏ qua leg từ lần chọn tiếp theo. Request đang chạy được giữ nguyên. Nếu cả hai cùng kích hoạt thì sau 8 lượt tốt quy tắc thứ hai vẫn chặn cho tới lượt tốt thứ 10.

Mỗi request JSON, SSE trực tiếp hoặc SSE có bộ đệm chỉ đóng góp một mẫu khi hoàn tất thành công. Router lấy usage cuối, kể cả sau retry. `input_tokens` phải dương và `cached_tokens` phải từ 0 đến `input_tokens`. Mẫu thiếu số liệu, lỗi hoặc luồng bị cắt không làm thay đổi bộ đếm. Số 0 được tính là cache miss.

Khi đang chặn, mỗi quy tắc đếm chuỗi phục hồi từ các request hợp lệ của cùng client trên cùng dây có hook, kể cả khi leg khác trả lời. Mức 50% trở xuống đưa chuỗi phục hồi về 0. Mẫu của leg khác không đi vào cửa sổ phát hiện cache thấp. Mở lại chỉ cho phép thử theo các cổng thông thường, không đảm bảo cache của leg đích đã phục hồi.

Với `Hook → A → B`, nếu 5 lần qua A đạt tổng 1.400/5.000 token cache, lần tiếp theo bỏ qua A và thử B. Sau 8 lần qua B đều trên 50%, A được xét lại. Nếu không có leg đủ điều kiện thì router trả `503 gate_blocked_all`. Nếu không có thêm kết quả hợp lệ thì không thể tự mở lại bằng bộ đếm. Có thể gỡ hook và lưu bản nháp. Không tự gửi request thăm dò, đổi trạng thái key hay sửa payload. Trong log, xem `attempt_kind=gate_blocked` và `gate_reason` bắt đầu bằng `cache_hit_guard` để biết ngưỡng và tiến độ mở lại.

## Phạm vi dữ liệu

- Cấu hình nằm trong `template_items`. Bộ đếm ở RAM từng tiến trình, tách theo DB, client, template gốc, leg và nhóm ID hook. Các phiên của cùng client trên dây này dùng chung bộ đếm. Đổi snapshot giữ nguyên bộ đếm nếu các ID không đổi. Khởi động lại hoặc loại khỏi bộ nhớ khi vượt 4.096 đích sẽ bắt đầu lại từ đầu.
- Mô phỏng theo client trong cùng tiến trình và DB chỉ đọc trạng thái. Mô phỏng riêng template hoặc CLI chạy ở tiến trình khác không thấy bộ đếm của daemon. Không đọc lại log cũ để tạo mẫu.
