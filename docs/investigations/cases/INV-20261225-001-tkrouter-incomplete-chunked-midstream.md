# INV-20261225-001 — TKROUTER-1 đứt stream sau commit, key vẫn sống và guard bị reset bởi session khác

> **Ngày:** 2026-12-25 (Asia/Saigon, UTC+07:00) · **Request mẫu:** `req-e87beb00d8274d849163ea1acdec927a` · **Trạng thái:** đã chốt điều tra ngoại tuyến; **chưa sửa source, cấu hình hay live**.
> **Phạm vi:** đọc SQLite bằng `?mode=ro`, replay offline và probe MockTransport; không gửi request inference mới.

## 1. Tóm tắt điều tra

- Request kết thúc **HTTP 502 `stream_error`** sau `150717.68 ms`. Lỗi cuối là `RemoteProtocolError: peer closed connection without sending complete message body (incomplete chunked read)`. Chỉ có **một** `upstream_call` trên `TKROUTER-1`, key `sk-••••••••8a2g` (`key_fingerprint=d3f704e54f9add49`); không có attempt thứ hai.
- `NH_STREAM_PRECOMMIT_COMMITTED` xảy ra lúc **08:20:30.485 +07**, tức `21.51 s` sau khi bắt đầu, với `commit_reason=non_holdable`, `tap_mode=true`, `released_frames=1`, `released_bytes=266`. Sau commit, đường live chỉ chốt lỗi; không replay `retry`/không đổi leg.
- Attempt ghi `script_action=retry`, nhưng đó là nhãn của Error Script **trước** commit boundary. `NH_REQUEST_RECOVERY_EXHAUSTED` ghi `recovery_outcome=post_commit_failure`, `semantic_committed=true`, `tool_committed=false`, `completed=false`, `dispatch_count=1`. Đây là hành vi Cache-Safe có chủ đích, không phải bỏ sót retry.
- Không có `NH_STREAM_BURST_COOLDOWN` mới sau sự kiện duy nhất lúc 00:14:06. Nguyên nhân đã tái hiện khớp DB: **các success của session khác trên cùng key xoá bộ đếm burst** vì guard hiện khóa theo `(leg_id, cred_id)` toàn process. Các success 11.5 s, 49.9 s, 10.2 s xen giữa reset hạn mức 3 lỗi/900 s; key không hề chết — session khác đạt **55/55 success** trong đúng cửa sổ.
- **Phán quyết:** `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` (stream bị đầu bên kia đóng giữa chừng; chưa có log phía TokenRouter để xác định timeout worker, quota hay network). **Hành vi định tuyến:** `EXPECTED_ROUTING_BEHAVIOR` theo hợp đồng hiện hành. **Không có bằng chứng `ROUTER_OR_BRIDGE_BUG`**; việc guard key-scoped không bảo vệ được một session khi key dùng chung là giới hạn thiết kế cần cân nhắc, không phải gate hỏng.

## 2. Bằng chứng request mẫu

| Trường | Giá trị đã đối chiếu |
|---|---|
| `request_logs.id` / `request_id` | `153843` / `req-e87beb00d8274d849163ea1acdec927a` |
| `trace_id` / `turn_id` / `session_id` | `trc-e87beb00d8274d849163ea1acdec927a` / `turn_14_3b77d136` / `session-26e5b05c-e969-486f-a29a-bdf378c82f9d` |
| Client / template / loại | `cli-dsh` / `tpl-dsh` / `TEXT_TOOL` |
| Thời điểm kết thúc (UTC / +07) | `2026-12-25 01:22:39.709 UTC` / `08:22:39.709` |
| Provider / leg / model | `prov-tokenrouter` / `TKROUTER-1` / `deepseek/deepseek-v4.1-flash-1214-free` |
| Protocol | `openai_responses` → `openai_responses` (cùng protocol) |
| Key | `sk-••••••••8a2g`, fingerprint `d3f704e54f9add49` |
| `provider_request_id` | `cfa37b1bae12146988689a78bea81aec` |
| Kết quả cuối | `status_code=502`, `outcome_category=final_error`, `final_error_class=stream_error` |
| Thông điệp lỗi cuối | `RemoteProtocolError: peer closed connection without sending complete message body (incomplete chunked read)` |
| Thời lượng / attempts | `150717.68 ms` / 1 `upstream_call`, không có attempt 2 |
| Usage | `input_tokens=0`, `cached_tokens=0`, `output_tokens=0`, `reasoning_tokens=0` — stream lỗi chưa có usage, nên **cache không xác định (N/A)**, không phải cache 0% |
| Prefix / billing | `prefix_hash=53b958a1ccc4b0daa9c00a1ac2434a46`; `cost_vnd=0.0`, `billing_certainty=unbilled` |
| Wire | `ok=true`, `warning_count=0`, `drift_count=0`, `anomalies=[]`; `error_stage.code=upstream_mid_stream`, `error_stage.source=upstream_stream` |

### 2.1. Attempt và commit boundary

| Dữ kiện | Giá trị |
|---|---|
| Attempt | `request_attempts.id=241206`, `attempt_no=1`, `attempt_kind=upstream_call`, `recovered=0`, `cap_reached=0` |
| Thời điểm bắt đầu attempt | `1798161609.004` = **08:20:09.004 +07** |
| Lỗi attempt | `502`, `error_class=stream_error`, message giống lỗi cuối; `latency_ms=150432.92` |
| Error Script trên attempt | `script_action=retry`; nhãn này không vượt qua commit boundary |
| `NH_REQUEST_DEADLINE_STARTED` | `id=1940775`, **08:20:08.975 +07** |
| `NH_STREAM_PRECOMMIT_COMMITTED` | `id=1940786`, **08:20:30.485 +07**, `commit_reason=non_holdable`, `tap_mode=true`, `buffered_frames=0`, `buffered_bytes=0`, `released_frames=1`, `released_bytes=266` |
| `NH_REQUEST_RECOVERY_EXHAUSTED` | `id=1940787`, **08:22:39.706 +07**, `dispatch_count=1`, `provider_attempt_count=1`, `retry_count=0`, `same_pair_retry_count=0`, `route_change_count=0`, `recovery_mode=live`, `recovery_outcome=post_commit_failure`, `semantic_committed=true`, `tool_committed=false`, `completed=false` |
| `NH_WIRE_TRACE` | `id=1940788`, **08:22:39.709 +07**; cấu trúc wire hợp lệ nhưng request vẫn 502. **Không có `NH_WIRE_ANOMALY`.** |

Trong các event `NH_GATE_BLOCKED_LEG` của request này chỉ có các leg khác (ví dụ Context `109257 > 30000`, Max output `52000 > 8192`); **không có gate nào chặn `TKROUTER-1`**. Attempt đã tới upstream và chỉ gửi đúng một lần.

## 3. Đối chiếu chuỗi lân cận

### 3.1. Cùng session + cùng leg: 10 request trước request mẫu

| Thời điểm kết thúc (+07) | `request_id` | Kết quả | `latency_ms` | Prefix / usage |
|---|---|---|---:|---|
| 07:59:18 | `req-8fe0c7c7fda04d5f8848b3f6787fa9a6` | 502 `stream_error` | 130.4 s | `53b958a1`; usage 0 |
| 08:01:36 | `req-e0af4116f2db4235858ffeff522b9c4b` | 502 `stream_error` | 135.7 s | `53b958a1`; usage 0 |
| 08:04:04 | `req-33900a85563447f5bb2dcd41bfa0e659` | 502 `stream_error` | 142.3 s | `53b958a1`; usage 0 |
| 08:06:27 | `req-ac5b89bb31524bb78bac20c1e21eabb9` | 502 `stream_error` | 135.5 s | `53b958a1`; usage 0 |
| 08:08:40 | `req-ff4eb0d18c51480aab93efa95f72786b` | **200** | 18.3 s | `b01605d6`; input 371, cached 256, output 58 (69.0%) |
| 08:10:42 | `req-7c02150bd75c455ea0d5c47713aeb22a` | 502 `stream_error` | 139.9 s | `53b958a1`; usage 0 |
| 08:12:54 | `req-14f58e5b73324a82a1db7748aedbf548` | 502 `stream_error` | 131.7 s | `53b958a1`; usage 0 |
| 08:15:11 | `req-97c07a4d6582468b9a0d4f4381b4ec10` | 502 `stream_error` | 134.5 s | `53b958a1`; usage 0 |
| 08:17:27 | `req-09c22660964f4cc9b02ee4e1b62fcf97` | 502 `stream_error` | 133.6 s | `53b958a1`; usage 0 |
| 08:19:59 | `req-f5886a9eb19245079479dd4f79323c19` | 502 `stream_error` | 147.9 s | `53b958a1`; usage 0 |
| **08:22:39** | **`req-e87beb00d8274d849163ea1acdec927a`** | **502 `stream_error`** | **150.7 s** | `53b958a1`; usage 0 |

- Trong 21 phút từ 08:01:36 đến 08:22:39, session này có **1/10 request 200**, 9/10 lỗi cùng dấu hiệu. Dấu hiệu lặp đủ điều kiện xem xét là fault của session/request, nhưng không phải key chết.
- Request 200 duy nhất có prefix và input khác hẳn (371 token, prefix `b01605d6`), nên không dùng nó để kết luận prompt cache của prefix `53b958a1` bị xoá. Các request lỗi chưa có usage; mọi so sánh tỷ lệ cache trên target là N/A.

### 3.2. Cùng key nhưng khác session — key vẫn khoẻ

Từ 08:01:24 đến 08:24:57 (+07), `session-046c371c-3d04-4fdd-9fc8-a4296637298d`, cùng `TKROUTER-1` và cùng key `8a2g`, đạt **55/55 success**. Các stream dài đã hoàn tất trên chính prefix/key này:

| Kết thúc (+07) | `request_id` | Thời lượng | Kết quả |
|---|---|---:|---|
| 08:01:24 | `req-2329dba8260a4fe58ecc0c767f9db1c8` | 95.6 s | 200 |
| 08:03:54 | `req-14dfad93357c4092a6caf7e40a4c2403` | 149.4 s | 200 |
| 08:05:24 | `req-acda7d62f01343b8b598b6425dfdcadc` | 85.4 s | 200 |
| 08:08:50 | `req-ce4e285ea4894954b486518cf8c04844` | 61.0 s | 200 |
| 08:12:40 | `req-64e5655a501343f7b16ccffb81a13604` | 93.0 s | 200 |
| 08:17:20 | `req-728c5c55e4854f7faa0745987fad2e5c` | 107.3 s | 200 |

Điều này bác bỏ giả thuyết key bị chết, bị rate-limit cứng hoặc mọi kết nối tới provider đều đứt. Hai key khác nhau (`8a2g` và key C5us) đều ném cùng lỗi trong session này, nên khuyên đổi key ngay cũng không có cơ sở.

### 3.3. Vì sao không có cooldown mới — dòng thời gian reset guard

| Thời điểm (+07) | Sự kiện | Kết quả trên `(TKROUTER-1, key 8a2g)` |
|---|---|---|
| 08:17:20 | Session khác success **107.3 s** (≥60 s) | Xoá ngay failure history/state |
| 08:17:27 | Target lỗi | count = 1 |
| 08:17:36 | Session khác success 11.5 s | ok streak = 1 |
| 08:18:29 | Session khác success 49.9 s | ok streak = 2 |
| 08:18:41 | Session khác success 10.2 s | ok streak = 3 → xoá failure history |
| 08:19:59 | Target lỗi | count = 1 (mới) |
| 08:20:17 | Session khác success 10.8 s | ok streak = 1 |
| 08:20:24 | Session khác success 6.2 s | ok streak = 2 |
| 08:20:43 | Session khác success 7.1 s | ok streak = 3 → xoá failure history |
| 08:22:39 | Target lỗi | count = 1 (không đạt 3) |

Trong DB toàn cục chỉ có đúng **một** `NH_STREAM_BURST_COOLDOWN`: `id=1909692` lúc **2026-12-24 17:14:06.097 UTC = 25/12 00:14:06.097 +07**, cho target, `cred_id=cred-5bb826d2e4b9`, `burst_count=3`, `cooldown_seconds=45`, `cooldown_until=1798132491.079`. Replay offline toàn bộ 3523 row của `TKROUTER-1` + key `d3f704e54f9add49` từ 11:26:27 đến 09:12:26 +07 tạo đúng một cooldown trùng thời điểm/id đó; các failure gần target đều trả `count=1`, `cd=0.0`.

**Cảnh báo diễn giải:** `NH_REQUEST_RECOVERY_EXHAUSTED` không có nghĩa là đã dùng hết ngân sách hoặc bị gate chặn — ở đây nó là nhãn đóng sau commit. Ngược lại, không có `NH_STREAM_BURST_COOLDOWN` không có nghĩa guard hỏng; nó không tích luỹ được 3 lỗi vì success xen kẽ của session khác reset global key state.

## 4. Cơ chế mã nguồn và hành vi định tuyến

### 4.1. Post-commit không retry/next_leg

- `app/atoms/L3_protocol_bridge/stream_post_byte_outcome/atom.py:31` `finalize_post_byte_stream_outcome(...)` gọi `record_mid_stream_success` (`:47`) hoặc `record_mid_stream_failure` (`:103`) và ghi event cooldown (`:107`).
- `app/atoms/L3_protocol_bridge/stream_live_sse/atom.py:118` xử lý terminal lỗi khi stream đã commit; `:153` chỉ ném `StreamPreByteFailure` khi **chưa** commit (504 timeout hoặc 502); `:173` xử lý đóng stream đã commit; `:190`–`:198` nhánh commit gọi `finalize_post_byte_stream_outcome`. Không quay lại executor để thử `retry`, `next_key` hay `next_leg`.
- Vì commit đã có `non_holdable` ở 21.51 s và đã phát frame cho client, gửi lại toàn bộ turn sẽ trùng output/tool, phá bất biến `encrypted_content`/issuer và có thể làm gãy prompt-cache prefix. Không được vô hiệu hoá commit boundary để ép retry.

### 4.2. Guard burst là key-scoped; không có cooldown cấp session

- `app/atoms/L2_domain/stream_health_guard/atom.py:30` khai báo `_HEALTH_STATE: dict[tuple[str, str], ...]` khóa theo `(leg_id, cred_id)` toàn process. `:54` `record_mid_stream_failure(...)` với ngưỡng mặc định 3 lỗi/900 s, cooldown 45→90→180 s (cap 180 s).
- `record_mid_stream_success` (`:92`) có `:104`–`:106`: success kéo dài `>= min_recovery_duration_s` mặc định 60 s thì `pop(key)`; `:119`–`:121`: với success ngắn hơn 60 s, đủ 3 success liên tiếp cũng `pop(key)`. Do đó success của mọi session dùng chung `(leg_id, cred_id)` ảnh hưởng tới session khác. `tests/atoms/test_L2_stream_health_guard.py:68-134` kiểm đúng các quy tắc này.
- `app/atoms/L2_domain/routing_overlay_view/atom.py:215` `iter_usable_credentials(...)`; `:235` lấy `max(cooldown_until, get_mid_stream_cooldown_until(lid, cred, now=ts))`; `:236`–`:238` chỉ nhận credential khi cooldown hết hoặc đang trong short-wait. Guard tác động lên **request kế tiếp**, không cắt attempt đang chạy.
- Cooldown 00:14:06 có tác dụng: ba request kế tiếp của target chuyển sang key C5us (00:16:37, 00:19:00, 00:21:28) thay vì key `8a2g`. Nhưng C5us cũng 502 cùng lỗi; vì vậy cooldown không phải phương án cứu cho trường hợp này.

### 4.3. tap_mode=True/False

Request mẫu thực tế `tap_mode=true`. Với `tap_mode=false` (translator/replay), `stream_live_sse` vẫn đi qua cùng nhánh `progress.committed` và `finalize_post_byte_stream_outcome`; `tests/atoms/test_L3_stream_precommit_shield.py:541` đã phủ nhãn `tap=true` và `tap=false`.

Đã chạy thêm một probe MockTransport ngoài production, cùng error `RemoteProtocolError` giữa stream, cho cả `tap_mode=true` và `false`: cả hai đều **1 request upstream, 1 attempt, 502 `stream_error`, `recovery_outcome=post_commit_failure`, `semantic_committed=true`, `completed=false`**. Tap=false có `commit_reason=non_holdable`, `released_frames=2`, `released_bytes=1090`; tap=true có `released_frames=5`, `released_bytes=920`. Như vậy không thấy khác biệt về commit boundary giữa hai mode. (Probe dùng snapshot fixture có `script_action=stop`; bằng chứng `script_action=retry` của production nằm ở attempt `241206`.)

### 4.4. Cấu hình buffered và cache-safety

- Provider `prov-tokenrouter` hiện `extra={"ua_mode":"passthrough"}`; không bật `buffered_stream_recovery`. Ở chế độ live mặc định, client nhận 502 sau khi đã nhận các frame trước commit.
- Không có thay đổi payload/prefix nào trong cuộc điều tra; không đổi model/key/issuer. Mọi khuyến nghị dưới đây chỉ là tư vấn, không áp dụng lên production.

## 5. Nhận định SAI → Sự thật ĐÚNG

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| `script_action=retry` nghĩa là router đã/đáng lẽ phải gửi lại sau 502 | Nhãn script được tính trước commit. Commit `non_holdable` đã xảy ra lúc 21.51 s; sau commit chỉ chốt `post_commit_failure`, không có attempt 2/không đổi leg. Không được retry sau khi đã phát output cho client. |
| `NH_REQUEST_RECOVERY_EXHAUSTED` là hết ngân sách hoặc bị cooldown/gate chặn | Không có gate chặn `TKROUTER-1`; attempt 1 đã tới upstream. Event là nhãn đóng sau commit; `dispatch_count=1`, `retry_count=0`. |
| Không thấy `NH_STREAM_BURST_COOLDOWN` mới nghĩa là guard hỏng | Guard khóa theo `(leg_id, cred_id)` toàn process; success của session khác xen giữa reset bộ đếm trước khi đủ 3 lỗi/900 s. Đây là hệ quả đúng của code/test hiện hành, đồng thời là giới hạn bảo vệ session. |
| Key `8a2g` chết/rate-limit vì nhiều 502 liên tiếp | Session khác dùng **cùng key** đạt 55/55 success, gồm các stream 61–149 s, trong đúng cửa sổ. Key còn sống; đổi sang key C5us cũng 502 cùng dấu hiệu. |
| `input=cached=output=0` nghĩa là prompt cache giảm còn 0% | Stream chưa hoàn tất nên không có usage; cache N/A. Request 200 xen giữa có input 371/cached 256 nhưng prefix khác (`b01605d6`), không so được với prefix `53b958a1`. |
| `NH_WIRE_TRACE ok=true` / `warning_count=0` nghĩa là request không lỗi | Wire chỉ mô tả cấu trúc frame hợp lệ. Kết quả cuối vẫn là HTTP 502 `stream_error`; lỗi nằm ở đóng stream giữa chừng chứ không phải drift/wire anomaly. |
| Nên bỏ commit boundary hoặc chuyển leg ngay sau 502 để tăng tỷ lệ thành công | Sẽ gửi trùng output/tool, rủi ro `encrypted_content`/issuer và phá prefix cache. Không có bằng chứng router cần retry giữa stream; cần xử lý phía upstream hoặc chấp nhận behavior hiện hành. |

## 6. Phán quyết và khuyến nghị

**Phán quyết:** `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` + `EXPECTED_ROUTING_BEHAVIOR` (không đủ căn cứ quy cho `ROUTER_OR_BRIDGE_BUG`). Nguyên nhân vật lý phía TokenRouter — worker/relay timeout, đóng kết nối hoặc network — chưa xác định nếu không có log upstream.

**Làm ngay (không sửa source/live):**

1. Giữ commit boundary hiện tại: không retry/next_leg sau 502 đã commit; không gửi lại nguyên turn khi client có thể đã nhận partial frame. Client nên báo lỗi và bắt đầu lượt/request mới có kiểm soát, tránh vòng lặp gửi lại ngay lập tức.
2. Gửi TokenRouter bằng chứng: `provider_request_id=cfa37b1bae12146988689a78bea81aec`, thời điểm **2026-12-25 01:20:09–01:22:39 UTC** (08:20:09–08:22:39 +07), cùng hiện tượng `RemoteProtocolError: incomplete chunked read` sau khi đã nhận frame. Hỏi log phía họ để phân biệt timeout/worker recycle/quota/network.
3. **Không** đổi key chỉ vì chuỗi 502 này: key `8a2g` vẫn 55/55 success ở session khác; key C5us cũng lỗi tương tự. Tiếp tục theo dõi theo `(session, leg, key, prefix)` thay vì kết luận key chết.
4. Giữ nguyên Cache-Safe: không xoá lịch sử, không xoay key sau một lỗi, không đổi payload hay `prompt_cache_key`; giữ cooldown credential hiện hữu. Không bỏ qua tín hiệu thành công 200 nhưng thiếu complete/usage khi điều tra.

**Tùy chọn tối ưu (chỉ cân nhắc sau khi có thêm dữ liệu; không thực hiện trong phiên này):**

- **Quan sát guard cross-session:** thêm metric/event chẩn đoán *vì sao* failure history bị reset bởi success của session khác (ví dụ session nào reset và sau bao lâu), để phân biệt key khoẻ với lỗi lặp riêng session. Đây là telemetry, không đổi routing, không đổi payload.
- **Guard theo scope session/prefix (đề xuất thiết kế):** nếu muốn bảo vệ session cụ thể khi key dùng chung, cần thiết kế cửa sổ riêng cho `(session_id, leg_id, key_fingerprint)` như tín hiệu bổ sung, vẫn giữ ngưỡng 3 lỗi/900 s và chỉ ảnh hưởng request **kế tiếp** (không cắt stream đang chạy). Cân bằng với Cache-Safe: đổi key sớm hơn có thể mất cache prefix của key cũ; cần A/B/ngoại tuyến xác nhận trước khi rollout. Không tự đổi global guard hiện tại.
- **Buffered recovery có kiểm soát:** provider hiện không bật. Nếu sản phẩm chấp nhận trễ dữ liệu và chi phí, có thể canary bật `buffered_stream_recovery` cho provider/client này để giữ output đến completion và cho phép retry trước commit; trước khi gửi client. Nó không chữa nguyên nhân upstream, có thể tăng latency và giữ nhiều byte hơn; phải kiểm riêng `tap_mode` hai nhánh và giữ cùng key trước theo Error Script. Chưa bật trong phiên này.

**Giữ nguyên theo thiết kế:** boundary post-commit, thứ tự `retry` cùng key trước `next_key`/`next_leg` khi còn pre-commit, cooldown theo credential, cửa sổ 3/900 s, mức tăng 45→90→180 s, 60 s success recovery và 3 short-success reset. Các thay đổi đề xuất ở trên không được nới các guard này và không gửi lại sau commit.

## 7. Điều kiện dừng

- Dừng coi là bình thường khi: commit chưa xảy ra → Error Script quyết định retry/next_key/next_leg; commit đã xảy ra → chỉ một terminal 502, `post_commit_failure`, không attempt 2. Nếu thấy retry sau commit thì phải mở lại điều tra độc lập.
- Dừng theo dõi riêng ca này khi: TokenRouter phản hồi log cho `provider_request_id` nêu nguyên nhân (worker recycle/timeout/network) hoặc session hết lặp; nếu lỗi vẫn tái diễn tại cùng prefix/request type bất kể key thì gửi upstream kèm các `req-*` trên.
- Mở lại nếu: `dispatch_count` >1 sau `semantic_committed=true`; có gate chặn `TKROUTER-1` trước attempt; `NH_WIRE_ANOMALY`/sequence drift xuất hiện; cooldown active nhưng credential vẫn được dùng; hoặc lỗi chuyển từ POST-commit sang mã/status khác.
- Dừng thu thập sâu khi cần secret/giải mã credential hoặc cần cấu hình/API phía provider ngoài quyền truy cập. Không chạy live inference thay thế nếu chưa có yêu cầu rõ.

## 8. Chưa làm / Chưa verify

- **Chưa có log phía TokenRouter/upstream** cho `cfa37b1bae12146988689a78bea81aec`; không xác định được vì sao peer đóng giữa stream (worker recycle, proxy timeout, quota/policy hay network). Kết luận chỉ khẳng định phía router không retry sau commit và key còn sống.
- Chưa đọc được RAM lịch sử của process; trạng thái `_HEALTH_STATE` được **replay offline** từ DB, khớp duy nhất một event production nhưng không phải snapshot bộ nhớ thật tại thời điểm lỗi.
- Chưa thử live canary, chưa bật buffered recovery, chưa sửa code/config/DB, chưa restart dịch vụ. Chưa kiểm chứng hiệu quả của scope session nếu triển khai (chỉ là đề xuất thiết kế).
- Probe tap=true/false dùng payload tổng hợp và snapshot fixture (`script_action=stop`), chưa dùng snapshot thật `script_action=retry`. Đã xác nhận ở production DB rằng Error Script thật ghi `retry`, và việc không retry là do commit boundary; probe chỉ bổ sung bằng chứng hai mode cùng đi vào `post_commit_failure`.
- Chưa xác minh được 10 request **sau** target (target là request cuối tại cutoff đọc DB); đã đối chiếu 10 request trước và 55 success cùng key của session khác trong cửa sổ.

## 9. Kiểm chứng ngoại tuyến và tái lập

1. Đọc DB: `sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)`; truy vấn `request_logs`, `request_attempts`, `diagnostic_events` theo `request_id`/`session_id`; không ghi DB. Không trích token/credential thô.
2. Replay guard: nạp toàn bộ row của `TKROUTER-1` + key `d3f704e54f9add49` theo thứ tự thời gian, gọi `record_mid_stream_failure`/`record_mid_stream_success` (hoặc replay tương đương qua `StreamHealthGuard`); kết quả duy nhất khớp event `id=1909692`; target `count=1, cd=0.0`.
3. Probe độc lập: `OfflineExchange` + `httpx.MockTransport` + stream ném `httpx.RemoteProtocolError` sau các frame; chạy riêng `tap=true` và `tap=false`; cả hai cho 1 request/1 attempt, 502 `stream_error`, `post_commit_failure`; không gửi mạng thật.
4. Lệnh kiểm chứng hồ sơ: `python.exe -m pytest -q tests/test_design_spec.py` (kiểm đồng bộ INDEX và ba chuỗi bắt buộc). Kết quả: **15 passed trong 3.32s**.
5. Regression liên quan: `python.exe -m pytest -q tests/atoms/test_L2_stream_health_guard.py`; `python.exe -m pytest -q tests/atoms/test_L3_stream_precommit_shield.py -k "commit_telemetry_labels_tap_and_translating_modes or commit_telemetry_reports_reason_counts_and_event_types"`; `python.exe -m pytest -q tests/integration/test_unified_recovery_telemetry.py -k stream_error_keeps_client_protocol_and_omits_message_in_db`. Kết quả: **6 passed**; **2 passed, 29 deselected**; **2 passed, 10 deselected**.

**Phán quyết rút gọn:** lỗi thật nằm ở upstream stream bị đóng sau `non_holdable` commit; router chốt đúng một 502 thay vì replay. Không có cooldown mới vì success của session khác reset key-scoped burst state — cần ghi nhận là giới hạn bảo vệ session, không được trình bày như bằng chứng key chết hay router retry sai.
