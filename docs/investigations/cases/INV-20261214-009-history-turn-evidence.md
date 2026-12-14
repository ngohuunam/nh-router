# INV-20261214-009 — Thiếu số đo H tại hai mốc nén DSH

## 1. Tóm tắt kết luận

Ngày 2026-12-14, đối chiếu hai mốc `compress` của [INV-20261214-006](INV-20261214-006-dsh-turn-history.md) trong session `session-a83e6f9d-53d7-4ead-a0a6-3c6095a9e24e`, `cli-dsh` → XING-8, OpenAI Responses. Bốn request đều kết thúc 200 trên bản 0.8.4. Chưa phân định được cách upstream đếm lượt sau nén.

Lần `NH_SYS_STARTUP` gần nhất ghi 0.8.12 lúc 13:43:20Z / 20:43:20 +07:00. Từ RL 45742 đến 45817 có 76 request Responses, 65 lần `upstream_call` đích Responses. Trong 81.371 diagnostic còn lưu đến ID 134363 lúc 14:14:36Z / 21:14:36 +07:00, không có `NH_HISTORY_TURNS`. Kiểm tra lại đến ID 134376 vẫn chưa có. Mã nguồn 0.8.13 đã có phép đo.

## 2. Lệnh kiểm chứng

Chạy từ gốc repo. Truy vấn cuối dùng lại được khi có log mới. Chọn cặp RL theo mốc nén phía client rồi đối chiếu từng lần gửi, kể cả lần lỗi trước retry.

```powershell
@'
import re, sqlite3
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
def show(sql, args=()):
    for row in c.execute(sql, args):
        print(*row)
for ts, msg in c.execute("SELECT ts_utc,message_redacted FROM system_events WHERE event_code='NH_SYS_STARTUP' ORDER BY id DESC LIMIT 2"):
    print(ts, re.findall(r'\b\d+\.\d+\.\d+\b', msg))
show("SELECT count(*),count(*) FILTER (WHERE event_code='NH_HISTORY_TURNS') FROM diagnostic_events WHERE id<=134363")
show("SELECT count(*),max(id) FROM diagnostic_events WHERE event_code='NH_HISTORY_TURNS'")
show("""SELECT count(DISTINCT r.id),count(a.id) FROM request_logs r LEFT JOIN request_attempts a
 ON a.request_log_id=r.id AND a.attempt_kind='upstream_call' AND a.dst_proto='openai_responses'
 WHERE r.id BETWEEN 45742 AND 45817 AND r.src_proto='openai_responses'""")
show("""SELECT count(*),count(json_type(wire_shape_json,'$.stages.upstream_req.item_types.compaction'))
 FROM diagnostic_events WHERE id<=134363 AND event_code='NH_WIRE_TRACE'
 AND json_extract(wire_shape_json,'$.stages.upstream_req.protocol')='openai_responses'""")
show("""SELECT r.id,datetime(r.timestamp,'unixepoch'),a.id,a.status_code,r.prior_session_turns,
 json_extract(d.wire_shape_json,'$.stages.upstream_req.item_types'),r.cached_tokens,r.input_tokens,
 substr(r.prefix_hash,1,8),r.drift_count FROM request_logs r JOIN request_attempts a ON a.request_log_id=r.id
 JOIN diagnostic_events d ON d.request_log_id=r.id AND d.event_code='NH_WIRE_TRACE'
 WHERE r.id IN (44880,44881,45228,45232) ORDER BY a.id""")
for target in (44880,45228):
    sid,leg = c.execute('SELECT session_id,leg_id FROM request_logs WHERE id=?',(target,)).fetchone()
    for op,order,n in [('<','DESC',10),('>=','ASC',11)]:
        show(f'''SELECT id,status_code,cached_tokens,input_tokens,round(latency_ms),substr(prefix_hash,1,8),
          nullif(provider_request_id,'') IS NOT NULL,drift_count FROM request_logs
          WHERE session_id=? AND leg_id=? AND id {op} ? AND id<=45817 ORDER BY id {order} LIMIT {n}''',(sid,leg,target))
show("""SELECT r.id,a.attempt_no,a.leg_id,a.status_code,json_extract(nullif(a.error_wire_shape_json,''),'$.error_code'),
 json_extract(d.context_json,'$.history_model_turns'),json_extract(d.context_json,'$.confidence'),
 json_extract(d.context_json,'$.reason') FROM diagnostic_events d
 JOIN request_logs r ON r.id=d.request_log_id AND r.request_id=d.request_id
 JOIN request_attempts a ON a.request_log_id=r.id AND a.attempt_no=d.attempt_no
 WHERE d.event_code='NH_HISTORY_TURNS' AND json_extract(d.context_json,'$.stage')='upstream_req'
 AND json_extract(d.context_json,'$.rule_version')=1 AND a.attempt_kind='upstream_call'
 ORDER BY r.id,a.attempt_no""")
c.close()
'@ | C:\Python314\python.exe -
```

## 3. Số liệu thực đo và chuỗi lân cận

| RL | UTC / +07:00 | ATT và HTTP upstream | Item upstream | Cache / input | Prefix |
|---|---|---|---:|---:|---|
| 44880 | 05:30:22 / 12:30:22 | 56207 · 200 | 188 | 169714 / 169717 | `48dc7108` |
| 44881 | 05:33:49 / 12:33:49 | 56208 · 200 | 56 | 0 / 60165 | `bc257739` |
| 45228 | 08:24:34 / 15:24:34 | 56567 · 502 → 56568 · 200 | 591 | 265959 / 265962 | `bc257739` |
| 45232 | 08:25:59 / 15:25:59 | 56572 · 200 | 541 | 32512 / 462781 | `bc257739` |

Wire và usage trong bảng ở cấp request. Cửa sổ ±10 cùng session và leg quanh RL 44880 có 21 mẫu, 16 HTTP 200, 21 ID upstream khác nhau, latency 6.387–335.626 ms, cache 1.345.150/2.091.228 token. Quanh RL 45228 có 10 mẫu trước và 6 sau, tính cả mốc có 8/17 HTTP 200, 16 ID upstream khác nhau, latency 3.359–605.123 ms, cache 1.448.807/2.469.193 token. Các cửa sổ gồm cả request phụ.

## 4. Cơ chế và giới hạn dữ liệu

Trong 15.209 `NH_WIRE_TRACE` có `upstream_req.protocol=openai_responses` đến ID 134363, không có khóa `compaction` trong `upstream_req.item_types`. DSH có thể nén mà không để lại loại item này. [Bộ đếm](../../../app/atoms/L3_protocol_bridge/inbound_history_turns/atom.py#L87-L125) cần thứ tự và role. [Phép đo](../../../app/atoms/L3_protocol_bridge/history_turn_diagnostics/atom.py#L32-L68) đánh dấu `estimated` khi gặp `compaction` hoặc nhiều message trợ lý trong cùng cụm. Trường `reason` chỉ lưu một lý do. `compaction` có thể che `multiple_messages`.

Ở bốn RL, `tap_mode=False`, drift 0 và timeline phía client kết thúc bằng `response.completed`. Riêng RL 44880, mẫu cuối phía upstream là `response.reasoning_summary_text.delta`. Đối chứng `tap_mode=True` RL 45207 ở phiên khác có `response.completed` phía upstream, drift 0. Không suy ra H từ frame SSE. [Phép đo trước gửi](../../../app/atoms/L3_protocol_bridge/upstream_http_probe/atom.py#L188-L195) diễn ra trước khi trừ ngân sách nên cần kiểm tra kết quả thực tế của từng attempt.

## 5. Nhận định SAI → Sự thật ĐÚNG

Không thể lấy số mục giảm hoặc `prior_session_turns=0` trên cả bốn RL làm bằng chứng H đã giảm về 0. [Bridge](../../../app/atoms/L3_protocol_bridge/stream_and_response_bridge/atom.py#L92-L96) lấy phần bù của bộ đếm session. Hai lịch sử có cùng thống kê Wire có thể cho H khác nhau (§9). HTTP 200 chỉ xác nhận kết quả của request đó.

## 6. Phán quyết và khuyến nghị

**Chưa phân định quy tắc upstream.** Các khuyến nghị chỉ dùng metadata, giữ prefix, áp dụng như nhau cho `tap_mode=False/True`.

- **Làm ngay** — Giữ [kế hoạch](../../backend/HISTORY-TURN-POOL.md) ở chế độ chỉ đo. Dùng truy vấn §2 với log có `NH_HISTORY_TURNS`.
- **Tùy chọn tối ưu** — Khi đủ mẫu, tách theo leg, chế độ JSON/live/buffered, `confidence` và `reason`. So mã có cấu trúc `session_turn_limit_exceeded` với H của đúng lần gửi.
- **Giữ nguyên theo thiết kế** — Duy trì giới hạn `turn` và `session`, issuer và cặp leg/key. Không thêm chặn theo H ước tính.

## 7. Điều kiện dừng

Thiếu H ở cả hai mốc. Tiếp tục khi có cặp cùng nhánh với mốc nén xác nhận độc lập, có `upstream_req` và kết quả từng lần gửi trước và sau. Kiểm tra riêng `compaction` và `multiple_messages`. Loại `gate_blocked` khỏi tập kết quả upstream.

## 8. Chưa làm / Chưa verify

Chưa xác nhận số đếm hay ngưỡng của từng provider. Không gửi thử đến nhà cung cấp, triển khai bản mới, khởi động lại router hoặc chỉnh DB và catalog. Không lưu nội dung hội thoại.

## 9. Kiểm chứng ngoại tuyến

`C:\Python314\python.exe -m pytest -q tests/atoms/test_L3_history_turn_diagnostics.py tests/integration/test_history_turn_diagnostics.py` đạt 24/24. Thử thêm bằng `ProtocolExchange`, SQLite tạm và `MockTransport` trên JSON, live SSE và buffered. Mỗi chế độ dùng cùng ba đầu vào giả lập, trong đó U là user và A là assistant.

| Thứ tự | Wire `item_types` | Kết quả ghép §2 |
|---|---|---|
| U A U A U | `message=5` | H=2 `observed` ở cả lần 400 `upstream_error` giả lập và retry 200 |
| U A A U U | `message=5` | H=1 `estimated`, `multiple_messages`, 200 |
| `compaction` U A U | `compaction=1`, `message=3` | H=1 `estimated`, `compaction`, 200 |

Các phản hồi giả lập xác minh phép ghép và cách router đếm. Chúng không cung cấp số đếm nội bộ của upstream.
