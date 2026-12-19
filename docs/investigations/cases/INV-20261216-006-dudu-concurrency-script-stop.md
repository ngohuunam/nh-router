# INV-20261216-006 — DUDU gateway_concurrency_limit bị guard SSE chặn trước Error Script

> **Cập nhật bản vá 0.8.37 — 2026-12-16:** đã sửa shared classifier theo yêu cầu người dùng để mã chính xác `gateway_concurrency_limit` đi qua Error Script trước commit. Mục1–9 ghi trạng thái điều tra trước vá trên runtime0.8.36; kết quả bản vá và giới hạn triển khai ở mục10. `/health` kiểm lúc `12:02Z` (`19:02 +07:00`) vẫn0.8.36; backend đang chạy chưa nhận bản vá.

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261216-006` |
| **Ngày xảy ra / điều tra** | Bắt đầu `2026-12-16T10:26:51.615Z` (`17:26:51.615 +07:00`), kết thúc `10:27:22.615Z` (`17:27:22.615 +07:00`); điều tra ngày `2026-12-16` |
| **Request chính** | `req-5a776755ffe64452a60308bedd107cf9`; `request_logs.id=71921`, `request_attempts.id=102767`, diagnostics `419959..419972` |
| **Chuỗi liên quan** | Target là request đầu của session; lấy 10 request sau cùng session và leg, cùng 10 request trước trên leg nhưng khác session |
| **Session / Turn** | `session-cf82581f-7c64-48b8-9633-3b0be8559e73` / `turn_5_a7ffe73a` |
| **Client / Template / Leg / Provider** | `cli-dsh` / `tpl-dsh` / `DUDU-1` / `prov-duduplus-cv`, model `gpt-6.3-astra` |
| **Mã lỗi / Cảnh báo** | `502`, `5xx`, `gateway_concurrency_limit`, `script_action=stop`; `NH_REQUEST_RECOVERY_EXHAUSTED` ở INFO, `recovery_outcome=script_stop`; warning/drift đều 0 |
| **Phiên bản Router lúc xảy ra** | `0.8.36`: startup `system_events.id=2111`, `10:15:00.717Z` (`17:15:00.717 +07:00`), và `/health` lúc điều tra vẫn `0.8.36` |
| **Phán quyết** | `ROUTER_OR_BRIDGE_BUG`, `FIXED_IN_SOURCE 0.8.37`; upstream báo giới hạn concurrency, nhưng chi tiết giới hạn upstream chưa xác minh. Chưa restart/rollout backend live; xem mục10 |

## 1. Tóm tắt kết luận (Đọc 30 giây)

RL71921 chỉ gửi upstream **một lần**, nhận terminal `response.failed` mang mã `gateway_concurrency_limit`, rồi dừng trước retry. Snapshot lịch sử **r166** thật sự có `5xx → retry(2) → next_key → next_leg`; `stream_error` cũng có retry. Vì vậy không phải bảng người dùng thiếu retry.

Nguồn gây dừng là guard terminal SSE đứng trước bảng: mã này chưa nằm trong tập relay được nhận diện; terminal không khai báo type/status và không có bằng chứng transient được classifier chấp nhận sẽ trả evidence `status=0`. `guard_stream_failure()` đặt `force_stop=True`; `step_error_script()` trả `stop` trước cả custom matcher lẫn nhóm `5xx`. Cùng mã với **HTTP 502 thật** hoặc terminal có **status 502 có cấu trúc** đi qua guard và thực thi retry trong probe ngoại tuyến.

Tại lúc dừng còn **568.992 ms**, `dispatch_count=1`, chưa có semantic/tool commit; đã phát 2 heartbeat. Không có dấu hiệu hết deadline, ngắt client, chạm trần lượt hoặc `buffer_byte_limit`. Đây là mã lỗi khác với [INV-20261216-005](INV-20261216-005-dudu-buffer-byte-script-stop.md). Runtime đã chạy `0.8.36`; tăng bộ đệm không xử lý khoảng trống phân loại này.

**Giới hạn chứng cứ:** DB chỉ giữ `code` và hình dạng message dài 55 ký tự, không giữ nguyên message. Probe dùng message synthetic có ghi nhãn, không phải replay byte-for-byte của target. Cơ chế ép stop được tái hiện; không khẳng định đã khôi phục hoặc đọc được toàn bộ lỗi thô upstream.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Chạy tại `D:\Code\nh-router`. Các lệnh logs là chỉ đọc; SQLite phải dùng `?mode=ro` và `uri=True`. Không đọc/giải mã secret, không gửi provider thật.

```powershell
python.exe -m app.cli --json logs show req-5a776755ffe64452a60308bedd107cf9
python.exe -m app.cli --json logs trace req-5a776755ffe64452a60308bedd107cf9 --full
python.exe -m app.cli --json logs diagnostics --request-id req-5a776755ffe64452a60308bedd107cf9 --limit 200
Invoke-RestMethod http://127.0.0.1:8000/health -TimeoutSec 5
```

Truy vấn tối thiểu dưới đây chỉ chọn metadata, không in snapshot/catalog nguyên khối:

```python
import json
import sqlite3

c = sqlite3.connect('file:D:/Code/nh-router/data/nh_router.db?mode=ro', uri=True)
c.row_factory = sqlite3.Row
rid = 'req-5a776755ffe64452a60308bedd107cf9'
r = c.execute('SELECT id,session_id,leg_id,timestamp,config_version FROM request_logs WHERE request_id=?', (rid,)).fetchone()
v = c.execute('SELECT snapshot_json FROM routing_versions WHERE version=?', (r['config_version'],)).fetchone()
print(json.loads(v[0])['leg_states']['DUDU-1']['error_script'])
for op, order in [('<', 'DESC'), ('>', 'ASC')]:
    sql = '''SELECT r.id,r.timestamp,r.input_tokens,r.cached_tokens,r.prefix_hash,
        r.latency_ms,r.provider_request_id,r.key_fingerprint,r.status_code
        FROM request_logs r WHERE r.session_id=? AND r.timestamp %s ?
        AND EXISTS (SELECT 1 FROM request_attempts a WHERE a.request_log_id=r.id AND a.leg_id=?)
        ORDER BY r.timestamp %s LIMIT 10''' % (op, order)
    print([dict(n) for n in c.execute(sql, (r['session_id'], r['timestamp'], r['leg_id']))])
print([dict(n) for n in c.execute('''SELECT id,ts_utc,message_redacted FROM system_events
    WHERE event_code='NH_SYS_STARTUP' AND ts_utc<='2026-12-16T10:26:51.615Z'
    ORDER BY id DESC LIMIT 1''')])
c.close()
```

Để lấy 10 request trước theo leg bổ sung, bỏ điều kiện `r.session_id=?` và tham số session, giữ `EXISTS` theo leg. Để đối chiếu tần suất mã, JOIN `request_attempts` với `request_logs`, lọc chính xác `a.error_code='gateway_concurrency_limit'`; không dùng riêng nhãn HTTP 502.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1 Target và ngân sách

| Đo lường | Giá trị |
|---|---|
| Protocol | `openai → openai_responses`; target là nhánh dịch, `tap_mode=False` |
| Recovery | `buffered`, `script_stop`, `last_failure=5xx` |
| Thời gian | Request log `31000.0695 ms`; recovery elapsed `31008 ms`, còn `568992 ms` |
| Lần gửi | `dispatch_count=1`, `provider_attempt_count=1`, retry cùng cặp và đổi tuyến đều 0 |
| Trần lượt | Attempt `cap_reached=0`; không có `NH_ES_CAP_REACHED` |
| Header / byte | Upstream headers `10969 ms`, byte đầu `10974 ms`; downstream header `15022 ms` |
| Commit | `downstream_commit_ms=null`, semantic/tool đều false, semantic đầu tiên null, completed false |
| Kết nối client | Heartbeat 2; không disconnect, `cancellation_source=''` |
| Provider request ID | `7377b801-4f25-46a5-b28e-986c7b3c097f` |
| Wire | Upstream đúng 1 frame/event `response.failed`; client đúng 1 event `error`; không usage, warning hoặc sequence anomaly được ghi |
| Error shape | JSON object, `body_len=107`, `code=str(len=25)`, `message=str(len=55)`, không field `type/status_code/status/http_status` trong shape |

`NH_WIRE_TRACE` ghi `Upstream HTTP 502`, source `upstream_http`, nhưng status trong wire summary được dựng từ terminal. Nó **không chứng minh handshake HTTP upstream là 502**. Đọc frame `response.failed`, byte đầu và `_SseTerminalError` để phân biệt SSE với HTTP error trước stream.

### 3.2 Mười request sau cùng session VÀ cùng leg

Không có request trước target trong session này (COUNT=0, kể cả chưa lọc leg). Không thể tạo đủ 10 trước; thay vào đó kiểm 10 sau giao session/leg và bổ sung 10 trước theo leg ở §3.3. Query lấy mẫu lúc DB có `max(request_logs.id)=72673`.

Mọi dòng dưới đây giữ fingerprint `981326ff15e0ec67` và prefix `425e89538a73e39c2df48150d0360215`. Giờ là thời điểm request log kết thúc: UTC / `+07:00`. Cache tính `cached_tokens / input_tokens`, inclusive; 0/0 ở lỗi là N/A.

| RL | Giờ UTC / +07:00 | HTTP / mã | cached / input | Cache % | Latency ms |
|---|---|---|---|---|---|
| 71921 | 10:27:22 / 17:27:22 | 502 concurrency / stop | 0 / 0 | N/A | 31000 |
| 71953 | 10:30:13 / 17:30:13 | 200 | 0 / 32076 | 0.0000 | 96702 |
| 71962 | 10:31:34 / 17:31:34 | 200 | 32073 / 33863 | 94.7140 | 80033 |
| 71967 | 10:32:33 / 17:32:33 | 200 | 33860 / 38547 | 87.8408 | 55393 |
| 71974 | 10:33:57 / 17:33:57 | 200 | 38544 / 74278 | 51.8915 | 76494 |
| 71986 | 10:35:24 / 17:35:24 | 200 | 74275 / 81895 | 90.6954 | 77764 |
| 71994 | 10:36:34 / 17:36:34 | 200 | 32073 / 101885 | 31.4796 | 67681 |
| 72022 | 10:38:06 / 17:38:06 | 200 | 81892 / 103020 | 79.4914 | 90656 |
| 72059 | 10:40:12 / 17:40:12 | 200 | 32073 / 113515 | 28.2544 | 124084 |
| 72066 | 10:41:00 / 17:41:00 | 502 concurrency / stop | 0 / 0 | N/A | 31668 |
| 72069 | 10:41:41 / 17:41:41 | 502 concurrency / stop | 0 / 0 | N/A | 39238 |

Đã truy vấn `provider_request_id` cho đủ 10 dòng: mỗi request có giá trị khác target; một số header chứa danh sách 3 ID, không phải 3 dispatch router. `since_prev_request_s=-1` ở mẫu, không dùng nó đo thời gian nghỉ. Warning/drift của cả 10 đều 0. Hai lỗi sau còn `568310/560749 ms`, đều dispatch1, không commit, `script_stop`.

Tám lần success cùng cặp và prefix chứng minh credential/tuyến vẫn dùng được sau target. Không chứng minh cache luôn ổn định: cache dao động 0–94,714%, và không có usage ở các request lỗi để kết luận tác động nhân quả của concurrency lên cache.

### 3.3 Mẫu bổ sung theo leg và tần suất

10 request trước cùng `DUDU-1`: RL `71274,71275,71276,71280,71842,71852,71862,71874,71875,71906`, từ `09:30:17Z` (`16:30:17 +07:00`) tới `10:26:20Z` (`17:26:20 +07:00`). Tất cả cùng fingerprint; 8 success, 1 concurrency/stop (71274), 1 byte-limit/stop (71276). Prefix khác giữa các session; không ghép chúng thành một chuỗi cache. Cache success lần lượt `0,99.3874,0,96.1828,58.5835,0,83.0314,95.2173%`; latency success `41.986–113.060 s`. Đã truy provider IDs và không thấy trùng target.

Trong cửa sổ target ±900 giây có **6 attempt** mang đúng mã concurrency, trên 2 session, đều cùng leg/key và `stop`: RL `71921,71952,72038,72048,72066,72069`. Vì vậy đây không phải quan sát đơn điểm. Toàn DB tại lần đọc có `150 retry`, `44 next_leg`, `53 stop` cho cùng mã; không gán nguyên nhân hoặc phiên bản cho nhóm cũ khi chưa đối soát mode và snapshot từng request.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

1. [stream_buffered_recovery/atom.py:47](../../../app/atoms/L3_protocol_bridge/stream_buffered_recovery/atom.py#L47) lấy terminal từ translator. Status dùng classifier rồi extractor fallback; terminal chưa rõ có thể được trình bày thành 502. Vòng đọc dừng khi thấy terminal, bỏ output attempt lỗi và đóng upstream trước khi trả.
2. [upstream_stream_outcome/atom.py:152](../../../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L152) giữ `terminal_error` trong `_SseTerminalError`; `code` của exception lấy từ code/type trong terminal ở dòng49. Đây là lý do attempt lưu được đúng `gateway_concurrency_limit`.
3. [error_script_evidence/atom.py:186](../../../app/atoms/L2_domain/error_script_evidence/atom.py#L186) đọc các field có cấu trúc. `_RELAY` dòng25 hiện chỉ có `upstream_error`, `upstream_stream_read_error`, `upstream_http2_stream_error`. `gateway_concurrency_limit` không thuộc tập này, không tự khớp `_SERVER`; nếu không có status hoặc message transient hợp lệ, dòng225 trả `ErrorEvidence(0, 'stream_error')`.
4. [error_script_classifier/atom.py:135](../../../app/atoms/L2_domain/error_script_classifier/atom.py#L135) vẫn có thể trả lớp `5xx` từ status502 của consumer ở dòng151, dù evidence terminal không nhận diện được. Vì vậy thấy lớp `5xx` trong Logs chưa có nghĩa guard cho phép chạy nhóm đó.
5. [upstream_stream_outcome/atom.py:193](../../../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L193) gọi guard trước stepper. [error_script_engine/atom.py:55](../../../app/atoms/L2_domain/error_script_engine/atom.py#L55) gọi lại `classify_evidence(terminal)` không mượn status502 fallback, đặt `force_stop` nếu evidence không rõ hoặc có denial. [Dòng113](../../../app/atoms/L2_domain/error_script_engine/atom.py#L113) trả stop **trước matcher custom dòng124** và trước chọn nhóm dòng149. Trace lưu `script_action=stop` dù stop không đến từ một bước trong bảng.

Snapshot **166**, `snapshot_json.leg_states.DUDU-1.error_script`, không phải `legs.error_script_json` hiện tại:

```json
{
  "5xx": [{"action":"retry","times":2},{"action":"next_key"},{"action":"next_leg"}],
  "stream_error": [{"action":"retry","times":1},{"action":"next_key"},{"action":"next_leg"}],
  "custom_rules": [{
    "id":"cr-mxog9bfj-1", "name":"502 - Upstream request failed", "enabled":true,
    "status_codes":[502], "body_pattern":"Upstream request failed",
    "steps":[{"action":"retry","times":4,"delay_ms":3000},{"action":"next_key"},{"action":"next_leg"}]
  }]
}
```

Custom matcher yêu cầu vừa status khớp vừa body chứa pattern. Không suy rằng custom rule chắc chắn khớp target vì raw message không còn. Dù không khớp custom, nhóm `5xx` vẫn phải được xét sau khi terminal relay được nhận diện. Ở cơ chế tái hiện hiện tại, guard chặn **trước khi xét cả hai**. Đổi riêng số retry hoặc thêm custom rule không giải quyết guard.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| Lỗi 502 này vẫn là đầy bộ đệm | Target có mã concurrency, chỉ 1 frame failed, runtime0.8.36; không có byte-limit terminal |
| Server chưa chạy bản mới | Startup2111 và health xác nhận0.8.36 |
| Người dùng cấu hình stop hoặc thiếu retry | r166 có retry2 và stream_error retry1; guard trả stop trước bảng |
| Wire ghi HTTP502 nên chắc upstream handshake502 | Wire dựng từ terminal cũng mang nhãn đó; target đã nhận response.failed trong SSE |
| Heartbeat/header là đã commit nội dung, không thể retry | Semantic/tool/downstream commit chưa có; heartbeat2 không chốt nội dung |
| Tăng retry hoặc thêm custom502 là đủ | `force_stop` được xử lý trước matcher; cần giải quyết bằng chứng phân loại |
| Code có chữ limit phải đổi thành429 hoặc đổi key ngay | Chưa có bằng chứng status429 hay phạm vi credential; giữ quyết định retry/đổi tuyến trong bảng |
| Probe đã replay đúng target | Message probe synthetic; raw message55 của target không được lưu |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Phán quyết chính: `ROUTER_OR_BRIDGE_BUG`.** Guard unknown có mục đích an toàn, nhưng thiếu nhận diện mã terminal concurrency khiến bảng đã lưu không được thực thi cho nhóm lỗi relay này. Upstream là nơi phát mã concurrency; chưa biết ngưỡng, pool hoặc thành phần giới hạn thật. Không quy kết key chết hay client bỏ kết nối.

### Khuyến nghị làm ngay

- Khi sửa, bổ sung nhận diện **mã có cấu trúc chính xác** `gateway_concurrency_limit` trong shared classifier với kiểm tra denial/status xung đột; cho bảng `5xx`/custom đã lưu quyết định. Thêm regression code-only, structured502, HTTP502 và guard đối chứng; không chèn retry/next_leg riêng ngoài Error Script. Tác động dự kiến: `L2_domain/error_script_evidence` và tests; Cache-Safe vì giữ payload, prefix, issuer và retry cùng cặp trước. Phải kiểm cả `tap_mode=False/True` cùng direct/buffered.
- Trong lần sửa đó, phân biệt telemetry `forced_guard_stop` và bước stop thật của script, đồng thời phân biệt terminal SSE với HTTP status gốc. Đây là hướng đề xuất, chưa thêm schema/event/config trong phiên điều tra. Cache-Safe, cùng lợi ích ở cả tap mode.

### Tùy chọn tối ưu

- Nếu còn lặp, đối chiếu log concurrency phía provider với `provider_request_id` và lịch request đồng thời trước khi chỉnh concurrency/backoff. Chỉ điều chỉnh delay ngay trong Error Script khi có số liệu; không tự áp thêm cooldown hoặc xoay key. Cache-Safe nếu giữ cặp và payload; hai tap mode dùng cùng chính sách.

### Giữ nguyên theo thiết kế

- Giữ guard cho terminal không rõ, denial/auth/quota/policy, trần byte/thời gian/lượt gửi và chốt sau semantic/tool commit. Không coi mọi synthetic502 là transient. Không ignore warning/sequence anomaly. Áp dụng đồng nhất hai tap mode; bảo toàn prefix, issuer, ciphertext và sidecar chỉ ghi khi completion hợp lệ.

Phiên này chỉ điều tra và ghi tài liệu: không sửa source, snapshot, credential, profile hoặc DB live; không restart/rollout, không gửi request nhà cung cấp thật. Không bump version vì chỉ thay đổi Markdown.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Mở bước sửa classifier nếu tiếp tục thấy concurrency terminal trước commit bị `script_stop` trong khi bảng còn retry và budget còn đủ. Target và hai lần lặp trong session đã đáp ứng dấu hiệu này.
- Sau sửa, chỉ chấp nhận khi code-only chính xác đi theo script, script stop vẫn dừng, denial/status xung đột vẫn chặn, HTTP502 và structured502 không đổi, và cả direct/buffered × tap/replay đạt. Không bỏ guard unknown để đạt test.
- Nếu lỗi xảy ra sau commit, chạm cap, hết deadline hoặc client disconnect, điều tra theo nguyên nhân đó; không dùng hồ sơ này làm lý do retry sau commit.
- Cần raw message/handshake receipt hoặc log upstream nếu muốn khẳng định ngưỡng concurrency, status gốc và việc custom pattern có khớp target hay không.

## 8. Chưa làm / Chưa verify

- Chưa sửa classifier/telemetry; chưa có bản vá hoặc rollout cho mã concurrency.
- Chưa có raw body/message target, không replay chính xác target, không đo concurrency provider thật.
- Chưa chứng minh root cause cache dao động; usage lỗi không được báo nên cache target là N/A.
- Không có mẫu trước trong session target; đã kiểm0trước/10sau giao session/leg và10trước theo leg khác session, không giả nhận đủ±10.
- Chưa phân tích từng request trong nhóm150retry/44next_leg/53stop lịch sử; số đếm không chứng minh regression tại phiên bản cụ thể.
- Không lấy kết quả probe trên MockTransport làm bằng chứng hoàn tất request live sau sửa.

## 9. Kiểm chứng ngoại tuyến

Probe `C:\Users\ngohu\AppData\Local\Temp\test_inv_gateway_concurrency_limit_probe.py`; output `C:\Users\ngohu\AppData\Local\Temp\inv_gateway_concurrency_limit_probe_results.txt`, dòng32: **30 passed in 31.05s**. Đã đọc lại probe và kết quả trước khi chốt. 30 ca gồm 6 domain (3 envelope × bảng lớp/custom) và 24 bridge (3 envelope × direct/buffered × tap False/True × bảng lớp/custom). Dùng `OfflineExchange`, `httpx.MockTransport`, SQLite tạm và translator thật.

```powershell
$env:PYTHONPATH='D:\Code\nh-router'
python.exe -m pytest -q -s C:/Users/ngohu/AppData/Local/Temp/test_inv_gateway_concurrency_limit_probe.py --rootdir=D:/Code/nh-router -p no:cacheprovider --tb=short
```

Message fixture ghi rõ `Synthetic gateway busy: offline message, not target raw.`. Nó không chứa từ khóa transient để minh họa nhánh unknown, không đoán message55 của target. Terminal fixture có sequence hợp lệ và không có content trước lỗi.

| Envelope lỗi synthetic | Evidence terminal | Guard / matcher | Kết quả trong cả 4 mode |
|---|---|---|---|
| SSE code/message, không type/status | `0 / stream_error` | `force_stop=True`; matcher không được gọi, kể cả custom chắc chắn khớp fixture | 1 dispatch, 502/stop, còn600000ms theo đồng hồ giả, chưa commit |
| HTTP502 thật, cùng code/message | Không có terminal SSE | Không force_stop; bảng/custom được đọc | Retry cùng cặp, 2dispatch,200/recovered |
| SSE cùng code/message thêm `status_code=502` | `502 / server_error` | Không force_stop; bảng/custom được đọc | Retry cùng cặp,2dispatch,200/recovered |

Các ca đối chứng giữ nguyên URL, headers và payload serialized giữa hai lần gửi, không đổi key/leg; không phát nội dung/mã lỗi của attempt thất bại hoặc ghi sidecar của nó. Ca stop không output/usage/sidecar/completion, `limited=False`. Tất cả24 ca bridge không warning/sequence anomaly. Direct failure giữ shield chưa commit rồi discard về0frame/0byte; buffered không dùng shield live, chưa công bố semantic/tool trước retry. Mọi stream được đóng đúng1lần và không còn stream hoạt động; HTTP error response cũng closed.

Probe chỉ kiểm một lỗi rồi retry thành công ở các control, **chưa kiểm hết retry2/next_key/next_leg** của r166. Đồng hồ giả không chạy vòng heartbeat HTTP nên heartbeat0, không mô phỏng31giây/heartbeat2 của target. Buffered success đánh dấu completion khi công bố; `tool_committed=False` trong telemetry probe không có nghĩa tool biến mất khỏi output.

Lượt đầu probe có22pass/8fail vì assertion tạm đòi `tool_committed=True` ở buffered success. Đã sửa riêng assertion theo điểm công bố buffered, giữ kiểm content/tool output, chưa commit trước retry và cleanup; chạy lại đủ30ca đạt kết quả trên. Không sửa implementation để làm test qua.

Guard tài liệu `python.exe -m pytest -q tests/test_design_spec.py -p no:cacheprovider --tb=short` đạt **15 passed in 0.95s**; `git diff --check` sạch. Kết quả này kiểm hợp đồng tài liệu/version, không chứng minh đã vá lỗi concurrency; probe30ca bên trên kiểm cơ chế đang tồn tại.

## 10. Bản vá 0.8.37 theo yêu cầu người dùng

Sau điều tra, người dùng yêu cầu lỗi này phải đi qua kịch bản. Thay đổi production duy nhất về hành vi là thêm `'gateway_concurrency_limit'` vào `_RELAY` ở [error_script_evidence/atom.py:25](../../../app/atoms/L2_domain/error_script_evidence/atom.py#L25). Kiểm tra auth/quota/policy/invalid vẫn chạy trước nhánh relay; guard unknown và các giới hạn vẫn giữ nguyên. Không thêm hành động retry/next_key/next_leg ngoài Error Script, không đổi payload/header/issuer/ciphertext, snapshot hoặc credential live.

Terminal có code chính xác nay cho evidence `502/server_error/relay=True`, vì vậy guard không ép stop chỉ vì thiếu status/type. Nhóm `5xx` hoặc custom rule đã lưu quyết định hành động. Nếu script chọn stop thì vẫn dừng. Sau commit vẫn chỉ một terminal lỗi, không gửi lại. Đây là bản vá phân loại, không sửa ngưỡng concurrency phía provider hoặc nhãn Wire.

### Bằng chứng RED/GREEN

- RED trước sửa production: `13 failed, 18 passed, 80 deselected in 5.68s`, chọn `-k gateway_concurrency` trong evidence và integration. Ba ca evidence trả status0 thay502; tám ca fullchain bị stop; hai ca formatter sau commit còn `stream_error` thay `server_error`. Các đối chứng denial/unknown/stop/budget đã đạt.
- GREEN sau sửa: cụm chính đạt **341 passed, 1 deselected in 69.91s**, gồm evidence/classifier/engine/terminal/budget, stream integration, B1–B9 và design/version. B10 bị loại do đồng bộ version UI bắt buộc; atom giữ `IMPLEMENTED`, không khai APPROVED.
- Caller/recovery/telemetry/shield/cache-pause đạt **172 passed in 41.86s**. Review độc lập không thấy lỗi chặn; không sửa guard, budget, cache hoặc executor.
- Lượt cuối sau khi giữ envelope HTTP/2 cũ và cập nhật tài liệu: integration26ca cùng B1–B9/design/version đạt **50 passed, 1 deselected in 46.99s**. B10 vẫn loại vì đồng bộ version UI bắt buộc; diff check không có lỗi nội dung.
- Regression fullchain giữ envelope `error` của HTTP/2 cũ và dùng `response.failed` cho concurrency. Kiểm16ca fullchain (2code × direct/buffered × tapFalse/True × class/custom): ba lần trên key đầu, ba lần trên key kế, rồi leg dự phòng thành công; action đúng `retry,retry,next_key,retry,retry,next_leg`. Kiểm URL/header/payload bằng nhau trên cùng cặp, code giữ nguyên, sidecar/output attempt lỗi không bị công bố. Bốn ca sau commit giữ1dispatch/1terminal/no completion; sáu ca scriptstop/dispatchlimit/deadline giữ chốt hiện có.
- Web build **222 modules**; Vitest **49 files / 261 tests PASS**. Artifact `ui/dist/assets/main-BBS4h2FM.js` có `0.8.37`, không còn `0.8.36`. Backend/Web/native manifests và docs đã đồng bộ0.8.37; không sửa `ui/src/`.

Lệnh kiểm chứng chính:

```powershell
python.exe -m pytest -q tests/atoms/test_L2_error_script_evidence.py tests/atoms/test_L2_error_script_classifier.py tests/atoms/test_L2_error_script_engine.py tests/atoms/test_L3_stream_terminal_error.py tests/atoms/test_L3_stream_recovery_budget.py tests/integration/test_http2_stream_script.py tests/integration/test_unified_recovery_errors.py tests/atoms/test_arch_guard.py tests/test_design_spec.py -k 'not test_b10_ui_untouched' -p no:cacheprovider --tb=short
python.exe -m pytest -q tests/integration/test_stream_recovery_contract.py tests/integration/test_unified_recovery_bridge.py tests/integration/test_unified_recovery_telemetry.py tests/atoms/test_L3_upstream_stream_outcome.py tests/atoms/test_L3_stream_precommit_shield.py tests/atoms/test_L2_cache_pause.py -p no:cacheprovider --tb=short
```

Web chạy `npm run build` và `npx vitest run` tại `ui/`. Mọi test mạng dùng MockTransport/SQLite tạm; không gửi provider thật. Probe mục9 assert hành vi trước vá, không dùng nó làm hồi quy cho bản0.8.37.

### Trạng thái áp dụng và phần chưa verify

Đã sửa source/build; **backend live vẫn0.8.36** tại `12:02Z` (`19:02 +07:00`). HTTP đọc asset hiện có trả bundle0.8.37, nhưng mã Python đang giữ trong tiến trình chưa đổi. Cần khởi động lại tiến trình phục vụ hiện tại để `/health` thành0.8.37 rồi theo dõi request tự nhiên mới; phiên này không restart để tránh ngắt request đang chạy. Chưa kiểm upstream thật sau vá, không cam kết target sẽ thành công khi upstream vẫn hết capacity. Chưa build executable native; chỉ đồng bộ manifest. Raw message target vẫn thiếu, chưa kết luận custom pattern thực của target có khớp.
