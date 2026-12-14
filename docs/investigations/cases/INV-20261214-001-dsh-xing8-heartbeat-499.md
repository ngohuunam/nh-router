# INV-20261214-001 — DSH ngắt trước nội dung đầu tiên sau 19 heartbeat trên XING-8

| Trường | Giá trị |
|---|---|
| Mã hồ sơ | `INV-20261214-001` |
| Ngày xảy ra và điều tra | 2026-12-14, từ `05:39:43.978Z` đến `05:44:42.717Z` (`12:39:43.978–12:44:42.717 +07:00`) theo diagnostics |
| Request / trace | `req-542291ba67684f3aaedd59a12515d384` / `trc-542291ba67684f3aaedd59a12515d384` |
| Bản ghi | `request_logs.id=44893`, không có `request_attempts`, `diagnostic_events.id=129874..129876` |
| Chuỗi liên quan | RL 44880–44923 trong cửa sổ ±10 cùng phiên. Mốc chốt dữ liệu toàn DB là RL 44945 |
| Session / turn | `session-a83e6f9d-53d7-4ead-a0a6-3c6095a9e24e` / `turn_8_91590d77` |
| Client / template / giao thức | `cli-dsh` / `tpl-dsh` r100 / `TEXT_TOOL`, `openai_responses`, `live` |
| Leg / provider | `XING-8` / `prov-xingchi-api` theo sự kiện 129875. Model trống ở request này. RL 44889 và 44896 ghi `gpt-6.3-astra` |
| Kết quả | 499 `client_disconnected` · INFO `recovery` · `NH_REQUEST_RECOVERY_EXHAUSTED` |
| Phiên bản | `NH_SYS_STARTUP` #1123 và `/health` cùng ghi `0.8.4`. Mã nguồn đối chiếu `0.8.11` (`2b8542d`), `protocol-bridge` `4d97ddd` |
| Phán quyết | `CLIENT_INBOUND_ISSUE` · xác minh thời hạn chờ của client, giữ nguyên tuyến |

## 1. Tóm tắt kết luận

**Router phát hiện downstream ngắt sau 298,747 giây khi chưa có nội dung model hoặc tool.** Router đã nhận byte upstream đầu tiên sau 20,047 giây, ghi nhận 19 heartbeat và vẫn còn 301,252 giây chờ nội dung khi kết thúc. Ba lần gửi đều dùng cùng cặp leg và credential. Lỗi gần nhất được phân loại là `upstream_relay_error`. Log thiếu chi tiết từng lần gửi nên chưa xác định được phía relay đã trả gì hoặc lần thứ ba đang ở bước nào.

Giả thuyết phù hợp nhất là client hết thời gian chờ sự kiện ở khoảng 300 giây. Trong cùng phiên và prefix, cả bốn lần ngắt gần mốc này đều có request mới cùng turn trả 200. Riêng RL 44896 bắt đầu sau sự kiện kết thúc RL 44893 khoảng 1,85 giây. Chưa có log client gốc xác nhận lý do hủy hoặc cơ chế gọi lại.

## 2. Lệnh tái hiện và truy vấn kiểm chứng

Chạy từ thư mục gốc bằng PowerShell. Các lệnh tra cứu dữ liệu đã lưu và tình trạng router nội bộ, không gửi lại request tới provider.

```powershell
$py = 'C:\Python314\python.exe'
$rid = 'req-542291ba67684f3aaedd59a12515d384'
& $py -m app.cli --json logs show $rid
& $py -m app.cli --json logs trace $rid --full
& $py -m app.cli --json logs diagnostics --request-id $rid --min-severity WARNING --limit 200
(& $py -m app.cli --json client continuity get cli-dsh | ConvertFrom-Json).data | Select-Object policy_view,effective_policy,derived_deadlines
Invoke-RestMethod 'http://127.0.0.1:8000/health' | Select-Object version,status
@'
import sqlite3
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
def report(sql):
    for row in c.execute(sql):
        print(*row)
report('''SELECT id,ts_utc,event_code,leg_id,provider_id,context_json FROM diagnostic_events
          WHERE request_log_id=44893 ORDER BY id''')
report('''SELECT id,ts_utc,message_redacted FROM system_events WHERE event_code='NH_SYS_STARTUP'
          AND ts_utc<'2026-12-14T05:39:43.978Z' ORDER BY id DESC LIMIT 1''')
base = '''FROM request_logs r LEFT JOIN diagnostic_events d ON d.request_id=r.request_id
          AND d.event_code IN ('NH_REQUEST_COMPLETED','NH_REQUEST_RECOVERY_SUCCEEDED','NH_REQUEST_RECOVERY_EXHAUSTED')
          WHERE r.id<=44945 '''
session = base + 'AND r.session_id=(SELECT session_id FROM request_logs WHERE id=44893) '
report('''SELECT r.id,r.turn_id,r.status_code,r.leg_id,d.leg_id,d.provider_id,round(r.latency_ms,1),
          r.cached_tokens,r.input_tokens,round(100.0*r.cached_tokens/nullif(r.input_tokens,0),2),
          substr(r.prefix_hash,1,8),substr(r.provider_request_id,-8),r.drift_count,
          json_extract(d.context_json,'$.first_semantic_content_ms'),json_extract(d.context_json,'$.heartbeat_count'),
          json_extract(d.context_json,'$.dispatch_count'),json_extract(d.context_json,'$.last_failure'),
          (SELECT count(*) FROM request_attempts a WHERE a.request_log_id=r.id)
          ''' + session + 'ORDER BY r.id')
report('''SELECT r.id,d.ts_utc,d.event_code,json_extract(d.context_json,'$.tap_mode'),
          json_extract(d.wire_shape_json,'$.stages.upstream_res.terminal_seen') FROM request_logs r
          JOIN diagnostic_events d USING(request_id) WHERE r.id BETWEEN 44880 AND 44944
          AND r.session_id=(SELECT session_id FROM request_logs WHERE id=44893) ORDER BY r.id,d.id''')
report('SELECT r.status_code,count(*),sum(r.cached_tokens),sum(r.input_tokens) ' + session + 'GROUP BY 1')
report('''SELECT count(*),sum(r.status_code=499),sum(r.status_code=499 AND r.leg_id=''),
          sum(d.event_code='NH_REQUEST_RECOVERY_EXHAUSTED') ''' + base)
report('''SELECT r.id,r.client_id,d.leg_id,round(r.latency_ms),json_extract(d.context_json,'$.last_failure') '''
       + base + '''AND d.event_code='NH_REQUEST_RECOVERY_EXHAUSTED' AND json_extract(d.context_json,'$.heartbeat_count')=19
          AND json_extract(d.context_json,'$.cancellation_source')='downstream_disconnect'
          AND json_extract(d.context_json,'$.semantic_committed')=0''')
'@ | & $py -
```

## 3. Số liệu thực đo và chuỗi lân cận

### 3.1. Thứ tự sự kiện ở RL 44893

| Mốc theo đồng hồ request | Bằng chứng |
|---|---|
| +0,010 s | #129874 `NH_REQUEST_DEADLINE_STARTED`, còn 599,990 s, `provider_reserve_ms=0` |
| +15,012 s | `first_header_ms=15012` ở phía trả về client, phù hợp nhịp heartbeat 15 s |
| +20,047 s | `first_upstream_byte_ms=20047` tính trên toàn request. Không biết loại frame |
| +298,747 s | `disconnect_detected_at_ms=298747`, `cancellation_source=downstream_disconnect` |
| +298,748 s | #129875 `recovery_outcome=downstream_disconnect`, `dispatch_count=3`, `same_pair_retry_count=2`, `route_change_count=0`, `attempt_budget_ms=422146`, `deadline_remaining_ms=301252` |
| Sau đó | #129876 `client_disconnect`, `stream_started=false`, `dst_proto` trống, hai request stage bị bỏ qua. Không có timeline SSE thực để đọc sequence |

`first_semantic_content_ms=null`, `semantic_committed=false`, `tool_committed=false`, `completed=false`. Không có `NH_STREAM_PRECOMMIT_COMMITTED` cho RL 44893. Cả ba diagnostic đều INFO. `warning_count=drift_count=0`. `latency_ms=298739,95` đo từ bridge, chênh khoảng 8 ms so với đồng hồ continuity. Số heartbeat là tổng đếm, không có biên nhận từng gói từ client. Mã 499 là kết quả ghi nội bộ khi xử lý hủy. HTTP có thể đã mở 200 để gửi heartbeat.

### 3.2. Mười request trước và mười request sau

Sắp theo `request_logs.id` khi ghi kết quả, có nhiều turn chạy chồng nhau. Cả 21 dòng đều có `XING-8` và `prov-xingchi-api` ở sự kiện continuity cuối. RL 44893 và 44900 trống leg ở bảng request. Bảng rút gọn prefix còn 8 ký tự đầu và provider request ID còn 8 ký tự cuối. Cột SSE ghi chế độ tại lúc shield mở và thời gian có nội dung đầu theo giây. Dấu `—` là thiếu dữ liệu. Cache tính theo `cached_tokens / input_tokens` với input đã gồm cached.

| RL | Mã | Latency ms | Cache % | Prefix | Provider ID cuối | SSE / giây |
|---|---:|---:|---:|---|---|---|
| 44880 | 200 | 335626 | 100,00 | 48dc7108 | 9e8edf29 | replay 222,442 |
| 44881 | 200 | 204688 | 0 | bc257739 | 141c107a | replay 203,870 |
| 44882 | 200 | 33209 | 0 | bc257739 | 149768db | replay 27,280 |
| 44885 | 499 | 118510 | — | acb5db76 | ec96382a | tap 51,730 |
| 44886 | 200 | 157483 | 25,16 | bc257739 | e14ba57f | replay 156,678 |
| 44887 | 200 | 68766 | 0 | acb5db76 | 5de0e514 | tap 15,558 |
| 44888 | 499 | 50795 | — | 9e3ce5d2 | 28f528b9 | tap 33,392 |
| 44889 | 200 | 154146 | 28,86 | bc257739 | b2a41e3c | replay 151,492 |
| 44891 | 200 | 76197 | 0 | acb5db76 | 2e367c48 | tap 39,681 |
| 44892 | 499 | 41250 | — | e0c5eeeb | d80b02c9 | tap 38,409 |
| **44893** | **499** | **298740** | **—** | **bc257739** | **—** | **—** |
| 44894 | 200 | 87998 | 0 | acb5db76 | e2ef5c1d | tap 27,856 |
| 44895 | 200 | 27194 | 0 | 836accf4 | 2c7ded51 | tap 17,284 |
| 44896 | 200 | 68682 | 0 | bc257739 | a7fe4bdc | replay 67,362 |
| 44900 | 499 | 298622 | — | bc257739 | — | — |
| 44902 | 200 | 266610 | 8,08 | bc257739 | befe9f24 | replay 192,038 |
| 44907 | 200 | 55387 | 0 | ba8a8ea7 | af3c58ac | tap 55,123 |
| 44914 | 499 | 116712 | — | acb5db76 | dbd1903d | tap 96,972 |
| 44917 | 200 | 139156 | 8,89 | bc257739 | ec844347 | replay 135,289 |
| 44921 | 200 | 119385 | 8,24 | bc257739 | 64cf3643 | replay 117,250 |
| 44923 | 499 | 119776 | — | acb5db76 | d73943a2 | tap 53,561 |

Mỗi phía có 7 thành công và 3 lần 499. Tổng cache trước là 209.150/761.817 (27,45%), sau là 21.772/498.999 (4,36%). Các nhóm khác turn và độ dài input. Không thể quy mức giảm cho RL 44893. Cả 19 provider request ID có dữ liệu đều khác nhau. Năm ca tap 499 đã phát nội dung và chưa thấy terminal, khác giai đoạn với hai ca 499 trống ID. RL 44880 thành công dù tổng thời gian hơn 335 giây vì đã có nội dung ở giây 222,442. Không có bằng chứng về trần cứng 300 giây cho toàn request.

### 3.3. Cùng prefix và cùng lượt

Prefix đầy đủ `bc257739e0c58ea9233ab0abba926ebe` có 16 request, 12 thành công và 4 lần 499. Cả bốn đều có 19 heartbeat, chưa ghi nhận nội dung. Độ trễ gọi tiếp tính từ `NH_REQUEST_RECOVERY_EXHAUSTED` đến `NH_REQUEST_DEADLINE_STARTED` kế tiếp cùng phiên, turn và prefix.

| RL lỗi → RL mới | Độ trễ RL lỗi (s) | Số lần gửi | `last_failure` | Gọi tiếp sau (s) | Kết quả mới |
|---|---:|---:|---|---:|---|
| 44893 → 44896 | 298,740 | 3 | `upstream_relay_error` | 1,848 | 200 |
| 44900 → 44902 | 298,622 | 1 | trống | 1,035 | 200 |
| 44927 → 44931 | 297,320 | 2 | `5xx` | 1,190 | 200 |
| 44936 → 44940 | 298,047 | 2 | `5xx` | 1,359 | 200 |

RL 44896 bắt đầu `05:44:44.564Z` (`12:44:44.564 +07:00`) cùng ngày, hoàn tất ở `05:45:53.292Z` (`12:45:53.292 +07:00`) với `response.completed` và 0/78.807 cached. RL 44894 là turn khác, đã bắt đầu trước khi RL 44893 ngắt. RL 44900 chỉ gửi một lần vẫn gặp cùng mẫu, nên không thể chỉ quy lỗi cho số retry hoặc lỗi relay.

Toàn phiên có 82 request (62 mã 200, 15 mã 499, 5 mã 502). Trong 15 ca 499 có 10 ca trống leg ở bảng request. Toàn DB đến RL 44945 có 244/44.945 request ghi 499, 41 ca trống leg. Trong 118 sự kiện `NH_REQUEST_RECOVERY_EXHAUSTED`, có 6 ca `downstream_disconnect` với 19 heartbeat và `semantic_committed=false` trên 2 phiên, đều `cli-dsh` và `XING-8`. Hai ca ngoài phiên là RL 44890 và 44897. Bốn lần gọi tiếp thành công chỉ áp dụng cho nhóm cùng prefix ở bảng trên.

## 4. Truy vết mã nguồn liên repo và cơ chế

- [Ngân sách request](../../../app/atoms/L2_domain/session_continuity/atom.py#L129-L226) đếm mỗi lần gửi, tách retry cùng cặp và đổi tuyến. `heartbeat()` tăng bộ đếm và ghi headers. Chỉ `semantic()` cập nhật tiến độ nội dung. `finish()` ưu tiên nguồn hủy, giữ `last_failure` riêng. [Classifier](../../../app/atoms/L2_domain/error_script_classifier/atom.py#L139-L146) xếp lỗi relay vào lớp xử lý `5xx`, chưa đủ để suy ra HTTP cụ thể.
- [Heartbeat HTTP](../../../app/atoms/L4b_http/http_proxy_heartbeat/atom.py#L35-L67) phát comment `: keepalive` trong lúc chờ bridge. [Watcher](../../../app/atoms/L4b_http/http_proxy_wait/atom.py#L22-L58) theo dõi disconnect. [Bridge](../../../app/atoms/L3_protocol_bridge/stream_and_response_bridge/atom.py#L154-L189) bị hủy trước khi executor trả kết quả thì gọi `route_error` không truyền `atts`. [Bộ ghi lỗi](../../../app/atoms/L3_protocol_bridge/bridge_error_response/atom.py#L37-L66) dùng `atts=()` và `stream_started=False`. Điều này giải thích vì sao số lần gửi còn trong continuity trong khi danh sách attempt và tuyến trên Wire bị trống.
- [Stream live](../../../app/atoms/L3_protocol_bridge/stream_live_sse/atom.py#L83-L116) ghi [byte đầu](../../../app/atoms/L3_protocol_bridge/stream_progress/atom.py#L146-L180) trước khi shield giải phóng frame. Đối chiếu `protocol_bridge/turn_state.py` dòng 430–445 và `wire_trace.py` dòng 297–305, 380–388 ở `4d97ddd`. Cả hai mode đều quan sát upstream trước khi tap chuyển dòng hoặc replay dùng `StreamEmitter`. Observer bỏ qua comment và cảnh báo khi sequence không tăng. Không khôi phục được mode hoặc sequence thực tế của RL 44893 từ các request cạnh nó.
- Bản DSH cài tại máy `0.3.0-rc.1`, gói `@deepseek-ai/dsh-llm-pi-ai` đặt `DEFAULT_STREAM_IDLE_TIMEOUT_MS = 300_000` tại `src/config.ts` dòng 50–51. `src/adapter.ts` dòng 487–488 và 521–553 gọi `watchdog.next(iterator)` trên `toStreamChunks`. `src/stream.ts` dòng 249–345 chuyển sự kiện assistant thành chunk. Comment SSE đơn thuần không tạo chunk cho bộ đếm này. [Tiền lệ RL 40024](INV-20261213-002-xing-preheader-timeout-loop.md#L65) có log timeout 300.000 ms ở phiên khác.
- CLI hiện cho `policy_view=local_projection`, `heartbeat_s=15`, `client_idle_timeout_s=null`, hạn nội dung đầu 600 s, dự phòng provider 0 s. Số liệu tại sự cố khớp khoảng chờ 600 s và dự phòng 0 s. Không dùng cấu hình hiện nay để khẳng định mọi giá trị của tiến trình cũ. [Hợp đồng continuity](../../backend/SESSION-CONTINUITY.md#L265-L274) ghi rõ giới hạn của heartbeat.

## 5. Nhận định SAI → Sự thật ĐÚNG

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| `attempts=[]` nghĩa là chưa gọi upstream | #129875 ghi ba lần gửi, hai retry cùng cặp và không đổi tuyến. |
| `RECOVERY_EXHAUSTED` nghĩa là hết 600 giây | Nguồn hủy là downstream, còn 301,252 giây. |
| 19 heartbeat chứng minh client vẫn nhận được nội dung | Router đếm comment. Bộ đếm của adapter theo dõi chunk đã dịch. |
| 499 chứng minh người dùng bấm dừng hoặc DSH chắc chắn timeout | Thiếu sự kiện phía client để phân biệt chính xác nguyên nhân. |
| Request mới 200 đồng nghĩa request gốc phục hồi và cache 0% | Đây là hai request riêng. RL 44893 thiếu usage, tỷ lệ cache không xác định. |

## 6. Phán quyết và khuyến nghị

`CLIENT_INBOUND_ISSUE` cho nguyên nhân kết thúc. Phần chờ kéo dài có dấu hiệu lỗi relay trước đó. Chỉ cập nhật hồ sơ và chỉ mục.

**Làm ngay.** Đối chiếu log `TIMEOUT`, `ABORTED` và retry của phiên DSH gốc quanh `05:44:42.716Z` (`12:44:42.716 +07:00`) cùng `streamIdleTimeoutMs` thực tế. Khi thống kê theo tuyến, bổ sung leg từ sự kiện continuity nếu request trống leg và có dispatch. Hai thao tác chỉ đọc, Cache-Safe cho cả tap và replay.

**Tùy chọn tối ưu.** Nếu xác nhận client chờ 300 s, mô phỏng `cli-dsh` với `client_idle_timeout_s=300`, `transport_margin_s=15` theo [hợp đồng](../../backend/SESSION-CONTINUITY.md#L142). Mốc chờ nội dung tối đa 285 s giúp router có cơ hội trả lỗi có cấu trúc trước khi client hủy. Chỉ thử dự phòng khi có provider tương thích model, tool và issuer. Kiểm tra riêng nhóm ngắt khoảng 120 s trước khi áp dụng rộng. Giữ payload và cặp hiện tại trong retry, đo chi phí mất cache nếu failover. Áp dụng cùng nguyên tắc trước commit cho hai mode.

**Giữ nguyên theo thiết kế.** Không tăng tần suất heartbeat để thay cho nội dung, không giả lập delta, không bỏ cảnh báo, không phạt key từ 499 và không ghép stream sau commit. Giữ cache và `encrypted_content` ở tap lẫn replay.

## 7. Điều kiện dừng và dấu hiệu cần mở lại

Dừng ở kết luận downstream ngắt trước nội dung. Xem lại giả thuyết 300 s nếu có log client bấm hủy, timeout khác, lỗi proxy trung gian hoặc đã nhận chunk. Mở lỗi router nếu tái hiện được gửi tiếp sau disconnect, mất frame có nội dung, ghi trùng hoặc tài nguyên không được giải phóng. Theo dõi riêng thiếu metadata của các attempt đã kết thúc khi lần tiếp theo bị hủy. Không dựng lại status từ `last_failure`.

## 8. Chưa làm / Chưa verify

Phiên gốc nằm ngoài workspace được phép tra cứu của DSH. Chưa xác nhận client nào đóng socket, giá trị override, payload trùng nhau, lý do upstream chậm, HTTP và chi phí từng lần gửi. Không có timeline SSE gốc để kiểm lại từng frame. Không sửa mã, profile, catalog hoặc DB live, không restart, không gọi provider. Mã nguồn hiện tại dùng để giải thích cơ chế, chưa tái hiện toàn luồng trên đúng bản `0.8.4`.

## 9. Kiểm chứng ngoại tuyến

Hai mô phỏng trên checkout `0.8.11` đều đạt. Mỗi mode chỉ ghi một `response.created` trong timeline trước khi thử sequence lùi. Shield giữ một frame, chưa commit và được dọn khi hủy. Đây là dữ liệu tổng hợp, không phải phát lại nội dung gốc.

```powershell
@'
from protocol_bridge import create_stream_translator
from app.atoms.L3_protocol_bridge.stream_precommit_shield import PreCommitSseShield
from app.atoms.L3_protocol_bridge.stream_progress import semantic_kinds
from app.atoms.L3_protocol_bridge.stream_sse_consumer import encode_sse_lines
for tap in (False, True):
    t = create_stream_translator('openai_responses', 'openai_responses',
        unalias_tools=None if tap else {'a':'b'}, verify_outbound=True)
    h = PreCommitSseShield(tap_mode=tap)
    beat = b': keepalive\n\n'
    created = b'data: {"type":"response.created","sequence_number":1,"response":{"id":"resp_demo","status":"in_progress","output":[]}}\n\n'
    for frame in (beat, created, beat):
        assert not h.accept(encode_sse_lines(t.feed_sse_bytes(frame)))
        assert not h.committed and not semantic_kinds([frame.decode()])
    assert h.buffered_count == 1 and not t.wire_trace_summary()['anomalies']
    assert t.wire_trace_summary()['upstream_stream']['timeline'] == [{'ev':'response.created','count':1}]
    t.feed_sse_bytes(b'data: {"type":"response.in_progress","sequence_number":0}\n\n')
    assert any(a['code']=='non_monotonic_sequence_number' for a in t.wire_trace_summary()['anomalies'])
    h.discard()
    assert not h.buffered_count and not h.committed and not t.is_complete
'@ | & C:\Python314\python.exe -
```

### 9.1. Phương án phòng ngừa phía router, chưa áp dụng live

Tại lần kiểm tra bổ sung ngày 2026-12-14, `cli-dsh` bật bảo vệ nhưng chỉ đặt `heartbeat_s=15`. Vì chưa khai báo hạn chờ của client, router cho phép chờ nội dung 600 s và dành 0 s cho provider khác. Dây `tpl-dsh` r100 đi theo thứ tự `XING-8 → KEYRUO-1 → td-2 → FAN-5`. Hai leg đầu cùng model `gpt-6.3-astra` trên hai provider khác nhau. Hai leg sau đổi model. Script `persistent` cho phép thử lại hai lần cùng cặp khi gặp lỗi lớp `5xx`, phù hợp số lần gửi quan sát được.

**Đề xuất thử riêng cho `cli-dsh` nếu hạn chờ thực tế là 300 s.** Giữ heartbeat 15 s, giới hạn chờ nội dung ở 285 s và dành 90 s cuối cho provider độc lập khi được phép. Như vậy tuyến chính có tối đa 195 s tính từ lúc nhận request, gồm cả retry. [RouteGuard](../../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L85-L109) kiểm tra tuyến dự phòng và ràng buộc issuer. Khi không có tuyến hợp lệ, router giữ đủ 285 s. Sau khi phát nội dung live, không ghép câu trả lời từ model khác. Cấu hình này cũng kẹp `idle_s` ở 285 s và không giải quyết nhóm client ngắt ở 120 s.

```powershell
$policy = '{"client_idle_timeout_s":300,"first_content_deadline_s":285,"transport_margin_s":15,"independent_provider_reserve_s":90,"heartbeat_s":15}'
& C:\Python314\python.exe -m app.cli --json client continuity validate cli-dsh --mode enabled --policy-json $policy
& C:\Python314\python.exe -m pytest -q tests/integration/test_continuity_incident.py tests/integration/test_continuity_http.py tests/integration/test_continuity_deadline.py tests/atoms/test_L3_continuity_route.py tests/atoms/test_L4b_http_proxy_heartbeat.py
```

CLI xác nhận hợp lệ, không cảnh báo. 80 test trên source `0.8.11` đạt. Hai mô phỏng bổ sung qua `OfflineExchange`, `MockTransport` và SQLite tạm rút ngắn thời gian 100 lần. Tuyến chính chỉ phát comment rồi treo. Với tuyến dự phòng hợp lệ, bridge gửi sang tuyến thứ hai ở giây 1,97 và hoàn tất 200 đúng một lần. Với `encrypted_content` ghim issuer, bridge chỉ gửi một lần và hết hạn 504. Cả hai đóng luồng treo một lần và trả hết slot. Đây là thử nghiệm tại bridge, chưa kiểm thử client thật hoặc chạy trên server `0.8.4`.

**Cơ sở chọn 90 s.** Đối chiếu bổ sung đến RL 45060, tách khỏi mốc RL 44945 của điều tra gốc. RL 44984 là mẫu thành công duy nhất trên `KEYRUO-1` cho nhóm này, có nội dung sau 75,007 s khi `XING-8` bị gate. Đây là thời gian toàn request tới nội dung đầu. Nếu dùng làm ước lượng cho lần chuyển ở giây 195, nội dung đến ở giây 270,007, còn gần 15 s trước hạn router. Dự phòng 75 s quá sát mẫu duy nhất này. Trong 329 request thành công trên `XING-8`, 7 ca (2,13%) có nội dung đầu ở giây 195 trở đi. Chuyển sớm có thể làm mất cache và tăng chi phí. Chưa biết RL 44893 có được phép đổi issuer hay không.

```sql
SELECT r.leg_id, count(*) AS successes,
       sum(json_extract(d.context_json,'$.first_semantic_content_ms') >= 195000) AS slow,
       max(json_extract(d.context_json,'$.first_semantic_content_ms')) AS max_first_ms
FROM request_logs r JOIN diagnostic_events d USING(request_id)
WHERE r.id<=45060 AND r.config_version=100 AND r.client_id='cli-dsh'
  AND r.template_id='tpl-dsh' AND r.request_type='TEXT_TOOL' AND r.status_code=200
  AND d.event_code IN ('NH_REQUEST_COMPLETED','NH_REQUEST_RECOVERY_SUCCEEDED')
GROUP BY r.leg_id;
```

Khi thử trên lưu lượng thực, so tỷ lệ hoàn tất trước hạn, 499 trước nội dung, 504 và lỗi SSE, chi phí và cache theo token. Xác minh provider được chọn qua `NH_PROVIDER_FAILOVER_SELECTED`. Hoàn tác nếu giảm 499 nhưng tăng lỗi cuối, giảm tỷ lệ hoàn tất hoặc đổi model ngoài chính sách. Chưa đổi cấu hình hoặc khởi động lại dịch vụ.
