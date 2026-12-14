# INV-20261213-004 — XING-8 hết 120 giây buffered sau 2.186 frame, Wire báo chờ byte đầu

| Trường | Giá trị |
|---|---|
| Mã hồ sơ | `INV-20261213-004` |
| Ngày xảy ra / điều tra | 2026-12-13, từ 21:34:26 đến 21:36:26 UTC+7. Chốt mẫu trước 21:57:00 UTC+7 |
| Request chính | `req-8c716e73393a4a6f97166a0af2097351` · RL 42680 · attempt 53420 · diagnostics 120157–120159 |
| Chuỗi liên quan | 10 trước và 10 sau trên XING-8, RL 42627–42747 |
| Session / Turn | `session-7cf246d3-cfdc-4b35-a812-df50ba3244f0` / `turn_9_03d4b5d2` |
| Client / Template / Leg / Provider | `cli-dsh` / `tpl-dsh` / `XING-8` / `prov-xingchi-api` · `gpt-6.3-astra` · TEXT_TOOL · OpenAI Responses |
| Mã lỗi / Cảnh báo | `504` trong log · `buffer_time_limit` · INFO `recovery` · `NH_REQUEST_RECOVERY_EXHAUSTED` |
| Phiên bản Router lúc xảy ra | `0.8.1` theo `system_events` 911, `NH_SYS_STARTUP` 11:58:41.334Z · routing v86. HEAD `3ffdad4`, kiểm chứng ngoại tuyến trên cây làm việc `0.8.3` |
| Phán quyết | `EXPECTED_ROUTING_BEHAVIOR` khi hết hạn buffered. `ROUTER_OR_BRIDGE_BUG` ở nhãn chẩn đoán Wire, đã vá source 0.8.4, xem §9.1 |

## 1. Tóm tắt kết luận

Router đã nhận byte đầu ở giây 39,649. Tới giây 120,090, router đã thấy `response.function_call_arguments.done`, `response.output_item.done` và `response.metadata` nhưng chưa thấy `response.completed` hoặc terminal lỗi. Giới hạn thời gian buffered buộc dừng, bỏ phần đang giữ và ghi `504` dù ngân sách chờ nội dung còn 479,910 giây. Chưa biết khi nào upstream sẽ hoàn tất nếu tiếp tục chờ.

Wire ghi `upstream_timeout_pre_byte` cho cả 27 lần hết thời gian buffered trong mẫu. Có 25 lần đã quan sát được frame SSE. Lỗi gắn nhãn xảy ra khi ghi log, sau quyết định dừng.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng

Từ gốc repo, đọc metadata trong thời hạn lưu log. Hai JSONL `nh-router*.jsonl` hiện có không khớp ID này.

```powershell
$rid = 'req-8c716e73393a4a6f97166a0af2097351'
C:\Python314\python.exe -m app.cli --json logs trace $rid
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id $rid
@'
import sqlite3, json
from app.config import get_settings
c = sqlite3.connect(f'file:{get_settings().db_path}?mode=ro', uri=True)
sid, = c.execute('SELECT session_id FROM request_logs WHERE id=42680').fetchone()
for row in c.execute('''SELECT r.id,r.status_code,r.cached_tokens,r.input_tokens,
 round(100.0*r.cached_tokens/nullif(r.input_tokens,0),2),round(r.latency_ms),r.prefix_hash,
 r.provider_request_id,r.key_fingerprint,r.prior_session_turns,r.warning_count,r.drift_count,d.wire_shape_json
 FROM request_logs r JOIN diagnostic_events d ON d.request_log_id=r.id AND d.event_code='NH_WIRE_TRACE'
 WHERE r.session_id=? AND r.leg_id='XING-8' AND r.id BETWEEN 42627 AND 42747 ORDER BY r.id''',(sid,)):
    stages = json.loads(row[-1])['stages']
    print(row[:-1],[(s.get('frame_count'),s.get('timeline',[])[-2:]) for s in
                    (stages['upstream_res'],stages['client_res'])])
print(c.execute('''SELECT count(distinct d.request_id),count(distinct d.session_id),sum(d.session_id=?),
 sum(w.field='upstream_timeout_pre_byte'),sum(json_extract(w.wire_shape_json,'$.stages.upstream_res.frame_count')>0),
 sum(json_extract(w.wire_shape_json,'$.stages.upstream_res.terminal_seen')=0),sum(a.script_action='stop')
 FROM diagnostic_events d JOIN diagnostic_events w ON d.request_log_id=w.request_log_id AND w.event_code='NH_WIRE_TRACE'
 JOIN request_attempts a ON a.request_log_id=d.request_log_id
 WHERE d.ts_utc<'2026-12-13T14:57:00Z' AND d.event_code='NH_REQUEST_RECOVERY_EXHAUSTED'
 AND json_extract(d.context_json,'$.recovery_outcome')='buffer_time_limit' ''',(sid,)).fetchone())
'@ | C:\Python314\python.exe -X utf8 -
```

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

- `120157` lúc 14:34:26.112Z ghi thời gian còn lại 599.957 ms. Header đầu sau 15.061 ms, byte upstream đầu sau 39.649 ms. Có 111 tool và 79 input item ở cả hai chặng request.
- `120158` lúc 14:36:26.159Z ghi `recovery_mode=buffered`, `recovery_outcome=buffer_time_limit`, `attempt_budget_ms=599933`, `provider_reserve_ms=0`, một attempt, 0 retry, 7 heartbeat. `first_semantic_content_ms=null`, `semantic_committed=false`, `tool_committed=false`, `completed=false`, không có dấu hiệu disconnect. Attempt mất 119.958,7 ms, request mất 120.057,2 ms. Các phép đo có mốc bắt đầu khác nhau.
- `120159` ghi 2.186 frame upstream, 2.182 frame đầu ra translator. Cả hai có 1 text delta, 2 reasoning summary text delta, 2.164 delta đối số tool, không terminal, không usage, không anomaly hay frame được sửa. Replay gộp hai phần tóm tắt thành một và không phát lại `response.metadata`, giải thích chênh lệch 4 frame. `provider_request_id=8420f9c9-378d-4bc5-9d46-308297af16ae`.
- Trước mốc chốt, toàn DB có 27 request `buffer_time_limit` trên 5 phiên, đều `cli-dsh` / `XING-8`, 120,039–120,317 giây, `stop`, không retry, không terminal upstream và không commit nội dung/tool. Trong đó 11 có heartbeat. Hai trường hợp 0 frame vẫn ghi nhận byte. Cùng phiên có 7/32 request XING-8 hết giới hạn và 25 thành công. Hai request 499 không có leg nằm ngoài mẫu so sánh.

Theo thứ tự RL, rút gọn prefix và ID upstream còn 8 ký tự. Cột cuối đếm frame upstream / client tại translator. Cả 21 dòng cùng fingerprint `85a1c25842da1560` (`sk-••••••••2bbc`), 21 ID upstream khác nhau, `prior_session_turns=warning_count=drift_count=0`. Dấu `–` là thiếu mẫu số.

| RL | HTTP log | cached/input | % | ms | prefix | ID upstream | frame |
|---|---|---|---|---|---|---|---|
| 42627 | 200 | 91904/127044 | 72,34 | 72581 | 7a477818 | 8ebf6267 | 20/19 |
| 42641 | 200 | 123392/168466 | 73,24 | 73422 | 7a477818 | d9b89bdf | 333/332 |
| 42647 | 200 | 162816/175997 | 92,51 | 115268 | 7a477818 | 35ae5be8 | 313/312 |
| 42651 | 504 | 0/0 | – | 120056 | 7a477818 | 7db41627 | 432/423 |
| 42660 | 200 | 180224/180383 | 99,91 | 86151 | 7a477818 | a9273b9e | 166/162 |
| 42664 | 200 | 0/155900 | 0,00 | 102871 | ea5671cc | 27536258 | 147/147 |
| 42665 | 200 | 176768/185075 | 95,51 | 84033 | 7a477818 | 4795f818 | 552/548 |
| 42670 | 200 | 181376/185776 | 97,63 | 81260 | 7a477818 | 00f8ccd4 | 2260/2256 |
| 42673 | 200 | 181376/188178 | 96,39 | 57259 | 7a477818 | 55857932 | 18/17 |
| 42677 | 200 | 18444/192033 | 9,60 | 105651 | 7a477818 | 50491077 | 172/171 |
| **42680** | 504 | 0/0 | – | 120057 | 7a477818 | 8420f9c9 | 2186/2182 |
| 42687 | 200 | 18880/194360 | 9,71 | 83444 | 7a477818 | bb04d335 | 1911/1907 |
| 42692 | 504 | 0/0 | – | 120050 | 7a477818 | 11021ab9 | 1702/1699 |
| 42699 | 200 | 19072/196380 | 9,71 | 58300 | 7a477818 | cbe50d94 | 152/151 |
| 42705 | 504 | 0/0 | – | 120061 | 7a477818 | 233d8ab8 | 1659/1656 |
| 42708 | 504 | 0/0 | – | 120142 | 7a477818 | 1a0cbd39 | 924/924 |
| 42720 | 504 | 0/0 | – | 120165 | 7a477818 | d826773c | 2252/2252 |
| 42723 | 200 | 194944/195146 | 99,90 | 75473 | 7a477818 | 0b92359f | 1925/1924 |
| 42729 | 200 | 19097/197344 | 9,68 | 84767 | 7a477818 | 04e4bf04 | 25/23 |
| 42737 | 200 | 19353/199980 | 9,68 | 75803 | 7a477818 | 39ceafac | 26/25 |
| 42747 | 200 | 19622/208043 | 9,43 | 90423 | 7a477818 | baa20650 | 1625/1624 |

Trong cửa sổ, 15/15 lượt thành công có `response.completed` phía upstream, 14 có `response.metadata` ngay trước đó. RL 42664 chỉ có số frame phía client. RL 42651 dừng sau reasoning, bốn lỗi sau RL 42680 dừng giữa delta tool ở `turn_8_219413a5`. RL 42723 thành công ở turn đó. Chỉ RL 42680 mang `turn_9_03d4b5d2`. Cache đã giảm từ 96,39% xuống 9,60% trước lỗi. Cùng prefix không chứng minh toàn bộ payload hoặc cache pool giống nhau.

## 4. Truy vết mã nguồn liên repo & Phân tích cơ chế

1. [Policy mặc định](../../../app/atoms/L2_domain/stream_recovery_policy/atom.py#L14-L23) cho 120 giây, 8 MiB và tối đa một lần gọi thêm. Cờ provider hiện bật, client hiện bật continuity với `heartbeat_s=15`. [Resolver](../../../app/atoms/L3_protocol_bridge/stream_recovery_budget/atom.py) ưu tiên policy quản trị khớp. Snapshot routing v86 không lưu nguồn kích hoạt. Thời gian thực đo khớp mức mặc định.
2. [Consumer](../../../app/atoms/L3_protocol_bridge/stream_buffered_recovery/atom.py#L62-L124) đọc trong thời gian còn lại của buffer, chỉ áp dụng sidecar sau thành công. Khi hết hạn, `recovery.limit` được đặt. `StreamRecoveryBudget.failure_policy` (HEAD `3ffdad4`, dòng 68–73) ép `force_stop` trước [error script](../../../app/atoms/L2_domain/error_script_engine/atom.py#L76-L77). Dù v86 có `retry(1) → next_leg` cho 5xx và `XING-8 → td-2 → FAN-5`, router dừng tại `XING-8 (5xx)`.
3. [Bridge ghi lỗi](../../../app/atoms/L3_protocol_bridge/bridge_error_response/atom.py#L52-L58) truyền `stream_started=False` cho lỗi trước commit. [Classifier Wire](../../../app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py#L77-L80) gán 504 thành `upstream_timeout_pre_byte` theo cờ này, không xét `attempt.error_code=buffer_time_limit` hay số frame upstream. Cờ trước commit không cho biết thời điểm upstream gửi byte đầu.
4. Trong `protocol-bridge` `4d97ddd`, `src/protocol_bridge/__init__.py:402` chọn tap khi cùng protocol và alias rỗng. `src/protocol_bridge/turn_state.py:396–398,430–445` chỉ tạo observer `client_out` khi replay. Timeline `client_out` riêng của RL 42680 là bằng chứng mạnh cho replay theo mã đối chiếu. Không lưu alias thực tế. `src/protocol_bridge/wire_trace.py:386–387` kiểm `sequence_number` không tăng. Không thấy bất thường này trên request.
5. [HeartbeatResponse](../../../app/atoms/L4b_http/http_proxy_heartbeat/atom.py#L44-L86) mở HTTP 200 trước heartbeat đầu, chuyển lỗi muộn sang SSE. `504` là kết quả trong log router. Không thể xác nhận client đã đọc terminal từ `client_res`.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| Wire báo chờ byte đầu nên upstream chưa gửi gì | Router đã nhận 2.186 frame và chờ hoàn tất khi hết thời gian. |
| `output_item.done` hoặc `ok=true` là đủ để chạy tool | Item đã kết thúc và Wire không phát hiện sai cấu trúc. Cả response vẫn thiếu terminal. |
| Còn gần 480 giây thì router sẽ retry | Giới hạn buffered áp dụng chung cho các lần thử và đã hết. |
| `0/0` chứng minh cache miss hoặc miễn phí | Không có usage để tính tỷ lệ. `unbilled` chỉ mô tả sổ của router. |

## 6. Phán quyết, đề xuất hướng xử lý & hành động đã thực hiện

- **Khuyến nghị làm ngay** — Đối soát ID upstream ở §3 với Xingchi để tìm giờ gửi terminal và lý do chậm. Ưu tiên thử có kiểm soát `max_duration_s=240` trong `NH_STREAM_RECOVERY_POLICIES` cho `client_ids=["cli-dsh"]`, `leg_ids=["XING-8"]` sau khi xác nhận timeout client. Giữ 8 MiB và một retry tối đa. Đặt trước rule rộng hơn, giữ các policy khác. Đo tỷ lệ hoàn tất, 504/499, độ trễ p95, RAM và chi phí. Hoàn nguyên nếu thời gian chờ hoặc chi phí tăng mà tỷ lệ hoàn tất không cải thiện. 240 giây là giả thuyết thử nghiệm.
- **Tùy chọn tối ưu** — Sửa riêng `classify_error_stage()` để nhận `buffer_time_limit` từ attempt cuối trước nhánh 504, tách nguồn giới hạn router khỏi timeout mạng. Kiểm thử có và không có frame, timeout upstream thật và cả hai chế độ. Chỉ đổi telemetry, không đổi quyết định gửi lại.
- **Giữ nguyên theo thiết kế** — Giữ `(leg_id, cred_id)`, `prompt_cache_key`, prefix và `encrypted_content`. Cả tap và replay tiếp tục giữ output tới completion. Không tăng shield, xoay key, bỏ warning hoặc phát tool dở dang. Chỉ cập nhật tài liệu trong phiên điều tra.

## 7. Điều kiện dừng / Dấu hiệu hỏng

Đủ bằng chứng xác định giới hạn trực tiếp và lỗi nhãn. Mở lại phần xử lý stream nếu completion đã được xác thực trong hạn mà vẫn bị loại, có output/sidecar từ attempt lỗi, hoặc timeout sớm hơn policy có hiệu lực. Dừng trước mọi thay đổi live hay lần gọi provider có phí.

## 8. Chưa làm / Chưa verify

Chưa biết nguyên nhân upstream thiếu terminal trong cửa sổ, thời gian hoàn tất nếu chờ thêm, phí phía provider, nguồn policy lịch sử, alias cụ thể, receipt SDK hoặc nguyên nhân dao động cache. Chưa xác nhận điều kiện nhận traffic của các leg sau. Không thay đổi source, runtime, DB, catalog hay routing, không restart.

## 9. Kiểm chứng ngoại tuyến

Chạy [OfflineExchange](../../../tests/integration/test_stream_recovery_contract.py#L64-L105) bằng `httpx.MockTransport` và SQLite tạm, dựng chuỗi sự kiện tổng hợp theo thứ tự và số lượng ở §3, không dùng payload thật. Ghi trực tiếp `_tap_passthrough` và `unalias_tools`. Replay dùng `pb_alias_web_search → web_search`, tap dùng `{}`.

- Hai ca giữ lại completion đến hết hạn rút gọn 1,5 giây đều ghi `504`, `buffer_time_limit`, `stop`, một lần gọi, 0 byte nội dung, không usage, 0 ghi sidecar, stream đóng. Replay khớp 2.186/2.182 frame, tap có 2.186 frame upstream và không có observer client riêng. Cả hai tái hiện nhãn sai.
- Hai ca thêm `response.completed` trong hạn đều thành công, 2.187 frame upstream, có usage. Thử riêng [shield live](../../../app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py#L210-L234) với từng event cho cả hai mode mở tại event thứ 5 (text delta). Chèn sequence lùi ở probe riêng kích hoạt `non_monotonic_sequence_number`. Buffered không đi qua shield live.
- Hai probe ASGI sau một heartbeat đều mở HTTP 200 và gửi một `event: error` với `server_error`, message bắt đầu bằng `504`, không có completion. Selector 240 giây khớp cặp thử nghiệm và loại cả hai đối chứng khác client hoặc khác leg. Chưa đo hiệu quả trên traffic thật.

### 9.1 Bản vá sau điều tra 0.8.4

Mặc định 240 giây áp dụng cho mọi provider bật bộ đệm khi không có policy quản trị khớp. Có thể chỉnh riêng trên form Providers. Chạy lại `classify_error_stage()` trên metadata của 27 lỗi đã lưu ở trên cho kết quả 27/27 `buffer_time_limit`, nguồn `router_buffer`. Không sửa log cũ. Chưa triển khai backend hoặc đo tỷ lệ hoàn tất thực tế tại 240 giây.
