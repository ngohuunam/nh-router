# INV-20261215-009 — RL 48721 chỉ hiện GRQ-1 dù đã xét 23 leg

| Trường | Giá trị |
|---|---|
| Mã hồ sơ | `INV-20261215-009` |
| Ngày xảy ra / điều tra | `2026-12-15 11:04:24.569Z` (`18:04:24.569 +07:00`) / 2026-12-15 |
| Request chính | `req-bd5b94b9b15746cfa25000191a647247` · RL 48721 · attempt 61930 · diagnostics 161066–161092 |
| Chuỗi liên quan | 10 request trước, 2 request sau cùng session; 10 trước, 2 sau cùng nhãn GRQ-1; cutoff RL 48843 |
| Session / Turn | `session-bf4034ea-edd4-42bb-9324-342c4b046cc6` / `turn_11_6cf4e15d` |
| Client / Template | `cli-dsh` / `tpl-dsh` / `TEXT_TOOL` / r135 |
| Leg / Provider được ghi ở request | `GRQ-1` / `prov-groq-free` / `openai/gpt-oss-120b`; chỉ là gate, không gửi |
| Mã lỗi / Cảnh báo | HTTP 400; `replay_blocked` / `invalid_history` theo nhánh code; `NH_REQUEST_DEADLINE_PRESSURE` INFO; 0 WARNING/ERROR |
| Phiên bản Router lúc xảy ra | Startup gần nhất trong DB: `0.8.20` lúc `09:40:37.364Z` (`16:40:37.364 +07:00`); không suy version tiến trình từ version đang sửa trên đĩa |
| Phán quyết | `ROUTER_OR_BRIDGE_BUG` · xử lý lịch sử replay và cách gán nhãn/path làm khuất các leg bị bỏ qua |

## 1. Tóm tắt kết luận

Request không gọi model nào. `path_full = GRQ-1 (gate)` vì chỉ một `AttemptTrace` được lưu: context ước tính `86298 > 8000`. Cả 21 lượt bỏ qua replay nằm trong diagnostics INFO; XING-8 tắt trên dây nằm trong diagnostic DEBUG. Tổng cộng đủ 23 leg, không thiếu cấu hình.

Dây r135: hook UA → XING-8 (tắt riêng trên dây) → KEYRUO-1 → tpl-free-good (19 leg) → td-2 → FAN-5. Ba leg Responses KEYRUO-1, td-2, FAN-5 cùng bị `invalid_history`. Mười tám leg còn lại trong dây con bị `issuer_mismatch` trước translation/HTTP. Router kết thúc `no_candidate`, `dispatch_count=0`, `deadline_remaining_ms=598886`, `semantic_committed=false`. Tổng latency 1105,290 ms. Đây không phải hết timeout hay model GRQ-1 trả lỗi.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng

Tại thư mục gốc repo, chỉ đọc DB, không lấy prompt hay secret:

```powershell
$rid = 'req-bd5b94b9b15746cfa25000191a647247'
C:\Python314\python.exe -m app.cli --json logs show $rid
$trace = C:\Python314\python.exe -m app.cli --json logs trace $rid --full | ConvertFrom-Json
$trace.data.diagnostics | Where-Object { $_.event_code -eq 'NH_REQUEST_DEADLINE_PRESSURE' } |
  Select-Object id,leg_id,@{Name='reason';Expression={$_.context.skipped_candidate_reason}}
```

Không lọc từ WARNING: truy vấn đó trả 0 sự kiện và bỏ mất toàn bộ lý do replay.

```powershell
@'
import json, sqlite3
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
q = c.execute
rid = 'req-bd5b94b9b15746cfa25000191a647247'
n,sid,ver = q('select id,session_id,config_version from request_logs where request_id=?',(rid,)).fetchone()
snap = json.loads(q('select snapshot_json from routing_versions where version=?',(ver,)).fetchone()[0])
for t in snap['templates']:
    if t['id'] in ('tpl-dsh','tpl-free-good'):
        print(t['id'], t['items'])
for col,val in [('session_id',sid),('leg_id','GRQ-1')]:
    for op,order in [('<','desc'),('>','asc')]:
        print(col,val,op,q(f'''select id,datetime(timestamp,'unixepoch'),leg_id,status_code,
            input_tokens,cached_tokens,round(100.0*cached_tokens/nullif(input_tokens,0),2),
            round(latency_ms),prefix_hash,provider_request_id,drift_count from request_logs
            where {col}=? and id{op}? order by id {order} limit 10''',(val,n)).fetchall())
print(q('''select leg_id,event_code,json_extract(context_json,'$.skipped_candidate_reason')
    from diagnostic_events where request_id=? order by id''',(rid,)).fetchall())
'@ | C:\Python314\python.exe -B -X utf8 -
```

Snapshot chỉ lưu routing, không có khóa `providers`; giao thức catalog hiện tại phải đọc riêng và không coi là snapshot catalog lịch sử.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

| Leg | Quyết định của RL 48721 | Bằng chứng |
|---|---|---|
| XING-8 | Tắt riêng trên dây (`enabled=false`) | r135; diagnostic 161068 “Leg đang tắt trên dây này” |
| GRQ-1 | Context 86298 vượt 8000 | 161069; attempt 61930 `gate_blocked`, status 0 |
| KEYRUO-1, td-2, FAN-5 | `invalid_history` | 161070, 161089, 161090 |
| BEA-1, UNO-1, AHM-1, AGN-1, REQ-1, BAZ-1, MAL-1 | `issuer_mismatch` | 161071–161077 |
| leg-inferway-qwen4-35b-a3b-uncensored, leg-inferway-qwen3-8-27b-uncensored | `issuer_mismatch` | 161078–161079 |
| ZRO-1, ORC-1, GEM-1, ZAI-1, KIO-1, NOV-1, ZAI-2, NOV-2, THB-1 | `issuer_mismatch` | 161080–161088 |

161091 ghi `recovery_mode=buffered`, `recovery_outcome=no_candidate`, 0 heartbeat và 0 dispatch. 161092 ghi `upstream_req.skipped=true`, `stream_started=false`, `client_req.schema_ok=true`. Input có 61 mục: 20 message, 17 function_call, 17 function_call_output, 7 reasoning; 122 tool. Chưa chứng minh từng cặp tool hợp lệ chỉ bằng tổng đếm.

| RL | UTC / +07:00 ngày 15-12 | Kết quả | Latency ms | Cache |
|---|---|---|---:|---|
| 48577 | 10:38:30 / 17:38:30 | XING-8 200 | 69613 | 71424/75273 = 94,89% |
| 48635 | 10:48:53 / 17:48:53 | XING-8 sáu lần 503, KEYRUO-1 404, td-2 200 | 86999 | 0/86980 = 0% |
| 48640 | 10:49:18 / 17:49:18 | XING-8 ba lần 503; 4 invalid_history, 18 issuer_mismatch; request 502 | 23025 | N/A |
| 48660 | 10:51:33 / 17:51:33 | XING-8 502 | 29596 | N/A |
| 48686, 48687, 48689, 48691, 48692, 48694 | 10:59:26–11:00:41 / 17:59:26–18:00:41 | XING-8 502; cùng 4 invalid_history và 18 issuer_mismatch mỗi request | 7373–17967 | N/A |
| 48717, 48719 | 11:03:57, 11:04:20 / 18:03:57, 18:04:20 | XING-8 502; r134 | 17388, 21483 | N/A |
| 48720, **48721** | 11:04:23, 11:04:24 / 18:04:23, 18:04:24 | r135, 400, 3 invalid_history + 18 issuer_mismatch, 0 dispatch | 1261, **1105** | N/A |
| 48737, 48738 | 11:06:09, 11:06:11 / 18:06:09, 18:06:11 | Cùng mẫu 400, 0 dispatch | 1011, 1222 | N/A |

Mười request trước target cùng session là 48720, 48719, 48717, 48694, 48692, 48691, 48689, 48687, 48686, 48660. Chỉ có hai request sau ở cutoff; cùng session và GRQ-1 chỉ có bốn request 48720/48721/48737/48738, không đủ ±5 nên đã mở rộng đối chiếu GRQ-1 toàn DB (10 trước, 2 sau). Các request GRQ-1 ở phiên khác không được đồng nhất nguyên nhân chỉ vì cùng HTTP 400.

Bốn request 400 có cùng `prefix_hash=635005fd7ed2fe6a8dcc23ff9b29f5ac`, provider request ID trống, input/cached đều 0, drift 0. Cache `0/0` là N/A. Tám lượt XING-8 ngay trước r135 có tám provider request ID khác nhau; có HTTP thật nhưng không có usage để tính cache.

Ở 48635, wire reasoning từ 5 → 0 khi chuyển td-2, kết thúc `response.completed`. Từ 48640 có 7 reasoning inbound → 5 upstream khi còn gửi XING-8. Việc xuất hiện hai mục không được gửi phù hợp tiền lệ mục chỉ có summary sau td-2; chưa có payload gốc để khẳng định chính xác hai mục này thiếu ciphertext.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

- [ReplayRoute.context](../../../app/atoms/L3_protocol_bridge/replay_route/atom.py#L194-L214) giữ đường cùng issuer; nếu cần dựng lại thì yêu cầu cả nguồn và đích là Responses. Đích Chat/Gemini bị `issuer_mismatch` trước translation. Nhánh allowlist hiện không tự hạ cấp sang Chat.
- [compatible_payload](../../../app/atoms/L3_protocol_bridge/responses_replay/atom.py#L154-L176) gọi `_history`; [điều kiện reasoning](../../../app/atoms/L3_protocol_bridge/responses_replay/atom.py#L102-L116) trả `invalid_history` khi chưa completed hoặc thiếu `encrypted_content`. Message rỗng/sai cũng có thể trả cùng mã. Chỉ từ mã lỗi không được kết luận chính xác trường hỏng.
- [Executor](../../../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L215-L217) bắt ReplayBlocked rồi xét leg tiếp theo. [skip_reason](../../../app/atoms/L3_protocol_bridge/replay_route/atom.py#L245-L248) chỉ ghi diagnostic INFO, không thêm attempt. Đây là lý do không thấy 21 leg trong path.
- [eligible_candidate](../../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L61-L81) không thêm attempt cho tuyến tắt nhưng thêm gate context GRQ-1. [stream_log_flusher](../../../app/atoms/L3_protocol_bridge/stream_log_flusher/atom.py#L192-L214) dựng path từ attempts. [last_dispatched_attempt](../../../app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py#L32-L36) trả gate cuối khi chưa hề dispatch, nên gán nhãn GRQ-1/model gpt-oss-120b cho cả request.
- [exhausted](../../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L219-L224) trả HTTP 400 với `replay_blocked` nếu replay bị chặn và chưa gửi. Request metadata-only không lưu final_error_message nên cần đọc diagnostics/code; không quy HTTP 400 này cho Groq.

Lỗi xảy ra trước SSE. `tap_mode=False` (StreamEmitter), `tap_mode=True` (feed_sse_line), PreCommitSseShield và StreamWireObserver không nhận frame upstream nào của target; không có vị trí chèn sự kiện hay sequence upstream để so sánh. Không nghi lỗi tầng dịch SSE, không sửa ignore list. Tiền lệ [INV-20261215-008](INV-20261215-008-dsh-missing-legs.md) đã có mô phỏng cả hai chế độ; không dùng kết quả đó để tuyên bố đã replay payload thật của RL 48721.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG

- **SAI:** Router chỉ chọn GRQ-1 và quên toàn bộ model khác. **ĐÚNG:** Đủ 23 quyết định; path chỉ phản ánh một gate attempt. Có 21 lượt skip replay ở INFO và một tuyến tắt ở DEBUG.
- **SAI:** Groq trả 400 hoặc hết timeout. **ĐÚNG:** Router tự dừng trước mọi lần gửi, còn 598886 ms; Groq chưa nhận request.
- **SAI:** Bật lại XING-8 hoặc thêm retry sẽ chữa hết. **ĐÚNG:** Trước khi tắt, XING-8 đang nhận 503 và các tuyến sau đã bị invalid_history; cần giải quyết khả năng dựng lại lịch sử.
- **SAI:** `invalid_history` tự chứng minh DSH gửi sai schema. **ĐÚNG:** Wire inbound schema_ok; đây là điều kiện chặt hơn ở replay, đã có tiền lệ bất nhất với đường cùng nguồn.

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

Phán quyết `ROUTER_OR_BRIDGE_BUG` cho vấn đề replay/failover và nhãn đường đi; lỗi upstream 503 ở các request trước là tác nhân khiến cần failover, không phải HTTP của target. Chưa đủ bằng chứng để chọn duy nhất item lỗi trong payload target.

- **Làm ngay:** Mở chi tiết Logs → “Bỏ qua trước khi gửi” trên UI có artifact 0.8.21 trở lên hoặc dùng trace ở §2. Nếu cần tiếp tục ngay, chuyển bản tóm tắt công việc sang phiên mới; phiên mới có thể mất cache cũ. Không tự đổi config hoặc bỏ lịch sử trong phiên hiện tại. Việc tra log Cache-Safe và không khác nhau giữa hai tap_mode.
- **Tùy chọn tối ưu:** Hoàn thiện bản vá [replay fallback](../../backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md), trước hết kiểm lại `_history` với summary-only hợp lệ và đủ tool history, sau đó cơ chế hạ cấp tường minh khi replay không dựng được. Phải bảo toàn message/tool và kiểm ciphertext theo nguồn; chỉ dựng payload khác khi thật sự đổi nguồn. Có rủi ro cache lạnh/giảm chất lượng khi hạ cấp; phải đo cả tap_mode trước rollout. Không coi tên/version trong kế hoạch là bản vá đã phát hành.
- **Giữ nguyên theo thiết kế:** Giữ fence không gửi ciphertext sai issuer, sticky key/leg, gate context và ngân sách; không nâng khống GRQ-1 8000, không retry vô hạn. Áp dụng trước cả hai tap_mode, bảo toàn cache của đường cùng nguồn.

Đã thực hiện: truy vấn read-only, kiểm code hiện tại, hai probe synthetic ngoại tuyến, lưu hồ sơ và chỉ mục. Chỉ sửa tài liệu trong phiên này.

## 7. Điều kiện dừng / Dấu hiệu hỏng

Đủ bằng chứng kết thúc câu hỏi “các leg khác đâu” khi tổng 1 tắt + 1 gate + 3 invalid_history + 18 issuer_mismatch = 23 và dispatch=0. Mở lại khi một leg có upstream_call mà bị mất khỏi attempt/path, hoặc lịch sử đã được xác minh hợp lệ vẫn bị replay chặn. Không dùng bỏ ciphertext hàng loạt hoặc tăng context giả để làm phép thử xanh.

## 8. Chưa làm / Chưa verify

Chưa đọc payload gốc/DSH replayState của phiên này, chưa xác định chính xác item gây invalid_history hay owners trong RAM, chưa gửi lại upstream thật. Chưa sửa replay, cấu hình, DB live, restart/reload hoặc xác minh artifact UI đang được server phục vụ. Startup 0.8.20 là bằng chứng lịch sử, không phải health check thời điểm kết thúc điều tra. Các chỉnh sửa 0.8.23 đồng thời trong workspace do công việc khác không thuộc phiên điều tra này.

## 9. Kiểm chứng ngoại tuyến

Hai probe gọi trực tiếp `compatible_payload(..., resume_interrupted=True)` trên dữ liệu giả có user → reasoning summary → assistant → user: thiếu ciphertext trả `(None, 'invalid_history')`; thêm `OFFLINE_SYNTHETIC_CIPHERTEXT` trả payload và `compatible_without_summary`. Không gọi HTTP, không chứng minh payload thật có cùng item lỗi.

Kiểm chứng tài liệu: `C:\Python314\python.exe -m pytest -q tests/test_design_spec.py` đạt **15/15** (1,10 giây). `git diff --check -- docs/investigations/INDEX.md` không báo lỗi khoảng trắng. Không thay đổi mã nguồn hoặc version trong phiên này.
