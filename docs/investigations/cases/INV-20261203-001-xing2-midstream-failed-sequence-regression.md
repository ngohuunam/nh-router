# INV-20261203-001 — XING-2 lỗi giữa luồng, sequence lùi và cache thấp từ trước

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261203-001` |
| **Ngày xảy ra / điều tra** | Xảy ra `2026-12-03T11:57:26.966Z–12:00:36.509Z` (`18:57:26.966–19:00:36.509 +07:00`); điều tra ngày `2026-12-03` |
| **Request chính** | `req-04b0b509e5c644a68fc6f73c1302dc66`; `RL 9374`, `ATT 11413`, diagnostics `18375–18376` |
| **Chuỗi liên quan** | Toàn session 32 requests; 31 trên `XING-2` (26 thành công, 5 lỗi); đối chiếu sâu 10 request trước và toàn bộ 6 request sau, gồm 5 request sau cùng leg |
| **Session / Turn** | `d8489b6d-42c4-4bb8-a27f-4b0c21bb7729` / `turn_1_8ef64faf` |
| **Client / Template / Leg / Provider** | `cli-zcode` / `tpl-code-auditor` / `XING-2` / `prov-xingchi-api` / `gpt-6.1-sol`; `openai_responses → openai_responses` |
| **Mã lỗi / Cảnh báo** | Kết quả log `502`, `stream_error`, `upstream_error`; `WARNING NH_WIRE_ANOMALY`, `non_monotonic_sequence_number`, stage `upstream_mid_stream` |
| **Phiên bản Router lúc xảy ra** | Chưa xác minh version tiến trình live tại thời điểm request. Source đối chiếu `0.7.3`, HEAD `da69257c239fb63dc36fc17d1f0c5eb993d8608b`; routing snapshot `43` |
| **Phán quyết** | `UPSTREAM_PROXY_RELAY_DRIFT` (`KEEP_WARNING`); lỗi do upstream phát `response.failed`, nguyên nhân nội bộ upstream chưa xác định. Stop sau commit và cooldown sau 3 lỗi là hành vi đúng thiết kế |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Request chạy một upstream attempt trên `XING-2`, kéo dài **189.523 giây**, nhận 7 frame SSE rồi kết thúc bằng `response.failed`, mã `upstream_error`, thông điệp `Upstream request failed`. Wire observer đồng thời thấy sequence lùi `0 <= 3`. Đây là lỗi thực sự trong stream, không phải telemetry lành tính có thể tắt warning. Không có bằng chứng sequence lùi chính là nguyên nhân khiến upstream thất bại; hai dấu hiệu cùng xuất hiện.

Client chạy `stream_tap_passthrough`, `stream_started=true`. Router đã commit stream và ghi action `stop`; không thể retry/failover rồi nối một kết quả khác vào stream đã phát. `502` là kết quả thất bại được log, **không chứng minh HTTP status ban đầu xuống client cũng là 502**.

Chuỗi có **5 lỗi cùng dạng**, kéo dài `189.5–199.5s`, tổng thời gian request lỗi khoảng `980.066s`. Sau lỗi thứ ba ở `RL 9376`, diagnostic `18380` xác nhận cooldown **45s**, `burst_count=3`. Request tiếp theo `RL 9377` bỏ qua `XING-2` vì không có credential khả dụng, thử `CLI-1` hai lần rồi thành công trên `FAN-3`.

Cache thấp đã xuất hiện trước lỗi: 10 lượt sát trước có tỷ lệ `0–4.84%`; 26 lượt thành công trên `XING-2` có tổng `75,264 / 1,816,937 = 4.1424%`. Cả 31 lượt cùng một fingerprint key và một prefix hash. Lỗi không có usage nên các số `0 tokens` là thiếu số đo, không đủ kết luận cache bằng 0 hay upstream không tính phí. Prefix hash không phải hash toàn bộ prompt.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Các lệnh sau chỉ đọc log và metadata; không gọi lại provider:

```powershell
C:\Python314\python.exe -m app.cli --json logs trace req-04b0b509e5c644a68fc6f73c1302dc66
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id req-04b0b509e5c644a68fc6f73c1302dc66
```

Truy vấn toàn bộ session với SQLite read-only, lấy cả `provider_request_id`, key fingerprint, prefix và từng timeline SSE:

```powershell
@'
import json, sqlite3
from app.config import get_settings
sid = 'd8489b6d-42c4-4bb8-a27f-4b0c21bb7729'
conn = sqlite3.connect(f'file:{get_settings().db_path}?mode=ro', uri=True)
conn.row_factory = sqlite3.Row
for row in conn.execute('''
 SELECT id,request_id,timestamp,leg_id,status_code,input_tokens,cached_tokens,
 latency_ms,key_fingerprint,prefix_hash,provider_request_id,config_version
 FROM request_logs WHERE session_id=? ORDER BY id
''', (sid,)):
 print(json.dumps(dict(row), ensure_ascii=False))
for row in conn.execute('''
 SELECT d.id,d.request_log_id,d.event_code,d.ts_utc,d.context_json,d.wire_shape_json
 FROM diagnostic_events d JOIN request_logs r ON r.id=d.request_log_id
 WHERE r.session_id=? ORDER BY d.id
''', (sid,)):
 print(json.dumps(dict(row), ensure_ascii=False))
conn.close()
'@ | C:\Python314\python.exe -
```

Đã đọc allowlist cấu hình từ `routing_versions.snapshot_json` phiên bản `43` và catalog hiện tại; không dump snapshot, không đọc/giải mã secret, không ghi DB live. Đã quét metadata hai JSONL hiện có: mỗi file 10,325 bản ghi, đến `2026-12-03T12:07:44.354Z`, không có correlation request chính; không suy ra request không tồn tại từ sự vắng mặt đó.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1. Request chính và timeline

- `request_logs.latency_ms=189522.6779`, `attempt.latency_ms=189497.8110`; một attempt, action `stop`.
- `provider_request_id`: `f1e37fc7b8c922f07edbafa5e75cdd74, 4e5fdc44-deed-47ba-9f77-af02bc7e6e43`. Trường log chứa hai ID, chưa xác minh ý nghĩa từng hop.
- Key fingerprint `e2137ebb583010fa`, prefix hash `252862226b75e23ed248cdc9d011f831`; toàn 31 request `XING-2` chỉ có một giá trị mỗi loại.
- Stage request: client 131 items (`19 message / 46 function_call / 46 function_call_output / 20 reasoning`), upstream 129 items (`17 / 46 / 46 / 20`), cả hai `schema_ok=true`. Metadata không chứa nội dung hai message khác biệt; chưa quy kết nội dung bị cắt hay lỗi dịch.
- Upstream: 7 frames, terminal có mặt, `has_usage=false`, `healed_frames=0`, anomaly duy nhất `Responses sequence_number regressed (0 <= 3)`.
- Client: `stream_tap_passthrough`, `stream_started=true`, 7 frames. `schema_ok=true` ở client stage không phải xác nhận sequence đã được sửa; tap stage không có observer client độc lập.
- Diagnostic `18375`: `DEBUG NH_GATE_BLOCKED_LEG`, `FAN-3`, `Max output 128000 > 65536` lúc `11:57:26.966Z`; diagnostic `18376`: wire anomaly lúc `12:00:36.508Z`.

Timeline theo thứ tự quan sát (metadata chỉ lưu thứ tự/tổng số, không có timestamp từng frame):

```text
1 codex.rate_limits
2 codex.response.metadata
3 response.created
4 response.in_progress
5 response.output_item.added
6 response.output_item.done
7 response.failed
```

Không có `response.relay_ready` trong request chính. Không áp nguyên nhân chuyển relay/cache của `INV-20261128-001` cho case này khi chưa có bằng chứng.

### 3.2. Chuỗi lân cận cùng session

Thời điểm là lúc log hoàn tất, múi giờ `Asia/Saigon (+07:00)`. `—` là thiếu usage, không phải cache 0%.

| RL | Hoàn tất +07:00 | Leg | Kết quả | Input | Cached | Cache | Latency ms |
|---|---|---|---|---:|---:|---:|---:|
| 9361 | 18:52:32.823 | XING-2 | 200 | 73990 | 3584 | 4.84% | 13947.8 |
| 9362 | 18:54:37.648 | XING-2 | 200 | 81875 | 3584 | 4.38% | 124447.4 |
| 9364 | 18:54:54.274 | XING-2 | 200 | 88196 | 0 | 0% | 15855.9 |
| 9366 | 18:55:11.707 | XING-2 | 200 | 89895 | 3584 | 3.99% | 15223.2 |
| 9368 | 18:55:35.513 | XING-2 | 200 | 90433 | 3584 | 3.96% | 23555.5 |
| 9369 | 18:55:50.687 | XING-2 | 200 | 92043 | 0 | 0% | 14477.8 |
| 9370 | 18:56:22.809 | XING-2 | 200 | 93027 | 3584 | 3.85% | 30204.3 |
| 9371 | 18:56:31.699 | XING-2 | 200 | 94105 | 3584 | 3.81% | 8690.1 |
| 9372 | 18:56:55.771 | XING-2 | 200 | 94857 | 3584 | 3.78% | 23812.2 |
| 9373 | 18:57:25.812 | XING-2 | 200 | 95581 | 3584 | 3.75% | 29664.6 |
| **9374** | **19:00:36.509** | **XING-2** | **502** | **0** | **0** | **—** | **189522.7** |
| 9375 | 19:03:56.805 | XING-2 | 502 | 0 | 0 | — | 198230.9 |
| 9376 | 19:07:35.419 | XING-2 | 502 + cooldown | 0 | 0 | — | 193803.4 |
| 9377 | 19:08:02.408 | FAN-3 | 200 recovered | 118947 | 0 | 0% | 26522.6 |
| 9378 | 19:27:45.273 | XING-2 | 200 | 91936 | 3584 | 3.90% | 23326.2 |
| 9379 | 19:31:04.483 | XING-2 | 502 | 0 | 0 | — | 198960.5 |
| 9380 | 19:34:24.667 | XING-2 | 502 | 0 | 0 | — | 199548.1 |

Cả 17 request ở bảng có `config_version=43`. Snapshot template thứ tự `XING-2 → CLI-1 → FAN-3`; `XING-2` và `FAN-3` đều `stream_error: stop`, `5xx: retry(1) → next_leg`. `FAN-3.allow_output_up_to=65536`; `XING-2=128000`. Giới hạn này khớp catalog hiện tại nhưng snapshot là bằng chứng cấu hình routing tại thời điểm request.

### 3.3. Năm lần thất bại, cooldown và failover thực tế

| RL | Frames | Sequence anomaly | Nội dung trước failure (chỉ loại/count) |
|---|---:|---|---|
| 9374 | 7 | `0 <= 3` | 1 output item added/done |
| 9375 | 7 | `0 <= 3` | Cùng loại timeline RL 9374 |
| 9376 | 50 | `0 <= 46` | Có 41 `response.output_text.delta` |
| 9379 | 15 | `0 <= 11` | Có reasoning summary delta |
| 9380 | 15 | `0 <= 11` | Cùng loại timeline RL 9379 |

Cả năm kết thúc bằng `response.failed`, `upstream_error`, không usage, không heal. Không thể kết luận tất cả đều là prelude rỗng: `RL 9376` đã có output text, `RL 9379/9380` có reasoning summary.

Diagnostic `18380` lúc `12:07:35.413Z`: `NH_STREAM_BURST_COOLDOWN`, `cred_id=cred-59fc26763d9a`, `burst_count=3`, `cooldown_seconds=45.0`, `cooldown_until=1796299700.395`. Ngay sau đó `RL 9377`:

1. Attempt 1: `XING-2 gate_blocked`, `Không có key/OAuth khả dụng`.
2. Attempt 2: `CLI-1`, `502 missing_choices`, action `retry` trên cùng key mask.
3. Attempt 3: `CLI-1`, `502 missing_choices`, action `next_leg`.
4. Attempt 4: `FAN-3`, `200`; wire stage `recovered`.

`CLI-1` trả JSON bọc `{data:{choices:...},success:...}`, không có `choices` ở top level. Đây là lỗi hợp đồng payload phụ được quan sát trên request lân cận, không phải nguyên nhân chính `RL 9374`. `RL 9377` có hình dạng khác (client không có `stream`/`max_output_tokens`, 60 tools thay vì 12); không dùng cache 0% của nó để suy ra failover cùng một payload chắc chắn phá cache.

Sau khoảng nghỉ hơn 19 phút, `RL 9378` quay lại `XING-2` thành công; hai lỗi sau đó chưa đủ ngưỡng 3 trong cửa sổ mới. Việc không có cooldown thứ hai tại `RL 9380` không chứng minh health guard hỏng.

Quét lịch sử tìm thêm 8 request `XING-5` có `non_monotonic_sequence_number` từ `2026-11-29T23:27:28.272Z` tới `2026-12-02T11:12:25.863Z`: 7 kết quả 200, 1 kết quả 499. Sequence warning đơn lẻ không đủ giải thích lỗi; 5 request `XING-2` ở đây đều có terminal failure thực sự.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

Source `nh-router` được đối chiếu với graph tại đúng HEAD `da69257c239fb63dc36fc17d1f0c5eb993d8608b`. `protocol-bridge` dùng editable import tại `D:/Code/protocol-bridge/src/protocol_bridge/`, HEAD `9ea832c075b949362717e73896078ed97bdfe9d7`; checkout có thay đổi sẵn ở các file OpenAI Chat/test liên quan, không sửa trong phiên này. Không coi HEAD đó là toàn bộ trạng thái working tree của bridge.

- `app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py:148`: `PreCommitSseShield.accept()` chỉ giữ chunk khi holdable **và** còn ngân sách 16 chunk / 4096 byte; vượt một ngưỡng hoặc gặp dữ liệu có thể commit thì `self.committed=True`, xả buffer. Số frame ít hơn 16 không đảm bảo chưa commit; chunk không đồng nghĩa SSE event.
- `response.output_item.added` kiểu function call có thể commit; added/done kiểu reasoning có thể giữ. Vì metadata live không lưu `item.type`, byte count hay chunk boundaries, **chưa xác định frame/nguyên nhân commit của RL 9374**.
- `app/atoms/L3_protocol_bridge/stream_and_response_bridge/atom.py:145`: `_prime_live()` phân biệt `StreamPreByteFailure` với trường hợp đã lấy first chunk; pre-byte failure còn cơ hội qua error script, committed stream không còn an toàn để thay kết quả.
- `app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py:219`: trace stage client tap là metadata tổng hợp, không phải client sequence validator độc lập. `NH_WIRE_ANOMALY` cần giữ ngay cả khi stage client `schema_ok=true`.
- `app/atoms/L2_domain/stream_health_guard/atom.py`: guard đếm theo `(leg_id, cred_id)`, cửa sổ 900s, ngưỡng 3, cooldown tăng `45 → 90 → 180s`; success ngắn dưới 60s không xóa ngay lịch sử lỗi dài. Diagnostic live xác nhận ngưỡng đầu đã hoạt động.

Đối chiếu chi tiết bridge: `D:/Code/protocol-bridge/src/protocol_bridge/__init__.py:402` chọn tap khi cùng protocol và không unalias tools; `D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py:430` parse/observe rồi tap trả dòng gốc, `D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py:467` đặt upstream `allow_heal=False`. `D:/Code/protocol-bridge/src/protocol_bridge/stream_responses.py:204` nhận failure và đặt terminal error ở dòng 217–220; `D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py:380` ghi sequence regression, `D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py:581` đánh dấu terminal cả khi failure. Replay phát `event:error` ở `D:/Code/protocol-bridge/src/protocol_bridge/stream_responses.py:399`, tự cấp sequence tăng ở `D:/Code/protocol-bridge/src/protocol_bridge/stream_responses.py:618`; không chữa failure upstream.

Nhánh sau commit tại `app/atoms/L3_protocol_bridge/stream_live_sse/atom.py:99` và handoff `app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py:145` không thực hiện network retry. Finalizer `app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py:212` dùng effective class `stream_error` nếu không có custom rule; dòng 236 ghi burst cho non-aborted failure. Probe finalizer cô lập `db_path=None`, generic upstream_error, duration `189.5s`: kết quả `stop/502`; lỗi liên tiếp cho cooldown `0,0,45,90,180s`. Các probe không ghi DB.

Đã chạy probe tổng hợp tại máy bằng `Python -B` qua stdin; không tạo test/source mới, không đọc payload thật, không gọi mạng. Dựng cùng thứ tự 7 events rồi đưa qua translator và shield ở cả hai tap mode:

| Probe | `tap_mode=True` | `tap_mode=False` |
|---|---|---|
| Reasoning `encrypted_content` giả dài 16 | Shield chưa commit trước failure; có thể xử lý pre-byte | Cùng cơ chế trước commit |
| Reasoning `encrypted_content` giả dài 5000 | Vượt 4096 byte, commit ở frame 6 `output_item.done`; sequence gốc `[0,1,2,3,0]` đi xuống | Emitter tái phát sequence `[0,1,2,3,4]`; failure vẫn tồn tại |
| Item kiểu function call | Commit từ frame 5 added | Có thể commit khi function call bắt đầu; observer thêm `missing_function_call_arguments_done` |

Probe chứng minh cơ chế có thể xảy ra, **không tái hiện byte-for-byte request thật**. Việc live chỉ có sequence anomaly khiến giả thuyết reasoning/byte budget phù hợp hơn function call trong probe, nhưng không đủ chốt nguyên nhân commit. Tái đánh số ở replay không chữa lỗi upstream; tap giữ sequence gốc. Giữ cảnh báo upstream trong cả hai nhánh.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định cần tránh | Sự thật kiểm chứng |
|---|---|
| “Chỉ là warning sequence, có thể ignore.” | Terminal `response.failed` thật; năm lần thất bại. Sequence drift và upstream error cần được phân biệt, không bỏ warning. |
| “7 frames <16 nên shield chắc chắn hỏng.” | Còn byte budget 4096 và loại chunk; live không giữ đủ metadata để xác định trigger. Probe reasoning dài chứng minh có thể commit trước failure. |
| “`schema_ok=true` nghĩa là client sequence đã được chữa.” | Tap client stage không có sequence observer độc lập; tap chuyển tiếp sequence gốc. |
| “502 nên áp ngay retry(1) của HTTP 5xx.” | Đây là `stream_error` sau commit, snapshot cấu hình `stop`; retry sau commit có nguy cơ ghép hai kết quả. |
| “Không failover vì cooldown không chạy.” | Diagnostic 18380 ghi cooldown 45s sau lỗi thứ ba; request kế tiếp thực tế đã recovered. |
| “Cache sụt về 0 vì request lỗi/đổi key.” | Cùng key/prefix, cache thấp đã có trước; lượt lỗi không có usage. Chưa đủ dữ liệu về full prompt/backend cache để chốt nguồn miss. |
| “FAN-3 luôn cứu được cùng payload.” | Payload `max_output_tokens=128000` bị gate `>65536`; request recovered có shape/output cap khác. |
| “~190–200s chắc chắn là timeout router.” | Log ghi upstream terminal error, không phải timeout exception; chưa có upstream internal logs để chốt timeout tầng nào. |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

### Khuyến nghị làm ngay

1. **Ưu tiên xử lý độ ổn định upstream XING-2**: dùng hai `provider_request_id`, UTC interval và chuỗi năm lỗi ở trên để đối chiếu log phía provider về `upstream_error`/sequence reset. Không gửi prompt/secret. Đây là phương án khuyến nghị đầu tiên vì lỗi thực sự đến từ stream upstream; không cần đổi routing/payload, bảo toàn cache và áp dụng cho cả tap/replay. Phiên này chỉ chuẩn bị evidence, chưa liên hệ provider.
2. **Kiểm tra khả năng dùng leg dự phòng trước lượt mới**: ở cấu hình client `cli-zcode`, cân nhắc `max_output_tokens <=65536` nếu phù hợp nhu cầu để `FAN-3` vượt capability gate; hoặc chọn leg dự phòng thật sự hỗ trợ 128000. Không khai khống `FAN-3.allow_output_up_to` cao hơn khả năng model. Đồng thời xử lý JSON wrapper của `prov-cline`/`CLI-1` theo hợp đồng OpenAI Chat (cấu hình endpoint/provider hoặc adapter có đặc tả), vì hai attempt `missing_choices` đã làm fallback chậm. Đây là đề xuất vận hành, chưa chỉnh live. Giữ lịch sử/prefix/key; thay output cap hoặc provider vẫn phải đo lại cache, không cam kết cache giữ nguyên. Tap/replay đều dùng cùng gate; sửa schema provider cần kiểm cả stream lẫn non-stream.

### Tùy chọn tối ưu

- Thêm telemetry zero-content trong `app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py` và `stream_live_sse` để ghi `commit_reason`, số byte/chunk đã giữ, event/item type và monotonic timestamp; không lưu ciphertext hay prompt. Sau khi có bằng chứng mới mới cân nhắc giới hạn buffer reasoning riêng; không tăng buffer vô hạn hoặc retry sau commit. Thay đổi này cần version bump và regression cả tap/replay, shield, observer; telemetry không thay payload nên cache có thể được giữ nguyên.
- Nếu cần điều tra cache riêng, dùng chuỗi cùng `(leg_id, cred_id)` và metadata độ ổn định phần đầu prompt/client; đối chiếu TTL/backend affinity ở provider. Không dùng `prefix_hash` hiện tại để khẳng định toàn bộ prompt không đổi và không xoay key nhằm “thử cache”.

### Giữ nguyên theo thiết kế (kèm lý do)

- Giữ `stream_error: stop` khi stream đã commit; giữ `5xx: retry(1) → next_leg` cho lỗi đủ điều kiện trước commit. Tránh trộn output và giữ cache trên cùng key khi retry an toàn.
- Giữ ngưỡng burst `3 / 900s` và `45 → 90 → 180s`; đã có bằng chứng hoạt động, không hạ ngưỡng vì 1–2 lỗi.
- Giữ `NH_WIRE_ANOMALY` và observer sequence; không thêm event/error vào ignore list. Replay đánh lại sequence không loại bỏ nhu cầu quan sát upstream.

**Đã thực hiện:** tra tiền lệ, CLI trace/diagnostics, SQL read-only toàn session và lịch sử warning, đọc allowlist snapshot 43, đối chiếu source đúng HEAD, probe tổng hợp hai tap mode, lập hồ sơ và cập nhật INDEX/SPEC/CHANGELOG. Không thay source, routing, live DB, credential, service hoặc payload người dùng. Không cần version bump cho phiên chỉ sửa tài liệu. Kiểm chứng P7: `C:\Python314\python.exe -m pytest -v tests/test_design_spec.py` đạt **15 passed in 2.08s**, gồm version single-source và đồng bộ investigation/index/spec. `git diff --check` không có lỗi whitespace; Git chỉ cảnh báo chuẩn hóa LF→CRLF cho INDEX. Không dùng kết quả này để tuyên bố đã sửa hoặc tái hiện upstream live.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Mở bug router/bridge nếu có metadata chứng minh shield commit khi mọi chunk đều holdable, dưới cả hai ngưỡng và chưa gặp loại dữ liệu cho phép commit; hiện chưa có bằng chứng này.
- Mở bug nếu probe đầy đủ chứng minh tap sửa payload/sequence ngoài hợp đồng, replay làm mất failure, hoặc client nhận output từ hai attempt sau commit.
- Mở bug health guard nếu có từ 3 lỗi cùng leg/credential trong 900s mà không cooldown (cần kiểm duration, recovery và tiến trình); case này đã có cooldown.
- Mở lại điều tra upstream nếu thêm lỗi `response.failed`, lùi sequence, hoặc lỗi dài ~190–200s tiếp tục trong cửa sổ mới.
- Dừng trước probe upstream tốn tiền, DB malformed/không mở được read-only hoặc phát hiện secret chưa redaction; không gặp điều kiện đó trong phiên này.

## 8. Chưa làm / Chưa verify

- Chưa có raw frame/byte count/chunk boundaries/item.type của RL 9374; chưa biết lý do và thời điểm shield commit thực tế; probe chỉ chứng minh các cơ chế khả dĩ.
- Chưa có log nội bộ provider; chưa xác định backend/pool, timeout tầng nào, hay nguyên nhân cụ thể phát `upstream_error` và sequence reset. Chưa chứng minh drift gây ra failure hoặc cache miss.
- Chưa xác minh version daemon lịch sử, actual initial HTTP status ở socket client và mức phí upstream khi thiếu usage.
- Chưa đối chiếu full prompt hoặc ciphertext; không giải mã secret. Chưa chốt lý do 131→129 items hoặc cache chỉ quanh 3584 tokens.
- Chưa thực hiện thay output cap, sửa provider wrapper, đổi routing/key, mở rộng shield hoặc bổ sung telemetry; các mục này là đề xuất cho phiên triển khai riêng.
- Chưa gửi request live để tái hiện; chưa liên hệ nhà cung cấp. Không dùng kiểm thử tài liệu để tuyên bố đã sửa lỗi upstream.

## 9. Cập nhật sau điều tra — bản vá source `0.7.5` (2026-12-03)

Mục "Tùy chọn tối ưu" ở §6 đã được triển khai ở mức source (chưa bật/không cần bật cấu hình): `PreCommitSseShield` phát telemetry zero-content `NH_STREAM_PRECOMMIT_COMMITTED` (`INFO`, `category=stream_lifecycle`, `source=stream_precommit_shield`, tối đa `1` sự kiện/request) với `context = {commit_reason, tap_mode, buffered_frames, buffered_bytes, released_frames, released_bytes, held_event_types[:32], trigger_event_types[:16]}`; `commit_reason` ∈ {`non_holdable`, `frame_limit`, `byte_limit`, `frame_and_byte_limit`, `eof_flush`}. Sự kiện **không** chứa prompt/delta/token/id/header và không thay đổi byte phát ra, nên tiền tố prompt cache được giữ nguyên.

Thay đổi kéo theo:

- `finalize_post_byte_stream_outcome` tách sang atom mới `L3_protocol_bridge/stream_post_byte_outcome` (`91` dòng) để lá chắn giữ trần `B1` `250` dòng; hai sự kiện hậu-byte (`NH_ES_CUSTOM_RULE_MATCHED`, `NH_STREAM_BURST_COOLDOWN`) nay mang `source="stream_post_byte_outcome"`.
- `stream_live_sse` tạo shield với `tap_mode=(rb.up_proto == inbound.src_proto) and not tx.tool_alias_map`, đúng biểu thức `create_stream_translator` dùng để chọn nhánh tap, nên telemetry phân biệt được tap (`IR-03`) và nhánh dịch.
- Shield tự capture `(log_context, collector)` lúc khởi tạo nên event `eof_flush` phát muộn ngoài context gốc vẫn gắn đúng `request_id`/`trace_id`; test `test_live_sse_aclose_under_foreign_contextvars_does_not_hijack_or_steal_collector` được cập nhật kỳ vọng theo hành vi mới.

Kiểm chứng đã chạy: `test_L3_stream_precommit_shield.py` (`14/14`) + `test_L3_stream_post_byte_outcome.py` (`6/6`) → `20 passed`; cụm stream `live_sse`/`sse_consumer`/`shield`/`post_byte` → `40 passed`; `test_arch_guard.py -k "not test_b10_ui_untouched"` → `9 passed, 1 deselected`; `test_design_spec.py` → `15/15`; UI `213/213` và build `0.7.5` PASS.

**Giới hạn còn lại (chưa verify):** đây vẫn chỉ là *khả năng quan sát* — nguyên nhân upstream và thời điểm commit thật của `RL 9374` chỉ chốt được khi sự kiện này xuất hiện trên lưu lượng mới (cần restart tiến trình để nạp code mới; phiên này **không** restart daemon và **không** ghi DB live). Chưa tái hiện lỗi, chưa liên hệ nhà cung cấp.
