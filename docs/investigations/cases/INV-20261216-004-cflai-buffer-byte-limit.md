# INV-20261216-004 — `502 buffer_byte_limit` dừng trước Error Script trên bản `0.8.35`

> **Cập nhật sau yêu cầu tăng trần:** source `0.8.36` tăng mặc định **8 → 256 MiB**. Phần điều tra bên dưới giữ mốc sự cố trên `0.8.35`; cách nói “đúng hợp đồng” chỉ có nghĩa code khớp tài liệu nội bộ, không phải chuẩn giao thức hay cơ sở chấp nhận 8 MiB. Xem [bản vá và cơ sở chọn mức mới](#bản-vá-0836--tăng-mặc-định-theo-yêu-cầu-người-dùng). Chưa rollout process live.

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261216-004` |
| **Ngày xảy ra / điều tra** | Bắt đầu `2026-12-16T08:55:46.147Z` (`15:55:46.147 +07:00`); kết thúc `09:01:30.853Z` (`16:01:30.853 +07:00`); điều tra `2026-12-16` |
| **Request chính** | `req-f088030c0ee244ab811f0dea4ea95fc9`, `RL 71069`, `ATT 95578`, diagnostics `399757–399771` |
| **Trace / Session / Turn** | `trc-f088030c0ee244ab811f0dea4ea95fc9` / `session-e5cf7bf3-ce2b-404e-ad81-806399f7f15d` / `turn_9_39e6737d` |
| **Client / Template / Leg / Provider** | `cli-dsh` / `tpl-dsh` / `CFLAI-1` / `prov-chatflowai`, model `gpt-6.1-sol`, routing snapshot `158` |
| **Mã lỗi / Cảnh báo** | Attempt `502 / 5xx / stop / buffer_byte_limit`; recovery `buffer_byte_limit`; Wire `upstream_http_5xx` / `Upstream HTTP 502`; `drift_count=0` |
| **Phiên bản Router lúc xảy ra** | `0.8.35`: startup event `2006` lúc `06:56:27.501Z` (`13:56:27.501 +07:00`); PID `12100` bắt đầu `13:56:24 +07:00`; `/health` lúc điều tra xác nhận cùng PID phục vụ `0.8.35` |
| **Phán quyết** | `ROUTER_OR_BRIDGE_BUG` ở nhãn nguồn lỗi Wire; quyết định dừng do trần byte phù hợp hợp đồng hiện hành. Không có bằng chứng lỗi HTTP/2 cũ tái phát trong target |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Request không chạy `retry(2) → next_key → next_leg` của nhóm `5xx` vì bộ đệm đã chạm trần byte. `guard_stream_failure(limited=True)` đặt `force_stop=True`; `step_error_script()` trả `stop` trước khi đọc bảng hoặc custom rules. Đây là chốt tài nguyên có sẵn, được giữ nguyên trong bản vá `0.8.35`, không phải `stop` được cấu hình trong bảng r158.

Trần của hồ sơ client `stream.mode=buffered` là **8 MiB = 8.388.608 byte**, tính **cộng dồn byte upstream + SSE đầu ra sau dịch**, gồm byte các attempt lỗi. Nó không đo riêng nội dung text/tool hoặc số token. Target có `17.631` event upstream, trong đó `17.597` delta tham số công cụ. Mô phỏng §9 chứng minh framing có thể làm hết cap dù dữ liệu tham số nhỏ; log không lưu bộ đếm byte để tách chính xác overhead và nội dung trong ca thật.

Target chỉ gửi một lần, dừng sau `344,705 s`, còn `255,293 s`; chưa commit semantic/tool. Thời gian, số lượt gửi và byte là ba ngân sách độc lập: còn hai ngân sách đầu không khôi phục ngân sách byte đã hết. Đổi key/leg cũng dùng chung bộ đệm của request, nên chỉ bỏ cờ `force_stop` không tạo ra một retry dùng được.

Bản sửa trước [INV-20261216-002](INV-20261216-002-cflai-http2-script-stop.md) bổ sung **mã upstream `upstream_http2_stream_error`** vào classifier, giữ nguyên các cap. Bản `0.8.35` đã chạy trước target; việc chưa triển khai bản vá không giải thích lỗi này. Wire đang quy lỗi cục bộ thành `Upstream HTTP 502`, gây nhầm với lỗi upstream đã sửa; nhãn này là lỗi chẩn đoán riêng cần chỉnh.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Chạy tại repo root. Các truy vấn dùng SQLite read-only, không đọc/giải mã secret, không gửi request tới provider:

```powershell
python.exe -m app.cli --json logs show req-f088030c0ee244ab811f0dea4ea95fc9
python.exe -m app.cli --json logs trace req-f088030c0ee244ab811f0dea4ea95fc9 --full
python.exe -m app.cli --json logs diagnostics --request-id req-f088030c0ee244ab811f0dea4ea95fc9 --min-severity WARNING --limit 200
python.exe -m app.cli --json client continuity get cli-dsh
Invoke-RestMethod http://127.0.0.1:8000/health -TimeoutSec 4
@'
import json, sqlite3
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
c.row_factory = sqlite3.Row
rid = 'req-f088030c0ee244ab811f0dea4ea95fc9'
r = c.execute('select id,session_id,config_version from request_logs where request_id=?', (rid,)).fetchone()
snap = json.loads(c.execute('select snapshot_json from routing_versions where version=?', (r['config_version'],)).fetchone()[0])
print(json.dumps(snap['leg_states']['CFLAI-1']['error_script'], ensure_ascii=False, indent=2))
for op, order in (('<','desc'), ('>','asc')):
    sql = '''select r.id,r.request_id,r.timestamp,r.status_code,r.input_tokens,r.cached_tokens,
                    r.latency_ms,r.prefix_hash,r.provider_request_id,r.drift_count,
                    a.error_code,a.script_action,a.key_fingerprint
             from request_logs r join request_attempts a on a.request_log_id=r.id
             where r.session_id=? and a.leg_id='CFLAI-1' and r.id ''' + op + ' ? order by r.id ' + order + ' limit 10'
    for row in c.execute(sql, (r['session_id'],r['id'])):
        print(dict(row))
for row in c.execute('select id,ts_utc,event_code,context_json from diagnostic_events where request_id=? order by id', (rid,)):
    print(dict(row))
for row in c.execute("select id,ts_utc,event_code,message_redacted from system_events where ts_utc between '2026-12-16T06:00' and '2026-12-16T09:02' and event_code like '%START%'"):
    print(dict(row))
'@ | python.exe -
```

`client continuity get` trả `policy_view=local_projection`, `runtime_synced=null`: đây là phép chiếu cấu hình cục bộ, không phải biên nhận trạng thái RAM lịch sử. Recovery diagnostics của target xác nhận `buffered`; không dùng r158 hoặc catalog revision làm số phiên bản phần mềm. `logs diagnostics` ở mức WARNING trả `0` mục vì sự kiện chốt là INFO, không phải vì không có chẩn đoán.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### Target và hai request cùng lượt liên tiếp

| RL / ATT | Bắt đầu → kết thúc `+07:00` (UTC = local − 7 giờ) | Tổng thời gian | Kết quả | Event upstream / delta tool | Ngân sách còn khi lỗi |
|---|---|---:|---|---:|---:|
| `71055 / 95467` | `15:49:36.309 → 15:55:44.581` | `368,272 s` | `502 buffer_byte_limit / stop` | `17.289 / 17.263` | `231.713 ms` |
| **`71069 / 95578`** | **`15:55:46.147 → 16:01:30.853`** | **`344,705 s`** | **`502 buffer_byte_limit / stop`** | **`17.631 / 17.597`** | **`255.293 ms`** |
| `71077 / 95631` | `16:01:40.170 → 16:06:56.584` | `316,414 s` | `200`, terminal + usage | `16.294 / 16.267` | Không có lỗi |

Cả ba dùng fingerprint `eae183079feb8ed0`, cùng session, turn, prefix `09ed32c1828ef22f985888ae2e54c58d`, routing r158 và mỗi request chỉ có một dispatch. Đây là ba request riêng; thành công ở RL71077 không phải retry nội bộ của RL71069. Không có bằng chứng key chết cần cooldown hoặc xoay key sớm.

Target có `first_upstream_headers_ms=5548`, `first_upstream_byte_ms=5551`, `first_header_ms=15014`, `first_observed_semantic_ms=341104`, `heartbeat_count=22`; `downstream_commit_ms=null`, `semantic_committed=false`, `tool_committed=false`, `completed=false`, `cancellation_source=''`. Header/heartbeat không phải commit nội dung. `client_res` gồm `17.603` frame đã dịch trong bộ đệm, không chứng minh socket đã phát các frame đó.

Target chưa có terminal upstream và chưa có usage. `input_tokens=cached_tokens=0` nghĩa **cache N/A**, không đủ dữ liệu kết luận cache hit bằng 0%. `drift_count=0` và wire `ok=true` chỉ nói không phát hiện schema/sequence anomaly, không có nghĩa stream hoàn tất hoặc buffer còn chỗ.

Provider request IDs để đối soát, không phải số retry router:

- RL71055: `37412e75-011b-4ece-9faa-0eed5d803de2, e3d4ce30-9b02-4368-94a0-849ea092fecc`.
- RL71069: `31e8ba4d-2f64-4cc9-8a23-f027e973d1d5, 9bc6cf51-c1c3-440b-8ebf-a70f24b2328d`.
- RL71077: `2abc372d-f996-4736-9fda-2b7ed16588ac, 13801475-af0b-4515-ba86-45b6cb95bfcf`.

### Đối chiếu IR-02: 10 trước và 10 sau, cùng session và cùng leg

Mẫu sau đã đủ 10 request tại cutoff `RL71193`. Mọi request trong bảng đều `CFLAI-1`, `drift_count=0`. Cache tính đúng `cached_tokens / input_tokens`; latency là toàn request.

| RL | HTTP | Input / Cached | Cache | Latency ms |
|---:|---:|---:|---:|---:|
| 70591 | 200 | 119247 / 118272 | 99,18% | 30581,52 |
| 70612 | 200 | 121223 / 30464 | 25,13% | 61639,11 |
| 70969 | 200 | 123424 / 33280 | 26,96% | 17025,23 |
| 70980 | 200 | 140844 / 121088 | 85,97% | 64079,22 |
| 70983 | 200 | 56811 / 30464 | 53,62% | 25467,34 |
| 70986 | 200 | 61378 / 30464 | 49,63% | 26430,85 |
| 70990 | 200 | 69896 / 30464 | 43,58% | 33405,78 |
| 71023 | 200 | 73647 / 61184 | 83,08% | 239176,33 |
| 71029 | 200 | 73954 / 56704 | 76,67% | 48858,30 |
| 71055 | 502 | 0 / 0, thiếu usage | N/A | 368272,08 |
| **71069** | **502** | **0 / 0, thiếu usage** | **N/A** | **344705,40** |
| 71077 | 200 | 75211 / 73472 | 97,69% | 316414,44 |
| 71095 | 200 | 91710 / 75008 | 81,79% | 141628,34 |
| 71101 | 200 | 106367 / 73472 | 69,07% | 44176,41 |
| 71104 | 200 | 107753 / 91520 | 84,93% | 25392,48 |
| 71137 | 200 | 107585 / 91520 | 85,07% | 271834,63 |
| 71162 | 200 | 110198 / 107392 | 97,45% | 102703,54 |
| 71177 | 200 | 111121 / 75008 | 67,50% | 56151,12 |
| 71183 | 200 | 114673 / 110976 | 96,78% | 28561,39 |
| 71188 | 200 | 120853 / 106240 | 87,91% | 11413,91 |
| 71191 | 200 | 121210 / 110080 | 90,82% | 7953,82 |

Mười trước có 9 thành công, cache theo token `512384 / 840424 = 60,97%`; mười sau đều thành công, `914688 / 1066681 = 85,75%`. RL70591–70980 dùng prefix `cda074d1d2db5ed796fafb8e8437cd3a`; từ RL70983 tới hết bảng dùng prefix của target. Prefix thay trước target; không quy sự thay đổi cache cho lỗi byte. Các `provider_request_id` lân cận truy xuất bằng SQL §2, không sao chép toàn bộ vào báo cáo.

Truy vấn riêng leg trong cửa sổ quanh target cũng tìm thấy `4` attempt `502 upstream_error / retry`, bên cạnh `2` attempt `buffer_byte_limit / stop`: server không dừng mọi 502. Toàn DB tại thời điểm đọc có `4` attempt `buffer_byte_limit / stop` (`2 CFLAI-1`, `2 OPENMINHDS-1`); không quy cap này riêng cho một provider.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

Graphify không được cung cấp trong danh sách tool của phiên; không có API kiểm tra kết nối Graphify. Dùng literal search và đọc các file đã định vị để kiểm chứng; không khẳng định đã chạy graph query.

1. [stream_recovery_budget/atom.py:160](../../../app/atoms/L3_protocol_bridge/stream_recovery_budget/atom.py#L160): `resolve_stream_recovery()` chọn policy một lần. Với hồ sơ client buffered, dòng 189 trả `StreamBuffer()`; constructor dòng 31 mặc định `8 * 1024 * 1024`. Đây không phải trần output token 32.768 hoặc timeout provider 240 giây.
2. [stream_recovery_budget/atom.py:42](../../../app/atoms/L3_protocol_bridge/stream_recovery_budget/atom.py#L42): `if self.upstream_bytes + self.output_bytes > self.max_bytes: self.fail('byte')`. `fail()` lưu `self.limit = StreamRecoveryLimit(kind)` rồi raise; mã là `buffer_byte_limit`, message `Buffered recovery byte limit exceeded`. Đếm tổng byte qua các attempt, không reset theo key/leg.
3. [stream_buffered_recovery/atom.py:39](../../../app/atoms/L3_protocol_bridge/stream_buffered_recovery/atom.py#L39): mỗi dòng đã dịch UTF-8 bị tính vào `add_output`; dòng 76 tính raw upstream vào `add_upstream`. Dòng 118–128 bắt limit và trả lỗi 502 với `terminal_error={'code': err.code, 'message': str(err)}`. Không tự chuyển sang live hoặc phát phần buffered lỗi.
4. [upstream_stream_outcome/atom.py:154](../../../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L154) giữ terminal nội bộ trong `_SseTerminalError`. Dòng 194–197 gọi `guard_stream_failure(..., limited=recovery is not None and recovery.limit is not None)`.
5. [error_script_engine/atom.py:36](../../../app/atoms/L2_domain/error_script_engine/atom.py#L36): `limited` được ưu tiên và đặt `force_stop=True`. Dòng 113–114 của `step_error_script()` trả `stop` **trước** `eff_script`/custom matching. `cap_reached=0` trong attempt là cờ trần của Error Script, không phủ định buffer cap riêng này.
6. Snapshot r158 có `5xx=[retry(times=2),next_key,next_leg]`; custom `cr-mxog9bfj-1` chỉ khớp status502 và `Upstream request failed`, dùng retry3/delay3000. Lỗi thực là `Buffered recovery byte limit exceeded`; dù chỉnh rule cho khớp mã này, guard limited vẫn chạy trước matcher.
7. [wire_trace_recorder/atom.py:75](../../../app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py#L75) có nhánh riêng cho `buffer_time_limit`, nhưng thiếu nhánh `buffer_byte_limit`; dòng 93–94 vì thế trả `upstream_http_5xx / Upstream HTTP 502 / upstream_http`. Đây là lỗi nguồn chẩn đoán. Error message tự do rỗng trong DB là chủ ý của hồ sơ mới theo [SESSION-CONTINUITY:367](../../backend/SESSION-CONTINUITY.md#L367), không phải bằng chứng upstream trả body rỗng.
8. [SPEC:57](../../../SPEC.md#L57) và [SESSION-CONTINUITY:322](../../backend/SESSION-CONTINUITY.md#L322) ghi rõ byte cộng dồn và limit terminal. [Bản vá HTTP/2](INV-20261216-002-cflai-http2-script-stop.md) §6/9 chỉ thêm exact relay code, giữ byte/time/dispatch limits. Không có mã HTTP/2 trong terminal hoặc recovery outcome của target.

`IR-03`: target là `src_proto=openai`, `dst_proto=openai_responses`, tức dịch/replay (`tap_mode=False`). Cùng bộ đếm chạy quanh translator ở cả hai mode; tap cũng có raw upstream và output phải tính byte. `PreCommitSseShield` không phải nguyên nhân cap này: buffered chỉ công bố sau completion. Observer không ghi sequence regression trong target; không thêm event vào ignore list. Kiểm chứng ngoại tuyến cả hai mode và chốt đã commit được ghi tại §9.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| `502` này là HTTP/2 đã được sửa nhưng bản vá chưa chạy | Startup và `/health` xác nhận `0.8.35`; mã target là `buffer_byte_limit`, khác `upstream_http2_stream_error` |
| Còn 255 giây và chưa commit nên luôn retry được | Ngân sách byte đã hết; cả retry và next_leg tiếp tục dùng ngân sách cộng dồn đó |
| `script_action=stop` chứng minh bảng đã lưu lệnh stop | Guard `limited=True` trả stop trước đọc bảng; r158 lưu retry(2) |
| 8 MiB là 8 MiB nội dung trả lời hoặc prompt | Tính tổng raw upstream và SSE đã dịch, gồm framing và byte attempt lỗi; không phải token budget |
| Có 17.603 frame client_res nghĩa client đã nhận chúng | Đó là wire observer của translator; telemetry xác nhận chưa commit semantic/tool |
| Wire `ok=true` nghĩa request thành công; lỗi phải do thiếu key | Stream chưa terminal/usage và buffer cap dừng trước bước đổi key; key cùng fingerprint thành công ở request kế |
| Bỏ cờ stop hoặc thêm mã byte vào relay là đủ sửa | Byte vẫn vượt trần; nới/reset ngân sách cần quyết định tài nguyên riêng, không thể sửa bằng classifier upstream |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Phán quyết chính `ROUTER_OR_BRIDGE_BUG` về telemetry:** Wire quy lỗi router-buffer thành lỗi HTTP upstream. **Về hành vi:** chốt byte đang thi hành đúng hợp đồng giới hạn được giữ lại trong `0.8.35`; không có bằng chứng regression của bản vá HTTP/2. Yêu cầu mọi lỗi trước commit phải đi bảng có xung đột thực tế với chốt tài nguyên này; cần thể hiện giới hạn và lý do chặn tường minh, không mô tả là bảng đã chọn stop.

| Nhóm | Hành động cụ thể | Cache-Safe / tap=False và tap=True |
|---|---|---|
| **Khuyến nghị làm ngay** | Tách Wire `buffer_byte_limit` thành nguồn `router_buffer`, hiển thị lý do dừng vì trần byte thay cho `Upstream HTTP 502`; bổ sung telemetry số byte upstream/output và cap. Đã định vị, chưa sửa source trong phiên điều tra | Chỉ metadata; không đổi payload, key hoặc cache. Cả tap/replay cần cùng nhãn |
| **Tùy chọn tối ưu** | Đánh giá cấu hình trần byte cho hồ sơ client hoặc buffer có lưu tạm ra đĩa nếu tool output lớn là nhu cầu hợp lệ. Đo cả framing trước khi chọn trần; tăng retry/time không giải quyết cap. Profile hiện chỉ nhận `mode/provider_ids`, không thể tự thêm `max_bytes` vào JSON client | Không cần thay tiền tố request; tăng bộ đệm làm tăng RAM/thời gian chờ, spill cần giữ bảo mật và cleanup. Kiểm cả tap/replay, không hứa tăng cap bảo đảm thành công |
| **Giữ nguyên theo thiết kế** | Giữ chốt sau commit, issuer/gate, deadline/dispatch/byte hữu hạn và sidecar chỉ commit khi hoàn tất; không reset byte vô điều kiện, không downgrade live giữa attempt, không phạt/đổi key vì lỗi cap cục bộ | Giữ cache identity và tránh phát lặp tool. Retry upstream chỉ diễn ra theo bảng khi các ngân sách còn cho phép |

Đã đọc DB bằng URI `mode=ro`, đối chiếu r158 và 20 request lân cận, xác nhận version runtime, truy nguyên code và tạo hồ sơ/chỉ mục. Không sửa Error Script, profile client, credential hoặc process live. Không gọi provider thật. Phạm vi phiên này là điều tra và lưu bằng chứng; khuyến nghị sửa telemetry/tài nguyên là công việc chưa triển khai, không gộp với bản vá HTTP/2 đã chạy.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Mở bug thực thi nếu lỗi upstream retryable trước commit vẫn dừng khi byte/time/dispatch đều còn và script yêu cầu thử tiếp. Ca đó phải tách khỏi `buffer_byte_limit`.
- Mở bug byte accounting nếu đo được tổng byte thực không vượt trần mà vẫn báo limit, hoặc output/sidecar của attempt lỗi lọt xuống client. Log target chưa có đủ bộ đếm để kết luận trường hợp này.
- Sửa nhãn Wire phải giữ nguyên mã limit, không đổi cap thành lỗi provider/key, không gộp `script_stop` với hết byte hoặc hết deadline.
- Không bỏ guard hoặc chuyển live giữa buffer lỗi để làm request trông thành công; dừng trước live probe tốn hạn mức, giải mã secret hoặc thay config không thuộc phạm vi điều tra.

## 8. Chưa làm / Chưa verify

- Chưa có raw SSE hoặc tổng byte chính xác của target; không tính được tỷ lệ overhead/nội dung, không biết nếu tăng cap thì provider sẽ hoàn tất ở bao nhiêu byte. Số frame là bằng chứng hình dạng, không thay số byte.
- Chưa xác định nguyên nhân provider phát nhiều delta tham số công cụ; không suy có loop hay nội dung công cụ hỏng khi thiếu payload. Sequence/drift không báo lỗi trong target.
- Chưa kiểm receipt phía DSH; HTTP status log502 có thể là terminal SSE sau header200/heartbeat, không khẳng định handshake xuống client là502.
- Startup event và PID/current health xác nhận bản `0.8.35` trước/sau sự cố; không có content hash mã Python trong RAM lịch sử để đối chiếu từng function.
- Chưa sửa source telemetry, chưa nâng cap, chưa thêm cấu hình byte vào client, chưa đổi routing/live hoặc restart; không tuyên bố đã chữa lỗi cap bằng kết quả test ngoại tuyến.

## 9. Kiểm chứng ngoại tuyến

Guard tài liệu `python.exe -m pytest -q tests/test_design_spec.py`: **15 passed in 1.79s** ở lần kiểm cuối. `git diff --check`: PASS. Cụm regression hiện hữu: **109 passed in 10.49s**, bằng lệnh:

```powershell
python.exe -m pytest -q tests/atoms/test_L3_stream_recovery_budget.py tests/atoms/test_L3_stream_buffered_recovery.py tests/atoms/test_L2_error_script_engine.py tests/integration/test_unified_recovery_bridge.py tests/integration/test_http2_stream_script.py --tb=short -p no:cacheprovider
```

Không đổi production source hoặc fixture trong repo.

Probe tạm ở ngoài repo, không gọi provider thật, dùng `OfflineExchange` và translator thật. Một SSE comment vượt cap được chèn vào upstream HTTP200, trước terminal; bảng `5xx` retry2 và custom rule khớp đúng message local. Hai ca tap/replay **2 passed, 4 deselected in 22.63s** ở lần kiểm cuối, xác nhận `502 buffer_byte_limit / stop`, chỉ một dispatch, còn 600 giây, không output/sidecar/semantic commit. Wire persisted vẫn ghi `Upstream HTTP 502`, DB `final_error_message=''` đúng chủ ý metadata-only. Lệnh trên file tạm của phiên:

```powershell
$env:PYTHONPATH='D:\Code\nh-router'
python.exe -m pytest -q -s C:/Users/ngohu/AppData/Local/Temp/test_inv_20261216_buffer_review.py -k byte_cap_preempts --rootdir=D:/Code/nh-router -p no:cacheprovider --tb=short
```

Hai lần đầu vấp lỗi **harness**, lần lượt `json.loads(context_json=None)` và truy vấn nhầm cột `error_message` (đúng `final_error_message`). Đã sửa riêng file tạm; lần cuối toàn bộ assertions cho hai ca đều PASS. Bốn ca còn lại (cộng dồn byte, hai tool-delta, nhãn Wire trực tiếp) PASS ở lượt đầu; tổng cộng **6 ca riêng đã kiểm thành công**, không ghi thành 6/6 của một lượt chạy duy nhất. File tạm phục vụ kiểm chứng phiên này, không phải regression đã được thêm vào repo.

Probe tổng byte không reset xác nhận xóa riêng exception `buffer.limit` không khôi phục ngân sách byte; thêm byte tiếp vẫn raise. Probe trực tiếp Wire xác nhận lỗi byte bị gán `upstream_http_5xx / Upstream HTTP 502 / upstream_http`.

Fixture tool-delta dùng tham số JSON tổng **80.008 byte**, nhiều delta 4 ký tự, đủ sequence và terminal hợp lệ. Kết quả hai ca đều PASS:

| Chế độ | Byte upstream tại cap | Byte output tại cap | Tổng | Frame upstream quan sát | Output client / lần release |
|---|---:|---:|---:|---:|---:|
| `tap_mode=False` | 4.116.628 | 4.272.077 | 8.388.705 | 17.270 | 0 / 1 |
| `tap_mode=True` | 4.194.542 | 4.194.303 | 8.388.845 | 17.596 | 0 / 1 |

Các số byte trên là **fixture tổng hợp**, không phải phép đo target; chúng chỉ chứng minh cap tính envelope SSE hai phía, không phải 8 MiB nội dung công cụ. Không suy kích thước chính xác của request thật từ số frame hoặc phép mô phỏng.

### Bản vá 0.8.36 — tăng mặc định theo yêu cầu người dùng

Người dùng yêu cầu tăng trần và chọn mức hợp lý sau khi xác nhận đây là chính sách router tự đặt. Tăng mặc định lên **256 MiB = 268.435.456 byte**, gấp **32 lần**; dùng chung `DEFAULT_BUFFER_MAX_BYTES` trong `stream_recovery_policy` cho `StreamRecoveryPolicy`, `StreamBuffer` và `effective_streams`/preview. Policy quản trị có `max_bytes` tường minh vẫn giữ nguyên, kể cả giá trị thấp; không sửa DB/config người dùng.

**Cơ sở chọn:** fixture nhỏ ở bảng trên tiêu thụ xấp xỉ 480–486 byte/frame khi cộng SSE hai phía; 8 MiB chỉ đủ khoảng 17 nghìn frame, đúng vùng số lượng event của hai ca lỗi thật. 256 MiB tương đương khoảng **550 nghìn frame** ở hình dạng fixture đó, tạo dư địa lớn cho stream nhiều delta và các lượt retry. Với giả định dự trù 500 nghìn frame × 500 byte/frame ≈ 238 MiB, chọn 256 MiB cho dư địa thay vì nâng ít lên 16–32 MiB rồi sớm lặp sự cố. Đây là **giả định sizing vận hành**, không phải số liệu phân vị từ lưu lượng production hoặc giới hạn tối đa của model. Payload/envelope khác có thể có hệ số khác.

256 MiB cũng là trần `max_bytes` đã được validator hiện hữu cho phép, nên không cần đổi schema/API hoặc mở giới hạn quản trị. Giữ một cap hữu hạn vì bộ đệm vẫn lưu dữ liệu trong RAM; không cấp phát trước 256 MiB. Máy điều tra có khoảng 7,9 GiB RAM vật lý, nên không chọn cap nhiều GiB cho mỗi request. Bộ đếm không bao gồm toàn bộ canonical state/sidecar/Python object, và byte attempt cũ vẫn được tính; không coi 256 MiB là cam kết RAM tối đa hoặc nghiệm thu tải đồng thời. Việc tăng trần không thay đổi prompt, cache identity, key/leg, classifier, Error Script hoặc cách xử lý sau commit. Nhãn Wire sai nguồn vẫn là hạng mục chưa sửa.

Regression mới gồm: mặc định policy và profile/legacy/preview khớp256MiB; policy tường minh4096 giữ nguyên; bằng trần hợp lệ, thêm1byte vẫn trả `buffer_byte_limit` mà không cấp phát payload256MiB; stream công cụ4MiB tham số với raw SSE vượt8MiB hoàn tất nguyên vẹn qua tap/replay thật. Ca boundary/telemetry cũ dùng cap8MiB **tường minh trong fixture** để giữ tốc độ test và tiếp tục kiểm byte cộng dồn/không rò output. Chưa có raw target để replay chính request đã lỗi, chưa gửi request trả phí, chưa restart/rollout.

Kiểm chứng RED trước production patch: **6 failed in9.53s**, gồm hai ca stream dài trả đúng lỗi8MiB cũ. Lần GREEN đầu: **117 passed / 2 failed**, hai lỗi do assertion test mới nhầm `client_bytes` sau thành công; consumer đã đánh dấu toàn bộ chunks sẵn công bố ở dòng116. Sửa riêng assertion khớp hợp đồng thành công, giữ kiểm dữ liệu công cụ đầy đủ, usage và close.

Kết quả cuối:

- Cụm chức năng/caller: **151 ca PASS**; lần chạy kèm guard đạt `174 passed, 1 failed, 1 deselected in72.51s`. Lỗi duy nhất là B9: `replay_route/ATOM.md` và `replay_store/ATOM.md` thiếu định dạng `Passed: M/N` ngay sau nhãn, không phải lỗi thực thi hoặc bộ đệm.
- Chạy lại `tests/atoms/test_L3_replay_route.py` + `tests/atoms/test_L3_replay_store.py`: **82 passed in20.97s**. Chuẩn hóa hai biên nhận bằng kết quả thật, không sửa mã replay.
- Chạy lại B1–B9/design-version: **24 passed, 1 deselected in78.82s**; B10 loại vì yêu cầu đồng bộ version UI. `git diff --check` PASS. Không ghi APPROVED mới cho ba atom source khi chưa kiểm B10 trên cây sạch.
- Web `npm run build`: TypeScript/Vite7.3.8, **222modules**, bundle nhúng0.8.36. `npm test`: **49files/261tests PASS**. Đồng bộ version native Cargo metadata; chưa build executable native.
- Probe import mới: version0.8.36, constant/profile/legacy đều268435456; explicit4096 vẫn4096. `/health` process live lúc kiểm vẫn0.8.35; source trên đĩa mới chỉ có hiệu lực khi server nạp lại mã. Không tự restart phiên đang phục vụ.

Lệnh cụm chính:

```powershell
python.exe -m pytest -q tests/atoms/test_L2_stream_recovery_policy.py tests/atoms/test_L2_stream_migration.py tests/atoms/test_L3_stream_recovery_budget.py tests/atoms/test_L3_stream_buffered_recovery.py tests/integration/test_unified_recovery_bridge.py tests/integration/test_unified_recovery_telemetry.py tests/integration/test_unified_recovery_migration.py tests/integration/test_unified_recovery_rest.py tests/integration/test_http2_stream_script.py tests/integration/test_http_4xx_script.py tests/atoms/test_arch_guard.py tests/test_design_spec.py -k "not test_b10_ui_untouched" --tb=short
python.exe -m pytest -q tests/atoms/test_L3_replay_route.py tests/atoms/test_L3_replay_store.py --tb=short
python.exe -m pytest -q tests/atoms/test_arch_guard.py tests/test_design_spec.py -k "not test_b10_ui_untouched" --tb=short
```
