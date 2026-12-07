# INV-20261207-001 — XING-2 trả lỗi SSE sau prelude lớn làm shield commit sớm

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261207-001` |
| **Ngày xảy ra / điều tra** | Attempt bắt đầu `2026-12-07T03:05:41.623Z`, kết thúc request `03:06:17.069Z` (`10:06:17.069 +07:00`); điều tra `2026-12-07` |
| **Request chính** | `req-49968ebd951f47719ce22133b686e0e0` · `RL 26718` · `ATT 32242` · diagnostics `69779..69782` |
| **Chuỗi liên quan** | 10 trước + 8 sau cùng session/leg, `RL 26702..26731`; session chốt `id <= 26731`, tần suất toàn DB chốt `request_log_id <= 26749` |
| **Session / Turn** | `c5709cda-94f8-4eb4-84b6-004cc0948dd3` / `turn_2_ed5b9fff`; request kế tiếp thuộc `turn_3_0f9a1bf3` |
| **Client / Template / Leg / Provider** | `cli-zcode` / `tpl-code-auditor` / `XING-2` / `prov-xingchi-api` / `gpt-6.1-sol` |
| **Giao thức / Routing** | `openai_responses → openai_responses`, live `tap_mode=true`, routing snapshot `47` |
| **Mã lỗi / Cảnh báo** | Final log `502 stream_error`, `upstream_stream_read_error`, `Upstream response stream was interrupted`; `NH_WIRE_ANOMALY`, sequence lùi `0 <= 2`; warning riêng `sidecar_issuer_mismatch` |
| **Phiên bản đối chiếu** | Source working tree `0.7.7`, HEAD `e0b94c5` (`0.7.6`); `/health` được đọc trong phiên điều tra `2026-12-07` trả `status=ok, version=0.7.7`. Không có receipt build/process tại thời điểm request lỗi; không suy exact revision/config đang chạy từ version string |
| **Phán quyết** | `UPSTREAM_PROXY_RELAY_DRIFT` (`KEEP_WARNING`): immediate upstream gửi terminal lỗi thật và sequence lùi; router live mất khả năng phục hồi trước lỗi vì prelude vượt byte cap. Chưa xác định nguyên nhân nội bộ upstream |
| **Người điều tra** | ZCode (`new-provider-4/default`); đối chiếu cơ chế và probe độc lập: agent `general-purpose` |

> **Cập nhật sau điều tra, 2026-12-07:** source router `0.7.8` đã vá exact-code classifier và bổ sung regression/SDK offline; [nghiệm thu mới ở §9.1](#91-bản-vá-router-078-và-nghiệm-thu-offline-2026-12-07). Nội dung điều tra 0.7.7 ở §§1–9 giữ nguyên mốc lịch sử; các câu “chưa sửa source/build” trong phần đó mô tả phiên điều tra trước vá. Chưa rollout/bật policy hoặc kiểm ZCode live.

## 1. Tóm tắt kết luận (Đọc 30 giây)

Request thất bại sau `35553.8 ms`; attempt `35275.5 ms`. Upstream gửi đúng 4 sự kiện được observer ghi nhận: `response.created → response.in_progress → response.output_item.added → error`. Terminal mang `upstream_stream_read_error`, message `Upstream response stream was interrupted`, sequence lùi `0 <= 2`, không có usage. Không có text delta/reasoning delta/tool-arguments delta trong timeline này; không suy từ đó rằng mọi field bên trong prelude đều rỗng vì chỉ có shape metadata.

Telemetry chốt shield mở ở `03:06:11.648Z` do **byte_limit**, với `buffered_frames=0`, `released_frames=1`, `released_bytes=86089`, trigger `response.created`. Ngưỡng mặc định `4096 B` bảo vệ RAM; prelude lớn vượt ngưỡng nên bytes đã ra client trước lỗi khoảng `5.421s`. Đây là đường live; không thể retry nối một response khác sau commit. `stream_error=[stop]` được ghi nhận đúng; policy `5xx retry(2)` của XING-2 không có nghĩa retry được mọi lỗi hậu-byte.

Cache sát lỗi `99.338% → 99.994%` cùng key/leg/prefix. Lượt lỗi thiếu usage nên **N/A**, không phải cache `0%`. Chunk prelude lớn và sidecar warning đều xuất hiện trên các lượt thành công, chưa phải bằng chứng chúng gây lỗi upstream. Probe còn phát hiện exact code/message chưa được terminal classifier source 0.7.7 nhận là transient server error. Cần vá/kiểm chứng classifier tại router và eligibility retry của exact lỗi này trước rollout; phương án giữ nội dung có sẵn là buffered recovery opt-in có giới hạn, kèm nghiệm thu thời gian chờ headers của ZCode trước khi bật scope hẹp. Phiên này chỉ điều tra/tài liệu, không sửa runtime/source hoặc client.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Chạy trong PowerShell; tất cả truy vấn SQLite mở `mode=ro`, không giải mã credential:

```powershell
Set-Location D:\Code\nh-router
C:\Python314\python.exe -m app.cli --json logs trace req-49968ebd951f47719ce22133b686e0e0
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id req-49968ebd951f47719ce22133b686e0e0
Select-String -Path D:\Code\nh-router\docs\investigations\cases\*.md,D:\Code\nh-router\SPEC.md -Pattern 'upstream_stream_read_error|byte_limit|INV-20261207-001'
```

Chuỗi cố định dùng DB chuẩn tại `D:/Code/nh-router/data/nh_router.db`; nếu CLI dùng DB khác, đối chiếu `get_settings().db_path` trước:

```powershell
@'
import json, sqlite3
conn = sqlite3.connect("file:D:/Code/nh-router/data/nh_router.db?mode=ro", uri=True)
conn.row_factory = sqlite3.Row
sid = "c5709cda-94f8-4eb4-84b6-004cc0948dd3"
rows = conn.execute("""
SELECT id, request_id, timestamp, turn_id, status_code,
       input_tokens, cached_tokens, latency_ms, prefix_hash,
       key_fingerprint, provider_request_id, warning_count, drift_count
FROM request_logs
WHERE session_id=? AND leg_id='XING-2' AND id BETWEEN 26702 AND 26731
ORDER BY id
""", (sid,)).fetchall()
print(json.dumps([dict(r) for r in rows], indent=2))
print("frequency", conn.execute("""
SELECT leg_id, COUNT(*) FROM request_attempts
WHERE error_code='upstream_stream_read_error' AND request_log_id<=26749
GROUP BY leg_id
""").fetchall())
conn.close()
'@ | C:\Python314\python.exe -I -
```

Tra ngược đầu phiên: [INDEX](../INDEX.md), [SPEC](../../../SPEC.md), [INV-20261203-001](INV-20261203-001-xing2-midstream-failed-sequence-regression.md), [INV-20261206-001](INV-20261206-001-xing5-postcommit-upstream-failure-harness-recovery.md). Chưa có tiền lệ chứa exact request ID. Graphify không có tool được liệt kê/tìm thấy trong session; fallback sang code reads và literal search, không coi tìm kiếm text là call graph.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1. Timeline request chính

| UTC ngày 2026-12-07 | Bằng chứng |
|---|---|
| `03:05:41.573` | `69779`: CLI-1 bị bỏ qua vì provider/leg paused; đây là diagnostic DEBUG, không phải một upstream call |
| `03:05:41.623` | Timestamp attempt 1, XING-2; chỉ một attempt thực |
| `03:05:41.705` | `69780`: sidecar issuer mismatch; bỏ cryptographic hydration của issuer khác |
| `03:06:11.648` | `69781`: shield byte_limit, tap=true, chunk 86089 B mang event type response.created; trước đó giữ 0 chunk/0 B |
| `03:06:17.057` | JSONL logger stream_live_sse ghi lại sidecar warning đã thu từ translator |
| `03:06:17.069` | `69782`: terminal error, sequence lùi, final log 502; không usage |

Attempt start tới commit khoảng `30.025s`, commit tới request end `5.421s`. `released_frames` trong shield đếm chunk chuyển cho shield; `frame_count=4` ở observer đếm SSE frames/events. Không đồng nhất hai đại lượng. Metadata chỉ xác định chunk gây mở shield có event type `response.created`, không xác định trường nào làm chunk lớn.

Client wire: `stream_tap_passthrough`, `stream_started=true`, `frame_count=4`, `schema_ok=true`. `status_code=502` là trạng thái kết quả trong log; không phải bằng chứng HTTP status line ban đầu đã đổi được thành 502 sau headers/bytes. Client schema hợp lệ không biến terminal error thành success.

JSONL `nh-router.jsonl` và `nh-router-error.jsonl` mỗi file có 2 dòng chứa request, đều là sidecar warning ở hai logger. Không thấy exception transport riêng gắn request trong các dòng này; không dùng sự vắng mặt đó để phủ nhận frame error upstream đã ghi ở observer.

### 3.2. Cache, latency và identity

19 hàng dưới đây cùng session và `XING-2`, fingerprint `e2137ebb583010fa` (key masked chỉ dùng trong trace; không giải mã secret). Từ RL26702 tới RL26729 cùng prefix `a6a4ac76f0fc74cace4c8728b30305c4`; RL26731 đổi thành `0fd8a0abbaa4cdc4bfea2fc58985d2fe`.

| RL | HTTP | Input | Cached | Cache % | Latency ms |
|---|---:|---:|---:|---:|---:|
| 26702 | 200 | 156393 | 155504 | 99.432 | 16389.9 |
| 26704 | 200 | 157151 | 156390 | 99.516 | 10991.1 |
| 26709 | 200 | 159030 | 0 | 0.000 | 16190.8 |
| 26710 | 200 | 159482 | 159027 | 99.715 | 6257.9 |
| 26711 | 200 | 159588 | 159479 | 99.932 | 7145.6 |
| 26713 | 200 | 159697 | 159585 | 99.930 | 16967.8 |
| 26714 | 200 | 161690 | 0 | 0.000 | 10156.8 |
| 26715 | 200 | 161993 | 161687 | 99.811 | 18323.3 |
| 26716 | 200 | 162372 | 161990 | 99.765 | 21149.9 |
| 26717 | 200 | 163451 | 162369 | 99.338 | 27491.1 |
| **26718** | **502** | **0 ghi log** | **0 ghi log** | **N/A, thiếu usage** | **35553.8** |
| 26719 | 200 | 165344 | 165334 | 99.994 | 11175.6 |
| 26720 | 200 | 166703 | 0 | 0.000 | 10261.2 |
| 26721 | 200 | 166979 | 166700 | 99.833 | 15401.3 |
| 26722 | 200 | 167343 | 166976 | 99.781 | 8767.7 |
| 26725 | 200 | 168303 | 167340 | 99.428 | 16495.6 |
| 26727 | 200 | 169306 | 0 | 0.000 | 19623.4 |
| 26729 | 200 | 169580 | 0 | 0.000 | 19517.9 |
| 26731 | 200 | 175507 | 17234 | 9.820 | 17728.9 |

18 request có usage: weighted cache `1959615 / 2949912 = 66.430%`; riêng prefix ban đầu `1942381 / 2774405 = 70.011%`. Có cache miss trước và sau failure dù key/prefix giữ nguyên; prefix hash router không chứng minh toàn bộ payload upstream giống byte-for-byte. Không chốt nguyên nhân cache misses hoặc pool switch từ metadata này.

Request kế tiếp kết thúc sau lỗi `174.688s`, đổi turn 2→3; không gọi đó là router tự retry thành công. Toàn session tại cutoff RL26731 có `67` success và `1` failure, đều XING-2; không có leg khác trong session.

### 3.3. Provider request IDs

Lưu nguyên metadata hai phía sát lỗi và request chính để đối chiếu upstream; không suy nghĩa hai ID từ dấu phẩy:

| RL | provider_request_id |
|---|---|
| 26717 | `0767f5d252ba14b05b9d3afb07bd8808, c2114ede-3117-449a-b998-ba2b5e12b08d` |
| 26718 | `9eff7aab544f3c7482c7c4233e2573cf, 732d4b63-c0ec-40e8-abb1-a1fa73586e2d` |
| 26719 | `ec6024be9087deb0e3eea282e8386883, 95136d5e-a005-4197-b173-8e7a7fb7a73e` |

Lệnh §2 trả đầy đủ provider_request_id cho 19 hàng trong bảng, không đọc prompt/header secret.

### 3.4. Tần suất, sidecar và prelude

- Tần suất `upstream_stream_read_error` trong attempts được giữ lại, cutoff RL26749: `XING-5=10`, `XING-2=3`, `XING-1=2`, `FAN-3=1`, `FAN-5=1`; tổng `17` attempts, không tự đồng nhất với 17 requests. XING-2 có RL22579 (`11370.2 ms`), RL22580 (`20561.2 ms`), RL26718 (`35275.5 ms`). Chưa xác nhận tất cả cùng wire mechanism.
- Cửa sổ toàn DB ±900s quanh thời điểm kết thúc mẫu chính: chỉ RL26718 có status >=400. Session không có `NH_STREAM_BURST_COOLDOWN` tại cutoff; một lỗi đơn lẻ chưa đủ ngưỡng 3/900s.
- Session có `21` sidecar warning rows trên `18` distinct requests: `17` success (`20` rows) và mẫu lỗi (`1` row). Đây là bảo vệ issuer khác, không đủ bằng chứng làm nguyên nhân terminal upstream.
- 10 request trước và 7 request sau đầu tiên có telemetry cùng `tap=true / byte_limit / response.created`, chunk `80952..86913 B`; riêng RL26719 thành công có chunk **86089 B**, bằng mẫu lỗi. RL26731 không có commit diagnostic trong kết quả query, không suy lý do vắng mặt.
- RL26717/18/19/20 lần lượt có client→upstream input item counts `159→157`, `163→161`, `164→162`, `169→167`; giảm 2 items cũng xuất hiện trên success. Mẫu chính còn đủ `56 function_call`, `56 function_call_output`, `21 reasoning` ở upstream shape. Không suy ra nội dung hai message bị biến đổi từ counts.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

Nguồn đối chiếu là working tree 0.7.7; không coi source hiện tại là exact build receipt của request lỗi.

- `app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py`: ngưỡng `16 chunks / 4096 B`; lifecycle holdable vẫn xả khi vượt byte cap. Trigger byte_limit giải thích recovery window đóng từ prelude dù chưa thấy delta nội dung.
- `app/atoms/L3_protocol_bridge/stream_live_sse/atom.py`: trước byte đầu có thể discard shield và ném `StreamPreByteFailure`; sau byte đầu chỉ kết thúc bằng lỗi, không dispatch attempt mới vào cùng stream.
- `app/atoms/L3_protocol_bridge/stream_post_byte_outcome/atom.py`: lấy terminal error code/type để ghi attempt; post-byte error-script và burst guard không mở lại stream cũ.
- `D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py`: upstream observer nhận line trước parser/emitter; tap chuyển line gốc, replay phát canonical events. `stream_responses.py` lấy terminal error từ SSE object. Bằng chứng observer chứa event `error`, sequence và shape cho thấy lỗi đến từ **immediate upstream HTTP stream**; chưa phân biệt relay tự tổng hợp lỗi với server mô hình nội bộ.
- `D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py`: sequence regression được cảnh báo, không tự sửa thành công; sequence lùi là bất thường đồng thời, chưa chứng minh gây stream interruption.
- [STREAM-RECOVERY](../../backend/STREAM-RECOVERY.md): 0.7.7 chuẩn hóa terminal downstream cả tap/replay nhưng không thay trigger byte cap; buffered opt-in mặc định tắt. Hợp đồng terminal và recovery không đồng nghĩa mọi request live sẽ tự retry.

Snapshot routing47: dây `XING-2 → CLI-1 → FAN-3`; XING-2 persistent `5xx=[retry(2),next_key,next_leg]`, `stream_error=[stop]`. CLI-1 paused được diagnostic xác nhận tại lỗi. Catalog lúc điều tra: FAN-3 `max_output=allow_output_up_to=256000`, XING-2 `512000`. Shape chỉ biết có `max_output_tokens`, không có giá trị; chưa thể khẳng định FAN-3 đủ gate với payload thật. Không sửa provider/cap để ép fallback.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI cần tránh | Sự thật ĐÚNG |
|---|---|
| `upstream_stream_read_error` chắc chắn là router tự gặp ReadError | Upstream observer đã thấy SSE `error` với chính code/shape/sequence; xác định được immediate upstream, chưa biết hop nội bộ nào sinh lỗi |
| Chỉ cần tăng retries của 5xx | Bytes prelude đã phát; final error đi nhánh hậu-byte stream_error stop; không retry nối stream |
| Shield chỉ mở vì text/reasoning thật | Mẫu này telemetry byte_limit từ chunk response.created 86089 B, held 0; khác INV-20261206-001 non_holdable |
| Prelude lớn gây lỗi upstream | Success RL26719 có cùng kích thước 86089 B; cap giải thích mất recovery window, chưa giải thích upstream interruption |
| Client schema_ok=true nghĩa thành công | Stream vẫn terminal error và final log 502 |
| Cached/input=0 ở request lỗi là cache miss | Không usage, nên N/A; sát lỗi 99.338% và 99.994% |
| Sidecar warning chứng minh sai encrypted_content gây failure | 17 success requests cũng có warning; đây là issuer guard, chưa chứng minh quan hệ nhân quả |
| Giảm 2 input items chắc chắn mất tool/context | Giảm 2 message counts cũng có trên success; tool-call/result counts vẫn cân bằng, chưa có raw replay để chốt nội dung |
| Health hiện tại 0.7.7 chứng minh exact revision lúc lỗi | Chỉ là quan sát hiện tại; không có build/process receipt lịch sử |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Khuyến nghị làm ngay:** Giữ cảnh báo và dùng provider request ID ở §3.3 để người vận hành đối chiếu upstream lúc `03:05:41..03:06:17Z`; phiên này không tự gửi dữ liệu ra dịch vụ ngoài. Trước rollout recovery, vá/kiểm chứng exact `upstream_stream_read_error` và message quan sát ở `stream_terminal_error/atom.py::classify_terminal_stream_error`: hiện regex transient không match, formatter trả stream_error thay vì server_error/502. Regression phải giữ ưu tiên denial/auth/quota/policy, không bắt rộng mọi từ `error`/`interrupted`; kiểm cả live tap/replay và eligibility buffered. Đây là gap classifier được phát hiện, chưa sửa source. Đối với yêu cầu router che failure trước khi client thấy response lỗi, sau khi nghiệm thu classifier/retry eligibility ưu tiên cơ chế **buffered recovery đã có** trong `stream_and_response_bridge`, `stream_buffered_recovery`, `stream_recovery_budget`, cấu hình `NH_STREAM_RECOVERY_POLICIES` scope exact `client_ids=["cli-zcode"]`, `leg_ids=["XING-2"]`. Nghiệm thu offline với SDK/client ZCode hiện có và timeout chờ headers trước khi bật trên release riêng sau drain. Tham chiếu budget hợp lệ `max_bytes=8388608`, `max_duration_s=120`, `max_retries=1` chỉ là điểm bắt đầu đo, không phải giới hạn đã chứng minh đủ cho session này. Một retry cùng key/leg giữ payload/cache identity; hết budget phải lỗi rõ ràng. Latency tới nội dung đầu tiên tăng, attempt lỗi vẫn có thể bị upstream tính phí. Không sửa Harness/ZCode để chữa lỗi router.

**Tùy chọn tối ưu:** Nếu cần giữ live latency, thiết kế cải thiện riêng `stream_precommit_shield`/`stream_live_sse` cho lifecycle prelude lớn, có giới hạn RAM và giữ semantics tap/replay. Không tăng cap mù quáng hoặc drop response.created để né telemetry. Cần regression oversized lifecycle, nội dung lẫn trong lifecycle/chunk, terminal trước/sau cap, sequence và không duplicate tools. Chưa triển khai hướng này; không hứa tăng cap sẽ chặn mọi failure hoặc cap hiện tại là lỗi nguồn của upstream.

**Giữ nguyên theo thiết kế:** Terminal failure/warning upstream và sequence, issuer guard, không retry nối stream đã commit; burst cooldown ≥3 lỗi/900s với backoff 45→90→180s, không đổi key sau một lỗi. Không chỉnh global provider protocol, payload/tools/history/encrypted_content hoặc tự bật CLI-1. Buffered là opt-in cho cả tap=False/True; live terminal normalization ở hai mode không phục hồi response đã phát. Không thể suy exact bytes client nhận của request lịch sử chỉ từ wire shape.

**Đã thực hiện:** Đọc CLI logs, SQLite mode=ro, metadata JSONL, local /health; đối chiếu snapshot47, chuỗi cache và source. Ghi hồ sơ/INDEX/SPEC/CHANGELOG. Không thay source/runtime/catalog/DB live, không restart/reload process, không gọi upstream trả phí, không commit/push. Các thay đổi source 0.7.7 có sẵn đầu phiên được giữ nguyên.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Nếu thấy router dispatch retry sau commit và nối nội dung hai attempts, completion giả hoặc thực thi tool từ attempt thất bại: mở bug router/bridge; không rollout.
- Nếu bật buffered mà prelude/nội dung attempt lỗi lọt xuống client, budget/deadline/cancel không giữ, hoặc denied auth/quota/policy bị retry như transient: dừng nghiệm thu và sửa ở router trước vận hành.
- Nếu cache miss kéo dài trên cùng key/prefix hoặc lỗi đạt ≥3/900s: điều tra lại payload/provider pool/guard với chuỗi mới; không tự cooldown chỉ từ một failure.
- DB hỏng, secret chưa redaction hoặc cần probe upstream trả phí: dừng đúng ranh giới và báo người vận hành. Phiên này không gặp điều kiện đó.

## 8. Chưa làm / Chưa verify

- Không raw SSE/prompt của request live; chưa biết field làm prelude lớn, nội dung output_item.added, nguồn nội bộ sinh read-error hay căn nguyên cache misses. Không gọi lỗi này là timeout TCP/DNS/local hoặc chính sách upstream khi chưa có bằng chứng.
- Chưa có client ZCode SDK/session receipt chứng minh exact terminal bytes, error classification, retry policy hay tự retry trong session gốc; probe pi-ai/Harness mới ở §9 chỉ chứng minh SDK đó, không thay cho ZCode.
- Chưa xác nhận effective recovery policy lúc xảy ra request, exact revision của process hoặc lịch sử restart. /health chỉ chứng minh version string hiện tại.
- Chưa mô phỏng fallback FAN-3 với payload thật hoặc kiểm timeout headers/RAM/latency cho buffered với session này.
- Không sửa source, không build UI/native, không chạy full-suite/E2E/live upstream hoặc kiểm thiết bị/browser; đây là điều tra đường backend dùng chung. Tác động cross-platform nằm ở shared router/translator; chưa tuyên bố mọi SDK/platform được nghiệm thu live.

## 9. Kiểm chứng độc lập & Trạng thái hoàn thành

Các probe 0.7.7 dưới đây là bằng chứng lịch sử **trước vá**. Bản vá source0.7.8 và nghiệm thu offline mới ở §9.1; giữ nguyên kết luận về upstream/prelude/cache và chưa rollout.

Probe độc lập chạy in-memory với bridge thật và `iter_live_sse_stream` thật: 3 lifecycle frames synthetic, mỗi frame `86089 B`, rồi `event:error` seq=0, code `upstream_stream_read_error`, message đúng chuỗi quan sát `Upstream response stream was interrupted`. Đối chiếu code HEAD 0.7.6 và working tree 0.7.7 trong process riêng; không gọi upstream hoặc dùng raw nội dung request.

| Kiểm tra synthetic ngày 2026-12-07 | tap=True | tap=False |
|---|---|---|
| Shield và live iterator, HEAD 0.7.6 và WT 0.7.7 | First lifecycle chunk commit byte_limit, buffer 0 B; đã yield 3 preludes trước lỗi | Emitter compact created+in_progress `410 B`, held một chunk; yield 0 B, ném `StreamPreByteFailure` 502 |
| Terminal HEAD 0.7.6 | Code upstream_stream_read_error | Terminal cause vẫn giữ |
| Terminal WT 0.7.7 | Downstream code stream_error, upstream_code upstream_stream_read_error; **chưa được server_error/502 message normalization** | Terminal cause vẫn giữ trước byte đầu |
| Upstream observer | Sequence regression `0 <= 2` | Cùng regression; replay sửa sequence phía client |
| Bridge-only translation | `258426 B`, 4 frames | `578 B`, 3 frames created/in_progress/error |

Gộp cả 4 events trong một HTTP chunk hoặc chia thành 4 HTTP chunks cho cùng kết quả probe này. Đó là synthetic, không phải byte-exact replay hay khẳng định mọi prelude live có cùng 86089 B; telemetry live chỉ chốt chunk trigger đầu tiên.

Gap đã xác minh: `stream_terminal_error/atom.py:18,33-55` regex transient không match exact `upstream_stream_read_error` hoặc từ `interrupted`; `classify_terminal_stream_error` trả `(0, 'stream_error')`. Probe `StreamRecoveryBudget.failure_policy` với status502 và terminal exact này cho `force_stop=True`; error-script trả `directive=stop`, `script_action=stop`, `retried_pair_count=0`. Nhánh terminal yêu cầu cả status>=500 và wire classification server_error (`stream_recovery_budget/atom.py:67-89`; `upstream_stream_outcome/atom.py:165-172,195-200`). Vì vậy **chỉ bật buffered opt-in source hiện tại không tự cứu exact lỗi này**.

Đối chiếu SDK cài đặt nguyên trạng `pi-ai 1.3.0` và Harness adapter `0.2.2-rc.5`, Electron44.7.0, qua mock offline: wire HEAD raw tap=True và WT0.7.7 normalized tap=True đều được mapper phân loại `PI_AI_ERROR`, không phải `SERVER`; một error finish/calls1. Bridge-only tap/replay cũng PI_AI_ERROR. Hash các file SDK/adapter trước và sau không đổi, không network/DB write. Kết quả này chỉ chứng minh DSH/pi-ai SDK; request chính thuộc client ZCode nên **chưa có ZCode receipt**. Không dùng nghiệm thu `upstream_error / Upstream request failed` cũ để tuyên bố exact lỗi mới đã tương thích ZCode hoặc buffered sẽ retry.

Kiểm chứng docs/version/index trong phiên điều tra trước vá: `C:\Python314\python.exe -m pytest -q tests/test_design_spec.py` → **15 passed in 1.85s**; lần cuối sau đồng bộ tài liệu **15 passed in 1.65s**. `git diff --check` không có lỗi whitespace; Git có cảnh báo chuẩn hóa LF→CRLF ở các file source đã dirty từ đầu phiên. Không chạy lại full suite/source tests trong phiên điều tra vì không sửa source. Các kết quả lịch sử trong STREAM-RECOVERY không được tính thành kết quả của phiên điều tra này.

### 9.1. Bản vá router 0.7.8 và nghiệm thu offline (2026-12-07)

> Agent: **ZCode** (`new-provider-4/default`) · Session Ref: `9da52091-dc2e-4f10-a351-7346c89801ba`
> Regression integration, SDK và review độc lập: agents `general-purpose` do ZCode điều phối. Chưa có receipt ZCode client/session thật hoặc runtime rollout.

**Root cause trong router:** shared `classify_terminal_stream_error` thiếu exact `upstream_stream_read_error`, nên cause không khớp regex0.7.7 trở thành stream_error/force_stop. Chỉ thêm phép so sánh `error.get('code') == 'upstream_stream_read_error'` trong nhánh transient hiện có, sau auth/quota/policy/invalid-request. Không sửa production ở budget/live/buffered/callers, không thêm abstraction/config/dependency, không hardcode request/client/leg hoặc bắt rộng `error`/`interrupted`.

**Hành vi sau vá:** live tap/replay đã commit gửi một error `server_error`, message dẫn502, upstream_code giữ nguyên và cause redact; sequence warning vẫn còn, không completion/[DONE]/retry nối stream. Buffered opt-in nhận exact lỗi đủ điều kiện retry cùng key/leg trong budgets/deadline/fallback gates có sẵn, giữ nguyên URL/headers/serialized request/history/tools/cache/encrypted_content và chỉ phát attempt hoàn tất. Attempt lỗi không được success turn/billing hoặc commit sidecar. Auth/quota/policy/invalid luôn thắng transient, cả khi cùng code read-error/message có502. Nguyên nhân denial đã nhận vẫn thắng transport lỗi đến sau.

**Nhận định SAI → Sự thật ĐÚNG bổ sung:** “chỉ bật buffered trên source0.7.7 đã cứu exact lỗi” là sai; probe lịch sử §9 xác nhận force_stop. Source0.7.8 sửa eligibility qua classifier chung; policy vẫn opt-in, chưa được bật trên runtime. “502 normalization là ZCode đã tự retry” cũng sai; SDK nghiệm thu là pi-ai/Harness offline.

Lệnh copy-paste và toàn bộ bảng kiểm chứng mới ở [STREAM-RECOVERY §6](../../backend/STREAM-RECOVERY.md#6-bản-vá-exact-read-error-078-2026-12-07-offline). Kết quả riêng từng lượt chạy, không cộng thành badge/full-suite:

| Kiểm tra ngày2026-12-07 | RED trước source fix | GREEN / kết quả sau sửa |
|---|---|---|
| Classifier/budget/live (ba file) | **13 failed, 96 passed, 10.81s** | **109 passed, 6.57s** |
| Installed pi-ai/Harness (exact/alternate × tap/replay) | `-k read_error`: **4 failed, 10 passed, 12 deselected, 9.39s**; nhậnPI_AI_ERROR thaySERVER | Full owned SDK file: **26 passed, 19.32s**; exact/alternateSERVER, denialAUTH/QUOTA/INVALID_REQUEST |
| Integration full file, corrected fixture assert mode thật | Historical trước fix: **13 failed, 25 deselected, 11.03s** (tap evidence); corrected classifier0.7.7 emulation trong process riêng: **13 failed, 25 deselected, 7.98s** | **38 passed, 39.80s**; independent review rerun **18 passed, 20 deselected, 30.74s** |
| Routing policy/error script/health | — | **38 passed, 3.08s** |
| Caller stream/proxy suite | — | **116 passed, 1 failed, 31.02s**, failure nền dưới đây |
| Architecture, không sửa guard | — | **9 passed, 1 failed, 30.41s**, B10 chỉ ba ui/version/docs manifests được user cho phép |

**Sai lầm coverage đã sửa:** integration lượt đầu38passed12.28s gắn nhãn replay nhưng dùng tool thường nên alias map rỗng, thực tế vẫn tap. Không dùng lượt đó chứng minh replay. Fixture corrected dùng reserved `web_search` tạo alias map thật; wrapper gọi translator thật và assert tap flag/map ở cả buffered attempts và live dispatch, đồng thời kiểm downstream unaliasing. Reviewer độc lập xác nhận và đóng finding. Corrected emulationRED7.98s diễn ra sau source fix trong process riêng, chỉ thay function trong RAM về condition0.7.7; không sửa file production hoặc biến đó thành bằng chứng RED theo thời gian trước fix.

**Version/build ngày2026-12-07:** backend/Python/Web package+lock/native Cargo+lock/docs đồng bộ0.7.8; Web build PASS215modules,Vite5.01s, không warnings; native Windows18realtestsPASS (5geometry+9contract+4transport), compile2m06s, release5m01s, không warnings. Design/version guard **15 passed in3.37s**, lượt cuối sau cập nhật recovery/case/INDEX **15 passed in1.78s**; `git diff --check` sạch (Git chỉ báoLF→CRLF), Python mới/untracked parse AST và không trailing whitespace. Lệnh copy-paste ở STREAM-RECOVERY§6.3; artifact `D:/Code/nh-router/desktop/flying-logs/target/release/nh-flying-logs.exe`. UI source giữ nguyên; chưa mở GUI/version của process live.

Receipt SDK mới: [`tests/fixtures/stream-recovery/INV-20261207-001-installed-sdk-receipt.json`](../../../tests/fixtures/stream-recovery/INV-20261207-001-installed-sdk-receipt.json), có14 case rows đo thực, lệnh RED/GREEN và hashes trước/sau. Historical `installed-sdk-receipt.json` giữ nguyên. Pi-ai1.3.0, Harness mapper0.2.2-rc.5, Electron44.7.0; original parser/mapper chỉ load với export hook trong RAM và mock fetch. SHA256 trước=sau: adapter `e956da3d7300e1426e13e14f47e6f981dd1ca345633a406568ee5058ad93e9d8`, SDK `abb110a531362658ce21c478a782bcac936ef41e922a80b067f444ccf3c39f7e`. Một error finish, reasoning+120 text deltas giữ nguyên, không completion giả.

**Failure nền giữ nguyên:** caller `test_id479_xingchi_prelude_json_error_delta_held_prebyte_no_leak` đòi502 cho cause JSON có `invalid_request_error`; shared classifier0.7.7 đã trả400 theo denial precedence. Loại riêng exact-code condition trong bộ nhớ rồi chạy chính test vẫn **1 failed in2.28s**, cùng400-vs502. Không sửa assertion/skip/xfail hoặc đổi denial để làm xanh; không tuyên bố caller suite toànGREEN.

**Điều kiện dừng vẫn áp dụng:** nếu có dispatch sau live commit, failed content/tools/sidecar bị phát/apply hoặc denial được retry thì dừng nghiệm thu. Shield vẫn4096B/16chunks, tap prelude86089B vẫn commit được; tối ưu oversized lifecycle cần thiết kế riêng.

**Chưa làm / chưa verify:** ZCode thật và headers timeout của session, upstream trả phí/nguồn relay nội bộ, RAM/latency với payload thật, runtime rollout/drain, browser/native GUI trên process phục vụ và oversized-prelude redesign. Không restart/reload/kill process, không bật policy runtime, không ghi catalog/DB live hoặc giải mã secret, không sửa Harness/ZCode/protocol-bridge, không commit/push; dirty changes0.7.7 đầu phiên được giữ lại. Không chạy full-suite/E2E toàn repo.
