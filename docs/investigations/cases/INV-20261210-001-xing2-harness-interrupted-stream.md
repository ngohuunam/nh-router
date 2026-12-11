# INV-20261210-001 — XING-2 stream thất bại sau commit, ZCode không retry

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261210-001` |
| **Ngày xảy ra / điều tra** | Request bắt đầu `2026-12-10T01:41:41.870Z`, kết thúc `01:44:58.608Z` (`08:41:41.870–08:44:58.608 +07:00`); điều tra `2026-12-10` |
| **Request chính** | `req-49b02165518942b8968fae9e94fd942b` · `RL 30848` · `ATT 37186` · diagnostics `84807–84809` |
| **Chuỗi liên quan** | 10 trước + 2 sau trong cùng session và `XING-2`; DB read-only cutoff `request_logs.id=30864` |
| **Session / Turn** | `8aaf38d2-7ba7-495b-88c5-c0f251356240` / `turn_2_3a33ade3` |
| **Client / Template / Leg / Provider** | `cli-zcode` (`zcode`) / `tpl-code-auditor` / `XING-2` / `prov-xingchi-api` / `gpt-6.1-sol` |
| **Giao thức / Tap** | `openai_responses → openai_responses`, `tap_mode=true`; client SDK receipt correlates internal request `393db46f-3f15-43e9-aca4-5afe0bcacb77` |
| **Mã lỗi / Cảnh báo** | Final router log `502 stream_error`; attempt `upstream_stream_read_error`; upstream terminal `response.failed`; 581 `response.function_call_arguments.delta`; no sequence anomaly, no usage. ZCode receipt: HTTP headers `200`, SDK exception `provider_business`, `providerCode=server_error`, `responseStatus=200`, `retryable=false`, `exceptionKind=provider_business`; `turn_error 2045` |
| **Phiên bản Router lúc xảy ra** | Request `config_version=50`; exact running source/build revision chưa có receipt. Source hiện đọc được trong worktree có exact-code handling trong `stream_terminal_error`; không suy ngược revision đang phục vụ từ source hiện tại |
| **Phán quyết** | `UPSTREAM_PROXY_RELAY_DRIFT` (upstream phát terminal SSE failure sau router commit) + `CLIENT_INBOUND_ISSUE`/compatibility gap (ZCode SDK không retry lỗi mà router đã chuẩn hóa thành `server_error`); source remediation/implementation do parent quản lý |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Request `RL 30848` chạy một upstream attempt trên XING-2 trong `196707.707 ms`, rồi log `502 final_error / stream_error`. Wire observer thấy `607` events: prelude text/reasoning, sau đó `581` tool argument deltas và terminal `response.failed` với `upstream_stream_read_error`; `has_usage=false`, `anomalies=[]`, `healed_frames=0`. Diagnostic shield `84808` ghi `non_holdable`, `tap_mode=true`, mở stream sau 10 chunks / 2539 B đã giữ, ở trigger `response.output_text.delta`, tổng 11 chunks / 2740 B. Terminal đến khoảng `185.126 s` sau commit. Khi đã phát nội dung, router live giữ một terminal error và không retry/nối output khác vào stream đó.

Đối chiếu trực tiếp receipt ZCode tại `C:/Users/ngohu/.zcode/cli/log/zcode-2026-12-10.jsonl:1092-1111` khớp request router qua session, timestamp và duration: internal request `393db46f-3f15-43e9-aca4-5afe0bcacb77` bắt đầu `01:41:41.766Z`, nhận response headers status `200` lúc `01:41:53.481Z`, rồi SDK failed sau `197929 ms`. SDK ghi `maxRetries=10`/`maxAttempts=11` nhưng lần này `retryable=false`, `reason=unknown`, `exceptionKind=provider_business`, `providerCode=server_error`, `responseStatus=200`, 581 `tool-input-delta`, `toolCallCount=0`; sau đó delay resolver ghi `canRetry=false` và session ghi `turn_error` sequence `2045`. `emittedRetryBoundaryEvent=true` là telemetry event, không phải bằng chứng đã dispatch retry; diagnostics cũng chỉ có attempt 1. Do đó receipt chứng minh client không tự retry request này và không chuyển phần tool arguments dang dở thành tool call hợp lệ. Cause trực tiếp là upstream terminal failure sau commit; compatibility gap là ZCode phân loại terminal `server_error` trong HTTP 200 SSE thành business error không retryable.

Mười request trước dùng cùng fingerprint và prefix. 8/10 có cached_tokens=0, hai gần nhất `6.5926%` và `6.4378%`; weighted trước đó `7168/533776 = 1.3429%`. Request lỗi thiếu usage nên tỷ lệ cache của nó là **N/A**, không phải 0%. Hai request sau trong cùng session/leg là một `502 stream_timeout` ở turn tiếp theo và một `499 client_disconnected`; không có success sau trong session để xác nhận retry. Đã triển khai gateway giữ attempt đến completion và tự retry lỗi tạm thời; request smoke qua gateway/router đã hoàn tất. Kết quả và phần ZCode session còn chưa verify được ghi ở §9.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Các truy vấn dưới đây đọc DB theo `get_settings().db_path` qua URI `mode=ro`; không lấy payload, token, ciphertext hoặc header thô:

```powershell
Set-Location D:\Code\nh-router
C:\Python314\python.exe -m app.cli --json logs trace req-49b02165518942b8968fae9e94fd942b
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id req-49b02165518942b8968fae9e94fd942b
@'
import json, sqlite3
from app.config import get_settings
conn = sqlite3.connect(f"file:{get_settings().db_path}?mode=ro", uri=True)
conn.row_factory = sqlite3.Row
sid = "8aaf38d2-7ba7-495b-88c5-c0f251356240"
rows = conn.execute("""
SELECT id, request_id, timestamp, turn_id, leg_id, status_code,
       input_tokens, cached_tokens,
       ROUND(100.0*cached_tokens/NULLIF(input_tokens,0), 4) AS cache_pct,
       ROUND(latency_ms, 3) AS latency_ms, key_fingerprint, prefix_hash,
       provider_request_id
FROM request_logs
WHERE session_id=? AND leg_id=? AND id BETWEEN 30838 AND 30858
ORDER BY id
""", (sid, "XING-2")).fetchall()
print(json.dumps([dict(row) for row in rows], indent=2))
print("read_error_frequency", conn.execute("""
SELECT leg_id, COUNT(*) AS attempts, COUNT(DISTINCT request_log_id) AS requests
FROM request_attempts
WHERE error_code='upstream_stream_read_error' AND request_log_id<=30864
GROUP BY leg_id ORDER BY leg_id
""").fetchall())
conn.close()
'@ | C:\Python314\python.exe -I -
```

Tra ngược: [INDEX](../INDEX.md), [SPEC](../../../SPEC.md), [INV-20261207-001](INV-20261207-001-xing2-oversized-prelude-stream-read-error.md), [INV-20261207-002](INV-20261207-002-xing2-postcommit-sequence-regression-cache-variance.md), [INV-20261203-001](INV-20261203-001-xing2-midstream-failed-sequence-regression.md). Hồ sơ đã được đăng ký trong INDEX và SPEC.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1. Request, commit và terminal

| UTC ngày 2026-12-10 | Bằng chứng |
|---|---|
| `01:41:41.866Z` | `84807`: `CLI-1` bị gate do paused; diagnostic, không phải upstream attempt |
| `01:41:41.870Z` | Attempt 1 bắt đầu; attempt duration `196654.187 ms`; provider request IDs `108598527a52341ca5191e05ee0be83c, aa85c16e-5190-41fc-b955-749df6b381db` |
| `01:41:53.481Z` | `84808`: `NH_STREAM_PRECOMMIT_COMMITTED`, `non_holdable`, `tap_mode=true`, 10 chunks/2539 B buffered, trigger `response.output_text.delta`, 11 chunks/2740 B released |
| `01:44:58.607Z` | `84809`: `NH_WIRE_TRACE`, terminal `upstream_mid_stream`, `607` events, `581` argument deltas, `response.failed`, usage absent, anomalies empty, `ok=true` |
| `01:44:58.608Z` | Request log finalized `502`, latency `196707.707 ms`, final class `stream_error`; single attempt `stop` |

Receipt `C:/Users/ngohu/.zcode/cli/log/zcode-2026-12-10.jsonl:1092-1111` ghi start `01:41:41.766Z`, headers `200` tại shield timestamp, SDK failure sau `197929 ms`, `581` tool-input deltas, `toolCallCount=0`, `retryable=false`, `maxRetries=10` nhưng `canRetry=false`; đây là downstream SDK evidence, khác với router translator `client_res`.

### 3.2. Mười request trước và hai request sau

Cả 12 hàng đều cùng `session_id`, `XING-2`, key fingerprint `e2137ebb583010fa`, prefix `0ad1565b09e0b207dd17229c2fc828fb`. `provider_request_id` được giữ để correlation upstream. `cache % = cached_tokens / input_tokens`.

| RL | Turn | HTTP | Input | Cached | Cache % | Latency ms | Provider request ID |
|---:|---|---:|---:|---:|---:|---:|---|
| 30838 | `turn_2_3a33ade3` | 200 | 50330 | 0 | 0.0000 | 32607.992 | `f6af4ac205f9e987efc48a928b51fcab, e9af1190-5d8f-4b9b-911b-6df2c6ee66ca` |
| 30839 | `turn_2_3a33ade3` | 200 | 50791 | 0 | 0.0000 | 15797.633 | `5636c92f9042b1b43c434baedfd00b91, e6d5246d-f636-4765-81c0-355b0fa8fd3f` |
| 30840 | `turn_2_3a33ade3` | 200 | 51017 | 0 | 0.0000 | 35886.992 | `d3a4d7229ff477d90b77d3925dd30251, 5aa2db2b-a1e1-4893-872b-57b3c0791240` |
| 30841 | `turn_2_3a33ade3` | 200 | 51562 | 0 | 0.0000 | 25474.803 | `414132cc5b0528a342c332057e11050e, c95fc15f-f3b3-446d-a4f0-2880981b1f48` |
| 30842 | `turn_2_3a33ade3` | 200 | 51904 | 0 | 0.0000 | 38525.554 | `d4e7cb5b3418307902d86de55af44a7b, 34a4b075-1358-4a4b-9e9a-399d40ae9889` |
| 30843 | `turn_2_3a33ade3` | 200 | 57080 | 0 | 0.0000 | 51724.695 | `240773e6e74691f00da9331f207638af, 48e7ea37-e7a9-4f88-8e06-db850de84f4f` |
| 30844 | `turn_2_3a33ade3` | 200 | 58194 | 0 | 0.0000 | 65724.050 | `6576ea536bd5361cfdd51fd7c5df9bd2, 2f6da2ca-afc6-4ba3-8744-0603d80e7358` |
| 30845 | `turn_2_3a33ade3` | 200 | 52863 | 0 | 0.0000 | 172125.393 | `a664c98f6abfca6b8eb01e3d3cbee060, f30ecabc-77bc-4318-855b-646aac8bc3dc` |
| 30846 | `turn_2_3a33ade3` | 200 | 54364 | 3584 | 6.5926 | 38398.399 | `161ac1031881c3ba350bc8e442252a2b, 6ca6c462-d81a-41ce-b35a-c21925d73a5c` |
| 30847 | `turn_2_3a33ade3` | 200 | 55671 | 3584 | 6.4378 | 71198.848 | `c5426a4efbef7eaf61ff4c1736ebe25e, 0a2ea3ea-f251-4883-82e2-7dd9408d23ef` |
| **30848** | `turn_2_3a33ade3` | **502** | **0** | **0** | **N/A** | **196707.707** | `108598527a52341ca5191e05ee0be83c, aa85c16e-5190-41fc-b955-749df6b381db` |
| 30852 | `turn_3_0f9a1bf3` | 502 | 0 | 0 | N/A | 313147.415 | `0672c0fce39ef5332cb844d3e7b25de6, 417ea9aa-7375-4e6c-a681-69b1d2bfe55f` |
| 30858 | `turn_3_0f9a1bf3` | 499 | 0 | 0 | N/A | 131931.732 | `d64af3e9f58f096b5017c9c8193a5799, e554d948-ae52-4988-a313-c642e5af5382` |

Mười trước có weighted cache `7168/533776 = 1.3429%`; 8/10 lượt cache 0%. Lỗi chính không có usage nên cache target N/A. Hai request sau đều ở turn 3, cách request chính khoảng 311s và 618s tính từ lúc kết thúc request chính; chúng không phải success sau failure. DB cutoff có 40 requests trong session: 37 success và 3 lỗi tổng cộng, tất cả XING-2.

Các success RL30849–30851, RL30853–30857 xen trong thứ tự DB thuộc session khác và `XING-5`; không được tính là retry/success của client ZCode. Không có request success sau failure trong session này tới cutoff.

### 3.3. Client identity và tần suất

SQLite catalog chỉ đọc cho thấy `cli-zcode` có tên `zcode`, enabled, gán `TEXT_TOOL`/`VISION` tới `tpl-code-auditor`; `cli-dsh` có tên `dsh`, gán tới `tpl-dsh`. Request chính lưu `client_id=cli-zcode`, `client_label=zcode`, `template_id=tpl-code-auditor`, `src_proto=openai_responses`, `session_source=header:x-session-id`, `turn_source=payload:user_turn`. Do đó nguồn cấu hình client là ZCode, không phải client `cli-dsh` của DSH. Request schema/diagnostics không lưu inbound User-Agent hay raw headers, nên không xác định app bằng UA; receipt ZCode parent gửi là bằng chứng bổ sung.

Tần suất retained tới `request_log_id<=30864`: exact `upstream_stream_read_error` có 29 attempts trên 29 requests: `XING-5=15`, `XING-2=10`, `XING-1=2`, `FAN-3=1`, `FAN-5=1`. Toàn retained `request_logs` có 353 lỗi trên 30,864 rows (`status_code>=400`); đây là DB hiện có, không phải incidence theo thời gian/population và không chứng minh cùng root cause.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

Graphify index tại commit `7cf85bb2c2b8c042541e8fa0ea275b31f14ea204` được dùng trước khi đọc source; HEAD khớp index ở đầu điều tra. Các source dưới đây được đọc trực tiếp do worktree có thay đổi từ agent khác; Graphify không phải bằng chứng cho mọi thay đổi hiện hành.

- `app/atoms/L3_protocol_bridge/stream_live_sse/atom.py`: tạo shield với tap mode được xác định từ giao thức và alias map; parse/observe upstream, terminal trước commit có thể ném pre-byte failure, terminal sau byte đầu được format thành một lỗi downstream. Finalizer ghi outcome và request/attempt metadata; không có dispatch retry trong live iterator.
- `app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py`: mặc định 16 chunks / 4096 B; giữ lifecycle và text delta holdable đến khi gặp nội dung thật, non-holdable hoặc limit. Case commit do `non_holdable`, không phải oversized prelude.
- `app/atoms/L3_protocol_bridge/stream_terminal_error/atom.py`: working tree hiện có nhánh exact `error.get('code') == 'upstream_stream_read_error'` sau auth/quota/policy/invalid guards, phân loại 502/server_error. Bằng chứng live RL30848 vẫn là log `stream_error`; config version 50, exact runtime source chưa được receipt xác nhận.
- `D:/Code/protocol-bridge/src/protocol_bridge/__init__.py`: `tap_mode = (src_proto == dst_proto) and not unalias_tools`. Cùng proto Responses và không alias tools khiến tap true.
- `D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py`: `feed_sse_line` quan sát upstream rồi parser; tap trả dòng SSE gốc, replay phát canonical events qua emitter. Terminal được giữ ở parser; `finalize` không commit sidecar cho stream terminal lỗi.
- `D:/Code/protocol-bridge/src/protocol_bridge/stream_responses.py`: parser nhận `error`/`response.failed` và lưu terminal error; không bỏ qua terminal này.
- `D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py`: sequence observer kiểm tra monotonically increasing sequence; case này không có anomaly. `wire_trace ok=true` là kết quả observer/schema, không khẳng định client đã nhận thành công hoặc tự retry.
- `tests/integration/test_stream_recovery_contract.py`: `test_live_reasoning_120_deltas_one_terminal_no_completion` tham số hóa tap/replay để xác nhận một terminal, không completion giả. `test_policy_off_remains_live_no_network_retry` xác nhận policy off không dispatch thêm; buffered recovery tests kiểm cả hai mode và same-pair behavior.
- Contract hiện tại [STREAM-RECOVERY](../../backend/STREAM-RECOVERY.md) mô tả live sau commit không retry; buffered recovery opt-in có giới hạn. Acceptance offline không chứng minh ZCode SDK retry semantics; receipt ZCode ở case này cho thấy exact failure không retryable ở client.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI cần tránh | Sự thật ĐÚNG |
|---|---|
| `NH_WIRE_TRACE ok=true` nghĩa request hoàn tất hoặc client sẽ retry | Trace chứng minh cấu trúc observer hợp lệ; có terminal upstream error. ZCode receipt ghi SDK `retryable=false`, `toolCallCount=0`, `turn_error 2045` |
| Cache 0 ở log failure nghĩa upstream cache miss | Failure thiếu usage; cache N/A |
| Các success xen giữa các RL là retry/success của request ZCode | Chúng thuộc session khác, client/leg `XING-5`; cùng session chỉ có `502` rồi `499` sau đó |
| Mọi lỗi `server_error`/HTTP 502 đều được ZCode tự retry | Với receipt này, response headers 200 + terminal `server_error` được SDK phân loại `provider_business`, `retryable=false` |
| Gọi `client_res` bằng chứng bytes nhận tại socket | Đây là output translator; downstream SDK receipt mới chứng minh HTTP 200 và lỗi phía SDK |
| Có thể suy định danh app từ User-Agent | DB không lưu inbound UA/header; catalog/request metadata xác định client profile `cli-zcode`, receipt là bằng chứng SDK riêng |
| Source hiện tại chứng minh chính xác source/process chạy tại thời điểm request | `config_version=50` và worktree source có thể khác runtime; chưa có build/process receipt lịch sử |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Giải pháp đã triển khai:** Gateway loopback độc lập nằm trước router, giữ riêng từng streaming attempt tới terminal completion hợp lệ. Khi upstream ngắt, lỗi đọc hoặc trả lỗi tạm thời, gateway bỏ toàn bộ output attempt lỗi rồi gửi lại cùng body/auth/session, backoff 1–30 giây. ZCode chỉ nhận nội dung từ attempt thành công, tránh chạm content boundary đã khóa retry ở SDK. Provider `new-provider-4` đã chuyển sang cổng 8001; timeout SDK cấu hình 24 giờ. Chi tiết triển khai, kiểm thử và giới hạn xác minh tại §9. Router live vẫn giữ hợp đồng không nối hai attempt sau commit.

**Tùy chọn tối ưu:** Cùng parent và ZCode xác định mapping lỗi/business-vs-transient sao cho lỗi provider `server_error` retryable theo contract thực tế, hoặc xác định tầng SDK không retry response-status 200 SSE; cần kiểm receipt sau thay đổi. Không thay toàn cục mọi lỗi business thành retryable nếu chưa giữ denial/auth/quota/policy precedence.

**Giữ nguyên theo thiết kế:** Giữ warning/terminal cause và sequence; giữ Cache-Safe identity `(XING-2, key fingerprint)` và payload/history. Live tap/replay sau commit chỉ phát một terminal, không chạy lại attempt. Không tăng shield cap để xử lý lỗi xảy ra sau commit; cap không làm lỗi upstream biến mất. Policy buffered là opt-in, phải giữ cùng pair/payload/cache identity và có giới hạn. Cả tap=true và replay=false đều cần acceptance; tap chỉ đổi pass-through bytes thành canonical output khi có aliasing.

**Đã thực hiện:** CLI trace/diagnostics, SQLite URI `mode=ro`, đối chiếu 10 request trước và 2 sau, source/SDK probes; triển khai gateway và cập nhật endpoint/timeout/autostart như §9. Request smoke dùng credential hiện có trong bộ nhớ để gọi router; không in/lưu credential trong báo cáo. Không ghi DB trực tiếp, không sửa source router hoặc binary ZCode. INDEX/SPEC đã cập nhật.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Nếu thấy live router dispatch attempt khác sau khi đã phát nội dung, nối output giữa attempts, hoặc phát completion giả / thực thi tool từ attempt thất bại: dừng rollout và mở bug router/bridge.
- Nếu buffered recovery làm lộ tool args/content của attempt lỗi, duplicate tool call, đổi key/leg/payload/cache identity, retry denial, hoặc vượt deadline/byte/retry budgets: dừng nghiệm thu.
- Nếu ZCode receipt sau remediation vẫn `retryable=false`/`toolCallCount=0`, hay không có receipt đầy đủ chứng minh một lần retry và kết quả, coi compatibility gap chưa đóng.
- Nếu xuất hiện cache degradation kéo dài cùng key/prefix hoặc exact failures tăng tập trung theo cửa sổ thời gian, thu thập chuỗi mới và provider evidence; metadata hiện tại chưa chứng minh nguyên nhân cache/pool.
- Nếu SQLite read-only lỗi/corrupt hoặc phát hiện secret chưa redaction thì dừng điều tra theo guide. Không gặp dấu hiệu này trong truy vấn đã chạy.

## 8. Chưa làm / Chưa verify

- Đã đọc trực tiếp `C:/Users/ngohu/.zcode/cli/log/zcode-2026-12-10.jsonl:1092-1111`; các dòng tương quan request/session, response headers 200, SDK failure, retry decision=false và turn_error. Chưa kiểm tra toàn bộ file/hash hoặc mọi sự kiện session ngoài cửa sổ này.
- Chưa có raw SSE/payload hoặc inbound UA/header vì không lưu trong DB; chưa xác định hop nội bộ upstream nào phát terminal, cũng không kết luận sequence hay cache variance gây lỗi.
- Chưa có receipt rollout/build/process chứng minh exact router source/config đang chạy khi request phát sinh. Worktree hiện có exact-code classifier trong source nhưng không dùng để suy lịch sử runtime.
- Không có success cùng session sau failure; không chứng minh client auto retry. Dữ liệu cuối cùng trong cùng session/leg sau đó là `RL 30852` 502 và `RL 30858` 499.
- Các mục phía trên ghi nhận cửa sổ lịch sử của request. §9 có smoke live gateway/router thành công bằng HTTP client độc lập; chưa có lượt từ runtime ZCode để xác nhận end-to-end.

## 9. Bản sửa và bằng chứng triển khai (2026-12-10)

### Tái lập probe SDK cài đặt (chốt commit 2026-12-11)

PowerShell, dùng bundle ZCode đã cài và Node có sẵn, từ repo root `D:/Code/nh-router`:

```powershell
$env:DSH_NODE_EXECUTABLE = 'C:/Program Files/nodejs/node.exe'
$env:NH_ZCODE_BUNDLE = 'C:/Users/ngohu/AppData/Local/Programs/ZCode/resources/glm/zcode.cjs'
C:/Python314/python.exe -m pytest -q D:/Code/nh-router/tests/sdk/test_installed_zcode.py
```

`NH_ZCODE_BUNDLE` là override tùy chọn; mặc định probe tìm bundle tại đường dẫn cài đặt trên. `tests/sdk/installed_zcode_probe.cjs` chỉ dùng Node builtins, trích 26 symbol hàm minified rồi chạy trong VM với frame synthetic và policy seam tường minh. Không chạy entrypoint bundle, network hoặc sửa profile; hash trước/sau chỉ xác nhận file không bị sửa, không pin revision. Bundle cập nhật có thể đổi symbol: nếu extraction lỗi thì dừng và kiểm lại source, không skip assertion. Lượt chốt **9/9 PASS, 5.47s**; đây là tập riêng của phiên này, không phải số **46** lịch sử phía dưới. Chưa có nghiệm thu end-to-end từ runtime/session ZCode chỉ nhờ probe này.

### Bằng chứng triển khai lịch sử

- Đã triển khai gateway độc lập `D:/Code/customization/stream-recovery-gateway/gateway.py` phiên bản `0.1.0`, listen `127.0.0.1:8001`, upstream cố định `127.0.0.1:8000`. Không restart router hoặc sửa DB live.
- Streaming giữ riêng từng attempt trong spool (2 MiB RAM, giới hạn 64 MiB), chỉ phát output sau terminal completion hợp lệ. Lỗi stream tạm thời/EOF/HTTP 408, 425, 429 và 5xx gửi lại cùng request body và các header auth/session; backoff 1–30 giây, không giới hạn số attempt. Mỗi attempt có deadline 1.200 giây. Client cancel đóng attempt và spool; tool calls của attempt lỗi không được phát.
- Denial/auth/quota/invalid và response.incomplete dừng với lỗi rõ ràng. Không ghép output hai attempt, không tạo completion giả. JSON nonstream giữ passthrough; SSE nén được giải mã trước khi kiểm completion.
- `deployment.py apply` exit 0; endpoint đúng provider `new-provider-4` đã đổi từ `http://127.0.0.1:8000/v1` sang `http://127.0.0.1:8001/v1`. Các token URL khác được giữ nguyên, ghi file có kiểm tra concurrent change. Có lệnh `deployment.py rollback` hoàn tác endpoint, timeout và startup.
- Đã đọc lại `C:/Users/ngohu/.zcode/cli/config.json:14`: `modelStream.idleTimeoutMs=86400000` (24 giờ), giữ cấu hình plugins. Schema cài đặt chỉ chấp nhận số dương, nên không dùng 0. Đây là thời gian hữu hạn, không phải vô hiệu hóa watchdog.
- Đã xác nhận HKCU Run `NHStreamRecoveryGateway` trỏ `C:\Python314\pythonw.exe D:\Code\customization\stream-recovery-gateway\supervisor.py`; supervisor singleton theo Windows mutex và tự khởi động lại child. Sau khi cắt khỏi job của phiên, supervisor được chạy tách rời (`DETACHED_PROCESS|CREATE_NEW_PROCESS_GROUP|CREATE_NO_WINDOW` bằng `pythonw.exe`); `verify_detached.py` kill child uvicorn rồi supervisor tự dựng child mới, `/health` trả đúng service/version/target và PID supervisor không đổi. Dịch vụ không còn phụ thuộc job của phiên; HKCU Run phủ lần đăng nhập sau.
- Kiểm chứng cuối (một lượt): gateway `22 passed` (70,31 giây, hai cảnh báo deprecation thư viện websockets) + probe SDK cài đặt + design spec = `46 passed` trong 8,88 giây trước khi thêm drill. `gateway.py` nhận endpoint qua `GATEWAY_LISTEN_*`/`GATEWAY_TARGET_*` để drill tiêm lỗi; mặc định vẫn là loopback `8001 → 8000`. Suite gateway gồm 12 lần lỗi liên tiếp rồi success, không lộ tool output lỗi, giữ body/auth/session, TCP heartbeat/cancel, gzip, timeout khi chờ headers, HTTP retry và resource guard.
- **Live smoke:** `live_smoke.py` dùng cấu hình provider hiện có, gửi prompt ngắn không có tool qua `8001 → 8000`. HTTP 200, `response.completed`, 8.392 giây, 16026 B, router request `req-85b79f2670104457a8fdefd5e30a4ef3`; health từ 0 lên `requests=1, attempts=1, completed=1, retries=0, active=0`. Receipt tại `D:/Code/customization/stream-recovery-gateway/live-smoke-receipt.json`. Đây là thành công live, không phải phép thử gây lỗi upstream thật.
- **Fault drill (upstream cắt thật):** `fault_drill.py` dựng upstream giả phát prelude + partial text rồi abort socket ở attempt 1, client chỉ nhận một HTTP 200 liên tục: `upstream_attempts=2`, `retries=1`, `completed=1`, `permanent_failures=0`; text partial không xuất hiện, đúng một `response.completed`. Receipt `D:/Code/customization/stream-recovery-gateway/fault-drill-receipt.json`.
- **Giới hạn còn mở:** Chưa có receipt từ runtime ZCode sau đổi endpoint; `tasklist` không thấy `ZCode.exe`. Timeout được đọc khi tạo adapter; phiên cũ chưa được restart/retry qua API chính thức. Orca runtime metadata vắng mặt, còn API DSH đang chạy là hệ thống khác với session ZCode này. Không coi smoke HTTP hoặc probe hàm SDK là end-to-end của phiên ZCode, và không cam kết mọi loại lỗi đều tự phục hồi.
- Đổi lại, client nhận nội dung/tool sau khi một attempt hoàn tất; thời gian chờ không có text delta tăng. Giữ identity request giúp tránh thay đổi prefix, nhưng router vẫn có thể đổi key/leg theo policy sức khỏe hiện có giữa các request; gateway không cam kết pin credential nội bộ của router.
