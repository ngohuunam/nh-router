# Tiến độ sửa lỗi điều phối 0.8.15

**Đã sửa hoặc xác minh có sẵn 0/10. Bước tiếp theo là BUG-02.** [Kế hoạch và tiêu chí](ROUTING-FIX-PLAN-0.8.15.md) · [Audit](../BUG-AUDIT-0.8.15.md) · [Bộ tái hiện](ROUTING-REPRO-0.8.15.md).

Cuối mỗi phiên cập nhật dòng của mã được giao, tổng số đã xác minh, bước kế tiếp và nhật ký. Giữ bằng chứng cũ. Chỉ tính `FIXED_VERIFIED` và `ALREADY_FIXED` có regression tương đương vào tổng 10. Đánh dấu `[x]` khi đủ bằng chứng. Giữ `OPEN` nếu chưa tái hiện được, `IN_PROGRESS` nếu còn việc, `BLOCKED` nếu cần can thiệp. Ghi nguyên nhân cụ thể. Trạng thái của `ATOM.md` và biên nhận `handed_off` được theo dõi riêng.

| Xong | Phiên | Mức | Atom chính | Mục tiêu kiểm chứng | Trạng thái |
|---|---|---|---|---|---|
| [ ] | [BUG-02](ROUTING-FIX-PLAN-0.8.15.md#bug-02) | P1 | `L3/replay_route` | Đúng issuer trong cùng leg | OPEN |
| [ ] | [BUG-01](ROUTING-FIX-PLAN-0.8.15.md#bug-01) | P1 | `L3/upstream_http_executor` | Kiểm lại hạn mức trước retry | OPEN |
| [ ] | [BUG-03](ROUTING-FIX-PLAN-0.8.15.md#bug-03) | P1 | `L3/continuity_route` | Chỉ dự phòng cho tuyến đi tới được | OPEN |
| [ ] | [BUG-04](ROUTING-FIX-PLAN-0.8.15.md#bug-04) | P1 | `L3/continuity_route` | Loại provider vừa hết quota | OPEN |
| [ ] | [BUG-05](ROUTING-FIX-PLAN-0.8.15.md#bug-05) | P1 | `L2/error_script_engine` | Giữ kết luận quota khi nhận 403 | OPEN |
| [ ] | [BUG-06](ROUTING-FIX-PLAN-0.8.15.md#bug-06) | P1 | `L2/error_script_classifier` | Nhận đúng mã hạn mức SSE | OPEN |
| [ ] | [BUG-07](ROUTING-FIX-PLAN-0.8.15.md#bug-07) | P2 | `L3/upstream_http_executor` | Tính cooldown từ lúc nhận lỗi | OPEN |
| [ ] | [BUG-08](ROUTING-FIX-PLAN-0.8.15.md#bug-08) | P2 | `L3/upstream_stream_outcome` | Tách độ dài khớp luật khỏi log | OPEN |
| [ ] | [BUG-09](ROUTING-FIX-PLAN-0.8.15.md#bug-09) | P2 | `L2/routing_candidate_picker` | Giữ ưu tiên model sau alias | OPEN |
| [ ] | [BUG-10](ROUTING-FIX-PLAN-0.8.15.md#bug-10) | P2 | `L3/upstream_http_executor` | Giữ timeout khi có gate cuối | OPEN |
| [ ] | [VERIFY](ROUTING-FIX-PLAN-0.8.15.md#verify) | Tổng hợp | Kiểm tra tích hợp | 10 ca và các nhóm hồi quy liên quan | Chờ 10 mã |

## Nhật ký bàn giao

Thêm một hàng khi kết thúc từng phiên. Dẫn tới test chính thức bằng đường dẫn và tên hàm. Ghi lệnh, số đạt/lỗi, phiên bản, build và phần còn thiếu. Báo riêng kết quả B10 trước và sau đồng bộ UI, nêu tệp liên quan và yêu cầu kiểm lại trên cây tích hợp sạch nếu còn vướng. Giữ lại bằng chứng RED ban đầu.

| Ngày | Mã | Phiên bản, HEAD và diff | Atom, regression | RED → GREEN và kiểm tra khác | Chưa xác minh, bước tiếp |
|---|---|---|---|---|---|
| 2026-12-15 | Audit | `0.8.15`, `7668ac0`, chỉ tài liệu | [10 ca](ROUTING-REPRO-0.8.15.md) | 254 test gốc đạt, 10 ca mới RED tại assertion cuối | Chưa sửa và chưa kiểm live. Mở BUG-02 |
