# INV-20261212-001 — td-1 báo tuyến tạm không khả dụng sau reasoning/tool; ZCode dừng ở attempt đầu

| Trường | Giá trị |
|---|---|
| Mã hồ sơ | `INV-20261212-001` |
| Ngày xảy ra / điều tra | `2026-12-12`; bắt đầu `19:14:54.2+07`, router chốt `19:15:41.650+07`, client fail `19:15:42.713+07` |
| Request chính | `req-da545e1bb7d04b4d9198d3429933cee2`; `trc-da545e1bb7d04b4d9198d3429933cee2`; `RL36137`, `ATT43892..43894`, diagnostics `101247..101254` |
| Session / Turn | `530e26e4-f66c-4b00-ad80-145758558751` / router `turn_4_c72b5573` |
| Client / Template | `cli-zcode` / `tpl-zcode`, request `VISION`, routing version `56` |
| Provider / Leg / Model | `prov-api-trungdungth-top` / `td-1` / `deepseek-v4.1-flash`; `openai_responses → openai_responses`, tap thực tế `true` |
| Router | `/health` lúc điều tra: `0.7.15`, routing `56`, catalog revision `459`; startup gần nhất `2026-12-11T18:03:47.888Z` ghi `0.7.15` |
| Phán quyết | `UPSTREAM_PROXY_RELAY_DRIFT` — terminal upstream báo tuyến không khả dụng; `EXPECTED_ROUTING_BEHAVIOR` — live sau commit dừng; bằng chứng client có `CLIENT_INBOUND_ISSUE` về tương thích phân loại/retry sau partial output |
| Phạm vi bằng chứng | Cutoff SQLite `RL36158`, một read transaction `mode=ro`; 10 trước + 9 sau cùng session và td-1; không dùng request khác session thay mẫu |

## 1. Tóm tắt kết luận

Upstream td-1 phát terminal `event:error`, `type=error`, `code=upstream_error`, message:

```text
线路暂时不可用，请稍后重试。 (request id: 202612121214575455785518268d9d6pXMAs7YU)
```

Thông điệp là tuyến tạm thời không khả dụng, hãy thử lại sau. Request ID để tra phía provider là `202612121214575455785518268d9d6pXMAs7YU`; field `provider_request_id` trong DB rỗng. Chưa có provider trace để phân biệt lỗi backend/model/relay pool nội bộ.

Router đã mở shield ở reasoning tại `12:15:07.224Z`, trước terminal khoảng **34.425s**. Tổng latency request **47.445634s**, attempt td-1 **47.243331s**. Live đã phát nội dung nên dừng, không thử FAN-6 trong cùng response. Hai XING bị gate provider session `104/105`, CLI-1 paused; các gate chỉ giải thích tuyến đến td-1.

Client receipt khớp session/thời gian và chứa **exact provider request ID trong message**. ZCode nhận headers HTTP200, reasoning3442 ký tự, sau đó lỗi chuẩn hóa `502 upstream stream failed: ...`, `responseBodySummary.code=server_error`, nhưng adapter ghi `ProviderBusinessError`, `retryable=false`, `canRetry=false`, attempt1/maxAttempts11/maxRetries10; turn failed. Chuẩn hóa lỗi đã có hiệu lực nhưng chưa đủ để client phục hồi.

Các **19 lượt lân cận đều thành công** trên cùng td-1/key. Cache biến thiên trước lẫn sau lỗi; target thiếu usage nên cache **N/A**. Tám ảnh tồn tại nguyên số lượng/bytes estimate qua ba stage telemetry và có trên các success cùng prefix; chưa đủ bằng chứng quy lỗi cho Vision hoặc cache.

## 2. Lệnh tái hiện & truy vấn kiểm chứng

Từ workspace `D:/Code/nh-router`; các lệnh sau chỉ đọc log, không gửi model request:

```powershell
C:/Python314/python.exe -m app.cli --json logs trace req-da545e1bb7d04b4d9198d3429933cee2
C:/Python314/python.exe -m app.cli --json logs diagnostics --request-id req-da545e1bb7d04b4d9198d3429933cee2
```

Truy vấn Python dùng `sqlite3.connect(f'file:{Path(get_settings().db_path).as_posix()}?mode=ro', uri=True)`, `row_factory=sqlite3.Row`, `BEGIN` để giữ snapshot, rồi `rollback/close`; chỉ SELECT/PRAGMA đọc. Không mở secret columns, không giải mã credential.

```sql
-- Cutoff phiên này: 36158. Giữ session_id và leg_id, không thay bằng truy vấn global.
SELECT id,request_id,timestamp,turn_id,leg_id,status_code,input_tokens,cached_tokens,
       latency_ms,key_fingerprint,prefix_hash,provider_request_id,config_version
FROM request_logs
WHERE session_id='530e26e4-f66c-4b00-ad80-145758558751'
  AND leg_id='td-1' AND id<36137
ORDER BY id DESC LIMIT 10;
-- Mẫu sau: thay id<36137 bằng id>36137 AND id<=36158; ORDER BY id LIMIT 10.

SELECT leg_id,request_type,status_code,final_error_class,COUNT(*)
FROM request_logs
WHERE session_id='530e26e4-f66c-4b00-ad80-145758558751' AND id<=36158
GROUP BY leg_id,request_type,status_code,final_error_class;

SELECT a.provider_id,a.leg_id,a.error_code,COUNT(*),COUNT(DISTINCT r.session_id)
FROM request_attempts a JOIN request_logs r ON r.id=a.request_log_id
WHERE a.error_message LIKE '线路暂时不可用，请稍后重试。%'
GROUP BY a.provider_id,a.leg_id,a.error_code;

SELECT snapshot_json FROM routing_versions WHERE version=56;
```

Client receipt đọc bằng phép chiếu JSON chỉ giữ timestamp/event/session/internal request ID, URL, status, counters, error code/message của incident; không in payload, headers hoặc cấu hình token. Nguồn [log ZCode](</C:/Users/ngohu/.zcode/cli/log/zcode-2026-12-12.jsonl#L14664>), chi tiết ở §3.4. Log client không có exact router `req-...`; liên kết bằng session + headers/commit + exact provider ID trong cause, không gọi là direct router-ID join.

## 3. Số liệu thực đo & chuỗi lân cận

### 3.1 Timeline và phân loại lỗi

| Mốc UTC, ngày 12/12 | Bằng chứng |
|---|---|
| `12:14:54.234` | `101247`: inbound VISION metadata |
| `12:14:54.246` | `101248..101249`: XING-9/XING-8 cùng provider bị gate `104/105, xoay ở104` |
| `12:14:54.246` | `101250`: CLI-1 paused, DEBUG, bỏ qua |
| `12:14:54.282 / .379` | `101251..101252`: client_req/upstream_req metadata, attempt3 td-1 |
| `12:15:07.224` | `101253`: shield `non_holdable`, tap=true; giữ3 chunks/1069B, xả4/1312B; trigger `response.reasoning_summary_text.delta` |
| `12:15:41.649` | `101254`: `NH_WIRE_TRACE`, `upstream_mid_stream`, terminal error, không usage |

Upstream timeline đủ **420 events**, `truncated_events=0`: created1 → reasoning item1 → reasoning part1 → reasoning delta372 → function-call item1 → arguments delta38 → reasoning text done1 → part done1 → reasoning item done1 → arguments done1 → tool item done1 → **error1**. Không có `response.completed`.

Observer `anomalies=[]`, `healed_frames=0`, `ok=true`; không sequence regression. Wire schema chỉ lưu `sequence_number:int`, không lưu giá trị thật: không suy exact sequence419 của fixture là dữ liệu live. Error body length150B, fields `code/message/sequence_number/type`; `error_type=error`, `error_code=upstream_error`. Không có bằng chứng native ReadTimeout, DNS lỗi hoặc client disconnect. `warning_count=2` là hai turn-limit gates, `drift_count=0`, upstream attempt warnings0.

`client_res.frame_count=420`, kind `stream_tap_passthrough`, status502 trong trace phản ánh outcome tại translator. Receipt §3.4 mới xác nhận socket headers200 và error client nhận; log502 không đổi headers200 đã phát.

### 3.2 Cùng session và td-1, cutoff36158

Giờ dưới đây là lúc chốt request log, UTC+7. `provider_request_id` rỗng ở tất cả mẫu. Cùng fingerprint `d060ccfb92730aa8`, không lưu secret/key plaintext.

| RL | Giờ +07 | HTTP | Input | Cached | Cache % | Latency s |
|---|---|---:|---:|---:|---:|---:|
| 36127 | 19:10:59.681 | 200 | 247663 | 247064 | 99.7581 | 35.200 |
| 36128 | 19:11:34.799 | 200 | 248291 | 15000 | 6.0413 | 33.512 |
| 36129 | 19:11:52.917 | 200 | 233588 | 233216 | 99.8407 | 17.069 |
| 36130 | 19:12:11.939 | 200 | 234347 | 233472 | 99.6266 | 18.604 |
| 36131 | 19:12:31.617 | 200 | 234558 | 234240 | 99.8644 | 18.435 |
| 36132 | 19:12:52.066 | 200 | 234785 | 234496 | 99.8769 | 19.319 |
| 36133 | 19:13:22.621 | 200 | 235088 | 0 | 0 | 29.519 |
| 36134 | 19:13:41.339 | 200 | 235337 | 0 | 0 | 17.746 |
| 36135 | 19:14:01.965 | 200 | 235634 | 235008 | 99.7343 | 20.147 |
| 36136 | 19:14:53.598 | 200 | 235861 | 0 | 0 | 50.480 |
| **36137** | **19:15:41.649** | **502** | **0** | **0** | **N/A** | **47.446** |
| 36138 | 19:19:27.880 | 200 | 236331 | 512 | 0.2166 | 169.698 |
| 36139 | 19:20:09.306 | 200 | 252870 | 15000 | 5.9319 | 39.826 |
| 36140 | 19:20:23.919 | 200 | 238050 | 237824 | 99.9051 | 13.696 |
| 36143 | 19:21:13.569 | 200 | 480028 | 20286 | 4.2260 | 47.443 |
| 36146 | 19:22:01.708 | 200 | 239410 | 230144 | 96.1297 | 45.641 |
| 36149 | 19:22:21.224 | 200 | 72525 | 14886 | 20.5253 | 9.488 |
| 36151 | 19:22:35.763 | 200 | 73906 | 9600 | 12.9895 | 7.403 |
| 36153 | 19:22:43.697 | 200 | 74260 | 9600 | 12.9276 | 6.830 |
| 36156 | 19:22:58.048 | 200 | 74638 | 59697 | 79.9820 | 6.275 |

- RL36127..36146 có prefix `b3556f1cfc2e518e96efeaac2ccb4843`; RL36149..36156 đổi sang `fa6458c540e3da65134542e40a6b5d36`, turn router reset sang `turn_1_7ffd8177`, TEXT_TOOL và payload nhỏ hơn. Tách nhóm khi so cache; session UUID giống nhau không chứng minh prefix/payload không đổi.
- Cả19 success có completion/usage và anomalies rỗng tại upstream/translator; target không usage. Mẫu cache99.7343% trước lỗi,0% ngay trước,0.2166% ngay sau rồi99.9051%: không đủ chứng minh target làm mất cache hoặc đổi pool. Prefix giống nhau cũng không chứng minh toàn payload giống.
- Session tại cutoff có XING-9 **104 success** (31TEXT_TOOL/73VISION); td-1 **35success +1error** (31VISION success/4TEXT_TOOL success). Tổng140requests. Provider gate104 khớp số success XING trong session; không phải cooldown vì lỗi target.
- Toàn DB quan sát cùng tiền tố message: td-1 có3attempts/3sessions (`upstream_error`,stream_error502), td-2 có1attempt/1session nhưng code khác/rỗng; không gộp thành4 lỗi cùng cơ chế. Các nhóm khác của td-1 gồm327success,3HTTP400,2HTTP500,1HTTP502 `bad_response_status_code`,1timeout504 và113gate rows; không dùng tổng gate rows như upstream calls.

### 3.3 Vision và giới hạn context

Ba diagnostics inbound/client_req/upstream_req đều có **8ảnh**, tất cả tool_result/data_url, dimensions_known8, **782557decoded bytes estimate**,1043424encoded chars,6634116pixels,scan_truncated=false. Không có ảnh bị mất về số lượng/bytes estimate khi dịch; đây là telemetry metadata, không phải chứng minh pixel-by-pixel/body byte identity.

Text observed586945chars trước dịch/586949 sau dịch; request item count477→475 (message66→64, function_call165/function_call_output165/reasoning81 giữ nguyên). Normalization có thay đổi request shape; chưa có raw body để kết luận chính xác hai message nào được hợp nhất hoặc giá trị nội dung. Không suy mất ảnh từ chênh item count vì ảnh đã được đo tại cả ba stage.

Requested max_output218000; routing_estimated_context_tokens178648; catalog max_context/allow_context512000, output cap512000. Đây là giới hạn catalog và ước lượng router, chưa phải giới hạn/token thực vendor. Heuristic256token/ảnh; scenarios680low/6120high chỉ tham chiếu, không thay usage thực. Chưa có evidence context overflow trong terminal.

Mười success trước và năm success đầu sau target cũng có8ảnh/782557B qua ba stage. Vision có mặt trên cả success và failure; không kết luận nguyên nhân từ nhãn VISION. Bốn TEXT_TOOL sau đổi prefix không phải canary bỏ ảnh có kiểm soát.

### 3.4 Receipt client thực tế

Nguồn [log ZCode](</C:/Users/ngohu/.zcode/cli/log/zcode-2026-12-12.jsonl#L14664>), internal request `a36fa31b-aaa9-4741-a89a-6ac1991570c0`, query `01a26a24-926a-7270-b722-6f6713dfcf75`, client turn `turn_7c7d0c8b-75d6-4e5f-9d8e-902938c5f1d2`, UUID session khớp router.

- Dòng14664..14666: request/fetch started `12:14:53.879..12:14:54.051Z`.
- Dòng14667: headers HTTP**200**, `12:15:07.226Z`, sau router commit2ms; dòng14668 first_content `.228Z`.
- Dòng14669: `model.sdk.stream.failed` tại `12:15:42.713Z`,48821ms; historical `baseURL=http://127.0.0.1:8000/v1`, attempt1,maxAttempts11,maxRetries10,reasoningDeltaChars3442,textDeltaChars0,toolCallCount0,retryablefalse; `ProviderBusinessError/PROVIDER_BUSINESS_ERROR`.
- Error message exact: `502 upstream stream failed: 线路暂时不可用，请稍后重试。 (request id: 202612121214575455785518268d9d6pXMAs7YU)`.
- Dòng14672: `model.retry.delay.resolved`, `canRetry=false`,reasonunknown; dòng14673 cleanup.failed chỉ ghi sự kiện, chưa đủ xác định leak.
- Dòng14676: `turn.failed`,UNKNOWN_ERROR; cause adapter `model_request_failed`, `responseBodySummary.code=server_error`, exact cause/message. Không thấy outer recovery dispatch của turn này trong các receipt đã đối chiếu; turn sau bắt đầu12:16:35.818Z với query/client turn khác. Success RL36138 thuộc router turn5, không tính là automatic retry thành công của target.

Client không ghi completed tool call ở attempt lỗi dù translator có38arguments deltas và done; chưa có tool execution receipt tương ứng để kết luận tool đó đã chạy. Không dùng frame done làm bằng chứng side effect đã thực thi. Đi trực tiếp8000, không đi qua gateway8001 theo baseURL lịch sử; không cần kiểm/gán trạng thái gateway hiện tại để chốt điều này.

## 4. Truy vết mã nguồn và cơ chế hai mode

Source HEAD `68c0b0c8b8b3924499d710d656abfe578a96bed6`; Graphify index cùng HEAD. Working tree đã có thay đổi0.7.15 trước phiên, gồm provider recovery resolver; các file dirty liên quan được đọc trực tiếp. Version health/startup không chứng nhận toàn bộ source đang nằm trong RAM giống working tree.

- [Resolver](../../../app/atoms/L3_protocol_bridge/stream_recovery_budget/atom.py#L120): `resolve_stream_recovery(options: Any, client_id: str, selection: Any, enabled: bool) -> StreamRecoveryBudget | None`; chọn candidate đầu đủ static/runtime turn gate và usable credential. Bản dirty0.7.15 có `if _f(extra, 'buffered_stream_recovery') is True:` tại134, chọn provider default chỉ khi không có policy môi trường khớp và không có explicit tuple override. Không chọn provider XING đã bị gate.
- Catalog hiện tại: provider td-1 `buffered_stream_recovery` **absent**, tức mặc địnhfalse; CLI process đọc `stream_recovery_policies_json="[]"`. Đây là trạng thái lúc kiểm, không chứng minh env lịch sử của daemon. Target live đã commit là bằng chứng trực tiếp đường request không được giữ toàn bộ tới completion.
- Routing snapshot56: `XING-9 → XING-8 → CLI-1 → td-1 → FAN-6`, cả TEXT_TOOL/VISION của cli-zcode dùng tpl-zcode. td-1 VISIONallow, `stream_error:[stop]`, `5xx:[retry(1),next_leg]`; snapshot chứa leg state, không chứa toàn bộ provider catalog lịch sử.
- [Post-byte outcome](../../../app/atoms/L3_protocol_bridge/stream_post_byte_outcome/atom.py#L28) và [live generator](../../../app/atoms/L3_protocol_bridge/stream_live_sse/atom.py#L52): lỗi sau commit được chuẩn hóa và chốt stream_error; không dispatch mới để nối hai generation. `5xx` retry trước nội dung không lấn hợp đồng live đã commit.
- [Shield](../../../app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py):16chunks/4096B, reasoning thật mở `non_holdable`; target held1069B chưa chạm cap. Tăng byte cap không giúp sự kiện mở vì nội dung.
- [Terminal classifier](../../../app/atoms/L3_protocol_bridge/stream_terminal_error/atom.py): structured code `upstream_error` là bằng chứng transient sau denial/auth/quota/policy/invalid precedence; message tiếng Trung riêng lẻ không đủ để coi mọi error là retryable.
- [Budget failure_policy](../../../app/atoms/L3_protocol_bridge/stream_recovery_budget/atom.py#L67): terminal transient/server_error có thể retry cùng `(leg_id,cred_id)` trước next_leg nếu buffered được chọn và còn budget; `max_retries=1` chỉ hai dispatch tổng, không thêm fallback vô hạn.
- Liên-repo [translator](</D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py>) parse/observe cả tap/replay; [observer](</D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py>) kiểm sequence riêng với terminal failure. Tap success giữ bytes, terminal lỗi được router thay; replay qua StreamEmitter và unalias. Không ignore event:error hoặc warning.

Kiểm chứng offline hai mode và focused suite được ghi ở §8; không dùng fixture thay raw SSE incident hoặc receipt SDK.

## 5. Nhận định SAI → Sự thật ĐÚNG

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| XING hết lượt gây terminal error của td-1 | Gate chỉ chọn tuyến; td-1 tự phát error sau372reasoning/38tool deltas |
| Wire ok=true nghĩa inference thành công |420events hợp schema/sequence vẫn kết thúc error, thiếu completion/usage |
| HTTP502 trong DB là headers502 client đã nhận | Client receipt xác nhận HTTP200 trước terminal502 chuẩn hóa |
| Router chưa chuẩn hóa lỗi nên client mới dừng | Client nhận server_error + exact502message nhưng adapter vẫn ProviderBusinessError/canRetryfalse |
| maxRetries10 nghĩa turn đã retry10lần | Receipt target chỉ attempt1 rồi turn.failed; không kế thừa số recovery10/10 của ca XING cũ |
|38tool deltas và done nghĩa tool đã chạy | Client log toolCallCount0; cần execution receipt riêng |
|0tokens target là cache0%/không tính phí | Thiếu usage nên cacheN/A, chi phí thực provider chưa biết |
|8ảnh hoặc chênh477→475items chứng minh bridge làm hỏng Vision |8ảnh/bytes estimate giữ qua3stage, có trên15success cùngprefix; item normalization chưa đủ quy lỗi |
| Bật toggle120s là đủ vì failure47s | Success lân cận169.698s đã vượt120s ngay attempt đầu; failure+retry có thể cần hơn217s |
| Cùng session luôn cùng cache prefix |4success sau thuộc prefix khác/turn reset; tách nhóm khi phân tích |

## 6. Phán quyết, giải pháp và hành động

**Phán quyết chính:** upstream báo tuyến không khả dụng sau nội dung; nhóm `UPSTREAM_PROXY_RELAY_DRIFT` theo taxonomy hồ sơ. Chưa đủ chứng cứ định vị sự cố nội bộ provider. **Routing:** `EXPECTED_ROUTING_BEHAVIOR`, không phát hiện bug mới bắt buộc sửa router/bridge trong ca này. **Client:** receipt chứng minh vấn đề tương thích phân loại/retry, chưa chứng minh predicate source nào gây chặn hoặc cleanup.failed làm leak.

**Khuyến nghị làm ngay:**

1. Giữ sticky td-1/key; lượt sau đã thành công trên cùng cặp. Nếu lặp, kết thúc attempt lỗi rồi thử lại từ client, kiểm execution receipt tool trước để tránh lặp side effect. Không đổi `stream_error` live thành retry nối stream.
2. Tra provider bằng model, timestampUTC `12:14:54..12:15:42`, exact provider request ID ở §1. Phiên này chưa gửi liên hệ bên ngoài.
3. Với nhu cầu phục hồi tự động, ưu tiên nghiệm thu **buffered recovery sẵn có với budget được đo**, rồi triển khai cấu hình. Không chỉ tăng `maxRetries` ZCode hoặc đổi nhãn terminal: target đã có cả server_error và maxRetries10 mà vẫn dừng.

**Tùy chọn tối ưu:**

- Hợp đồng [STREAM-RECOVERY](../../backend/STREAM-RECOVERY.md#21-provider-level-opt-in-0715) hỗ trợ provider toggle qua `nhctl provider update <provider-id> --buffered-stream-recovery` và UI. Default120s không phù hợp mẫu này. Muốn budget lớn hơn dùng policy `NH_STREAM_RECOVERY_POLICIES` khớp leg với mọi client cần bảo vệ; policy khớp ưu tiên hơn toggle. Scope chỉ là cấu hình canary/override, không phải điều kiện nguyên nhân hoặc giới hạn thiết kế recovery.
- 240s là **ứng viên canary cho mẫu47.446s+169.698s**, tổng217.144s còn khoảng22.856s cho overhead; không phải sizing chung hoặc bảo đảm P99. Cần đo thêm deadline client trước headers, thời gian/concurrency và byte upstream+translated. Mẫu timeout330s của provider khác vẫn ngoài budget240s.
- Giữ8MiB trần byte nếu đo đủ; tối đa1additional dispatch cho same-pair retry. Nếu muốn cả fallback sau retry cần budget dispatch lớn hơn, vẫn qua gates; cân nhắc chi phí và thời gian. Không hứa FAN-6 thành công với payload thật.
- Cơ chế buffered giữ toàn bộ reasoning/text/tool tới completion, bỏ failed attempt rồi same-pair retry, bảo toàn history/tools/prompt_cache_key/encrypted_content; áp dụng cả tap_mode=False/True. Đổi lấy latency đến output đầu tiên và chi phí retry; không heartbeat trước headers. Nghiệm thu SDK thực, cancel/deadline, không tool/sidecar lỗi hoặc completion giả trước khi bật live.
- Nếu cần output ngay, phải điều tra/kiểm chứng client adapter/runtime sau partial output và chống lặp text/tool; đó là hạng mục riêng. Phiên này không sửa client/Harness.

**Giữ nguyên theo thiết kế:** live post-commit stop, shield caps, sequence observer, cảnh báo/gate, denial precedence, payload/cache identity và không cooldown key sau một lỗi lẻ. Không bỏ ảnh/context hoặc ép capability dựa trên giả thuyết chưa chứng minh.

**Đã thực hiện:** CLI trace/diagnostics, đọc SQLite mode=ro, runtime JSONL và client receipt theo metadata, health loopback, snapshot56, đối chiếu10trước/9sau, phân tích source và offline probes/tests. Chỉ bổ sung hồ sơ/chỉ mục Markdown; giữ các thay đổi working tree có trước phiên, không sửa source/catalog/runtime, không restart, không gọi upstream trả phí, không commit/push. Docs-only không nâng version.

## 7. Điều kiện dừng / dấu hiệu phải mở lại thành Bug Fix

- Mở bug router/bridge nếu capture cho thấy retry mạng/nối generation sau live commit, completion giả, mất usage thật, tool/sidecar của failed buffered attempt lọt client, đổi pair/payload ở same-pair retry, hoặc tài nguyên tiếp tục chạy sau cancel.
- Mở investigation client nếu canRetryfalse/server_error tiếp tục xuất hiện, hoặc cleanup.failed đi cùng leak có số đo; event cleanup.failed đơn lẻ chưa chứng minh leak.
- Tách điều tra cache nếu biến thiên còn tái diễn với exact payload/cache identity và provider trace đủ đối chiếu; prefix hash riêng lẻ chưa đủ.
- Dừng trước paid upstream probes, giải mã secret, sửa live catalog/runtime hoặc restart phục vụ; các thao tác đó không cần cho kết luận phiên này. Dừng và báo nếu DB malformed hoặc thấy secret chưa redact.

## 8. Kiểm chứng và nguồn bằng chứng

- Trace/diagnostics target: diagnostics101247..101254, upstreamATT43894. JSONL router chỉ lặp2gate warnings ở cả main/error file; không tính4dòng là4sự cố.
- SQLite đọc một snapshot cutoff36158; saved metadata gồm19neighbors, session/global aggregates,3stageVision/commit/wire timelines. Các script/evidence tạm nằm ngoài repo trong Temp, không chứa body ảnh/headers/secrets; hồ sơ này giữ số liệu phục vụ tra cứu sau.
- Client evidence: [log ZCode](</C:/Users/ngohu/.zcode/cli/log/zcode-2026-12-12.jsonl#L14664>),14664..14676; exact cause/provider ID và headers/commit corroborate. Không lấy receipt pi-ai của hồ sơ khác thay ZCode.
- Focused suite chạy trên working tree hiện hành: **201 passed in44.06s**. Lệnh:

```powershell
C:/Python314/python.exe -B -m pytest -q -p no:cacheprovider tests/atoms/test_L3_stream_terminal_error.py tests/atoms/test_L3_stream_recovery_budget.py tests/atoms/test_L3_stream_precommit_shield.py tests/atoms/test_L3_stream_live_sse.py tests/atoms/test_L3_stream_buffered_recovery.py tests/integration/test_stream_recovery_contract.py --basetemp=C:/Users/ngohu/AppData/Local/Temp/nh-stream-check-da545-tests --tb=short
```

- **6 exact-message probes PASS**: tap/replay × live/provider-success/provider-repeat-failure, `httpx.MockTransport`, SQLite tạm; chặn socket connect thật sau khi Windows asyncio loop khởi tạo. [Probe](</C:/Users/ngohu/AppData/Local/Temp/nh_stream_da545_probe.py>), [receipt](</C:/Users/ngohu/AppData/Local/Temp/nh-da545-offline-9zd_eatb/receipt.json>), mỗi case có failure-input/downstream SSE trong thư mục receipt. Fixture tổng hợp giữ420events,372reasoning/38arguments và exact terminal/message; **không khớp hoàn toàn thứ tự/lifecycle live**: fixture thêm in_progress, đặt reasoning done trước function call và thiếu tool output_item.done; sequence0..419 là synthetic, không phải sequence quan sát. Dùng để kiểm cơ chế, không coi byte-replay target.

| Probe offline | Tap thực/alias map | Dispatch | Kết quả |
|---|---|---:|---|
| Live tap | true / `{}` |1| Shield non_holdable tại reasoning,1terminal server_error,không completion/DONE,sidecar0 |
| Live replay | false / `pb_alias_web_search → web_search` |1| Cùng kết quả; emitter ghép lifecycle và reasoning vào chunk trigger,unalias đúng |
| Provider-buffered rồi success | cả hai mode, xác nhận mode/alias ở cả2translator |2/case| statuses502→200,same pair/exact URL+headers+serialized request; không FAILED_ONLY/ciphertext/tool lỗi;1success turn |
| Provider-buffered lỗi lặp | cả hai mode, xác nhận mode/alias ở cả2translator |2/case| statuses502→502,downstream SSE0B,không usage/sidecar success |

Classifier exact code trả `(502,"server_error")`; chỉ message tiếng Trung trả `(0,"stream_error")`; invalid_request_error vẫn400. Live tap probe held4chunks/705B, replay held1/410B, khác target held3/1069B vì fixture khác. Cả hai mở vì nội dung, không chạm cap; upstream observer không warning/anomaly. Provider chỉ bật bằng strict extra boolean, không policy override; failed attempt không lộ nội dung rồi retry cùng pair trước success. Các probes chạy nhanh không chứng minh budget120s đủ request thật.

Hai lỗi ban đầu của **probe tạm**, không phải production/tests repo: socket guard chặn Windows socketpair khởi tạo loop; assertion replay quá hẹp đòi trigger chỉ có delta dù emitter ghép lifecycle. Đã sửa probe và chạy đủ6cases; không sửa source/assertions của repository.

- Guard tài liệu/version sau lưu hồ sơ/chỉ mục: `C:/Python314/python.exe -B -m pytest -v tests/test_design_spec.py` → **15 passed in1.31s**, gồm version sync và investigation cases/index sync. Kiểm bổ sung:9mục đúng thứ tự, local links tồn tại, hồ sơ không trailing whitespace. Không cộng201tests và6probes thành full-suite.
- Lượt diff-check đầu phát hiện tool edit chuyển INDEX sang CRLF, làm Git báo trailing whitespace trên mọi dòng. Đã chuẩn hóa lại LF cho hai Markdown của phiên, giữ nguyên nội dung/hard-break lịch sử; kiểm diff cuối ghi nhận riêng. Không thay cấu hình Git để bỏ qua warning.

Tiền lệ: [INV-20261207-003](INV-20261207-003-td1-postcommit-smart-route-stream-failure.md) cùng message nhưng Chat→Responses/replay và subtype smart_route khác; [INV-20261211-004](INV-20261211-004-xing9-transient-failure-harness-interruption.md) về client/server_error, phạm vi shared recovery và provider-toggle0.7.15. Không áp sequence regression/330s timeout của XING lên target này.

## 9. Chưa làm / Chưa verify

Chưa có raw SSE/body target để replay byte-exact hoặc xác minh toàn payload/giá trị sequence; chưa có provider trace xác định root cause nội bộ, token/phí thực của failed attempt hoặc nguồn biến thiên cache. Không chứng minh image bytes identical chỉ từ metadata. Chưa phân tích binary/source ZCode cho predicate ProviderBusinessError/canRetryfalse và cleanup.failed; chưa có execution receipt tool của attempt lỗi. Chưa bật provider recovery, đặt policy240s hoặc nghiệm thu upstream/SDK/cancel/concurrency/latency trước headers với cấu hình đó; chưa kiểm fallback FAN-6 payload thật. Chưa kiểm exact loaded source revision của daemon, full backend/E2E/UI hoặc rollout. Số liệu là snapshot theo cutoff, không phải thống kê các request đến sau.
