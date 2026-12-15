# INV-20261215-008 — Vì sao đường đi của RL 48088 bắt đầu ở GRQ-1 dù XING-8 và KEYRUO-1 đứng đầu dây?

| Trường | Giá trị |
|---|---|
| Mã hồ sơ | `INV-20261215-008` |
| Ngày xảy ra / điều tra | 2026-12-15 09:46:42.814Z (16:46:42.814 +07:00) / 2026-12-15 |
| Request chính | `req-6dcab47971db42cfbb92c3dec08f73ef` · RL 48088 · attempts 60560–60566 · diagnostics 153526–153552 |
| Chuỗi liên quan | RL 47946, 47947, 47957, 47971, 48009, 48039, 48055, 48057, 48058, 48087, 48088 |
| Session / Turn | `session-3dd65d7e-1605-4b5e-8e0b-3a7a45465b87` / `turn_13_f3098dbb` |
| Client / Template / Leg / Provider | `cli-dsh` · `TEXT_TOOL` · `tpl-dsh` · `XING-8` (`prov-xingchi-api`) → `KEYRUO-1` (`prov-keyruo-com`) · `gpt-6.3-astra` |
| Mã lỗi / Cảnh báo | HTTP 400 `replay_blocked` / `invalid_history` · `NH_REQUEST_DEADLINE_PRESSURE` (INFO) · `NH_REQUEST_RECOVERY_EXHAUSTED` (`no_candidate`) |
| Phiên bản Router lúc xảy ra | `NH_SYS_STARTUP` 09:40:37.364Z (16:40:37.364 +07:00) ghi `0.8.20` · cấu hình r134 |
| Phán quyết | `ROUTER_OR_BRIDGE_BUG` · cần đồng bộ cách xử lý lịch sử chỉ có tóm tắt và hiển thị lý do bỏ qua leg |

## 1. Tóm tắt kết luận

Router đã xét đủ **23 leg**. Diagnostics **153535** và **153536** lần lượt ghi `XING-8` và `KEYRUO-1` bị `invalid_history` khi chuẩn bị phát lại lịch sử Responses. Router ghi các lần bỏ qua này ở cấp INFO. `path_full` chỉ ghép các dòng `request_attempts`, nên bắt đầu bằng `GRQ-1` và kết thúc bằng `NOV-2`. Cả bảy dòng đều bị chặn tại cổng context. Router tự trả **400 sau 511 ms, không gửi HTTP tới nhà cung cấp nào**.

DSH lưu hai mục `reasoning` chỉ có tóm tắt sau lượt `td-2` ở RL 47946. Khi đi cùng nguồn, bộ dịch bỏ qua hai mục này. Khi cần dựng lại lịch sử độc lập, router từ chối chúng. Sau khởi động lại, việc chỉ xác minh được nguồn của phần lịch sử mới giải thích vì sao `XING-8` còn thành công một lượt rồi cũng bị chặn. Đã tái hiện cơ chế này ngoại tuyến. Log thật không lưu bảng nguồn trong RAM.

## 2. Lệnh tái hiện & truy vấn kiểm chứng

Trong PowerShell tại thư mục gốc `nh-router`, lấy lý do của các leg không xuất hiện trong chuỗi chặng thử bằng trace đầy đủ. Lọc từ WARNING sẽ bỏ mất cả 16 sự kiện INFO này.

```powershell
$rid = 'req-6dcab47971db42cfbb92c3dec08f73ef'
$trace = C:\Python314\python.exe -B -m app.cli --json logs trace $rid --full | ConvertFrom-Json
$trace.data.attempts | Select-Object leg_id,attempt_kind,gate_reason
$trace.data.diagnostics | Where-Object { $_.event_code -eq 'NH_REQUEST_DEADLINE_PRESSURE' } |
  Select-Object id,leg_id,@{Name='reason';Expression={$_.context.skipped_candidate_reason}}
```

Tra đúng bản cấu hình, đối chiếu mười request trước và sau theo từng phạm vi, không đọc prompt hoặc thông tin xác thực.

```powershell
@'
import json, sqlite3
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
q = c.execute
rid = 'req-6dcab47971db42cfbb92c3dec08f73ef'
n, sid, ver = q('select id,session_id,config_version from request_logs where request_id=?',(rid,)).fetchone()
snap = json.loads(q('select snapshot_json from routing_versions where version=?',(ver,)).fetchone()[0])
for t in snap['templates']:
    if t['id'] in ('tpl-dsh','tpl-free-good'):
        print(t['id'], [i.get('leg_id') or i.get('template_id') or i.get('hook_type') for i in t['items']])
print(q("select ts_utc, message_redacted from system_events where event_code='NH_SYS_STARTUP' and ts_utc <= '2026-12-15T09:46:43Z' order by id desc limit 1").fetchone())
for col,val in [('session_id',sid),('leg_id','NOV-2'),('leg_id','XING-8'),('leg_id','KEYRUO-1')]:
    for op,order in [('<','desc'),('>','asc')]:
        print(col,val,op,q(f'''select id,leg_id,status_code,round(latency_ms),prefix_hash,prior_session_turns,
          round(100.0*cached_tokens/nullif(input_tokens,0),2),provider_request_id,drift_count
          from request_logs where {col}=? and id{op}? order by id {order} limit 10''',(val,n)).fetchall())
for i,ws in q("select request_log_id,wire_shape_json from diagnostic_events where session_id=? and event_code='NH_WIRE_TRACE' and request_log_id<=? order by 1",(sid,n)):
    st = json.loads(ws)['stages']
    print(i,[st[k].get('item_types',{}).get('reasoning') for k in ('client_req','upstream_req')],
          st['upstream_req'].get('skipped'),[len(st[k].get('timeline',[])) for k in ('upstream_res','client_res')])
print(q('''select request_log_id,event_code,json_extract(context_json,'$.skipped_candidate_reason'),
  count(*),max(json_extract(context_json,'$.dispatch_count')) from diagnostic_events
  where request_log_id in (48057,48058,48087,48088) group by 1,2,3''').fetchall())
'@ | C:\Python314\python.exe -B -X utf8 -
```

## 3. Số liệu thực đo & diễn biến chuỗi lân cận

Snapshot r134 gán `cli-dsh/TEXT_TOOL` cho `tpl-dsh`. Sau hook `override_ua` là `XING-8` → `KEYRUO-1` → `tpl-free-good` (19 leg) → `td-2` → `FAN-5`. Hai leg đầu đều bật, cho phép lần lượt 1.000.000 và 512.000 token context. Ước tính 243.849 của router nằm trong cả hai ngưỡng.

| Số leg | Quyết định ở RL 48088 | Bằng chứng |
|---:|---|---|
| 4 | `invalid_history` trên `XING-8`, `KEYRUO-1`, `td-2`, `FAN-5` | 153535–153536, 153549–153550. Cả bốn dùng Responses. |
| 12 | `issuer_mismatch` trên các leg còn đủ context trong dây con | 153537–153548. Đích khác giao thức Responses nên không thể dùng nhánh phát lại này. |
| 7 | `gate_blocked` do context | 153528–153534. `GRQ-1` 8.000, `MAL-1` 200.000, `ZAI-1/KIO-1/NOV-1` 202.752, `ZAI-2/NOV-2` 131.072. |

Ở 153551 còn **599.471 ms** trong ngân sách 600 giây, `dispatch_count=0`, `heartbeat_count=0`, `semantic_committed=false`, `recovery_mode=buffered`. 153552 ghi `upstream_req.skipped=true`, `stream_started=false`, `client_req.schema_ok=true`. `NH_REQUEST_DEADLINE_PRESSURE` cũng được dùng để ghi lý do bỏ qua. Thời hạn vẫn còn gần nguyên.

| RL | UTC / +07:00 ngày 15-12 | Kết quả | Cache (%) | ms | Số mục `reasoning` vào → gửi |
|---|---|---|---:|---:|---|
| 47946 | 09:31:43 / 16:31:43 | `td-2` 200 sau 6 lần 502 trên XING-8 và 1 lần 404 trên KEYRUO-1 | 6,55 | 423703 | 8 → 0 khi đổi nguồn |
| 47947 | 09:32:14 / 16:32:14 | XING-8 200 | 23,93 | 28779 | 10 → 8 |
| 47957 | 09:34:48 / 16:34:48 | XING-8 200 | 79,05 | 62771 | 11 → 9 |
| 47971 | 09:36:28 / 16:36:28 | XING-8 200 | 70,78 | 42158 | 12 → 10 |
| 48009 | 09:38:56 / 16:38:56 | XING-8 502 rồi 200 | 99,96 | 83039 | 13 → 11 |
| 48039 | 09:39:43 / 16:39:43 | XING-8 200 | 97,81 | 43936 | 14 → 12 |
| 48055 | 09:40:58 / 16:40:58 | XING-8 200 sau khi khởi động lại | 98,76 | 18439 | 15 → 13 |
| 48057, 48058 | 09:40:59–09:41:00 / 16:40:59–16:41:00 | 400, 0 lần gửi | — | 461, 363 | 16 → không gửi |
| 48087, **48088** | 09:46:42 / 16:46:42 | 400, 0 lần gửi | — | 827, 511 | 16 → không gửi |

Mười request trước và RL 48088 cùng `prefix_hash` bắt đầu bằng `8373f971`, `prior_session_turns=0`, `drift_count=0`. Sáu lượt XING-8 dùng cùng dấu key và có sáu `provider_request_id` khác nhau. RL 48055 có 277.015/280.493 token cache và hai timeline SSE kết thúc bằng `response.completed`. Bốn lượt 400 cùng có 4 `invalid_history`, 12 `issuer_mismatch`, 7 gate, ID nhà cung cấp trống và không có timeline SSE. Cache `0/0` không tính được. RL 48088 có 168 mục gồm 28 message, 62 call, 62 output, 16 reasoning. Số lượng call và output bằng nhau chưa xác nhận từng cặp hợp lệ.

Tới RL 48169, phiên có 23 request và kết thúc ở RL 48088 trong log router. Chỉ có ba dòng trước cùng phiên và cùng nhãn `NOV-2`. Mở rộng ra mười dòng `NOV-2` trước đó trên mọi phiên đều thấy 400 và 0 `upstream_call`. Năm mẫu XING-8 sau mốc ở phiên khác (48095, 48097, 48113, 48141, 48144) cùng dấu key với RL 48055 đều 200. Không có lượt tiếp theo cùng phiên để xác nhận phục hồi.

## 4. Truy vết mã nguồn liên repo & phân tích cơ chế

1. **Cách ghi chặng.** [Bộ chọn](../../../app/atoms/L2_domain/routing_candidate_picker/atom.py#L131-L177) tính các gate trước khi chạy vòng gửi. [eligible_candidate](../../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L62-L81) thêm `AttemptTrace` cho gate context. [Executor](../../../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L215-L217) bắt `ReplayBlocked`, gọi [skip_reason](../../../app/atoms/L3_protocol_bridge/replay_route/atom.py#L243-L246) rồi thoát vòng thử của **leg hiện tại**. Vòng ngoài vẫn xét các leg kế tiếp. Nhánh này chỉ ghi diagnostic, không thêm attempt. [Bộ ghi log](../../../app/atoms/L3_protocol_bridge/stream_log_flusher/atom.py#L192-L214) ghép path từ attempts. Khi không có lần gửi, [last_dispatched_attempt](../../../app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py#L32-L36) lấy gate cuối làm nhãn. Vì vậy `NOV-2` xuất hiện ở cột leg và `+5 leg` chỉ rút gọn năm gate giữa đường.
2. **Lịch sử thật.** DSH Desktop `0.3.0-rc.2` lưu `thinkingSignature` trong `@deepseek-ai/dsh-llm-pi-ai/src/replay.ts` (97–106). `@earendil-works/pi-ai` `1.9.0` đưa lại mục này vào input trong `dist/api/openai-responses-shared.js` (252–257). Chỉ đếm `assistant/message → data.message.source.replayState.blocks` đến seq 271, loại bản trùng ở `data.stream`. Trong 16 mục, 14 có `encrypted_content`. Cả hai mục còn lại ở seq 173 lúc 09:31:44.312Z (16:31:44.312 +07:00), ngay sau RL 47946. Mỗi mục có một `summary_text`, không có `content` hiển thị và qua kiểm tra trạng thái hoàn tất. Seq 271 sau RL 48055 có dữ liệu mã hóa. Seq 277/279 và 288/290 xác nhận `replay_blocked` / `invalid_history` ở phía DSH.
3. **Hai đường xử lý khác nhau.** `protocol-bridge/src/protocol_bridge/openai_responses.py` (425–442) chỉ phát lại mục có dữ liệu mã hóa phù hợp. Trên đường dựng lại lịch sử độc lập, [\_history](../../../app/atoms/L3_protocol_bridge/responses_replay/atom.py#L102-L116) vẫn trả `invalid_history` khi thiếu `encrypted_content`, kể cả khi summary hợp lệ. Điều này lệch với [hợp đồng replay](../../../app/atoms/L3_protocol_bridge/responses_replay/ATOM.md#L14-L18). Một request dùng chung kết quả kiểm tra này cho các leg Responses cần dựng lại. [exhausted](../../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L217-L223) trả 400 khi replay bị chặn và chưa gửi lần nào.
4. **Vì sao lỗi xuất hiện sau một lần thành công.** [Sidecar](../../../app/atoms/L3_protocol_bridge/bridge_client_pool/atom.py#L78-L91) lưu dấu nguồn trong RAM. [bind](../../../app/atoms/L3_protocol_bridge/replay_route/atom.py#L102-L131) có thể chọn nguồn đầu khi chưa biết nguồn nào và đầu dây đang bật. Sau khi lượt mới thành công, [AttemptStore](../../../app/atoms/L3_protocol_bridge/replay_route/atom.py#L51-L69) có thể nhận ra mục mới trong khi mục cũ vẫn thiếu dấu nguồn. Lúc này `unverified=True`, [context](../../../app/atoms/L3_protocol_bridge/replay_route/atom.py#L192-L212) yêu cầu dựng lại lịch sử kể cả với XING-8. Đây là giả thuyết phù hợp nhất với mốc khởi động và kết quả §9. Bản vá BUG-02 chỉ ưu tiên key khi đã xác minh đủ nguồn.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG

- **SAI** — Dây bắt đầu ở GRQ-1 hoặc hai leg đầu đã tắt. **ĐÚNG** — Trace ghi cả hai ở bước kiểm tra lịch sử. Đọc `context.skipped_candidate_reason` bên cạnh `attempts`.
- **SAI** — NOV-2 trả 400 vì vượt context. **ĐÚNG** — NOV-2 là gate cuối. Cả 23 leg đều dừng trước HTTP. Nâng trần context không giải quyết lỗi phát lại của hai leg đầu.

## 6. Phán quyết, đề xuất hướng xử lý / giải pháp & hành động đã thực hiện

`ROUTER_OR_BRIDGE_BUG` cho sự khác biệt giữa hai đường xử lý cùng dạng lịch sử. Chỉ cập nhật tài liệu điều tra. Đã đối chiếu [tiền lệ DSH](INV-20261215-004-dsh-summary-only-replay.md) và [tiền lệ đường đi thiếu leg](INV-20261215-007-zcode-issuer-502-512k.md).

- **Khuyến nghị làm ngay** — Dùng trace ở §2 để xem leg bị bỏ qua. Nếu cần tiếp tục công việc ngay, có thể chuyển tóm tắt công việc sang phiên DSH mới, giữ phiên cũ để đối chiếu. Phiên mới có thể mất cache. Khi sửa router, ưu tiên kiểm thử và đồng bộ `responses_replay._history` với hợp đồng cho mục tóm tắt hợp lệ, hoàn tất, không có dữ liệu mã hóa hoặc nội dung hiển thị, vẫn đủ lịch sử user và phản hồi hoặc cặp công cụ. Giữ nguyên đường cùng nguồn. Việc dựng lại có thể giảm cache, diễn ra trước cả hai chế độ `tap_mode`.
- **Cập nhật sau điều tra (0.8.21)** — [Chi tiết Logs](../../design/UI-SPEC.md#14-trang-logs) đã có nhóm “Bỏ qua trước khi gửi” từ diagnostics, tách khỏi bộ đếm attempt. Kiểm chứng bản build bằng Chromium ngoại tuyến với metadata của RL 48088 cho thấy đủ 16 lượt bỏ qua theo thứ tự ghi nhận, 7 chặng bị cổng chặn và 0 lần gửi upstream.
- **Giữ nguyên theo thiết kế** — Giữ `IssuerFence`, thứ tự leg, key, cổng context và kiểm tra cặp công cụ. Không chuyển dữ liệu mã hóa sang nguồn khác. Các điều kiện này áp dụng trước SSE ở cả hai chế độ và bảo toàn đường dùng cache hiện tại.

## 7. Điều kiện dừng / dấu hiệu hỏng

Dừng điều tra nguyên nhân thiếu leg khi đã đối soát đủ 23 quyết định và không có lần gửi. Mở lại nếu một leg có `upstream_call` mà vẫn mất trong `path_full`, hoặc nếu còn `invalid_history` với bản lịch sử hợp lệ không chứa mục chỉ có tóm tắt. Dừng thử bản sửa nếu thay đổi cặp công cụ, bỏ nội dung hiển thị, chuyển dữ liệu mã hóa sai nguồn hoặc làm lệch đường cùng nguồn.

## 8. Chưa làm / Chưa verify

Không có bản chụp `owners`/`unverified` của tiến trình lúc gửi hoặc chỉ số chính xác của mục gây lỗi trong payload gốc. `invalid_history` còn có thể đến từ message không hợp lệ. Hai mục thiếu dữ liệu mã hóa đã xác nhận ở DSH và đủ gây lỗi trong mô phỏng. Chưa gửi lại hội thoại thật, chưa đổi cấu hình, cơ chế replay hay tiến trình phục vụ. Chưa kiểm tra giao diện trên máy chủ đang chạy.

## 9. Kiểm chứng ngoại tuyến

Đã chạy **12/12** kịch bản bằng [exchange](../../../tests/atoms/test_L3_replay_route.py#L74-L88) với [OfflineExchange](../../../tests/integration/test_stream_recovery_contract.py#L64-L101), `httpx.MockTransport`, SQLite tạm, ba leg Responses. Dùng `cli-dsh`, cùng phiên, xoay lần lượt `live`/`buffered` và có/không alias `web_search`. Quan sát trực tiếp `_tap_passthrough` ở từng translator được tạo. Các giá trị trong bảng đều là dữ liệu giả.

| Điều kiện | Ba lượt liên tiếp | Số lần gửi ở lượt cuối |
|---|---|---:|
| Tạo dấu nguồn OLD → thay sidecar trống → đưa OLD cùng hai mục chỉ có tóm tắt vào lượt tạo NEW → dùng OLD + NEW và hai mục đó | 200 → 200 → **400** | 0, ba `invalid_history`, path trống do fixture không có gate context |
| Cùng lịch sử, giữ sidecar qua cả ba lượt | 200 → 200 → 200 | 1 |
| Thay sidecar, giữ OLD và NEW, bỏ hai mục chỉ có tóm tắt khỏi dữ liệu giả | 200 → 200 → 200 | 1 |

Ở ca lỗi, lượt giữa gửi một trong ba mục `reasoning`. Trước lượt cuối chỉ NEW có dấu nguồn. Không có translator mới cho lượt bị chặn, nên `BaseStreamTranslator.feed_sse_line` (tap và `StreamEmitter`), `PreCommitSseShield` và `StreamWireObserver.sequence_number` đều không nhận frame nào của lượt đó.
