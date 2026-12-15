# INV-20261215-003 — Lượng token đầu ra thực tế khi BEA-1 chặn mức 512000

| Trường | Giá trị |
|---|---|
| Phạm vi lưu trữ | RL 1–47382 từ 24/11/2026 10:29:25 UTC (17:29:25 +07:00) đến 15/12/2026 06:27:44 UTC (13:27:44 +07:00) |
| Mẫu chính | `req-4d5ea42e39394b118359da0e4819bfb6` (RL 47074, ATT 58841, diagnostic 142869), RL 47101 và 47121 |
| Phiên | `session-e6775dcb-2364-447a-8e79-0827a4b48b24`, `cli-dsh` / `tpl-dsh`, cấu hình r127 |
| Tuyến | `prov-beatapi-free` / `BEA-1` / `deepseek-v4.1-flash-free` tại bước 4, `td-2` tại bước 22 |
| Chẩn đoán | `DEBUG NH_GATE_BLOCKED_LEG`, cả ba request kết thúc HTTP 200 `recovered` |
| Phiên bản | Mã nguồn tra cứu 0.8.18. Log lịch sử trải qua nhiều phiên bản |
| Phán quyết | `CLIENT_INBOUND_ISSUE` — trần đầu ra client yêu cầu vượt ngưỡng cấu hình của tuyến |

## 1. Tóm tắt kết luận

Đỉnh của 46.237 request có `output_tokens > 0` là **36.630 token** tại RL 43199 trên `td-2`. Cả 46.237 số đo khớp với đúng một lần gửi có đầu ra dương trên mỗi request. Sáu lần BEA-1 trả HTTP 200 đạt tối đa **230 token**. Ba request bị chặn bởi `Max output 512000 > 393216` hoàn tất qua `td-2` với tối đa **816 token**.

## 2. Lệnh tái hiện và truy vấn kiểm chứng

Từ thư mục gốc, chốt `id <= 47382` để loại các dòng phát sinh sau khi đo. Phân vị dùng thứ hạng `ceil(p × n)` trên mẫu dương.

```powershell
@'
from app.config import get_settings
from pathlib import Path
import math, sqlite3
db = sqlite3.connect(Path(get_settings().db_path).resolve().as_uri() + '?mode=ro', uri=True)
db.execute('PRAGMA query_only=ON')
db.execute('BEGIN')
rows = list(db.execute('''SELECT id,client_id,leg_id,output_tokens,session_id,status_code
    FROM request_logs WHERE id<=47382 ORDER BY output_tokens,id'''))
sid = next(r[4] for r in rows if r[0] == 47074)
for name, group in [('all', rows), ('DSH', [r for r in rows if r[1]=='cli-dsh']),
                    ('BEA-1', [r for r in rows if r[2]=='BEA-1']),
                    ('session', [r for r in rows if r[4]==sid])]:
    values = [r[3] for r in group if r[3]>0 and r[5]==200]
    print(name, len(group), len(values), [values[math.ceil(p*len(values)/1000)-1]
          for p in (500,950,990,999,1000)] if values else [],
          [sum(x>t for x in values) for t in (8192,16384,32768,65536)])
print(db.execute('''SELECT count(*),count(distinct l.id),sum(a.output_tokens=l.output_tokens
    AND a.leg_id=l.leg_id AND a.status_code=200 AND a.attempt_kind='upstream_call')
    FROM request_attempts a JOIN request_logs l ON l.id=a.request_log_id
    WHERE l.id<=47382 AND a.output_tokens>0''').fetchone())
for row in db.execute('''SELECT l.id,datetime(l.timestamp,'unixepoch'),a.id,a.attempt_no,
    a.attempt_kind,a.leg_id,a.status_code,a.gate_reason,a.output_tokens,l.leg_id,l.output_tokens
    FROM request_logs l JOIN request_attempts a ON a.request_log_id=l.id
    WHERE l.id<=47382 AND (l.id=43199 OR a.leg_id='BEA-1' OR (a.status_code=200 AND l.id IN
    (SELECT request_log_id FROM request_attempts WHERE leg_id='BEA-1'
     AND gate_reason='Max output 512000 > 393216'))) ORDER BY l.id,a.attempt_no'''):
    print(row)
db.close()
'@ | C:\Python314\python.exe -B -X utf8 -
```

## 3. Số liệu thực đo và chuỗi lân cận

| Mẫu có đầu ra dương | Số request | Trung vị | P95 | P99 | P99,9 | Cao nhất |
|---|---:|---:|---:|---:|---:|---:|
| Toàn bộ | 46.237 | 235 | 1.716 | 3.789 | 9.037 | 36.630 |
| `cli-dsh` | 25.290 | 265 | 1.996 | 4.175 | 8.987 | 36.630 |

Có 68 request vượt 8.192 token, 9 vượt 16.384, 1 vượt 32.768 và 0 vượt 65.536. Loại 1.145 dòng ghi 0, gồm 5 dòng HTTP 200. Sáu đầu ra của BEA-1 theo thời gian là 11, 1, 1, 12, 2 và 230 token. Có thêm một lần gọi BEA-1 nhận 429 và ba lần bị chặn tại Router.

| RL ngày 15/12/2026 | UTC | +07:00 | Bước 4 trên BEA-1 | Tuyến hoàn tất | Token đầu ra |
|---|---|---|---|---|---:|
| 47058 | 06:04:40 | 13:04:40 | HTTP 200 | BEA-1 | 230 |
| 47074 | 06:05:11 | 13:05:11 | Chặn, ATT 58841 | td-2 | 473 |
| 47101 | 06:06:17 | 13:06:17 | Chặn, ATT 58889 | td-2 | 816 |
| 47121 | 06:06:49 | 13:06:49 | Chặn, ATT 58930 | td-2 | 242 |

Phiên có 19 request, 18 có số đo dương, đỉnh 3.248 trên XING-8 tại RL 47259. Trong cửa sổ tối đa 10 dòng mỗi phía quanh RL 47074, có 2 trước và 10 sau cùng phiên. Tỷ lệ cache theo token là 813.464 / 1.393.997 (58,35%), 2 prefix, 9 `provider_request_id` khác nhau trên 9 giá trị có mặt, độ trễ 2.478–354.905 ms, drift 0. Bảng trên liệt kê đủ 4 request có bước BEA-1 trong phiên. Hai request cùng phiên kết thúc trên td-2 còn lại có cùng prefix, cache 166.936 / 200.122, thiếu ID từ provider.

Đỉnh toàn hệ thống thuộc `req-a2990717936e4399ad30fe2fabc5a053` (RL 43199, 13/12/2026 16:12:31 UTC, 23:12:31 +07:00). ATT 54013 trên XING-8 nhận 429, đầu ra 0. ATT 54014 trên td-2 (`deepseek-v4.1-flash`) trả 200 với 36.630 token. Trong 8 dòng trước và 10 dòng sau cùng phiên và cùng td-2, đỉnh là 9.774, cache 1.049.344 / 1.176.211 (89,21%), 4 prefix, độ trễ 5.896–93.868 ms, drift 0, thiếu `provider_request_id`.

## 4. Cơ chế ghi nhận

[Bộ phân loại](../../../app/atoms/L2_domain/request_classifier/atom.py#L124-L136) đọc trần yêu cầu. [Cổng định tuyến](../../../app/atoms/L2_domain/capability_and_gate/atom.py#L137-L141) so sánh với `allow_output_up_to` trước khi gửi. [Bộ tính token](../../../app/atoms/L2_domain/billing_pricing_resolver/atom.py#L152-L164) lấy `output_tokens` từ usage và [bộ tổng hợp](../../../app/atoms/L2_domain/billing_and_cost/atom.py#L94-L130) cộng theo lần thử. Không cộng thêm `reasoning_tokens`.

RL 43199 có `tap_mode=False` ở diagnostic 122253. Wire 122255 kết thúc bằng `response.function_call_arguments.done`, `response.output_item.done`, `response.completed` ở cả hai phía. Ba diagnostic chặn BEA-1 (142869, 143028, 143154) đi trước Wire của td-2 (142893, 143054, 143178). Cả ba Wire có `response.completed` và drift 0. Cổng chặn chạy trước cả hai chế độ dịch stream.

## 5. Nhận định SAI → Sự thật ĐÚNG

Gán 512.000 token cho lượng đã sinh sẽ phóng đại đầu ra. Con số đó đến từ yêu cầu. Mỗi bước bị chặn ghi 0 ms và 0 token. Phản hồi cuối của ba request thuộc td-2.

## 6. Phán quyết và hành động

- **Làm ngay** — Dùng `output_tokens` của lần gửi hoàn tất để đọc lịch sử. Chỉ truy vấn, giữ nguyên cache và cả hai chế độ `tap_mode`.
- **Tùy chọn tối ưu** — Nếu cần chọn trần client, 65.536 bao phủ mẫu đã đo. Kiểm tra giới hạn của model và cửa sổ ngữ cảnh trước khi áp dụng. Thay đổi trần có thể đổi tuyến đủ điều kiện và ảnh hưởng cache ở cả hai chế độ.
- **Giữ nguyên theo thiết kế** — Giữ cổng và cách chọn key. Ba lần bị chặn phản ánh chênh lệch cấu hình đầu vào với tuyến, chưa có bằng chứng lỗi dịch stream.

## 7. Điều kiện dừng

Dừng ở số đo lịch sử. Đo lại khi có đầu ra vượt ngưỡng dự kiến, dấu hiệu cắt câu trả lời hoặc nhiều lần gửi trong một request cùng ghi usage dương.

## 8. Chưa làm / Chưa verify

Mẫu BEA-1 còn nhỏ. Chưa xác minh giới hạn chính thức của BeatAPI, số token văn bản hiển thị riêng hoặc usage của những dòng ghi 0. Không phát lại request, không sửa cấu hình hoặc DB live.

## 9. Kiểm chứng chéo

`logs show` xác nhận RL 43199 có 36.630 token trên đúng ATT 54014. `logs trace --compact` và `logs diagnostics` cho thấy cảnh báo `sidecar_issuer_mismatch` thuộc XING-8. Đếm lại 46.237 lần gửi có đầu ra dương cho 46.237 request riêng biệt, tất cả khớp số token và tuyến hoàn tất.
