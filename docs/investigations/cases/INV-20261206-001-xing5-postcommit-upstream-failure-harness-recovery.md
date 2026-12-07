# INV-20261206-001 — XING-5 lỗi upstream sau commit; trách nhiệm phục hồi và hợp đồng lỗi của nh-router

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261206-001` |
| **Ngày xảy ra / điều tra** | Kết thúc lỗi `2026-12-06T10:29:33.436Z` (`17:29:33.436 +07:00`); điều tra `2026-12-06` |
| **Request chính** | `req-3b5a20681a2940be9b77ad79573cec1e` · `RL 24334` · `ATT 29707` · diagnostic `62436..62438` |
| **Chuỗi liên quan** | Cùng session/leg: `RL 24329..24346`, cutoff cố định `id <= 24346`, 14 request (5 trước, lỗi chính, 8 sau) |
| **Session / Turn** | `session-7bde3dd8-8687-486a-8601-e62d7dcb4d0b` / `turn_4_673093c6` |
| **Client / Template / Leg / Provider** | `cli-dsh` / `tpl-dsh` / `XING-5` / `prov-xingchi-api` / `gpt-6.1-sol` |
| **Giao thức / Routing** | `openai_responses → openai_responses`, `tap_mode=False`, routing version `47` |
| **Mã lỗi / Cảnh báo** | Log final `502 stream_error`, `upstream_error`, `Upstream request failed`; `NH_WIRE_ANOMALY`, sequence lùi |
| **Phiên bản đối chiếu** | Router source `0.7.6`, HEAD `e0b94c595062c1d78e36aa95530fd1fb7db3da11`; telemetry commit thực sự có trong DB live. Không suy ra chính xác version process chỉ từ source. DSH cài đặt `0.2.2-rc.5` |
| **Phán quyết** | `UPSTREAM_PROXY_RELAY_DRIFT` (`KEEP_WARNING`) + lỗi upstream thực sự sau commit; chưa biết nguyên nhân nội bộ relay. Router dừng stream đúng ranh giới an toàn |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Upstream đã phát reasoning và văn bản thật rồi kết thúc bằng `response.failed / upstream_error`. Đây không phải chỉ là cảnh báo sequence, không phải lỗi do HTTP schema, và không có bằng chứng client chủ động ngắt. Sequence của frame lỗi lùi `0 <= 129` là bất thường đồng thời, chưa chứng minh là nguyên nhân gây thất bại.

Telemetry `NH_STREAM_PRECOMMIT_COMMITTED` chốt shield mở vì `non_holdable` lúc `10:29:27.097Z`, không phải giới hạn `4096 B / 16 chunks`. Sau khi byte nội dung đã tới Harness, router không thể âm thầm retry/failover rồi nối một câu trả lời mới vào cùng stream. Phạm vi giải pháp là **nh-router**, không sửa Harness. Với live streaming, cần kiểm chứng và chuẩn hóa lỗi downstream để client hiện có nhận đúng lỗi upstream retryable. Nếu yêu cầu router tự che failure và retry trong cùng request, phải dùng chế độ giữ toàn bộ nội dung response đến khi upstream thành công, có giới hạn tài nguyên và retry cùng key. Tại baseline điều tra, hai hướng chưa triển khai. Source 0.7.7 đã bổ sung cả hai hướng, nghiệm thu offline và giới hạn ghi ở §9.2 cùng [STREAM-RECOVERY](../../backend/STREAM-RECOVERY.md); chưa đưa vào process phục vụ. Không bảo đảm che lỗi tùy ý sau khi nội dung đã tới client.

Cache lượt gần nhất trước lỗi `66.71%`, lượt đầu sau lỗi `67.67%`, cùng prefix/key/leg. Không có usage trên lượt lỗi nên cache là **N/A**, không phải `0%`. Request sau khác turn và cách lượt lỗi `578.735s` theo thời điểm kết thúc; không gọi đó là tự retry thành công.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Chỉ đọc DB live, không giải mã secret:

```powershell
C:\Python314\python.exe -m app.cli --json logs trace req-3b5a20681a2940be9b77ad79573cec1e
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id req-3b5a20681a2940be9b77ad79573cec1e
```

```python
import sqlite3
from app.config import get_settings
with sqlite3.connect(f"file:{get_settings().db_path}?mode=ro", uri=True) as conn:
    rows = conn.execute("""
        SELECT id, request_id, timestamp, status_code, input_tokens, cached_tokens,
               latency_ms, prefix_hash, key_fingerprint, provider_request_id
        FROM request_logs WHERE session_id = ? AND leg_id = ? AND id <= 24346
        ORDER BY id
    """, ("session-7bde3dd8-8687-486a-8601-e62d7dcb4d0b", "XING-5")).fetchall()
    print(rows)
```

Đã tra ngược [INDEX](../INDEX.md), [SPEC](../../../SPEC.md), [tiền lệ XING-2](INV-20261203-001-xing2-midstream-failed-sequence-regression.md). Tìm literal request trong JSONL không có hit; điều đó không chứng minh sự kiện chưa từng được ghi ở sink khác/rotation khác.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1. Mốc sự kiện và wire

| Thời điểm UTC | Sự kiện / Bằng chứng |
|---|---|
| `10:29:18.496Z` | Diagnostic `62436`: `CLI-1` bị bỏ qua vì `Leg/Provider đang tạm dừng`; một upstream attempt thực trên `XING-5` |
| `10:29:27.097Z` | Diagnostic `62437`: shield commit `non_holdable`, `tap_mode=false`, held `1` chunk / `500 B`, released `2` chunks / `1306 B` |
| Trước commit | Held event types: `response.created`, `response.in_progress` |
| Trigger commit | `response.output_item.added`, `response.reasoning_summary_part.added`, `response.reasoning_summary_text.delta` |
| `10:29:33.436Z` | Diagnostic `62438`: upstream terminal `response.failed`, không có usage. Tổng latency `14939.4 ms`, attempt `14878.31 ms` |

Các chỉ số frames trong telemetry shield là số chunk chuyển cho shield, không phải số event SSE vật lý. Từ attempt start đến commit khoảng `8.600s`; commit trước kết thúc lỗi khoảng `6.34s`.

Upstream có `131` frames: created → in_progress → reasoning item/summary → reasoning done/item done → message item/content part → **120 output_text.delta** → **response.failed**. `terminal_seen=true`, `has_usage=false`, warning `non_monotonic_sequence_number`, detail `Responses sequence_number regressed (0 <= 129)`, `healed_frames=0`.

Client replay cũng `131` frames, terminal là **event:error**, không phải `response.failed`. Client wire không có anomaly (`ok=true`) chỉ xác nhận cấu trúc stream đã tái phát; không biến failure thành success. Cả inbound và upstream request schema hợp lệ, cùng `29` input items (`9 message`, `10 function_call`, `10 function_call_output`), `133` tools. Chỉ lưu shape, không lưu prompt/delta thật trong hồ sơ.

### 3.2. Cache, latency và identity

Tất cả 14 hàng dùng `XING-5`, fingerprint `002c1c5aeb701543`, prefix `a45e94c7ef2458392602b1dacafbd3f2`; key masked `sk-••••••••f104`. Prefix hash là fingerprint của router, không đủ chứng minh toàn bộ payload gửi upstream giống byte-for-byte.

| RL | HTTP | Input | Cached | Cache % | Latency ms |
|---|---:|---:|---:|---:|---:|
| 24329 | 200 | 39490 | 0 | 0.00 | 7321.5 |
| 24330 | 200 | 48307 | 26722 | 55.32 | 4734.7 |
| 24331 | 200 | 49171 | 32815 | 66.74 | 4588.3 |
| 24332 | 200 | 52902 | 33337 | 63.02 | 4972.3 |
| 24333 | 200 | 53754 | 35861 | 66.71 | 6851.5 |
| **24334** | **502** | **0 ghi log** | **0 ghi log** | **N/A — thiếu usage** | **14939.4** |
| 24335 | 200 | 66884 | 45261 | 67.67 | 5127.0 |
| 24336 | 200 | 67077 | 45435 | 67.74 | 9305.5 |
| 24337 | 200 | 80835 | 45522 | 56.31 | 12548.3 |
| 24340 | 200 | 98174 | 55184 | 56.21 | 11687.5 |
| 24342 | 200 | 98426 | 66847 | 67.92 | 7857.8 |
| 24343 | 200 | 112270 | 66934 | 59.62 | 15313.5 |
| 24345 | 200 | 110953 | 66934 | 60.33 | 16896.6 |
| 24346 | 200 | 111877 | 75986 | 67.92 | 11438.2 |

Weighted cache trên 13 request có usage: `596838 / 990120 = 60.279%`. Không có dấu hiệu đổi identity tại lỗi; không khẳng định cache luôn ổn định hoặc phải đạt 78–99% trên mọi lượt.

### 3.3. Provider request IDs để đối chiếu upstream

Mỗi giá trị dưới đây là đúng chuỗi metadata do log lưu; không suy ra ý nghĩa hai ID từ dấu phẩy.

| RL | provider_request_id |
|---|---|
| 24329 | `4d497e77feda79147e4662e51edde072, ddeeda06-0125-4b03-a4e0-f0066a549fff` |
| 24330 | `d233b9b1b307f75a584773c987961939, b8339eb1-db77-449e-a288-5d911cc97ff4` |
| 24331 | `dad6360070d9b79fe957bcd727e3e557, b72ff642-5e97-4337-8095-9b42480d9cd8` |
| 24332 | `85377cb9bc31d6596bb6ee2dc766feb5, a1ccd8dd-98a3-4df7-8284-fdc1f99ef76b` |
| 24333 | `2e512617f28175c6421c0363fcc82661, 8bb3dfd2-322b-4ecc-b39c-7a94302092f9` |
| 24334 | `0cf03c657627991213660fdcae718caf, 6a7fb49a-18af-4040-989f-8761e3461be7` |
| 24335 | `a95a8f2bffb0136a752e655b0de5d039, 338e7e11-0e83-48f1-8fd3-66b71cf797ac` |
| 24336 | `a24caff5e13338fcf155125a757dede8, be06f129-1250-417c-9cec-59a1c01e20df` |
| 24337 | `f3c64176db2fc68d78f0d7eb11406341, 3e1e252f-d08e-419b-b76b-5a0444e85ba3` |
| 24340 | `be00d73601377ff0ef724f44e1d0fb32, e31dc591-5e95-4922-9acb-c07b84deae48` |
| 24342 | `7b095e40573dd540f068eb733bd7de22, e143e72d-29ae-459d-bb4a-e765542baf79` |
| 24343 | `f02be72ade143c7b64187ef8bcc20bd2, 83057193-b05e-4989-8f43-bac8bb3fb234` |
| 24345 | `0a5c69ccf88e0fcb6cc9b5aa04661c25, 1e626015-813a-4543-9d89-6de50d9c5b2b` |
| 24346 | `97ee26acd2ecaf7426169ab0b3887a6f, 10cfcd98-14ef-40c2-b877-32274b823ba1` |

### 3.4. Tần suất và cấu hình

Ở snapshot điều tra ban đầu: chỉ request chính là lỗi trong cửa sổ `±900s` theo truy vấn errors toàn DB. Dữ liệu diagnostic giữ lại có `45` `NH_WIRE_ANOMALY` trên `XING-5` từ `2026-11-29T23:27:28.272Z` đến lỗi chính; chỉ mẫu chính trong nhóm này có `response.failed` ở timeline. Số warning không phải số stream thất bại.

Không có `NH_STREAM_BURST_COOLDOWN` trên `XING-5` trong dữ liệu giữ lại đã truy vấn. Khác ca XING-2 lỗi dài `189.5–199.5s`, ca này chỉ `14.9s`; chưa có cơ sở áp nguyên nhân timeout dài từ tiền lệ.

Routing snapshot `47`: dây `XING-5 → CLI-1 → FAN-5`; `XING-5` standard có `5xx=[retry(1),next_leg]`, `stream_error=[stop]`, không đặt output/turn gate gây lỗi trong mẫu chính. Catalog **hiện tại**: CLI-1 provider paused, FAN-5 `max_output/allow_output_up_to=256000`, XING-5 `512000`; không coi catalog hiện tại là toàn bộ catalog lịch sử. Chưa mô phỏng payload thật để chứng minh FAN-5 nhận được request fallback.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

- [stream_live_sse:100](../../../app/atoms/L3_protocol_bridge/stream_live_sse/atom.py#L100): terminal error trước byte đầu → discard shield và ném `StreamPreByteFailure`; sau byte đầu → gửi terminal error và đóng luồng, không mở attempt mới vào stream cũ.
- [shield:83](../../../app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py#L83): reasoning/text không rỗng là non-holdable; [shield:15](../../../app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py#L15) giữ ngưỡng `16 chunks / 4096 B`. Tăng ngưỡng không thay đổi trigger non_holdable của mẫu này.
- [post_byte:28](../../../app/atoms/L3_protocol_bridge/stream_post_byte_outcome/atom.py#L28): chạy bookkeeping/error script, burst guard `3 lỗi / 900s`; kết quả script sau commit không có nghĩa thực thi retry mạng trên stream cũ.
- [bridge parser:217](D:/Code/protocol-bridge/src/protocol_bridge/stream_responses.py#L217): `response.failed` đặt `terminal_error`; replay tái phát canonical error. [translator:430](D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py#L430): tap trả nguyên dòng sau parse/observe, replay qua emitter. [translator:477](D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py#L477): sidecar chỉ commit khi complete và không có terminal_error.
- [wire observer:380](D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py#L380): sequence lùi được cảnh báo, không chữa upstream.

Phần đối chiếu client dưới đây chỉ là bằng chứng tương thích cho đầu ra router, **không phải đề xuất sửa Harness**. Đã kiểm tra bản DSH cài `0.2.2-rc.5` qua manifest và Inspect `Config.listConfigs` cho `include:llm-retry` / `include:llm-pi-ai`. Source ở thư mục package trong `C:/Users/ngohu/AppData/Local/Programs/DeepSeek Harness/resources/app.asar/dsh/node_modules/@deepseek-ai/`:

- [retry executor](<C:/Users/ngohu/AppData/Local/Programs/DeepSeek Harness/resources/app.asar/dsh/node_modules/@deepseek-ai/dsh-llm-retry/src/index.ts#L190>): policy nằm ở từng provider, plugin retry không nhận `retryPolicy` riêng; `normal` kiểm `retryableCodes`, `maxRetries`; có durable `llm/retry` trước backoff và hủy được.
- [agent loop](<C:/Users/ngohu/AppData/Local/Programs/DeepSeek Harness/resources/app.asar/dsh/node_modules/@deepseek-ai/dsh-agent-loop/src/agent.ts#L548>): error finish được lưu `assistant/attempt`, gọi `agent/request-error`; nếu nhận `kind:retry` thì lặp request. Chỉ sau thành công mới lưu `assistant/message` và thực thi tool calls (dòng 572–599). Phục hồi tại đây bảo vệ công cụ khỏi thực thi từ attempt lỗi.
- [pi-ai error mapping](<C:/Users/ngohu/AppData/Local/Programs/DeepSeek Harness/resources/app.asar/dsh/node_modules/@deepseek-ai/dsh-llm-pi-ai/src/stream.ts#L49>): lỗi có `5xx` được phân loại `SERVER`; chuỗi đơn thuần `Upstream request failed` không khớp các rule trước và rơi về `PI_AI_ERROR`. Đây là dự đoán từ source cho đúng chuỗi, chưa phải failure code đã quan sát trong session gốc.
- Schema provider hiện tại: mặc định `normal`, tối đa `5` retry, codes `EMPTY_RESPONSE,RATE_LIMIT,SERVER,TIMEOUT,TRANSPORT`, backoff `500ms → max 10000ms`, jitter `0.1`; không gồm `PI_AI_ERROR`. Chưa xác minh giá trị effective riêng của provider đã phục vụ request lỗi. Không suy từ default schema thành active config.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI cần tránh | Sự thật ĐÚNG từ bằng chứng |
|---|---|
| Client wire `ok=true` nghĩa là không lỗi | Replay hợp lệ nhưng vẫn kết thúc bằng event:error; final log 502 |
| Lỗi sequence là nguyên nhân duy nhất | Upstream báo failure thật; sequence lùi đi cùng failure, chưa có quan hệ nhân quả |
| Shield quá nhỏ, tăng buffer sẽ cứu ca này | Live commit_reason=non_holdable do reasoning thật; không phải byte/frame cap |
| Input/cached=0 nghĩa mất toàn bộ cache | Không có usage; cache N/A, hai lượt gần kề 66.71% và 67.67% |
| Bật next_leg/retry cho stream_error sẽ nối tiếp an toàn | Khi đã phát nội dung, không thể thay nguồn trong stream. Muốn router che lỗi trong cùng request phải giữ nội dung trước khi phát |
| Request sau 200 chứng minh Harness tự retry | Turn đổi 4→6 và khoảng cách 578.735s; chưa có durable retry event để khẳng định |
| Chuyển giải pháp sang sửa Harness | Sai phạm vi yêu cầu. Nh-router phải kiểm chứng hợp đồng lỗi downstream hoặc thiết kế buffered recovery; client chỉ dùng để nghiệm thu tương thích |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Đính chính phạm vi:** Đề xuất ban đầu yêu cầu chỉnh retry/mapping ở Harness là sai phạm vi người dùng. Rút khuyến nghị đó. Upstream là nơi phát lỗi; nh-router chịu trách nhiệm về khả năng phục hồi trước khi phát nội dung và hợp đồng lỗi gửi xuống client. Không coi wire schema hợp lệ là đủ để kết luận router không cần cải thiện tương thích.

### 6.1. Thiết kế tại thời điểm baseline (lịch sử; trạng thái bản vá ở §9.2)

**Khuyến nghị ban đầu — hợp đồng lỗi tại nh-router, giữ live streaming:** Kiểm chứng terminal error mà router gửi qua SDK client hiện có. Hiện log biết 502 nhưng nhánh replay chuyển terminal thành `event:error` với thông điệp generic; nhánh tap chuyển `response.failed` gốc. Cần thiết kế chuẩn hóa terminal lỗi upstream đã xác nhận ở `stream_live_sse` và formatter `stream_log_flusher`, dựa trên `extract_sse_error_status`/phân loại lỗi, thành thông tin lỗi phù hợp giao thức với trạng thái tương đương 502 và loại server error. Giữ code nguyên nhân upstream trong metadata thích hợp và redaction; không biến 4xx/auth/quota/policy thành 5xx, không giả response.completed. Nếu SDK chỉ nhận message, thử message rõ `502 upstream stream failed` cùng field lỗi chuẩn; đây là phương án tương thích cần mock SDK xác nhận, không khẳng định chỉ thêm số 502 là chắc chắn hoạt động.

Áp dụng đúng một terminal error ở cả tap=False/True, giữ warning upstream/sequence nguyên bản cho chẩn đoán; nếu sửa frame ở nhánh tap thì phải mô tả đây là rewrite có chủ đích, không còn byte-exact đối với frame lỗi. Không đổi request payload, prefix, tools, encrypted_content hoặc sticky key. Hướng này tận dụng khả năng xử lý lỗi sẵn có của client, **không sửa code/config Harness**, nhưng không bảo đảm mọi client tự retry hoặc người dùng không thấy lần lỗi.

**Tùy chọn tối ưu — router tự che lỗi trong cùng request:** Nếu tiêu chí bắt buộc là client không nhận nội dung dở dang hoặc failure trung gian, bổ sung chế độ buffered recovery opt-in theo client/leg. Đọc toàn bộ response upstream trước khi phát bất kỳ nội dung mô hình/tool call nào; attempt lỗi bị loại khỏi buffer và không commit sidecar; retry cùng `(leg_id, cred_id)` một lần với cùng payload, sau đó mới xét next_leg hợp lệ. Chỉ phát SSE của attempt thành công. Không nối hai attempt. Code hiện có nền tảng `bridge_proxy_request(buffer_stream=True)` và `consume_upstream_stream`, nhưng đây **chưa phải chế độ phục hồi production đã hoàn thiện**.

Vùng cần thiết kế: `stream_and_response_bridge` (chọn buffered/live theo policy), `stream_sse_consumer` (giới hạn buffer, hủy/đóng stream, bỏ attempt lỗi), `upstream_stream_outcome` và error-script classifier (phân biệt upstream đã stream với client chưa nhận nội dung), cùng đường HTTP proxy và cấu hình policy riêng. Không bật đơn thuần `stream_error=[retry,next_leg]` trên đường live. Phải đánh giá khả năng triển khai các trường policy mới theo kiến trúc atom trước khi sửa code.

Đánh đổi: toàn bộ thời gian sinh trở thành thời gian đợi nội dung; retry tăng latency và có thể tăng phí upstream dù usage thiếu. Cần giới hạn bytes, tổng thời gian, số retry và hành vi hết giới hạn rõ ràng; không xả sớm buffer rồi vẫn hứa che lỗi. Nếu dùng SSE comment heartbeat để giữ kết nối, HTTP headers có thể đã commit: không gửi nội dung mô hình nhưng cũng không thể đổi HTTP status sau đó; khi hết recovery budget phải trả lỗi SSE đúng giao thức. Nếu chưa gửi headers thì có thể trả HTTP lỗi thật nhưng phải kiểm timeout chờ headers của client. Không ghi nội dung response xuống log/DB; không quản lý hay cắt context request.

**Giữ nguyên theo thiết kế:** Trong đường live đã phát nội dung, dừng sau failure, không retry mạng nối stream. Giữ shield `16/4096`, warning, `5xx retry(1)` trước commit, burst guard `>=3/900s`, progressive `45→90→180s`; không xoay key sau một lỗi. Rà fallback riêng: CLI-1 hiện paused, FAN-5 cap 256000 so với XING-5 512000; chỉ thay sau mô phỏng request thực, không tự bật provider/hạ output.

**Nghiệm thu tại router:** Synthetic reasoning+120 text deltas+failed, đủ hai tap mode; SDK client nguyên trạng phân loại đúng lỗi sau chuẩn hóa, chỉ một terminal, không false completion. Với buffered recovery: attempt 1 lỗi/attempt 2 thành công trên cùng key/payload, client chỉ nhận attempt 2, sidecar/turn/billing không commit sai attempt 1, cancel cắt retry/đóng socket, hết bytes/time/retry budget xử lý đúng. Kiểm cả tool call, fallback gate và cache identity. Những nghiệm thu mới này chưa thực hiện; 52 tests trước chỉ xác nhận baseline.

**Vận hành không cắt Harness:** Xây/test router cô lập; không sửa/nạp lại Harness. Không restart router đang phục vụ stream. Kế hoạch đổi router sau khi drain các request đang chạy hoặc chuyển backend nếu hạ tầng sẵn hỗ trợ phải được kiểm chứng riêng; không tuyên bố có hot reload/zero-downtime sẵn có.

**Đã thực hiện tại baseline:** Chỉ điều tra và chỉnh tài liệu. Phiên triển khai tiếp theo sửa source router 0.7.7 và kiểm chứng offline như §9.2; không sửa catalog/DB live/Harness, không restart/reload hay gửi probe upstream trả phí.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Nếu có router retry/failover sau khi đã gửi byte nội dung và nối hai response, hoặc success giả/sidecar của attempt lỗi: mở bug router/bridge ngay.
- Nếu router để lọt nội dung/tool call của attempt lỗi trong buffered recovery, giả completion, retry sau commit nội dung, không giới hạn tài nguyên hoặc bỏ qua cancel: dừng rollout. Nếu chuẩn hóa lỗi làm client phân loại sai auth/quota/policy hoặc nhận terminal trùng: dừng rollout.
- Nếu failure lặp >=3/900s mà không có burst cooldown (đối chiếu cả các success reset hợp lệ và lifetime RAM), điều tra guard riêng; một lỗi đơn lẻ không đủ kết luận guard hỏng.
- Nếu cần traffic upstream trả phí, DB hỏng hoặc gặp secret chưa redaction: dừng probe và báo người vận hành theo guide. Hiện chưa gặp các điều kiện này.

## 8. Chưa làm / Chưa verify

- Không có raw nội dung SSE, log nội bộ relay hay giải thích chính xác nguyên nhân `upstream_error`. Không kết luận timeout/policy/pool switch.
- Chưa xác minh failure code/policy effective/durable llm/retry của session Harness gốc; công cụ session search trả timeout 30s. Source mapping là cơ sở thiết kế, không thay thế quan sát session.
- Đã nghiệm thu offline hợp đồng terminal mới qua SDK/mapper cài đặt nguyên trạng và buffered recovery trong source 0.7.7 (§9.2); chưa verify trên upstream thật hoặc rollout. Không thay policy/code Harness sau đính chính.
- Chưa chứng minh fallback FAN-5 nhận payload thật; current catalog không phải historical provider snapshot đầy đủ.
- Protocol-bridge working tree có thay đổi sẵn ở Chat/envelope/capabilities/docs/tests; không chỉnh hay hoàn nguyên chúng. Chưa chạy full-suite riêng của protocol-bridge hoặc gửi probe live; kết quả router/UI mới được ghi tách biệt tại §9.2.

## 9. Kiểm chứng độc lập & Trạng thái hoàn thành

### 9.1. Baseline trước bản vá (giữ bằng chứng lịch sử)

Probe synthetic trong process Python riêng dựng 131 SSE frames cùng cấu trúc: reasoning, 120 text deltas, terminal failed seq=0. Không dùng nội dung người dùng, không gọi upstream hoặc ghi DB live. Probe đầu dùng sai keyword `tool_alias_map` (TypeError), đã sửa đúng SDK `unalias_tools` rồi chạy PASS.

| Kiểm tra | tap=True | tap=False |
|---|---|---|
| Upstream observer | 131 frames; sequence regression `0 <= 129` | 131 frames; cùng regression |
| Shield mở trước lỗi | input frame index 4, reasoning delta | input frame index 4, reasoning delta |
| Terminal client | response.failed, synthetic wire byte-exact | event:error, client anomalies rỗng |
| Parser | terminal_error=upstream_error, is_complete=False | như tap=True |
| Luồng router thật qua iter_live_sse_stream | 120 text deltas; không response.completed; 23418 B | 120 text deltas; không response.completed; 25435 B |

Đây là kiểm chứng cơ chế bằng synthetic stream, không phải replay byte-exact của request live.

Kiểm tra cuối trên source baseline 0.7.6 tại thời điểm điều tra: `C:\Python314\python.exe -m pytest -q tests/test_design_spec.py tests/atoms/test_L3_stream_precommit_shield.py tests/atoms/test_L3_stream_post_byte_outcome.py tests/atoms/test_L3_stream_live_sse.py` → **52 passed in 13.57s**, gồm 15 design-spec tests. `git diff --check` PASS; Git chỉ cảnh báo chuẩn hóa LF→CRLF cho INDEX, không phải lỗi whitespace. Chỉ thay đổi tài liệu nên không nâng version/rebuild/restart. 52 tests là baseline, không chứng minh chuẩn hóa lỗi hoặc buffered recovery mới đã được triển khai.

Sau đính chính theo người dùng ngày 2026-12-06: giải pháp giới hạn tại nh-router; giữ dữ liệu đo ban đầu, rút đề xuất sửa Harness. Tên file giữ nguyên để không làm hỏng liên kết hồ sơ đã tạo; tiêu đề/nội dung hiện tại là kết luận có hiệu lực.

### 9.2. Bản vá source 0.7.7 và bằng chứng mới (2026-12-06)

Đã triển khai hai cơ chế riêng tại router; [STREAM-RECOVERY](../../backend/STREAM-RECOVERY.md) là hợp đồng cấu hình/vận hành chi tiết. Không sửa Harness, không deploy/restart/reload, không thay catalog/DB live và không gọi upstream trả phí.

- **Live mặc định:** parser/observer vẫn nhận upstream đầy đủ, giữ cảnh báo sequence lùi và cause đã redaction. Tap chỉ rewrite terminal lỗi; frame thành công giữ bytes. Replay/tap cùng phát một terminal error đúng giao thức, không fake `response.completed`/`[DONE]`, không nối response khác sau khi đã phát nội dung. Auth/quota/policy/invalid được ưu tiên hơn số 5xx trong message; nguyên nhân lỗi đã nhận không được thay bằng lỗi transport đến sau.
- **Buffered opt-in:** `NH_STREAM_RECOVERY_POLICIES` mặc định `[]`; policy có tên/scope client hoặc leg, giới hạn tổng wire bytes, deadline và dispatch thêm. Giữ reasoning/text/tools trong RAM, bỏ attempt lỗi và staging sidecar; retry transient cùng key/leg một lần rồi mới xét fallback qua gate nếu còn budget. Không đổi payload/history/tools/cache key/encrypted content; chỉ usage/turn/billing của completion hợp lệ được thành công. Hết giới hạn trả lỗi xác định; không xả sớm buffer. HTTP chờ trước headers, không heartbeat; ASGI disconnect hủy upstream/retry và giải phóng slot. Cleanup có grace tối đa một giây, không dùng để retry thêm.
- **Giới hạn công khai:** buffered từ chối Codex OAuth đồng bộ với `400 / buffer_unsupported_credential`; từ chối leg buộc upstream non-stream với `400 / buffer_requires_upstream_stream`. Không âm thầm đổi live hoặc sửa payload. RAM parser/canonical/sidecar còn có overhead ngoài wire-byte budget. Latency tới byte nội dung đầu tiên tăng bằng thời gian sinh; attempt bị bỏ vẫn có thể bị upstream tính phí.

**SDK nguyên trạng:** chạy SDK đang cài `@earendil-works/pi-ai 1.3.0` bằng mock `fetch`, sau đó mapper/classifier nguyên bản trong compiled Harness adapter `0.2.2-rc.5` (Electron `44.7.0`, Node `24.21.0`). Hook nạp trong RAM chỉ thêm exports để gọi hàm gốc; không đổi implementation hay file cài đặt. Global fetch bị chặn; không có paid upstream. SHA-256 trước/sau bằng nhau:

- Adapter: `e956da3d7300e1426e13e14f47e6f981dd1ca345633a406568ee5058ad93e9d8`.
- SDK: `abb110a531362658ce21c478a782bcac936ef41e922a80b067f444ccf3c39f7e`.

| Synthetic wire qua SDK + Harness mapper thật | Kết quả |
|---|---|
| Generic `response.failed` baseline, 120 text deltas | `PI_AI_ERROR` |
| Terminal transient chuẩn hóa, tap=False/True | `SERVER`, đúng một error finish |
| Auth chứa câu trích `502` | `AUTH` |
| Quota chứa câu trích `502` | `QUOTA` |
| Policy/invalid chứa câu trích `502` | `INVALID_REQUEST` |
| Stream thiếu terminal | `TRANSPORT` |
| Completion upstream thật | `stop` |

Receipt: `tests/fixtures/stream-recovery/installed-sdk-receipt.json`. Đây là synthetic cùng cấu trúc, không phải raw replay của request live. SDK phát hai reasoning deltas vì xử lý cả ranh giới summary; 120 text deltas giữ nguyên. SDK offline chứng minh khả năng hiểu lỗi, không chứng minh session gốc đã retry hoặc mọi client/provider sẽ tự phục hồi.

**Nghiệm thu integration mới:** `tests/sdk/test_installed_pi_ai.py` + `tests/integration/test_stream_recovery_contract.py` → **35 PASS trong 47.38s** (12 SDK + 23 integration). MockTransport/synthetic và SQLite `tmp_path` xác nhận attempt 1 lỗi, attempt 2 thành công; exact URL/headers/serialized payload/cache/key/leg không đổi. Tool/ciphertext attempt lỗi không lọt; tool attempt thành công một lần, arguments ghép đúng. Prior inbound `encrypted_content` giữ nguyên. SQLite chỉ một request thành công/turn, hai attempts, usage `100 input / 20 output / 80 cached`, không success sidecar từ attempt lỗi. Có cases forbidden HTTP/SSE (kể cả HTTP503 mang policy rejection), policy off, byte/time/retry budget, cancellation/cleanup và fallback gate.

**HTTP cancellation/architecture:** `test_L4b_http_proxy_wait.py` + `test_L4b_http_proxy.py` + architecture trừ B10 → **28 PASS, 1 deselected trong 102.91s** (6 wait + 13 proxy + 9 guard). Case ASGI disconnect thật trước headers dùng MockTransport/SQLite tạm, không phát nội dung, không retry và active stream count về 0.

**Build/version:** backend/Web/native đồng bộ `0.7.7`; Web build PASS, 215 modules; native `cargo build --release --offline` PASS, 11m37s. UI default 5s có 212 PASS/1 Studio timeout, tái hiện riêng 15 PASS/1 timeout. Nguyên suite với CLI `--testTimeout=20000` có **213/213 PASS**, 45 files, 209.79s; không sửa source/test/config UI.

**Final focused/guard trên source đóng băng:** buffer/executor/consumer/probe/bridge **106/106 PASS**; terminal/live **62/62 PASS**, cùng architecture **71 passed, 1 deselected trong 36.29s**. SDK/integration reverify lần cuối **35/35 PASS trong 34.58s**. Architecture **9 passed, 1 deselected trong 30.48s**, B9 sau APPROVED **1 PASS**; design/version cuối **15/15 PASS trong 5.24s**. B10 chạy riêng **1 FAIL**, đúng ba file `ui/AGENTS.md`, `ui/package.json`, `ui/package-lock.json`: ngoại lệ version/build được người dùng cho phép; không sửa guard hoặc `ui/src/`. Các atoms mới APPROVED và giữ trần B1.

Review độc lập phát hiện rồi xác nhận đã sửa ba P1: terminal auth/quota/policy đã nhận không bị ReadError/finalize đến sau đổi thành server retryable ở live/buffer; HTTP 400/401/403/429 đã nhận cũng không bị lỗi đọc body/close xóa thành status 0. Có regression RED/GREEN thật; giữ redacted cause/warnings/sequence. Toàn bộ diff source đã review và `git diff --check` PASS.

Bộ regression rộng khởi chạy trước khi source đóng băng: **1545 passed, 4 failed, 1 deselected**, 2020.82s. Bốn failure gồm timeout 502/504, live tạm 251L, metadata Passed chưa cập nhật và expectation dispatch của deadline 0.2s. Chạy lại đúng bốn case trên source cuối: **4/4 PASS**, 10.05s. Architecture root cuối thêm **9 passed, 1 deselected**, 19.39s; design/version root cuối thêm **15/15 PASS**, 2.32s. Chi tiết tại [STREAM-RECOVERY §5](../../backend/STREAM-RECOVERY.md#5-bằng-chứng-kiểm-chứng); chưa chạy lại trọn bộ E2E sau đóng băng, không gọi bộ rộng ban đầu là PASS. Toàn bộ 52 PASS ở §9.1 vẫn là baseline lịch sử, không được cộng làm số test mới.

**Chưa verify sau bản vá:** live traffic/upstream thật, effective policy/session retry gốc, nội bộ relay, fallback FAN-5 với payload thật, browser/version process hiện hành, rollout/drain thực tế và full-suite protocol-bridge. Source/build đã sẵn để người vận hành đưa vào release riêng rồi drain request trước khi đổi process; không tuyên bố hot swap hoặc bảo đảm thành công nếu upstream liên tục lỗi.
