# INV-20261214-008 — ZCode bị chặn khi tuyến đầu đã tắt vẫn quyết định issuer

| Trường | Giá trị |
|---|---|
| Ngày | 14/12/2026, 13:43:50–13:57:09 UTC (20:43:50–20:57:09 UTC+7) |
| Request | `req-01ba881c0d314d63b2e1930cddc24c42` (RL 45746, DE 133919–133925, không có lần gửi upstream) |
| Phiên / lượt | `498c688b-5044-4b3e-8740-da9a38b88291` / `turn_4_6f2530e1` |
| Phạm vi | `cli-zcode` / `tpl-zcode` r104–106, OpenAI Responses, `/health` 0.8.12 khi kiểm tra |
| Phán quyết | `ROUTER_OR_BRIDGE_BUG` — kiểm tra gán issuer cho tuyến đang tắt |

## 1. Tóm tắt kết luận

Năm HTTP 400 `replay_blocked` trên ba phiên. `XING-9` đứng đầu nhưng tắt. `KEYRUO-2`, `td-1` và `FAN-6` đều bị loại vì `issuer_mismatch` trước khi gửi. Mô phỏng tái hiện được quyết định này. Ảnh thiếu ID nên không xác định riêng từng bong bóng chat. Sáu lỗi `cli-dsh` xen giữa có `unsupported_summary`.

## 2. Lệnh kiểm chứng chỉ đọc

```powershell
@'
import sqlite3, json
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
for r in c.execute('''select r.id,r.session_id,r.config_version,r.leg_id,r.status_code,r.cached_tokens,r.input_tokens,
 round(r.latency_ms),substr(r.prefix_hash,1,10),substr(r.provider_request_id,1,8),e.event_code,e.leg_id,
 json_extract(e.context_json,'$.replay_blocked_reason'),json_extract(e.context_json,'$.dispatch_count'),
 json_extract(e.wire_shape_json,'$.stages.client_req.item_types.reasoning'),
 json_extract(e.wire_shape_json,'$.stages.upstream_res.stream_started')
 from request_logs r join diagnostic_events e on e.request_log_id=r.id
 where r.id between 45731 and 45787 and r.client_id='cli-zcode' order by e.id'''): print(r)
for v,j in c.execute('select version,snapshot_json from routing_versions where version between 104 and 106'):
    print(v,[(i.get('leg_id'),i.get('enabled',True)) for t in json.loads(j)['templates'] if t['id']=='tpl-zcode' for i in t['items']])
'@ | C:\Python314\python.exe -
```

## 3. Chuỗi lân cận

| Phiên | RL thành công trước lỗi trên KEYRUO-2 | Cached / input | Độ trễ 200 (ms) | RL 400 (ms) |
|---|---|---|---|---|
| `498c688b…` | 10 từ 45731 đến 45741 | 499968 / 640175 | 20924–61822 | 45742 (70), 45743 (134), 45746 (58) |
| `d2dd3118…` | 6 từ 45747 đến 45756 | 172032 / 257619 | 14404–32867 | 45757 (19) |
| `267a5f5d…` | 6 từ 45771 đến 45785 | 181888 / 271513 | 13895–30353 | 45787 (20) |

Mốc chốt RL 45787. Chưa có request sau lỗi cuối trong từng phiên. Cùng prefix rút gọn `5b85a5718f`. ID provider cuối trước mỗi cụm lần lượt bắt đầu `8d72cd04`, `9f1b229c`, `84dcd560`. Cả năm lỗi thiếu ID provider, usage 0/0, `dispatch_count=0`, `stream_started=false`. Không có frame đến shield, emitter hay tap, không có `sequence_number` để đối chiếu. Hai phiên sau bắt đầu lỗi khi wire ghi một item reasoning. Phiên đầu đã có bảy item ở cả RL 45741 và 45742. Tiến trình pythonw cổng 8000 khởi động 20:43:13 UTC+7 giữa hai lượt này.

## 4. Cơ chế

`routing_candidate_picker/atom.py:197–207` giữ candidate bị chặn với danh sách khả dụng rỗng. `upstream_http_executor/atom.py:70–81` gọi `bind` trước khi lọc. `replay_route/atom.py:96–114` lấy cả `cand.leg.credentials` mà không xét `chain_enabled`. Khi thiếu dữ liệu về nguồn, tuyến đầu còn credential có thể quyết định issuer. `app/config.py:118` chỉ bật dựng lại lịch sử cho `cli-dsh` theo mặc định. `replay_route/atom.py:166–173` từ chối khác issuer. `continuity_route/atom.py:188–193` trả 400 kèm lý do cuối.

## 5. Nhận định SAI → Sự thật ĐÚNG

Tưởng KEYRUO-2 từ chối hoặc hết thời gian. Router chưa gửi đến provider nào. RL 45746 còn 599922 ms. Gửi thêm tin vẫn mang theo lịch sử bị ràng buộc.

## 6. Đề xuất

- **Làm ngay** giữ phiên cũ. Khi cần làm gấp, dùng phiên mới với bàn giao dạng chữ. Cache có thể giảm và lỗi có thể tái diễn.
- **Tùy chọn tối ưu** kiểm thử sửa `ReplayRoute.bind` để ghi nhận đúng nguồn của lịch sử từ tuyến đã phục vụ. Kiểm tra cả trường hợp mất thông tin nguồn. Giữ nguyên cặp tuyến và key khi xác định được.
- **Giữ nguyên theo thiết kế** bảo vệ dữ liệu mã hóa với cả hai chế độ tap. Không tự động chuyển lịch sử không rõ nguồn sang tuyến khác.

## 7. Điều kiện dừng

Dừng trước khi cần gọi provider thật. Kiểm thử hồi quy cần phát hiện cả việc chặn sai nguồn đã biết và chuyển nhầm dữ liệu sang nguồn khác.

## 8. Chưa làm / Chưa verify

Không xác định được nguồn từng phần mã hóa qua metadata. Chưa sửa code, thay cấu hình, restart hay phát lại phiên thật. Không xác nhận được ID của ảnh.

## 9. Kiểm chứng ngoại tuyến

Trong bản vá 0.8.14, 7/12 ca ZCode mới thất bại trước sửa và 12/12 đạt sau sửa. Cả nhóm `replay_route` đạt 36/36. Bộ kiểm thử mở rộng đạt 320 ca Python và 251 ca Web. Router dùng dấu nguồn theo client và phiên, bỏ qua tuyến tắt khi chọn mốc và chỉ khôi phục ZCode mất dấu nguồn trên tuyến phù hợp bằng lịch sử độc lập đã kiểm tra. Không thử bằng phiên thật.

Gọi `ReplayRoute.bind` rồi `context` cho B với hai candidate giả A tắt và B bật, cả hai có credential giả, client `cli-zcode`, không sidecar. Input thường qua cả khi có và thiếu A. Input có `encrypted_content` giả trả `issuer_mismatch` khi A đứng đầu và qua bước `context` khi chỉ có B. Đối chứng này chỉ kiểm tra quyết định cục bộ, không chứng minh B giải mã được lịch sử thật.
