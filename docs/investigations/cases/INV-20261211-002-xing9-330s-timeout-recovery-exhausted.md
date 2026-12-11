# INV-20261211-002 — XING-9 timeout khoảng 330 giây sau commit, ZCode cạn recovery trên đường trực tiếp

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261211-002` |
| **Ngày xảy ra / điều tra** | `2026-12-11`; attempt chính `05:56:30.394–06:02:15.140Z` (`12:56:30.394–13:02:15.140 +07:00`) |
| **Request chính** | `req-f09594890251475693c417ad163f2f5e` / `trc-f09594890251475693c417ad163f2f5e`; `RL 33511`, `ATT 40639`, diagnostics `92126–92129` |
| **Chuỗi liên quan** | 10 request trước và 1 sau cùng session/leg; snapshot đầu `max(RL)=33550`, cutoff cuối cố định `RL<=33580`; 92 request trong session tại cutoff cuối |
| **Session / Turn** | `35d1fe2b-912b-4f6c-ade5-e7a9485ad587` / `turn_3_6205194c`; lượt sau `RL33577` ở `turn_4_0f9a1bf3` |
| **Client / Template / Leg / Provider** | `cli-zcode` / `tpl-zcode` / `XING-9` / `prov-xingchi-api` / `gpt-6.1-sol`; `VISION`, Responses → Responses |
| **Identity** | Target key fingerprint `bb5609e4d5d2c60b`, masked `sk-••••••••d18e`; prefix `eb6e8b99ea1725ff4d5a6ad00984f360`; config version `56` |
| **Provider request IDs** | `af1ce0bc7f071e8b28210ad45c7fc648, 61dd04b4-f23e-4ef6-bafb-07dd7cd59876` |
| **Lỗi / Cảnh báo** | Router log `502 stream_error`, `upstream_error`, `Upstream response stream timed out`; `NH_WIRE_ANOMALY`, `non_monotonic_sequence_number (0 <= 4)`, `sidecar_issuer_mismatch` |
| **Phiên bản** | Source/worktree và `/health` khi điều tra: `0.7.13`, HEAD `7cf85bb2c2b8c042541e8fa0ea275b31f14ea204` có dirty changes tồn tại trước phiên. Chưa có build receipt chứng minh chính xác source runtime lịch sử |
| **Phán quyết** | `UPSTREAM_PROXY_RELAY_DRIFT` + `EXPECTED_ROUTING_BEHAVIOR` sau commit; client outer recovery đã thử lại tới budget, đường request gốc bỏ qua gateway `8001`; `KEEP_WARNING` |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Nguyên nhân trực tiếp quan sát được là **upstream phát `response.failed` với `code=upstream_error` và thông báo timeout sau khi router đã mở stream**. Target có đúng 6 events: `response.created → response.in_progress → response.output_item.added → response.content_part.added → response.output_text.delta → response.failed`. Frame lỗi dùng `sequence_number=0` sau sequence 4; parser/observer giữ cảnh báo, không biến stream thành thành công.

Shield đã commit tại `05:56:45.030Z`, lý do `non_holdable`, `tap_mode=true`, từ delta text đầu tiên; terminal đến `06:02:15.139Z`, chênh **330.109 giây**. Tổng request **344.722 giây**, một upstream attempt `stop`. Đây là **terminal SSE do upstream gửi**, khác với việc chỉ nhìn chữ timeout rồi kết luận router ném native `httpx.ReadTimeout` hoặc cần tăng `NH_ROUTER_UPSTREAM_READ_TIMEOUT`.

Lỗi có tính lặp lại: tới cutoff `RL33580`, cùng session có **77 request 200, 12 request 502, 3 request 499**. Cả 12 lỗi 502 đều có cùng 6-event timeline, sequence `0 <= 4`, không usage, và terminal tới **330.002–330.342 giây sau commit**. Khoảng thời gian ổn định gợi ý deadline ở phía relay/upstream; chưa có log nội bộ provider để xác định hop hoặc cấu hình tạo deadline.

Receipt ZCode khớp thời điểm headers/commit và session: internal request `af943a2c-80b5-44b0-84f6-9d0e8be181aa`, historical `baseURL=http://127.0.0.1:8000/v1`. SDK adapter ghi `canRetry=false`, nhưng tầng runtime bên ngoài ghi **`streamRecoveryRetryNumber=10`, `streamRecoveryMaxRetries=10`**. Vì vậy lần này đã có recovery bên ngoài adapter, tới giới hạn 10; không áp kết luận “client chưa retry” của hồ sơ ngày 10/12 cho request này. Đường request chính đi trực tiếp router, không đi qua gateway `8001`.

Hai success lân cận giữ cache `79.7525%` và `79.7497%`, trên hai fingerprint đang dùng. Failure không có usage nên cache **N/A**. `sidecar_issuer_mismatch` có cả trên success `RL33509`, còn nhiều timeout khác không có warning này; dữ liệu hiện có không xác lập quan hệ nhân quả giữa warning/cache và timeout.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Chỉ truy vấn metadata qua CLI hoặc SQLite URI `mode=ro`; không đọc/giải mã credential, không phát request trả phí.

```powershell
Set-Location D:/Code/nh-router
C:/Python314/python.exe -m app.cli --json logs trace req-f09594890251475693c417ad163f2f5e
C:/Python314/python.exe -m app.cli --json logs diagnostics --request-id req-f09594890251475693c417ad163f2f5e
@'
import json, sqlite3
from pathlib import Path
conn = sqlite3.connect(Path("D:/Code/nh-router/data/nh_router.db").as_uri()+"?mode=ro", uri=True)
conn.row_factory = sqlite3.Row
conn.execute("BEGIN")
sid, target, cutoff = "35d1fe2b-912b-4f6c-ade5-e7a9485ad587", 33511, 33580
cols = """id,request_id,timestamp,turn_id,leg_id,status_code,input_tokens,cached_tokens,
ROUND(100.0*cached_tokens/NULLIF(input_tokens,0),4) cache_pct,
ROUND(latency_ms,3) latency_ms,key_fingerprint,prefix_hash,provider_request_id"""
before = conn.execute(f"SELECT {cols} FROM request_logs WHERE session_id=? AND leg_id=? AND id<? ORDER BY id DESC LIMIT 10", (sid,"XING-9",target)).fetchall()
after = conn.execute(f"SELECT {cols} FROM request_logs WHERE session_id=? AND leg_id=? AND id>? AND id<=? ORDER BY id LIMIT 10", (sid,"XING-9",target,cutoff)).fetchall()
print(json.dumps([dict(x) for x in list(reversed(before))+after], indent=2))
print([tuple(x) for x in conn.execute("SELECT status_code,COUNT(*) FROM request_logs WHERE session_id=? AND id<=? GROUP BY status_code",(sid,cutoff))])
print([tuple(x) for x in conn.execute("SELECT leg_id,error_code,COUNT(*) FROM request_attempts WHERE error_message=? AND request_log_id<=? GROUP BY leg_id,error_code",("Upstream response stream timed out",cutoff))])
conn.rollback()
conn.close()
'@ | C:/Python314/python.exe -
```

Tra ngược đầu phiên không thấy request này trong [INDEX](../INDEX.md) hoặc [SPEC](../../../SPEC.md). Tiền lệ liên quan: [INV-20261210-001](INV-20261210-001-xing2-harness-interrupted-stream.md) về adapter retry boundary/gateway; [INV-20261207-002](INV-20261207-002-xing2-postcommit-sequence-regression-cache-variance.md) về sequence regression và cache; [INV-20261209-001](INV-20261209-001-xing5-timeout-then-td2-client-disconnect.md) về phân biệt native read timeout và disconnect. Không dùng kết quả live hoặc receipt cũ thay cho bằng chứng request mới.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1. Timeline target

| UTC ngày 2026-12-11 | Bằng chứng |
|---|---|
| `05:56:29.960` | ZCode `request_started`, internal ID `af943a2c-80b5-44b0-84f6-9d0e8be181aa` |
| `05:56:30.164` | SDK fetch bắt đầu |
| `05:56:30.386` | Diagnostic `92126`: CLI-1 paused; đây là gate diagnostic, không phải một network attempt trên CLI-1 |
| `05:56:30.394724` | ATT40639 bắt đầu XING-9; fingerprint `bb5609e4d5d2c60b` |
| `05:56:30.486` | Diagnostic `92127`: bỏ hydration sidecar khác issuer; expected fingerprint `fe95641b026e`, actual `00d2bb64e5f8` |
| `05:56:45.030` | Diagnostic `92128`: shield `non_holdable`, `tap_mode=true`; giữ 4 chunks/979 B, xả 5 chunks/1179 B do `response.output_text.delta` |
| `05:56:45.031–.034` | ZCode nhận HTTP headers 200 rồi first content; receipt ghi `textDeltaChars=1`, không có tool call hoàn tất |
| `06:02:15.139` | Diagnostic `92129`: upstream terminal `response.failed`, seq `0 <= 4`; `terminal_seen=true`, `has_usage=false`, `ok=false` |
| `06:02:15.140` | RL33511 finalized 502, latency `344722.241 ms`; attempt latency `344509.877 ms`, `script_action=stop` |
| `06:02:16.178` | SDK failed, duration `346218 ms`, adapter attempt 1; outer runtime recovery đã tới `10/10` |

`status_code=502` trên log là kết quả cuối của stream, không phải bằng chứng HTTP headers 502 đã được gửi xuống client. Receipt xác nhận headers là **200**, đúng thời điểm shield mở. Wire `client_res` chỉ phản ánh translator; receipt SDK mới xác nhận bên nhận.

Runtime JSONL tại `data/logs/nh-router.jsonl:8792–8801` có 5 emission ban đầu và 5 emission cuối cho cùng sidecar warning, trong khi DB dedupe còn một diagnostic. `request_attempts.warnings_count=5`, request `warning_count=2` gồm một sidecar warning và một wire anomaly. Không cộng hai file JSONL giống nhau thành hai sự cố độc lập.

### 3.2. Mười request trước và một sau, cùng session và XING-9

Tất cả 12 hàng cùng prefix `eb6e8b99ea1725ff4d5a6ad00984f360`. Ký hiệu identity trong bảng: **A** = fingerprint `19c6748f22393f80`; **B** = fingerprint `bb5609e4d5d2c60b`. Thời gian là **timestamp hoàn tất log**, không phải thời gian dispatch. Hàng lỗi thiếu usage ghi N/A.

| RL | Kết thúc UTC | HTTP | Key | Input / Cached | Cache % | Latency giây | Provider request IDs |
|---:|---|---:|---|---|---:|---:|---|
| 33405 | `05:10:17.597` | 502 | A | 0 / 0 | N/A | 343.605 | `9951307eb41bf3c66db69e0c9141e1e7, 041e0367-8b07-47c5-8206-b93cd0198477` |
| 33435 | `05:16:56.821` | 502 | A | 0 / 0 | N/A | 388.888 | `91e3f175c6ea7abcb2911e005eb37248, c5eba516-0d62-42a0-b1a3-4f40e3c77e75` |
| 33478 | `05:22:43.818` | 502 | A | 0 / 0 | N/A | 344.317 | `e0ff0ee3f58e661732011644774d021a, fbb52693-87e7-48b4-8018-abb8f27e6e64` |
| 33496 | `05:28:30.537` | 502 | B | 0 / 0 | N/A | 343.577 | `5c0293dfd383fef8896c77dd3161b90f, acc04bc4-31c3-45b2-9870-26c2f98c8927` |
| 33505 | `05:30:32.544` | 200 | A | 180417 / 143887 | 79.7525 | 119.991 | `b934310a210a5269a80ea9b21b7c0366, 2b4c6262-c26c-4a0d-b4bf-b9c6a3fee58b` |
| 33506 | `05:36:17.120` | 502 | A | 0 / 0 | N/A | 343.972 | `57de518bb09bed347c29a203f7729158, 214ea60b-3d29-4cb6-ad2a-7e9dff8bedd2` |
| 33507 | `05:42:04.969` | 502 | A | 0 / 0 | N/A | 344.542 | `b935b204606a692783c2b73a07767864, 2da6a9a3-7a55-4f51-8ac4-00252af4411a` |
| 33508 | `05:47:52.876` | 502 | A | 0 / 0 | N/A | 345.410 | `4cff8d363b2061f44284df69d99d9a67, da501d92-6ac5-40cc-8b41-cfabd7a43bdf` |
| 33509 | `05:50:43.654` | 200 | B | 185252 / 147738 | 79.7497 | 168.374 | `50c279f43580ca1b5244c8a3cd2b3089, 5a0301ed-eaad-463c-91ec-528de2a588b5` |
| 33510 | `05:56:28.623` | 502 | A | 0 / 0 | N/A | 343.617 | `d90da6629288aa415f64c28e0fe4b850, 8e45a707-1afc-448e-acce-b29f01a558fd` |
| **33511** | **`06:02:15.140`** | **502** | **B** | **0 / 0** | **N/A** | **344.722** | `af1ce0bc7f071e8b28210ad45c7fc648, 61dd04b4-f23e-4ef6-bafb-07dd7cd59876` |
| 33577 | `06:16:40.675` | 502 | A | 0 / 0 | N/A | 343.314 | `2b0dde6b52042a6b06aab4f9a5a4e15b, 3d93e7ca-032b-477b-b050-b0813a652d63` |

Có đủ 10 request trước; chỉ có 1 sau tại cutoff `33580`, không dựng thêm các hàng chưa tồn tại. Toàn bộ request trước/target trong bảng ở turn 3; `RL33577` ở turn 4, request ID `req-1d45e55b5ddf42889c6a4e2e5d8a68a1`. Hai success có weighted cache `291625/365669 = 79.7511%` (tính lại từ token tổng), không có dấu hiệu cache sụt trong các mẫu có usage này. Prefix hash giống nhau không chứng minh toàn bộ payload byte-identical hoặc mọi upstream pool giống nhau.

Cả 12 lỗi 502 trong session, gồm thêm `RL33338`, `RL33339` trước cửa sổ bảng, đều có đúng timeline 6 events như target. Thời gian sau commit lần lượt: `330.069`, `330.043`, `330.039`, `330.342`, `330.015`, `330.002`, `330.074`, `330.064`, `330.079`, `330.068`, `330.109`, `330.020` giây. Hai success có `response.completed`/usage, lần lượt 78 và 104 events; success thứ hai cũng có sidecar mismatch.

### 3.3. Cooldown và tần suất

`NH_STREAM_BURST_COOLDOWN` cho cùng credential của key A (`cred-dee24f217d56`) ghi rõ `burst_count=3`, `cooldown_seconds=45.0` tại:

- `05:22:43.805Z`, RL33478; request kế tiếp RL33496 dùng B.
- `05:47:52.854Z`, RL33508; request kế tiếp RL33509 dùng B và thành công.
- `05:56:28.601Z`, RL33510; target RL33511 dùng B.

Đây là chuyển key **sau ngưỡng lỗi lặp**, không phải round-robin hoặc đổi key sau lỗi đầu. Health state được theo dõi theo `(leg_id, cred_id)` trong cửa sổ 900s; success đủ 60s reset history của đúng pair. Lỗi rơi khỏi cửa sổ trượt cũng có thể khiến lần cooldown tiếp theo lại ở mức 45s. Không suy mọi lần cooldown phải nối tiếp 45→90→180 nếu các lỗi cũ đã hết cửa sổ.

Toàn retained DB tới `request_log_id<=33580`, exact message `Upstream response stream timed out` có **32 attempts**: XING-9 `upstream_error=12`, XING-5 `upstream_error=8` và code rỗng `8`, FAN-5 `stream_timeout=1`, XING-2 `stream_timeout=1`, XING-4 code rỗng `1`, XING-8 code rỗng `1`. **Cùng message không đủ chứng minh cùng cơ chế**; chỉ nhóm XING-9/session này được kiểm timeline đầy đủ. Không dùng số đếm retained này làm tỷ lệ lỗi toàn hệ thống.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

Graphify repo `ngohuunam/nh-router` tại commit `7cf85bb2c2b8c042541e8fa0ea275b31f14ea204` khớp HEAD; graph dùng trước khi đọc source. Worktree dirty đã tồn tại trước điều tra; không suy source hiện tại chứng minh revision lịch sử của process. Các vùng L3 liên quan do nhánh kiểm chứng độc lập đọc/probe, kết quả cụ thể ở §9.

- [stream_live_sse/atom.py](../../../app/atoms/L3_protocol_bridge/stream_live_sse/atom.py): `iter_live_sse_stream` parse/observe terminal trước khi phát. Khi shield đã mở, live không dispatch attempt mới và không nối output response khác; formatter gửi một terminal downstream.
- [stream_precommit_shield/atom.py](../../../app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py): cap 16 chunks/4096 B không chạm ở target. Delta text đã là non-holdable; tăng cap không thay đổi việc commit bởi nội dung. Log chỉ lưu loại event, không giữ text; receipt chỉ cho biết một ký tự, chưa biết ý nghĩa ký tự đó.
- [stream_post_byte_outcome/atom.py](../../../app/atoms/L3_protocol_bridge/stream_post_byte_outcome/atom.py): outcome sau commit chạy error script theo stream-started contract; target là `stream_error → stop` thay cho pre-byte `5xx → retry(1) → next_leg`.
- [stream_terminal_error/atom.py](../../../app/atoms/L3_protocol_bridge/stream_terminal_error/atom.py): phân loại terminal giữ denial precedence, chuẩn hóa lỗi downstream; status/message formatter và mã status ghi log phải đọc đúng từng tầng, không trộn với HTTP headers đã commit.
- [stream_health_guard/atom.py:54](../../../app/atoms/L2_domain/stream_health_guard/atom.py#L54): `record_mid_stream_failure` giữ timestamps theo pair, threshold 3/900s, backoff 45→90→180s. [Dòng 92](../../../app/atoms/L2_domain/stream_health_guard/atom.py#L92) reset pair khi success duration >=60s.
- `D:/Code/protocol-bridge/src/protocol_bridge/__init__.py`, `turn_state.py`, `stream_responses.py`, `wire_trace.py`: tap được xác định từ proto/alias map; tap giữ success frames, replay qua emitter; observer vẫn giữ upstream sequence anomaly. Router có thể thay terminal sau translator, nên không xem `client_res.frame_count=6` là số frame thực tế SDK nhận nguyên trạng.

Snapshot routing **version 56** có `tpl-zcode.leg_ids = [XING-9, XING-8, CLI-1, td-1, FAN-6]`, `stop_on_turn_limit=false`, không có override XING-9 trong `leg_overrides`. Catalog XING-9 hiện dùng preset `standard`: `5xx=[retry(1),next_leg]`, `timeout=[next_leg]`, `stream_error=[stop]`, `4xx=[stop]`. Catalog chỉ giải thích hợp đồng hiện tại; actual ATT40639 `stream_error/stop` và shield commit là bằng chứng đường chạy chính. Không có attempt trên XING-8/td-1/FAN-6 trong request này vì failure xảy ra sau commit, không phải do các leg đó đã được gọi rồi lỗi.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI cần tránh | Sự thật ĐÚNG |
|---|---|
| Có chữ timeout nên router chạm read timeout 300s | Upstream gửi terminal `response.failed/upstream_error`; 12 mẫu lỗi tới khoảng 330s sau delta đầu, khác bằng chứng native ReadTimeout |
| `canRetry=false` nghĩa client không có retry | Adapter dừng, nhưng outer runtime ghi recovery `10/10`; đây là hai tầng khác nhau |
| Gateway đã triển khai hôm trước nên request mới chắc đi qua nó | Receipt request mới ghi historical baseURL `8000`, đi trực tiếp router; health `8001` hiện tại chỉ nói liveness lúc kiểm |
| Đổi toàn bộ `stream_error` sang `next_leg` sẽ cứu live stream | Sau khi nội dung đã phát, ghép attempt khác sẽ phá hợp đồng; cần buffer/recovery trước khi phát hoặc retry một request mới ở tầng thích hợp |
| `0 cached_tokens` ở failure là cache miss | Không có usage/input tokens, cache N/A; hai success quanh lỗi vẫn gần 79.75% |
| Sidecar mismatch là nguyên nhân timeout | Timeout có cả khi không warning; RL33509 có warning mà vẫn complete/usage; warning phản ánh bỏ hydration khác issuer |
| Sequence reset là nguyên nhân đã chứng minh của timeout | Reset và terminal cùng frame upstream; cảnh báo xác nhận bất thường wire, chưa chứng minh quan hệ nhân quả |
| Log request 502 nghĩa client nhận HTTP headers 502 | Receipt ghi headers200 ở thời điểm shield commit; lỗi cuối ở trong SSE |
| Một upstream attempt trong router nghĩa toàn ứng dụng chỉ thử một lần | Mỗi router request có một ATT; outer runtime có thể tạo nhiều router request khác nhau |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Khuyến nghị làm ngay:** dùng provider request IDs và cửa sổ `05:56:30–06:02:15Z` để đối soát phía `prov-xingchi-api`: vì sao relay chỉ phát một text delta rồi dừng bằng timeout khoảng 330s, có deadline/queue/vision processing nào chạm ngưỡng. Phạm vi đã chứng minh là lỗi terminal upstream lặp trên XING-9 và hai key; chưa xác định code nội bộ provider gây lỗi. Đối soát này không đổi prompt/payload/key, không ảnh hưởng Cache-Safe hoặc tap/replay.

**Khuyến nghị phục hồi phía client:** kiểm tra đường vào trước khi kỳ vọng gateway che lỗi. Request gốc dùng `http://127.0.0.1:8000/v1`; nếu tiếp tục dùng giải pháp gateway của [INV-20261210-001 §9](INV-20261210-001-xing2-harness-interrupted-stream.md#9-bản-sửa-và-bằng-chứng-triển-khai-2026-12-10), cần xác nhận dịch vụ `8001` chạy, provider ZCode thực tế trỏ `8001/v1`, và receipt của phiên mới xác nhận đường này. Các file liên quan nằm ở `D:/Code/customization/stream-recovery-gateway/supervisor.py`, `deployment.py`, `gateway.py` và cấu hình provider ZCode. Phiên điều tra này chỉ đề xuất, chưa thay endpoint hoặc khởi động dịch vụ. Acceptance cần fault drill offline và receipt end-to-end, không chỉ `/health`. Giữ body/session/tools/history/encrypted_content, không phát content/tool của attempt lỗi; cả tap/replay đều phải qua kiểm thử. Gateway không tự pin credential nội bộ router, và retry kéo dài có thể tăng thời gian chờ/phí; cần budget/cancel/cleanup theo hợp đồng đã chọn thay vì chỉ tăng số retry vô hạn để che nguyên nhân.

**Tùy chọn tối ưu:** router có policy `NH_STREAM_RECOVERY_POLICIES` theo [STREAM-RECOVERY](../../backend/STREAM-RECOVERY.md). Nếu chọn buffer tại router thay cho tầng ngoài, scope hẹp `client_ids=[cli-zcode]`, `leg_ids=[XING-9]`, giữ same-pair retry/payload/cache identity và nghiệm thu client deadline. Default tổng budget120s thấp hơn cả timeout330s, nên không sao chép ví dụ default với kỳ vọng chờ được lỗi này rồi retry. Cần chọn budget phù hợp tổng các attempts, tối đa1h theo schema, byte/concurrency limits và deadline client; không tự bật live trong phiên điều tra. Không áp dụng cả nhiều tầng retry mà thiếu budget tổng. Các atom liên quan: `stream_recovery_budget`, `stream_buffered_recovery`, `stream_terminal_error`; cấu hình policy, không cần đổi parser để ignore warning.

**Giữ nguyên theo thiết kế:** giữ shield16chunks/4096B, `stream_error=stop` sau commit, sequence warning, sidecar issuer guard và ngưỡng cooldown3/900s. Target đã chuyển key sau lỗi lặp, không cần xoay thêm chỉ vì một failure. Không rút gọn context/tools, không thay cache prefix, không đổi toàn bộ400/4xx thành retry hoặc next-leg. Cache-Safe luôn xét theo `(leg_id,cred_id)`; kiểm cả `tap_mode=False/True` thật, không suy mode từ tên test.

**Đã thực hiện trong phiên:** tra tiền lệ, CLI trace/diagnostics, SQLite read-only, đối chiếu 10 trước+1sau, provider IDs/cache/prefix/timeline/cooldown, đọc runtime JSONL, đối chiếu receipt ZCode/gateway, probe synthetic offline hai mode, tạo hồ sơ và cập nhật INDEX. Không sửa source router/bridge/client, catalog hoặc DB live; không restart/reload process, không gửi paid upstream, không commit/push. Các thay đổi source/version/UI sẵn trong worktree thuộc công việc trước phiên.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Nếu capture chứng minh router tự dispatch/nối attempt sau nội dung đã phát, phát completion giả hoặc làm thực thi tool của attempt lỗi: mở bug router/bridge, dừng rollout remediation đó.
- Nếu buffered/gateway để lộ partial text/tool của failure, retry denial/auth/quota/invalid không đúng hợp đồng, đổi payload/cache identity, vượt budget hoặc giữ socket sau cancel: dừng nghiệm thu.
- Nếu cấu hình provider đã trỏ8001 nhưng receipt vẫn8000, xác minh provider được chọn và adapter được tạo lại trước khi kết luận gateway hoạt động cho phiên đó.
- Nếu timeout330s tiếp tục trên nhiều request/key, cần log phía provider hoặc fixture/capture phân biệt hop và deadline; tăng timeout ở router/client riêng lẻ chưa phải bằng chứng sửa đúng nguyên nhân.
- Nếu SQLite read-only báo corrupt hoặc gặp secret chưa redaction: dừng điều tra theo guide. Những truy vấn đã dùng không gặp dấu hiệu này.

## 8. Chưa làm / Chưa verify

- Chưa có raw SSE/payload hoặc nội bộ relay để xác định ký tự delta đầu tiên, vì sao đợi330s, có heartbeat trong thời gian đó hay hop nào sở hữu deadline. Metadata không chứng minh router read timeout hiệu lực lịch sử.
- Chưa có raw payload byte hashes để chứng minh các outer retries gửi cùng body. Cùng session/turn/prefix chỉ là correlation, không thay chứng cứ request bytes.
- Chưa có receipt success sau target trong cửa sổ cố định; request duy nhất sau target tại cutoff là lỗi turn4. Số liệu live có thể tiếp tục tăng sau cutoff.
- `/health` router0.7.13 và gateway liveness lúc điều tra không phải historical build/process receipt.
- Chưa triển khai hướng xử lý, sửa routing/provider, khôi phục gateway, restart client hoặc gọi provider thật để gây lỗi. Không dùng offline probe thay live end-to-end.
- Chưa chạy full backend/E2E hoặc rebuild UI vì phiên chỉ ghi tài liệu điều tra; kết quả kiểm chứng focused và design được ghi tại §9.

## 9. Bằng chứng kiểm chứng và receipt bổ sung

### 9.1. Receipt client và tình trạng gateway

Nguồn `C:/Users/ngohu/.zcode/cli/log/zcode-2026-12-11.jsonl:9911–9937`, được kiểm lại bằng phép chiếu JSON chỉ giữ metadata. Session log có thể dùng tiền tố `sess_` nhưng UUID khớp router. Correlation qua session/start/headers/end/duration; log client không chứa exact router request ID, không tuyên bố join trực tiếp bằng `req-f095...`.

- Dòng9911: `request_started` lúc05:56:29.960Z; dòng9914 headers200 lúc05:56:45.031Z; dòng9915 first content05:56:45.034Z.
- Dòng9930: `model.sdk.stream.failed`, duration346218ms, requestId `af943a2c-80b5-44b0-84f6-9d0e8be181aa`, baseURL8000, adapter attempt1, maxRetries10/maxAttempts11, retryablefalse, textDeltaChars1/toolCallCount0.
- Dòng9932: `model.network.failed`, query `01a262de-e1a0-7871-ba84-415b547aee72`, iteration13, recoveryRetryNumber10/max10, from `5a5f4d64-9bdc-4589-a59e-9a9ab93e9364`. Dòng9933 `canRetry=false`. Dòng9936–9937 persist `turn_error` (sequence4431 theo receipt nhánh client), rồi `turn.failed`.
- Exception dòng9937: `UNKNOWN_ERROR → AiSdkModelAdapterError/model_request_failed → ProviderBusinessError/PROVIDER_BUSINESS_ERROR`; context `exceptionKind=provider_business`, `providerCode=server_error`, `responseStatus=200`, `retryable=false`. Không suy code numeric504 từ receipt này; code504 bên dưới là kết quả probe source hiện tại.
- Success RL33505 tương quan internal request `51e10373-6d97-45d7-acb3-e12c4d419e82`, recovery6; success RL33509 tương quan `f24489c4-b4f8-4605-8369-2aa108a68144`, recovery9. Cả hai cùng query/iteration13. Bộ đếm recovery tồn tại qua success/những bước tiếp theo của iteration; chưa đọc source ZCode để chốt mọi quy tắc tăng/reset. Không gọi cửa sổ này là11 adapter retries của cùng một HTTP call hoặc11 lần người dùng bấm retry.

Cấu hình hiện tại được đọc chọn lọc từ `C:/Users/ngohu/.zcode/v2/provider_config.json:29`, nhánh `config.providerConfigRules.providerRules[providerId=new-provider-4].config.api`: `type=openai-responses`, `baseUrl=http://127.0.0.1:8000/v1`; mtime `2026-12-10T05:31:07.412956Z`. `C:/Users/ngohu/.zcode/cli/config.json` hiện vắng key `modelStream`, mtime `2026-12-11T01:18:52.416337Z`; không suy timeout runtime lịch sử từ đây. GET `http://127.0.0.1:8001/health` lúc `2026-12-11T06:16:00.758166Z` báo `WinError 10061` connection refused. Đây là trạng thái **lúc kiểm**, không chứng minh gateway đã down vào thời điểm target. Receipt historical8000 tự nó chứng minh target đi trực tiếp. Cấu hình hiện tại khác ghi nhận triển khai trước ở INV-20261210-001 §9; chưa xác định actor/thời điểm hoàn tác. Không sửa hồ sơ lịch sử để biến trạng thái trước thành chưa từng triển khai.

### 9.2. Probe exact terminal, hai tap mode và live/buffered

Nhánh `wire-probe` chạy script tạm `C:/Users/ngohu/AppData/Local/Temp/wire_probe_task1.py`; receipt `C:/Users/ngohu/AppData/Local/Temp/wire-probe-task1/result.json`. Root đã đọc script/assertions và receipt. Tất cả HTTP qua `OfflineExchange`/MockTransport, DB cô lập trong Temp; không có network upstream thật hoặc source patch. Fixture giữ đúng type/order/sequence và exact terminal `{'code':'upstream_error','message':'Upstream response stream timed out'}`; delta dùng marker synthetic, không phải replay nguyên bytes của request thật.

| Probe | Mode được assert thực tế | Dispatch | Kết quả |
|---|---|---:|---|
| live replay | `_tap_passthrough=false`, aliases `{pb_alias_web_search:web_search}` | 1 | HTTP200; một `event:error`, `code=server_error`, giữ upstream_code; DB502/stream_error/stop; không completed/[DONE], sidecar writes0 |
| live tap | `_tap_passthrough=true`, aliases `{}` | 1 | Cùng hợp đồng lỗi; shield mở vì text delta, giữ upstream warning sequence0<=4 |
| buffered replay | modefalse trên cả2 attempts | 2 | Failed504/retry → cùng fixture leg200; URL/headers/body byte-identical; chỉ success marker/usage được phát, partial lỗi bị bỏ |
| buffered tap | modetrue trên cả2 attempts | 2 | Cùng hợp đồng buffered, attempt lỗi không phát content/tool ra client |

Nuance đo thực: `classify_terminal_stream_error(ERROR) == (504,'server_error')`, vì timeout matcher; `extract_sse_error_status(ERROR) == 502`. Bởi vậy **message terminal downstream** ở hai live probes là `504 upstream stream failed: Upstream response stream timed out`, còn **DB live final status** vẫn502/stream_error. Buffered ghi failed attempt504 rồi success200. Đây là khác biệt giữa formatter/classifier và extractor post-byte, không phải bằng chứng native ReadTimeout hoặc client nhận HTTP headers504. Fixture fail không commit sidecar, không completion giả; final buffered usage chỉ của success: input100/output20/cached80. Kiểm warning sequence ở translator của attempt lỗi kể cả buffered; request-level final log recovered có thể không chứa warning attempt lỗi.

Focused existing tests do nhánh chạy:

```powershell
C:/Python314/python.exe -B -m pytest -q -p no:cacheprovider --basetemp=C:/Users/ngohu/AppData/Local/Temp/wire-focused-task1 tests/atoms/test_L3_stream_terminal_error.py tests/atoms/test_L3_stream_precommit_shield.py tests/atoms/test_L3_stream_live_sse.py tests/atoms/test_L3_stream_post_byte_outcome.py tests/integration/test_stream_recovery_contract.py
```

**168 passed in13.80s**, exit0. Bốn probe synthetic bổ sung đều PASS; không cộng chúng vào số168 hoặc gọi đây là full-suite. Fixture không có lịch sử sidecar foreign issuer nên không tái hiện `sidecar_issuer_mismatch`; warning này được xác minh bằng log target, success lân cận và guard `D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py:557–596`, không suy sự vắng mặt trong fixture phủ định log live. Không sửa assertions/source để đạt PASS.

### 9.3. Kiểm chứng hồ sơ

`C:/Python314/python.exe -B -m pytest -v -p no:cacheprovider tests/test_design_spec.py`: **15 passed in1.63s**, exit0 ở lượt cuối; lượt trước độc lập15passed/2.97s. Bao gồm version consistency và investigation/index guard. Kiểm đủ9 mục, whitespace nội dung của hồ sơ và bốn kết quả probe: PASS. Đã review diff INDEX, giữ các entry tồn tại trước phiên. `git diff --check` thô chưa sạch: công cụ edit ghiCRLF khiến Git báo trailing whitespace toànINDEX; phép kiểm nhậnCR-at-EOL còn báo hai Markdown hard-break ở dòng3–4 đã có từ trước. Thử replace newline qua công cụ edit không đổi kết quả; không coi phép kiểm này PASS và không tiếp tục churn định dạng ngoài nội dung điều tra. Phiên chỉ tạo tài liệu, giữ version hiện có0.7.13.
