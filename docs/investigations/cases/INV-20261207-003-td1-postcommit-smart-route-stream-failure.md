# INV-20261207-003 — td-1 lỗi smart-route sau khi bắt đầu truyền tool call

## 1. Định danh & phạm vi

- Ngày điều tra: `2026-12-07`; yêu cầu: điều tra `req-3675bda308bb4100875b90f31bb4507b`.
- Bản ghi: `RL 28442`; session `4e369311-ad14-4d9b-9109-b6fe85fe43f7`; turn `turn_5_db19d55d`; client `cli-zcode`; template `tpl-code-auditor`; routing version `50`.
- Tuyến thực tế: client `openai_responses` → upstream `openai`, provider `prov-api-trungdungth-top`, leg `td-1`, model `deepseek-v4.1-flash`; `tap_mode=False`.
- Attempt upstream `ATT 34117`: bắt đầu `2026-12-07T21:31:54.702+07:00`; request log chốt `21:32:22.845+07:00`. Tổng latency `28158.0947 ms`; latency attempt `28069.4071 ms`.
- Phạm vi: đọc CLI/log/SQLite `mode=ro`, tra source và probe tổng hợp offline; chỉ thêm hồ sơ và chỉ mục. Không gọi upstream, giải mã secret, sửa DB/catalog/runtime/source hoặc restart/reload daemon.
- Source đối chiếu: HEAD `7cf85bb2c2b8c042541e8fa0ea275b31f14ea204`, kèm working tree đang có thay đổi `time_lock`/version/UI từ trước phiên. Graphify cùng HEAD; file dirty được đọc trực tiếp khi liên quan. Đây là bằng chứng source tại thời điểm điều tra, không chứng nhận revision code đang nằm trong RAM của daemon.

## 2. Bằng chứng request & timeline

### 2.1. Lỗi thật từ upstream

`request_logs.status_code=502`, `error_class=stream_error`; `ATT 34117` có `error_code=upstream_error`, `script_action=stop`, không recovered. Terminal upstream có:

```json
{
  "type": "smart_route_stream_commit_failure",
  "code": "upstream_error",
  "message": "线路暂时不可用，请稍后重试。 (request id: 202612071431554955462578268d9d6yxtpSEAO)"
}
```

Thông điệp: tuyến tạm thời không khả dụng, hãy thử lại sau. ID để tra phía nhà cung cấp là `202612071431554955462578268d9d6yxtpSEAO`, lấy từ message; trường `provider_request_id` trong DB rỗng. Không suy rằng giá trị field `request_id` riêng của body giống ID nhúng vì log shape chỉ giữ kiểu/độ dài. Body lỗi được ghi dài `290 B`; có các field `code/message/param/reason/request_id/solution/type`, nhưng không có giá trị `reason/solution` để xác định tầng nội bộ nào của provider hỏng.

Đây là terminal SSE lỗi do upstream phát, không có bằng chứng TCP read exception, DNS lỗi, client disconnect hoặc request schema invalid. Tên `smart_route_stream_commit_failure` là phân loại của provider; chưa đủ để chốt backend/model/pool cụ thể bị lỗi.

### 2.2. Nội dung đã vượt shield trước lỗi

| Mốc | Bằng chứng |
|---|---|
| `21:31:54.699+07` | Diagnostic `76035` — `NH_TURN_LIMIT_BLOCKED` cho XING-2, lý do provider đã hết lượt phiên upstream |
| Sau gate | Diagnostic `76036` — CLI-1 tạm dừng, bỏ qua ở DEBUG |
| `21:32:21.094+07` | Diagnostic `76037` — `NH_STREAM_PRECOMMIT_COMMITTED`, `non_holdable`, `tap_mode=false`; giữ `1` chunk / `496 B`, xả `2` chunks / `768 B` khi gặp `response.output_item.added` |
| `21:32:22.834+07` | Diagnostic `76038` — INFO `chat_tools_with_reasoning_unsupported`, stage `stream` |
| `21:32:22.845+07` | Diagnostic `76039` — `NH_WIRE_TRACE`, error stage `upstream_mid_stream` |

Timeline upstream: `role+text_delta ×1` → `tool_call_delta ×18` → `error ×1`, tổng `20` events. Không có finish, usage hoặc `[DONE]`.

Timeline tại translator đầu ra Responses: `response.created ×1`, `response.in_progress ×1`, `response.output_item.added ×1`, `response.function_call_arguments.delta ×17`, `error ×1`, tổng `21` events; không `response.completed`. Shield mở khoảng `1.75 s` trước khi chốt lỗi. Giới hạn shield `16 chunks / 4096 B` chưa bị chạm: nội dung tool call làm nó mở theo thiết kế.

Cả hai observer có `terminal_seen=true`, `has_usage=false`, `anomalies=[]`, `ok=true`. `ok` ở đây phản ánh cấu trúc/sequence hợp lệ, không phản ánh inference thành công. Không có `non_monotonic_sequence_number` như các ca XING-2 trước. `client_res` là output tại translator, không phải capture socket hay xác nhận SDK ZCode đã nhận chính xác terminal chuẩn hóa.

### 2.3. Usage & cảnh báo capability

- Request lỗi không có usage, input/output/cached tokens đều được ghi `0`: tỷ lệ cache của request này là **N/A**, không phải `0%`. Không có bằng chứng về phí thực tế phía provider.
- `warning_count=1`, `drift_count=0`; cảnh báo WARNING thuộc gate XING-2. `chat_tools_with_reasoning_unsupported` là INFO, cũng xuất hiện trên các request `td-1` thành công trước/sau.
- Producer của INFO nằm ở [openai_chat.py](D:/Code/protocol-bridge/src/protocol_bridge/openai_chat.py#L183): khi target không cho reasoning cùng tools, normalizer có thể đặt `reasoning_effort="none"` nếu target cho phép `none`. Việc wire shape vẫn có key `reasoning_effort` không chứng minh giá trị non-none được gửi.
- [bridge_diagnostics](../../../app/atoms/L3_protocol_bridge/bridge_diagnostics/atom.py#L175) gắn nhãn stage theo attempt stream; [stream_live_sse](../../../app/atoms/L3_protocol_bridge/stream_live_sse/atom.py#L213) phát tập warning đã gom ở cuối stream. Nhãn stage `stream` không chứng minh parser stream vừa thay đổi request đã gửi. Chưa có bằng chứng INFO này gây terminal lỗi.

## 3. Vì sao chuyển từ XING-2 sang td-1, rồi dừng

Snapshot routing `50` chứa chuỗi `XING-2 → CLI-1 → time_lock → td-1 → FAN-3`. Hook block `09:00–11:00` và `13:00–17:00`, UTC+7; request này ngoài giờ block. Gate trace thực tế bỏ qua XING-2 do giới hạn phiên và CLI-1 do tạm dừng, sau đó gọi td-1.

Nguyên nhân XING-2 bị khóa đã có từ `RL 28440` (`req-a8514863580d4cc285ae37fc39c04cec`):

1. `ATT 34111`: XING-2 HTTP `500`, `INTERNAL_ERROR`, `Failed to validate API key`, action `retry`.
2. `ATT 34112`: XING-2 HTTP `400`, `session_turn_limit_exceeded`, message nêu rõ phiên đã đạt **100 model turns**; phân loại `turn_limit`, action `next_leg`.
3. Diagnostic `76004` lúc `21:28:10.905+07` ghi `NH_TURN_LIMIT_REACTIVE`, scope `provider`, `limit_scope=session`, provider `prov-xingchi-api`.
4. td-1 thành công ở `ATT 34113`; request tiếp `RL 28441` và request đang điều tra đều gặp gate XING-2 đã ghi nhớ.

[turn_limit_policy](../../../app/atoms/L2_domain/turn_limit_policy/atom.py#L108) ưu tiên cờ exhausted trước numerical limit; [turn_session_tracker](../../../app/atoms/L1_persistence/turn_session_tracker/atom.py#L226) ghi exhausted theo session. Không phải router tự xoay key vì một lỗi stream.

Snapshot `50` của td-1 có `stream_error: [{"action":"stop"}]`; `5xx` mới có `retry(1) → next_leg`. Với live SSE đã phát tool arguments, router không được retry/failover để nối hai lần sinh vào cùng response. Vì vậy không có attempt FAN-3 trong request này. [wire_trace_recorder](../../../app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py#L81) gắn `upstream_mid_stream`, không quy lỗi td-1 cho gate turn-limit của attempt trước.

Catalog đọc trong phiên cho provider XING-2 là `max_requests_per_turn=105`, `allow_requests_per_turn=104`, `turn_limit_scope=session`, trong khi upstream báo 100. Snapshot routing không giữ provider catalog lịch sử: không kết luận đây chắc chắn là cấu hình đúng tại giây xảy ra lỗi. Đây là chênh lệch hiện tại cần rà soát nếu trần 100 là hợp đồng thực tế.

## 4. Chuỗi lân cận, cache & giới hạn mẫu

Đã truy vấn tối đa `10` trước và `10` sau trong cùng session; tại lần chốt đối chiếu có `10` trước và `2` sau. Riêng cùng session **và td-1** chỉ có `2` trước + `2` sau; không đủ ±5..10 để khẳng định thống kê. Không lấy request khác session thế vào mẫu. Trước khi hai request sau được ghi, lần query đầu chưa có mẫu sau; bảng dưới cập nhật bằng chứng mới.

| RL | Giờ UTC+7, chốt log | Leg | Status | Cached / input | Cache | Latency ms |
|---|---|---|---:|---:|---:|---:|
| 28432 | 21:03:15.777 | XING-2 | 200 | 6922 / 12211 | 56.6866% | 27551.2101 |
| 28433 | 21:04:23.068 | XING-2 | 200 | 111985 / 186800 | 59.9491% | 65981.7293 |
| 28434 | 21:04:54.635 | XING-2 | 200 | 0 / 195453 | 0% | 30896.0527 |
| 28435 | 21:05:20.862 | XING-2 | 200 | 2150 / 196643 | 1.0934% | 25581.8294 |
| 28436 | 21:06:03.305 | XING-2 | 200 | 0 / 196997 | 0% | 40936.6503 |
| 28437 | 21:06:45.009 | XING-2 | 200 | 97162 / 162002 | 59.9758% | 34941.3665 |
| 28438 | 21:07:46.661 | XING-2 | 200 | 97316 / 163574 | 59.4936% | 31591.4294 |
| 28439 | 21:09:45.259 | XING-2 | 502 | Không có usage | N/A | 117990.5826 |
| 28440 | 21:29:22.861 | td-1 | 200 | 15000 / 253882 | 5.9083% | 104951.6098 |
| 28441 | 21:31:51.829 | td-1 | 200 | 15000 / 260783 | 5.7519% | 145588.1040 |
| **28442** | **21:32:22.845** | **td-1** | **502** | **Không có usage** | **N/A** | **28158.0947** |
| 28451 | 21:35:35.817 | td-1 | 200 | 0 / 248310 | 0% | 129388.7338 |
| 28458 | 21:36:39.283 | td-1 | 200 | 15000 / 263687 | 5.6886% | 58235.7605 |

- Tất cả mẫu có prefix `a6a4ac76f0fc74cace4c8728b30305c4`. XING-2 dùng fingerprint `e2137ebb583010fa`; các mẫu td-1 cùng fingerprint `d060ccfb92730aa8`, bao gồm hai success sau lỗi. `provider_request_id` của các mẫu td-1 rỗng.
- Cache biến thiên từ trước lỗi trên XING-2 và thấp ngay hai success đầu td-1. Không có usage target để đo cache; chưa chứng minh lỗi này làm cache giảm, đổi key hoặc provider đổi pool. Prefix hash giống nhau không chứng minh toàn payload giống nhau.
- Hai success sau có INFO reasoning giống target. `RL 28451` upstream `255` events/client `264`, usage và `response.completed`, anomalies rỗng; `RL 28458` upstream `386`/client `394`, usage và completion, anomalies rỗng. Cả hai shield replay `non_holdable` ở reasoning. Lỗi td-1 không liên tục trong mẫu hiện có.
- `RL 28440`: upstream `405` events/client `413`; `RL 28441`: `943`/`960`, đủ finish/usage/DONE và client completion. `RL 28439` là terminal `response.failed` của XING-2 sau 25 events, không sequence anomaly; không gộp nó thành lỗi td-1.
- Tại lần đếm cuối, session có XING-2 `105` request (`100` success), td-1 `5` (`4` success); các số là snapshot quan sát, không dự báo request sẽ đến sau.

## 5. Đối chiếu source và hai chế độ stream — IR-03

Child `stream-review` thực hiện probe Python stdin `-B`, không tạo file/DB/network; import package thực từ `D:\Code\protocol-bridge\src\protocol_bridge\__init__.py`. Dữ liệu **tổng hợp**, không phải raw SSE của incident: role + 18 tool deltas + terminal cùng type/code/message nêu trên; payload công cụ giả, kích thước không dùng thay log live.

| Kiểm chứng | Replay, Responses client ← Chat | Tap, Chat client ← Chat |
|---|---|---|
| Translator thực tế | `_tap_passthrough=False` | `_tap_passthrough=True` |
| Alias map từ translate_request | `{}` | `{}` |
| Upstream timeline | 20 events đúng nhóm incident | 20 events đúng nhóm incident |
| Shield | `non_holdable`, held 1 chunk/406 B, released 2/855 B | `non_holdable`, held 1/182 B, released 2/464 B |
| Terminal shared classifier | `(502, "server_error")` | `(502, "server_error")` |
| Live downstream thu từ generator router | 1 terminal chuẩn hóa, không completion/DONE | 1 terminal chuẩn hóa, không completion/DONE |
| Kết thúc | `complete=False`, sidecar size `0`, đóng upstream `1` lần | Giống replay |
| Wire observer | `ok=True`, `anomalies=[]`, warnings `[]` | Giống replay |
| Buffered consume tổng hợp | `502`, `chunks=0`, usage `None`, client bytes `0` | Giống replay |
| Buffered failure policy | `force_stop=False`; `retry(times=1, delay=0) → next_leg`, `auto_lock_keys=False` | Giống replay |

Các kết quả buffered xác nhận failed attempt không rò nội dung và đủ điều kiện same-pair retry; probe không thực hiện dispatch thứ hai và không chứng minh upstream thực tế sẽ thành công ở lần retry. Không dùng alias rỗng để suy mode: probe đã kiểm tra `_tap_passthrough` thực tế của từng cặp.

Source chính đã đối chiếu:

- [shield phân loại](../../../app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py#L83): function-call item / Chat tool delta là `non_holdable`; [release](../../../app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py#L210) ghi commit rồi xả.
- [live generator](../../../app/atoms/L3_protocol_bridge/stream_live_sse/atom.py#L89) giữ/thay terminal và phát một lỗi chuẩn hóa tại `123–136`; [post-byte outcome](../../../app/atoms/L3_protocol_bridge/stream_post_byte_outcome/atom.py#L55) áp script `stream_error`.
- [shared classifier](../../../app/atoms/L3_protocol_bridge/stream_terminal_error/atom.py#L15) đã nhận `upstream_error`; [formatter](../../../app/atoms/L3_protocol_bridge/stream_terminal_error/atom.py#L59) giữ original code ở `upstream_code`. Replay tổng hợp phát `event: error` với `code=server_error`, `upstream_code=upstream_error`, message mở đầu `502 upstream stream failed:`; tap Chat phát object `error` tương ứng.
- [buffered consumer](../../../app/atoms/L3_protocol_bridge/stream_buffered_recovery/atom.py#L62), [failure policy](../../../app/atoms/L3_protocol_bridge/stream_recovery_budget/atom.py#L67), [policy selection](../../../app/atoms/L3_protocol_bridge/stream_recovery_budget/atom.py#L120), [bounded send](../../../app/atoms/L3_protocol_bridge/stream_recovery_budget/atom.py#L154).
- [translator creation](D:/Code/protocol-bridge/src/protocol_bridge/__init__.py#L395) dùng `tap_mode = (src_proto == dst_proto) and not unalias_tools`; [tap feed](D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py#L430) vẫn parse/observe trước passthrough, [finalize](D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py#L457) không commit sidecar khi lỗi.
- [wire observer](D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py#L562) không đòi success lifecycle/healing khi `is_error=True`; [sequence check](D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py#L380) độc lập. Chat frames không có Responses `sequence_number` để regression.

Probe capability riêng xác nhận default `supports_chat_tools_with_reasoning=false`: wire có `reasoning_effort="none"`, request warnings chứa INFO trên, stream initial warnings rỗng. Khi bật support trong dữ liệu tổng hợp: wire effort `high`, warnings rỗng. Đây là kiểm chứng normalizer offline, không thay catalog/provider thực.

Hợp đồng tại [STREAM-RECOVERY](../../backend/STREAM-RECOVERY.md): live đã phát nội dung chỉ chuẩn hóa lỗi rồi dừng, không tự phát completion, không retry mạng. Buffered opt-in giữ nội dung đến khi thành công, classifier ưu tiên auth/quota/policy/invalid trước transient, giữ nguyên payload và `(leg_id, cred_id)` cho same-pair retry; failed chunks/sidecar bị loại bỏ. Không chỉnh shield để trì hoãn từng tool call, không bỏ warning/event.

## 6. Phán quyết & hướng xử lý cụ thể

**Phán quyết chính: `UPSTREAM_PROXY_RELAY_DRIFT` — terminal failure do provider td-1 phát sau khi bắt đầu trả tool call.** Tên subtype là `smart_route_stream_commit_failure`; chưa đủ thông tin phân biệt relay pool, backend hoặc model. **Phán quyết tuyến: `EXPECTED_ROUTING_BEHAVIOR`** — XING-2 đã hết 100 lượt upstream, CLI-1 paused; live post-commit dừng đúng hợp đồng. Không tìm thấy bằng chứng cần vá router/bridge để sửa trực tiếp ca này.

### Khuyến nghị làm ngay

1. **Thử lại lượt bị lỗi trên cùng td-1/key** qua client, chỉ sau khi client đã kết thúc response lỗi; xem lại tool call nào thực sự đã chạy trước khi gửi lại. Hai success cùng session/key sau target hỗ trợ đây là sự cố tạm thời. Không cần đổi source/catalog. Giữ cache identity; áp dụng cho cả tap/replay, không nối vào response SSE đang mở.
2. **Gửi lỗi cho nhà cung cấp** kèm timestamp, model và body request ID nêu ở §2, nhờ tra lỗi smart-route nội bộ. Đây là đề xuất thao tác vận hành; phiên này không gửi liên hệ ra ngoài.
3. **Rà trần phiên XING-2** trong catalog `prov-xingchi-api`: nếu xác nhận hợp đồng provider là 100 lượt, đề nghị `max_requests_per_turn=100`, `allow_requests_per_turn=99`, `turn_limit_scope=session` thay cấu hình hiện đọc `105/104`. Cập nhật qua CLI catalog sau kiểm tra chính sách, không sửa SQLite trực tiếp. Đây là thay đổi tránh thêm lần từ chối ở sát trần, không chữa terminal td-1. Failover sớm một lượt có thể đổi cache/issuer; đánh đổi phải được chấp nhận. Gate áp dụng trước dispatch nên cùng tác động ở hai mode.

**Phương án khuyến nghị trước mắt:** giữ live và key hiện tại, thử lại cùng cặp sau terminal; tra provider nếu tái diễn. Không xoay/cooldown key chỉ vì một lỗi này.

### Tùy chọn tối ưu

Nếu cần router che lỗi giữa luồng, dùng policy **buffered opt-in hẹp** tại `Settings.stream_recovery_policies_json` / `NH_STREAM_RECOVERY_POLICIES`, khớp cả `client_ids=["cli-zcode"]` và `leg_ids=["td-1"]`; xem hợp đồng cấu hình tại [STREAM-RECOVERY](../../backend/STREAM-RECOVERY.md). Cần nghiệm thu client trước khi triển khai.

- Giữ payload và retry cùng pair trước fallback, không sửa protocol-bridge hay payload để phá prompt cache.
- Mặc định deadline `120 s` không phù hợp ngay với các success lân cận `129.4 s` và `145.6 s`; phải đo thời gian/memory rồi chọn budget đủ cả lần lỗi và lần retry, đồng thời phù hợp timeout client.
- `max_retries=1` cho tối đa hai dispatch; nếu lần đầu + same-pair retry đã dùng hết budget thì không còn lượt fallback FAN-3. Không hứa retry rồi fallback không giới hạn.
- Giữ trần byte; upstream bytes và translated bytes đều được tính. Đổi sang đợi full response trước headers/content có thể ảnh hưởng UX, timeout và độ trễ tool. Cần kiểm cả tap/replay, disconnect, sidecar, đúng một completion, không lặp side effect và receipt SDK ZCode. Phiên này chưa bật policy.

### Giữ nguyên theo thiết kế

Giữ `stream_error:stop` của live sau nội dung; giữ shield caps, sequence observer, telemetry, denial precedence và sticky credential. Không đổi `supports_chat_tools_with_reasoning` chỉ từ INFO; trước hết xác minh capability thật của provider nếu muốn tối ưu reasoning. Các lựa chọn này tránh trộn tool output/issuer và giữ Cache-Safe Priority #1 ở cả hai mode.

## 7. Nhận định SAI → Sự thật ĐÚNG

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| `NH_WIRE_TRACE ok=true` nghĩa request thành công | Sequence/schema hợp lệ vẫn có terminal `error`; outcome là `502 stream_error` |
| Target lỗi vì XING-2 hết lượt | Turn-limit chỉ quyết định chọn leg; terminal thật phát từ td-1 sau tool deltas |
| Router bỏ qua retry(1) của lỗi 5xx một cách sai | Live đã commit có hợp đồng riêng; snapshot td-1 `stream_error:stop`; không thể nối một generation mới |
| Tăng trần shield sẽ cứu lỗi | `non_holdable` do nội dung tool call, không phải byte/frame cap |
| `0 cached_tokens` target nghĩa cache hit 0% | Không usage nên N/A |
| Cùng prefix nghĩa toàn request/cache pool giống nhau | Prefix chỉ là dấu vân tay phần tiền tố; không chứng minh payload hay pool |
| INFO reasoning + key `reasoning_effort` chứng minh reasoning non-none gây lỗi | Normalizer có thể gửi `none`; INFO cũng có trên success; stage là nhãn phát diagnostics |
| Tên smart-route chứng minh chính xác lỗi backend/model | Chỉ biết upstream tự báo tuyến không khả dụng; chưa có reason/solution/raw provider trace |
| Hai mode đã chạy probe tức ZCode thực tế retry được | Probe offline chỉ xác nhận generator/classifier; chưa có downstream capture/SDK receipt |

## 8. Kiểm chứng & nguồn bằng chứng

- CLI trace và diagnostics cho request target; SQLite URI `file:<get_settings().db_path>?mode=ro`, `uri=True`, chỉ SELECT/PRAGMA đọc.
- Các bảng: `request_logs`, `request_attempts`, `diagnostic_events`, `routing_versions`; catalog chỉ chọn field metadata/policy cần thiết, không credential secrets.
- Diagnostics chính `76035..76039`; turn-limit reactive `76004`; success sau `76098..76100`, `76135..76137`.
- Log JSONL target chỉ lặp gate warning và INFO reasoning; không có raw SSE để byte-replay. Không coi hai file log là hai failure độc lập.
- Probe child tại §5 dùng package/translator/router thật với dữ liệu tổng hợp; source/offline, không live rollout. Request normalization và cảnh báo capability được đối chiếu với producer, không suy từ wire keys.
- Guard tài liệu sau khi lưu hồ sơ/chỉ mục: `C:\Python314\python.exe -m pytest -v tests/test_design_spec.py` → **15 passed in 1.31s**, gồm version single-source-of-truth và investigation system/cases synced. Kiểm bổ sung: đủ 9 mục theo thứ tự, toàn bộ local links của hồ sơ tồn tại, `git diff --check -- docs/investigations/INDEX.md` sạch. Guard này không chứng nhận nội dung forensic hoặc receipt client.
- Liên quan: [INV-20261207-002](INV-20261207-002-xing2-postcommit-sequence-regression-cache-variance.md), [INV-20261207-001](INV-20261207-001-xing2-oversized-prelude-stream-read-error.md), [INV-20261129-002](INV-20261129-002-xing5-turn-limit-failover-to-cli1-404-misclassified.md). Không áp sequence drift của các ca cũ lên error frame td-1 hiện tại.

## 9. Điều kiện dừng; Chưa làm / Chưa verify

**Điều kiện dừng:** dừng trước mọi thao tác sửa DB/catalog/runtime, giải mã key, restart/reload daemon hoặc gửi request upstream có phí; các thao tác đó không cần để kết luận ca này. Không bỏ sequence/warning/terminal, không nới auth/quota/policy, không đổi key sau một lỗi, không mở rộng kết luận vượt raw metadata/probe.

**Chưa làm / Chưa verify:** chưa có raw body đầy đủ hoặc provider trace để xác định nguyên nhân smart-route sâu hơn; chưa đủ ±5..10 cùng session/td-1 tại thời điểm chốt mẫu; chưa có downstream socket capture/receipt ZCode hay bằng chứng HTTP status thực nhận sau khi headers đã commit. `502` là outcome log/terminal chuẩn hóa, không khẳng định socket đã đổi HTTP 200 thành 502. Chưa kiểm chứng tính năng client tự retry, chưa kích hoạt buffered policy hay đổi trần XING-2, chưa sửa source hoặc bump version, chưa chạy full suite backend/UI. Chưa chứng minh root cause của biến thiên cache; không đổi key/payload/cache identity trong phiên.
