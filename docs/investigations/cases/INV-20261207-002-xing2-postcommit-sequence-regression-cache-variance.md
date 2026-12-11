# INV-20261207-002 — XING-2 lỗi sau commit, sequence lùi và cache biến động cùng identity

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261207-002` |
| **Ngày xảy ra / điều tra** | `2026-12-07T12:56:52.778Z` (`19:56:52.778 +07:00`); điều tra `2026-12-07` |
| **Request chính** | `req-37707bb6de1a412d9d0e3c31993a48ba`; `RL 28311`, `ATT 33963`, diagnostics `75089..75091` |
| **Chuỗi liên quan** | 10 request trước + 5 sau cùng session/leg, chốt ở `RL 28330`; 16 request tổng cộng |
| **Session / Turn** | `4e369311-ad14-4d9b-9109-b6fe85fe43f7` / `turn_2_0f9a1bf3` |
| **Client / Template / Leg / Provider** | `cli-zcode` / `tpl-code-auditor` / `XING-2` / `prov-xingchi-api`; model `gpt-6.1-sol`, `openai_responses → openai_responses` |
| **Mã lỗi / Cảnh báo** | `502 stream_error`, `upstream_error`, `NH_WIRE_ANOMALY`: `non_monotonic_sequence_number`, `Responses sequence_number regressed (0 <= 12)`, `healed=false` |
| **Phiên bản Router lúc xảy ra** | Request ghi `config_version=50`; chưa xác định revision source/policy chính xác trong process tại thời điểm lỗi. `/health` trong phiên điều tra báo `0.7.13`, routing `50`, catalog `400` |
| **Phán quyết** | `UPSTREAM_PROXY_RELAY_DRIFT` (`KEEP_WARNING`); upstream phát terminal lỗi sau commit. Chưa xác định nguyên nhân bên trong relay hoặc nguyên nhân cache thấp |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Upstream có 14 SSE events, kết thúc bằng `response.failed` mang `upstream_error / Upstream request failed`. Tại terminal, sequence lùi về `0` sau high-water mark `12`. Đây là lỗi stream thật kèm vi phạm thứ tự, không phải telemetry vô hại. Sequence warning mô tả bất thường; terminal lỗi là căn cứ đánh dấu request thất bại.

Live tap đã mở shield tại `12:56:45.754Z` khi gặp `response.reasoning_summary_text.delta`, sớm hơn bản ghi lỗi `7.024s`. Shield giữ `10` chunks / `3931 B`, xả `11` chunks / `4230 B`, lý do `non_holdable`. Do đã phát nội dung, retry/failover trong cùng response sẽ có nguy cơ lặp reasoning/text/tools. Source hiện tại chuẩn hóa một terminal lỗi downstream và dừng; không nối một attempt mới vào stream cũ.

Cửa sổ 16 request giữ cùng key fingerprint và prefix, có ba lỗi thiếu usage. Cache lượt thành công sát lỗi `59.8977% → 6.7653% → 59.9574%`; cache thấp đã xuất hiện trước lỗi. Chưa có bằng chứng relay đổi pool, router xoay key hoặc prefix bị sửa. Ba lỗi trong 900s chưa đủ kết luận cooldown hỏng: các lượt thành công dài `121.502s` và `73.402s` xen giữa reset bộ đếm theo thiết kế.

Tiền lệ: [INV-20261206-001](INV-20261206-001-xing5-postcommit-upstream-failure-harness-recovery.md) có reasoning commit rồi terminal lỗi; [INV-20261207-001](INV-20261207-001-xing2-oversized-prelude-stream-read-error.md) khác ở prelude quá lớn gây `byte_limit`. Ca này không phải oversized-prelude.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Chạy từ repo root; CLI chỉ đọc, SQLite luôn mở `mode=ro`. Không gọi upstream để tái hiện live.

```powershell
C:\Python314\python.exe -m app.cli --json logs trace req-37707bb6de1a412d9d0e3c31993a48ba
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id req-37707bb6de1a412d9d0e3c31993a48ba
```

Truy vấn cửa sổ đã đóng băng; không đổi mẫu theo số request mới phát sinh:

```powershell
@'
import sqlite3
c = sqlite3.connect('file:D:/Code/nh-router/data/nh_router.db?mode=ro', uri=True)
c.row_factory = sqlite3.Row
q = '''select id, request_id, timestamp, status_code, input_tokens, cached_tokens,
       latency_ms, key_fingerprint, prefix_hash, provider_request_id
       from request_logs where session_id=? and leg_id=?
       and id between 28289 and 28330 order by id'''
for r in c.execute(q, ('4e369311-ad14-4d9b-9109-b6fe85fe43f7', 'XING-2')):
    print(dict(r))
q = '''select id,ts_utc,event_code,message_redacted,context_json,wire_shape_json
       from diagnostic_events where request_id=? order by id'''
for r in c.execute(q, ('req-37707bb6de1a412d9d0e3c31993a48ba',)):
    print(dict(r))
'@ | C:\Python314\python.exe -
```

Đã tra ngược request/triệu chứng tại [INDEX](../INDEX.md), [SPEC](../../../SPEC.md) và tiền lệ trước khi kết luận. Text search request trong các JSONL/log giữ lại không có hit; SQLite/CLI là bằng chứng chính. Không giải mã credential hoặc xuất payload nội dung.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1. Request chính và thời điểm commit

- Request latency `42267.1043 ms`; attempt `42238.7765 ms`; một attempt thực tế, action `stop`, không recovered.
- Key fingerprint `e2137ebb583010fa`; prefix `a6a4ac76f0fc74cace4c8728b30305c4`.
- `provider_request_id`: `41c6374d6006286506ffc6267b3794b7, 0ebe6d03-4239-4325-8cdb-95c380a2e6ad`.
- Diagnostic `75089` lúc `12:56:10.498Z`: leg/provider tạm dừng (`CLI-1`), không phải một HTTP attempt lỗi gây request này.
- Diagnostic `75090` lúc `12:56:45.754Z`: shield `tap_mode=true`, `non_holdable`, giữ `10/3931 B`, xả `11/4230 B`; trigger reasoning summary delta. Con số frames của shield là chunks, khác số SSE events của observer.
- Diagnostic `75091` lúc `12:56:52.778Z`: `upstream_mid_stream`, 14 events, terminal seen, usage absent, sequence warning chưa heal. `client_res.kind=stream_tap_passthrough`, `schema_ok=true` chỉ là read model tại translator, không phải receipt từ socket hay ZCode.

Timeline upstream, theo thứ tự (mọi tên trừ khi ghi khác đều có tiền tố `response.`):

| Vị trí | SSE event |
|---:|---|
| 1–4 | `created`, `in_progress`, `output_item.added`, `content_part.added` |
| 5–8 | `output_text.delta`, `output_text.done`, `content_part.done`, `output_item.done` |
| 9–10 | `output_item.added`, `reasoning_summary_part.added` |
| 11 | `reasoning_summary_text.delta` — mở shield |
| 12–13 | `reasoning_summary_text.done`, `reasoning_summary_part.done` |
| 14 | `failed` — sequence `0 <= 12`, code `upstream_error` |

Log zero-content không chứa giá trị text của events 5–6; không suy chúng có nội dung thật. Telemetry xác định rõ trigger mở shield ở event 11.

### 3.2. 10 trước + 5 sau cùng session / leg

Giờ `+07:00`, ngày `2026-12-07`, là timestamp bản ghi request; latency là tổng request. Toàn bộ bảng dùng `XING-2`, fingerprint `e2137ebb583010fa`, prefix `a6a4ac76f0fc74cace4c8728b30305c4`. Ba lỗi không có usage: tokens log bằng 0 được ghi **N/A**, không tính cache 0%.

| RL | Giờ | Status | Input | Cached | Cache % | Latency s |
|---:|---|---:|---:|---:|---:|---:|
| 28289 | 19:46:11.181 | 200 | 26951 | 0 | 0.0000 | 13.661 |
| 28290 | 19:46:27.717 | 200 | 37128 | 429 | 1.1555 | 16.292 |
| 28291 | 19:46:43.112 | 200 | 97576 | 0 | 0.0000 | 15.146 |
| 28295 | 19:47:43.283 | 200 | 98265 | 2150 | 2.1880 | 59.527 |
| 28299 | 19:48:55.785 | 502 | N/A | N/A | N/A | 72.179 |
| 28306 | 19:51:05.707 | 200 | 104810 | 0 | 0.0000 | 30.167 |
| 28307 | 19:53:07.533 | 200 | 107014 | 64138 | 59.9342 | 121.529 |
| 28308 | 19:53:48.843 | 200 | 87250 | 52311 | 59.9553 | 40.021 |
| 28309 | 19:54:25.825 | 502 | N/A | N/A | N/A | 35.728 |
| 28310 | 19:56:09.986 | 200 | 111440 | 66750 | 59.8977 | 73.462 |
| **28311** | **19:56:52.778** | **502** | **N/A** | **N/A** | **N/A** | **42.267** |
| 28314 | 20:01:31.293 | 200 | 110268 | 7460 | 6.7653 | 92.479 |
| 28316 | 20:02:07.409 | 200 | 90706 | 54385 | 59.9574 | 34.315 |
| 28323 | 20:03:10.146 | 200 | 4598 | 2073 | 45.0848 | 61.561 |
| 28327 | 20:03:42.489 | 200 | 114961 | 0 | 0.0000 | 28.395 |
| 28330 | 20:04:20.280 | 200 | 115261 | 69054 | 59.9110 | 36.617 |

Tổng trên **13 lượt có usage** của cửa sổ cố định: input `1106228`, cached `318750`, weighted cache `28.8141%`. Đây không phải hit rate toàn session hay toàn provider. Cùng prefix hash không chứng minh toàn bộ serialized request giống nhau; input tokens thay đổi mạnh, đặc biệt `RL 28323`.

Provider request IDs đã đối chiếu cho cả 16 lượt; giữ nguyên giá trị ghép hai ID mà log cung cấp, không gán ý nghĩa pool/account cho từng ID:

| RL | provider_request_id |
|---:|---|
| 28289 | `833758aaadc730bbaddb2bd802887d88, 6d5a2908-2c1f-41cf-b13b-3b135363bfac` |
| 28290 | `fedaae4707bf678c70e87ad87f5b85d6, e531eb37-ef64-4722-b20d-c6bedec8c67e` |
| 28291 | `ab2c367727a6e421e77e000af6b63be5, d2a13dd8-ea92-457e-bf9d-dc69f66c6096` |
| 28295 | `381131362a2d1bf2364fda21eb678163, c969ee21-9143-4e0f-967a-ce72f1a17995` |
| 28299 | `5b16f9358901ec4e216adfee309309f0, abe615f2-ac5e-4469-9025-3b4a065b70c5` |
| 28306 | `e014b96aaa5a3c40df41a629b889099e, d412f11e-72a4-4008-a8c5-8cbaef1293c8` |
| 28307 | `cd35349370f7557bbf87fc50a3ea2bc1, cd956890-da6f-4ea5-870f-d87129fcbcaf` |
| 28308 | `75077bd7916c3c6a9f916ee097391bfa, 4c9ea45e-4ecb-49b7-9f62-d14d755623f1` |
| 28309 | `c4e58aa4083cc249db15a78318eac76b, 5d41cc84-1099-4843-ab9b-7e7b07772805` |
| 28310 | `5df13b6bcbe9a751210b8330d330d670, 558ebcf6-255c-4eeb-8c9d-798b865781a3` |
| 28311 | `41c6374d6006286506ffc6267b3794b7, 0ebe6d03-4239-4325-8cdb-95c380a2e6ad` |
| 28314 | `c2c5e34b9a522ff02144274d3f39a3e9, ee33cf35-7950-4aa3-a7d1-3dfdc60ad23a` |
| 28316 | `318742c207445cf9357c4ace2442a449, 6c73c41c-6997-4e62-8e86-85604888f9ef` |
| 28323 | `18126a4bc1740b4c5d67baae5ec0227d, 075c0ecd-1012-45c6-8e94-87e002a9d915` |
| 28327 | `55efc0829ee1e8c04d7c861da40218dd, e0184b15-2fb1-42c3-a0bf-96f2c3519e99` |
| 28330 | `95294bc164bd8d142bc201a026da36ab, f449d4bc-123f-490e-8e76-972f2cfdeae7` |

### 3.3. Lỗi lân cận, retry và cooldown

| RL | Terminal code | Sequence warning | SSE events | Usage |
|---:|---|---|---:|---|
| 28299 | `upstream_error` | `0 <= 40` | 42 | Không |
| 28309 | `upstream_stream_read_error` | `0 <= 11` | 13 | Không |
| 28311 | `upstream_error` | `0 <= 12` | 14 | Không |

Cả ba đều đã commit `non_holdable` từ reasoning summary delta. Các lượt thành công trong bảng có usage, không có sequence anomaly trong wire summary đã đối chiếu. Không suy mọi anomaly được giữ trong DB đều là failure: thống kê lịch sử toàn DB theo request phân biệt `XING-2=23`, `XING-5=46`, `FAN-3=2`, `FAN-5=3` chỉ là số request có sequence anomaly tại lúc truy vấn, không phải failure rate.

`RL 28316` có attempt đầu HTTP `503 / api_error / Service temporarily unavailable`, rồi retry thành công cùng key/leg; attempt thành công `31874.1787 ms`, tổng request `34314.5417 ms`. Retry trước byte hoạt động; không áp dụng kết luận đó cho stream đã phát nội dung.

Snapshot routing `50`: `XING-2` bật, preset `persistent`, `5xx=[retry(2), next_key, next_leg]`, `stream_error=[stop]`. Template `tpl-code-auditor`: `XING-2 → CLI-1 → td-1 → FAN-3`; hook `time_lock` nằm trước `td-1`, không trước `XING-2`. Không có bằng chứng time-lock gây lỗi này.

Bộ đếm RAM có thể reset bởi success >=60s. Replay thuần RAM bằng `record_mid_stream_failure` / `record_mid_stream_success`, dùng timestamp và attempt duration của `RL 28299..28311`, cho lần lượt mỗi lỗi `burst_count=1`, `cooldown_until=0.0`: `RL 28307` success `121.5022235s` xóa lỗi trước; `RL 28310` success `73.4020666s` xóa lỗi `28309`. Đây là kiểm chứng cơ chế hiện tại, không phải dump RAM lịch sử của process live. Không có `NH_STREAM_BURST_COOLDOWN` trong cửa sổ lỗi đã truy vấn. Toàn session trước cửa sổ còn có key khác ở `RL 28275`; không khái quát cùng-key cho cả session.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

Graphify router index trùng HEAD `7cf85bb2c2b8c042541e8fa0ea275b31f14ea204`; dùng graph để tìm caller/dependency, đọc source khi body graph chỉ có signature. Các file stream liên quan không nằm trong thay đổi time-lock sẵn có. `protocol-bridge` editable tại `D:/Code/protocol-bridge`, không có index trong workspace Graphify này.

| Vị trí | Cơ chế liên quan |
|---|---|
| [wire_trace.py:380](../../../../protocol-bridge/src/protocol_bridge/wire_trace.py#L380) | `StreamWireObserver._observe_responses`: khi integer `seq <= self._last_seq` ghi anomaly; giữ `self._last_seq = max(self._last_seq, seq)`. Quan sát trước dịch, không renumber upstream |
| [stream_live_sse/atom.py:66](../../../app/atoms/L3_protocol_bridge/stream_live_sse/atom.py#L66) | Chọn tap khi cùng protocol và alias map rỗng; translator nhận upstream trước shield |
| [stream_live_sse/atom.py:95](../../../app/atoms/L3_protocol_bridge/stream_live_sse/atom.py#L95) | Terminal trước byte: discard/raise; sau byte: chặn frame terminal gốc, phát một lỗi qua formatter ở dòng 134, không mạng retry |
| [stream_precommit_shield/atom.py](../../../app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py) | Prelude holdable; reasoning/text nội dung mở shield. Không coi reasoning delta là heartbeat |
| [stream_terminal_error/atom.py:33](../../../app/atoms/L3_protocol_bridge/stream_terminal_error/atom.py#L33) | Denial/auth/quota/invalid ưu tiên; `upstream_error` được phân loại transient; formatter `server_error`/502 giữ cause/upstream_code |
| [stream_post_byte_outcome/atom.py:28](../../../app/atoms/L3_protocol_bridge/stream_post_byte_outcome/atom.py#L28) | Success ghi duration; failure cập nhật health và action bookkeeping. Không dispatch retry sau nội dung |
| [stream_health_guard/atom.py:104](../../../app/atoms/L2_domain/stream_health_guard/atom.py#L104) | Success >=60s xóa state; burst threshold 3/900s, backoff 45→90→180s |
| [STREAM-RECOVERY](../../backend/STREAM-RECOVERY.md) | Hợp đồng live và buffered opt-in có sẵn; limits/cancel/sidecar/cache/rollout |

Theo source hiện tại, downstream terminal dự kiến là `event: error`, `code: server_error`, `message: 502 upstream stream failed: Upstream request failed`, `upstream_code: upstream_error`. Log không lưu raw downstream và chưa có receipt ZCode cho request này; không dùng source hiện tại để tuyên bố chính xác client đã nhận bytes nào khi xảy ra lỗi.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI cần tránh | Sự thật ĐÚNG từ bằng chứng |
|---|---|
| Sequence lùi là cảnh báo vô hại vì tap schema hợp lệ | Có terminal `response.failed`, status log 502, thiếu usage; schema client tại translator không phải success/receipt |
| Chỉ sửa sequence hoặc ignore warning sẽ cứu request | Upstream vẫn thất bại; bỏ anomaly che dấu chất lượng relay, không tạo completion |
| Tăng cap 4096 B sẽ cho retry | Trigger `non_holdable` ở reasoning; cap lớn hơn không giữ lại nội dung đã phát |
| Request lỗi có cache 0% | Không có usage, tỷ lệ N/A; dùng lượt có usage để tính |
| Cache sụt chứng minh router đổi key hoặc relay đổi pool | 16 lượt giữ fingerprint/prefix, cache thấp có từ trước; payload toàn phần/pool chưa được chứng minh |
| Ba lỗi trong 900s chắc chắn phải cooldown | Success >=60s xen giữa reset health counter; replay thực đo cho count1 mỗi lỗi |
| `retry(2)` trong 5xx phải cứu terminal sau commit | Script không có quyền retry mạng sau khi client có thể đã nhận nội dung; `stream_error=stop` phù hợp snapshot |
| Health 0.7.13 xác nhận chính xác source/policy lúc lỗi | Health là quan sát tại phiên điều tra; chưa thu receipt revision/policy tại incident |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Khuyến nghị làm ngay:** giữ `KEEP_WARNING`; dùng provider request ID ở §3.1 và timestamp để đối chiếu log phía Xingchi trong một lượt vận hành được ủy quyền riêng. Chốt receipt terminal tại client ZCode/đầu ra router bằng mock offline trước khi đổi vận hành. File cần kiểm là [stream_terminal_error/atom.py](../../../app/atoms/L3_protocol_bridge/stream_terminal_error/atom.py), [stream_live_sse/atom.py](../../../app/atoms/L3_protocol_bridge/stream_live_sse/atom.py) và SDK client thực tế; chưa có bằng chứng cần sửa code của chúng ở ca này. Bước điều tra này không đổi request/cache identity hoặc hành vi tap/replay.

**Tùy chọn tối ưu, phương án khuyến nghị nếu cần router tự phục hồi lỗi này:** dùng buffered recovery có sẵn, canary exact scope `cli-zcode` + `XING-2` sau khi nghiệm thu client và release. Cấu hình đề xuất, **chưa áp dụng**:

```json
[{"name":"zcode-xing2-buffered","client_ids":["cli-zcode"],"leg_ids":["XING-2"],"max_bytes":8388608,"max_duration_s":120,"max_retries":1}]
```

Đặt qua `NH_STREAM_RECOVERY_POLICIES` tại [app/config.py](../../../app/config.py); policy do router sở hữu. Với `max_retries=1`, tối đa hai dispatch, ưu tiên một retry cùng `(leg_id, cred_id)`; không hứa fallback nếu đã dùng hết budget. Cả tap/replay giữ nội dung attempt lỗi trong RAM, chỉ xả attempt thành công; không đổi history/tools/encrypted_content/cache identity. Đổi lại phải chờ toàn bộ completion, tăng RAM/latency và có thể phí upstream; cần timeout chờ headers đủ cho budget, dừng sạch khi vượt byte/time/retry. Chưa kiểm thực tế giới hạn 8 MiB/120s đủ cho workload này. Triển khai theo drain trong [hợp đồng recovery](../../backend/STREAM-RECOVERY.md#4-đưa-vào-vận-hành-không-cắt-request), không reload process đang có stream.

**Giữ nguyên theo thiết kế:** không đổi shield `16 chunks / 4096 B`, sequence observer, denial precedence, health success-reset/cooldown, sticky credential, payload và error-script live. Không đổi `D:/Code/protocol-bridge/src/protocol_bridge/stream_responses.py` để ignore/renumber upstream. Tap success giữ bytes gốc; replay có sequence output riêng nhưng warning upstream vẫn phải giữ. Không xoay key/hạ ưu tiên leg sau lỗi đơn lẻ để tránh phá prompt cache và issuer.

**Đã thực hiện:** tra tiền lệ; CLI/SQLite chỉ đọc; đối chiếu 16 lượt, wire timeline, historical snapshot, health; replay health thuần RAM; kiểm tra source và giao reviewer độc lập kiểm hai mode; lưu hồ sơ và cập nhật INDEX. Phiên này chỉ thêm/sửa tài liệu, không cần bump version. Không đụng thay đổi time-lock/version/UI sẵn có; không có bug kiến trúc mới cần sửa SPEC/CHANGELOG.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Mở lại nếu upstream terminal thành công, monotonic nhưng router tự tạo sequence regression hoặc false failure; hoặc tap/replay mất warning, lặp terminal hay phát completion giả.
- Mở lại nếu receipt cho thấy formatter không giữ code/cause đúng hợp đồng, failed attempt commit sidecar/usage/turn, hoặc buffered retry đổi key/payload ngoài hợp đồng.
- Cache cần điều tra riêng nếu có chứng cứ identity request toàn phần giữ nguyên nhưng cache tiếp tục sụt; cần correlation upstream, không suy từ prefix hash một mình.
- Nếu cần gọi upstream tốn phí, đổi cấu hình/process phục vụ hoặc gặp secret chưa redact/DB lỗi, dừng trước thao tác đó và báo phạm vi cần thiết. Phiên này chưa cần các thao tác ấy.

## 8. Chưa làm / Chưa verify

Chưa xác minh nguyên nhân nội bộ upstream/relay, pool/account phía provider, TTL/cache eviction hoặc khác biệt payload toàn phần; chưa có receipt socket/ZCode SDK của request thật. Chưa xác định chính xác process source revision/effective recovery policy lúc incident hoặc dump RAM health lúc đó. Chưa rollout/bật policy, sửa code, gọi upstream trả phí, đổi catalog/DB live, restart/reload router/Harness, commit/push hoặc chạy full-suite. Health hiện tại và bằng chứng pi-ai/Harness lịch sử không thay thế nghiệm thu ZCode.

## 9. Kiểm chứng phiên điều tra

- SQLite: toàn bộ kết nối `mode=ro`; cửa sổ 16 lượt cố định và các provider request IDs ở §3.2, không xuất secret/content.
- Health guard: replay timestamp/attempt duration thực đo trên state RAM cô lập, mỗi lỗi count1/cooldown0; dọn state trong process probe sau kiểm.

### 9.1. Review độc lập và probe hai mode

Reviewer `dual-mode-review` chạy inline probe bằng `C:/Python314/python.exe -B -`, không tạo tracked script, không dùng DB live/network; fixture SSE tổng hợp đúng thứ tự 14 event và seq `0..12,0`. Dùng output text rỗng, reasoning giả và padding để khớp tổng byte tap, **không tái tạo nội dung gốc**. Assert actual factory args, `_tap_passthrough` và alias map; replay dùng reserved function `web_search` để tạo alias thật. Bridge HEAD `4d97ddde5c0c4673078c3aae1c717c8869823fb4`, import từ `D:/Code/protocol-bridge/src/protocol_bridge/__init__.py`; streaming source/test khảo sát không có diff ở hai repo.

| Kiểm chứng synthetic | Tap | Replay |
|---|---|---|
| Actual `_tap_passthrough` | `True` | `False` |
| Actual alias map | `{}` | `{"pb_alias_web_search":"web_search"}` |
| Upstream observer | 14 events, `0 <= 12` | 14 events, `0 <= 12` |
| Shield | `non_holdable`; giữ 10/3931 B, xả 11/4230 B | `non_holdable`; giữ 1/404 B, xả 2/1064 B |
| Trigger types | `reasoning_summary_text.delta` | `output_item.added`, `reasoning_summary_part.added`, `reasoning_summary_text.delta` |
| Client observer tại translator | Không có | 6 events, `ok=true` |
| Router output | 4 chunks; một `event:error`, `server_error`/502 | 2 chunks; một `event:error`, `server_error`/502 |
| `response.failed` / `response.completed` downstream | Đều không có | Đều không có |
| Parser complete / sidecar writes / close count | `False / 0 / 1` | `False / 0 / 1` |

Replay compact có counts khác vì emitter bỏ empty text và tái tạo lifecycle gộp nhiều SSE event trong một chunk; sequence output có bộ đếm riêng. Cả hai vẫn giữ anomaly upstream. Client observer `ok=true` của replay không biến terminal lỗi thành success. Probe đầu đòi replay trigger chỉ có một event type và fail assertion của probe; sửa thành membership theo chunk gộp rồi chạy lại toàn probe PASS, không sửa production source.

Control độc lập: (a) giữ `response.failed`, seq cuối `13`: vẫn terminal failure, hết sequence warning; (b) terminal `response.completed`, seq cuối `0`: parser complete, terminal error rỗng nhưng vẫn warning. Do đó không quy mọi sequence anomaly thành failure, cũng không coi sửa sequence là chữa terminal lỗi.

[Parser response.failed](../../../../protocol-bridge/src/protocol_bridge/stream_responses.py#L217) chép error vào `terminal_error`, trả canonical error; không gọi completion. Root đã đọc trực tiếp nhánh này và [fixture capture mode thực](../../../tests/integration/test_stream_recovery_contract.py#L46), kiểm source/test streaming liên quan không có diff, chạy lại bộ test bên dưới.

**Giới hạn nội dung:** shield predicate dùng `(lead + text).lstrip()` cho cả output text và reasoning delta, chấp nhận chuỗi rỗng/whitespace/partial prefix hoặc bắt đầu bằng `{"error"`/`{"code"`. Prefix state được dùng chung; `non_holdable` tại reasoning chứng minh chunk trigger không thỏa predicate với state lúc đó, không chứng minh chính xác nội dung text/reasoning. Metadata không đủ tái hiện nguyên văn payload, tool arguments hay cache identity toàn phần.

### 9.2. Kiểm chứng test và tài liệu

Reviewer chạy bốn file stream bên dưới: **162 passed in 13.66s**, exit0; focused selection trước đó **82 passed, 46 deselected in 3.52s**, là lượt riêng, không cộng kết quả. Root chạy lại bốn file cộng design guard:

```powershell
C:\Python314\python.exe -B -m pytest -q -p no:cacheprovider tests/atoms/test_L3_stream_precommit_shield.py tests/atoms/test_L3_stream_terminal_error.py tests/atoms/test_L3_stream_live_sse.py tests/integration/test_stream_recovery_contract.py tests/test_design_spec.py
```

Kết quả root: **176 passed, 1 failed in 17.00s**; toàn bộ 162 stream cases PASS, 14 design cases PASS. Failure duy nhất `test_request_investigation_system_and_cases_synced`: hồ sơ mới được tạo nhưng chưa đăng ký vào INDEX ở thời điểm chạy. Đã thêm hàng hồ sơ và hàng tra triệu chứng, giữ nguyên source/test/guard. Kiểm lại `tests/test_design_spec.py` sau đồng bộ: **15 passed in 1.04s**, exit0. Validator tài liệu riêng xác nhận đủ 9 mục, mọi local Markdown link có đích tồn tại và không trailing whitespace; `git diff --check -- docs/investigations/INDEX.md` PASS. Các kết quả là lượt chạy riêng, không ghép thành một lần full-suite PASS.
