# Terminal SSE và buffered recovery — nh-router 0.8.36

Từ 0.8.36, mặc định byte của hồ sơ client, policy quản trị thiếu `max_bytes`, cờ provider cũ và preview là **256 MiB (`268435456` byte)**, gấp 32 lần mức 8 MiB trước đó. `DEFAULT_BUFFER_MAX_BYTES` là nguồn chung. Đây là cap tài nguyên nội bộ router, không phải giới hạn của SSE/OpenAI hoặc số đo RAM. Đếm byte upstream + SSE sau dịch qua mọi attempt; cấu hình `max_bytes` tường minh vẫn giữ nguyên. [Cơ sở và giới hạn kiểm chứng](../investigations/cases/INV-20261216-004-cflai-buffer-byte-limit.md#bản-vá-0836--tăng-mặc-định-theo-yêu-cầu-người-dùng).

Từ 0.8.12, `openai_low_cache_paused` trước commit có thể chuyển tuyến theo Error Script trong ngân sách hiện có. Sau heartbeat, lỗi cuối đi qua SSE. Sau khi đã phát nội dung, router không ghép thêm câu trả lời. Luồng live Responses dừng ở ranh giới terminal hợp lệ đầu tiên, giữ nguyên `response.incomplete`. Bộ đệm vẫn xác minh đến EOF khi thành công. `first_observed_semantic_ms` đo nội dung thấy trước khi xả, `downstream_commit_ms` đo lúc bridge công bố dữ liệu. Xem [phân tích và ma trận kiểm thử](../investigations/cases/INV-20261214-004-dsh-replay.md).

Cập nhật: 2026-12-13. 0.8.0 thay `failure_policy` dựa trên HTTP status thô bằng shared classification (§9) và đặt buffered dưới request deadline chung; hợp đồng live/buffered ở §1–§3 không đổi. Xem [SESSION-CONTINUITY](SESSION-CONTINUITY.md).

Cập nhật lịch sử: 2026-12-11. Bản vá 0.7.15 bổ sung provider-level opt-in `extra.buffered_stream_recovery`; xem §2.1 cho precedence, default budget và phạm vi. Lịch sử tích hợp 0.7.10 giữ hợp đồng recovery 0.7.9; kết quả test/build và Node/Vite/Vitest ghi tại [CHANGELOG](../../CHANGELOG.md#0715--2026-12-11). Bằng chứng 0.7.7 ngày 2026-12-06 giữ riêng ở §5; bản vá exact read-error 0.7.8 ở §6; chốt 0.7.9 và đính chính caller regression ở §7. Phạm vi source/router và nghiệm thu offline; không phải xác nhận đã triển khai lên process đang phục vụ. Hồ sơ nguồn: [INV-20261206-001](../investigations/cases/INV-20261206-001-xing5-postcommit-upstream-failure-harness-recovery.md).

## 1. Hợp đồng live mặc định

Không cấu hình policy (`NH_STREAM_RECOVERY_POLICIES=[]`, giá trị mặc định) thì tiếp tục live streaming. Không tăng shield 16 chunks/4096 bytes; reasoning/text thật vẫn mở shield. Sau khi phát nội dung, router không retry mạng hoặc nối response khác vào stream cũ.

Router parse/observe upstream trước khi phát và chỉ gửi một terminal error. Responses dùng `event: error` với `type:error`, `code`, `message`, `param:null`, và `upstream_code` khi có. Lỗi upstream/transient đã xác nhận dùng `code:server_error` và message bắt đầu bằng trạng thái chuẩn hóa, thí dụ `502 upstream stream failed: Upstream request failed`. Cause được redaction. Chữ `502` riêng lẻ không phải bằng chứng tương thích; xem nghiệm thu bằng SDK thực tế ở §5.

Auth/quota/policy/invalid-request được ưu tiên phân loại trước server/transient: auth có tiền tố 401, quota/rate limit 429, policy/invalid 400 hoặc mã 4xx tường minh. Cause chứa chữ “502” không được nâng những loại này thành server retryable. Lỗi không có bằng chứng transient vẫn là lỗi stream chưa xác định. Không phát `response.completed` hoặc `[DONE]` để kết thúc giả thành công.

**Bằng chứng lịch sử source 0.7.7, trước bản vá §6 (2026-12-07):** exact terminal `upstream_stream_read_error` / `Upstream response stream was interrupted` chưa khớp classifier transient hiện tại: probe WT 0.7.7 vẫn phát `code:stream_error` cùng `upstream_code`, chưa có `server_error`/tiền tố 502. Probe buffered failure policy của exact terminal này trả `force_stop=True`, error-script stop, không retry; **chỉ bật policy chưa tự cứu lỗi này**. SDK pi-ai1.3.0 + Harness mapper nguyên trạng nhận cả baseline/normalized wire này là `PI_AI_ERROR`, chưa phải SERVER; đây không phải receipt client ZCode. Không dùng nghiệm thu `upstream_error` dưới đây để suy exact lỗi này đã tương thích SDK/ZCode. Live tap còn có thể commit `byte_limit` từ prelude `response.created` lớn (RL26718: 86089 B), trước delta nội dung; replay compact có thể giữ được cùng synthetic shape trước byte đầu. [Hồ sơ, hai mode và hướng xử lý](../investigations/cases/INV-20261207-001-xing2-oversized-prelude-stream-read-error.md). Không thay source/policy trong phiên điều tra này.

**Ngoại lệ tap có chủ đích:** các frame thành công giữ byte gốc ở tap mode. Terminal lỗi được giữ lại, parse/observe và thay bằng một frame lỗi downstream chuẩn hóa; frame lỗi không còn byte-exact. Cả tap và replay giữ warning/sequence regression từ upstream. Không thêm loại event lỗi vào danh sách ignore.

## 2. Policy opt-in

Cấu hình thuộc router, không thuộc Harness. Ví dụ cho môi trường router mới, không chạy thay đổi này trên process live trong phiên sửa:

```powershell
$env:NH_STREAM_RECOVERY_POLICIES = '[{"name":"responses-buffered","client_ids":["client-id-can-bao-ve"],"leg_ids":["leg-id-dich"],"max_bytes":268435456,"max_duration_s":120,"max_retries":1}]'
```

**Phạm vi lỗi và hạn chế cấu hình (đính chính2026-12-11, cập nhật 0.8.0):** lỗi transient sau content boundary không phụ thuộc client/leg IDs. Cơ chế classifier/buffer/retry dùng chung; scope nhỏ chỉ là công cụ canary/override. Từ 0.8.0 có thêm policy toàn cục: đúng một policy được phép khai báo `"global": true` (không kèm scope nào), dùng làm fallback sau khi đã xét mọi policy khớp scope. Vẫn không nhận `*` và vẫn từ chối khi vừa có scope vừa `global: true`; xem §9.1 cho precedence đầy đủ. Hướng mở rộng cho mọi đường streaming vẫn cần nghiệm thu từng đường IO/client. Xem [INV-20261211-004 §6](../investigations/cases/INV-20261211-004-xing9-transient-failure-harness-interruption.md#6-phán-quyết-đề-xuất-hướng-xử-lý--giải-pháp--hành-động-đã-thực-hiện). Budget240s tính từ một ca27s không đủ cho failure330s; không coi đó là sizing chung.

Đây là ví dụ identifier, không hardcode client cụ thể. JSON là list policy có tên duy nhất; mỗi policy cần ít nhất một scope `client_ids` / `leg_ids` / `provider_ids` hoặc khai báo `"global": true`. Scope dùng exact IDs, không wildcard; khi cung cấp nhiều scope phải khớp tất cả. Policy đầu khớp client và leg đầu tiên đủ static/runtime gate, provider và usable credential được chọn cho request streaming, sau đó giữ chế độ buffered trong toàn bộ đường retry/fallback của request đó. Non-stream/media không tự chuyển sang chế độ này. `ExecutionOptions.stream_recovery_policies` cho phép caller nội bộ truyền tuple policy đã xác thực; tuple rỗng vô hiệu hóa và `None` dùng cấu hình môi trường.

| Trường | Mặc định | Kiểm tra |
|---|---:|---|
| `name` | bắt buộc | identifier 1–64 ký tự, tên duy nhất |
| `client_ids`, `leg_ids`, `provider_ids` | `[]` | exact ID, không trùng/trống/wildcard hoặc khoảng trắng đầu/cuối; cần ít nhất một scope **hoặc** `global: true`, không cả hai |
| `global` | `false` | boolean; đúng một policy toàn cục, là fallback sau khi không policy nào khớp scope |
| `max_bytes` | 256 MiB | integer 1..256 MiB; cộng bytes upstream và bytes SSE đã dịch, qua mọi attempt |
| `max_duration_s` | 120 cho policy quản trị | hữu hạn, >0 và ≤3600, tính chung cho prepare/HTTP/consume/retry/fallback. Công tắc provider dùng mặc định 240 giây theo §2.1 |
| `max_retries` | 1 | integer 0..4; số lượt dispatch thêm tối đa, gồm retry và fallback |

Policy sai bị từ chối trước dispatch upstream. Không thay schema DB/catalog hoặc contract context; không cắt lịch sử/tools/context để vào budget.

### 2.1 Phục hồi theo provider (0.8.4)

Từ 0.8.11, cấu hình Web nằm ở [Clients → Bảo vệ phiên](../guides/USER-GUIDE.md#chọn-cách-trả-kết-quả-stream). Form Provider bỏ qua hai khóa đệm khi ghi để giữ nguyên dữ liệu cũ ở server. CLI `nhctl provider add|update --buffered-stream-recovery` / `--no-buffered-stream-recovery` và POST/PATCH Provider vẫn hỗ trợ boolean `extra.buffered_stream_recovery`. Cờ này chỉ có hiệu lực khi không có quy tắc quản trị khớp và hồ sơ chưa có `stream`. Các giới hạn dưới đây áp dụng cho cờ cũ.

Khi bật, **Thời gian đệm tối đa (giây)** nhận số nguyên 1–3600. Mọi provider chưa có thời lượng riêng dùng **240 giây**, kể cả provider đã bật từ phiên bản trước. POST/PATCH nhận `extra.buffered_stream_max_duration_s`. Khi tắt, thời lượng đã lưu được giữ lại và không tự bật bộ đệm. Ví dụ chỉnh thời lượng cho một provider qua CLI mà giữ nguyên công tắc và các trường khác

```powershell
nhctl provider update <provider-id> --extra-json '{"buffered_stream_max_duration_s":240}'
```

Router xét provider của candidate streaming đầu tiên đủ điều kiện. Tổng dữ liệu upstream và SSE đã dịch mặc định bị giới hạn ở 256 MiB từ 0.8.36 (trước đó 8 MiB). Thời gian tính chung cho toàn bộ quá trình, gồm tối đa một lần gọi thêm, thường là retry cùng `(leg_id, cred_id)`. Hạn request ngắn hơn vẫn có hiệu lực. Giữ nguyên payload và chế độ buffered qua retry/fallback. Router chờ completion hợp lệ trước khi phát nội dung hoặc tool output. Việc thử lại có thể tăng thời gian chờ và chi phí kể cả khi attempt lỗi không có usage.

Precedence (0.8.0): policy khớp chính xác `provider_ids` + `leg_ids` + `client_ids` trước → một policy `global: true` → strict `true` trên `provider.extra.buffered_stream_recovery` → không buffer. `ExecutionOptions.stream_recovery_policies` dạng tuple nội bộ được ưu tiên cao hơn: tuple rỗng tắt recovery, tuple có policy là override; `None` mới xét env rồi provider. Non-stream requests không bật bằng toggle. Hạn chế Codex OAuth, upstream non-stream, disconnect/deadline, không-heartbeat và rollout vẫn theo các mục dưới; không có config/runtime live nào được tự bật bởi UI save ngoài hành vi catalog tiêu thụ snapshot mới.

## 3. Vòng đời buffered

Toàn bộ reasoning/text/tool call của attempt được giữ trong RAM tới completion hợp lệ, EOF và kiểm tra limits. Sidecar dùng staging riêng và chỉ apply sau validation/đóng attempt thành công. Attempt thất bại bỏ toàn bộ nội dung đã giữ; không cộng usage/billing-success/turn-success của attempt đó. Request log vẫn có attempt thất bại để chẩn đoán.

Với lỗi transient thuộc phạm vi phục hồi, router thử lại cùng `(leg_id, cred_id)` một lần trước khi xét leg khác. Request payload, history, tools, prompt_cache_key, encrypted_content và cache identity không đổi để phục vụ retry. Auth/quota/policy/invalid request và lỗi ngoài phạm vi phục hồi dừng; không kích hoạt payload-changing RC11 recovery trong chế độ buffered. Fallback chỉ chạy nếu còn budget và đi qua gate/routing bình thường; không bật provider paused hoặc giảm output cap. Với `max_retries=1`, hai dispatch tối đa dành cho attempt đầu và same-key retry; muốn dự trù fallback cần budget lớn hơn (thí dụ 2). Không hứa fallback bất chấp gate.

Cờ upstream đã phát bytes được tách khỏi việc router đã phát nội dung. Buffered lỗi sau nhiều deltas vẫn có thể retry vì client chưa nhận nội dung. Giới hạn byte/time/retry trả lỗi xác định `buffer_byte_limit`, `buffer_time_limit`, `buffer_retry_limit`; không xả sớm buffer rồi tiếp tục live. Chỉ SSE của attempt thành công được chuyển xuống client. Cleanup khi lỗi/cancel có grace tối đa 1 giây ngoài deadline để đóng tài nguyên; không dùng grace để dispatch/retry thêm.

**Phạm vi được hỗ trợ:** buffered recovery từ chối credential Codex OAuth với `400 / buffer_unsupported_credential` vì đường refresh hiện tại là đồng bộ, không thể cam kết hủy socket theo deadline. Leg buộc upstream non-stream cũng bị từ chối trước HTTP với `400 / buffer_requires_upstream_stream`, thay vì đi qua đường JSON chưa được nghiệm thu về buffer/sidecar. Không âm thầm chuyển live, sửa payload/token hoặc phạt key. Muốn mở rộng các trường hợp này cần đường IO có thể hủy được và nghiệm thu riêng; đường mặc định khi không chọn policy giữ hành vi hiện có. Deadline tính cả thời gian prepare đồng bộ và được kiểm trước dispatch; CPU đồng bộ tuân theo cơ chế cooperative của event loop.

HTTP chờ kết quả trước headers. Từ 0.8.0, nếu client opt-in `heartbeat_s`, thời gian chờ này được giữ sống bằng SSE comment `: keepalive` do `L4b_http/http_proxy_heartbeat` phát; khi không opt-in thì không heartbeat và client/proxy phải có thời gian chờ headers đủ dài cho giới hạn đã chọn. Theo dõi ASGI disconnect trong thời gian chờ, hủy tác vụ upstream và chờ cleanup. Sau khi chuyển iterator live thì `ClosingStreamingResponse` tiếp quản việc đóng. Không thay status sau khi headers đã commit.

Giữ burst cooldown ≥3 lỗi/900s và progressive backoff 45→90→180s. Một lỗi lẻ không xoay/hạ ưu tiên key. Chế độ này làm tăng thời gian tới nội dung đầu tiên lên toàn bộ thời gian sinh; retry tăng latency và có thể phát sinh phí upstream cả khi attempt lỗi không có usage. Không bảo đảm thành công khi upstream liên tục lỗi. RAM tối đa thực tế còn gồm parser/canonical/sidecar overhead ngoài tổng wire-byte budget; cần chọn giới hạn/concurrency phù hợp máy.

## 4. Đưa vào vận hành không cắt request

Phiên sửa này chỉ build/test; không deploy/restart/reload router hoặc Harness, không thay catalog/DB live và không gọi upstream trả phí.

Chuẩn bị release 0.7.10 trong thư mục release riêng để tránh thay artifact đang phục vụ. Kiểm phiên bản backend/Web/native và chạy bộ mock offline trước khi chuyển traffic. Nếu hạ tầng đã có reverse proxy/drain: ngừng nhận request mới trên instance cũ, chờ mọi stream hiện hành kết thúc, chuyển request mới sang instance release đã kiểm và chỉ dừng instance cũ khi không còn request. Không khởi tạo hai writer dùng chung catalog/DB nếu chưa có thiết kế vận hành cho phép.

Nếu đang chạy một process trực tiếp và không có front proxy/drain, không tuyên bố zero downtime: cần chặn request mới ở điểm vào có sẵn, đợi active request/stream về 0 rồi đổi process ở cửa sổ bảo trì. Chưa triển khai hoặc kiểm chứng cơ chế hot swap trong phiên này. Bật policy chỉ trên scope nhỏ bằng cấu hình router của release mới; theo dõi failed attempts, recovery budget, latency, usage N/A và cache theo cùng identity. Rollback bằng release trước sau drain tương tự.

## 5. Bằng chứng kiểm chứng

**Lịch sử 0.7.7, đo 2026-12-06.** Kết quả bản vá0.7.8 được ghi riêng tại §6.

Baseline điều tra: 52 tests PASS trước sửa chỉ xác nhận cơ chế lỗi cũ; không dùng thay kết quả bản vá.

- Web build `npm run build`: PASS, 215 modules, bundle 0.7.7; native `cargo build --release --offline`: PASS, 11m37s.
- UI default timeout 5s: 212 PASS/1 timeout Studio, tái hiện riêng 15 PASS/1 timeout. Chạy nguyên suite với CLI `--testTimeout=20000`: **213/213 PASS**, 45 files, 209.79s. Không sửa source/test/config UI để thay timeout.
- Cụm buffer/executor/consumer/probe/bridge: **106/106 PASS**. Terminal/live sau sửa cuối: **62/62 PASS**; chạy cùng architecture: **71 passed, 1 deselected**, 36.29s. Có RED thật trước sửa cho lỗi terminal, body/transport che mất denial, selection gate và giới hạn.
- SDK đang cài nguyên trạng + integration MockTransport/SQLite tạm: **35/35 PASS** (12 SDK + 23 integration), lần cuối 34.58s. SDK `@earendil-works/pi-ai 1.3.0` và mapper Harness `0.2.2-rc.5` nhận baseline là `PI_AI_ERROR`, terminal mới tap/replay là `SERVER`, các denial vẫn `AUTH`/`QUOTA`/`INVALID_REQUEST`; một error finish, không completion giả. Export hook chỉ ở bộ nhớ; hash file cài đặt trước/sau bằng nhau. Receipt: `tests/fixtures/stream-recovery/installed-sdk-receipt.json`.
- Integration xác nhận same key/leg và exact URL/headers/serialized payload/cache identity, giữ inbound encrypted_content; chỉ nội dung/tool attempt thành công, không trùng tool/arguments; không failed sidecar/turn/billing-success. Policy off, denial, cumulative byte/deadline/retry budget, cancel/cleanup và fallback gate đều có test.
- HTTP wait/proxy/architecture: **28 passed, 1 deselected**, 102.91s. Architecture cuối **9 passed, 1 deselected**, 30.48s; B9 sau APPROVED **1 PASS**. B10 riêng **1 FAIL** đúng ba file `ui/AGENTS.md`, `ui/package.json`, `ui/package-lock.json` theo ngoại lệ version/build người dùng cho phép. Không sửa guard hoặc `ui/src/`.
- Design/version cuối: **15/15 PASS**, 5.24s. Review độc lập đã đóng ba P1 mất nguyên nhân terminal khi lỗi IO đến sau; toàn bộ diff source được review và `git diff --check` PASS.
- Bộ regression rộng `python -m pytest -q tests/atoms/ tests/integration/ tests/e2e/ tests/sdk/ tests/test_design_spec.py -k "not test_b10_ui_untouched"` khởi chạy trước khi source đóng băng: **1545 passed, 4 failed, 1 deselected**, 2020.82s. Bốn failure lúc đang sửa: timeout non-stream trả 502 thay 504; live atom tạm 251L; metadata Passed chưa cập nhật; test deadline 0.2s bắt buộc đã dispatch dù deadline có thể hết trong prepare.
- Đã sửa timeout/status và metadata/trần dòng; test deadline vẫn buộc fail-closed/zero content/zero sidecar/zero turn/zero active stream, chỉ chấp nhận 0 hoặc 1 dispatch vì cả hai hợp lệ theo deadline chung. Chạy lại **đúng bốn case trên source cuối: 4/4 PASS**, 10.05s. Các cụm focused phía trên cũng chạy trên source cuối. Không tuyên bố bộ rộng ban đầu xanh, không cộng các lượt chạy thành một lần full-suite PASS; chưa chạy lại toàn bộ E2E sau khi source đóng băng.

Chưa verify: lưu lượng upstream thật, failure code/durable retry của session Harness gốc, effective retry policy của provider gốc, nguyên nhân nội bộ relay, fallback FAN-5 với payload thật, browser hiển thị live/version của process đang phục vụ và rollout/drain thực tế. SDK offline chỉ chứng minh client hiện có hiểu output router; không chứng minh mọi client hoặc mọi provider tự retry.

## 6. Bản vá exact read-error 0.7.8 (2026-12-07, offline)

Nguồn: [INV-20261207-001 §9.1](../investigations/cases/INV-20261207-001-xing2-oversized-prelude-stream-read-error.md#91-bản-vá-router-078-và-nghiệm-thu-offline-2026-12-07). Agent: **ZCode** (`new-provider-4/default`), Session Ref `9da52091-dc2e-4f10-a351-7346c89801ba`.

### 6.1. Root cause và hợp đồng sau vá

Classifier 0.7.7 không có bằng chứng transient cho exact `code=upstream_stream_read_error`, nên formatter trả stream_error và budget force_stop. Bản vá thêm đúng phép so sánh code vào nhánh transient hiện có trong `app/atoms/L3_protocol_bridge/stream_terminal_error/atom.py`, sau denial/auth/quota/policy/invalid-request. Không dựa vào riêng message `interrupted`, không match substring code, không nhận mọi SSE error là retryable. Exact code với message quan sát, message khác hoặc rỗng đều được xét 502/server_error khi không có bằng chứng mạnh hơn.

- Live đã commit, tap/replay: một terminal lỗi server_error, message bắt đầu `502`, giữ upstream_code và cause đã redact. Giữ reasoning/text đã phát và upstream sequence warning; không completion/[DONE], không dispatch mới để nối response.
- Buffered đã opt-in: classifier mới cho exact lỗi đi vào same-key retry có sẵn trước khi client nhận nội dung. Giữ `(leg_id, cred_id)`, URL/headers/serialized request, tools/history/cache identity/encrypted_content; attempt lỗi bị bỏ toàn bộ content/tools/sidecar, không success turn/billing. Budgets/deadline/cancel/unsupported credential và fallback gates không đổi.
- Shield vẫn `4096 B / 16 chunks`. Prelude tap `response.created` 86089 B vẫn có thể commit byte_limit; bản vá chỉ chuẩn hóa lỗi sau đó, không khôi phục quyền retry sau commit. Không đổi semantics tap/replay hoặc ignore warning/event.

### 6.2. Lệnh và kết quả thực chạy

Chạy PowerShell trong repo; mọi HTTP là mock offline, DB dùng tmp_path:

```powershell
Set-Location .
python.exe -m pytest -q tests/atoms/test_L3_stream_terminal_error.py tests/atoms/test_L3_stream_recovery_budget.py tests/atoms/test_L3_stream_live_sse.py
python.exe -m pytest -q tests/integration/test_stream_recovery_contract.py --tb=short
python.exe -m pytest -q tests/atoms/test_L2_stream_recovery_policy.py tests/atoms/test_L2_error_script_classifier.py tests/atoms/test_L2_error_script_engine.py tests/atoms/test_L2_stream_health_guard.py
python.exe -m pytest -q tests/atoms/test_arch_guard.py --tb=short
python.exe -m pytest -q tests/test_design_spec.py
```

| Phạm vi, đo 2026-12-07 | Kết quả |
|---|---|
| Classifier/budget/live, cùng ba-file command trước sửa | **13 failed, 96 passed, 10.81s**; lỗi đúng tại unknown classification, formatter và eligibility |
| Cùng command sau sửa | **109 passed, 6.57s**; 57 terminal +18 budget +34 live trong một lần chạy |
| Integration full file, fixture đã assert mode thực tế | **38 passed, 39.80s**; buffered kiểm cả hai attempts, live kiểm dispatch duy nhất |
| Integration corrected fixture + classifier trước vá emulated trong process riêng | **13 failed, 25 deselected, 7.98s**; không chỉnh production files |
| Independent review rerun corrected integration | **18 passed, 20 deselected, 30.74s**; replay finding đã đóng |
| Routing policy/error script/health guard | **38 passed, 3.08s** |
| Caller stream/proxy suite (lệnh bên dưới) | **116 passed, 1 failed, 31.02s**; lỗi nền shield 502-vs-400, giữ nguyên assertion |
| Architecture đầy đủ, guard nguyên trạng | **9 passed, 1 failed, 30.41s**; B10 chỉ liệt kê ba file ui/ version/docs đã được cho phép |

**Nhận định SAI → Sự thật ĐÚNG về test:** lượt integration đầu `38 passed in12.28s` dùng tool thường nên alias map rỗng; các case mang nhãn replay thực tế vẫn tap. Không dùng lượt đó chứng minh replay. Fixture sửa dùng reserved `web_search` → `pb_alias_web_search`; wrapper gọi translator thật và assert `_tap_passthrough`/alias map ở cả attempts; downstream unaliasing cũng được kiểm. Lượt **38 passed in39.80s** ở bảng mới xác nhận đầy đủ. RED gốc trước source fix `13 failed, 25 deselected in11.03s` vẫn là lịch sử tap; corrected RED7.98s chạy sau sửa trong process riêng với đúng classifier condition0.7.7 được emulated, không phải rollback file production.

Caller suite đã chạy, không tính thành GREEN:

```powershell
python.exe -m pytest -q tests/atoms/test_L3_stream_buffered_recovery.py tests/atoms/test_L3_upstream_stream_outcome.py tests/atoms/test_L3_stream_and_response_bridge.py tests/atoms/test_L3_stream_sse_consumer.py tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L3_upstream_http_probe.py tests/atoms/test_L3_stream_precommit_shield.py tests/atoms/test_L3_stream_post_byte_outcome.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_L4b_http_proxy_wait.py
```

Failure `test_L3_stream_precommit_shield.py::test_id479_xingchi_prelude_json_error_delta_held_prebyte_no_leak`: assertion cũ đòi status502, nhưng cause chứa `invalid_request_error` và classifier 0.7.7 đã trả400. Bỏ riêng exact-code condition trong bộ nhớ rồi chạy chính test này vẫn **1 failed, 2.28s**, cùng400-vs502; file source không đổi trong probe. Không sửa/hạ/xóa assertion để qua cửa, không thêm skip/xfail hoặc thay logic denial nhằm trả502 sai hợp đồng. Đây là failure có sẵn của working tree 0.7.7, không tuyên bố bộ caller toàn xanh.

SDK cài đặt nguyên trạng (mock fetch offline):

```powershell
$env:DSH_NODE_EXECUTABLE = '<user-home>/AppData/Local/Programs/DeepSeek Harness/DeepSeek Harness.exe'
$env:NH_SDK_NODE_MODULES = '<user-home>/AppData/Local/Programs/DeepSeek Harness/resources/app.asar/dsh/node_modules'
python.exe -m pytest -q ./tests/sdk/test_installed_pi_ai.py
```

SDK RED `-k read_error`: **4 failed, 10 passed, 12 deselected in 9.39s**; exact/alternate × tap/replay nhận PI_AI_ERROR thay SERVER. Full owned file GREEN **26 passed in 19.32s**: original pi-ai1.3.0/Harness mapper0.2.2-rc.5 nhận terminal formatter `server_error` +502 là SERVER, denials giữ AUTH/QUOTA/INVALID_REQUEST. Raw baseline vẫn PI_AI_ERROR. Một error finish, không false completion, giữ reasoning+120 text deltas. [Receipt mới](../../tests/fixtures/stream-recovery/INV-20261207-001-installed-sdk-receipt.json) ghi14 case rows/lệnh/hash trước=sau; receipt lịch sử giữ nguyên. Không sửa SDK cài đặt, hook export chỉ trong bộ nhớ; không coi đây là receipt ZCode.

### 6.3. Version/build và review

Backend `app.__version__`, Python package, Web package/lock, native Cargo manifest/lock và tài liệu hiện hành đồng bộ **0.7.8**. Không sửa UI sản phẩm. Lệnh build/guard ngày2026-12-07:

```powershell
npm --prefix ./ui run build
cargo test --manifest-path ./desktop/flying-logs/Cargo.toml --locked --offline
cargo build --manifest-path ./desktop/flying-logs/Cargo.toml --release --locked --offline
python.exe -m pytest -q ./tests/test_design_spec.py
```

- Web PASS:215 modules, Vite5.01s, bundle `main-B-K2eoBy.js` chứa0.7.8, không warnings.
- Native Windows PASS:18 tests thật (5 geometry+9 contract+4 transport); compile2m06s, release5m01s, không warnings. Artifact `./desktop/flying-logs/target/release/nh-flying-logs.exe`. Không mở GUI hoặc thay process đang phục vụ.
- Design/version guard **15 passed in3.37s**; lượt cuối sau cập nhật recovery/case/INDEX **15 passed in1.78s**. Mỗi lượt độc lập, không cộng vào badge từ các nhóm khác. `git diff --check` cuối sạch; Git chỉ báo chuẩn hóa LF→CRLF. Các Python files mới/untracked cũng parse AST và không có trailing whitespace.
- Review độc lập source không thấy correctness/security regression của exact-code addition; finding replay test fixture đã sửa/đóng với bằng chứng ở bảng trên. Không tuyên bố toàn bộ dirty0.7.7/full-suite đã xanh.

### 6.4. Giới hạn nghiệm thu

Chưa có receipt từ ZCode SDK/session thật, upstream thật hoặc runtime rollout. SDK pi-ai/Harness offline chỉ chứng minh phân loại output router ở SDK đã đo; không chứng minh auto retry của client ZCode. Không bật policy, không sửa runtime/catalog/DB live, không restart/reload/kill process phục vụ, không gửi paid traffic, không sửa installed SDK/Harness/protocol-bridge, không commit/push. Không thiết kế lại oversized-prelude handling hoặc chạy full-suite/E2E toàn repo.

## 7. Chốt commit 0.7.9 (2026-12-07)

Agent: **ZCode** (`new-provider-4/default`), Session Ref `dd489d02-6797-44c5-aa25-c935b0d6e131`. Phạm vi gồm các thay đổi pending 0.7.7/0.7.8 và sửa regression được xác minh trong lượt chốt; §5/§6 giữ nguyên làm bằng chứng lịch sử.

### Root cause và đính chính

- **Nhận định SAI → Sự thật ĐÚNG:** failure shield trong §6 là regression của diff pending 0.7.7 so với HEAD 0.7.6, dù bỏ riêng exact-code condition 0.7.8 vẫn tái hiện. Pre-byte `_pre_byte_term_error` đã quét message có JSON `invalid_request_error` và đổi outer `upstream_error` 502 thành 400. Nay chỉ phân loại structured `code/type/status_code/status/http_status`, rồi extractor fallback; message vẫn giữ/redact đầy đủ. Explicit auth/quota/policy/invalid giữ 401/429/400; post-commit formatter vẫn dùng shared classifier đầy đủ. Không đổi assertion của shield.
- HTTP 400/401/403/429 nhận trước `ReadTimeout` khi đọc body phải giữ status đã xác định. Shared error-script classifier nay không cho timeout lấn 4xx. Buffered dừng với status denial đó, không content/sidecar/turn success.
- Buffered SSE có structured denial `authentication_error`/`insufficient_quota`/`invalid_request_error` nhưng numeric `status_code=504` và message trung tính từng bị chuyển thành TimeoutError, mất terminal code và retry sai. Buffered consumer nay dùng shared classifier trước extractor; outcome giữ terminal evidence trước chuyển timeout và giữ 4xx downstream. Non-recovery callers giữ TimeoutError contract cũ khi error_class timeout hoặc status 504.
- Structured terminal được giữ nguyên trên exception cho budget: explicit numeric `status_code=504` với message trung tính và không code vẫn là transient; unknown terminal nhận extractor-defaulted 502 vẫn dừng. Hai mode được kiểm bằng 4 case (explicit/unknown ×tap/replay), RED **2 failed, 2 passed, 48 deselected, 4.27s** trước sửa truyền evidence.
- 10 integration regression mới RED **10 failed, 38 deselected, 13.73s** trước sửa; sau sửa PASS trong cụm focused cuối. Có một lượt trung gian **77 passed, 1 failed, 12.86s** do non-recovery TimeoutError contract bị đổi; source đã sửa giữ contract cũ, assertion nguyên trạng.

### Lệnh và bằng chứng

PowerShell, từ repo root; mọi HTTP MockTransport và SQLite tạm, SDK cài đặt được đọc nguyên trạng:

```powershell
Set-Location .
$env:DSH_NODE_EXECUTABLE = '<user-home>/AppData/Local/Programs/DeepSeek Harness/DeepSeek Harness.exe'
$env:NH_SDK_NODE_MODULES = '<user-home>/AppData/Local/Programs/DeepSeek Harness/resources/app.asar/dsh/node_modules'
python.exe -m pytest -q tests/atoms/test_L2_stream_recovery_policy.py tests/atoms/test_L2_error_script_classifier.py tests/atoms/test_L2_error_script_engine.py tests/atoms/test_L2_stream_health_guard.py tests/atoms/test_L2_routing_selector.py tests/atoms/test_L3_stream_terminal_error.py tests/atoms/test_L3_stream_buffered_recovery.py tests/atoms/test_L3_stream_recovery_budget.py tests/atoms/test_L3_stream_live_sse.py tests/atoms/test_L3_stream_sse_consumer.py tests/atoms/test_L3_stream_and_response_bridge.py tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L3_upstream_http_probe.py tests/atoms/test_L3_upstream_stream_outcome.py tests/atoms/test_L3_upstream_attempt_io.py tests/atoms/test_L3_stream_precommit_shield.py tests/atoms/test_L3_stream_post_byte_outcome.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_L4b_http_proxy_wait.py tests/integration/test_stream_recovery_contract.py tests/sdk --tb=short
npm --prefix ./ui test -- --testTimeout=20000
npm --prefix ./ui run build
cargo test --manifest-path ./desktop/flying-logs/Cargo.toml --locked --offline
cargo build --manifest-path ./desktop/flying-logs/Cargo.toml --release --locked --offline
python.exe -m pytest -q tests/test_design_spec.py
python.exe -m pytest -q tests/atoms/test_arch_guard.py
```

- Lượt chốt sau giữ structured status: **394 passed, 39.15s** với lệnh focused phía trên thêm `tests/test_design_spec.py` (379 recovery/callers/SDK/integration +15 design/version). Trước đó **392 passed, 2 failed, 45.86s** do assertion mới cấm cả sidecar hợp lệ của attempt success. Đính chính kiểm chứng: success bắt buộc có sidecar chứa `SUCCESS_ONLY`, không có `FAILED_ONLY`; unknown stop bắt buộc không writes. Không thay assertion của các test kế thừa và không thay source để bỏ successful sidecar. Source architecture sau evidence fix: **9 passed, 1 deselected (B10), 23.93s**.
- Design/version riêng: **15 passed, 1.80s**; backend/Python/Web/npm-lock/native/Cargo-lock và docs header cùng **0.7.9**. `git diff --check` sạch.
- Focused recovery/callers/classifier/routing/integration/SDK: **375 passed, 39.52s**. Đây là tập trực tiếp liên quan, không phải full-suite. Các kết quả riêng chồng lấn không cộng vào badge: shield/live/terminal/budget **128 passed, 5.84s**; SDK +executor **54 passed, 18.23s**.
- Lượt đầu trước sửa/cấu hình SDK: **288 passed, 2 failed, 26 errors, 53.88s**. SDK thiếu biến môi trường, chạy đúng env đã PASS; shield regression sửa source. Executor cancellation timing failure không tái hiện ở lượt riêng hoặc lượt focused cuối; không sửa/hạ assertion và không thêm skip/xfail.
- UI: **213 passed /45 files, 79.07s**, CLI timeout 20s theo baseline 0.7.7; có thông báo Lit dev mode. Không sửa UI source/test/config. Web build **215 modules, 9.41s**, `ui/dist/assets/main-mZB4V8Qs.js` nhúng **0.7.9**.
- Native Windows **0.7.9**: **18 tests thật PASS** (5 geometry +9 contract +4 transport; library/doctest target không có test). Test compile **1m16s**; release build **3m58s**. Không mở GUI.
- Architecture đầy đủ trước chỉnh trần: **9 passed, 1 failed**; B10 báo đúng `ui/AGENTS.md`, `ui/package.json`, `ui/package-lock.json` vì đồng bộ version/docs. Lượt source-guard sau thêm denial fix bắt file outcome 251L; đã đưa về 250L, giữ guard nguyên trạng. Không coi B10 GREEN và không che bằng skip/xfail/hook bypass. Lượt cuối outcome +source guards: **12 passed, 1 deselected (B10), 14.62s**; file outcome 250L. Guard B10 giữ nguyên và kết quả fail riêng vẫn được ghi nhận.

### Kiểm chứng lại trước commit (2026-12-07)

Agent: **ZCode** (`new-provider-4/default`), Session Ref `8ad81c2e-88e3-4150-8702-717d9b59038e`. Chạy lại các lệnh §7 với SDK environment như trên; focused command có thêm `tests/test_design_spec.py`:

- Recovery/callers/SDK/integration và design/version: **394 passed, 31.94s**.
- UI Vitest CLI timeout 20s: **213 passed, 45 files, 36.36s**; Web build **215 modules, 3.24s**, bundle `main-mZB4V8Qs.js` nhúng **0.7.9**.
- Native Windows: **18 tests PASS** (5 geometry +9 contract +4 transport), test profile **33.33s**, release build **13.07s**. Target library/doctest 0 test không được tính là nghiệm thu.
- Architecture nguyên trạng: **9 passed, 1 failed, 66.49s**. B10 chỉ báo `ui/AGENTS.md`, `ui/package.json`, `ui/package-lock.json` đã stage; guard yêu cầu worktree UI sạch trong khi quy tắc version bắt buộc thay ba file này. Không sửa guard/assertion, không thêm skip/xfail hoặc bỏ hook; không gọi bộ architecture là GREEN. Người dùng đã xác nhận **Cho phép ngoại lệ B10** để commit/push bộ thay đổi này ngày 2026-12-07.
- Sửa hướng dẫn release ở §4 thành **0.7.9** và đồng bộ badge README với registry **158 atoms APPROVED**. Không rollout hoặc kiểm GUI/live upstream trong lượt này.

### Điều kiện dừng và chưa verify

Dừng commit nếu còn functional regression, thiếu docs/version, secret trong diff hoặc hook chặn; không tắt hook hay thêm skip/xfail. B10 là xung đột giữa guard worktree sạch ui/ và yêu cầu bump package/lock/docs; phải ghi rõ trạng thái khi chốt. SDK tests cần môi trường và đúng phiên bản SDK đã ghi; không coi default pytest không có biến môi trường là nghiệm thu SDK.

Chưa kiểm upstream/client ZCode thật, browser/desktop GUI hoặc rollout/drain; chưa chạy full backend/E2E. Không restart/reload/kill process phục vụ, không đổi runtime/catalog/DB hoặc installed SDK/Harness/protocol-bridge, không gửi upstream trả phí.

## 8. Kiểm chứng provider opt-in (0.7.15, 2026-12-11)

Agent: **ZCode**, Session Ref `17a6827b-03a0-4dac-bcc7-77f251f973b7`. Offline: `httpx.MockTransport`, SQLite `tmp_path`, không gọi upstream trả phí, không đổi catalog/DB live. Lệnh full và số từng file nằm ở [CHANGELOG 0.7.15](../../CHANGELOG.md#0715--2026-12-11).

| Phép kiểm, đo `2026-12-11` | Kết quả |
|---|---|
| Resolver: strict boolean, candidate đầu đủ điều kiện, non-stream tắt, precedence | RED `3 failed` trước sửa → `29/29` sau sửa (cùng file budget) |
| Integration tap/replay × (`upstream_error`, read-error exact/alternate): bật chỉ qua provider, transient rồi same-pair retry thành công | RED `6 failed` trước sửa → nằm trong `58/58` của file |
| HTTP disconnect trước headers: bật qua policy hoặc chỉ qua provider × OpenAI `stream: true` / Gemini `:streamGenerateContent` | RED `1 failed` trước sửa → `16/16`; không phát byte, một upstream call, stream đóng, slot về `0` |
| Persistence/CLI/API: non-bool bị từ chối, partial merge, cờ CLI | RED trước sửa → catalog policy `8`, provider `26`, CLI catalog `10`, CLI provider `9`, HTTP catalog `8` |
| Toàn bộ focused (lệnh ở CHANGELOG) | `322 passed, 1 deselected` (B10), `78.90s` |
| Full UI Vitest + Web build | `229/229`, `46` files, `29.93s`; build `216` modules, bundle nhúng `0.7.15` |
| Native Windows `--release --locked --offline` + guard kiến trúc/design sau cập nhật `ATOM.md` | `nh-flying-logs v0.7.15`, `3m01s`; `24 passed, 1 deselected` (`9` B1–B9 + `15` design/version) |

**Nhận định SAI → Sự thật ĐÚNG:** (1) "form luôn gửi `buffered_stream_recovery: false` là vô hại" — sai: làm gãy hợp đồng không chèn khóa lạ vào `extra` (`m5-features` Item 1, `1 failed/226 passed`); UI chỉ gửi khóa khi bật hoặc khi người dùng đổi switch. (2) "Toggle mặc định đủ cho XING-9" — sai: deadline `120s` là tổng mọi attempt, còn `RL35349` thành công sau `145.542s` ([INV-20261211-004 §3.2](../investigations/cases/INV-20261211-004-xing9-transient-failure-harness-interruption.md)) sẽ bị dừng `buffer_time_limit`; ca ~330s cũng ngoài budget.

Chưa verify: upstream/ZCode thật, rollout/restart, native GUI, browser/thiết bị thật, client tự retry trên lỗi HTTP trước headers, `tests/sdk` và full backend/E2E.

## 9. Hợp nhất phân loại với Session Continuity (0.8.0, 2026-12-13)

Các mục 9.1–9.5 mô tả đường tương thích. P06 bổ sung đường nội bộ ở mục 10.

Bản vá này sửa một bất nhất thực đo: `StreamRecoveryBudget.failure_policy` dùng `st` (HTTP status gốc) để deny mọi 4xx, nên cùng một lỗi `400 upstream_error` cho hai kết quả khác nhau — live retry rồi fallback thành công, buffered dừng ngay lần đầu. Probe offline trước bản vá: live `400 upstream_error` → retry/fallback OK; buffered cùng lỗi → dừng; cả hai + `request_loop_detected` → dừng.

### 9.1 Phân loại dùng chung

`L2_domain/error_script_evidence.classify_evidence()` là nguồn duy nhất cho live, buffered, JSON và recovery. `failure_policy` nay quyết định theo evidence:

```python
relay = st == 400 and not terminal and evidence.relay and cls.failure_kind == 'upstream_relay_error'
denied = (400 <= st < 500 and not relay) or 400 <= evidence.status < 500
transient = not denied and (relay or (terminal and evidence.status >= 500
            and evidence.wire_code == 'server_error')
            or (not terminal and (st >= 500 or isinstance(exc, (TimeoutError, httpx.TransportError)))))
```

Hệ quả: buffered và live cùng nhận/không nhận một lỗi như nhau; một 4xx relay thật (`upstream_error`) vẫn transient ở buffered; auth/quota/policy/invalid thật vẫn dừng; route loop dừng ở cả hai nhưng chuyển domain thay vì phạt key.

Route loop: `error.code == "request_loop_detected"` với `http_status` ∈ {0, 400} → `failure_kind = upstream_route_loop`, `force_next_leg=True`, không retry cùng tuyến, không phạt credential, không áp RC11. Message/hostname/tên provider không tham gia nhận diện; `type: invalid_request_error` của chính lỗi loop không được dùng để suy ra invalid payload.

### 9.2 Precedence policy buffered

1. Policy khớp chính xác `provider_ids` **và** `leg_ids` **và** `client_ids`.
2. Policy khai báo `"global": true` (đúng một policy như vậy).
3. Toggle `provider.extra.buffered_stream_recovery is True`.
4. Không buffer.

`ExecutionOptions.stream_recovery_policies` (tuple) vẫn ưu tiên cao nhất; `()` tắt. Validator: mỗi policy cần scope hoặc `global: true`, không cả hai; không wildcard; chỉ một global.

### 9.3 Ngân sách dùng chung

Buffered nằm dưới `RequestBudget` của request: deadline còn lại là `min(request budget, policy max_duration_s)`. Timeout attempt buffered cũng bị kẹp theo ngân sách chung, nên buffered không thể vượt qua mốc first-content của router. `max_bytes` mặc định là 256 MiB từ 0.8.36 (8 MiB ở mốc 0.8.0); `max_retries` 1 (tối đa 2 dispatch) của policy cũ giữ nguyên.

### 9.4 Không đổi

Payload, prompt_cache_key, prompt prefix, `encrypted_content`, issuer, sidecar staging (chỉ commit attempt thành công), usage/billing (attempt lỗi không cộng), RC11 (buffered không kích hoạt), và việc chỉ phát SSE của attempt hoàn thành hợp lệ.

### 9.5 Kiểm chứng

`tests/atoms/test_L2_error_script_evidence.py` (22), `test_L2_stream_recovery_policy.py` (24), `test_L3_stream_recovery_budget.py` (31), `test_L3_stream_terminal_error.py` (61), `test_L3_upstream_stream_outcome.py` (4), `tests/integration/test_continuity_relay.py` (18) — RED `28 failed/72 passed` và `4 failed/55 passed` trước sửa, `189 passed, 1 deselected` sau sửa. Chi tiết: [SESSION-CONTINUITY §7](SESSION-CONTINUITY.md), [CONTINUITY-INCIDENT](CONTINUITY-INCIDENT.md).

## 10. Quyết định lỗi stream của hồ sơ mới (P06, 0.8.6)

`ExecutionOptions.unified_stream_errors` mặc định `False`. Chỉ kiểm thử nội bộ đặt `True` ở P06. Việc chọn hồ sơ trong bridge thuộc [P07](UNIFIED-RECOVERY-PLAN.md). Không dùng việc có `RequestBudget` để suy ra hồ sơ mới vì cấu hình cũ cũng có ngân sách này.

Trước khi phát kết quả, `handle_attempt_failure` dùng `guard_stream_failure` rồi chạy `step_error_script` một lần với script của leg. Bộ đệm vẫn báo khi chạm giới hạn và tắt RC11. Cờ provider và policy cũ tiếp tục dùng `failure_policy`.

- HTTP 401 cần đúng `code`, `error.code` hoặc `response.error.code` bằng `USER_INACTIVE`, không có bằng chứng mâu thuẫn. Terminal SSE có mã này cũng được nhận diện khi bộ trích xuất mặc định trả 502. Văn bản, JSON nhúng trong message và ngoại lệ đọc body không xác nhận tài khoản mất hiệu lực.
- `standard` xử lý tài khoản mất hiệu lực theo `key_exhausted`, thử key hợp lệ kế tiếp rồi mới xét leg khác. `fail_fast` có thể dừng. Mọi lần gửi vẫn chịu gate, giới hạn lượt và `IssuerFence`.
- 401 mơ hồ, payload sai và terminal không rõ dừng trước custom rule, không tăng streak. Từ `0.8.38`, HTTP `403 client_not_allowed` trước SSE theo bảng `4xx` hoặc custom rule trên direct/buffered mới/cũ, không ép `next_leg` hoặc `stop`; `standard` dừng và giữ403. Giữ failure kind riêng để không tự tăng streak/phạt credential, mutation chỉ theo cấu hình tường minh. Terminal SSE vẫn theo guard denial/unknown. Regression: `tests/integration/test_client_not_allowed_script.py`. 429 thông thường theo script của leg. `insufficient_quota` với subscription chuyển leg theo quota provider, kể cả khi message SSE không nêu nguyên nhân.
- Loop bỏ qua retry và custom rule. Với `standard`, 5xx tạm thời và HTTP 400 relay có bằng chứng cấu trúc được thử lại trên cùng cặp trước khi chuyển leg.
- Từ `0.8.34`, HTTP `404/405` trước SSE tuân theo nhóm `4xx` hoặc custom rule đã lưu cho leg trên cả direct/buffered mới/cũ. Không còn nhánh classifier ép `next_leg`; guard và adapter cũ cũng không ép `stop`. Preset `standard` vẫn là `4xx → stop`. Retry cùng key, đổi key và đổi leg chỉ chạy khi kịch bản chọn; vẫn chịu gate, `IssuerFence`, ngân sách thời gian/lượt gửi/byte và chốt sau commit. Regression: `tests/integration/test_http_4xx_script.py`.
- Từ `0.8.37`, `code=gateway_concurrency_limit` chính xác là relay `502/server_error` trong classifier dùng chung, kể cả terminal SSE thiếu type/status. Trước commit, nhóm `5xx` hoặc custom rule đã lưu quyết định mọi hành động. Không suy từ message trích dẫn, type đơn lẻ hay mã gần giống; bằng chứng auth/quota/policy/invalid vẫn thắng. Guard unknown, ngân sách và chốt sau commit giữ nguyên. Regression cùng mã HTTP/2: `tests/integration/test_http2_stream_script.py`.

Kiểm tra ngoại tuyến bằng `python.exe -m pytest -q tests/integration/test_unified_recovery_errors.py`. Các ca dùng MockTransport, SQLite tạm và translator tap/replay thật.

## 11. Hồ sơ stream (P07, 0.8.7)

Trường `stream` trong `NH_SESSION_CONTINUITY` đánh dấu hồ sơ mới. Ví dụ dưới đây giữ kết quả cho client `cli-a` khi provider đầu tiên đủ điều kiện là `relay`.

```json
{"clients":{"cli-a":{"client_idle_timeout_s":300,"max_dispatches":3,"stream":{"mode":"buffered","provider_ids":["relay"]}}}}
```

- `stream: {}` chọn `direct`. `buffered` không kèm `provider_ids` áp dụng cho mọi provider. Nếu có danh sách, cần ít nhất một ID chính xác, không trùng, không wildcard. `enabled=false` với `stream` tường minh tắt cả bảo vệ phiên và cờ đệm provider. Hồ sơ thiếu `stream` vẫn dùng cơ chế cũ.
- Giữ thứ tự chọn hồ sơ `client > env_client > env_default > system`. Override client cũ thay toàn bộ hồ sơ môi trường. P07 chỉ đọc trường mới từ cấu hình runtime hoặc snapshot trong RAM. Lưu và xem trước thuộc P09.
- Với request stream, tuple `ExecutionOptions.stream_recovery_policies` tường minh vẫn có ưu tiên cao nhất. Khi không truyền tuple, quy tắc `NH_STREAM_RECOVERY_POLICIES` khớp giữ cơ chế tương thích và các trần riêng theo P03. Tiếp theo mới xét `stream`, cuối cùng là công tắc provider. Bridge chốt chế độ một lần sau gate và kiểm tra credential. Chuyển tuyến giữ chế độ đã chọn. JSON giữ nguyên.
- Hồ sơ mới đang bật dùng nhánh lỗi P06. `RequestBudget` tính thời gian từ ingress và đếm lượt gửi thật. `RouteGuard` áp dụng trần provider/leg và phần dự phòng. Bộ đệm mới không đặt thêm trần thời gian hay lượt. Dữ liệu đang giữ không gia hạn chờ nội dung đầu tiên. RC11 tắt khi giữ kết quả.
- Tổng byte upstream đã đọc và đầu ra đã dịch của mọi lần thử được phép bằng 256 MiB từ 0.8.36 (8 MiB tại mốc P07 ban đầu). Vượt một byte trả `buffer_byte_limit` (502), không phát dở. Sidecar chỉ được ghi sau completion, EOF và đóng thành công trong hạn. Đường chuẩn bị không hỗ trợ SSE hoặc dùng Codex OAuth đồng bộ trả 400 trước khi gửi.

Chạy lại bằng `python.exe -m pytest -q tests/integration/test_continuity_incident.py tests/integration/test_unified_recovery_bridge.py`. Các ca dùng đồng hồ giả, SQLite tạm và `MockTransport`. Bài kiểm tra thiếu SSE mô phỏng kết quả chuẩn bị wire không streaming.
