# INV-20261209-001 — XING-5 read timeout, td-2 bị ngắt giữa stream

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261209-001` |
| **Ngày xảy ra / điều tra** | `2026-12-09 01:20:48Z` (`2026-12-09 08:20:48+07:00`), kết thúc `01:26:00.364Z` (`08:26:00.364+07:00`) |
| **Request chính** | `req-e20ac6fff807451f89235e5ef4028636` (`request_logs.id = 28701`, `request_attempts.id = 34390, 34391`, `diagnostic_events.id = 77053..77056`) |
| **Chuỗi liên quan** | `RL 28690..28765` trong cùng session; 4 request trước và 15 request sau target trong dữ liệu đọc được; cùng leg td-2 chỉ có 2 request trước và 4 sau trong mẫu, nên không giả định có ±5 request td-2 trước incident |
| **Session / Turn** | `901a727a-bf15-442d-ade8-fd5e675b30bc` / `turn_4_abf2b1fc` |
| **Client / Template / Leg / Provider** | `cli-dsh` / `tpl-dsh` / XING-5 → CLI-1 (paused) → td-2 / `prov-xingchi-api` (`gpt-6.1-sol`) → `prov-api-trungdungth-top` (`deepseek-v4.1-flash`) |
| **Mã lỗi / Cảnh báo** | HTTP `504 timeout` ở attempt XING-5 rồi HTTP `499 client_disconnected` ở td-2; `NH_STREAM_PRECOMMIT_COMMITTED` INFO; `chat_tools_with_reasoning_unsupported` INFO; wire trace ghi `client_disconnect`, `ok=true`, không anomaly |
| **Phiên bản Router lúc xảy ra** | Source hiện tại `0.7.13`; bản đang chạy tại thời điểm request không được ghi trực tiếp và chưa xác minh |
| **Phán quyết** | `CLIENT_INBOUND_ISSUE` (client disconnect được quan sát, tác nhân gây ngắt chưa xác định) + `EXPECTED_ROUTING_BEHAVIOR` (`timeout → next_leg`, rồi không retry stream đã commit) |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Request chờ XING-5 khoảng `300.555s` và nhận `504 ReadTimeout`; error script chọn `next_leg`. CLI-1 bị bỏ qua vì paused. td-2 bắt đầu stream Responses cho client và sau khoảng `10.772s` bị cancel/disconnect, kết quả cuối ghi `499`, tổng latency `311.465s`. Đây là diễn biến phù hợp với timeout trước byte đầu rồi client disconnect sau khi stream đã mở; log không xác định ai/điều gì phát lệnh cancel (SDK, client, proxy trung gian hoặc deadline ở tầng khác).

Không tìm thấy bằng chứng lỗi trong router, sai xử lý shield, hay nguyên nhân từ reasoning INFO. Không có usage của request lỗi nên cache hit là **N/A**, không phải 0%. Giữ nguyên source, error script, key và cache identity. Khuyến nghị trước mắt: đối chiếu deadline/cancel log ở client và gateway khi có thể; chỉ điều chỉnh timeout sau khi xác nhận deadline thật.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Các truy vấn SQLite của phiên điều tra đều mở bằng URI read-only `?mode=ro`, `uri=True`; không ghi DB và không giải mã secret. Lệnh xem trace/diagnostics:

```powershell
C:\Python314\python.exe -m app.cli --json logs trace req-e20ac6fff807451f89235e5ef4028636 --full
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id req-e20ac6fff807451f89235e5ef4028636
```

Truy vấn lân cận có thể chạy read-only:

```powershell
@'
import sqlite3, json
from app.config import get_settings
con = sqlite3.connect(f"file:{get_settings().db_path}?mode=ro", uri=True)
con.row_factory = sqlite3.Row
sid = "901a727a-bf15-442d-ade8-fd5e675b30bc"
rows = con.execute("""SELECT id, request_id, leg_id, status_code, input_tokens,
 cached_tokens, latency_ms, prefix_hash, key_masked, provider_request_id,
 config_version, timestamp FROM request_logs WHERE session_id=? ORDER BY timestamp""", (sid,))
for row in rows:
    d = dict(row)
    d["cache_pct"] = round(100*d["cached_tokens"]/d["input_tokens"], 4) if d["input_tokens"] else None
    print(json.dumps(d))
'@ | C:\Python314\python.exe -
```

Không tái phát sự kiện live: timeout/disconnect phụ thuộc vào client và upstream thật; không gửi request có phí hoặc gây side effect để tạo lại.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1. Request và timeline

| Mốc | Bằng chứng |
|---|---|
| `01:20:48.908Z` | Diagnostic `77053`: CLI-1 / `prov-cline` bị gate vì paused; đây không phải lỗi cuối của request |
| Sau khoảng `300.555s` | Attempt `34390`: XING-5, HTTP `504`, `ReadTimeout`, action `next_leg`, không có `provider_request_id` |
| `01:26:00.353Z` | Diagnostic `77054`: shield `non_holdable`, `tap_mode=false`; giữ 1 frame/478 B, phát 2 frame/1151 B khi có `output_item.added`, `reasoning_summary_part.added`, `reasoning_summary_text.delta` |
| `01:26:00.362Z` | Diagnostic `77055`: INFO `chat_tools_with_reasoning_unsupported`; normalizer bỏ `reasoning_effort` vì Chat target không hỗ trợ reasoning cùng tools |
| `01:26:00.364Z` | Diagnostic `77056`: `NH_WIRE_TRACE`, outcome `client_disconnect`; upstream Chat có `role+text ×1`, `thinking_delta ×6`; client Responses có `created`, `in_progress`, `output_item.added`, `reasoning_summary_part.added`, `reasoning_summary_text.delta ×6`. Chưa có terminal/usage, anomalies rỗng, `ok=true` |
| `01:26:00.364Z` | Attempt `34391` và request `28701`: td-2 HTTP `499`, `client_disconnected`, attempt latency `10771.893 ms`; tổng latency `311465.128 ms`; không có `provider_request_id` |

`client_res` trong wire trace là quan sát tại translator, không chứng minh các byte đã đến socket hay SDK. Log không giữ downstream socket capture, client exception, hay nguyên nhân cancellation. Mã `499` cho biết router phân loại generator cancellation là disconnect; không nhận diện bên khởi phát.

Request ghi `input_tokens=0`, `cached_tokens=0`, `output_tokens=0`, `billing_certainty=unbilled`, cost `0`; không có terminal usage để tính cache rate. Fingerprint key masked `sk-••••••••f104` / `002c1c5aeb701543` ở XING-5 và `sk-••••••••tJIc` / `e1b4f1b9e81149f6` ở td-2. Prefix hash target `12cbe806789c3f47acc68e8012879d01`. Không có giá trị secret nào được giải mã.

### 3.2. Chuỗi session, cùng leg và cache

Đã đọc 20 request trong session: 4 request có trước và 15 có sau target. Cùng leg td-2 có 2 trước (RL `28710`, `28713`) và 4 sau (RL `28719`, `28725`, `28729`, `28765`); mẫu cùng leg trước target ngắn hơn mục tiêu ±5..10, nên giữ giới hạn đó rõ ràng.

| RL | Leg | HTTP | Cached / input | Cache | Latency |
|---:|---|---:|---:|---:|---:|
| 28690 | XING-5 | 200 | 3,760 / 4,501 | 83.5370% | 10.480 s |
| 28691 | XING-5 | 200 | 0 / 39,745 | 0% | 16.049 s |
| 28692 | XING-5 | 200 | 0 / 41,800 | 0% | 22.056 s |
| 28696 | XING-5 | 200 | 44,544 / 48,415 | 92.0045% | 88.651 s |
| **28701** | **td-2** | **499** | **no usage** | **N/A** | **311.465 s** |
| 28702 | XING-5 | 200 | 17,920 / 67,746 | 26.4517% | 16.609 s |
| 28705 | XING-5 | 200 | 0 / 52,340 | 0% | 112.256 s |
| 28710 | td-2 | 200 | 65,787 / 82,059 | 80.1704% | 228.313 s |
| 28713 | td-2 | 200 | 12,795 / 75,045 | 17.0498% | 179.054 s |
| 28719 | td-2 | 499 | no usage | N/A | 311.397 s |
| 28725 | td-2 | 200 | 84,731 / 84,990 | 99.6953% | 354.970 s |
| 28727 | XING-5 | 200 | 0 / 68,439 | 0% | 173.746 s |
| 28729 | td-2 | 200 | 75,003 / 79,332 | 94.5432% | 61.578 s |
| 28732 | XING-5 | 200 | 0 / 67,770 | 0% | 94.802 s |
| 28765 | td-2 | 499 | no usage | N/A | 323.868 s |

RL `28719` repeats the two-stage pattern: XING-5 timeout `300.592s` then td-2 `499` after `10.194s`. RL `28725` completed after XING-5 timeout `300.568s`, then td-2 succeeded in `53.667s`, total `354.970s`. This contradicts a fixed 311-second client deadline. The session has 3 observed td-2 disconnects and 4 td-2 successes in these rows; small, selected sample only.

Cache varies widely on successful neighboring requests, including same key/prefix metadata. The queried prefix hashes are `12cbe806789c3f47acc68e8012879d01` for RL `28691`, `28692`, `28696`, target `28701`, `28702`, `28705`, `28710`, `28719`, `28725`, `28727`, and `28765`; other session rows include `5c0f66cd5fbd285383513d72689e2503` (RL `28690`) and `c6b083c966c9f148c25cf9815a85a63c` (including RL `28713`, `28729`, `28732`, `28735`, `28737`, `28738`, `28741`, `28745`). The masked key is stable per leg in this sample: XING-5 `sk-••••••••f104`, td-2 `sk-••••••••tJIc`; key fingerprints are recorded above for the target attempts. Neighboring XING-5 successes have provider request IDs; td-2 rows and both target attempts have no provider request ID. Target and two other failures have no usage. Matching prefix hash and key fingerprint do not prove identical serialized payload or upstream cache pool. No causal link from cache to this disconnect is established. The reasoning INFO is also present on successful RL `28710`; it is not evidence of the disconnect cause.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

- [config.py](../../../app/config.py#L110) sets `NH_ROUTER_UPSTREAM_READ_TIMEOUT`, default `300.0s`; [bridge_client_pool](../../../app/atoms/L3_protocol_bridge/bridge_client_pool/atom.py#L55) configures HTTPX read timeout from the setting. XING-5 `300.555s` is consistent with this default. Historical daemon environment/config receipt was not stored, so the actual configured read timeout at the incident is unverified.
- [stream_live_sse](../../../app/atoms/L3_protocol_bridge/stream_live_sse/atom.py#L66) selects shield `tap_mode` from source/upstream protocol equality and tool aliases. The target is Responses client → Chat upstream, therefore replay/translation mode (`false`). Translator output is fed to shield at lines 86–111; `reasoning_summary_text.delta` is visible content, causes `non_holdable`, and releases the bounded prelude as designed.
- That release occurs after upstream content exists and commits the response. When the async generator is cancelled after output, `iter_live_sse_stream` records `client_disconnected` and finalizes `499` at lines 184–209. [stream_post_byte_outcome](../../../app/atoms/L3_protocol_bridge/stream_post_byte_outcome/atom.py#L28) returns `(no script action, no error code, no error shape, 499)` for `aborted` at lines 44–45. It does not retry a stream whose content was already released.
- On the XING-5 attempt, timeout was pre-byte and mapped to `504`; the configured standard timeout rule selects `next_leg` ([error_script_rules](../../../app/atoms/L2_domain/error_script_rules/atom.py#L28)). The route order in recorded routing version `50` was XING-5 → CLI-1 → td-2 → FAN-5; CLI-1 was paused. Thus the failover and subsequent no-retry behavior match the current live-stream contract.
- IR-03 cross-check: existing [bridge tests](../../../tests/atoms/test_L3_stream_and_response_bridge.py#L156) exercise same-protocol tap passthrough and byte preservation; its lines 181–216 cover pre-byte failover versus post-byte terminal handling. [Shield tests](../../../tests/atoms/test_L3_stream_precommit_shield.py#L540) cover telemetry in both `tap_mode=true` and `false`, and lines 493–503 verify split UTF-8 preservation. In either mode, a pre-byte timeout permits route fallback; after content commits, cancellation ends that stream without a network retry. The incident itself used `tap_mode=false`; tap-mode assessment is source/regression based, not a live replay.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| `NH_WIRE_TRACE ok=true` có nghĩa model trả lời hoàn tất | Trace không có terminal hoặc usage; `ok=true` chỉ nói wire shape được quan sát không có anomaly |
| `499` chứng minh chính coding client chủ động ngắt | Router quan sát cancellation/disconnect; không có receipt phân biệt client, SDK, proxy hay deadline tầng khác |
| Tổng `311s` chứng minh deadline cứng của client | RL `28725` hoàn tất sau `354.970s`; không thể suy ngưỡng 311s từ hai mẫu lỗi |
| `300.555s` chứng minh daemon chắc chắn dùng timeout mặc định | Trùng hợp mạnh với default `300.0s`, nhưng cấu hình môi trường của daemon lịch sử không có receipt |
| `cached_tokens=0` nghĩa cache miss 100% | Không có terminal usage; cache target là N/A |
| INFO reasoning hoặc `non_holdable` gây disconnect | Reasoning INFO có cả trên success; `non_holdable` là cách shield mở khi có nội dung thật, không phải lỗi |
| Cần tăng shield cap hoặc retry/failover tiếp sau khi đã phát byte | Shield đã mở vì nội dung; nối generation/retry sau commit có thể lặp nội dung/tool side effect và phá response. Giữ stop-on-disconnect |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Phán quyết:** `CLIENT_INBOUND_ISSUE` là nhãn gần nhất theo ma trận vì terminal outcome là `client_disconnect`; đây không phải kết luận rằng SDK cụ thể đã phát cancel. Nguyên nhân upstream trước đó là `ReadTimeout` trên XING-5; định tuyến `next_leg` và 499 sau khi td-2 stream đã commit phù hợp với thiết kế. Bên gây cancellation vẫn chưa xác định. Không có bằng chứng đủ để mở router/bridge bug fix hoặc đổi cache/routing policy.

### Khuyến nghị làm ngay

1. Nếu triệu chứng lặp lại, đối chiếu cùng timestamp với log của `cli-dsh`/SDK và gateway/proxy client-facing để xác định tầng phát cancel; ghi deadline, exception/cancel reason và liệu headers/body đã được nhận. Không suy ra từ `client_res` của translator.
2. Chỉ gửi lại lượt sau khi request cũ đã đóng và xác nhận tool/action trước đó chưa chạy hoặc có tính idempotent. Không tự động retry phần stream đã phát.
3. Tiếp tục giữ cùng `(leg_id, cred_id)` và nguyên payload/cache identity trong retry bình thường; không cooldown/rotate key do một timeout hoặc 499 riêng lẻ.

### Tùy chọn tối ưu

Sau khi xác nhận deadline client-facing và SLA, cân nhắc cấu hình `NH_ROUTER_UPSTREAM_READ_TIMEOUT` tại [config.py](../../../app/config.py#L110) để phù hợp thời gian client chờ. Tăng timeout có thể giữ XING-5 lâu hơn trước khi failover; giảm timeout làm fallback sớm hơn và có thể thay đổi leg/credential, ảnh hưởng cache affinity. Không chỉnh chỉ dựa vào default hiện tại. Timeout là transport policy, không biến đổi payload; tác động tương tự ở tap/replay trước byte đầu. Cần đánh giá riêng cancellation sau commit ở cả hai mode, nơi retry vẫn không an toàn.

### Giữ nguyên theo thiết kế

Giữ `timeout → next_leg` ở lỗi trước byte đầu, giữ skip leg paused, giữ `non_holdable` khi phát nội dung reasoning/text thật và không retry mạng sau commit/cancel. Không thêm event/warning/error pattern vào ignore list; không nới shield hoặc thay đổi sequence observer. Điều này giữ nguyên payload và tránh trộn hai generation/tool calls; tap passthrough và replay đều giữ nguyên quy tắc không nối stream đã bắt đầu.

**Phương án khuyến nghị:** chưa sửa source hay routing. Nếu lặp lại, thu receipt cancel/deadline ở client-facing stack rồi mới chọn cấu hình timeout; mọi retry user-driven chỉ sau khi đóng request cũ và xác nhận trạng thái side effect.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Mở lại router/bridge bug nếu downstream capture cho thấy router phát terminal sai thứ tự/bytes, hoặc có test tái lập cho thấy generator cancellation không được đóng upstream hay ghi `499` sai.
- Điều tra timeout cấu hình nếu daemon runtime receipt cho thấy read timeout không khớp với cấu hình đã duyệt hoặc không thể điều chỉnh qua `NH_ROUTER_UPSTREAM_READ_TIMEOUT` như hợp đồng.
- Điều tra cache riêng nếu request thành công có usage cho thấy thay đổi cache hit lặp lại cùng `(leg_id, cred_id)` và payload/prefix được kiểm chứng; không gán cache cho request hiện tại thiếu usage.
- Dừng mọi kiểm chứng đòi gọi provider tốn phí, ghi live DB, giải mã secret, đổi catalog/runtime hoặc restart/reload daemon; các bước đó không cần để kết luận giới hạn hiện tại.
- Không sửa assertion, suppress warning/event hoặc ép retry sau commit để làm sạch triệu chứng.

## 8. Chưa làm / Chưa verify

- Chưa có log SDK/downstream socket/proxy để xác định bên phát cancel hoặc client deadline.
- Chưa có receipt cấu hình môi trường/timeout của daemon tại thời điểm incident; `300s` hiện tại chỉ là default source config quan sát được.
- Cùng session có 4 request trước và 15 sau target; cùng td-2 chỉ có 2 trước và 4 sau, không đủ ±5..10 ở riêng leg. Các hàng khác leg được giữ làm bối cảnh, không xem là mẫu cùng leg.
- Không có provider request ID cho hai attempt target; không có usage/billing certainty thực tế phía upstream để đối chiếu cache/chi phí.
- Không thực hiện live replay, gọi provider, sửa source/catalog/DB, đổi timeout, restart/reload hoặc chứng nhận daemon đang chạy source hiện tại.
- Chưa chạy regression tests riêng; chỉ có source review cho cả hai mode. Guard tài liệu `tests/test_design_spec.py` được chạy riêng theo P7 và kết quả ghi bên dưới sau khi hoàn tất.

## 9. Kiểm chứng, phạm vi thay đổi & nguồn bằng chứng

- Nguồn: `nhctl logs trace --full`, `nhctl logs diagnostics`, SQLite read-only `request_logs`, `request_attempts`, `diagnostic_events`, `routing_versions`; không giải mã secret.
- Source line references ở §4 là source checkout đang có; app package source khai báo version `0.7.13`, nhưng không có runtime receipt chứng minh đó là code đang chạy khi request xảy ra.
- Dual-mode review đối chiếu source và test hiện hành; không chạy hai probe live, không khẳng định translator trace là socket receipt.
- Chỉ tạo hồ sơ này và cập nhật index; không sửa mã nguồn. P7: `C:\\Python314\\python.exe -m pytest -v tests/test_design_spec.py` → **15 passed in 2.75s** (`2026-12-09`); bao gồm guard `test_request_investigation_system_and_cases_synced`.