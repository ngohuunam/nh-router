# INV-20261211-004 — XING-9 lỗi transient sau text: Harness interruption và phương án buffered recovery

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261211-004` |
| **Ngày xảy ra / điều tra** | `2026-12-11`; request bắt đầu `14:41:43.865Z`, kết thúc `14:42:11.037Z` (`21:41:43.865–21:42:11.037 +07:00`) |
| **Request chính** | `req-7cff07436cc64a4792582ecd8eee3655` (`RL35353`, `ATT42743`, diagnostics `97645..97650`) |
| **Chuỗi liên quan** | Snapshot cutoff `request_logs.id=35360`: 10 trước + 2 sau cùng session/leg; session 40 request, 38 success / 2 lỗi |
| **Session / Turn** | `457e0898-bcb3-4596-af21-7ec223d59606` / `turn_2_0f9a1bf3` |
| **Client / Template / Leg / Provider** | `cli-zcode` / `tpl-zcode` / `XING-9` / `prov-xingchi-api`, model `gpt-6.1-sol`, Responses → Responses |
| **Mã lỗi / Cảnh báo** | `502 stream_error`, `upstream_error`, `Upstream service temporarily unavailable`; warning/drift `0/0` |
| **Phiên bản / config** | Source hiện tại `0.7.14`; request `config_version=56`. Không dùng source version để suy exact revision của process lịch sử |
| **Phán quyết** | `UPSTREAM_PROXY_RELAY_DRIFT` (terminal lỗi upstream, chưa chốt nguyên nhân bên trong relay) + `EXPECTED_ROUTING_BEHAVIOR` (live đã commit thì stop) |
| **Agent điều tra** | ZCode (`new-provider-4/default`), hỗ trợ đối soát source/receipt bởi hai general-purpose subagent trong cùng phiên |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Upstream đã mở SSE, phát một text delta rồi kết thúc bằng `response.failed / upstream_error`. Request kéo dài **27.153859s**, không phải ca timeout khoảng 330s trong `INV-20261211-002/003`. Shield tap=true đã commit lúc `14:42:01.586Z` vì `response.output_text.delta` (`non_holdable`), trước lỗi **9.451s**. Tăng cap giữ prelude không cứu được lỗi sau nội dung này.

Wire có 9 event, sequence/schema không anomaly; `NH_WIRE_TRACE ok=true` mô tả cấu trúc hợp lệ, không biến terminal failure thành success. Không có usage; cache target là **N/A**, không phải 0%. Router ghi đúng một attempt, action `stop` sau commit.

Có hướng che lỗi transient khỏi Harness: giữ nội dung/tool của một attempt đến completion, bỏ attempt lỗi rồi gửi lại cùng request trên cùng key/leg trước khi phát output. Đánh đổi là thời gian chờ trước output; cần budget đủ, nghiệm thu client thật và không thể bảo đảm thành công khi upstream lỗi liên tục. Chi tiết cơ chế, receipt và kiểm chứng tại §4/§6/§9.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Từ PowerShell; chỉ đọc, không gọi lại upstream:

```powershell
Set-Location D:\Code\nh-router
C:\Python314\python.exe -B -m app.cli --json logs trace req-7cff07436cc64a4792582ecd8eee3655
C:\Python314\python.exe -B -m app.cli --json logs diagnostics --request-id req-7cff07436cc64a4792582ecd8eee3655
```

Truy vấn snapshot chuỗi lân cận từ bất kỳ cwd; `-I` và URI `mode=ro`, không đọc prompt hoặc secret:

```powershell
@'
import sqlite3, json
c = sqlite3.connect('file:D:/Code/nh-router/data/nh_router.db?mode=ro', uri=True)
c.row_factory = sqlite3.Row
sid = '457e0898-bcb3-4596-af21-7ec223d59606'
cols = ('id,request_id,turn_id,leg_id,status_code,input_tokens,cached_tokens,'
        'round(100.0*cached_tokens/nullif(input_tokens,0),3) cache_pct,'
        'round(latency_ms/1000,3) latency_s,key_fingerprint,prefix_hash,provider_request_id')
for op, order in [('<', 'desc'), ('>', 'asc')]:
    q = (f'select {cols} from request_logs where session_id=? and leg_id=? '
         f'and id{op}35353 and id<=35360 order by id {order} limit 10')
    print(json.dumps([dict(r) for r in c.execute(q, (sid, 'XING-9'))]))
c.close()
'@ | C:\Python314\python.exe -I -
```

Nếu DB chỉ còn retention ngắn hoặc thiếu request thì dừng suy luận từ số 0, đọc hồ sơ này như snapshot lịch sử. Không replay payload thật để kiểm chứng nếu chưa được phép gửi request tính phí.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1. Target và timeline

| UTC ngày 2026-12-11 | Quan sát |
|---|---|
| `14:41:43.865` | Inbound VISION; session từ `x-session-id`, 11 tools |
| `14:41:43.884` / `.935` | Metadata `client_req` / `upstream_req`; cùng 1 ảnh |
| `14:42:01.586` | Shield commit `non_holdable`, tap=true; giữ 4 frames / 979B, xả 5 frames / 1179B, trigger text delta |
| `14:42:11.037` | `response.failed`; tổng request 27.153859s, attempt 27.060151s; một attempt, không retry sau commit |

Timeline upstream đầy đủ: `response.created` → `response.in_progress` → `response.output_item.added` → `response.content_part.added` → `response.output_text.delta` → `response.output_text.done` → `response.content_part.done` → `response.output_item.done` → `response.failed`. Một output item đã done không có nghĩa toàn response completed.

Target provider request IDs: `21e66f7aabdb0e3f2f21e0cd33bd5d5b, b99c70c1-69f7-47ff-9553-252eac77f5a4`. Client request ID trống. Không có native timeout hoặc sequence warning trong trace này.

### 3.2. Chuỗi cùng session và XING-9

Tất cả các dòng bên dưới cùng key fingerprint `19c6748f22393f80`, prefix `eb6e8b99ea1725ff4d5a6ad00984f360`. Mười request trước thuộc turn2 như target; RL35354/35358 thuộc `turn_3_bf29fef7`, không chứng minh recovery trong cùng turn. Target không có usage. Provider request IDs đã được đối chiếu trong query ở §2, thay đổi giữa các request. Fingerprint/prefix giống nhau không chứng minh toàn payload hoặc pool upstream giống nhau.

| RL | HTTP | Duration (s) | Input | Cached | Cache (%) |
|---|---|---:|---:|---:|---:|
| 35343 | 200 | 24.680 | 149449 | 3584 | 2.398 |
| 35344 | 200 | 43.656 | 150246 | 3584 | 2.385 |
| 35345 | 200 | 42.269 | 132176 | 0 | 0.000 |
| 35346 | 200 | 51.336 | 136639 | 3584 | 2.623 |
| 35347 | 200 | 28.255 | 137661 | 120466 | 87.509 |
| 35348 | 200 | 33.632 | 137890 | 13202 | 9.574 |
| 35349 | 200 | 145.542 | 137227 | 3584 | 2.612 |
| 35350 | 200 | 33.942 | 137633 | 120466 | 87.527 |
| 35351 | 200 | 81.193 | 137693 | 120466 | 87.489 |
| 35352 | 200 | 53.159 | 138020 | 3584 | 2.597 |
| **35353** | **502** | **27.154** | **N/A** | **N/A** | **N/A** |
| 35354 | 200 | 49.472 | 161095 | 0 | 0.000 |
| 35358 | 200 | 58.268 | 162163 | 3584 | 2.210 |

Cutoff35360 chỉ có **2** request sau cùng session/leg, không giả ghi 5/10 request chưa tồn tại. Snapshot session tổng 40 VISION: 38 success / 2 lỗi (RL35336 và35353). Cả hai lỗi có cùng 9-event timeline và commit tại text; RL35336 kéo dài27.726s. Session có40 `NH_STREAM_PRECOMMIT_COMMITTED`,40 `NH_WIRE_TRACE`,120 VISION metadata events; không có WARNING/ERROR diagnostics. Các success trước/sau có usage và terminal, không có sequence anomaly trong mẫu đã đối chiếu.

Trong cửa sổ24h kết thúc tại target và cutoff35360, DB có **5** request cùng message lỗi trên XING-9: RL35205/35268/35291 là TEXT_TOOL ở session khác, RL35336/35353 là VISION. Đây là thống kê exact message, không phải mọi lỗi transient hoặc tỷ lệ lỗi toàn provider. Chưa đủ bằng chứng khẳng định lỗi chỉ do Vision, payload lớn hoặc ảnh sai.

### 3.3. VISION và ngân sách

Cả inbound/client_req/upstream_req ghi **1 ảnh PNG377×374**, decoded estimate **38,958B**, source `data_url`, location `user`, scan không truncated. Không có ảnh lịch sử/tool-result trong target. Text observed451872 trước và451876 sau translation; wire item counts281→279. Không đọc payload nên không kết luận vì sao có biến đổi item/text này; ảnh được telemetry quan sát nguyên số lượng/kích thước/bytes estimate.

Routing estimate132574 tokens, requested max output218000, catalog max_context/allow_context/allow_output512000. Đây là estimate/giới hạn catalog, không phải usage hoặc giới hạn vendor đã xác minh. Không sửa context/output hay cắt ảnh dựa trên các số này.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

Phạm vi đã đối soát gồm router live/buffered, protocol-bridge tap/replay và receipt ZCode. Graphify không có tool khả dụng trong session; dùng file/path từ hợp đồng repo và tìm kiếm văn bản làm fallback. Không sửa source hoặc thêm warning ignore.

| File nguồn (đường dẫn từ repo tương ứng) | Cơ chế đã kiểm tra |
|---|---|
| `D:/Code/nh-router/app/config.py:110` | Default policy `[]`: live; buffered cap8MiB, tổng deadline120s,1additional dispatch |
| `app/atoms/L2_domain/stream_recovery_policy/atom.py:16` | Chọn policy theo phạm vi, giới hạn ngân sách |
| `app/atoms/L3_protocol_bridge/stream_recovery_budget/atom.py:27` | Deadline/bytes/dispatches cộng dồn cả request; same-pair retry trước next-leg |
| `app/atoms/L3_protocol_bridge/stream_and_response_bridge/atom.py:138` | Chọn nhánh buffered theo policy |
| `app/atoms/L3_protocol_bridge/stream_buffered_recovery/atom.py:43` | Nhận terminal502; stage output tới success, không commit sidecar/turn của failed attempt |
| `app/atoms/L3_protocol_bridge/stream_live_sse/atom.py:95` | Live đã commit phát một lỗi chuẩn hóa, không retry mạng |
| `app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py:94` | Text thật không holdable; cap16chunks/4096B không giải quyết failure sau text |
| `D:/Code/protocol-bridge/src/protocol_bridge/__init__.py:402` | Quyết định tap/replay theo protocol/alias map thực tế |
| `D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py:430` | Parse/observe cả2mode, không completion giả, sidecar chỉ commit khi success |
| `D:/Code/protocol-bridge/src/protocol_bridge/stream_responses.py:217` | Trích terminal `response.failed` độc lập với sequence anomaly |

Gateway tiền lệ tồn tại ở `D:/Code/customization/stream-recovery-gateway/gateway.py`: default1200s mỗi attempt,2MiB RAM spool/64MiB cap,backoff1..30s,không attempt cap. Raw `upstream_error` vớiHTTP200 **không** thuộc `TRANSIENT_CODES`; trong topology gateway→router, gateway nhận terminal đã chuẩn hóa `server_error` thì mới khớp nhánh retry (`:234`). Loop cùng bytes tại`:330`. Không lấy gateway này làm bằng chứng exact raw-upstream failure được nhận, cũng không khuyến nghị sao chép retry vô hạn làm default router.

`NH_WIRE_TRACE.client_res` là output tại translator, không phải biên nhận socket/SDK. Receipt ZCode4.2.0 đối chiếu trong `C:/Users/ngohu/.zcode/cli/log/zcode-2026-12-11.jsonl:27133`: internal request `d88ae0b5-45b5-48df-9885-54ccebfaa8e4`, query `01a2657f-e343-79d1-9c8e-b5ecbecf6cad`, client turn `turn_1e66b888-f9ed-49b3-b3c2-46350f9592fc`. Correlation qua cùng session UUID và cửa sổ thời gian; client log không có exact router request ID nên không gọi đây là direct request-ID join.

- Dòng27135 fetch bắt đầu14:41:43.754Z; dòng27137 nhận HTTP200 headers14:42:01.588Z; dòng27138–39 nhận text14:42:01.591Z, khớp shield commit.
- Dòng27140 SDK fail14:42:12.078Z, duration28409ms, `baseURL=http://127.0.0.1:8000/v1`, attempt1, maxRetries10/maxAttempts11, `retryable=false`, `textDeltaChars=1`, reasoning0/tools0, `ProviderBusinessError`.
- Dòng27143 `canRetry=false`; dòng27146 persist `turn_error` seq2274; dòng27147 `turn.failed` lúc14:42:12.186Z, `providerCode=server_error`, responseStatus200.
- Query không có trường `streamRecoveryRetryNumber`, `streamRecoveryMaxRetries`, `streamRecoveryFromRequestId` và không có dispatch sau lỗi trong cùng query. **Không có outer recovery được ghi nhận**, số outer retry/max thực không biết; không nói đã exhausted10/10. `emittedRetryBoundaryEvent=true` chỉ là telemetry, không phải dispatch.
- Query/client turn khác bắt đầu14:42:22.943Z (dòng27158), hoàn tất first call14:43:15.678Z (dòng27245). RL35354 một mình không chứng minh automatic recovery của target.

TCP kiểm lúc14:45:24.427793Z:8000 nhận kết nối,8001 timeout2s; chỉ chứng minh trạng thái lúc kiểm, không chứng minh8001 đã down lúc request lỗi. Provider config hiện tại sanitized cũng trỏ `new-provider-4`, `openai-responses`, `8000/v1`. Desktop4.2.0 xác nhận qua package.json trong `C:/Users/ngohu/AppData/Local/Programs/ZCode/resources/app.asar` và `C:/Users/ngohu/.zcode/v2/logs/2026-12-11.log:23260`. Không sửa config hay giải mã secret.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI cần tránh | Sự thật ĐÚNG của snapshot này |
|---|---|
| Giải pháp chỉ dành cho ZCode AND XING-9 | Đã đề xuất SAI phạm vi quá hẹp; ID chỉ là mẫu điều tra. Recovery phải ở lớp shared cho các client/leg được hỗ trợ; scope nhỏ chỉ phục vụ canary/override. Validator hiện chưa cho policy global, đây là khoảng thiếu cần sửa |
| 240s/8MiB là budget chung đủ mọi ca | Chỉ là ứng viên từ mẫu27s;240s không chứa nổi failure330s đã có,8MiB chưa sizing toàn hệ thống |
| Đây là lỗi330s do timeout cấu hình | Target lỗi27.154s; upstream gửi terminal `upstream_error` |
| Không warning, wire ok thì response đã thành công | SSE/schema hợp lệ nhưng terminal là `response.failed` |
| Tăng4096B shield hoặc giữ thêm prelude sẽ cứu | Commit do text delta `non_holdable`, không do cap |
| Đổi `stream_error=retry` sẽ nối được stream đã phát | Sau commit không thể replay an toàn vào cùng stream đã lộ text/tool |
| Có ảnh thì ảnh gây lỗi | 1 ảnh được giữ3stage; exact message còn có ở3TEXT_TOOL request |
| Input/cache0 trên target là cache miss0% | Target không có usage; phải ghi N/A |
| Same key/prefix bảo đảm cache cao hoặc payload giống hệt | Success dao động0–87.527%; chưa chốt nguyên nhân bên trong pool/cache |
| Request sau200 chứng minh Harness tự recovery | Phải có receipt client và correlation; DB chỉ chứng minh request sau thành công |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Đính chính phạm vi theo phản hồi người dùng ngày2026-12-11:** đề xuất ban đầu bó vào `cli-zcode` AND `XING-9` là quá hẹp. Hai ID mô tả request điều tra, không phải điều kiện phát sinh lỗi hoặc phạm vi giải pháp. Cơ chế upstream lỗi sau khi phát text/reasoning/tool có thể ảnh hưởng mọi client và leg. Kho hồ sơ đã có XING-2/XING-5/td-1 và các receipt SDK khác; không cần mỗi client/provider gặp lại lỗi mới được bảo vệ. Canary nhỏ là cách kiểm chứng rollout, không phải giới hạn của cơ chế recovery.

**Khuyến nghị làm ngay:** xử lý recovery tại lớp stream dùng chung của router, có lựa chọn phạm vi toàn cục cho các request streaming được hỗ trợ; không bắt buộc client/leg IDs. Giữ text/tool/sidecar đến completion, retry khi shared classifier xác nhận transient, giữ URL/headers/body/key/leg ở same-pair retry rồi xét fallback theo gate và budget. Auth/quota/policy/invalid-request vẫn dừng theo phân loại; không biến mọi lỗi thành retry. Scope theo client/leg chỉ nên là override hoặc canary khi triển khai.

**Khoảng thiếu trong source hiện tại:** `app/atoms/L2_domain/stream_recovery_policy/atom.py:36` từ chối policy không có cả hai danh sách; `:30` chặn wildcard. Selector tại`:71` vốn coi danh sách rỗng là không hạn chế theo chiều đó, nhưng validator không cho cả hai rỗng. Vì vậy không có cấu hình global hợp lệ hiện tại; xóa hai scope hoặc ghi `*` sẽ bị từ chối. Muốn giải pháp chung cần mở phạm vi global có chủ đích trong policy/parser/selection, cập nhật callers/tests/docs và kiểm chứng đường shared tap/replay cùng các giao thức hỗ trợ. Chưa sửa source hoặc tự bật toàn cục trong phiên điều tra.

Budget là vấn đề độc lập với tên client/provider:

- `240s` tổng chỉ là ứng viên tính từ failure27.154s + success145.542s =172.696s, không phải default chung đã nghiệm thu. Nó không chứa nổi một failure330s đã quan sát trong hồ sơ khác. Deadline chung phải chứa thời gian attempt thất bại + retry + cleanup, đồng thời phù hợp client/proxy deadline.
- `max_retries=1` cho **2dispatches tổng**, retry cùng pair một lần, zero retry delay; không còn dispatch để fallback. Muốn dành thêm gated fallback phải cấu hình ít nhất2additional dispatches và nghiệm thu chi phí/deadline riêng.
- `8388608B` là tổng upstream+translated SSE bytes cộng dồn các attempts, không phải input tokens. Tổng wire bytes target chưa xác minh;8MiB chưa phải sizing chung cho mọi response/concurrency.
- Buffered hiện chờ trước headers, không heartbeat (`docs/backend/STREAM-RECOVERY.md:43`, `app/atoms/L4b_http/http_proxy_wait/atom.py:18`); deadline từng client/proxy phải được nghiệm thu. Đường Codex OAuth và leg buộc upstream non-stream hiện chưa được buffered hỗ trợ, cần IO hủy được/nghiệm thu riêng thay vì tuyên bố đã bao phủ mọi target.

Không cần sửa classifier/shield cho exact error này: shared terminal classifier đã nhận transient. Cần phân biệt việc cơ chế dùng chung đã có với việc policy global và mọi đường IO/client đã được hỗ trợ/nghiệm thu.

**Tùy chọn tối ưu:** gateway loopback có completion buffering là phương án khác nếu cần giữ nguyên router policy. Phải xác minh gateway đang chạy, endpoint client thực đi qua gateway và cache identity xuyên cả router; không lấy một hồ sơ rollout cũ làm trạng thái hiện tại. Chỉ chọn một lớp sở hữu retry để tránh nhân số attempts. Nếu muốn giữ text hiện ngay, cần thay đổi recovery ở Harness sau partial output và kiểm chứng chống lặp text/tool/side effect; đây là phạm vi riêng, chưa triển khai.

**Giữ nguyên theo thiết kế:** không xoay/hạ key sau lỗi đơn lẻ, không failover sau khi text đã lộ, không đổi payload/context/ảnh hay bỏ warning để che lỗi. Trong cả tap=false/true, giữ raw/translated output của attempt đến success mới có thể retry kín; đổi mã lỗi hoặc tăng retry count riêng lẻ không đủ. Giữ Cache-Safe Priority #1: cùng `(leg_id, cred_id)` là lựa chọn đầu tiên; fallback chỉ sau retry và gate hiện có.

Đã thực hiện: đọc CLI trace/diagnostics và SQLite URI `mode=ro`, so chuỗi/cache/timeline/VISION, đối soát source và receipt client, lưu hồ sơ + INDEX/SPEC/CHANGELOG. Không sửa catalog/DB live, source, Harness, endpoint hoặc restart/reload process; không gửi upstream request tính phí. Chi tiết kiểm chứng cuối ở §9.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Dừng rollout nếu buffered làm lộ content/tool/sidecar của attempt thất bại, trả completion giả, đổi request bytes/key/leg ở same-pair retry hoặc vẫn chạy nền sau cancel.
- Dừng nếu client hết deadline trước retry, response vượt cap, deadline/attempts không còn hữu hạn hoặc hai tầng retry nhân số dispatch ngoài dự kiến.
- Mở lại bug router/bridge nếu upstream có completion thành công nhưng router/Harness mất nó; cần receipt downstream độc lập với translator trace.
- Nếu lỗi thành hệ thống lặp lại, áp dụng guard/cooldown theo ngưỡng hiện có, không suy cooldown từ một lỗi này.
- Dừng truy vấn nếu DB hỏng, chỉ mở được chế độ ghi hoặc xuất hiện secret chưa redaction; không giải mã key để điều tra.

## 8. Chưa làm / Chưa verify

- Chưa chốt nguyên nhân nội bộ nhà cung cấp: capacity, relay/pool, model worker hoặc quan hệ với context/cache; thông điệp upstream chỉ nói tạm không sẵn sàng.
- Chưa chứng minh retry target thật sẽ thành công, chưa canary tính phí hoặc nghiệm thu Harness end-to-end với buffered policy.
- Chưa rollout/reload/restart hay đổi endpoint/cấu hình live. Tăng thời gian chờ và buffer có thể làm UX chậm, chạm client watchdog hoặc tốn thêm hạn mức retry.
- Chưa kiểm trên thiết bị/OS khác; lỗi thuộc đường stream backend dùng chung, không có bản vá UI/native riêng trong phiên này.

## 9. Bằng chứng kiểm chứng và receipt

Các phép kiểm sau được thực hiện offline trong phiên điều tra ngày2026-12-11, không gửi HTTP upstream thật. Source/test fixture không sửa. Agent hỗ trợ cơ chế stream báo kết quả; coordinator chạy riêng design-spec.

| Phép kiểm | Kết quả thực đo |
|---|---|
| Terminal classifier + recovery budget + policy + integration contract | **144 passed,12.12s** |
| Probe exact code/message, tap/replay × live/buffered, terminal sequence đơn điệu | **4/4 passed,1.226s** |
| protocol-bridge matrix/observer/translator/sidecar focused | **20 passed,7deselected,1.65s** |
| Acceptance dựa trên contract, thay exact message và sequence đơn điệu trong memory | **6 passed,46deselected,2.93s**;1 `PytestAssertRewriteWarning` vì anyio đã import, không phải failure |
| `tests/test_design_spec.py` sau thêm case/INDEX/SPEC/CHANGELOG | **15 passed,1.62s** |
| `git diff --check` | Exit0 |

Probe4case dùng120 text deltas trước failure (stress boundary, không phải replay9events nguyên bản của target); capture translator thực xác nhận tap/replay. Live mỗi mode:1dispatch,1error,0completion. Buffered mỗi mode:2dispatches,failed content/tool/sidecar không lộ,0error,1completion; URL/all headers/body/key/leg bằng nhau giữa2attempt, mọi stream đóng, chỉ1successful turn, upstream anomalies0. Probe đầu tiên dừng ở assertion setup text-first vì prelude fixture đầy hơn dự kiến; đã thu gọn fixture trong memory rồi probe đạt4/4, không đổi production. Sáu acceptance cases tái lập dùng wrapper trong memory trên fixture hiện có để bỏ prelude thừa, đổi exact message và renumber sequence; không tạo test/source mới. Các phép kiểm này chứng minh cơ chế trên synthetic input, không chứng minh endpoint/client live đã dùng policy.

Lệnh focused có thể chạy lại từ Git Bash (không cần request thật):

```bash
PYTHONDONTWRITEBYTECODE=1 C:/Python314/python.exe -B -m pytest -p no:cacheprovider -q D:/Code/nh-router/tests/atoms/test_L3_stream_terminal_error.py D:/Code/nh-router/tests/atoms/test_L3_stream_recovery_budget.py D:/Code/nh-router/tests/atoms/test_L2_stream_recovery_policy.py D:/Code/nh-router/tests/integration/test_stream_recovery_contract.py --tb=short
PYTHONDONTWRITEBYTECODE=1 C:/Python314/python.exe -B -m pytest -p no:cacheprovider -q D:/Code/protocol-bridge/tests/test_stream_matrix_4x4.py D:/Code/protocol-bridge/tests/test_wire_trace.py D:/Code/protocol-bridge/tests/test_turn_state_and_sidecar.py -k 'full_stream_matrix_4x4 or stream_wire_observer or base_stream_translator or plan_recovery_and_base_stream_translator' --tb=short
PYTHONDONTWRITEBYTECODE=1 C:/Python314/python.exe -B -m pytest -p no:cacheprovider -q D:/Code/nh-router/tests/test_design_spec.py
```

Receipt ZCode ở §4 là bằng chứng client lịch sử; rollout model-io của target không còn giữ khi đọc, record tái xuất sau đó thuộc request14:47:36–14:47:52. Chưa kiểm exact payload target từ rollout. Các baseline trong `INV-20261210-001`, `INV-20261211-002/003` và CHANGELOG0.7.14 là tiền lệ, không được tính thay bằng chứng target này. Không chạy full suite, không commit/push.

## 10. Hậu kỳ — opt-in theo provider (`0.7.15`, 2026-12-11)

Cùng ngày, sau hồ sơ này, nguồn được bổ sung **opt-in theo provider** thay vì chỉ policy môi trường theo client/leg: `providers.extra.buffered_stream_recovery` (boolean strict, mặc định tắt) đặt qua Web UI, `nhctl provider add|update --buffered-stream-recovery|--no-buffered-stream-recovery` hoặc API. Khi không có policy `NH_STREAM_RECOVERY_POLICIES` nào khớp, provider của candidate streaming đầu tiên đủ điều kiện có `true` sẽ dùng buffered recovery với budget mặc định **8 MiB / 120 giây / 1 lượt gọi thêm**. Hợp đồng: [STREAM-RECOVERY §2.1](../../backend/STREAM-RECOVERY.md#21-provider-level-opt-in-0715); kiểm chứng: [CHANGELOG 0.7.15](../../../CHANGELOG.md#0715--2026-12-11).

Điều này **không** đóng mục "khoảng thiếu" ở §6: vẫn chưa có global policy, validator vẫn bắt ít nhất một scope. Những điều sau cần nhớ trước khi bật:

- **Nhận định SAI:** toggle mặc định là đủ cho XING-9. **Sự thật ĐÚNG:** deadline 120 giây là tổng cho mọi attempt; trong 12 lượt thành công quanh target (bảng §3.2) có `RL35349` kéo dài `145.542s`, sẽ bị dừng với `buffer_time_limit` thay vì trả kết quả. Ca timeout ~330s ở `INV-20261211-002/003` cũng nằm ngoài budget. Muốn budget khác phải dùng policy môi trường (được ưu tiên hơn toggle).
- Mất streaming: không có nội dung nào trước completion; không heartbeat khi chờ headers, nên client/proxy có timeout chờ headers ngắn sẽ tự ngắt.
- `max_retries=1`: attempt đầu + same-pair retry dùng hết lượt gọi, không còn lượt cho fallback; auth/quota/invalid dừng theo hợp đồng, không chạy error script của leg.
- Codex OAuth và leg buộc upstream non-stream bị từ chối `400`, không quay về live.

Chưa verify ở `0.7.15`: upstream/ZCode thật, rollout/restart, việc client tự retry trên lỗi HTTP trả về trước headers. Toàn bộ bằng chứng `0.7.15` là offline; không đổi catalog/DB live.
