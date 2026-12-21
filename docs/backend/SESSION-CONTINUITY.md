# Session Continuity và Adaptive Failover — nh-router 0.8.15

## Hạ cấp replay trong 0.8.32

Khi bản replay độc lập của lịch sử Responses bị từ chối vì item `reasoning` thiếu `encrypted_content`, client nằm trong cả `NH_RESPONSES_REPLAY_CLIENTS` lẫn `NH_RESPONSES_REPLAY_FALLBACK_CLIENTS` được kiểm tra lại bằng `compatible_payload(..., drop_ciphertext=True)`. Nếu hợp lệ, router dùng bản cold-resume thay vì trả `400 replay_blocked`. Cả replay thường lẫn cold-resume đều bỏ item reasoning khỏi bản sao; chế độ hạ cấp chỉ nới điều kiện thiếu ciphertext, không chuyển summary thành lời assistant. Fallback mặc định rỗng nên không client nào tự động được hạ cấp. Mọi kiểm tra còn lại (`stateful_reference`, `invalid_tool_history`, `opaque_history`, thiếu lượt user, cặp công cụ thiếu/trùng, schema summary, `status`) vẫn áp dụng. Từ `0.8.33`, nếu lần kiểm tra hạ cấp cũng thất bại thì trả mã của lần đó: history vừa thiếu ciphertext vừa thiếu kết quả công cụ trả `400 replay_blocked` với `invalid_tool_history`, 0 lần gửi.

Sau khi bản hạ cấp qua các chốt issuer/wire tại `prepare()`, router phát tối đa một `NH_REPLAY_DEGRADED` severity `WARNING` kèm `replay_blocked_reason` và `degraded_to='cold_resume'`; dò tuyến dự phòng bằng `context()` không phát sự kiện này. Sự kiện xác nhận chuẩn bị bản hạ cấp, còn số lần gửi thật do `dispatch_count` ghi nhận. Bản hạ cấp tiếp tục chịu gate, pause/quota, turn limit, deadline, trần gửi/byte, disconnect và ranh giới commit hiện hành. Chi tiết và bằng chứng ngoại tuyến: [kế hoạch replay fallback](RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md).

## Tiếp tục DSH trong 0.8.15

Khi `cli-dsh` bật replay và cần dựng bản sao độc lập, Router có thể bỏ reasoning mã hóa có `summary_text` hợp lệ sau lượt bị ngắt nếu có tin nhắn user tiếp theo hoặc lịch sử còn lại kết thúc bằng kết quả công cụ đã ghép cặp. Giữ các cập nhật ngữ cảnh, tin nhắn và kết quả. Vẫn từ chối summary lạ, tham chiếu trạng thái và công cụ thiếu cặp. Đường cùng issuer giữ nguyên.

## Khôi phục ZCode trong 0.8.14

Router ghi dấu nguồn của `encrypted_content` từ phản hồi Responses đã hoàn tất trong bộ nhớ theo client và phiên. Khi xác định được nguồn, Router giữ nguyên lịch sử cho đúng issuer. Tuyến tắt trên dây, leg tắt và provider tạm dừng không còn quyết định issuer mặc định. Cooldown, quota và giới hạn tạm thời vẫn giữ ràng buộc cũ.

Khi chưa đặt `NH_RESPONSES_REPLAY_CLIENTS`, `cli-zcode` có thêm một cách phục hồi giới hạn. Nếu đầu dây bị tắt và mất toàn bộ hoặc một phần dấu nguồn, Router thử dựng bản độc lập trên issuer đầu còn bật phù hợp. Router bỏ phần mã hóa và ID cũ trên bản sao, kiểm tra lại lịch sử, các cặp công cụ, giao thức Responses và giới hạn sau dịch. Cache có thể giảm. Lịch sử thiếu hoặc còn tham chiếu từ xa bị chặn.

Ở mốc `0.8.14`, đặt biến replay tường minh sẽ thay thế mặc định cold-resume này; `off` tắt cả hai đường. Từ `0.8.32`, biến cold-resume tường minh được ưu tiên kể cả khi replay là `off`; chỉ khi biến cold vắng mặt mới giữ tiền lệ cũ. Xem bảng §4. Nếu thêm `cli-zcode` vào danh sách replay, client sẽ dùng chính sách chuyển tuyến đầy đủ và giới hạn thời gian mô tả bên dưới. Cách phục hồi cold-resume giữ nguyên ngân sách đã cấu hình.

## Phục hồi DSH trong 0.8.12

`NH_RESPONSES_REPLAY_CLIENTS` nhận danh sách ID chính xác phân cách bằng dấu phẩy, mặc định `cli-dsh`. Dùng `off` để tắt. Router chỉ chuyển đổi Responses sang Responses. Với hồ sơ đang bật của client trong danh sách, CLI, REST và runtime cùng tính trần tổng 600 giây. Giữ hạn ngắn hơn nếu đã cấu hình. Khi chưa có phần dự phòng, dùng giá trị nhỏ hơn giữa 60 giây và 20% hạn nội dung đầu. Chỉ giữ phần đó khi có provider khác đủ điều kiện. Không cộng thêm vào deadline. Các giới hạn lưu trong DB không thay đổi.

`NH_LOW_CACHE_PAUSE_S` là số giây dự phòng khi `Retry-After` thiếu hoặc sai, mặc định 60. Giới hạn hiệu lực 1–3600 giây. Trạng thái theo provider, credential và thế hệ key có hiệu lực trong tiến trình. Sau hạn, một request thật được thử trong cửa sổ 60 giây. Không gửi probe nền. [Hồ sơ và giới hạn](../investigations/cases/INV-20261214-004-dsh-replay.md).

**Trạng thái:** `APPROVED / IMPLEMENTED` (offline verified, chưa rollout live).
**Phạm vi:** toàn router — mọi client, provider, model, template, leg và 4 giao thức (`openai_responses`, `openai`, `anthropic`, `gemini`), cả stream lẫn non-stream.
**Hồ sơ sự cố gốc:** [INV-20261213-002](../investigations/cases/INV-20261213-002-xing-preheader-timeout-loop.md) · **Bằng chứng trước/sau:** [CONTINUITY-INCIDENT](CONTINUITY-INCIDENT.md).

## 1. Hợp đồng

Một ngân sách monotonic bắt đầu tại ingress. Headers, nội dung đầu, khoảng im lặng sau nội dung và trần toàn request được theo dõi riêng. Heartbeat chỉ mở HTTP. Deadline không được reset bởi retry, chuyển leg, đổi key hoặc bắt đầu buffer. Thời gian chờ trước dispatch được trừ khỏi ngân sách.

Chọn theo chain đã mở rộng và các gate hiện có. Khi còn provider độc lập đủ điều kiện, giữ lại reserve trước nội dung. Thử lại cùng cặp nếu còn thời gian. Sau hai lỗi chậm của một domain, so chi phí lớn nhất đã quan sát với thời gian tới mốc dự phòng. Loop có cấu trúc loại domain đó ngay trong request. Không thay đổi snapshot, credentials hay cache identity. Một lần gửi RC11 cũng tiêu ngân sách. Giữ hard cap nhỏ hơn giữa budget chung và policy buffered.

Live sau khi phát frame của upstream không ghép câu trả lời khác. Buffered chỉ phát attempt hoàn chỉnh. Mỗi stream có một chủ thể đóng tài nguyên và ghi kết quả. Chỉ gộp retry khi có hợp đồng idempotency tường minh, không suy resume từ turn/session.

## 2. Atom và trách nhiệm

| Atom | Dòng | Trách nhiệm |
|---|---|---|
| `L1_persistence/repo_client_continuity` | ≤250 | Đọc và ghi có điều kiện trên một hàng Client |
| `L2_domain/client_continuity` | ≤250 | Kiểm tra dữ liệu, xem trước, giao dịch và công bố snapshot |
| `L4a_cli/cli_client_continuity` | ≤250 | Lệnh `nhctl client continuity` và đồng bộ daemon |
| `L4b_http/http_client_continuity` | ≤120 | REST quản trị theo Client |
| `L2_domain/continuity_policy` | ≤250 | Parse/validate profile, tính `cap(provider, leg)`, chọn profile theo client |
| `L2_domain/session_continuity` | ≤250 | `RequestBudget` theo dõi thời gian, reserve, skip, dispatch, telemetry, `finish()` |
| `L2_domain/error_script_evidence` | 98 | Shared evidence: structured status, loop, relay, denial precedence |
| `L3_protocol_bridge/continuity_route` | 149 | `RouteGuard`: cổng ứng viên, attempt deadline, phát lỗi hạ tầng |
| `L3_protocol_bridge/bridge_error_response` | 72 | Log lỗi pre-commit + JSON response tương ứng |
| `L3_protocol_bridge/issuer_fence` | 30 | Ghim issuer đầu tiên khi payload có `encrypted_content` |
| `L3_protocol_bridge/stream_progress` | 180 | `LiveProgress`: quan sát byte đã dịch trước khi yield, phát hiện semantic |
| `L4b_http/http_proxy_response` | 111 | Đọc body có giới hạn, `monitor_send`, map `BridgedResponse` |
| `L4b_http/http_proxy_heartbeat` | 86 | `HeartbeatResponse`: SSE `: keepalive` khi chưa có nội dung |
| `L4b_http/http_flight_policy` | 90 | Chuẩn hóa idempotency key → digest, quyết định replay được hay không |
| `L4b_http/http_singleflight` | 119 | Leader/follower theo app, TTL, capacity, replay |

Atom cũ được sửa: `upstream_http_executor`, `upstream_http_probe`, `upstream_attempt_io`, `stream_live_sse`, `stream_post_byte_outcome`, `stream_recovery_budget`, `stream_recovery_policy`, `stream_terminal_error`, `error_script_classifier`, `error_script_engine`, `stream_and_response_bridge`, `http_proxy`, `http_proxy_wait`, `log_event_codec`, `app/config.py`, `app/main.py`.

## 3. Ngân sách request (P0.1)

### 3.1 Trường profile

| Trường | Default | Ý nghĩa |
|---|---|---|
| `enabled` | `true` trong profile tường minh | `false` tắt ngân sách chung và heartbeat. Không có profile thì tắt. API dùng `mode` thay cho trường này. |
| `client_idle_timeout_s` | `null` (không rõ) | Idle timeout client công bố; không đặt thì dùng trần cứng |
| `first_content_deadline_s` | `600` | Hạn có nội dung model đầu tiên |
| `header_deadline_s` | `600` | Hạn có HTTP response headers; giải phóng khi headers đã về |
| `idle_s` | `600` | Khoảng im lặng tối đa sau semantic event gần nhất |
| `hard_deadline_s` | `3600` | Trần tuyệt đối toàn request |
| `independent_provider_reserve_s` | `0` | Thời gian giữ riêng cho provider độc lập |
| `transport_margin_s` | `15` | Trừ vào idle timeout client để bù mạng/parse |
| `heartbeat_s` | `0` | Chu kỳ `: keepalive`; `0` = tắt, phải opt-in theo client |
| `max_dispatches` | `null` | Không đặt trần lượt dispatch mặc định; có thể cấu hình số nguyên dương để operator đặt ngân sách |
| `stream` | Vắng mặt để tương thích | Đặt trong `NH_SESSION_CONTINUITY` hoặc `configured_policy` qua CLI và REST. Object tường minh chọn `direct` mặc định hoặc `buffered` theo [hợp đồng P07](STREAM-RECOVERY.md#11-hồ-sơ-stream-p07-087). |
| `providers` / `legs` | `{}` | Trần riêng theo provider/leg, `cap() = min(...)` |
| `clients` | `{}` | Profile ghi đè theo client id |

### 3.2 Cách tính mốc

```
upper   = client_idle_timeout_s - transport_margin_s   # nếu client khai báo
upper   = min(upper, hard_deadline_s)                  # nếu không: hard_deadline_s
first   = min(upper, first_content_deadline_s)
header  = min(first, header_deadline_s)
idle    = min(upper, idle_s)
primary = min(first, ingress + provider_or_leg_cap) - independent_provider_reserve_s  # chỉ khi backup hợp lệ
```

`remaining()` trả `inf` khi tắt. Khi bật, tính thời gian còn lại đến hạn nội dung đầu hoặc, sau nội dung đầu, đến `last_semantic + idle`, luôn kẹp bởi `hard_end` và bởi `header_end` khi chưa có headers. Transport margin đã giảm `first` trong policy resolution, không trừ lần hai. Mốc chính kẹp theo cap provider/leg từ ingress rồi trừ reserve khi có backup hợp lệ; attempt vẫn chịu cap riêng tính từ lúc bắt đầu. Cap ngắn hơn reserve làm attempt thất bại trước dispatch. Không có backup hợp lệ thì giữ toàn bộ cửa sổ.

### 3.3 Profile kiểm thử (dùng trong incident fixture)

```json
{"default": {"client_idle_timeout_s": 300, "first_content_deadline_s": 285,
             "transport_margin_s": 15, "independent_provider_reserve_s": 75}}
```

Mốc dự kiến kết thúc quỹ chính là `285 - 75 = 210s`. Với cap quản trị 120s, quỹ chính kết thúc tại 45s. Không có backup hợp lệ thì không trừ reserve. Việc chuyển provider có thể sớm hơn hoặc không xảy ra, tùy lỗi, hạn tiêu đề, giới hạn từng lần thử, issuer và tuyến đủ điều kiện.

### 3.4 Invariant

- Không reset deadline khi đổi key, leg, provider, retry hay buffer.
- Queue, semaphore, DNS, connect, translation, backoff, upstream, shield và buffered recovery đều nằm trong ngân sách.
- Trước mỗi dispatch kiểm tra `remaining()`; timeout của attempt bị kẹp theo ngân sách còn lại.
- Attempt treo bị hủy khi chạm `attempt_end`, và nếu còn ngân sách dự phòng thì provider đó bị đánh dấu `pressured`.
- Heartbeat **không** gia hạn hard deadline; nó chỉ chặn idle của client.
- Stream đang sinh nội dung bình thường không bị cắt chỉ vì đã qua mốc first-content: sau semantic đầu tiên, điều kiện chuyển thành `last_semantic + idle_s`.
- Hết ngân sách: `BudgetLimit('router_deadline')` → một terminal error đúng giao thức, `cancellation_source=router_deadline`, không commit sidecar.

## 4. Precedence cấu hình

Các trần quản trị `providers` và `legs` từ `NH_SESSION_CONTINUITY` luôn áp dụng theo giá trị nhỏ nhất, kể cả khi tắt ngân sách chung. Không thể chỉnh chúng qua API Client. Chọn profile đầu tiên khớp theo thứ tự sau.

1. `client` — cấu hình riêng đã lưu. `enabled` thay cả profile, trường vắng dùng mặc định §3.1, không sao chép heartbeat kế thừa. `disabled` tắt tường minh. `inherit` bỏ qua bước này.
2. `env_client` — `clients[client_id]` đè từng trường lên `default` trong môi trường.
3. `env_default` — `default` tường minh, kể cả `{"default":{}}` vốn bật theo tương thích 0.8.0.
4. `system` — không có profile, tắt. Bản 0.8.1 sửa lỗi 0.8.0 từng tạo profile bật ngay cả khi toàn bộ JSON là `{}`.

Ba danh sách Responses dùng chung parser trong [cấu hình](../../app/config.py#L57-L66): tách theo dấu phẩy, trim từng ID, bỏ token rỗng, `off` không phân biệt hoa thường và token chứa `*`; so khớp ID client chính xác.

| Biến | Mặc định khi vắng mặt | Tác dụng |
|---|---|---|
| `NH_RESPONSES_REPLAY_CLIENTS` | `('cli-dsh',)` | Cho phép dựng lại lịch sử Responses độc lập khi đổi issuer. |
| `NH_RESPONSES_COLD_RESUME_CLIENTS` | `('cli-zcode',)` nếu biến replay vắng mặt; `()` nếu biến replay có mặt, kể cả rỗng hoặc `off` | Phục hồi giới hạn khi đầu dây tắt và thiếu dấu nguồn như mục ZCode. Giá trị tường minh luôn thắng tiền lệ này, kể cả danh sách rỗng hoặc `off`. |
| `NH_RESPONSES_REPLAY_FALLBACK_CLIENTS` | `()` | Cho phép thử hạ cấp khi bản replay thường không dựng được. Chỉ hiệu lực với client đã nằm trong danh sách replay; không cần client đồng thời nằm trong danh sách cold-resume. |

Ví dụ, replay `cli-dsh,cli-zcode` một mình vẫn làm cold-resume thành `()` theo tương thích cũ; thêm cold `cli-zcode` giữ đúng danh sách đó. Replay `off` kèm cold `cli-zcode` vẫn cho phép đường cold-resume giới hạn, nhưng fallback không tự bật lại replay. Các biến này không phải trường của `configured_policy` trên REST/UI.

### Lưu trữ và đồng bộ

Migration cộng hai cột `clients.continuity_override_json` (SQL NULL khi kế thừa) và `clients.continuity_revision` (128 bit ngẫu nhiên). DB cũ được điền revision và có trigger cho hàng mới. DB mới có giá trị mặc định ngẫu nhiên. Đổi tên, token, workspace hoặc gán dây giữ nguyên policy. Xóa Client xóa cả override. Tạo lại cùng ID nhận revision khác và có thể khớp lại profile môi trường theo ID.

L2 kiểm tra cấu hình và revision trong giao dịch ghi. Một `UPDATE … WHERE id=? AND continuity_revision=? RETURNING …` thay cả profile và đổi revision, kể cả khi reset. Sau commit, Router đọc lại DB dưới khóa công bố snapshot với `force=True`. `routing_version` và `catalog_revision` không tăng. Request chụp snapshot RAM một lần tại ingress trước khi đọc body, giữ cùng `RequestBudget` qua toàn bộ lượt. Không có truy vấn cấu hình Client trên đường proxy.

### Chuyển đổi stream qua CLI (P09)

`nhctl client continuity validate` chỉ đọc. `stream_preview` so sánh `before` và `after` cho từng cặp provider và leg trong danh mục, giả sử cặp đó được chọn đầu tiên. `first_s` là hạn nội dung chung có tính trần bộ đệm cũ. `attempt_cap_s` là trần riêng nhỏ nhất của provider và leg. Xem thêm `max_dispatches`, `max_bytes`, `source` và `user_inactive`. Giá trị `error_script` cho biết script quyết định hành động khi có bằng chứng lỗi credential. Việc thử tiếp còn tùy gate và ngân sách. Mỗi lần gửi có thể phát sinh phí.

```powershell
$cid = 'cli-demo'
$plan = (nhctl client continuity validate $cid --migrate-stream --json | ConvertFrom-Json).data
$plan | ConvertTo-Json -Depth 10
```

`convert` chỉ áp dụng cho client đã bật riêng, chưa có `stream`, với danh sách chính xác các provider đang bật cờ đệm. `keep_legacy` giữ kế thừa, tắt hoặc danh sách trống. `keep_admin` giữ quy tắc quản trị có thể áp dụng cho client và liệt kê tên ở `retained_rules`. `already_migrated` giữ hồ sơ đã có `stream`. Ba trường hợp giữ nguyên đều không đổi revision và không gửi reload. Chỉ chạy lệnh ghi dưới đây khi đã đối chiếu bản xem trước và muốn chuyển đổi.

```powershell
$saved = (nhctl client continuity set $cid --migrate-stream --revision $plan.revision --catalog-revision $plan.catalog_revision --json | ConvertFrom-Json).data
```

Nếu revision của client hoặc danh mục đã đổi, CLI trả mã 4. Xem trước lại trước khi quyết định. Khi `persisted=true`, lưu riêng `data.rollback` của lần ghi để hoàn tác, kể cả khi `daemon_synced=false`. CLI tính theo môi trường cục bộ. Daemon xác nhận nạp lại qua `daemon_synced`, không xác nhận revision đang chạy qua CLI. Việc khôi phục chỉ thay override của client, cấp revision mới và giữ nguyên danh mục. Dùng bản `rollback` gốc với đúng client và revision sau khi ghi.

```powershell
$undo = $saved.rollback | ConvertTo-Json -Depth 10 -Compress
nhctl client continuity validate $cid --restore-json $undo --json
nhctl client continuity set $cid --restore-json $undo --revision $saved.revision --json
```

Để chọn thủ công, dùng `validate` hoặc `set` với `--mode enabled --policy-json '{"stream":{"mode":"buffered","provider_ids":["relay"]}}'`. `set` cần `--revision`. Chỉ bỏ `provider_ids` khi muốn đệm cho mọi provider. `stream: {}` tương đương `direct`. Nếu đã lưu `stream`, sửa thông số phẳng khi bật sẽ giữ trường này. Tắt hồ sơ mới lưu dấu `direct` để bỏ qua cờ đệm cũ. `reset` trở về kế thừa. Các quy tắc quản trị khớp vẫn ưu tiên theo [hợp đồng stream](STREAM-RECOVERY.md#11-hồ-sơ-stream-p07-087).

### REST quản trị

Đường dẫn gốc `/api/clients/{client_id}/session-continuity` dùng xác thực quản trị và kiểm tra Origin như Clients. Bearer của Client không cấp quyền quản trị. Phản hồi `no-store` không mang token. `GET /api/clients` kèm `session_continuity` gồm `mode`, `effective_enabled`, `runtime_synced` cho mỗi dòng trong một truy vấn tổng hợp.

| Thao tác | Ý nghĩa |
|---|---|
| `GET` | Đọc bản lưu và trạng thái thực trong tiến trình phục vụ |
| `POST /preview` | Xem trước body của PUT, có thể bỏ `revision`, không ghi hoặc phát sự kiện |
| `PUT` | Lưu hồ sơ, chuyển đổi hoặc hoàn tác theo revision vừa đọc |
| `DELETE ?revision=<revision>` | Xóa override và trả về bản kế thừa |

```json
{"mode":"enabled","revision":"<revision từ GET>","configured_policy":{"client_idle_timeout_s":300,"first_content_deadline_s":285,"transport_margin_s":15,"independent_provider_reserve_s":75,"heartbeat_s":0}}
```

Khi `mode=enabled`, `configured_policy` thay các thông số phẳng, trường vắng dùng mặc định. Nếu trình chỉnh sửa cũ bỏ qua `stream`, router giữ nguyên `stream` đã lưu riêng, kể cả `provider_ids`. Gửi `"stream":{}` để chọn trực tiếp. `disabled` chỉ cho phép dấu `direct` và `inherit` xóa cấu hình riêng. `null` chỉ hợp lệ cho `client_idle_timeout_s`. Số phải đúng kiểu, không nhận chuỗi, boolean, NaN, Infinity, khóa trùng hoặc trường ngoài schema. Lỗi trả HTTP 400 (dữ liệu), 403 (quyền/Origin), 404 (Client), 409 (revision cũ hoặc hoàn tác sai client). Khi có xung đột hãy đọc lại và đối chiếu trước khi ghi.

Kết quả gồm `client_id`, `mode`, `revision`, `configured_policy` (bản lưu), `effective_revision`, `effective_policy`, `effective_enabled`, `policy_source`, `derived_deadlines` (`primary_s`, `reserve_s`, `margin_s`, `first_s`, `header_s`, `idle_s`, `hard_s`), `validation_warnings` và `runtime_synced`. Preview trả dự kiến với `runtime_synced=null`. Khi ghi thành công nhưng đồng bộ thất bại, HTTP 200 kèm `runtime_synced=false` và bản đang chạy cũ hoặc `null` nếu chưa có Client trong RAM. Đọc lại rồi lưu với revision mới để thử lại. Thành công phát `snapshot_reloaded`. Xem [cách dùng CLI](../guides/CLI-GUIDE.md).

#### Chuyển đổi và hoàn tác qua REST (P10)

`POST /preview` và `PUT` dùng chung ba dạng body loại trừ nhau. Ngoài dạng `mode` ở trên, hai dạng còn lại dùng cho chuyển đổi và hoàn tác.

| Thao tác | Body xem trước | Khi gửi PUT |
|---|---|---|
| Chuyển đổi | `{"migrate_stream":true}` | Thêm `revision` dạng chuỗi và `catalog_revision` dạng số nguyên từ cùng bản xem trước. Chỉ `decision=convert` ghi DB. |
| Hoàn tác | `{"restore": <object rollback từ lần ghi>}` | Thêm `revision` cấp sau lần ghi đó. Client trong URL và revision phải khớp với `rollback` và DB. |

Khi `persisted=true`, giữ nguyên object `rollback` để có thể khôi phục cả hồ sơ cũ vốn thiếu `stream`. Chuyển đổi lại hoặc giữ cấu hình trả `persisted=false`, không cấp revision mới, không nạp snapshot, ghi audit hay phát SSE. Hoàn tác khôi phục override client theo danh mục hiện tại. `DELETE` chỉ trở về kế thừa.

`effective_streams` liệt kê từng cặp `provider_id` và `leg_id` trong danh mục, giả sử đây là tuyến đầu tiên đủ điều kiện. Provider chưa có leg có `leg_id=null`. GET và phản hồi ghi REST tính theo snapshot RAM, CLI theo DB và môi trường CLI. Preview dùng DB cho cả hai, thêm `stream_preview` so sánh `before` và `after`. Đối chiếu cả `catalog_revision` vì `runtime_synced` chỉ so revision client.

Mỗi dòng cho biết `mode`, `source`, `first_s`, `max_dispatches`, `max_bytes`, `user_inactive`, `provider_cap_s`, `leg_cap_s` và `attempt_cap_s` (trần nhỏ nhất đã khai báo). `first_s` và trần mỗi lần thử là hai giới hạn riêng. `null` ở cột giới hạn nghĩa là không có trần tương ứng. Chưa xét khả năng đi qua gate hoặc trạng thái credential.

Khi không có override nội bộ, thứ tự ưu tiên là quy tắc quản trị khớp phạm vi rồi toàn cục (`env:<tên>`), hồ sơ có `stream` (`profile`), cờ cũ đang bật (`provider_toggle`), cuối cùng trực tiếp (`default`). `retained_rules` gồm quy tắc có thể áp dụng cho client. `validation_warnings` nêu tên các quy tắc khớp tuyến, kể cả khi hồ sơ yêu cầu trực tiếp hoặc tắt. Các trần `providers` và `legs` của `NH_SESSION_CONTINUITY` luôn được giữ. Gửi hai trường này trong `configured_policy` trả HTTP 400 hoặc CLI exit 2.

### Validation (fail-fast, `app/main.py` lifespan)

`parse_policy(live_settings.session_continuity_json)` chạy lúc khởi động; profile sai làm **process không start** thay vì hỏng ngầm giữa request.

- Chỉ 4 khoá nhóm: `default`, `clients`, `providers`, `legs`; khoá khác → `Unknown continuity setting`.
- ID phải chính xác: non-empty, không khoảng trắng đầu/cuối, không `*`, `<= 256` ký tự.
- `*_s`: số thực 0..86400; chỉ `transport_margin_s`, `heartbeat_s`, `independent_provider_reserve_s` được bằng 0.
- `max_dispatches`: nếu được đặt, phải là số nguyên dương; mặc định `null` (không giới hạn theo số lượt gửi).
- `independent_provider_reserve_s < first` và `heartbeat_s < min(first, header_deadline_s)`.
- `heartbeat_s` bị **cấm** trong nhóm `default` (`heartbeat_s requires explicit client opt-in`). SSE comment chỉ an toàn khi client đã được xác nhận chịu được frame rỗng.
- Không biết timeout client → `client_idle_timeout_s=null`, trần là `hard_deadline_s`. Muốn bảo vệ client phải khai báo theo client.

### Lượt gửi thực tế (0.8.3, P05)

`RequestBudget` trừ một lượt ngay trước mỗi `client.send`, kể cả khi transport báo lỗi hoặc khi RC11 live gửi lại. Gate chặn, chờ slot và lỗi chuẩn bị trước khi gửi không tiêu lượt. Trần buffered cũ kẹp tổng ở `min(max_dispatches, 1 + max_retries)`. RC11 vẫn tắt khi giữ kết quả.

Khi bảo vệ stream bật, nếu chỉ còn một lượt sau lỗi tạm thời đầu tiên và script cho phép retry, router ưu tiên cùng cặp và báo `insufficient_backup_dispatch` nếu có dự phòng hợp lệ. Sau retry, router giữ lượt cuối cho provider độc lập qua các gate hiện hành (`dispatch_reserve`). Nếu không có dự phòng hợp lệ thì giữ thứ tự dây. Các mốc thời gian vẫn áp dụng độc lập.

`dispatch_count` đếm lần gửi, `same_pair_retry_count` đếm các lần gửi liên tiếp trùng `(leg_id, cred_id)`, `route_change_count` đếm lần đổi cặp. Trường `retry_count` cũ vẫn bằng `max(0, dispatch_count - 1)` để tương thích.

## 5. Adaptive failover (P0.2)

Thứ tự candidate vẫn do chain đã mở rộng quyết định. Guard chỉ được phép **bỏ qua** candidate, không được sắp xếp lại.

```
for cand in selection.candidates:
    cand = guard.eligible_candidate(cand)   # gate + turn limit + cred state
    if cand is None or guard.skip(cand):
        continue
    async with guard.attempt(cand) as attempt:
        dispatch()
```

`RouteGuard.skip` ghi `NH_REQUEST_DEADLINE_PRESSURE` với `skipped_leg_id` và một trong ba lý do sau.

1. `route_loop` khi provider đã bị loại vì route loop có cấu trúc trong request này.
2. `provider_reserve` khi provider chính có dự phòng thời gian hợp lệ và đã hết cửa sổ chính, đã chạm hạn attempt trước hoặc đã gửi ít nhất hai lần với `max_latency[provider] >= window`.
3. `dispatch_reserve` khi stream được bảo vệ chỉ còn một lượt và candidate cùng provider với lần gửi gần nhất còn có provider độc lập đủ điều kiện phía sau.

`has_backup()` chỉ tính provider khác provider đang xét, còn credential dùng được sau gate, không nằm trong `loops` và không vượt qua leg có lệnh dừng do `turn_limit`. Khi issuer bị ghim, guard không dành lượt dựa trên giả định có thể đổi provider.

Ràng buộc:

- Provider khỏe: không thêm dispatch, không đổi thứ tự, không đổi payload byte.
- Retry cùng `(leg_id, cred_id)` trước (Cache-Safe Priority #1); chỉ cooldown key theo ngưỡng hiện hành.
- Không mutate snapshot, template, catalog, credential health vì một request.
- Không đổi model ngoài chain và policy; không bỏ qua capability gate, output/context gate, turn limit, `time_lock`, hook, sub-chain.
- `IssuerFence` ghim issuer của `encrypted_content`. `available_credentials()` ưu tiên key khớp issuer đã xác minh trong tập key đã qua gate của cùng leg; không đổi thứ tự leg hoặc chuyển quyền sở hữu khi key gốc tạm thời không dùng được. Cùng issuer hợp lệ giữ nguyên payload và ciphertext; chỉ chuyển issuer với bản sao độc lập đã qua kiểm tra, không mang ciphertext, tham chiếu từ xa hoặc tool chưa đủ kết quả. Ngoài danh sách replay vẫn chặn nhánh khác issuer, trừ đường cold-resume giới hạn đã cho phép ở §4. Fallback chỉ cứu trường hợp thiếu ciphertext khi toàn bộ lịch sử còn lại hợp lệ. Nếu vẫn không có bản sao hợp lệ và chưa dispatch, `exhausted()` giữ ưu tiên pause `429`, rồi `400 replay_blocked`; không có bảo đảm tự chuyển mọi lỗi này thành lỗi hạ tầng. Đề xuất trường `issuer_lock` và sự kiện `NH_ISSUER_UNAVAILABLE` ở §5.5 của kế hoạch chưa được triển khai trong `0.8.32–0.8.35`.
- Không có provider độc lập hợp lệ → dùng hết ngân sách còn lại theo policy, không bịa đường khác.

## 6. Shared classifier (P0.3)

`classify_evidence(body, http_status=..., message=..., error_class=...)` là **một** nguồn phân loại cho live, buffered, JSON và recovery.

Thứ tự precedence: `auth (401)` → `quota (429)` → `invalid payload thật` → `route loop (502)` → `relay (502)` → `400 relay?502:400` → `timeout (504)` → transport/truncated → `(0, stream_error)`.

Route loop chỉ được nhận khi:

- `error.code == "request_loop_detected"` (field có cấu trúc), **và**
- `http_status` ∈ `{0, 400}`.

Không phụ thuộc hostname, tên provider, message. `type: invalid_request_error` của chính lỗi loop không bị dùng để suy ra invalid payload.

Chi tiết quan trọng:

- Với `http_status >= 500`, phần text tự do **không** tham gia phân loại; chỉ field cấu trúc. Nếu một 5xx chứa chuỗi kiểu `client_not_allowed`, nó vẫn đi script 5xx và **không** phạt key. Denial thật phải có status 4xx cấu trúc.
- Message chứa JSON lỗi nhúng không đổi được status: chỉ field `code/type/status_code/status/http_status` được đọc.
- Loop không phạt credential (`failure_scope=provider`), không phạt key, không áp RC11 (payload không thể sửa để thoát loop) và bỏ qua custom error rules ghi đè.
- Loop có dispatch giới hạn: mỗi provider tối đa một lần thử trong request; nếu không còn tuyến, trả 502 `request_loop_detected` trước khi commit HTTP; nếu đã commit thì phát terminal error của giao thức, không gửi status thứ hai.
- `allow_rc11(status=400, body)` = `True` chỉ khi 400 và **không** phải loop.
- `legacy_pool_mismatch()` giữ đúng hai thông điệp tương thích đã biết (yêu cầu Responses cho tool call; encrypted content không verify/decrypt được) và chỉ dùng cho live.

## 7. Live, Buffered và JSON dùng chung semantics (P0.4)

Trước 0.8.0, `stream_recovery_budget.failure_policy` dùng HTTP status gốc nên deny mọi 4xx, kể cả khi classifier đã xác định `upstream_relay_error`. Hệ quả: live retry rồi fallback thành công, buffered dừng ngay lần đầu, cùng một lỗi.

Sau 0.8.0, quyết định dựa trên evidence, không dựa trên status thô:

```
relay    = st == 400 and not terminal and evidence.relay and kind == 'upstream_relay_error'
denied   = (400 <= st < 500 and not relay) or 400 <= evidence.status < 500
transient = not denied and (relay or terminal 5xx server_error
            or st >= 500 or TimeoutError/httpx.TransportError)
```

Sáu khái niệm được tách rời và không được trộn lại: raw upstream status, semantic classification, retry eligibility, failure scope (request/credential/leg/provider/relay), downstream status, downstream terminal error, commit state.

## 8. Disconnect monitor (P0.5)

Trước 0.8.0 monitor chỉ bật theo cấu hình buffered recovery. Nay `await_proxy_bridge(..., on_disconnect=budget.disconnect)` bọc **mọi** nhánh: live, buffered, JSON, heartbeat, single-flight follower.

- `http.disconnect` trong lúc chờ upstream, retry hay backoff → attempt bị cancel, mọi dispatch tiếp theo dừng, response và async generator đóng, semaphore trả lại.
- Chỉ **một** consumer đọc ASGI `receive`; monitor không tạo consumer thứ hai.
- Disconnect trước headers → `NH_CLIENT_DISCONNECTED_PREHEADER`, một dòng 499, `cancellation_source=downstream_disconnect`; không double-close, không double-log, không double-billing.
- Race "disconnect vs bridge vừa xong" xử lý bằng cách snapshot kết quả trước, chỉ log một lần theo `budget.finished`.
- Phân biệt ba nguồn: user cancel (`downstream_disconnect`), upstream failure (`last_failure`), router deadline (`router_deadline`).

## 9. Heartbeat và commit state (P1.1)

`HeartbeatResponse` chỉ dùng khi `budget.policy.heartbeat_s > 0`, `cli.enabled` và request là stream. Chu kỳ `heartbeat_s`, payload `: keepalive\n\n`.

Bảy trạng thái commit được tách rõ trong budget: HTTP chưa mở → headers đã gửi → chỉ heartbeat → đã có nội dung model → đã có tool call → đã completion → cancelled/failed.

- Heartbeat chỉ mở HTTP và ghi `beats`; không đẩy text/reasoning/tool call/completion giả, không đổi `sequence_number`, không tính là semantic output, không làm hỏng `tap_passthrough`/replay.
- Khi downstream mới chỉ nhận heartbeat, upstream vẫn được đổi tự do.
- Sau khi HTTP đã mở, lỗi biểu diễn bằng terminal error đúng giao thức (`format_terminal_sse_error`), không gửi status thứ hai.
- `budget.finished` → ngắt heartbeat ngay, không đua với log flush cuối.
- P08 ghi nhận headers sau khi ASGI gửi `http.response.start` thành công. Nếu bridge vừa hoàn tất trong lúc gửi headers, bỏ qua comment đang chờ. Chỉ đếm heartbeat sau khi gửi xong comment. Khi HTTP hủy tác vụ đang chạy vì hết hạn gửi, log ghi `504` và `router_deadline`. Client ngắt kết nối khi đang chờ vẫn ghi `499`.
- Hai lớp client cần kiểm chứng: (A) reset timer khi nhận raw chunk, (B) chỉ reset khi parser thấy model event. Deadline management bảo vệ client ở cả hai lớp; heartbeat là tối ưu, không phải cơ chế che timeout.

## 10. Idempotency và single-flight (P1.2)

Chỉ hoạt động khi client tối thiểu có hợp đồng tường minh: header `x-nh-singleflight: 1` và đúng một trong `idempotency-key` / `x-nh-idempotency-key` khớp `[A-Za-z0-9._:~-]{1,128}`. Không có hai header này → request đi đường độc lập bình thường.

- Slot = `sha256(principal[client.id, token_hash, is_internal, key])`; digest phủ `snapshot.version`, `catalog_rev`, method, scheme, server, root_path, path, raw path (hex), query (hex), body bytes và toàn bộ header trừ `x-nh-singleflight`/`x-request-id`/`x-trace-id`, có length framing.
- Không gộp theo `session_id`, `turn_id`, `prefix_hash` hay model.
- Giới hạn theo app: 64 flight, 4 follower, chờ tối đa `min(10s, remaining)`, TTL 30s sau completion, replay tối đa 64 KiB.
- Replay chỉ khi: leader 200, `application/json`, body fully-completed plain text của một trong 4 giao thức (chat `finish_reason=stop`; anthropic `end_turn` một text part; responses `completed` một `output_text`; gemini `finishReason=STOP` một text part) và **không** có tool call, reasoning, `encrypted_content`, `error`, `incomplete_details`.
- Trả 409 `idempotency_conflict` khi cùng key khác payload, `flight_in_progress` khi stream/follower chưa xong, `flight_unavailable` khi hết TTL hoặc danh tính không dùng lại được, 503 `flight_capacity` khi chạm 64.
- Không ghi prompt/nội dung/secret; chỉ giữ bytes replay trong RAM tới hết TTL.
- Waiter cancel không kéo leader; leader lỗi thì `release()` cho mọi follower nhận 409 thay vì treo.

## 11. Buffered recovery hợp nhất (P1.3)

Giữ nguyên contract 0.7.7–0.7.15 và bổ sung: dùng chung `RequestBudget`, retry transient trước khi phát semantic, huỷ hoàn toàn dữ liệu attempt lỗi, chỉ phát output của attempt hoàn thành hợp lệ, sidecar chỉ commit attempt thành công (`StagedSidecar.apply()`), không replay tool từ attempt lỗi, không nhân usage/billing.

- Hard cap = `min(global budget, policy.max_duration_s)`; byte mặc định **256 MiB từ 0.8.36** (8 MiB trước đó), dùng chung `DEFAULT_BUFFER_MAX_BYTES` cho policy/hồ sơ/preview. Policy có `max_bytes` tường minh giữ nguyên; `max_retries` 1 (dispatch tối đa 2) của policy cũ không đổi.
- Byte budget tính cả upstream và output; upstream byte lỗi cũng được tính.
- Đây là cap tài nguyên do router đặt, không thuộc chuẩn giao thức và không đo RAM thực. Không cấp phát trước 256 MiB; RAM chỉ tăng khi dữ liệu đến, gồm cả canonical/sidecar ngoài bộ đếm. Mức mới tạo dư địa cho envelope SSE và retry, chưa chứng minh tải đồng thời cực đại. [Cơ sở](../investigations/cases/INV-20261216-004-cflai-buffer-byte-limit.md#bản-vá-0836--tăng-mặc-định-theo-yêu-cầu-người-dùng).
- `buffer_time_limit`/`buffer_byte_limit`/`buffer_retry_limit` → terminal có kiểm soát, không silently downgrade sang live sau khi đã buffer một phần.
- Buffered không dùng RC11 (`recovery_fn = lambda: None`): 400 invalid thật không được sửa payload.
- Codex OAuth refresh đồng bộ và upstream không hỗ trợ SSE bị từ chối sớm (`buffer_unsupported_credential`, `buffer_requires_upstream_stream`).

## 12. Telemetry (P2)

Mọi event mang: `request_elapsed_ms`, `deadline_remaining_ms`, `provider_reserve_ms`, `attempt_budget_ms`, `retry_count`, `provider_attempt_count`, `category=recovery`, `source=session_continuity`.

Event code:

| Code | Khi nào |
|---|---|
| `NH_REQUEST_DEADLINE_STARTED` | Budget khởi tạo tại ingress |
| `NH_REQUEST_DEADLINE_PRESSURE` | `route_loop` / `provider_reserve` / `attempt_timeout` |
| `NH_REQUEST_DEADLINE_EXHAUSTED` | Hết ngân sách, terminal |
| `NH_PROVIDER_BUDGET_RESERVED` | Mỗi attempt bắt đầu, kèm reserve |
| `NH_PROVIDER_FAILOVER_SELECTED` | Đổi provider giữa hai dispatch |
| `NH_UPSTREAM_ROUTE_LOOP` | Loop có cấu trúc, `failure_scope=provider` |
| `NH_CLIENT_DISCONNECTED_PREHEADER` | Disconnect trước headers |
| `NH_REQUEST_RECOVERY_SUCCEEDED` | `dispatches > 1` và thành công |
| `NH_REQUEST_RECOVERY_EXHAUSTED` | Thất bại sau ≥ 1 dispatch |
| `NH_REQUEST_COMPLETED` | Thành công một dispatch |

`finish(status, mode)` phát **một** event cuối với `first_header_ms`, `first_upstream_byte_ms`, `first_semantic_content_ms`, `downstream_idle_ms`, `heartbeat_count`, `semantic_committed`, `tool_committed`, `completed`, `disconnect_detected_at_ms`, `cancellation_source`, `recovery_outcome` (`success`/`recovered`/`post_commit_failure`/`route_loop`/`no_candidate`/`router_deadline`/`downstream_disconnect`/`cancelled_unknown`/`invalid_payload`/`unassigned_type`/`stream_capacity`/limit code).

Heartbeat **không** ghi một dòng SQLite mỗi lần; chỉ đếm vào `heartbeat_count` để tránh write amplification.

### Kết quả cuối của hồ sơ stream hợp nhất (P08, 0.8.8)

Trong `diagnostic_events`, lọc `source=session_continuity` và đọc `context_json.recovery_outcome` của sự kiện cuối. `finish` bỏ qua lần gọi lặp. `status_code` ở đây là kết quả xử lý của router, có thể khác HTTP 200 đã mở bằng heartbeat.

| `recovery_outcome` | Điều kiện |
|---|---|
| `router_deadline` | Chạm hạn của router. Khi hết hạn request, `cancellation_source=router_deadline`. |
| `buffer_byte_limit` | Tổng byte vượt trần bộ đệm. Lý do này ưu tiên hơn lệnh dừng do tràn bộ đệm. |
| `dispatch_limit` | Ngân sách chặn lần gửi kế tiếp hoặc Error Script chạm trần tổng khi định thử tiếp. |
| `script_stop` | Error Script trả hành động `stop` trước commit, kể cả khi chỉ còn đúng một lượt hoặc classifier buộc dừng. Xem `last_failure` để biết loại lỗi. |
| `post_commit_failure` | Stream trực tiếp đã phát nội dung rồi gặp lỗi upstream. |

Hồ sơ mới đang bật bỏ thông báo lỗi tự do khỏi `request_logs.final_error_message` và `request_attempts.error_message`, kể cả khi thử lại thành công. Giữ lớp lỗi, mã lỗi và hành động để đối chiếu. [Kiểm thử SQLite](../../tests/integration/test_unified_recovery_telemetry.py) và [kiểm thử ASGI](../../tests/integration/test_unified_recovery_http.py) dùng dữ liệu giả lập.

Phân biệt được: provider timeout, provider relay failure, client idle timeout (khi có evidence), client disconnect chưa rõ nguyên nhân (`499` không source → `cancelled_unknown`), router chủ động hủy, hết candidate, hết retry budget, buffer limit, post-commit stream failure.

## 13. Vận hành

Bật/tắt không cần sửa code:

```powershell
$env:NH_SESSION_CONTINUITY = '{"default":{"client_idle_timeout_s":300,"first_content_deadline_s":285,"transport_margin_s":15,"independent_provider_reserve_s":75}}'
```

Trên 0.8.1, ưu tiên **Clients → Bảo vệ phiên → Tắt riêng → Lưu** để tắt ngay cho request mới. **Khôi phục kế thừa** có thể bật lại theo môi trường. Đổi môi trường của shell không thay đổi daemon đang chạy hoặc xóa override đã lưu.

Rollout có kiểm soát:

1. **Canary theo client:** chỉ đặt profile trong `clients["cli-xxx"]`, `default` giữ mặc định.
2. Theo dõi `recovery_outcome`, `NH_REQUEST_DEADLINE_PRESSURE`, tỉ lệ `499`/`504`, `heartbeat_count`, và `provider_attempt_count` trên request VISION dài.
3. Bật `heartbeat_s` **sau** khi xác nhận client chịu được SSE comment (bắt đầu 15–30s, cần chứng cứ phía client).
4. Bật `independent_provider_reserve_s` chỉ khi routing template thực sự có provider khác domain; nếu không, guard chỉ tốn chỗ.
5. Buffered recovery: giữ opt-in; nếu bật, đặt theo provider cụ thể trước.

Để hoàn tác, lưu lại profile cũ hoặc khôi phục kế thừa. Cấu hình buffered quản lý riêng. Xem [hướng dẫn vận hành](../guides/OPERATIONS.md) trước khi hạ phiên bản.

## 14. Giới hạn còn tồn tại

- Client đã nhận **semantic output** rồi mới đứt: không retry mù, không ghép câu trả lời; chỉ terminal error đúng giao thức. Đây là giới hạn thiết kế, không phải lỗi.
- Client đã **đóng kết nối**: router dọn tài nguyên và dừng; không thể cứu lượt đã bị harness bỏ.
- Tất cả provider hợp lệ cùng hỏng: hết ngân sách → một lỗi hạ tầng; không cam kết thành công.
- Single-flight chỉ hiệu lực khi client gửi idempotency key tường minh; client không có contract thì vẫn có thể tạo hai request chồng.
- Replay ở mục này (single-flight) chỉ cho body text-only JSON đã hoàn thành; tool call/reasoning/stream trả 409 để tránh phát trùng tool. Khác với replay lịch sử Responses ở đầu tài liệu (0.8.32), vốn dựng lại lịch sử độc lập khi chuyển issuer và có thể hạ cấp bỏ reasoning thiếu ciphertext cho client opt-in.
- Replay độc lập, gồm cả cold-resume hạ cấp, bỏ item `reasoning` khỏi lịch sử gửi upstream nên không bảo toàn đầy đủ tín hiệu suy luận/cache của tuyến cũ. Cùng issuer hợp lệ vẫn giữ nguyên bản gốc. Chỉ bật fallback theo client khi chấp nhận đánh đổi này và theo dõi `NH_REPLAY_DEGRADED`; tác động chất lượng với session dài chưa được đo live.
- Reserve dựa trên latency quan sát trong **cùng request**; chưa dùng latency history theo provider/model/request type (đã đánh giá, chưa triển khai).
- Cảnh báo dự phòng sử dụng các dây đã gán và trạng thái tĩnh. Chỉ tại thời điểm request mới biết đầy đủ gate, issuer và tình trạng credential.
- Toàn bộ kiểm chứng là **offline** (fake clock, `httpx.MockTransport`, ASGI fixture, SQLite `tmp_path`). Chưa rollout, chưa live verify, chưa có client receipt thật cho RL 39990.

## 15. Kiểm chứng baseline 0.8.0

Lệnh:

```powershell
python.exe -m pytest -q tests/integration/test_continuity_incident.py
python.exe -m pytest -q tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/
```

| Nhóm | File | Số case |
|---|---|---|
| Incident A01–A10 | `tests/integration/test_continuity_incident.py` | 5 (16 assertion groups) |
| Deadline | `tests/integration/test_continuity_deadline.py` | 3 |
| Classifier | `tests/atoms/test_L2_error_script_evidence.py` | 4 fn / 22 case |
| Relay parity | `tests/integration/test_continuity_relay.py` | 3 (18 case) |
| Stream integrity | `test_L3_stream_progress.py` 5 · `test_L3_stream_post_byte_outcome.py` · `test_L3_sse_event_hub.py` | — |
| Routing/cache | `test_L3_continuity_route.py` 2/4 · `test_L2_continuity_policy.py` 2/12 · `test_L2_session_continuity.py` 4/4 | — |
| Lifecycle/disconnect | `tests/integration/test_continuity_http.py` 4 · `test_L4b_http_proxy_response.py` 3 · `test_L4b_http_proxy_heartbeat.py` 6 | — |
| Idempotency | `test_L4b_http_flight_policy.py` 7/38 · `test_L4b_http_singleflight.py` 8/10 · `tests/integration/test_continuity_flight.py` 5 | — |
| Protocol 4×4 | `tests/integration/test_continuity_protocol.py` | 5 fn / 57 scenario |
| Issuer fence | `test_L3_issuer_fence.py` | 3/7 |

Chi tiết trước/sau và số đo: [CONTINUITY-INCIDENT](CONTINUITY-INCIDENT.md). Ba vòng audit, lỗi tìm được và baseline B10: [CONTINUITY-AUDIT](CONTINUITY-AUDIT.md). Kết quả suite đầy đủ ghi trong [CHANGELOG](../../CHANGELOG.md#080--2026-12-13).
