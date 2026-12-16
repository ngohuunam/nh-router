# INV-20261216-002 — `502 upstream_http2_stream_error` bị guard ép dừng trước Error Script

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261216-002` |
| **Ngày xảy ra / điều tra** | Bắt đầu `2026-12-16T06:07:22.57Z` (`13:07:22.57 +07:00`); hoàn tất `06:09:32.532Z` (`13:09:32.532 +07:00`); điều tra `2026-12-16` |
| **Request chính** | `req-6da4f32cdbc0497abe62ef4c4bf23e09`, `RL 67640`, `ATT 87437`, diagnostics `356831–356842` |
| **Trace / Session / Turn** | `trc-6da4f32cdbc0497abe62ef4c4bf23e09` / `session-cbbed591-558c-47c8-91e7-c26cd849a912` / `turn_5_96fabc58` |
| **Client / Template / Leg / Provider** | `cli-dsh` / `tpl-dsh` / `CFLAI-1` / `prov-chatflowai`, model `gpt-6.1-sol`, snapshot `156` |
| **Mã lỗi / Cảnh báo** | SSE terminal `error.code=upstream_http2_stream_error`; attempt `502 / 5xx / stop`; `NH_REQUEST_RECOVERY_EXHAUSTED`, `NH_WIRE_ANOMALY` |
| **Phiên bản Router lúc xảy ra** | Chưa xác minh bản phần mềm trong process; source điều tra `0.8.34`, HEAD `d07b11474c93a709d1c4d4693b72e797c40e9fb0`. Routing version `156` không phải version phần mềm |
| **Phán quyết** | `ROUTER_OR_BRIDGE_BUG` (`FIXED_IN_SOURCE 0.8.35`, chưa rollout): guard mã SSE chưa nhận diện ghi đè chuỗi Error Script trước commit |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Request dừng vì `guard_stream_failure()` đặt `force_stop=True` khi `classify_evidence()` không nhận diện mã SSE `upstream_http2_stream_error`. `step_error_script()` trả `stop` ngay khi thấy cờ này, trước cả custom matching lẫn nhóm `5xx` của leg. Đây là quyết định ngoài bảng kịch bản, trái yêu cầu bảng Error Script quyết định hành động.

Snapshot `156` lưu `5xx = retry(times=2) → next_key → next_leg`. Request thực tế chỉ có **một lần gửi**, không retry, không đổi key, không đổi leg. Khi dừng vẫn còn `470047 ms`, `semantic_committed=false`, `tool_committed=false`, `downstream_commit_ms=null`, đang `buffered`. Vì vậy hết deadline, đã commit nội dung, hết lượt retry hoặc hết leg không giải thích được lần dừng này.

Có lỗi upstream thật trong SSE và sequence lùi `0 <= 7`; nhưng việc router bỏ qua kịch bản là lỗi độc lập. Chưa xác định nguyên nhân HTTP/2 trong hạ tầng nhà cung cấp, không suy từ tên mã rằng socket router trực tiếp gặp native HTTP/2 exception.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Chạy tại repo root; chỉ đọc DB, không giải mã credential và không gọi upstream:

```powershell
python.exe -m app.cli --json logs show req-6da4f32cdbc0497abe62ef4c4bf23e09
python.exe -m app.cli --json logs trace req-6da4f32cdbc0497abe62ef4c4bf23e09 --full
python.exe -m app.cli --json client continuity get cli-dsh
@'
import json, sqlite3
from types import SimpleNamespace
from app.atoms.L2_domain.error_script_evidence import classify_evidence
from app.atoms.L2_domain.error_script_classifier import classify_upstream_failure
from app.atoms.L2_domain.error_script_engine import guard_stream_failure, step_error_script
from app.atoms.L2_domain.error_script_rules import ErrorScriptCursor
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
c.row_factory = sqlite3.Row
rid = 'req-6da4f32cdbc0497abe62ef4c4bf23e09'
r = c.execute('select id,session_id,config_version from request_logs where request_id=?', (rid,)).fetchone()
for x in c.execute('select id,ts_utc,event_code,context_json from diagnostic_events where request_id=? order by id', (rid,)):
    print(dict(x))
s = json.loads(c.execute('select snapshot_json from routing_versions where version=?', (r['config_version'],)).fetchone()[0])
script = s['leg_states']['CFLAI-1']['error_script']
print(json.dumps(script))
for op, order in (('<', 'desc'), ('>', 'asc')):
    sql = '''select r.id,r.timestamp,r.input_tokens,r.cached_tokens,r.latency_ms,r.prefix_hash,
                    a.provider_request_id,a.status_code,a.error_code,a.script_action
             from request_logs r join request_attempts a on a.request_log_id=r.id
             where r.session_id=? and a.leg_id='CFLAI-1' and r.id ''' + op + ' ? order by r.id ' + order + ' limit 10'
    for x in c.execute(sql, (r['session_id'], r['id'])):
        print(dict(x))
terminal = {'type':'error','sequence_number':0,'code':'upstream_http2_stream_error',
            'message':'Synthetic transport failure','param':None}
exc = SimpleNamespace(sse_terminal=True, terminal_error=terminal)
cls = classify_upstream_failure(status_code=502, body_text=json.dumps(terminal),
                               sse_terminal=True, terminal_error=terminal)
guarded = guard_stream_failure(cls, status=502, body=json.dumps(terminal), exc=exc)
cursor = ErrorScriptCursor('CFLAI-1','synthetic-0',1,('synthetic-0',))
print(classify_evidence(terminal), cls, guarded)
print(step_error_script(cursor, guarded, script, ('synthetic-0','synthetic-1'), unified=True).directive)
'@ | python.exe -
```

Probe dùng message tổng hợp, không khẳng định là raw message của request. DB chỉ giữ shape `message=str(len=29)`; mã lỗi và cấu trúc trường là bằng chứng thật.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### Target

- Attempt `87437`: bắt đầu `06:07:22.598Z` (`13:07:22.598 +07:00`), latency `129820.571 ms`; request tổng `129956.287 ms`.
- Provider request IDs: `877f13fe-76f5-43c7-8fc6-06439b4b692c, 77ef7a89-8f63-4657-abab-b00eb4d8baff`. Đây là hai giá trị header trong **một** router dispatch, không phải hai retry của router.
- Fingerprint `eae183079feb8ed0`; không giải mã hoặc in secret.
- Diagnostic `356840`, `06:09:32.523Z` (`13:09:32.523 +07:00`): `recovery_mode=buffered`, `recovery_outcome=script_stop`, `dispatch_count=1`, `same_pair_retry_count=0`, `route_change_count=0`, `deadline_remaining_ms=470047`, `provider_reserve_ms=60000`.
- `semantic_committed=false`, `tool_committed=false`, `completed=false`, `cancellation_source=''`; tám heartbeat, header downstream đầu `15012 ms`, upstream headers `4703 ms`, upstream byte `4706 ms`. Heartbeat/header không phải commit nội dung.
- `upstream_res` có 9 events: created, in_progress, output_item.added, content_part.added, output_text.delta, output_text.done, content_part.done, output_item.done, error. Terminal sequence `0` sau `7`; không có usage. Wire observer cũng dựng 3 events client ở bộ đệm; đây không phải xác nhận socket đã phát nội dung.
- `input_tokens=cached_tokens=0` do chưa có usage: cache target **N/A**, không kết luận cache hit bằng 0%.

### Cùng session và cùng leg

Trong snapshot truy vấn có 16 request cùng session. Trước target chỉ có RL `67619` (499, không attempt, prefix `96718a0ca6ebfbce5e4523447974b041`); không có lần gửi `CFLAI-1` trước target. Đối chiếu 10 request tiếp theo cùng session/leg, tất cả kết thúc 200 và `drift_count=0`:

| RL | Hoàn tất `+07:00` (UTC = local − 7 giờ) | Input / Cached | Cache | Latency request ms |
|---:|---|---:|---:|---:|
| 67690 | 13:11:46 | 56387 / 38528 | 68.33% | 10175.88 |
| 67705 | 13:12:06 | 69964 / 0 | 0.00% | 8952.67 |
| 67713 | 13:12:50 | 71017 / 38528 | 54.25% | 41913.62 |
| 67719 | 13:13:08 | 71160 / 56192 | 78.97% | 13614.83 |
| 67739 | 13:14:55 | 109165 / 70912 | 64.96% | 96772.66 |
| 67760 | 13:15:35 | 109899 / 71296 | 64.87% | 22253.64 |
| 67791 | 13:18:02 | 123862 / 123776 | 99.93% | 104865.36 |
| 67815 | 13:19:15 | 123247 / 0 | 0.00% | 19470.85 |
| 67830 | 13:20:03 | 124524 / 109056 | 87.58% | 19354.58 |
| 67843 | 13:20:40 | 139329 / 56192 | 40.33% | 19356.47 |

Prefix tất cả là `3a9927863944e5e19cc4cd7156ea7c18`, giống target. Tổng cache theo token `564480 / 998554 = 56.53%`; chưa điều tra nguyên nhân biến động cache. Hai request đầu dùng fingerprint `93cb18a88036b660`; RL `67713` thử hai key trả 429 rồi thành công trên `eae183079feb8ed0`; các request sau dùng fingerprint này. Vì thế không có bằng chứng key target chết.

Đối chứng RL `67791`: attempt đầu `502 server_error / retry`, attempt sau cùng cặp trả 200; provider request IDs lỗi `a7503ec4-4769-4906-a39f-e21ef2411cb1, 2c8ef483-6aa7-4359-8c85-e0e4e6c7ec50`, thành công `fd75a17c-aede-4133-aa42-63679f609393, 36561a03-2c56-4e4a-a346-72366dd8d16e`. R156 dùng tới RL `67739`, từ RL `67760` là r157; không gán cấu hình mới cho target. Trong cửa sổ truy vấn `04:00–07:00Z` (`11:00–14:00 +07:00`), CFLAI-1 có một `502 upstream_http2_stream_error/stop` và một `502 server_error/retry`.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

Source đã được Graphify index đúng HEAD `d07b11474c93a709d1c4d4693b72e797c40e9fb0`, không có thay đổi source trong phiên này.

1. [stream_buffered_recovery/atom.py:47](../../../app/atoms/L3_protocol_bridge/stream_buffered_recovery/atom.py#L47): khi translator có `terminal_error`, lấy `classify_terminal_stream_error(error)[0] or extract_sse_error_status(error)`. Unknown code cho status nhận diện `0`, extractor fallback thành 502. Đây là lỗi terminal trong SSE; nhãn Wire `upstream_http_5xx` không chứng minh HTTP handshake gốc là 502.
2. [error_script_evidence/atom.py:25](../../../app/atoms/L2_domain/error_script_evidence/atom.py#L25): `_RELAY = ('upstream_error', 'upstream_stream_read_error')`; thiếu `upstream_http2_stream_error`. Với code đó và message trung tính, `classify_evidence()` trả `ErrorEvidence(status=0, wire_code='stream_error', loop=False, relay=False)`.
3. [upstream_stream_outcome/atom.py:154](../../../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L154) giữ terminal dưới `_SseTerminalError`. [upstream_stream_outcome/atom.py:193](../../../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L193) áp dụng guard khi unified stream errors bật.
4. [error_script_engine/atom.py:55](../../../app/atoms/L2_domain/error_script_engine/atom.py#L55): `if not evidence.status ...: return replace(cls, force_stop=True)`. Class ban đầu là `5xx`, không `force_stop`; chính guard đổi cờ.
5. [error_script_engine/atom.py:113](../../../app/atoms/L2_domain/error_script_engine/atom.py#L113): `if classification.force_stop: return ErrorScriptDecision("stop", base_cur, script_action="stop")`. Dòng này chạy trước lấy script, custom matching và bước retry. Vì vậy telemetry gọi là `script_stop` dù lệnh stop thực tế phát sinh từ guard, không từ bảng người dùng.

Snapshot `156` có `leg_states.CFLAI-1.error_script.5xx = retry(2) → next_key → next_leg`. Custom rule `cr-mxog9bfj-1` chỉ khớp 502 chứa `Upstream request failed`, retry 4 lần, delay 3000 ms rồi next_key/next_leg. Không đủ raw message để chứng minh rule đó khớp target; dù không khớp, nhóm `5xx` vẫn phải được xét. Guard hiện chặn **cả hai**.

`IR-03`: target `openai → openai_responses` là đường dịch/replay. Cơ chế guard nằm sau translator, nên áp dụng cả tap/replay trong buffered. Kiểm chứng ngoại tuyến §9 phân biệt thêm live direct sau commit: trường hợp đó dừng để tránh phát lặp nội dung là ranh giới cần giữ.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| `NH_REQUEST_RECOVERY_EXHAUSTED` nghĩa là hết thời gian hoặc hết lượt | Còn 470047 ms, dispatch 1; outcome là `script_stop` |
| Đã có text delta trên wire nên router bắt buộc dừng | Text vẫn trong buffered; semantic/tool chưa commit, tám heartbeat không phải commit nội dung |
| Bảng `5xx` được cấu hình stop | R156 lưu retry(2) → next_key → next_leg; guard trả stop trước khi đọc bảng |
| Hai provider request IDs nghĩa router đã retry | Chỉ có một ATT và dispatch_count=1; hai giá trị header không chứng minh router retry |
| Mọi 502 đều được xử lý giống nhau | SSE code lạ bị guard ép stop; đối chứng server_error retry thành công |
| Sequence regression là lý do guard dừng | Guard xét evidence status của terminal; không đọc sequence_number. Drift là warning độc lập cần giữ |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Phán quyết `ROUTER_OR_BRIDGE_BUG`:** router không thi hành kịch bản đã lưu cho lỗi SSE trước commit. Lỗi upstream HTTP/2 và sequence regression là bằng chứng khác, không biện minh cho việc bỏ qua script.

| Nhóm | Hành động | Cache-Safe / tap-replay |
|---|---|---|
| **Khuyến nghị làm ngay** | Sửa phân loại mã SSE hạ tầng đã xác minh và quyền áp dụng Error Script trước commit ở `error_script_evidence` / `error_script_engine`; regression phải kiểm retry cùng key trước đổi key/leg và custom rule. Tránh coi mọi unknown SSE là transient chỉ vì fallback 502 | Giữ payload/header/cache identity khi same-pair retry; chỉ đổi cặp theo bảng và qua gate/issuer/budget; kiểm cả tap=False/True |
| **Tùy chọn tối ưu** | Bổ sung telemetry phân biệt `force_stop` do guard với lệnh stop của bảng; đối chiếu provider request IDs với nhà cung cấp nếu cần xác định nguyên nhân HTTP/2 | Metadata không đổi prompt cache, cùng tác dụng ở tap/replay; chưa thực hiện |
| **Giữ nguyên theo thiết kế** | Giữ giới hạn thời gian/byte/lượt gửi, issuer, ranh giới sau semantic/tool commit, các guard auth/quota/policy và warning sequence | Không ignore event/warning, không tăng shield cap hay xoay key sớm; live sau commit vẫn không retry mạng |

Giai đoạn điều tra đã đọc DB read-only, đối chiếu routing snapshot, 10 request lân cận và source, chạy probe classifier tổng hợp. Sau yêu cầu sửa, bản vá `0.8.35` bổ sung đúng `upstream_http2_stream_error` vào `_RELAY` tại `app/atoms/L2_domain/error_script_evidence/atom.py:25`; không sửa guard hoặc thêm ngoại lệ định tuyến. Các caller dùng chung nhận `502/server_error` và đi tới bảng đã lưu. Không sửa config/live hoặc restart process.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Mở bản vá khi lỗi `upstream_http2_stream_error` trước commit vẫn dừng trước chuỗi retry đã lưu, còn budget và không có denial xác định.
- Bản vá phải bị bác nếu gửi lại sau semantic/tool commit, lộ nội dung của attempt buffered lỗi, làm biến đổi payload của retry cùng cặp, hoặc biến auth/policy thành retry vô điều kiện.
- Không coi thêm pattern vào ignore list hoặc đổi log `stop` thành `retry` là sửa lỗi thực thi.
- Dừng trước probe upstream có phí, giải mã secret hoặc ghi dữ liệu live ngoài phạm vi điều tra.

## 8. Chưa làm / Chưa verify

- Đã sửa source `0.8.35` và kiểm chứng ngoại tuyến; chưa rollout hoặc xác nhận process live đã nạp bản vá. Chưa build executable native, chỉ đồng bộ manifest/lockfile.
- Chưa xác minh version phần mềm của process lúc xảy ra request; chưa lấy raw message upstream hoặc receipt socket/client. Trace xác nhận trạng thái buffered và chưa commit semantic.
- Không chứng minh custom rule `Upstream request failed` khớp target; quy tắc chung `5xx` đã đủ chỉ ra hành vi bỏ qua bảng.
- Không xác minh historical eligibility của mọi credential hoặc khả năng thành công của từng leg dự phòng. Chốt dừng xảy ra trước các bước đó; không suy đổi key/leg chắc chắn cứu được.
- Chưa xác định nguyên nhân HTTP/2 ở nhà cung cấp hoặc nguyên nhân cache biến động. Không gọi request trả phí, không sửa Harness hay cấu hình nhà cung cấp.

## 9. Kiểm chứng ngoại tuyến

Probe trực tiếp ba mã tổng hợp, cùng cấu trúc và message trung tính: `upstream_http2_stream_error → evidence.status=0 → force_stop=True → stop`; `upstream_stream_read_error → 502 → retry`; `server_error → 502 → retry`. Dùng script lấy từ snapshot 156 và key giả, không chạm secret.

Kiểm bridge qua `httpx.MockTransport`, SQLite tạm và translator thật: 8 ca gồm direct/buffered × tap=False/True × hai mã `upstream_http2_stream_error`/`upstream_stream_read_error`. Buffered với mã HTTP/2 chỉ gửi một lần và dừng dù custom rule khớp yêu cầu retry; mã read-error retry cùng cặp thành công, giữ nguyên URL/headers/serialized payload, không phát nội dung attempt lỗi. Direct sau nội dung vẫn chỉ gửi một lần. Mọi stream đóng đúng một lần, slot trả đủ.

Lần chạy đầu có `4 passed, 4 failed in 41.75s`: bốn ca buffered đạt, bốn ca direct sai assertion của probe vì `response.attempts` là snapshot trước khi iterator live chốt, nên `script_action` tại snapshot còn rỗng. Đã bỏ yêu cầu đọc trạng thái chốt từ snapshot đó, giữ assertion một dispatch và nội dung wire; không sửa production.

Lần cuối `python.exe -m pytest -q C:/Users/ngohu/AppData/Local/Temp/test_inv_20261216_002.py tests/test_design_spec.py --tb=short` đạt **23 passed in 75.49s** (8 probes + 15 design guards). Probe là tệp tạm, không thêm test/mã nguồn vào repo; tái hiện classifier bền vững ở §2. `git diff --check` sạch, thay đổi repo chỉ có hồ sơ này và INDEX. Không dùng mô phỏng thay cho nghiệm thu upstream thật.

### Bằng chứng bản vá 0.8.35

- RED trước sửa classifier: `20 failed, 131 passed in 7.15s`. Các ca dương HTTP/2 trả evidence 0, bridge dừng trước bảng và formatter phát `stream_error`. Hai giả định test được sửa: JSON trùng khóa có `invalid_api_key` vẫn có thể trả denial 401 (không được thành relay), và test deadline cần monotonic clock thực sự tiến tới 600 giây.
- GREEN cụm classifier/engine/terminal/cache-pause/budget/integration/B1–B9/design-version: **302 passed, 1 deselected in 49.87s**. B10 loại vì đồng bộ version bắt buộc chạm manifest/lockfile và tài liệu UI; không đổi `ui/src/`, không nới guard. Atom production vẫn 243 dòng, trạng thái `IMPLEMENTED` chờ B10 trên cây tích hợp phù hợp.
- Regression bền vững `tests/integration/test_http2_stream_script.py`: direct trước nội dung và buffered, mỗi nhánh tap=False/True, nhóm `5xx` và custom rule có nhóm mặc định `stop`. Từng key retry(2), sau đó next_key rồi next_leg: 6 lần lỗi trên main, lần thứ 7 thành công trên backup. Same-pair giữ URL/toàn bộ headers/serialized payload; payload giữ nguyên qua chuyển cặp. Nội dung và sidecar của buffered attempt lỗi không lọt ra ngoài. Direct sau nội dung chỉ gửi một lần, phát đúng một terminal `server_error` kèm `upstream_code`, không completion giả. Stop tường minh, dispatch cap và deadline vẫn dừng.
- Web build PASS (`222` modules, `16.56s`), Vitest **49 files / 261 tests PASS** (`76.68s`). Chỉ đồng bộ version; chưa nghiệm thu UI browser hoặc upstream thật.
- Caller regression **245 passed in 30.26s**, gồm `test_stream_recovery_contract`, `test_unified_recovery_errors`, `test_unified_recovery_bridge`, `test_unified_recovery_telemetry`, `test_continuity_relay`, post-byte/live/precommit-shield/outcome và custom-rules. Các nhánh legacy buffered, auth/quota, byte cap, deadline, cancellation và giữ sidecar tiếp tục qua kiểm chứng.
