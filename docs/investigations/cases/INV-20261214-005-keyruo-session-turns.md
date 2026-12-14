# INV-20261214-005 — KEYRUO-1 báo 100 lượt trong một hội thoại

| Trường | Phiên bị từ chối | Phiên đối chứng |
|---|---|---|
| Request | `req-f1e97c6e5cfc4a3dab31c30fd0d6459c` | `req-9dbf3783fb704b44ba88efb2bf8da915` |
| Hoàn tất ngày 2026-12-14, UTC / +07:00 | 10:42:02Z / 17:42:02 | 10:28:13Z / 17:28:13 |
| RL / ATT / diagnostics | 45550 / 56946–56947 / 132964–132971 | 45541 / 56933–56934 / 132917–132921 |
| Session | `session-419e6662-adde-4973-8745-f4476d14074e` | `session-a83e6f9d-53d7-4ead-a0a6-3c6095a9e24e` |
| Turn | `turn_65_6f176dbf` | `turn_61_c3a12af4` |
| KEYRUO-1 | 400, WARNING `NH_TURN_LIMIT_REACTIVE`, kết quả router 502 | 200, `response.completed` |

Cả hai đi từ `cli-dsh` qua `tpl-dsh` r100, OpenAI Responses, `prov-keyruo-com` / `KEYRUO-1`, `gpt-6.3-astra`. `NH_SYS_STARTUP` gần nhất trước sự cố ghi 0.8.4 lúc 2026-12-13 16:07:09Z / 23:07:09 +07:00. Mã nguồn lúc điều tra là 0.8.12.

## 1. Tóm tắt kết luận

ATT 56947 nhận HTTP 400 `session_turn_limit_exceeded` với thông báo “This conversation has reached 100 model turns.” Cùng phiên, XING-8 đã nhận lỗi này ở RL 45543 và KEYRUO-1 nhận ngay lần đầu ở RL 45544. Đổi tuyến vẫn mang theo lịch sử dài. ATT 56934 dùng cùng key ở hội thoại khác và thành công.

## 2. Lệnh tái hiện và truy vấn kiểm chứng

Chạy từ gốc repo. Mốc dữ liệu RL 45576. Chỉ xuất metadata và mã lỗi.

```powershell
@'
import sqlite3, json
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
def report(sql, *args):
    for row in c.execute(sql, args):
        print(*row)
report('''select request_log_id,id,leg_id,attempt_kind,gate_reason,status_code,error_code,
 json_extract(error_wire_shape_json,'$.error_code'),script_action,
 instr(error_message,'100 model turns')>0 from request_attempts
 where request_log_id in (45541,45543,45544,45545,45550,45553) order by id''')
report('''select count(*),count(distinct nullif(key_fingerprint,'')),
 count(distinct nullif(provider_request_id,'')) from request_attempts where id in (56934,56947)''')
report('''select request_log_id,leg_id,event_code,json_extract(context_json,'$.limit_scope'),
 json_extract(context_json,'$.skipped_candidate_reason'),json_extract(context_json,'$.tap_mode'),
 json_extract(wire_shape_json,'$.stages.upstream_res.timeline[#-1].ev')
 from diagnostic_events indexed by idx_diag_log_fk where request_log_id in
 (45207,45541,45543,45544,45550) order by id''')
for table,field,value in [('providers','id','prov-keyruo-com'),('legs','id','KEYRUO-1'),('leg_credentials','leg_id','KEYRUO-1')]:
    report(f'select max_requests_per_turn,allow_requests_per_turn,turn_limit_scope from {table} where {field}=?',value)
for target in (45541,45550):
    sid, = c.execute('select session_id from request_logs where id=?',(target,)).fetchone()
    report('select leg_id,count(*) from request_logs where session_id=? and id<? and status_code between 200 and 299 group by leg_id',sid,target)
    sizes = [r[0] for r in c.execute('''select (select json_extract(wire_shape_json,'$.stages.client_req.input_item_count')
      from diagnostic_events indexed by idx_diag_log_fk where request_log_id=r.id and event_code='NH_WIRE_TRACE')
      from request_logs r where session_id=? and id<=? and status_code=200 order by id''',(sid,target))]
    print(target,len(sizes),sizes.count(2),sum(b<a for a,b in zip(sizes,sizes[1:])))
    for cond,args in [('session_id=?',(sid,)),("leg_id='KEYRUO-1'",()),("session_id=? and leg_id='KEYRUO-1'",(sid,))]:
        for op,order,n in [('<','desc',10),('>=','asc',11)]:
            report(f'''select id,leg_id,status_code,cached_tokens,input_tokens,round(latency_ms),substr(prefix_hash,1,8),
            nullif(provider_request_id,'') is not null,drift_count from request_logs where {cond}
            and id {op} ? and id<=45576 order by id {order} limit {n}''',*args,target)
report("select status_code,count(*) from request_attempts where leg_id='KEYRUO-1' and attempt_kind='upstream_call' and request_log_id<=45576 group by status_code")
report("select ts_utc,message_redacted from system_events where event_code='NH_SYS_STARTUP' and ts_utc<'2026-12-14T10:43:00Z' order by id desc limit 1")
'@ | C:\Python314\python.exe -
```

## 3. Số liệu thực đo và chuỗi lân cận

| RL | Diễn biến |
|---|---|
| 45541 | XING-8 bị chặn trước gửi ở 104/105, xoay ở 104. KEYRUO-1 trả 200 trong 161.504 ms, toàn request 162.195 ms. Cache 368.000/372.921 = 98,68% |
| 45542 → 45543 | Phiên còn lại đạt lần 200 thứ 100 trên XING-8 rồi nhận HTTP 400 ở ATT 56936. Số mục input từ 879 lên 883 |
| 45544 → 45545 | Cùng turn 63. KEYRUO-1 nhận đúng lỗi đó với 883 mục, sau đó bị gate trong lượt này. Request tiếp theo đi td-2 thành công |
| 45550 → 45553 | Turn 65. KEYRUO-1 lại được gửi, 891 mục client và 889 mục upstream. ATT 56947 mất 226.063 ms, toàn request 226.805 ms. Không có usage để tính cache. Request kế tiếp cùng turn bỏ qua KEYRUO-1 rồi td-2 trả 200 |

Trước RL 45541 có 131 kết quả 200, gồm 104 XING-8 và 27 KEYRUO-1. Trong 132 mẫu tính cả RL 45541, độ dài `input` phía client giảm 12 lần, 8 mẫu chỉ có 2 mục. Ví dụ RL 44880 → 44881 chuyển từ 188 xuống 56 mục và đổi prefix. Trước RL 45550 có 101 kết quả 200, gồm 100 XING-8 và một td-2. Độ dài `input` của chuỗi này không giảm lần nào. Các số đo cho thấy tổng request chung session không thể thay thế số lượt trong lịch sử từng hội thoại.

- Tra ±10 theo session và theo leg. Phiên RL 45541 có 10 trước, 0 sau, đều trên KEYRUO-1, prefix `bc257739…`, 11/11 trả 200, drift 0. Mười mẫu trước có cache 3.238.144/3.658.441, latency 111.328–189.290 ms. RL 45539 báo 0 cache vẫn thành công.
- Phiên RL 45550 có 10 trước, 7 sau, drift 0. Chỉ hai dòng kết thúc trên KEYRUO-1 là RL 45544 và 45550, prefix `7d1d32fe…`. Sáu lần 503 sau RL 45553 có gate riêng `Context 514722 > 512000` ở KEYRUO-1. Cửa sổ riêng theo leg cho RL 45550 có 10 trước, 0 sau. Từ RL 45513 đến 45576 có 13 lần gửi KEYRUO-1, một fingerprint, 13 `provider_request_id` khác nhau.
- Toàn bộ KEYRUO-1 đến mốc trên có 38 lần gửi, 33 HTTP 200, hai HTTP 400 `turn_limit_reached`, mỗi mã 502/503/504 một lần. Tám gate không gửi.

## 4. Truy vết mã nguồn và cơ chế

`L2_domain/turn_limit_policy/atom.py` dòng 16–60 nhận diện `turn_limit` trong mã gốc. Dòng 162–172 chọn phạm vi phản ứng theo catalog. Cả provider, leg và credential của KEYRUO-1 đều để trống max/allow, mặc định scope `turn`. `L3_protocol_bridge/upstream_attempt_io/atom.py` dòng 216–250 đánh dấu `credential/turn` sau HTTP 400, khớp sự kiện 132967. `L1_persistence/turn_usage_tracker/atom.py` dòng 158, 217–237 lưu theo session và turn. Dấu chặn turn 63 không áp dụng cho turn 65. XING-8 có dấu `provider/session` từ RL 45543.

`L3_protocol_bridge/stream_and_response_bridge/atom.py` dòng 92–96 và `L1_persistence/turn_session_tracker/atom.py` dòng 92–94 cho thấy `prior_session_turns` là phần bù lịch sử. Giá trị 2 và 0 không cho biết tổng số lượt upstream. Responses gom các mục assistant liên tiếp theo `L3_protocol_bridge/inbound_history_turns/atom.py` dòng 99–125.

RL 45550 ghi `next_leg` nhưng sự kiện 132968–132969 bỏ qua td-2 và FAN-5 vì `issuer_mismatch`, chỉ một lần gửi. Router kết thúc 502 sau 15 heartbeat. `stream_started=false`, chưa có nội dung mô hình để `PreCommitSseShield`, `StreamEmitter` hay `tap_passthrough` xử lý. Đối chứng `tap_mode=False` RL 45541 và `True` RL 45207 đều có `response.completed` phía upstream, không thấy anomaly về `sequence_number` ở hai phía.

## 5. Nhận định SAI → Sự thật ĐÚNG

“KEYRUO-1 đã dùng hết 100 lượt của key.” Phiên bị từ chối có 0 lần KEYRUO-1 thành công trước RL 45550. Upstream nói rõ giới hạn theo hội thoại. Phạm vi `credential/turn` mô tả cách router ghi nhớ sau lỗi. Số 61/65 trong `turn_id` cũng không đo số lần mô hình trả lời.

## 6. Phán quyết và khuyến nghị

**`UPSTREAM_CAPACITY_OR_POLICY_LIMIT`**. Chỉ ghi hồ sơ. Các hướng dưới đây áp dụng cho cả hai `tap_mode` trước xử lý SSE.

- **Làm ngay** nếu gặp lại, tóm tắt phần cần giữ và mở hội thoại mới ở client. Lịch sử mới đổi prefix nên có thể mất cache cũ.
- **Tùy chọn tối ưu** với `turn_limit_policy`, cân nhắc nhận diện riêng `session_turn_limit_exceeded` kèm tín hiệu lịch sử đã rút gọn trước khi mở lại. Cần kiểm thử tránh đổi tuyến sớm và mất cache.
- **Giữ nguyên theo thiết kế** đối với key và bảo vệ issuer. Giữ cache trên phiên khỏe, tránh khóa key toàn cục hoặc chuyển dữ liệu mã hóa sang issuer khác.

## 7. Điều kiện dừng

Đã xác minh cùng mã và thông báo ở ATT 56936, 56938, 56947. Mở lại nếu router ghi `turn_limit` khi thiếu bằng chứng upstream, hoặc có số đếm từ nhà cung cấp cho thấy cùng lịch sử được xử lý khác nhau.

## 8. Chưa làm / Chưa verify

Không có số đếm nội bộ của nhà cung cấp cho RL 45541. Chưa thể xác định cách đếm, việc rút gọn hay phân nhánh cụ thể hoặc hai provider có dùng chung backend. Không gửi thử, không đọc nội dung prompt, không đổi DB, catalog, mã nguồn hay tiến trình live.

## 9. Kiểm chứng ngoại tuyến

Kiểm tra đồng bộ hồ sơ và chỉ mục bằng `C:\Python314\python.exe -m pytest -q tests/test_design_spec.py`.
