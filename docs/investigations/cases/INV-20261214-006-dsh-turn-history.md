# INV-20261214-006 — DSH nén lịch sử trước RL 45541

## 1. Tóm tắt kết luận

`req-9dbf3783fb704b44ba88efb2bf8da915`, RL 45541, ATT 56933–56934, diagnostics 132917–132921, session `session-a83e6f9d-53d7-4ead-a0a6-3c6095a9e24e`. Ngày 2026-12-14, `cli-dsh` / `tpl-dsh` r100 → KEYRUO-1 (`prov-keyruo-com`, `gpt-6.3-astra`) trả 200 lúc 10:28:13Z / 17:28:13 +07:00. Cả RL 45537, 45539 và 45541 giữ `turn_61_c3a12af4`. DSH ghi lượt 8, bước 33–35. Bổ sung cho [INV-20261214-005](INV-20261214-005-keyruo-session-turns.md), cùng mốc khởi động router 0.8.4.

## 2. Lệnh kiểm chứng

Python 3.14, từ gốc repo trên máy có phiên gốc. Chỉ in số liệu, không in nội dung hội thoại. DSH Desktop lúc tra cứu là `0.3.0-rc.1`.

```powershell
@'
from pathlib import Path
from compression import zstd
import sqlite3, json
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
sid, = c.execute('select session_id from request_logs where id=45541').fetchone()
p = Path.home()/'.dsh'/'sessions'/'--D-Code-nh-router--'/sid/'session.v4.jsonl.zstd'
with zstd.open(p,'rb') as f:
    events = [json.loads(line) for line in f][1:]
for e in events:
    d = e['data']
    if e['seq'] in (345,346,1195,1196,1631):
        print(e['seq'],e['time'],d.get('turn'),d.get('step'),d.get('name'),d.get('message',{}).get('isError'))
rows = []
for i,t,tid in c.execute('select id,timestamp,turn_id from request_logs where session_id=? and status_code=200 and id<=45541 order by id',(sid,)):
    w, = c.execute("select wire_shape_json from diagnostic_events indexed by idx_diag_log_fk where request_log_id=? and event_code='NH_WIRE_TRACE'",(i,)).fetchone()
    s = json.loads(w)['stages']
    r = s['client_req']
    rows.append((i,tid,r['input_item_count'],r['tool_count'],s['upstream_req']['input_item_count']))
    if r['input_item_count']==2:
        print(i,[(e['type'],round(e['time']-1000*t)) for e in events if abs(e['time']-1000*t)<100 and e['type'] in ('session/title','plugin:timeline/report')])
for group in (rows,[r for r in rows if r[3]==113]):
    print(len(group),[(a[0],b[0]) for a,b in zip(group,group[1:]) if a[2]>b[2]])
print(rows[-3:])
'@ | C:\Python314\python.exe -
```

## 3. Số liệu thực đo

Trong 132 request trả HTTP 200, có 117 request khai báo 113 công cụ và 15 request không khai báo công cụ. Trong nhóm 117 request, 38 request hoàn tất trước lần nén đầu tiên, 79 request còn lại tính từ RL 44881 đến hết RL 45541. Số 79 chỉ đếm request trong nhóm này, chưa cho biết số lượt mà KEYRUO-1 tính.

| Ngày 14/12, UTC / +07:00 | RL | Sự kiện DSH | Mục `input` | Số trong `turn_id` |
|---|---|---|---|---|
| 05:30:22Z / 12:30:22 | 44880 → 44881 | Lượt 3 bước 5 → 6, `compress` seq 345–346 thành công, ước tính tiết kiệm 104.661 token | 188 → 56 | 13 → 7 |
| 08:24:35Z / 15:24:35 | 45228 → 45232 | Lượt 8 bước 2 → 3, `compress` seq 1195–1196 thành công, ước tính tiết kiệm 13.413 token | 591 → 541 | 44 → 47 |
| 10:28:13Z / 17:28:13 | 45539 → 45541 | Lượt 8 bước 34 → 35, năm lệnh tra cứu và kết quả | 848 → 860 | 61 → 61 |

Theo thứ tự RL của các phản hồi 200, `input` giảm 12 lần. Xét riêng 117 request có 113 công cụ thì chỉ còn hai lần trong bảng. Tám request có đúng hai mục và không có công cụ khớp trong 24–77 ms với năm `session/title` và ba `plugin:timeline/report`. Có request chạy đồng thời, ví dụ RL 44889 khởi chạy trước RL 44887 nhưng hoàn thành sau.

Mười mẫu trước RL 45541 cùng phiên và leg đều 200, prefix `bc257739…`, không có mẫu sau. Chi tiết latency, provider request ID và hai chế độ SSE xem [hồ sơ trước](INV-20261214-005-keyruo-session-turns.md). RL 45541 ghi 368.000/372.921 token cache, khớp seq 1631 sau 168 ms, `response.completed`, drift 0.

## 4. Cơ chế

[inbound_session_freeze](../../../app/atoms/L3_protocol_bridge/inbound_session_freeze/atom.py#L193-L243) lấy số mục user sau lọc và hash mục cuối cho `payload:user_turn`. Cả 132 mẫu đều dùng nguồn này và `header:x-session-id`. Số mục client và upstream bằng nhau ở cả 132 mẫu. Một lần nén có thể thay đổi số mục user được nhận diện. Giá trị này độc lập với số lượt DSH và số phản hồi provider tính.

## 5. Nhận định SAI → Sự thật ĐÚNG

Diễn giải 12 lần giảm số mục là 12 lần nén hay hoàn lượt sẽ sai. DSH ghi hai lần nén thành công. Chỉ lần đầu đi kèm nhãn turn giảm. Các request phụ có thể mang nhãn `turn_1` giữa hai bước của cùng cuộc hội thoại.

## 6. Phán quyết và khuyến nghị

`CLIENT_INBOUND_ISSUE` theo nguồn thay đổi lịch sử phía client. Đây là hành vi bình thường. Cả ba hướng dưới đây giữ nguyên prefix và áp dụng như nhau trước `tap_mode=False/True`.

- **Làm ngay** khi đọc Logs, đối chiếu `turn_source` và `tool_count`.
- **Tùy chọn** đối chiếu thêm `step/start` và `assistant/message` theo thời gian nếu có nhiều request đồng thời.
- **Giữ nguyên** routing và key. Không có bằng chứng lỗi dịch SSE.

## 7. Điều kiện dừng

Hai mốc giảm độ dài của nhóm 113 công cụ khớp hai kết quả `compress`. Mở lại nếu độ dài giảm riêng ở phía upstream hoặc có bằng chứng bộ đếm của provider thay đổi tại RL 45541.

## 8. Chưa làm / Chưa verify

Không xác định được số lượt KEYRUO-1 tính sau nén, không quy mọi dao động một đơn vị của nhãn turn cho nén. Không gửi lại request, không sửa dữ liệu live.

## 9. Kiểm chứng ngoại tuyến

`C:\Python314\python.exe -m pytest -q tests/test_design_spec.py` kiểm tra tính đồng bộ tài liệu.
