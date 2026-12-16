# INV-20261216-005 — `DUDU-1`: `502 buffer_byte_limit` ép dừng trước bảng r161

> **Phạm vi thời gian:** bằng chứng request và các probe §9 thuộc `0.8.35`, khi mặc định là 8 MiB. Khoảng `16:51 +07:00` (`09:51Z`), một phiên khác đang sửa workspace sang `0.8.36`, mặc định 256 MiB; `/health` kiểm lúc đó vẫn trả `0.8.35`. Thay đổi đồng thời này chưa phải bản vá được phiên điều tra nghiệm thu hoặc triển khai. Các mô tả mặc định 8 MiB dưới đây là trạng thái lịch sử của target.

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261216-005` |
| **Ngày xảy ra / điều tra** | Bắt đầu khoảng `2026-12-16T09:23:26.802Z` (`16:23:26.802 +07:00`), kết thúc `09:30:55.385Z` (`16:30:55.385 +07:00`); điều tra `2026-12-16` |
| **Request chính** | `req-b132a351f6bf4c08adf280848c6f96ce`, `request_logs.id=71276`, `request_attempts.id=96942`, diagnostics `404018–404034` |
| **Trace / Session / Turn** | `trc-b132a351f6bf4c08adf280848c6f96ce` / `8c4de36b-c6a7-44b9-a18a-c84c52ecfeee` / `turn_6_aaa16dc8` |
| **Client / Template / Leg / Provider / Model** | `cli-dsh` / `tpl-dsh` / `DUDU-1` / `prov-duduplus-cv` / `gpt-6.3-astra`; routing snapshot `161` |
| **Mã lỗi / Cảnh báo** | `502`, `5xx`, `buffer_byte_limit`, `script_action=stop`; `NH_REQUEST_RECOVERY_EXHAUSTED` severity `INFO`, category `recovery`; Wire `upstream_http_5xx`; `drift_count=0` |
| **Phiên bản Router lúc xảy ra** | Startup `2006` ghi `NH Router 0.8.35 started` lúc `06:56:27.501Z` (`13:56:27.501 +07:00`); PID `12100` bắt đầu `13:56:24 +07:00`, `/health` khi điều tra trả `0.8.35` |
| **Phán quyết** | `ROUTER_OR_BRIDGE_BUG` ở việc quy nguồn lỗi bộ đệm thành upstream HTTP và trình bày forced stop như hành động script. Cơ chế dừng là cap byte hiện hữu, chưa được thay đổi bởi bản vá HTTP/2; chưa sửa source trong phiên này |

## 1. Tóm tắt kết luận (Đọc 30 giây)

**Bảng r161 có `5xx = retry(2) → next_key → next_leg`, nhưng request không đi tới các bước đó.** Bộ đệm chạm trần `8 MiB = 8.388.608 byte`; `guard_stream_failure(limited=True)` đặt `force_stop=True`, rồi `step_error_script()` trả ngay `stop` trước khi đọc bảng hoặc custom rules. Đây là quyết định thực thi, không chỉ lỗi nhãn trên UI.

Khi dừng, request mới gửi **1/24** lần, còn **151.341 ms**, chưa commit semantic/tool và không có disconnect. Còn thời gian/lượt gửi không bù lại ngân sách byte đã hết. Byte được tính bằng **raw upstream + SSE sau dịch**, cộng dồn trong toàn request, gồm framing; không phải 8 MiB nội dung câu trả lời, không phải token context hoặc output.

Bản `0.8.35` đã chạy. Bản vá trước nhận chính xác `upstream_http2_stream_error`; nó giữ lại cap byte. Target không có mã HTTP/2 đó, mà lặp lại cơ chế byte đã thấy ở [INV-20261216-004](INV-20261216-004-cflai-buffer-byte-limit.md), lần này trên provider khác. Vì vậy không thể kết luận bản vá HTTP/2 chưa triển khai, hoặc đã sửa hết mọi nguyên nhân `502 → stop`.

Wire ghi **`Upstream HTTP 502` / `source=upstream_http`** dù mã lỗi phát sinh trong router. Kết hợp với `script_action=stop`, nhãn này che việc bảng bị chốt tài nguyên ngăn thực thi. Giới hạn tài nguyên cần được giải thích riêng với hành động bảng; không dùng hợp đồng cap cũ để khẳng định đã đáp ứng yêu cầu mọi quyết định định tuyến phải theo cấu hình của người dùng.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Chạy tại repo root; SQLite chỉ đọc, không lấy secret/ciphertext hoặc gọi provider thật:

```powershell
python.exe -m app.cli --json logs show req-b132a351f6bf4c08adf280848c6f96ce
python.exe -m app.cli --json logs trace req-b132a351f6bf4c08adf280848c6f96ce --full
python.exe -m app.cli --json client continuity get cli-dsh
Invoke-RestMethod http://127.0.0.1:8000/health -TimeoutSec 5
@'
import json, sqlite3
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
c.row_factory = sqlite3.Row
rid = 'req-b132a351f6bf4c08adf280848c6f96ce'
r = c.execute('select id,session_id,config_version from request_logs where request_id=?', (rid,)).fetchone()
v = c.execute('select committed_at,snapshot_json from routing_versions where version=?', (r['config_version'],)).fetchone()
print('snapshot_committed_at', v['committed_at'])
print(json.dumps(json.loads(v['snapshot_json'])['leg_states']['DUDU-1']['error_script'], ensure_ascii=False))
for row in c.execute('select id,ts_utc,event_code,context_json,wire_shape_json from diagnostic_events where request_id=? order by id', (rid,)):
    print(dict(row))
for scope, condition, params in (
    ('same-session', 'r.session_id=?', (r['session_id'],)),
    ('same-leg', "r.leg_id='DUDU-1'", ()),
):
    for op, order in (('<', 'desc'), ('>', 'asc')):
        sql = '''select r.id,r.request_id,r.timestamp,r.leg_id,r.status_code,r.input_tokens,
                        r.cached_tokens,r.latency_ms,r.prefix_hash,r.provider_request_id,r.drift_count
                 from request_logs r where ''' + condition + ' and r.id ' + op + ' ? order by r.id ' + order + ' limit 10'
        print(scope, op, [dict(x) for x in c.execute(sql, (*params, r['id']))])
print('same-session-and-leg', c.execute('''select count(distinct r.id) from request_logs r
    join request_attempts a on a.request_log_id=r.id where r.session_id=? and a.leg_id='DUDU-1' ''', (r['session_id'],)).fetchone()[0])
print('byte-caps', [tuple(x) for x in c.execute("select leg_id,script_action,count(*) from request_attempts where error_code='buffer_byte_limit' group by leg_id,script_action")])
'@ | python.exe -
```

`logs diagnostics --min-severity WARNING` trả 0 mục cho target vì event kết thúc là INFO. `client continuity get` là `policy_view=local_projection`, `runtime_synced=null`; không dùng nó thay bằng chứng RAM lịch sử. Diagnostics của target xác nhận buffered. Lệnh `python.exe -m app.cli --json version` trong skill đã lỗi `INVALID_ARGS: Missing subcommand`; xác minh version bằng `/health`, startup và `app.__version__`.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### Request chính

| Bằng chứng | Giá trị |
|---|---|
| Snapshot r161 commit | `09:23:13.821Z` (`16:23:13.821 +07:00`), trước request |
| Script nhóm `5xx` | `retry(times=2) → next_key → next_leg` |
| Custom rule | `cr-mxog9bfj-1`, status502 + `Upstream request failed`, retry4/delay3000 → next_key → next_leg; message local `Buffered recovery byte limit exceeded` không khớp; guard vẫn đứng trước matcher nếu làm rule khớp |
| Tổng latency / latency attempt | `448.583,100 ms` / `448.095,570 ms` |
| `NH_REQUEST_RECOVERY_EXHAUSTED` | elapsed `448659 ms`, remaining `151341 ms`, reserve `60000 ms`, dispatch1, same_pair_retry0, route_change0 |
| Nội dung upstream đã quan sát | `15951` event, gồm `15943 response.function_call_arguments.delta`; không terminal/usage |
| SSE sau dịch trong observer | `15946` event: `2 role+text_delta`, `15944 tool_call_delta`; không terminal/usage |
| Thời điểm nhận upstream | headers `44821 ms`, byte `44824 ms`; semantic quan sát trong bộ đệm `70166 ms` |
| Phía downstream | first header `15163 ms`, heartbeat29, `downstream_commit_ms=null`, `semantic_committed=false`, `tool_committed=false`, `completed=false` |
| Cache / prefix | Usage chưa có, `0/0` là N/A; prefix `772b30532ef220a4d6d35b4a99dfc8ea` |
| Identity | Fingerprint `981326ff15e0ec67`; không lấy secret |

`provider_request_id` của một attempt chứa ba ID: `497f37cb-af85-4fb0-ba4e-59f0340d4b7a, 63b8d399-9016-4cc9-9925-6fe37bf139cf, b9225d32-509b-44aa-8af7-c0905d4a1275`. Đây không phải bằng chứng router đã gửi ba lần; telemetry xác nhận đúng một dispatch.

Timeline upstream: `response.created → response.queued → response.audio.done → response.created → response.in_progress → output_item.added → output_item.done → output_item.added → 15943 function_call_arguments.delta`, sau đó dừng ở cap. Chưa có payload để suy nội dung tool sai hoặc provider lặp. `ok=true` và drift0 không chứng minh completion. Observer `client_res` không phải biên nhận socket; buffered chưa phát những delta đó xuống client.

### IR-02: cùng session và cùng leg

Không có request nào khác thỏa **đồng thời** session target và `DUDU-1`: truy vấn cả attempts trả đúng **1** request. Không thể tạo đủ mẫu ±5–10 cho giao này. Đã đối chiếu riêng **10 trước + 10 sau cùng session** và **10 trước + 1 sau cùng leg**; ghi rõ giới hạn thay vì gọi chúng là cùng session/leg.

Mọi hàng session bên dưới dùng `CFLAI-1`, status200, cùng prefix target, drift0; target nằm giữa hai nhóm. `provider_request_id` đã đọc và có thể lấy lại bằng SQL §2. Cache = `cached_tokens / input_tokens`, không trừ cached khỏi input.

| RL trước | Input / Cached | Cache | Latency ms | RL sau | Input / Cached | Cache | Latency ms |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 71197 | 55446 / 29312 | 52,87% | 8522,91 | 71282 | 149065 / 148864 | 99,87% | 30410,53 |
| 71200 | 72566 / 55552 | 76,55% | 11973,49 | 71290 | 154165 / 148608 | 96,40% | 49459,02 |
| 71202 | 108334 / 29312 | 27,06% | 12228,76 | 71295 | 154872 / 108160 | 69,84% | 16197,99 |
| 71204 | 117258 / 29312 | 25,00% | 9645,51 | 71297 | 155262 / 153984 | 99,18% | 21105,51 |
| 71206 | 129487 / 108672 | 83,93% | 16606,07 | 71305 | 155777 / 134784 | 86,52% | 62028,93 |
| 71209 | 134888 / 46336 | 34,35% | 28249,73 | 71308 | 157886 / 148864 | 94,29% | 14178,29 |
| 71214 | 141188 / 46464 | 32,91% | 28148,78 | 71317 | 158347 / 155776 | 98,38% | 13044,83 |
| 71220 | 148502 / 139136 | 93,69% | 42692,78 | 71326 | 158602 / 155136 | 97,81% | 25794,35 |
| 71222 | 150789 / 146432 | 97,11% | 8431,41 | 71333 | 158957 / 156288 | 98,32% | 33099,68 |
| 71225 | 150963 / 108160 | 71,65% | 8864,25 | 71336 | 159849 / 156544 | 97,93% | 22100,49 |

Cache theo token: trước `738688/1209421 = 61,08%`; sau `1467008/1562782 = 93,87%`. Đây là cache của `CFLAI-1`, không phải cache của attempt DUDU lỗi. RL71282 là request khác, r164, turn khác target; không gọi nó là retry cùng payload đã cứu target. Target dùng r161; các request session trước dùng r160.

Chuỗi DUDU gần target: RL71237, 71239, 71240, 71243, 71248, 71262, 71263, 71271, 71274, 71275; sau là RL71280. Bảy lỗi trong nhóm trước có mã **`gateway_concurrency_limit`**, latency khoảng31–36s, khác byte cap; ba thành công lần lượt input/cached `198495/0`, `68308/0`, `159129/0`, latency `217452,28 / 49549,43 / 98845,92 ms`. RL71280 trả200 với `68305/68726 = 99,39%`, latency58001,92ms. Các request thuộc session/prefix khác nhau nhưng cùng fingerprint; không suy khóa chết từ target hoặc suy cache pool của hai provider giống nhau.

Tại cutoff `RL71336`, cùng session có 21 attempt200 trên CFLAI, 4 attempt429/next_key và target DUDU byte cap. Toàn DB có **5 attempt `buffer_byte_limit/stop` trên 3 leg**: CFLAI-1×2, OPENMINHDS-1×2, DUDU-1×1. Trong cửa sổ một giờ quanh target, DUDU có 4 thành công, 1 byte cap và 11 `gateway_concurrency_limit/stop`; các lỗi concurrency là dấu vết cần kiểm riêng, không gán chung nguyên nhân byte.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

Graphify không có tool kết nối trong phiên; không thể chạy graph query hoặc xác nhận kết nối. Đã dùng literal search và đọc các file được định vị, không khẳng định có bằng chứng call graph.

1. [stream_recovery_budget/atom.py:31](../../../app/atoms/L3_protocol_bridge/stream_recovery_budget/atom.py#L31) ở source `0.8.35` đầu phiên: `StreamBuffer(max_bytes: int = 8 * 1024 * 1024)`. Hồ sơ client buffered chọn `StreamBuffer()` ở dòng189, không lấy trần provider240s. Phép chiếu CLI lúc đọc xác nhận max_bytes8388608, max_dispatches24, first/hard600s. Cuối phiên, source đồng thời đổi tham số mặc định sang `DEFAULT_BUFFER_MAX_BYTES`, định nghĩa `256 * 1024 * 1024` tại [stream_recovery_policy/atom.py:14](../../../app/atoms/L2_domain/stream_recovery_policy/atom.py#L14); engine/guard và cách cộng byte không đổi trong diff đã đọc.
2. [stream_recovery_budget/atom.py:43](../../../app/atoms/L3_protocol_bridge/stream_recovery_budget/atom.py#L43): `if self.upstream_bytes + self.output_bytes > self.max_bytes: self.fail('byte')`. `fail()` giữ exception trong `self.limit`; byte không reset theo lần retry hoặc đổi leg.
3. [stream_buffered_recovery/atom.py:39](../../../app/atoms/L3_protocol_bridge/stream_buffered_recovery/atom.py#L39) tính output UTF-8; dòng76 tính raw upstream. Dòng125–128 trả lỗi502 local kèm `terminal_error.code=buffer_byte_limit`, không trả chunks/usage của attempt lỗi. Không có terminal upstream ở target.
4. [upstream_stream_outcome/atom.py:194](../../../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L194) truyền `limited=recovery is not None and recovery.limit is not None` vào `guard_stream_failure`. [error_script_engine/atom.py:36](../../../app/atoms/L2_domain/error_script_engine/atom.py#L36) ép force_stop, rồi dòng113–114 trả stop trước cả `eff_script` và matcher. Vì vậy thêm custom rule cho mã byte **cũng không vượt chốt này**.
5. [wire_trace_recorder/atom.py:75](../../../app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py#L75) có nhánh router_buffer cho `buffer_time_limit`, thiếu byte cap; dòng93–94 gán lỗi local thành `upstream_http_5xx`. Target wire xác nhận chính nhãn sai đó.
6. [SESSION-CONTINUITY:326](../../backend/SESSION-CONTINUITY.md#L326) giữ cap byte cộng upstream/output; [INV-20261216-002](INV-20261216-002-cflai-http2-script-stop.md) chỉ sửa nhận diện exact HTTP/2 relay, giữ giới hạn. [INV-20261216-001](INV-20261216-001-cflai-404-next-leg.md) bỏ override404/405. Hai bản vá đó chưa hợp nhất mọi ngoại lệ stop vào bảng.

IR-03: target dịch `openai → openai_responses`, tương ứng replay `tap_mode=False`. Byte guard bọc translator chung; kiểm ngoại tuyến cả tap=False/True ở §9 xác nhận cùng forced stop, không rò output/sidecar và đóng stream đúng một lần. Shield live không phải nguồn cap này; buffered chờ completion trước khi công bố. Không thêm ignore rule, không thay `sequence_number` hoặc parser SSE.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| 502 này chứng minh HTTP/2 cũ tái phát hoặc bản0.8.35 chưa chạy | Runtime đã0.8.35; terminal local là `buffer_byte_limit` |
| Bảng r161 có lệnh stop | Nhóm5xx lưu retry2/next_key/next_leg; guard trả stop trước đọc bảng |
| Còn151 giây và23 lượt thì chắc retry được | Ngân sách byte riêng đã hết; xóa một cờ force_stop không phục hồi bộ đếm |
| Cap8MiB nghĩa tool có hơn8MiB nội dung | Tính SSE/framing hai phía; không có byte counter lịch sử để tính kích thước nội dung target |
| Wire `Upstream HTTP502` xác nhận provider trả status502 | Mã byte và status tổng hợp được tạo trong router; nhãn nguồn thiếu nhánh riêng |
| 15946 event `client_res` là tool đã phát cho client nên phải dừng | Đây là quan sát translator trong buffer; semantic/tool commit đều false |
| Những lần sửa trước đã sửa hết quy tắc502 | Chúng sửa từng loại bằng chứng; hard byte cap và các chốt khác vẫn tồn tại, phải kiểm riêng |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

Phán quyết chính **`ROUTER_OR_BRIDGE_BUG`** về nguồn lỗi và ý nghĩa `script_action`: forced stop từ cap cục bộ đang được ghi như lỗi upstream và lệnh script. Cap byte hoạt động theo code/hợp đồng hiện hành; điều đó giải thích cơ chế, **không** chứng minh sản phẩm đã đáp ứng yêu cầu định tuyến theo bảng. Chưa đủ dữ liệu kết luận cap tính sai hoặc provider hỏng; không có bằng chứng reset/tăng cap chắc chắn cứu được request.

| Nhóm | Hành động đề xuất / trạng thái | Cache-Safe và hai tap mode |
|---|---|---|
| **Khuyến nghị làm ngay** | Tách lý do dừng tài nguyên khỏi quyết định bảng: Wire `router_buffer/buffer_byte_limit`, telemetry `upstream_bytes/output_bytes/max_bytes`, thể hiện rằng bảng chưa được thực thi. Định vị code ở §4; chưa sửa source | Metadata, không đổi payload/key/tiền tố; cần giống nhau cho tap/replay |
| **Tùy chọn tối ưu** | Nếu cần request tool dài đi tiếp: thiết kế cấu hình dung lượng/retention hoặc spill có giới hạn, đồng thời thể hiện chính sách khi buffer đầy trong cấu hình người dùng. Phân biệt lượng dữ liệu giữ trong RAM với tổng byte đi qua; đổi một cờ stop hoặc tăng retry không giải quyết cap cộng dồn. Profile hiện chỉ nhận mode/provider_ids, chưa có max_bytes client | Không cần đổi prompt; phải giữ cache identity khi same-pair retry và kiểm cả tap/replay; cần giới hạn RAM/đĩa, deadline/dispatch và cleanup hữu hạn |
| **Giữ nguyên theo thiết kế** | Giữ issuer fence, kiểm lịch sử, chốt sau semantic/tool commit, ngắt khi client disconnect và ngân sách hữu hạn. Không tự phạt key vì cap router, không phát phần tool đã bị bỏ, không downgrade live giữa attempt | Tránh phát lặp tool, giữ ciphertext/cache; áp dụng hai mode |

Đã truy DB read-only, xác minh snapshot/runtime, đối chiếu mẫu lân cận, kiểm ngoại tuyến và lưu hồ sơ/chỉ mục. Phiên này là điều tra theo yêu cầu: không sửa source, bảng live, client profile, credential hoặc tiến trình phục vụ. Những thay đổi INDEX và hồ sơ004 có sẵn từ trước được giữ nguyên.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Dừng truy nguyên target khi cả attempt và recovery cùng ghi byte cap, chưa commit, và probe tái lập guard trước bảng; không tiếp tục đoán hết key, timeout hoặc HTTP/2 khi thiếu bằng chứng.
- Mở lại byte-accounting bug nếu tổng byte thực chưa vượt cap mà router vẫn báo limit; cần telemetry counter hoặc fixture có kiểm đếm, không suy từ số event.
- Khi sửa hành vi, tiêu chí phải bao gồm script stop/retry/next_key/next_leg, ngân sách còn/hết, tap/replay, không rò nội dung/sidecar attempt lỗi, cleanup và giữ cache identity. Không nghiệm thu bằng cách chỉ thêm exact error code vào classifier upstream.
- Các `gateway_concurrency_limit/stop` lân cận cần hồ sơ/bằng chứng riêng nếu sửa; không đổi toàn bộ502 thành retry hoặc che denial.
- Dừng trước probe provider trả phí, giải mã secret hoặc ghi DB live; điều tra hiện tại không cần các thao tác đó.

## 8. Chưa làm / Chưa verify

- Không có raw SSE hoặc counter byte target; chưa biết nội dung tool thật lớn bao nhiêu, overhead chiếm tỷ lệ nào, hoặc cap cần tăng bao nhiêu để hoàn tất.
- Không đủ mẫu cùng session **và** DUDU: chỉ có target. Các mẫu riêng theo session/leg đã ghi rõ, không dùng thay cho một giao mẫu không tồn tại.
- Chưa kiểm receipt DSH hoặc payload chính xác của request sau; header/heartbeat có thể khiến HTTP handshake200 rồi terminal lỗi SSE, không gọi status502 trong log là status handshake đã quan sát.
- Chưa phân tích đầy đủ `gateway_concurrency_limit` hoặc các nhánh force_stop khác. Không kết luận mọi lỗi502 trên DUDU cùng một nguyên nhân.
- Phiên điều tra không sửa source/telemetry hoặc cấu hình live, không restart/rollout. Workspace có bản vá256MiB `0.8.36` do phiên khác đang thực hiện ở cuối đợt đọc; chưa có kết quả nghiệm thu cuối của bản vá đó trong hồ sơ này. `/health` lúc `16:51 +07:00` (`09:51Z`) vẫn là `0.8.35`. Kết quả ngoại tuyến bên dưới kiểm nguyên nhân ở `0.8.35`, không chứng minh target sẽ hoàn tất nếu tăng cap.

## 9. Kiểm chứng ngoại tuyến

Đọc lại probe tạm của hồ sơ004 tại `C:/Users/ngohu/AppData/Local/Temp/test_inv_20261216_buffer_review.py`, chạy với translator thật, `OfflineExchange`, MockTransport và SQLite tạm. Sáu probe PASS trong lượt kiểm này: custom retry khớp mà vẫn byte-cap/stop ở cả tap mode; byte cộng dồn không hồi phục khi chỉ xóa exception; SSE framing làm đầy cap với tham số công cụ80008byte ở cả mode; Wire ghi sai nguồn. Hai ca guard chỉ gửi1 lần, không output/sidecar/semantic commit, còn600giây; hai ca framing lần lượt ghi upstream/output `4116628/4272077` và `4194542/4194303`byte. Các số này là **fixture tổng hợp**, không phải byte thực target.

Lượt gộp đầu đạt `99 passed, 16 failed in 64.00s`: 16 ca async báo `async def functions are not natively supported` do discovery khi trộn file tạm ngoài repo không nạp `asyncio_mode=auto`. Sáu probe đồng bộ đều đã PASS; không sửa production hoặc assertion để che lỗi chạy test. Đã tách chạy regression trong repo với `--asyncio-mode=auto`: **109 passed in 9.44s**, trên source `0.8.35` trước thay đổi256MiB đồng thời:

```powershell
python.exe -m pytest -q tests/atoms/test_L3_stream_recovery_budget.py tests/atoms/test_L3_stream_buffered_recovery.py tests/atoms/test_L2_error_script_engine.py tests/integration/test_unified_recovery_bridge.py tests/integration/test_http2_stream_script.py --asyncio-mode=auto -p no:cacheprovider --tb=short
```

Guard tài liệu `python.exe -m pytest -q tests/test_design_spec.py -p no:cacheprovider --tb=short` đạt **15 passed in 1.54s** ở lượt `16:50 +07:00` (`09:50Z`). `git diff --check` không báo lỗi. Đã rà đủ9 mục, snapshot/routing, nhánh guard và hai dòng chỉ mục; các chỉnh sửa source/test/version từ phiên khác không thuộc bằng chứng bản vá của phiên này.

Lượt kiểm cuối sau khi thêm ghi chú thay đổi đồng thời: **14 passed, 1 failed in 6.53s**. Lỗi duy nhất `tests/test_design_spec.py::test_version_single_source_of_truth_synced` tại dòng486: `assert native_pkg["package"]["version"] == ver`, thực tế `'0.8.35' == '0.8.36'`. Native manifest chưa đồng bộ với backend workspace đang được phiên khác sửa; guard hồ sơ/chỉ mục vẫn PASS, diff tài liệu sạch. Không sửa manifest của phiên khác hoặc dùng kết quả15/15 trước đó để tuyên bố workspace0.8.36 đã nghiệm thu.
