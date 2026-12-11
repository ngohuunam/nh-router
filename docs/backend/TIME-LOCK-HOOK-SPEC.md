# Hook khóa thời gian — 0.7.13

Ngày: 2026-12-07. Bề mặt: Studio, CLI bản nháp, JSON template; dùng chung khi mô phỏng và định tuyến request.

## Ngữ nghĩa

Một hook `time_lock` có một chế độ và ít nhất một khoảng giờ lặp lại hằng ngày. Các khoảng giờ được hợp (OR): nằm trong bất kỳ khoảng nào là trong lịch. Không giới hạn chỉ hai khoảng.

| Chế độ | Trong lịch | Ngoài lịch |
|---|---|---|
| `allow` | Cho phép thử leg đích | Bỏ qua leg đích |
| `block` | Bỏ qua leg đích | Cho phép thử leg đích |

Ví dụ `09:00–11:00` và `13:00–17:00` UTC+7: Allow cho phép lúc 09:00, 10:59, 13:00 và 16:59; bỏ qua lúc 08:59, 11:00, 12:00 và 17:00. Block đảo toàn bộ kết quả trên. “Cho phép” vẫn phải thỏa các gate khác của leg.

- Bắt đầu được tính, kết thúc không được tính (`start <= now < end`). Có độ chính xác phần giây khi đánh giá.
- Khoảng qua nửa đêm được hỗ trợ, ví dụ `22:00–02:00`. `00:00–24:00` cho cả ngày; hai đầu bằng nhau bị từ chối để tránh nhập nhằng.
- Dùng UTC offset cố định cho từng khoảng, mặc định `+7`; không dùng timezone trình duyệt, timezone hệ điều hành hoặc DST. Offset hợp lệ từ `-12` đến `+14`.
- Giờ bắt đầu thuộc `[0,24)`, kết thúc thuộc `[0,24]`. Giờ dạng số, có thể có phần thập phân cho phút (09:30 = 9.5). Giá trị không hữu hạn/boolean, thiếu lịch hoặc mode lạ bị từ chối khi cấu hình. Dữ liệu thời gian hỏng ở runtime chặn leg đích.
- Lịch chồng nhau được hợp, không nhân tác dụng.

## Phạm vi và fallback

Hook chỉ gắn với **leg kế tiếp sau khi mở rộng dây con**. Khi đi qua leg đó, hook được tiêu thụ dù leg đang disabled, bị gate khác chặn hoặc chưa được gọi upstream. Hook không tiếp tục khóa các leg fallback phía sau. Vị trí binding được xác định trước khi ưu tiên model theo request.

```text
Hook Allow 09–11,13–17 → Leg A → Leg B
10:00: thử A; nếu A thất bại thì B theo cơ chế hiện có
12:00: bỏ qua A → thử B
```

Hook ở cuối dây con có thể gắn với leg đầu tiên phía sau dây con trong dây cha. Hook cuối toàn bộ chuỗi mở rộng không có leg đích. Nhiều khóa liên tiếp trước cùng leg kết hợp AND. Hook UA/header giữa các khóa không tiêu thụ khóa; UA/header vẫn cộng dồn xuống các leg sau như trước.

Leg bị khóa không gọi upstream, không thử/đổi credential, không cooldown hoặc đánh lỗi key. Khi mọi leg đều không đủ điều kiện thì giữ kết quả `gate_blocked_all` hiện có. Payload, tiền tố prompt và chính sách retry của các leg đủ điều kiện giữ nguyên.

## Cấu hình JSON

Không đổi schema SQLite: hook được lưu trong JSON `template_items` hiện có.

```json
{
  "type": "hook",
  "id": "hook-office-hours",
  "hook_type": "time_lock",
  "mode": "allow",
  "time_windows": [
    {"start_hour": 9, "end_hour": 11, "tz_offset": 7},
    {"start_hour": 13, "end_hour": 17, "tz_offset": 7}
  ]
}
```

Chuyển loại hook phải bỏ các field riêng của loại cũ; lưu/đọc/mở nháp không mất lịch. Lịch này khác `legs.capabilities_json.time_windows`: không có hệ số giá và chỉ khóa một leg kế tiếp.

## Cách dùng

Trong Studio chọn lane → **+ Hook → Khóa thời gian**. Hook được thêm cuối dây và chọn trong Inspector. Mặc định có hai khoảng ví dụ 09–11 và 13–17; chọn Allow/Block, sửa các mốc và UTC offset, thêm/xóa khoảng theo nhu cầu. Đưa hook ngay trước leg muốn khóa bằng kéo thả hoặc nút trái/phải. Kiểm chứng, mô phỏng, xem diff rồi Commit như các thay đổi dây khác.

CLI (các ID dưới đây là placeholder, thay bằng ID trong nháp của bạn):

```powershell
nhctl draft hook add <draft_id> --template <template_id> --id hook-office-hours --hook-type time_lock --mode allow --time-windows-json '[{"start_hour":9,"end_hour":11,"tz_offset":7},{"start_hour":13,"end_hour":17,"tz_offset":7}]' --pos 0 --json
nhctl draft hook update <draft_id> --template <template_id> --index 0 --mode block --json
nhctl draft validate <draft_id> --json
nhctl draft simulate <draft_id> --template <template_id> --type TEXT_TOOL --json
nhctl draft diff <draft_id> --json
```

Các lệnh thay đổi bản nháp; commit dùng quy trình và base version hiện có. Giao diện JSON add/update hook nhận `mode` và `time_windows` tương ứng.

## Kiểm chứng và giới hạn

Kết quả test, build và các giới hạn kiểm chứng thực tế được ghi ở [CHANGELOG 0.7.13](../../CHANGELOG.md#0713--2026-12-07). Chưa triển khai thay đổi vào process phục vụ hoặc sửa cấu hình/DB live trong phiên này.
