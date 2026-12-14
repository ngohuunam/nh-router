---
name: nh-router-investigate
description: 'Quy trình điều tra request, warning và sự cố live của nh-router (P1–P7, IR-01..IR-05): dùng khi người dùng đưa req-.../TXTreq-.../RL <id>/trc-..., báo ⚠ Wire hoặc drift, sụt prompt cache, lỗi 4xx/5xx/499, treo trước byte đầu, failover/deadline, buffered recovery, hoặc hỏi "vì sao request này lỗi/đắt/chậm". Kết thúc bằng phán quyết trong 5 nhánh và hồ sơ INV-* + cập nhật INDEX.md.'
user-invocable: true
---

# Điều Tra Request & Sự Cố Live — `nh-router`

Quy trình tác chiến đầy đủ để biến một dấu vết thô (`req-...`, `trc-...`, `⚠ Wire`, `stream_drift`, cache tụt, `4xx/5xx/499`, treo trước byte đầu) thành **phán quyết có bằng chứng** và **hồ sơ lưu trữ chống tái diễn**. Tự chứa: không cần đọc trước tài liệu nào khác, nhưng mọi kết luận phải truy được về nguồn ở §2.

Áp dụng cho `nh-router` `0.8.4` (2026-12-13). Nếu version hiện tại khác, đọc lại §12 trước khi kết luận về continuity/buffered.

---

## 0. Khi nào dùng / khi nào không

**Dùng khi** có bất kỳ dấu vết nào sau:

- `req-<32 hex>`, `TXTreq-<32 hex>`, `VISreq-...`, `IMGreq-...`, `VIDreq-...`, `RL <số>`, `trc-...`, `session-...`, `turn_...`.
- Cảnh báo `⚠ Wire`, `NH_WIRE_ANOMALY`, `stream_drift`, `sse_unknown_event_type`, `drift_count > 0`.
- Prompt cache tụt (`cache_pct` giảm, `prefix_hash` đổi) dù prompt không đổi.
- Lỗi `4xx`/`5xx`/`499`, `client_disconnected`, treo trước byte đầu, `finish_reason=stop` mà thiếu `[DONE]`.
- Failover/deadline: `NH_PROVIDER_FAILOVER_SELECTED`, `NH_REQUEST_DEADLINE_PRESSURE`, `NH_REQUEST_DEADLINE_EXHAUSTED`.
- Buffered recovery: `buffer_time_limit`, `buffer_byte_limit`, `buffer_retry_limit`.

**Không dùng khi**: câu hỏi thuần thiết kế ("nên cấu hình leg thế nào"), sửa UI, hay CRUD catalog. Khi đó dùng skill `routing-studio-agent`.

---

## 1. Năm quy tắc bất biến (`IR-01` → `IR-05`)

| Mã | Quy tắc | Hệ quả thao tác |
|---|---|---|
| `IR-01` | **Cấm ignore mù quáng.** Không được thêm SSE event type / warning code / error pattern vào danh sách bỏ qua im lặng chỉ vì thấy `200 OK` + `NH_WIRE_TRACE ok=true` trên **một** request. | Cấm sửa `stream_responses.py` (protocol-bridge), `stream_precommit_shield`, `log_event_codec` để "tắt nhiễu" khi chưa có mẫu ≥ 3 lần trong 900 s. |
| `IR-02` | **Bắt buộc đối chiếu chuỗi lân cận** `±5..10` request cùng `session_id` **và** cùng `leg_id`. | Đo `cached_tokens / input_tokens`, `prefix_hash`, `latency_ms`, `provider_request_id`, vị trí chèn sự kiện trong timeline SSE. |
| `IR-03` | **Kiểm tra cả `tap_mode = False` lẫn `True`.** | Một frame có thể đúng ở nhánh tái phát (`StreamEmitter`) nhưng sai ở `tap_passthrough` (`BaseStreamTranslator.feed_sse_line`), hoặc ngược lại. Kiểm cả `PreCommitSseShield` và `StreamWireObserver.sequence_number`. |
| `IR-04` | **Chỉ đọc & zero-secret.** | SQLite mở bằng URI `?mode=ro` (`uri=True`) hoặc `nhctl --json logs ...`; **cấm** ghi DB live, cấm giải mã/khôi phục secret. Không in nguyên `*_api_key`, không `key reveal` trừ khi người dùng yêu cầu rõ ràng. |
| `IR-05` | **Tra ngược trước, lưu hồ sơ sau.** | Đầu phiên quét `docs/investigations/INDEX.md`; cuối phiên có kết luận mới **bắt buộc** tạo `docs/investigations/cases/INV-YYYYMMDD-NNN-<slug>.md` đủ 9 mục (§11) và cập nhật `INDEX.md` (§9). |

---

## 2. Bản đồ nguồn sự thật

| Cần gì | Đọc ở đâu |
|---|---|
| Quy trình gốc, khuôn mẫu hồ sơ | `docs/investigations/INVESTIGATION-GUIDE.md` |
| Tiền lệ + bảng tra ngược triệu chứng → hồ sơ | `docs/investigations/INDEX.md` (§1 bảng INV-*, §2 bảng triệu chứng/event_code) |
| Taxonomy toàn bộ `event_code`, ngữ nghĩa severity/category | `docs/backend/LOGGING-SPEC.md` |
| Hợp đồng stream: shield, terminal error, buffered, `classify_evidence` | `docs/backend/STREAM-RECOVERY.md` |
| Hợp đồng continuity: deadline, failover, budget | `docs/backend/SESSION-CONTINUITY.md`, `docs/backend/CONTINUITY-AUDIT.md` |
| Ca thực chiến continuity 0.7.16 → 0.8.0 | `docs/backend/CONTINUITY-INCIDENT.md` |
| Telemetry VISION (ảnh, token ước lượng, unknown/partial) | `docs/backend/VISION-REQUEST-TELEMETRY.md` |
| Giới hạn lượt 3 cấp | `docs/backend/TURN-LIMIT-SPEC.md` |
| Ranh giới atom, quy ước mã nguồn | `app/AGENTS.md`, `docs/backend/ATOM-DEV-GUIDE.md` |
| Mã nguồn dịch 4×4 | `D:\Code\protocol-bridge` (`src/protocol_bridge/`) |

Bản đồ liên-repo nhanh:

| Tầng | Repo / thư mục | Quan sát gì |
|---|---|---|
| Inbound HTTP/SSE | `app/atoms/L4b_http/http_proxy*` | ai mở socket, status, `ClosingStreamingResponse`, 499 |
| Chọn tuyến | `app/atoms/L3_protocol_bridge/continuity_route`, `.../upstream_http_executor` | failover, reserve, `skipped_candidate_reason` |
| Dịch giao thức 4×4 | `D:\Code\protocol-bridge\src\protocol_bridge\` | `stream_responses.py`, `stream_openai.py`, `feed_sse_line`, `tap_passthrough` |
| Ghi log | `app/atoms/L3_protocol_bridge/log_event_*`, `wire_trace_recorder` | `event_code`, `wire_shape`, `sequence_number`, `drift_count` |
| Lưu trữ | `app/atoms/L1_persistence/*` + `data/nh_router.db` | `request_logs`, `request_attempts`, `diagnostic_events` |

---

## 3. Chuẩn bị môi trường (một lần / phiên)

```powershell
cd D:\Code\nh-router
$PY = "C:\Python314\python.exe"          # interpreter chuẩn của repo
$PY -m app.cli --json version            # xác nhận chạy được; KHÔNG dựa vào `nhctl` trên PATH
```

`nhctl` **không có trên PATH** trong môi trường này — luôn gọi `C:\Python314\python.exe -m app.cli ...`.

Đường dẫn dữ liệu:

| Thứ | Đường dẫn | Ghi chú |
|---|---|---|
| DB | `data/nh_router.db` | cỡ hiện tại ~239 MB; override bằng env `NH_ROUTER_DB` / `NH_ROUTER_DB_PATH`; lấy chính xác: `python -c "from app.config import get_settings; print(get_settings().db_path)"` |
| Log JSONL | `data/logs/nh-router.jsonl` + `.1`..`.4` | 10 MB/file, xoay vòng; lỗi tách riêng ở `data/logs/nh-router-error.jsonl*` |
| Hồ sơ điều tra | `docs/investigations/cases/INV-*.md` | không bao giờ đặt ngoài `cases/` |

Nguyên tắc đọc DB (bắt buộc `IR-04`):

```python
import sqlite3
conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)   # TUYỆT ĐỐI không bỏ ?mode=ro
conn.row_factory = sqlite3.Row
```

Trợ thủ đã đóng gói (read-only, không import `app`, không side effect):

```powershell
$Q = "D:\Code\nh-router\.dsh\skills\nh-router-investigate\scripts\inv_query.py"
$PY $Q chain  --session <session_id> --limit 8
$PY $Q freq   --session <session_id> --limit 12
$PY $Q budget --request-id <req_id>
$PY $Q show   --request-id <req_id>
# thêm --json để lấy envelope máy đọc; --db <path> để trỏ DB khác
```

---

## 4. `P1` — Khử nhiễu định danh & tra ngược tiền lệ

**Bước 1. Tách đúng loại định danh.** Đừng trộn badge hiển thị với ID thật:

| Badge người dùng thấy | Định danh thật cần dùng |
|---|---|
| `TXTreq-<32hex>` | `req-<32hex>`, `request_type = TEXT_TOOL` |
| `VISreq-...` / `IMGreq-...` / `VIDreq-...` | `req-...`, `request_type ∈ VISION \| IMAGE \| VIDEO` |
| `RL 42949` | số dòng UI, **không** phải ID — tra bằng `session_id` + `timestamp` lân cận |
| `trc-...` | `trace_id`, dùng được trực tiếp với `logs trace` |
| `req-<32hex>` | `request_id`, dùng được với `logs show` / `logs trace` / SQL |

Regex lấy `req-`: `req-[0-9a-f]{32}`. `TXTreq-X` → `req-X`; `trc-X` giữ nguyên.

**Bước 2. Tra tiền lệ trước khi phân tích (bắt buộc `IR-05`).**

```powershell
Select-String -Path docs\investigations\INDEX.md -Pattern "<event_code>|<triệu chứng>|<req-...>"
Select-String -Path docs\investigations\cases\*.md -Pattern "<event_code>"
```

Ưu tiên §2 của `INDEX.md` (bảng tra ngược theo triệu chứng / `event_code`) rồi mới tới §1 (bảng theo mã `INV-*`). Nếu đã có hồ sơ trùng khớp: đọc để lấy **Điều kiện dừng** và **Nhận định SAI** của lần trước, không lặp lại đường mòn đã sai.

**Bước 3. Ghi lại mốc thời gian.** Mọi mốc trong hồ sơ ghi kèm cả UTC và `+07:00`. DB lưu `request_logs.timestamp` là epoch giây (REAL), `diagnostic_events.ts_utc` là TEXT ISO-8601.

---

## 5. `P2` — Hồ sơ đơn điểm

Ba lệnh đầu tiên, theo đúng thứ tự:

```powershell
# (1) Bản ghi request: 1 dòng + toàn bộ attempts[]
$PY -m app.cli --json logs show <req_id>

# (2) Chẩn đoán đầy đủ: diagnostics + wire_shape + attempts
$PY -m app.cli --json logs trace <req_id|trc_id> --compact     # đọc nhanh
$PY -m app.cli --json logs trace <req_id|trc_id> --full        # khi cần context/wire_shape đầy đủ

# (3) Lọc diagnostics theo request khi cần phân trang/severity
$PY -m app.cli --json logs diagnostics --request-id <req_id> --min-severity WARNING --limit 200
```

`logs trace` nhận **cả** `req-...` và `trc-...`. `data` có `request, request_id, trace_id, attempts[], diagnostics[], summary{attempts_total, diagnostics_total, by_severity}`.

Khi `diagnostics` chưa đủ, grep JSONL runtime (nhanh hơn SQLite cho sự kiện rất mới chưa flush):

```powershell
Select-String -Path data\logs\nh-router*.jsonl -Pattern "<req_id>|<trc_id>" |
  Select-Object -Last 60
Select-String -Path data\logs\nh-router-error.jsonl* -Pattern "<req_id>"
```

Đọc kết quả attempts: phân biệt rõ **`gate_blocked`** (chưa hề gọi upstream: thiếu capability, `time_window`, `turn_limit`, key `dead`) và **`upstream_call`** (đã gọi, `status_code`/`error_class`/`error_code` là của nhà cung cấp). `gate_reason` của attempt này **không** được dùng để giải thích lỗi của attempt khác — đây là gốc của `INV-20261129-002`.

---

## 6. `P3` — Đối chiếu chuỗi lân cận & tần suất toàn DB

Đây là bước `IR-02`. Không bao giờ kết luận từ một request đơn lẻ.

**(A) Chuỗi cùng `session_id` — đo cache, độ trễ, tính liên tục:**

```powershell
$PY $Q chain --session <session_id> --limit 8
```

Cần trả lời: `cache_pct` có rơi đúng tại request đó không? `prefix_hash` có đổi không? `since_prev_request_s` có nhảy bất thường (client ngủ đông → cache nguội)? `prior_session_turns` tăng đều hay reset? `provider_request_id` có xuất hiện lại (retry trùng)?

**(B) Chuỗi cùng `leg_id` + `provider_id` — tách lỗi hệ thống khỏi lỗi một key:**

```powershell
$PY -m app.cli --json logs requests --leg-id <LEG> --since 24h --limit 20
$PY -m app.cli --json leg stats <LEG> --window 7d      # nhận cả "7d" và số giây "604800"
$PY -m app.cli --json logs requests --has-drift --since 24h --no-summary
```

`leg stats` trả `requests, success_rate, error_rate, p95_latency_ms, cache_hit_pct, failover_in_count, recent_error_15m_pct, cost_vnd, window_seconds`.

**(C) Tần suất toàn DB theo `event_code` (mẫu số thật):**

```powershell
$PY $Q freq --session <session_id> --limit 12
```

Hoặc trực tiếp:

```sql
SELECT event_code, severity, source, provider_id, leg_id,
       json_extract(wire_shape_json,'$.error_stage.code') AS stage_code,
       COUNT(*) AS cnt, MIN(ts_utc) AS first_seen, MAX(ts_utc) AS last_seen
FROM diagnostic_events
WHERE session_id = ?
GROUP BY event_code, severity, source, provider_id, leg_id, stage_code
ORDER BY cnt DESC
LIMIT 10;
```

Đây là truy vấn phân xử mạnh nhất của quy trình: `warning_count = 3` có thể chỉ là codec `DEBUG` + `NH_STREAM_PRECOMMIT_COMMITTED` + `NH_REQUEST_RECOVERY_SUCCEEDED` (thành công có phục hồi), **không** phải lỗi. Đếm theo `severity` trước khi đọc `message_redacted`.

**Bẫy số liệu đã trả giá (ghi nhớ):**

1. `attempts[].warnings_count` (số nhiều trong attempt) **khác** `request.warning_count` (số ít ở request). Cộng dồn sai sẽ thổi phồng cảnh báo.
2. `input_tokens` là **inclusive** (đã gồm `cached_tokens`) theo `RC12` → cache `% = cached_tokens / input_tokens * 100`. Không trừ đi rồi chia lại; không dùng `total_tokens`.
3. `NH_WIRE_TRACE ok = true` **không** đồng nghĩa `drift_count = 0`. Luôn đọc `drift_count` ở `request_logs` và `NH_WIRE_ANOMALY` ở `diagnostic_events`.
4. `logs show` **không có** `stages`/`wire_trace` (tài liệu cũ nói có là sai với CLI hiện tại). Timeline/wire lấy bằng `logs trace`.
5. `dashboard metrics --window` chỉ nhận **số giây** (`86400`), không nhận `24h`; còn `leg stats --window` nhận cả hai.

---

## 7. `P4` — Truy vết liên-repo & hai ranh giới dễ nhầm

Đọc mã nguồn **theo luồng**, không theo file: inbound → chọn tuyến → dịch 4×4 → upstream → ghi log.

Ranh giới phải phân biệt khi quy kết lỗi:

1. **Translator ≠ receipt socket.** `stages.upstream_res` / `stages.client_res` là **nội dung frame đã dịch**; còn receipt/socket là chuyện TCP, chunk, `499`. Frame đúng schema vẫn có thể không tới client (client bỏ đi trước) và ngược lại. `INV-20261213-005` (`finish_reason=stop` nhưng thiếu `[DONE]`) là ví dụ phải tách hai lớp này.
2. **Buffered bỏ toàn bộ output của attempt lỗi.** Nếu thấy nội dung "mất" trong buffered mode, kiểm tra attempt đó có `recovered=false` + lỗi xác định (`buffer_*`) hay không, chứ không phải nghi translator nuốt frame.

Khi nghi lỗi phía dịch giao thức, kiểm **cả hai** `tap_mode` (`IR-03`): nhánh tái phát `StreamEmitter` và nhánh `tap_passthrough` của `BaseStreamTranslator.feed_sse_line`, cộng `PreCommitSseShield` và `StreamWireObserver.sequence_number`.

---

## 8. `P5` — Ma trận phán quyết 5 nhánh

Chọn **đúng một** nhánh, kèm `action` ngắn:

| Phán quyết | Dấu hiệu nhận dạng | Hành động mặc định |
|---|---|---|
| `ROUTER_OR_BRIDGE_BUG` | Lỗi tái lập được, cùng input → cùng sai; lệch schema/spec do mã nguồn ta; mất frame, sai `sequence_number`, sai `error_stage` | Mở bug fix + regression test; bump version (§9) |
| `BENIGN_VENDOR_SPEC_TELEMETRY` | Nhà cung cấp gửi event/từ khóa ngoài spec nhưng không ảnh hưởng nội dung, cache, hay hợp đồng SSE; lặp lại vô hại | **Không im lặng nuốt** (`IR-01`); ghi nhận telemetry, cập nhật tài liệu; chỉ nới khi có ≥ 3 mẫu/900 s |
| `UPSTREAM_PROXY_RELAY_DRIFT` | `drift_count > 0`, `NH_WIRE_ANOMALY`, relay đổi hình dạng frame giữa chừng; nội dung vẫn tới | Giữ `KEEP_WARNING`; theo dõi; không đổi routing nếu cache an toàn |
| `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` | `429`, `5xx` lặp, `USER_INACTIVE`, quota/policy, `turn_limit`, `request_loop_detected` | Failover sang leg/provider độc lập; **không** phạt credential nếu là lỗi phạm vi provider |
| `CLIENT_INBOUND_ISSUE` | `499`, `client_disconnected`, payload sai (`400` trước khi gọi upstream), client retry trước headers, thiếu `[DONE]` do client tự cắt | Không sửa router; hướng dẫn client; loại khỏi KPI lỗi |

Nếu bằng chứng chưa đủ để chọn nhánh: **dừng ở `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` hoặc ghi "chưa phân định"** trong §8 của hồ sơ — không đoán. `INV-20261213-003` là bài học: buffered dừng trước `next_leg` vì `401 USER_INACTIVE` là lỗi xác định, không retry.

---

## 9. `P6` — Khuyến nghị, lưu hồ sơ, cập nhật chỉ mục

**Khuyến nghị chia đúng 3 nhóm** (bắt buộc, không gộp):

1. **Làm ngay** — chặn đau, rủi ro thấp.
2. **Tùy chọn tối ưu** — chỉ khi số liệu chứng minh đáng.
3. **Giữ nguyên theo thiết kế** — nêu rõ vì sao sửa sẽ tệ hơn.

Mỗi khuyến nghị ghi: file/config tác động, **đánh giá Cache-Safe** (có phá tiền tố prompt cache không), và **`tap_mode = False` vs `True`** có bị ảnh hưởng khác nhau không. Vi phạm `Cache-Safe Priority #1` (xoay key/leg sớm, biến đổi payload) là lý do đủ để **bác** một khuyến nghị.

**Lưu hồ sơ:**

```
docs/investigations/cases/INV-YYYYMMDD-NNN-<slug>.md      # NNN tăng dần trong ngày
```

Dùng khuôn §11. Ba chuỗi **bắt buộc có nguyên văn** (guard `tests/test_design_spec.py::test_request_investigation_system_and_cases_synced` sẽ fail nếu thiếu):

- `Nhận định SAI`
- `Điều kiện dừng`
- `Chưa làm / Chưa verify`

**Cập nhật chỉ mục** `docs/investigations/INDEX.md`:

1. Thêm dòng vào bảng §1 (mới nhất lên đầu): `| Mã INV | Ngày | Request mẫu / Phạm vi | Mã sự kiện / HTTP | Provider / Leg | Triệu chứng & Root Cause tóm tắt | Phán quyết | Hồ sơ |`.
2. Thêm dòng tương ứng vào bảng tra ngược §2 nếu xuất hiện triệu chứng hoặc `event_code` mới.
3. Thêm dòng tóm tắt `> **YYYY-MM-DD** · [INV-...] · ...` ở đầu file.

**Chỉ khi thay đổi mã nguồn** (không áp dụng cho phiên chỉ sửa `.md`):

- Cập nhật `CHANGELOG.md` (mục version + bằng chứng), và nếu là tính năng thì `SPEC.md`.
- **Nâng version** đồng bộ `app/__init__.py` + `pyproject.toml` + `ui/package.json` (+ `ui/dist/` rebuild nếu chạm `ui/`), rồi chạy guard version.

---

## 10. `P7` — Kiểm chứng & tự kiểm

```powershell
# Guard đặc tả: version single-source, skill/case sync, hợp đồng docs
$PY -m pytest -q tests/test_design_spec.py

# Nếu chạm atom: atom đó + arch guard
$PY -m pytest -v tests/atoms/test_<layer>_<atom>.py tests/atoms/test_arch_guard.py

# Nếu chạm UI: bắt buộc rebuild trước khi kết luận
cd ui; npm run build; npx vitest run; cd ..
```

Tự kiểm trước khi trình bày:

- [ ] Mỗi kết luận có ít nhất một lệnh/truy vấn tái lập được ghi trong hồ sơ §2.
- [ ] Không có khẳng định nào dựa trên **một** request (vi phạm `IR-02`).
- [ ] Số liệu cache tính đúng công thức `cached_tokens / input_tokens` (inclusive).
- [ ] Không lộ secret trong hồ sơ/báo cáo; nếu phát hiện secret chưa redaction → dừng, báo ngay (§14).
- [ ] Phán quyết khớp §8 và `action` đã nêu; phần chưa chắc nằm đúng ở §8 "Chưa làm / Chưa verify".

---

## 11. Khuôn mẫu hồ sơ 9 mục (bắt buộc)

Cấm bỏ sót mục `5`, `7`, `8`.

```markdown
# INV-YYYYMMDD-NNN — <Tiêu đề ngắn, nêu triệu chứng & kết luận>

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-YYYYMMDD-NNN` |
| **Ngày xảy ra / điều tra** | `YYYY-MM-DD HH:MM:SSZ` (`+07:00`) |
| **Request chính** | `req-...` (`request_logs.id = ...`, `request_attempts.id = ...`, `diagnostic_events.id = ...`) |
| **Chuỗi liên quan** | `RL ...` |
| **Session / Turn** | `session-...` / `turn_...` |
| **Client / Template / Leg / Provider** | `cli-...` / `tpl-...` / `<LEG-ID>` (`<provider_id>`, `<model_id>`) |
| **Mã lỗi / Cảnh báo** | `<HTTP status>` · `<severity>` · `<category>` · `<event_code>` |
| **Phiên bản Router lúc xảy ra** | `vX.Y.Z` |
| **Phán quyết** | `<ROUTER_OR_BRIDGE_BUG | BENIGN_VENDOR_SPEC_TELEMETRY | UPSTREAM_PROXY_RELAY_DRIFT | UPSTREAM_CAPACITY_OR_POLICY_LIMIT | CLIENT_INBOUND_ISSUE>` (`<action>`) |

## 1. Tóm tắt kết luận (Đọc 30 giây)
## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)
## 3. Số liệu thực đo & Diễn biến chuỗi lân cận
## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế
## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)
## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện
<!-- Bắt buộc phân nhóm: Khuyến nghị làm ngay / Tùy chọn tối ưu / Giữ nguyên theo thiết kế;
     ghi rõ file/config tác động, đánh giá Cache-Safe & tap_mode = False/True, phương án khuyến nghị -->
## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)
## 8. Chưa làm / Chưa verify
```

Mục 9 tùy chọn khi có kiểm chứng ngoại tuyến (`## 9. Kiểm chứng ngoại tuyến` — bằng chứng test/`pytest`, bản vá sau điều tra).

---

## 12. `0.8.x` — Session continuity & buffered stream recovery

Phần này chỉ cần khi dấu vết rơi vào nhóm **treo trước byte đầu**, **failover**, **deadline**, hoặc **buffered mất nội dung**.

### 12.1 Continuity: đọc chính sách hiệu lực trước khi phán xét

```powershell
$PY -m app.cli --json client continuity get <client_id>
# các lệnh khác: client continuity validate|set|enable|disable|reset
#   --mode {inherit|enabled|disabled}  --policy-json '<json>'  --revision <n>
```

Trả về: `mode, effective_enabled, runtime_synced, revision, effective_revision, configured_policy, effective_policy, policy_source, derived_deadlines{primary_s, reserve_s, margin_s, first_s, header_s, hard_s, idle_s}, validation_warnings`.

Trường mặc định của `ContinuityPolicy`: `client_idle_timeout_s=None, first_content_deadline_s=600, header_deadline_s=600, idle_s=600, hard_deadline_s=3600, independent_provider_reserve_s=0, transport_margin_s=15, heartbeat_s=0, max_dispatches=24`. Ràng buộc: mỗi `*_s ∈ [0, 86400]`, `max_dispatches ∈ [1, 24]`, `upper = min(hard_deadline, client_idle - margin)`, `first = min(upper, first_content_deadline)`, reserve **phải** `< first`, heartbeat `< min(first, header_deadline)`; `enabled=False` ⇒ heartbeat/reserve = 0 và `max_dispatches = 24`.

Telemetry phân xử (`diagnostic_events.event_code`):

| `event_code` | Đọc tiếp field | Ý nghĩa |
|---|---|---|
| `NH_REQUEST_DEADLINE_PRESSURE` | `skipped_candidate_reason` ∈ `issuer_mismatch` \| `insufficient_backup_dispatch` \| `dispatch_reserve` \| `attempt_timeout` | Có candidate nhưng bị bỏ vì ngân sách/thời hạn — **không** phải provider hỏng |
| `NH_PROVIDER_FAILOVER_SELECTED` | provider/leg | Đã chuyển tuyến, lý do ở event đi kèm |
| `NH_REQUEST_DEADLINE_EXHAUSTED` | `cancellation_source=router_deadline` | Router tự cắt trước nội dung → `504`; **không** phải client bỏ |
| `NH_CLIENT_DISCONNECTED_PREHEADER` | — | Client bỏ trước header → xếp `CLIENT_INBOUND_ISSUE` |
| `NH_PROVIDER_BUDGET_RESERVED` | — | Lượt dự phòng được giữ lại |
| `NH_UPSTREAM_ROUTE_LOOP` | `failure_scope='provider'`, `upstream_code='request_loop_detected'` | Vòng lặp tuyến; phạm vi provider, **không** phạt key, không `RC11` |
| `NH_SESSION_CONTINUITY` | — | Đếm lại phát sinh tại `client.send` |
| `NH_REQUEST_RECOVERY_SUCCEEDED` / `_EXHAUSTED` | — | Có/không có phục hồi trong ngân sách |

Đối chiếu ca thật ở `docs/backend/CONTINUITY-INCIDENT.md`: 0.7.16 lấy byte đầu ở 337 s / 5 lần gọi; 0.8.0 còn 233 s / 3 lần gọi nhờ `td-2` chuyển tuyến ở 160 s. Khi thấy "chậm", phải nói rõ chậm ở **giai đoạn nào** (chờ header? chờ byte đầu? giữa stream?) trước khi so sánh.

### 12.2 Buffered recovery: precedence 4 bậc + mã lỗi xác định

Chế độ mặc định là **live** (không buffer). Buffered chỉ bật khi, theo thứ tự ưu tiên:

1. `ExecutionOptions.stream_recovery_policies` (override lập trình, ưu tiên cao nhất).
2. Policy khớp đồng thời `provider` + `leg` + `client`.
3. Policy `global: true`.
4. `provider.extra.buffered_stream_recovery is True` (toggle theo provider — strict boolean, mặc định tắt).

Toggle/kiểm tra theo provider:

```powershell
$PY -m app.cli --json provider list                          # data.providers[] (không phải items)
$PY -m app.cli --json provider list | Select-String "buffered_stream_recovery"
# provider update <id> --buffered-stream-recovery / --no-buffered-stream-recovery
#   → ghi extra.buffered_stream_recovery
# extra.buffered_stream_max_duration_s ∈ [1, 3600]  (policy quản trị 120 s; toggle provider 240 s)
```

Ngân sách mặc định: `max_bytes = 8 MiB`, `max_retries = 1`, `max_duration_s = 120` (policy) / `240` (provider toggle). Ngân sách buffered nằm **dưới** `RequestBudget`.

Mã lỗi xác định (kết thúc, không retry thêm):

| Mã | Nơi ghi | Nghĩa |
|---|---|---|
| `buffer_byte_limit` | `wire_shape.error_stage.code` | Vượt 8 MiB khi buffer |
| `buffer_time_limit` | `wire_shape.error_stage.code`, `error_stage.source = router_buffer` (0.8.4 tách khỏi timeout upstream) | Vượt thời lượng buffer, **không** phải upstream timeout |
| `buffer_retry_limit` | `error_stage.code` | Đã dùng hết 1 lần retry cùng cặp key/leg |
| `buffer_unsupported_credential` | HTTP `400` trước khi gọi | Credential Codex OAuth không hỗ trợ buffer |
| `buffer_requires_upstream_stream` | HTTP `400` | Yêu cầu non-stream không thể buffer |

Quy tắc phán xử đã kiểm chứng: khi buffered thất bại, **toàn bộ** nội dung của attempt lỗi bị bỏ; retry chỉ diễn ra trên **cùng cặp** `(leg_id, cred_id)` đúng 1 lần; lỗi `4xx` xác định (ví dụ `401 USER_INACTIVE`) **không** được retry và dừng trước `next_leg` (`INV-20261213-003`). Phân loại tập trung tại `classify_evidence()` trong `app/atoms/L2_domain/error_script_evidence` — đó là **nguồn duy nhất** cho cả live, buffered, JSON và recovery; nếu ba nhánh cho kết quả khác nhau thì đó là bug, không phải "nhiễu".

---

## 13. Cạm bẫy đã trả giá

| Cạm bẫy | Cách tránh |
|---|---|
| Chạy `python -c "...<nhiều dòng, ngoặc kép lồng>..."` trong PowerShell → `SyntaxError: '(' was never closed` | Ghi ra file `.py` rồi chạy, hoặc dùng `scripts/inv_query.py` |
| Dùng `from app.atoms.L0_foundation.settings import get_settings` | Sai đường dẫn — đúng là `from app.config import get_settings` |
| `dashboard metrics --window 24h` → `INVALID_ARGS` | `dashboard metrics` chỉ nhận số giây (`86400`); `leg stats` nhận cả `7d` |
| `provider list` mong đợi `data.items` | Là `data.providers` |
| Đọc `warnings_count` của attempt rồi báo "request có N cảnh báo" | Request dùng `warning_count`; cộng dồn attempt là sai |
| Tin `stages`/`wire_trace` có trong `logs show` | Không có — dùng `logs trace` |
| Mở DB bằng `sqlite3.connect(db_path)` | Thiếu `?mode=ro` + `uri=True` là vi phạm `IR-04` |
| Kết luận từ 1 request vì "thấy rõ ràng" | `IR-02`: tối thiểu ±5..10 request cùng session **và** cùng leg |
| Thêm `event_code` vào danh sách bỏ qua để hết nhiễu | `IR-01`: cấm, trừ khi có ≥ 3 mẫu/900 s và đã ghi hồ sơ |

---

## 14. Điều kiện dừng & phần chưa verify

**Phải báo người dùng trước khi làm tiếp** nếu gặp một trong ba điều kiện:

1. SQLite trả `database disk image is malformed` hoặc không mở được ở `?mode=ro`.
2. Để kiểm chứng giả thuyết cần gửi request live tốn hạn mức/chi phí thật tới nhà cung cấp ngoài.
3. Phát hiện dấu hiệu lộ secret chưa redaction trong `diagnostic_events` / `nh-router*.jsonl` → báo xoay key ngay, không trích nguyên văn.

**Chưa có / chưa verify (tính đến 0.8.4):**

- Chưa có lệnh gộp `nhctl logs investigate <req_id>`; hiện dùng tổ hợp `logs trace` + `logs diagnostics` + `scripts/inv_query.py` (chạy `< 8 s` trên DB 239 MB, đo `2026-11-28`).
- Các hợp đồng stream/continuity **chưa** được verify trên upstream thật, ZCode/CloudCode thật, native GUI, browser thật, hay client retry trước headers; `docs/backend/STREAM-RECOVERY.md` §8 liệt kê đầy đủ.
- Hành vi deadline dưới tải thật (đồng hồ monotonic, nhiều frame cùng thời điểm) mới chỉ mô phỏng; chưa đo hủy socket thật.

---

## 15. Checklist trước khi trả lời người dùng

- [ ] Đã tra `INDEX.md` trước khi phân tích (`IR-05`).
- [ ] Đã đối chiếu `±5..10` request cùng session + cùng leg (`IR-02`), số liệu dán kèm.
- [ ] Đã kiểm cả `tap_mode = False/True` nếu có nghi vấn tầng dịch (`IR-03`).
- [ ] Mọi truy vấn DB đều `?mode=ro`; không in secret (`IR-04`).
- [ ] Phán quyết nằm trong 5 nhánh §8, có `action`; không "chưa phân định" mà không nói rõ.
- [ ] Đã tạo/cập nhật hồ sơ `INV-*` + `INDEX.md` (nếu có kết luận mới), chạy `pytest -q tests/test_design_spec.py`.
- [ ] Nêu rõ phần **Chưa làm / Chưa verify** thay vì để người đọc tự suy.
