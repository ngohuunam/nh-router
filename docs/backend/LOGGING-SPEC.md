# LOGGING-SPEC — Đặc Tả Kỹ Thuật Hệ Thống Ghi Log Khoa Học & Tích Hợp `protocol-bridge` (`nh-router`)

> **Version:** `v0.4.0` (nền tảng) + `v0.5.0` Filter Overhaul + **`v0.5.1` Limit Usage & Sessions View** (`nh-router v0.5.1-greenfield` + `protocol-bridge v1.0.0`)
> **Status:** `APPROVED / IMPLEMENTED` (`v0.4.0` `P0–P5` + `v0.5.0` Unified Logs Filter, Facets, Streaming Export & Parity + `v0.5.1` 3-Level `limit_usage` & Sessions API/CLI/UI: `124/124` Micro-Atoms `APPROVED`, `20` bảng / `30` chỉ mục)
> **Date:** `2026-11-27` (khởi tạo `2026-11-24`)
> **Target Codebases (Absolute Paths):**
> - Host Router (đã triển khai): `.` (`99/99` Micro-Atoms `APPROVED`, giữ nguyên `ui/dist/` theo `Rule B10`)
> - Protocol SDK (chỉ đọc, không sửa đợt này): `<protocol-bridge>` (`v1.0.0`, editable install, `16` modules, `38` `__all__` exports)
> **Companion Implementation Plan:** `.\docs\backend\LOGGING-IMPLEMENTATION-PLAN.md`
> **Tài liệu đối chiếu bắt buộc:** `.\AGENTS.md`, `.\docs\backend\ATOM-DEV-GUIDE.md`, `<protocol-bridge>\docs\HOST-INTEGRATION-GUIDE.md`, `<protocol-bridge>\docs\API-REFERENCE.md`, `<protocol-bridge>\docs\ROUTER-CONFORMANCE-SPEC.md`

---

## Mục Lục Nhanh (Dành cho AI Agent)
1. [§1. Hiện trạng & Phân tích khoảng trống ("Cái gì đang SAI / bị mất")](#1-hiện-trạng--phân-tích-khoảng-trống-cái-gì-đang-sai--bị-mất)
2. [§2. Mô hình Correlation & Cách ly Async (`contextvars`)](#2-mô-hình-correlation--cách-ly-async-contextvars)
3. [§3. Event Taxonomy & Bảng Ánh Xạ Severity (`DEBUG`/`INFO`/`WARNING`/`ERROR`)](#3-event-taxonomy--bảng-ánh-xạ-severity-debuginfowarningerror)
4. [§4. Tích hợp `<protocol-bridge>` & Sự kiện Ngoài Vòng Đời Request](#4-tích-hợp-dcodeprotocol-bridge--sự-kiện-ngoài-vòng-đời-request)
5. [§5. Chính sách Dữ liệu Adaptive Zero-Content & Bảo mật Redaction](#5-chính-sách-dữ-liệu-adaptive-zero-content--bảo-mật-redaction)
6. [§6. Kiến trúc SQLite, Migration An toàn, Non-Blocking Write & Retention](#6-kiến-trúc-sqlite-migration-an-toàn-non-blocking-write--retention)
7. [§7. Bề mặt Truy vấn Agent-First (`nhctl ... --json` & Additive HTTP)](#7-bề-mặt-truy-vấn-agent-first-nhctl---json--additive-http)
8. [§8. Điều kiện Dừng / Dấu hiệu Hỏng & Mục "Chưa làm / Chưa verify"](#8-điều-kiện-dừng--dấu-hiệu-hỏng--mục-chưa-làm--chưa-verify)

---

## 1. Hiện trạng & Phân tích khoảng trống ("Cái gì đang SAI / bị mất")

Toàn bộ các lỗi và điểm mù dưới đây đã được xác minh trực tiếp trên codebase ngày `2026-11-24`:

| ID | Hiện tượng SAI / Mất dữ liệu (Verified) | Vị trí chính xác trong code (File & Line) | Hệ quả thực tế |
|---|---|---|---|
| **G01** | **Vi phạm Zero-Content trên `200 OK`:** Trích xuất tối đa `500` ký tự văn bản chat của người dùng và lưu vào `request_logs.user_prompt` trên **mọi** request (kể cả thành công). | `.\app\atoms\L3_protocol_bridge\inbound_session_freeze\atom.py:183-206`, `stream_and_response_bridge\atom.py:187,224`, `stream_live_sse\atom.py:220`, `repo_logs_write\atom.py:166-169`, `repo_logs_query\atom.py:38` | Rò rỉ nội dung hội thoại vào SQLite & file export, trong khi `.\ui\src\screens\screen-logs.ts:27-70,310-370` **không hề đọc `user_prompt`**. |
| **G02** | **Mất toàn bộ `DiagnosticWarning`, `wire_shape` & `error_code` khi ghi SQLite:** `AttemptTrace` có sẵn `warnings`, `error_wire_shape`, `error_code`, nhưng `to_attempt_dict()` cắt bỏ hoàn toàn (`15` field xuất ra); `StreamPreByteFailure.error_wire_shape` và `tr.terminal_error` không được lưu vào DB. | `.\app\atoms\L3_protocol_bridge\upstream_exec_types\atom.py:56-102`, `upstream_http_executor\atom.py:175-184`, `upstream_attempt_io\atom.py:121-129`, `stream_log_flusher\atom.py:44-53,196-198`, `schema_statements\atom.py:142-194` | Agent chạy `nhctl logs show <id> --json` không thấy protocol drift (`response_*`, `sse_*`, `RC11`), không thấy cấu trúc lỗi redacted (`error_wire_shape`), không thể tự chẩn đoán lỗi upstream. |
| **G03** | **`BridgeJsonFormatter` làm rơi thông điệp lỗi & Correlation IDs:** Hàm `format()` chỉ xuất `{ts, level, logger, code, field, spec_ref, wire_shape}` và bỏ qua `record.getMessage()`, `record.exc_info`, `request_id`, `trace_id`, `attempt_no`, `leg_id`. Ngoài ra `emit_bridge_warnings` chỉ đẩy ra `logging.Logger` (`app.*` chưa gắn handler hoặc stderr). | `.\app\atoms\L3_protocol_bridge\bridge_diagnostics\atom.py:33-46,62-96,152-172` | Log console/stderr bị cụt ngữ cảnh; cảnh báo drift từ `emit_bridge_warnings` biến mất nếu logger `app.*` chưa được cấu hình handler. |
| **G04** | **Xung đột `contextvars` & Race condition trên Singleton Sidecar:** `logging.getLogger("protocol_bridge")` (`LOGGER_NAME`) và `InMemoryLRUSidecar` (`_DEFAULT_POOL`) là singleton toàn tiến trình, không có `request_id`/`session_id` trên `LogRecord.extra` (`<protocol-bridge>\src\protocol_bridge\types.py:438-443`). Tuy nhiên `nh-router` lại gọi `drain_sidecar_warnings(sc)` ngay trong luồng từng request! | `.\app\atoms\L3_protocol_bridge\bridge_client_pool\atom.py:83`, `stream_and_response_bridge\atom.py:181,196`, `stream_live_sse\atom.py:192`, `<protocol-bridge>\src\protocol_bridge\sidecar.py:227-232` | Hai request chạy song song trên `asyncio` event loop sẽ **cướp lẫn nhau** cảnh báo `sidecar_ttl_expired`/`sidecar_lru_evicted` của session khác, làm sai lệch attribution theo request. |
| **G05** | **Phân loại sai Severity cho `sidecar_ttl_expired` & `sidecar_lru_evicted`:** `emit_bridge_warnings` kiểm tra `wire_shape is None and code in _REQUEST_COERCION_CODES` → `DEBUG`, còn lại → `WARNING`. | `.\app\atoms\L3_protocol_bridge\bridge_diagnostics\atom.py:164-165`, `<protocol-bridge>\src\protocol_bridge\sidecar.py:257,330,356` | Vì `sidecar_ttl_expired` và `sidecar_lru_evicted` (thường) có `wire_shape != None`, `nh-router` gắn nhầm `WARNING` thay vì `DEBUG` như SDK định nghĩa. |
| **G06** | **Ghi SQLite đồng bộ trên Event Loop & Couping lỗi sau `200 OK`:** `ShieldedLogFlusher._persist_and_notify` gọi `flush_proxy_log_sync` (`BEGIN IMMEDIATE`) trực tiếp trong `async def` trên luồng `asyncio`. Với non-streaming (`_best_effort=False`), lỗi lock SQLite biến kết quả `200 OK` từ LLM thành `HTTP 503` trả cho client! | `.\app\atoms\L3_protocol_bridge\stream_log_flusher\atom.py:143-171`, `app\atoms\L4b_http\http_proxy\atom.py:93-94`, `app\atoms\L1_persistence\sqlite_tx\atom.py:170-218` | Nghẽn event loop khi tải cao / WAL checkpoint, và nguy cơ hỏng trải nghiệm client (`503`) dù token upstream đã tiêu tốn. |
| **G07** | **Mất ngữ cảnh quyết định định tuyến & billing:** `capability_and_gate` tính `matched_window_id`, `error_script_engine` tính `cap_reached`, `billing_pricing_resolver.to_log_fields()` bỏ `billing_certainty`, `inbound_session_freeze` tính `session_source`/`turn_source`, nhưng không cột nào được lưu. `RouteSelection.reason` bị rỗng (`""`) mỗi khi chọn leg thành công. | `.\app\atoms\L2_domain\capability_and_gate\atom.py:136`, `error_script_engine\atom.py:152`, `billing_pricing_resolver\atom.py:94-101`, `routing_candidate_picker\atom.py:83-90`, `stream_log_flusher\atom.py:223` | Không thể giải thích vì sao chọn leg A thay vì leg B, áp giá giờ cao điểm/thấp điểm nào, hay có đụng trần retry `MAX_ATTEMPTS_PER_LEG=6`/`MAX_TOTAL_ATTEMPTS=24` không. |
| **G08** | **Điểm mù ngoài vòng đời bridge (`400/401/403/413/500`, Lifecycle, Tray `pythonw`):** Auth fail (`401`/`403`), JSON lỗi (`400`), quá kích thước (`413`), lỗi `500`/`503` ở `http_proxy` không vào SQLite. Startup/shutdown, `audit_snapshot_capabilities` (`RC05`), `uvicorn` runtime rotation (`data/logs/nh-router.log` chỉ check 5 MiB lúc `start()`), và crash trên Windows Tray không console (`pythonw -m app.cli.tray`) bị nuốt hoặc mất dấu. | `.\app\atoms\L4b_http\http_proxy\atom.py:63-101`, `app\main.py:107-154`, `app\atoms\L4a_cli\cli_tray_daemon\atom.py:164-181`, `app\atoms\L4a_cli\cli_tray_app\atom.py:55-60,192-220` | Agent không thể kiểm tra lỗi xác thực, lỗi khởi động daemon, hoặc nguyên nhân Tray tự tắt chỉ từ SQLite / `data/logs/`. |
| **G09** | **Client Disconnect vs Upstream Drop lẫn lộn & `tr.terminal_error` chưa redact:** Trong `iter_live_sse_stream`, nếu client ngắt kết nối (`CancelledError`/`GeneratorExit`), khối `finally:` ghi `outcome_category="final_error"`, `status_code=502`, `error_class="stream_error"`, `error_message=""`. Đồng thời `tr.terminal_error` từ `BaseStreamTranslator` là dict thô chưa qua `redact_error_summary()`. | `.\app\atoms\L3_protocol_bridge\stream_live_sse\atom.py:174-220`, `<protocol-bridge>\src\protocol_bridge\turn_state.py:372-472` | Không phân biệt được client tự hủy với lỗi upstream; nguy cơ rò rỉ thông tin nhạy cảm nếu ghi thẳng `tr.terminal_error`. |
| **G10** | **Retention chỉ theo ngày & chưa có `wal_checkpoint`:** `purge_expired_logs` chỉ xóa theo `60` ngày / `180` ngày, không có giới hạn tổng dung lượng DB (`MB`), chưa xóa `diagnostic_events`/`system_events`, và không chạy `PRAGMA wal_checkpoint(TRUNCATE)`. Ghi chú phụ: `SPEC.md:16` từng ghi `"16 bảng + schema_migrations"`, nhưng thực tế `schema_statements` hiện mới có `16` bảng và chưa có `schema_migrations`. | `.\app\atoms\L1_persistence\repo_logs_tags_wallet\atom.py:99-144`, `app\atoms\L1_persistence\schema_statements\atom.py:17-34` | File `-wal` có thể phình to theo thời gian; DB trên máy ổ đĩa nhỏ có nguy cơ đầy đĩa nếu log error/diagnostic tăng đột biến. |

---

## 2. Mô hình Correlation & Cách ly Async (`contextvars`)

### 2.1. Định danh chuẩn (Canonical Identifiers)

Mọi dòng log request, attempt, sự kiện chẩn đoán (`diagnostic_events`) và bản ghi `protocol_bridge` trong phạm vi một request phải liên kết qua bộ định danh bất biến sau:

| Định danh | Định dạng chuẩn | Nguồn sinh & Vòng đời | Mục đích |
|---|---|---|---|
| `request_id` | `"req-" + uuid4().hex` (36 ký tự, đã có tại `http_proxy/atom.py:85`) | Sinh tại biên `http_proxy` (hoặc `bridge_proxy_request` nếu gọi nội bộ không qua HTTP). Trả về trong header `x-request-id`. | Khóa liên kết ngoại bộ 1-1 cho mỗi HTTP request vào data-plane. |
| `trace_id` | `"trc-" + uuid4().hex` hoặc nhận từ header hợp lệ `X-Trace-Id` / `traceparent` (sanitized ASCII `[A-Za-z0-9._-]{8,64}`, mặc định `"trc-" + request_id[4:]` nếu không có header) | Sinh tại `http_proxy` hoặc biên gọi `bridge_proxy_request`. Kế thừa xuyên suốt `async` tasks và retry/fallback. | Cho phép AI Agent hoặc hệ thống gọi ngoài gom nhiều request liên hoàn trong cùng 1 chuỗi tác vụ. |
| `attempt_no` | Số nguyên `1, 2, ...` | Tăng tuần tự cho mỗi `AttemptTrace` (cả `gate_blocked` lẫn `upstream_call`, bao gồm `rc11_retry`). | Thứ tự thực thi attempt trong 1 request. |
| `attempt_uid` | `f"{request_id}:a{attempt_no}"` | Sinh khi tạo `AttemptTrace` hoặc bước gate/upstream. | Định danh duy nhất toàn cục cho mỗi attempt, giúp join an toàn trước khi biết `request_attempt_id` (`INTEGER PK`) từ SQLite. |
| `leg_id` | Chuỗi ID của leg (vd `"leg_openai_gpt5"`, hoặc `""` ở pre-bridge/routing reject) | Từ `RouteSelection` / `AttemptTrace`. | Khâu định tuyến chịu trách nhiệm tại thời điểm phát sinh sự kiện. |
| `session_id` | Chuỗi định danh phiên (hoặc `prefix_hash` fallback) + `session_source` (`header:<hk>` \| `payload:prompt_cache_key` \| `payload:safety_identifier` \| `payload:metadata.<mk>` \| `prefix_fingerprint`) | Tính tại `inbound_session_freeze/atom.py:130-146`, giữ nguyên cho UI `turns`. | Gom nhóm hội thoại đa lượt và đối soát sidecar. |
| `turn_id` | Chuỗi ID lượt (`turn_<N>_<sha256_8>` hoặc `f"single_{request_id}"`) + `turn_source` (`header:<hk>` \| `payload:metadata.turn_id` \| `payload:user_turn` \| `fallback`) | Tính tại `inbound_session_freeze/atom.py` (`resolve_turn_id`). | Gom nhóm toàn bộ request trong 1 turn của coding agent. |

### 2.2. Hợp đồng Atom mới `app/atoms/L0_foundation/log_correlation/`

Vì `L0_foundation` là tầng thấp nhất trong DAG (`L0 ← L1 ← L2 ← L3/L4a ← L4b`), đặt `log_correlation` tại `L0` cho phép **mọi** tầng (`L1`, `L2`, `L3`, `L4a`, `L4b`) sử dụng chung ngữ cảnh correlation mà không tạo chu trình import (`Rule B4`).

- **Layer / Tx / Size budget:** `L0_foundation` | `Tx: none` | `<= 250` dòng (`Rule B1`, `B6`).
- **Cấu trúc dữ liệu & API bắt buộc:**
  1. `LogCorrelationContext` (`@dataclass(frozen=True, slots=True)`):
     - Các trường: `request_id: str = ""`, `trace_id: str = ""`, `attempt_no: int | None = None`, `attempt_uid: str = ""`, `leg_id: str = ""`, `provider_id: str = ""`, `session_id: str = ""`, `turn_id: str = ""`, `client_id: str = ""`, `stage: str = "http"`.
     - Helper `with_attempt(self, *, attempt_no: int, leg_id: str = "", provider_id: str = "", stage: str = "upstream") -> LogCorrelationContext`: trả về bản sao mới với `attempt_uid = f"{self.request_id}:a{attempt_no}"` (nếu `request_id` khác rỗng).
  2. `RequestEventCollector` (`class`, `slots=True`):
     - Bộ đệm nhẹ trong RAM gắn với 1 request đang chạy (`events: list[dict[str, Any]]`, `seen_dedupe: set[tuple[str, str, str, int | None]]`, `max_events: int = 64`, `dropped_events: int = 0`, `_lock: threading.Lock`).
     - **An toàn đa luồng (`threading.Lock`):** Mọi thao tác `append(...)` và `snapshot()`/`drain()` bắt buộc giữ `with self._lock:` để an toàn tuyệt đối khi `BridgeRecordCaptureHandler.emit()` được gọi đồng thời từ các worker `asyncio.to_thread(...)` và event loop chính.
     - Phương thức `append(event: Mapping[str, Any], *, dedupe_key: tuple[str, str, str, int | None] | None = None) -> bool`:
       - Nếu `dedupe_key` đã tồn tại → bỏ qua (`return False`, tránh trùng lặp giữa `LogRecord` và `DiagnosticWarning` cùng nguồn).
       - Nếu `len(events) >= max_events` → tăng `dropped_events += 1`, không chèn thêm (`return False`), và tự động đánh dấu sự kiện tổng hợp `NH_EVENT_CAP_REACHED` ở lần flush cuối.
  3. `ContextVar` nội bộ (tách biệt hoàn toàn giữa các `asyncio.Task` chạy đồng thời):
     - `_LOG_CTX: ContextVar[LogCorrelationContext | None] = ContextVar("nh_log_ctx", default=None)`
     - `_EVENT_COLLECTOR: ContextVar[RequestEventCollector | None] = ContextVar("nh_event_collector", default=None)`
     - `_ACTIVE_SECRETS: ContextVar[tuple[str, ...]] = ContextVar("nh_active_secrets", default=())` — **Context tạm thời (ephemeral, tuyệt đối không serialize ra SQLite/JSON)** mang danh sách `known_secrets` (credential giải mã được của request/attempt, `daemon_token`, `client_token`) để `BridgeRecordCaptureHandler` và `BridgeJsonFormatter` redact secret ngắn `< 16` ký tự ngay tại nguồn phát `LogRecord`.
  4. `bind_log_context(...)` (`@contextmanager`):
     - Nhận `ctx: LogCorrelationContext` (hoặc các tham số cập nhật đè lên context hiện tại), tùy chọn `collector: RequestEventCollector | None`, và tùy chọn `active_secrets: tuple[str, ...] | None` (merge deduplicated vào `_ACTIVE_SECRETS`).
     - Gọi `.set(...)` cho từng `ContextVar` được truyền, trả token tuple, và **luôn** `.reset(token)` trong khối `finally:` để không rò rỉ context/secret khi `asyncio.Task` hoặc worker pool tái sử dụng ngữ cảnh.
  5. `get_log_context() -> LogCorrelationContext | None` và `get_active_secrets() -> tuple[str, ...]`: đọc `_LOG_CTX.get()` và `_ACTIVE_SECRETS.get()`.
  6. `record_context_event(event: Mapping[str, Any], *, dedupe_key: tuple[str, str, str, int | None] | None = None) -> bool`:
     - Nếu có `collector = _EVENT_COLLECTOR.get()`, nạp vào `collector.append(...)` kèm các trường correlation hiện hành từ `get_log_context()`. Trả `False` nếu gọi ngoài phạm vi request (khi đó `log_event_pipeline` định tuyến sang `system_events`).

### 2.3. Luồng Truyền Context Xuyên Suốt Request (`http_proxy` → `protocol_bridge` → `AsyncSqliteLogWriter`)

```
HTTP POST /v1/* (http_proxy)
  ├─ Sinh request_id = "req-<hex>", trace_id = sanitize(X-Trace-Id) | "trc-<hex>"
  ├─ Khởi tạo RequestEventCollector(max_events=64)
  └─ with bind_log_context(LogCorrelationContext(request_id, trace_id, stage="http"), collector=collector):
       ├─ Nếu pre-bridge fail (401/403/400/413/500/503) -> ghi system_events / diagnostic_events (hoặc synthetic request_log cho auth/size error có client_id)
       └─ await bridge_proxy_request(...)
            ├─ Inbound (inbound_adapter / inbound_session_freeze): cập nhật context với session_id, turn_id, client_id, stage="inbound"
            ├─ Routing & Gate (L2): cập nhật stage="routing", ghi nhận NH_ROUTE_BLOCKED / NH_GATE_* nếu chặn hoặc chọn
            ├─ Vòng lặp Attempt (attempt_no = 1..N, kể cả rc11_retry):
            │    └─ with bind_log_context(ctx.with_attempt(attempt_no=len(attempts) + 1, leg_id=leg.id, provider_id=prov.id, stage="translate_req|upstream|translate_resp|stream"), active_secrets=secrets):
            │         ├─ Khi kích hoạt RC11 recovery (on_rc11 tại upstream_http_probe/upstream_http_executor):
            │         │  _rec_400 ghi nhận attempt #k (400), sau đó bắt buộc re-bind attempt_no = len(attempts) + 1 cho lượt retry r_idx == 1!
            │         ├─ Mọi lệnh gọi đồng bộ vào protocol_bridge (translate_request, translate_response, build_recovery_request, create_stream_translator, feed_sse_bytes, finalize)
            │         │  khi gọi logging.getLogger("protocol_bridge.*").warning/debug(...) sẽ chạy TRỰC TIẾP trên cùng asyncio Task!
            │         └─ BridgeRecordCaptureHandler (trên logger "protocol_bridge" + "app.*") đọc get_log_context(), get_active_secrets() & _EVENT_COLLECTOR.get()
            │            → gắn chính xác (request_id, trace_id, attempt_no, attempt_uid, leg_id) mà KHÔNG sửa <protocol-bridge>!
            └─ Đường StreamingResponse (SSE live — BẮT BUỘC giữ context sau khi bridge_proxy_request return):
                 ├─ bridge_proxy_request._prime_live chỉ kéo chunk #1 rồi trả BridgedResponse(stream_iter=_PrimedStreamIter(...)) và thoát bind_log_context() trước khi http_proxy trả StreamingResponse.
                 ├─ Do đó, _PrimedStreamIter và iter_live_sse_stream PHẢI mang theo (stream_ctx, collector, active_secrets) của attempt thắng cuộc,
                 │  và bọc vòng lặp chunk 2..N + tr.finalize() + flush cuối trong `with bind_log_context(stream_ctx, collector=collector, active_secrets=active_secrets):` ngay bên trong generator của Starlette!
            └─ Kết thúc request (non-stream hoặc finally của SSE stream):
                 ├─ Gom tr.warnings / tx.warnings / resp_warnings / rec_warnings -> dedupe cùng collector
                 └─ Enqueue nguyên gói (log_data, attempts, collector.snapshot()) vào AsyncSqliteLogWriter.enqueue_request_bundle(...)
```

> **Lưu ý quan trọng với `asyncio.to_thread` & `StreamingResponse`:**
> 1. Trong Python 3.10+, `asyncio.to_thread(fn, *args)` tự động copy `contextvars.copy_context()`, và `RequestEventCollector._lock` (`threading.Lock`) bảo vệ thao tác ghi từ thread phụ. Khi đẩy dữ liệu sang tác vụ nền tách khỏi request (như `AsyncSqliteLogWriter`), mọi thông tin correlation phải đã được **materialized thành dict bất biến** trước khi đưa vào `asyncio.Queue` (và `_ACTIVE_SECRETS` **không bao giờ** đi qua queue hay xuất hiện trong dict).
> 2. Vì Starlette `StreamingResponse` chạy `iter_proxy_sse` trong một `anyio` task riêng sau khi `proxy_post` đã trả `StreamingResponse`, truyền tường minh `(stream_ctx, collector, active_secrets)` vào `_PrimedStreamIter` / `iter_live_sse_stream` là **bắt buộc** để mọi `LogRecord` ở chunk `2..N` và `tr.finalize()` không bị mất `request_id`/`attempt_no` (`None`).

---

## 3. Event Taxonomy & Bảng Ánh Xạ Severity (`DEBUG`/`INFO`/`WARNING`/`ERROR`)

### 3.1. Chuẩn Severity (`4` mức bất biến)

Mọi dòng trong `diagnostic_events` và `system_events` chỉ dùng đúng 4 giá trị `CHECK(severity IN ('DEBUG','INFO','WARNING','ERROR'))`:

| Severity | Ngữ nghĩa kỹ thuật | Khi nào ghi vào SQLite | Khi nào ghi ra `data/logs/nh-router.log` |
|---|---|---|---|
| `DEBUG` | Coercion tất định đã biết trước hoặc vận hành LRU/TTL bình thường của sidecar (không phải lỗi). | Chỉ ghi khi `NH_BRIDGE_LOG_LEVEL=DEBUG` **HOẶC** request kết thúc với lỗi/drift nghiêm trọng (Adaptive Capture, xem §5). | Khi level file handler là `DEBUG`. |
| `INFO` | Sự kiện vòng đời chuẩn (startup, shutdown, commit routing, reload snapshot, recovery `RC11` thành công, client cancel sạch). | Luôn ghi cho `system_events` vòng đời; ghi vào `diagnostic_events` cho sự kiện cấu trúc quan trọng (`NH_RC11_RECOVERED`, `NH_CLIENT_DISCONNECTED`). | Luôn ghi (mức mặc định file log hệ thống: `INFO`). |
| `WARNING` | Protocol drift bất ngờ từ upstream (`response_*`, `sse_*`), lỗi bảo mật/dữ liệu sidecar (`zip_bomb`, `issuer_mismatch`, `corrupt`), route bị chặn/retry (`429`/`5xx`/fallback), HTTP `401/403/400/413`, hoặc rớt bớt event vì đầy hàng đợi. | **Luôn ghi** vào SQLite (cả `diagnostic_events` và `system_events`). | **Luôn ghi**. |
| `ERROR` | Lỗi không phục hồi: `final_error`, `stream_error` không đầy đủ, `InvalidProtocolPayloadError`, HTTP `500`/`503`, `CryptoError`, crash daemon / Tray `pythonw`, lỗi schema/SQLite nghiêm trọng. | **Luôn ghi** vào SQLite (trừ trường hợp chính SQLite hỏng — lúc đó fallback ra file `data/logs/*.log`). | **Luôn ghi**. |

### 3.2. Ánh xạ Đầy Đủ Toàn Bộ Mã `protocol-bridge` (`35` mã `DiagnosticWarning` + `ProtocolBridgeError`)

Bảng dưới đây đối chiếu 100% mã từ `<protocol-bridge>\src\protocol_bridge\` (đã kiểm chứng trực tiếp trên mã nguồn SDK):

#### Nhóm A — `20` mã `emit_diagnostic()` từ `protocol-bridge`

| # | `event_code` (`DiagnosticWarning.code`) | `category` trong `nh-router` | `severity` tất định | Khắc phục lỗi cũ ở `bridge_diagnostics` |
|---|---|---|---|---|
| 1 | `sse_malformed_json` | `stream_drift` | `WARNING` | Giữ `WARNING`; lưu `wire_shape` + `field` |
| 2 | `sse_unexpected_chunk_shape` | `stream_drift` | `WARNING` | Giữ `WARNING` |
| 3 | `sse_unknown_event_type` | `stream_drift` | `WARNING` | Giữ `WARNING` |
| 4 | `sse_unknown_content_block` | `stream_drift` | `WARNING` | Giữ `WARNING` |
| 5 | `sse_unknown_delta_type` | `stream_drift` | `WARNING` | Giữ `WARNING` |
| 6 | `sse_unknown_delta_keys` | `stream_drift` | `WARNING` | Giữ `WARNING` |
| 7 | `sse_unmapped_finish_reason` | `stream_drift` | `WARNING` | Giữ `WARNING` |
| 8 | `response_missing_container` | `response_drift` | `ERROR` (nếu đi kèm `InvalidProtocolPayloadError`) / `WARNING` | Hiện SDK truyền `warnings=None` và `spec_ref=""`; handler bắt qua logger `"protocol_bridge.*"` + exception `details["wire_shape"]` |
| 9 | `response_unknown_message_keys` | `response_drift` | `WARNING` | Lưu đầy đủ vào `diagnostic_events` |
| 10 | `response_unknown_block_type` | `response_drift` | `WARNING` | Lưu đầy đủ |
| 11 | `response_unknown_output_item` | `response_drift` | `WARNING` | Lưu đầy đủ |
| 12 | `response_unknown_part_shape` | `response_drift` | `WARNING` | Lưu đầy đủ |
| 13 | `response_unexpected_shape` | `response_drift` | `WARNING` | Lưu đầy đủ |
| 14 | `response_unmapped_finish_reason` | `response_drift` | `WARNING` | Lưu đầy đủ |
| 15 | `sidecar_ttl_expired` | `sidecar_lifecycle` | **`DEBUG`** | **Sửa lỗi G05:** Trước đây bị gán nhầm `WARNING` do `wire_shape != None` |
| 16 | `sidecar_lru_evicted` | `sidecar_lifecycle` | **`DEBUG`** (LRU/byte thường) / **`WARNING`** (khi `oversized` hoặc `message` chứa `"exceeds max_total_bytes"` / `record.levelno >= logging.WARNING`) | **Sửa lỗi G05:** Phân biệt eviction bình thường (`DEBUG`) vs single entry quá cỡ (`WARNING`) |
| 17 | `sidecar_zip_bomb_rejected` | `sidecar_security` | `WARNING` (hoặc `ERROR` nếu làm gãy hydration) | Luôn ghi + dedupe giữa `decode_sidecar_payload` và `load_sidecar_record` |
| 18 | `corrupt_sidecar_payload` (cũng phủ `invalid_sidecar_record`, `sidecar_entry_too_large` nếu decode ném ra) | `sidecar_security` | `WARNING` | Luôn ghi |
| 19 | `sidecar_issuer_mismatch` | `sidecar_security` | `WARNING` | Ghi kèm 12-char `expected_issuer_fp` / `actual_issuer_fp` từ `wire_shape` |
| 20 | `recovery_unmatched_400` | `recovery` | `WARNING` | Lưu kèm `attempt_no`, `leg_id` |

#### Nhóm B — `14` mã Coercion trực tiếp trong `from_canonical_ir()` + `1` mã Config (`unknown_capability_key`)

Các mã sau là **coercion tất định khi dịch request**, SDK khởi tạo trực tiếp `DiagnosticWarning(...)` không gọi `emit_diagnostic()` (và `from_canonical_ir()` chỉ log `DEBUG` khi `w.wire_shape is None`):

- `mid_conversation_system_dropped`, `assistant_prefill_stripped`, `user_citations_stripped_2026_10_21`, `assistant_document_stripped_2026_10_21`, `tool_choice_downgraded`, `sampling_params_dropped`, `sampling_top_p_dropped`, `thinking_disabled_unsupported`, `effort_clamped`, `dummy_thought_signature_injected`, `chat_tools_with_reasoning_unsupported`, `responses_stream_options_filtered`, `native_tool_stripped`, `unbroken_run_trimmed_prefix`:
  - `category = "request_coercion"`, **`severity = "DEBUG"`** (tất cả `14` mã đều mang nghĩa coercion, kể cả nếu tương lai có gắn `wire_shape` nhẹ).
- `unknown_capability_key` (`capabilities.py:253`, không tự log trong SDK):
  - `category = "capability_audit"`, **`severity = "WARNING"`** (ghi khi `audit_snapshot_capabilities` hoặc validate config).

#### Nhóm C — `ProtocolBridgeError` Exceptions (`protocol_bridge` không tự log)

Khi `translate_request`, `translate_response`, `create_stream_translator` ném `ProtocolBridgeError` — chỉ gồm đúng **4 lớp con thực tế** trong `<protocol-bridge>\src\protocol_bridge\types.py:259-321`: `StatelessGuardError`, `InvalidProtocolPayloadError`, `CapabilityViolationError`, và `UnsupportedFeatureError` (lưu ý `unsupported_protocol`, `corrupt_sidecar_payload`, `capability_violation`, `invalid_canonical_ir` là các giá trị chuỗi `exc.code`, không phải tên class riêng):
- `nh-router` bắt exception tại `L3`, trích `exc.code` (ví dụ `unsupported_protocol`, `invalid_openai_chat_payload`, `missing_messages`, `invalid_anthropic_payload`, `invalid_responses_payload`, `stateless_previous_response_id_forbidden`, `native_tool_rejected`, `corrupt_sidecar_payload`, ...), **`category = "bridge_error"`**, **`severity = "ERROR"`** (hoặc `WARNING` nếu là client payload `400` ở `inbound`), và trích `exc.details.get("wire_shape")` nếu có (`InvalidProtocolPayloadError`).
- **Scrubbing `ProtocolBridgeError.args[0]`:** Vì `canonical_ir.py:163,184` và `schema_utils.py:95` có thể chèn `{key!r}`, `{effort!r}`, `{tool_label!r}` thô vào `str(exc)`, `L3` bắt buộc chạy `sanitize_error_message(exc, known_secrets=get_active_secrets())` (hoặc ánh xạ thông điệp an toàn theo `exc.code`, không echo raw key/value đầu vào) trước khi ghi vào `final_error_message`, `error_message`, hay `message_redacted`.

### 3.3. Taxonomy Mã Sự Kiện Nội Bộ `nh-router` (`NH_*`)

| `event_code` | Bảng đích | `category` | `severity` | Mô tả & Trường `context_json` / `details_json` bắt buộc |
|---|---|---|---|---|
| `NH_SYS_STARTUP` | `system_events` | `lifecycle` | `INFO` | Khởi động `create_app` lifespan: `version`, `db_path`, `tables_count`, `migrations_applied`, `bridge_version`, `bridge_log_level`. |
| `NH_SYS_SHUTDOWN` | `system_events` | `lifecycle` | `INFO` | Tắt daemon sạch sẽ: `uptime_s`, `writer_flushed`, `writer_dropped_total`. |
| `NH_SYS_CAPABILITY_AUDIT` | `system_events` | `capability_audit` | `INFO` / `WARNING` | Kết quả `audit_snapshot_capabilities` (`RC05`) lúc startup hoặc `snapshot_reloaded`: `violations_count`, `warnings_count`, `leg_ids`. |
| `NH_SYS_MIGRATION_APPLIED` | `system_events` | `database` | `INFO` | Ghi nhận phiên bản migration mới vào `schema_migrations`: `version`, `name`, `applied_columns`. |
| `NH_SYS_RETENTION_PURGE` | `system_events` | `retention` | `INFO` | Kết quả 1 chu kỳ dọn dẹp + `wal_checkpoint`: `deleted_counts`, `db_bytes_before`, `db_bytes_after`, `size_cap_triggered`. |
| `NH_SYS_LOG_WRITER_DROPPED` | `system_events` + file | `log_pipeline` | `WARNING` | Hàng đợi `AsyncSqliteLogWriter` đầy (`maxsize=2048`) làm rớt log/event: `dropped_delta`, `dropped_total`, `queue_size`. |
| `NH_SYS_SIDECAR_SUMMARY` | `system_events` | `sidecar_lifecycle` | `DEBUG` / `WARNING` | Tổng hợp định kỳ từ `sidecar.drain_warnings()` (tách khỏi request path): ghi nhận `sidecar_ttl_expired` & `sidecar_lru_evicted` thường (`ttl_expired`, `lru_evicted`, không double-count các mã bảo mật đã bắt trên request path). |
| `NH_SYS_UNHANDLED_EXCEPTION` | `system_events` + file | `runtime_error` | `ERROR` | Exception không bắt được ở `app.main`, `retention_loop`, hoặc lifespan. |
| `NH_TRAY_STARTED` / `NH_TRAY_CRASH` | `data/logs/nh-router-tray.log` (+ `system_events` nếu DB mở được) | `tray` | `INFO` / `ERROR` | `sys.excepthook` / `threading.excepthook` / lỗi `_notify` (`cli_tray_app`), clipboard & `iconbitmap` (`cli_tray_platform`) trong `pythonw`. |
| `NH_HTTP_AUTH_REJECTED` | `system_events` (và/hoặc `diagnostic_events`) | `http_security` | `WARNING` | Từ chối `401`/`403` tại `http_proxy` hoặc control-plane: `path`, `method`, `reason_code`, `client_hint_masked` (tuyệt đối không lưu raw token). |
| `NH_HTTP_PAYLOAD_REJECTED` | `diagnostic_events` | `http_inbound` | `WARNING` | Từ chối `400` (`invalid_json`) / `413` (`payload_too_large`) tại `http_proxy` trước khi vào `L3`: `status_code`, `content_length`, `client_id`. |
| `NH_HTTP_INTERNAL_ERROR` | `diagnostic_events` + `system_events` | `http_runtime` | `ERROR` | `500` (`CryptoError` / `Exception`) hoặc `503` (`SqliteTxError`) tại `http_proxy` hoặc control-plane. |
| `NH_CTRL_MUTATION` | `system_events` | `control_plane` | `INFO` | Các tác vụ ghi cấu hình (commit draft, undo version, catalog/legs/keys/client mutate, agent gateway `commit`/`undo_version`, reload snapshot) với `actor_id`, `principal`, `target_id`. |
| `NH_VISION_REQUEST_METADATA` | `diagnostic_events` | `vision_request` | `INFO` | Zero-content VISION tại `inbound` trước routing và `client_req`/`upstream_req` trước/sau translation mỗi attempt: số ảnh, nguồn/vị trí/detail hữu hạn, byte estimate, kích thước header, scan partial và budget catalog. `context_json <= 4096B`; không lưu nội dung, URL, file ID, header hay secret. Nguồn `vision_request_diagnostics`, dedupe `(source, event_code, stage, attempt_no)`. Xem [hợp đồng và giới hạn](VISION-REQUEST-TELEMETRY.md). |
| `NH_VISION_METADATA_UNAVAILABLE` | `diagnostic_events` | `vision_request` | `WARNING` | Bước đo VISION lỗi: thông điệp cố định, không echo exception/payload; cùng nguồn và khóa dedupe theo stage/attempt. Telemetry best-effort không làm hỏng request. |
| `NH_HISTORY_TURNS` | `diagnostic_events` | `history_turns` | `INFO` | [Lịch sử Responses](HISTORY-TURN-POOL.md) tại `inbound` và `upstream_req` trước khi trừ lượt gửi. Ghi `rule_version`, `stage`, `history_model_turns`, `confidence`, `reason`, `reused`. Chỉ đo, không lưu chuỗi phân loại hay nội dung. |
| `NH_ISSUER_REPLAY` | `diagnostic_events` | `recovery` | `INFO` | `replay_route.prepare()` chốt issuer trước khi gửi Responses; `source=session_continuity`. `replay_mode` là `same_issuer` khi giữ nguyên bản gốc cùng issuer, hoặc `reason` của bản dựng lại (`compatible`/`compatible_without_summary`/`cold_resume`). Phát sau kiểm tra issuer/wire ở mỗi lần chuẩn bị có issuer bị ghim; không dùng làm bộ đếm dispatch. Không ghi ciphertext hay nội dung. |
| `NH_REPLAY_DEGRADED` | `diagnostic_events` | `recovery` | `WARNING` | Bản replay độc lập bị từ chối và bản hạ cấp cold-resume đã qua chốt issuer/wire tại `prepare()` (0.8.32); `source=session_continuity`, `replay_blocked_reason` là mã chặn của bản thường, `degraded_to='cold_resume'`. Phát tối đa một lần mỗi request trước dispatch; dò `can_backup()` hoặc bản hạ cấp vẫn bị từ chối không phát. Số lần gửi thật do `dispatch_count` ghi nhận. Không ghi ciphertext, summary hay body. |
| `NH_PROMPT_REPLACED` | `diagnostic_events` | `prompt_rewrite` | `INFO` | Provider prompt literal replacement đã match trên payload upstream sau protocol translation: `dst_proto`, `context_json.rule_hits` (rule ID → số match). Zero-content bắt buộc: tuyệt đối không ghi `find`, `replace`, prompt gốc/kết quả, body, ciphertext, header hay secret. Không phát event nếu không có match. |
| `NH_ROUTE_DECISION` | `diagnostic_events` | `routing` | `DEBUG` / `WARNING` | Quyết định định tuyến (`template_id`, `matched_leg_id`, `matched_window_id`, `blocked_legs_count`, `reason`); `WARNING` nếu `gate_blocked_all`/`unassigned_type`/`client_disabled`. |
| `NH_TURN_LIMIT_REACTIVE` | `diagnostic_events` + `nh-router*.jsonl` | `routing_gate` | `WARNING` | Upstream trả lỗi chạm giới hạn lượt theo prompt (`error_class="turn_limit"`, `error_code="turn_limit_reached"`, không cooldown/dead key): `scope` (`provider`\|`leg`\|`credential`), `entity_id`, `status_code`. |
| `NH_TURN_LIMIT_BLOCKED` | `diagnostic_events` + `nh-router*.jsonl` | `routing_gate` | `WARNING` | Cổng AND / Failover chặn ứng viên do chạm giới hạn lượt ở cấp `provider`/`leg`/`credential`: `scope`, `phase` (`proactive`\|`failover`), `leg_id`, `provider_id`. |
| `NH_TURN_LIMIT_CRED_SKIPPED` | `diagnostic_events` + `nh-router.jsonl` | `routing_gate` | `INFO` | Bỏ qua một phần key/credential đã hết lượt trong khi vẫn còn key khả dụng khác trên cùng leg: `scope="credential"`, `phase="proactive"`, `skipped_cred_ids`. |
| `NH_ATTEMPT_FAILED` | `diagnostic_events` | `upstream` | `WARNING` / `ERROR` | Lỗi upstream HTTP `>= 400` hoặc timeout: `status_code`, `error_class`, `script_action`, `cap_reached`, `error_wire_shape`. |
| `NH_RC11_ATTEMPTED` / `NH_RC11_RECOVERED` | `diagnostic_events` | `recovery` | `INFO` / `WARNING` | Thực thi `build_recovery_request` (`RC11`) khi gặp HTTP 400: `recovered` (`true`/`false`), `script_action="rc11_retry"`. |
| `NH_STREAM_NON_SSE` | `diagnostic_events` | `stream_drift` | `WARNING` | `sse_non_sse_content_type` (`RC09`, từ `build_non_sse_stream_warning`). |
| `NH_STREAM_TERMINAL_ERROR` | `diagnostic_events` | `stream_error` | `ERROR` | `tr.terminal_error` được parser phát hiện trong SSE; lưu `redact_error_summary` + `redact_nested_secrets`, **không** lưu raw payload. |
| `NH_STREAM_INCOMPLETE` | `diagnostic_events` | `stream_error` | `ERROR` | Stream kết thúc khi `not tr.is_complete` và `tr.terminal_error is None` (upstream cắt ngang trước `[DONE]`/`message_stop`). |
| `NH_STREAM_PRECOMMIT_COMMITTED` | `diagnostic_events` | `stream_lifecycle` | `INFO` | `PreCommitSseShield` xả bộ đệm trước byte đầu (tối đa 1 lần/request, phát tại `L3_protocol_bridge/stream_precommit_shield`). Zero-content bắt buộc: `context_json = {commit_reason, tap_mode, buffered_frames, buffered_bytes, released_frames, released_bytes, held_event_types, trigger_event_types}` với `commit_reason` ∈ {`non_holdable`, `frame_limit`, `byte_limit`, `frame_and_byte_limit`, `eof_flush`}, `tap_mode` bool/null, các số là số nguyên không âm, danh sách là **tên loại event** (không phải nội dung). Cấm lưu prompt/delta/token/id/header; sự kiện này không làm đổi byte phát ra hay tiền tố prompt cache. |
| `NH_CLIENT_DISCONNECTED` | `diagnostic_events` | `stream_lifecycle` | `INFO` | Client chủ động ngắt kết nối (`asyncio.CancelledError` / `GeneratorExit` trên `iter_live_sse_stream` hoặc `consume_upstream_stream`); `request_logs` ghi chuẩn `CHECK`-hợp lệ: `outcome_category="final_error"`, `status_code=499`, `final_error_class="client_disconnected"` (loại trừ khỏi KPI `errors_24h`/tỷ lệ lỗi router), tách biệt rõ khỏi `NH_STREAM_INCOMPLETE`. |
| `NH_WIRE_TRACE` | `diagnostic_events` | `wire_trace` | `INFO` | Tóm tắt Zero-Content 4 chặng (`client_req`, `upstream_req`, `upstream_res`, `client_res`), SSE timeline và `error_stage` khi wire chuẩn (`anomalies=[]`, `healed_frames=0`). Từ 0.8.4, 504 với `error_code=buffer_time_limit` ở lần gọi cuối ghi `field=error_stage.code=buffer_time_limit`, `error_stage.source=router_buffer` dù đã nhận frame hay chưa. Giữ `7` ngày (`debug_retention_days`). |
| `NH_WIRE_ANOMALY` | `diagnostic_events` | `wire_trace` | `WARNING` | Tóm tắt Wire Trace 4 chặng khi phát hiện bất thường schema, sai lệch vòng đời SSE hoặc runtime Self-Heal (`healed_frames > 0`); giữ `60` ngày và cộng vào `drift_count` trên `request_logs`. |
| `NH_EVENT_CAP_REACHED` | `diagnostic_events` | `log_pipeline` | `WARNING` | Request sinh > `MAX_EVENTS_PER_REQUEST` (`64`) sự kiện; ghi 1 sự kiện tổng hợp kèm `dropped_events`. |

### 3.4. Quy tắc Chống Trùng Lặp (Deduplication Contract)

`protocol_bridge.emit_diagnostic()` vừa ghi vào `warnings` (nếu không `None`), vừa bắn `LogRecord` lên `logging.getLogger(logger_name)`. Để không ghi 2 dòng giống hệt nhau vào `diagnostic_events`:
- Mọi sự kiện đưa vào `RequestEventCollector` sử dụng khóa dedupe `4`-tuple:
  ```python
  dedupe_key = (source_origin, event_code, field, attempt_no)
  # Ví dụ chuẩn hóa:
  # - từ LogRecord của protocol_bridge hoặc DiagnosticWarning trong cùng attempt:
  #   ("protocol_bridge", code, field, attempt_no)
  ```
- Thứ tự ưu tiên: Nếu `BridgeRecordCaptureHandler` đã bắt được `LogRecord` kèm `pb_code` + `pb_wire_shape` trong cùng `(request_id, attempt_no)`, bước thu thập cuối attempt từ `warnings` (`tx.warnings`, `resp_warnings`, `tr.warnings`, `rec_warnings`) kiểm tra khóa `("protocol_bridge", w.code, w.field, attempt_no)` — nếu đã có bản ghi đầy đủ `wire_shape` thì không chèn trùng; nếu `LogRecord` không phát sinh (ví dụ `14` mã `DiagnosticWarning` trực tiếp khi `wire_shape != None` hoặc `NH_BRIDGE_LOG_LEVEL > DEBUG` hoặc `unknown_capability_key`), danh sách `warnings` vẫn đảm bảo không bị sót sự kiện!

---

## 4. Tích hợp `<protocol-bridge>` & Sự kiện Ngoài Vòng Đời Request

### 4.1. Điểm nối chính xác với `<protocol-bridge>` (Không sửa code SDK)

1. **`LOGGER_NAME = "protocol_bridge"` và 12 child loggers (`types.py:52,333-335`):**
   - Trong `app/atoms/L3_protocol_bridge/log_event_pipeline/`: giữ tương thích với `configure_bridge_observability` / `teardown_bridge_observability` hiện có tại `bridge_diagnostics`, bổ sung `BridgeRecordCaptureHandler(logging.Handler)` gắn lên `logging.getLogger(LOGGER_NAME)` và logger `"app"`.
   - **Chống double-capture `pb_drift` trên `"app"`:** `BridgeRecordCaptureHandler.emit()` bắt buộc kiểm tra và **bỏ qua** nếu `LogRecord` có thuộc tính `pb_drift` (`getattr(record, "pb_drift", None) is not None`), vì các bản ghi `emit_bridge_warnings(...)` trên logger con của `"app"` đã được nạp trực tiếp qua `record_context_event(...)` với khóa dedupe `("protocol_bridge", w.code, w.field, attempt_no)`.
   - **Cấp độ logger & Redaction an toàn khi chạy đa nhiệm:** Handler capture đọc `get_log_context()` và `get_active_secrets()` từ `contextvars`. Lưu ý `pkg_logger.level` tối thiểu phải cho phép `WARNING` (hoặc `DEBUG` khi `NH_BRIDGE_LOG_LEVEL=DEBUG`), dùng khóa `_LOG_LOCK` (`threading.RLock`) khi attach/detach để tương thích tuyệt đối với pattern `try ... finally: teardown_bridge_observability()` trong test suite.
   - **Sửa `BridgeJsonFormatter` (`bridge_diagnostics/atom.py:36-46`):** bổ sung `"message": redact_secrets(record.getMessage(), known_secrets=get_active_secrets())`, `"request_id"`, `"trace_id"`, `"attempt_no"`, `"leg_id"` (lấy từ `LogRecord` hoặc `get_log_context()`), và `"exc_text"` (đã qua `redact_secrets(..., known_secrets=get_active_secrets())`) khi `record.exc_info` khác `None`.
2. **`InvalidProtocolPayloadError.details["wire_shape"]`:**
   - Khi `response_to_ir` / `translate_response` ném `InvalidProtocolPayloadError`, `L3` (`upstream_attempt_io` / `stream_live_sse` / `stream_sse_consumer`) phải đọc `exc.details.get("wire_shape")`, chạy `redact_nested_secrets(..., known_secrets=get_active_secrets())` (quét **cả dict keys lẫn values**) + cắt trần `MAX_WIRE_SHAPE_BYTES=4096`, gắn vào `AttemptTrace.error_wire_shape` và ghi event `ERROR` vào `diagnostic_events`.
3. **Thu thập đầy đủ `warnings`, `tr.terminal_error` & Hủy kết nối (`iter_live_sse_stream` + `consume_upstream_stream`):**
   - Non-stream: thu thập `tx.warnings`, `resp_warnings` (`translate_response(..., warnings=resp_warnings)`), `rec_warnings` (`build_recovery_request`).
   - Stream (`BaseStreamTranslator`, cả mode dịch, **Tap Mode** `tap_passthrough=True` trong `stream_live_sse.iter_live_sse_stream`, lẫn **Buffered / SSE→JSON Mode** trong `stream_sse_consumer.consume_upstream_stream`): sau `tr.finalize()`, luôn đọc `tr.warnings`, `tr.is_complete`, và `tr.terminal_error`.
   - Khi `tr.terminal_error is not None` (ở cả `iter_live_sse_stream` lẫn `consume_upstream_stream`): bắt buộc chạy `summarize_upstream_error(status_code or 502, tr.terminal_error, dst_proto=dst_proto, known_secrets=known_secrets)` → lưu `error_wire_shape_json` + `error_message` đã redact (tuyệt đối không đọc thẳng `(tr.terminal_error or {}).get("message")` chưa redact) và ghi event `NH_STREAM_TERMINAL_ERROR`.
   - Khi `not tr.is_complete and tr.terminal_error is None`:
     - Nếu thoát do client hủy (`asyncio.CancelledError` / `GeneratorExit` trên `iter_live_sse_stream`, hoặc `asyncio.CancelledError` trên `consume_upstream_stream`): đánh dấu `is_client_cancel = True`, ghi `NH_CLIENT_DISCONNECTED` (`INFO`), ghi `request_logs` với giá trị **hợp lệ `CHECK`** là `outcome_category = "final_error"`, `status_code = 499`, `final_error_class = "client_disconnected"` (và **loại trừ** `final_error_class = 'client_disconnected'` khỏi chỉ số `errors_24h` / tỷ lệ lỗi router trong `repo_logs_metrics` và `nhctl doctor`), sau đó **BẮT BUỘC `raise` lại `CancelledError` / `GeneratorExit`** (không được nuốt `GeneratorExit` hay `CancelledError`).
     - Nếu upstream đứt ngang / EOF bất thường: ghi `NH_STREAM_INCOMPLETE` (`ERROR`).
4. **Xử lý `InMemoryLRUSidecar` (Chống Lẫn Session & Double-Counting):**
   - **Quy tắc bắt buộc:** Cấm gọi `drain_sidecar_warnings(sc)` bên trong `stream_and_response_bridge` hay `stream_live_sse` trên từng request (G04).
   - **Phân tách đường đi theo loại mã (`G04` + `G05`):** Vì `InMemoryLRUSidecar.get_bytes()` / `set_bytes()` (`sidecar.py:296-305,322-371`) dọn TTL/LRU của **các session khác** ngay trong luồng của request hiện tại và đồng thời ghi vào `self._warnings`:
     - **`sidecar_ttl_expired` và `sidecar_lru_evicted` thường (không oversized):** `BridgeRecordCaptureHandler` bắt buộc **lọc bỏ khỏi per-request `RequestEventCollector`** (không gắn vào `request_id`/`diagnostic_events` của Request B khi Request B vô tình kích hoạt purge/evict session A!). Các mã này chỉ được thu thập định kỳ qua `sidecar.drain_warnings()` ngoài request path (`_retention_loop` / `poll_sidecar_diagnostics`) và ghi **duy nhất vào `system_events` (`NH_SYS_SIDECAR_SUMMARY`)** — triệt tiêu hoàn toàn cross-session misattribution và double-counting.
     - **`sidecar_zip_bomb_rejected`, `corrupt_sidecar_payload` (gồm `invalid_sidecar_record`/`sidecar_entry_too_large`), `sidecar_issuer_mismatch`, và `sidecar_lru_evicted` oversized (`record.levelno >= logging.WARNING`):** thuộc trực tiếp về payload/entry đang được request hiện tại giải mã/ghi, nên `BridgeRecordCaptureHandler` **giữ trên request path** (gắn `request_id` qua `contextvars` vào `RequestEventCollector` → `diagnostic_events`). Khi `_retention_loop` gọi `sidecar.drain_warnings()`, các mã bảo mật này **chỉ** tính tổng hợp nếu chưa xử lý hoặc bỏ qua không chèn lại vào `diagnostic_events`.

### 4.2. Sự kiện Ngoài Vòng Đời Request (Startup, Shutdown, Pre-Bridge, Uvicorn, Windows Tray)

1. **Lifespan (`app/main.py`):**
   - **Startup:** Ngay sau `init_database(eff_db)` và `configure_bridge_observability(...)`, cấu hình `RotatingFileHandler` cho logger `"app"` và `"protocol_bridge"` trỏ tới `<data_dir>/logs/nh-router.log` (`maxBytes=10*1024*1024`, `backupCount=5`, UTF-8, formatter JSON/structured redacted). Ghi `NH_SYS_STARTUP` và `NH_SYS_CAPABILITY_AUDIT` (kết quả `audit_snapshot_capabilities` `RC05`) vào `system_events`.
   - **Runtime Unhandled / Retention Errors:** Gắn hook ghi `NH_SYS_UNHANDLED_EXCEPTION` vào `system_events` (best-effort) + `nh-router.log`.
   - **Shutdown:** Gọi `await writer.flush_and_close(timeout_s=5.0)` **trước** `close_bridge_pool()` và `teardown_bridge_observability()`, đồng thời ghi `NH_SYS_SHUTDOWN`.
2. **Pre-Bridge HTTP (`L4b_http/http_proxy` & Control-Plane):**
   - Tại `http_proxy`: mọi từ chối trước `bridge_proxy_request` (`401`/`403` auth, `400` JSON lỗi, `413` quá kích thước, `500` `CryptoError`/`Exception`, `503` `SqliteTxError`) phải đẩy sự kiện qua `log_event_pipeline` → `AsyncSqliteLogWriter.enqueue_system_event` / `enqueue_diagnostic_event` (chỉ lưu metadata đã redact, không lưu body thô hay header token).
   - Tại control-plane (`http_routing`, `http_routing_drafts`, `http_agent_gateway`, `http_catalog`, `http_catalog_legs`, `http_catalog_keys`, `http_clients`): mọi mutation (`commit`, `undo`, `catalog_mutate`, `leg_mutate`, `key_mutate`, `client_mutate`, agent tool `commit`/`undo_version`) ghi `NH_CTRL_MUTATION` vào `system_events` (non-blocking, không làm hỏng response chính).
3. **Uvicorn Runtime Rotation (`L4a_cli/cli_tray_daemon`):**
   - Hiện `ManagedRouterProcess.start()` (`cli_tray_daemon/atom.py:164-181`) chỉ kiểm tra `5 MiB` tại thời điểm `start()`, sau đó chuyển hướng `stdout`/`stderr` trực tiếp vào file khiến file phình vô hạn nếu daemon chạy nhiều ngày.
   - Chuẩn mới: Truyền cấu hình log của `app/main.py` dùng `logging.handlers.RotatingFileHandler` nội bộ trong tiến trình FastAPI/uvicorn (`10 MiB × 5` file = tối đa `50 MiB`), còn `stdout`/`stderr` của subprocess uvicorn chỉ nhận lỗi khởi động bootstrap với log level `--log-level warning` và kiểm tra rotate lúc `start()`.
4. **Windows Console-less Tray (`pythonw -m app.cli.tray` — `cli_tray_app`, `cli_tray_platform` & `app/cli/tray.py`):**
   - Khi chạy bằng `pythonw.exe`, `sys.stdout` và `sys.stderr` có thể là `None` hoặc bị nuốt hoàn toàn.
   - `cli_tray_platform` + `app/cli/tray.py` / `cli_tray_app` phải cài đặt ngay từ đầu hàm khởi chạy:
     - `RotatingFileHandler` tại `<data_dir>/logs/nh-router-tray.log` (`2 MiB × 3` file).
     - `sys.excepthook` và `threading.excepthook` ghi full traceback **đã chạy qua `redact_secrets(..., known_secrets=get_active_secrets())`** vào `nh-router-tray.log` (và thử ghi best-effort 1 bản ghi `NH_TRAY_CRASH` vào `system_events` thông qua `sqlite_log_writer.write_system_event_sync` nếu DB khả dụng, bọc `try/except` để không bao giờ gây crash dây chuyền khi đóng app).
     - Các khối `except` nuốt lỗi trong `_notify` (`cli_tray_app:59-60`), `copy_to_clipboard` (`cli_tray_platform:123-124`), `iconbitmap` (`cli_tray_platform:151-152`) phải gọi logger cảnh báo kèm exception type/message đã redact.

---

## 5. Chính sách Dữ liệu Adaptive Zero-Content & Bảo mật Redaction

### 5.1. Nguyên tắc Adaptive Zero-Content

Từ P08 (`0.8.8`), với [hồ sơ stream hợp nhất](SESSION-CONTINUITY.md#kết-quả-cuối-của-hồ-sơ-stream-hợp-nhất-p08-088) đang bật, router để trống `final_error_message` và `error_message` của từng lần thử khi ghi log để tránh lưu nội dung upstream nhắc lại. Dùng `recovery_outcome`, `last_failure`, `script_action` và status để tra nguyên nhân. Giữ định dạng trả lỗi cho client.

| Trạng thái Request | Quy tắc lưu trữ | Trường được ghi | Trường **CẤM** lưu |
|---|---|---|---|
| **Thành công bình thường** (`200 OK`, `outcome_category in ('success', 'recovered')` không có drift nghiêm trọng) | **Strict Zero-Content** | Metadata định tuyến (`request_id`, `trace_id`, `session_id`, `session_source`, `turn_id`, `turn_source`, `leg_id`, `provider_id`, `model_id`, `protocol`, `matched_window_id`, `route_reason`), token/usage/cost (`billing_certainty`), `prefix_hash`, `warning_count`, `drift_count`, và các `DiagnosticWarning` ở mức `INFO`/`WARNING` nếu có (chỉ khi `NH_BRIDGE_LOG_LEVEL=DEBUG` mới ghi thêm coercion `DEBUG`). **`request_logs.user_prompt = ""`**. | Mọi văn bản prompt, chat history, assistant completion, reasoning/thinking text, tool arguments, `thoughtSignature`, raw HTTP headers, raw request/response JSON body, API key / OAuth token. |
| **Có sự cố / Bất thường** (`4xx`, `5xx`, `final_error`, `gate_blocked_all`, `stream_error`, timeout, non-SSE `RC09`, `InvalidProtocolPayloadError`, hoặc `drift_count > 0`) | **Adaptive Deep Capture (Bounded & Redacted)** | Toàn bộ metadata trên + **lưu đầy đủ các `DEBUG`/`WARNING`/`ERROR` diagnostic events trong collector của request đó** (bỏ qua ngưỡng `NH_BRIDGE_LOG_LEVEL` trên DB đối với request lỗi), `error_code`, `error_wire_shape_json` (từ `redact_error_summary` / `summarize_wire_shape`), `context_json` redacted cho route/gate/error-script. `request_logs.user_prompt` vẫn giữ `""`. | Vẫn **CẤM TUYỆT ĐỐI** lưu raw prompt, raw completion, raw `error.message` chưa redact, raw tool args, hoặc bất kỳ secret nào. Mọi shape bất thường chỉ là **cấu trúc khung** (`str(len=N)`, `dict(keys=M)`, key đã lọc). |

> **Thay đổi bắt buộc đối với `user_prompt` (`G01`):**
> Ngừng trích xuất và ghi nội dung `user_prompt` ở `inbound_session_freeze/atom.py:183-206`, `stream_and_response_bridge/atom.py:187,224`, và `stream_live_sse/atom.py:220` — luôn truyền `user_prompt=""`. Giữ nguyên cột `request_logs.user_prompt TEXT NOT NULL DEFAULT ''` trong SQLite và câu `LIKE` trong `repo_logs_query` để không phá schema cũ hay `ui/dist/` (vốn không đọc `user_prompt`). Đồng thời trong migration `0001_logging_v040`, bắt buộc chạy `UPDATE request_logs SET user_prompt = '' WHERE user_prompt != ''` để dọn sạch các prompt lịch sử còn sót trên DB cũ (tránh rò rỉ qua `export_logs` hoặc tìm kiếm `LIKE`).

Telemetry VISION `0.7.14` chỉ lưu số đếm, dimensions/byte estimate giới hạn, nhãn hữu hạn và budget catalog trong `context_json <= 4096B`; tối đa 3 ảnh mẫu không chứa nội dung. Năm key số `routing_estimated_context_tokens`, `routing_image_tokens_each`, `image_tokens_reference_low`, `image_tokens_reference_high`, `image_tokens_reference_unknown` được allowlist tường minh trong `log_event_codec`; key nhạy cảm khác vẫn redact. Reference 85/170 không phải usage vendor và không được đưa vào gate. Xem [VISION-REQUEST-TELEMETRY](VISION-REQUEST-TELEMETRY.md) để tra log, hiểu unknown/partial và giới hạn RC11.

### 5.2. Chuỗi Redaction Đa Tầng (Defense-in-Depth)

Lý do phải kết hợp cả **SDK** lẫn **Host** (đã kiểm chứng trực tiếp trên `types.py`): `<protocol-bridge>` dùng `_is_sensitive_identifier()` (`types.py:501-517`) để kiểm tra 30 prefix bí mật (`sk-`, `AIza`, `ghp_`, ...) và chuỗi dài `>= 16` ký tự phức tạp, nhưng **sẽ bỏ lọt secret ngắn `< 16` ký tự không có prefix chuẩn** (ví dụ `"mysecret99"`) hoặc tên dict key ngắn không có chữ số (`_safe_dict_key` tại `types.py:55,520-524`). Do đó, mọi payload đi vào SQLite hoặc file log bắt buộc qua **3 lớp**:

1. **Lớp 1 — Cấu trúc SDK (`protocol_bridge`):**
   - HTTP error body `>= 400` hoặc `tr.terminal_error` → `protocol_bridge.redact_error_summary(status_code, raw_body, dst_proto=dst_proto)` (chỉ giữ `http_status`, `dst_proto`, `body_kind`, `body_len`, `wire_shape`, `error_type/code/status/param` qua `safe_enum_label`; **không bao giờ** copy `error.message`).
   - Payload lạ không phải lỗi HTTP → `protocol_bridge.summarize_wire_shape(obj, max_depth=3, max_keys=24, max_items=4)`.
2. **Lớp 2 — Quét Secret Đệ Quy (`bridge_diagnostics.redact_nested_secrets` trên CẢ keys & values):**
   - Áp dụng `redact_nested_secrets(obj, known_secrets=active_secrets)` lên **mọi** dict/list (`wire_shape`, `error_wire_shape`, `context`, `details`), trong đó `active_secrets` lấy từ `_ACTIVE_SECRETS` `ContextVar` (tạm thời, không bao giờ serialize) chứa credential giải mã của request và secret cấu hình (`daemon_token`, `client_token`).
   - **Bắt buộc redact cả dict keys lẫn dict values:** Nếu một key trong `wire_shape` khớp `known_secrets` hoặc mẫu secret của `crypto_aead` / `redact_secrets(key, known_secrets=active_secrets)`, phải thay tên key đó bằng `"[REDACTED_KEY]"` trước khi lưu `wire_shape_json` (chống lọt canary/secret ngắn qua `_safe_dict_key`).
3. **Lớp 3 — Chuỗi văn bản (`crypto_aead.redact_secrets` + Siết Regex `crypto_aead` & `ProtocolBridgeError`):**
   - Áp dụng `redact_secrets(text, known_secrets=active_secrets)` lên **mọi** chuỗi thông điệp (`message_redacted`, `final_error_message`, `error_message`, `exc_text`, dòng log file `nh-router.log` / `nh-router-tray.log`, kể cả trong `BridgeRecordCaptureHandler`, `BridgeJsonFormatter`, và `tray` `excepthook`).
   - **Siết chặt các lỗ hổng regex trong `L0_foundation/crypto_aead/atom.py:29-41`:**
     - `_RE_QUERY_SECRET`: đổi `api[-_]key` thành `api[-_]?key` và bổ sung `auth` (bắt được `?apikey=...` và `?auth=...`).
     - `_RE_BEARER_SECRET`: cho phép redact token ngắn/thuần chữ thường đứng sau scheme xác thực rõ ràng (`Bearer|Basic|ApiKey|Token|OAuth`) mà không bỏ sót `"Bearer mysecretkey"` do ngưỡng `_RE_CRED_CHAR`.
     - `_DICT_KEYS`: bổ sung `token_value`, `api_secret`, `private_key`, `credential`.
   - **Scrubbing `ProtocolBridgeError.args[0]`:** Mọi `ProtocolBridgeError` bắt tại `L3` phải qua `sanitize_error_message(exc, known_secrets=active_secrets)` (không giữ raw `{key!r}`/`{effort!r}`/`{tool_label!r}` chứa prompt/canary nếu vượt ngưỡng cho phép).

### 5.3. Giới hạn Dung lượng & Cắt Trần (Truncation Caps)

Mọi hằng số trần đặt tập trung và ép cứng trước khi đưa vào `RequestEventCollector` / `AsyncSqliteLogWriter`:

| Hằng số | Giá trị mặc định | Phạm vi áp dụng | Hành vi khi vượt trần |
|---|---|---|---|
| `MAX_WIRE_SHAPE_BYTES` | `4096` bytes (UTF-8 JSON) | `diagnostic_events.wire_shape_json`, `request_attempts.error_wire_shape_json` | Nếu JSON serialized `> 4096` bytes: thử lại `summarize_wire_shape(..., max_depth=2, max_keys=12, max_items=2)`; nếu vẫn vượt → thay bằng `{"_truncated": true, "orig_bytes": N, "preview": utf8_prefix_3500}` (đóng gói thành JSON hợp lệ). |
| `MAX_ERROR_MSG_CHARS` | `1024` ký tự | `diagnostic_events.message_redacted`, `system_events.message_redacted`, `request_attempts.error_message` | Cắt gọn tại `1021` ký tự + `"..."` **sau khi** đã redact (không bao giờ cắt giữa chuỗi để lộ phần đuôi chưa redact). *(Riêng `request_logs.final_error_message` giữ tương thích `sanitize_error_message(..., max_length=1024)`).* |
| `MAX_EVENT_DETAIL_BYTES` | `4096` bytes (UTF-8 JSON) | `diagnostic_events.context_json`, `system_events.details_json` | Cắt bớt các key phụ hoặc thay bằng `{"_truncated": true, "orig_bytes": N}`. |
| `MAX_EVENTS_PER_REQUEST` | `64` sự kiện | `RequestEventCollector` trên mỗi `request_id` | Khớp với `MAX_STREAM_WARNINGS = 64` của `protocol-bridge`. Khi chạm trần, ngưng chèn thêm event thường (ưu tiên giữ `ERROR` nếu cần bằng slot dự phòng `4` slot cuối cho `ERROR`), tăng `dropped_events` và phát 1 event `NH_EVENT_CAP_REACHED`. |

### 5.4. Bất biến Bảo mật & Kiểm chứng Canary (Security Invariants)

Hệ thống chỉ đạt kiểm thử khi thỏa mãn 5 bất biến sau với mọi chuỗi canary (`CANARY_PROMPT = "CANARY_USER_SECRET_PROMPT_XYZ"`, `CANARY_KEY = "sk-canary-test-99887766"`, `CANARY_SHORT = "mysecret99"`, `CANARY_THINK = "CANARY_THOUGHT_SIG_ABC"`):
1. `CANARY_PROMPT`, `CANARY_THINK`, và tool arguments **không xuất hiện** trong bất kỳ cột nào của `request_logs`, `request_attempts`, `diagnostic_events`, `system_events`, file `nh-router.log`, `nh-router-tray.log`, hay output của `export_logs`.
2. `CANARY_KEY` và `CANARY_SHORT` (khi nằm trong `known_secrets` hoặc header/JSON auth) **không xuất hiện** dưới dạng plaintext ở bất kỳ bảng SQLite hay file log nào.
3. Trên request `200 OK`, `request_logs.user_prompt == ""`.
4. `export_logs` CSV vẫn giữ `_csv_cell` chống formula injection (`=`, `+`, `-`, `@`, `\t`, `\r`) cho mọi cột chuỗi và JSON.
5. `NH_HTTP_AUTH_REJECTED` không bao giờ ghi raw `Authorization` / `x-api-key` — chỉ ghi `fingerprint` (prefix SHA-256) hoặc `masked_value`.

---

## 6. Kiến trúc SQLite, Migration An toàn, Non-Blocking Write & Retention

### 6.1. Thiết lập `PRAGMA` Chuẩn

Duy trì trong `app/atoms/L1_persistence/sqlite_tx/atom.py:58-97` và bổ sung `temp_store = MEMORY`:
- Write connection: `isolation_level=None`, `PRAGMA journal_mode = WAL`, `PRAGMA synchronous = NORMAL`, `PRAGMA busy_timeout = 5000`, `PRAGMA foreign_keys = ON`, `PRAGMA temp_store = MEMORY`.
- Read-only connection (`?mode=ro`): `PRAGMA query_only = ON`, `PRAGMA busy_timeout = 5000`, `PRAGMA foreign_keys = ON`.

### 6.2. Schema SQLite Đầy Đủ (`16 -> 19` Bảng + Cột Mở Rộng)

#### A. `3` Bảng Mới trong `L1_persistence/schema_statements`

```sql
-- 17. schema_migrations — Theo dõi phiên bản migration có tên rõ ràng & idempotent
CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

-- 18. diagnostic_events — Toàn bộ cảnh báo protocol-bridge, drift, coercion, gate/route/stream anomalies
CREATE TABLE IF NOT EXISTS diagnostic_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('DEBUG', 'INFO', 'WARNING', 'ERROR')),
    category TEXT NOT NULL,
    event_code TEXT NOT NULL,
    source TEXT NOT NULL,
    request_id TEXT,
    trace_id TEXT,
    attempt_no INTEGER,
    attempt_uid TEXT,
    request_log_id INTEGER REFERENCES request_logs(id) ON DELETE CASCADE,
    request_attempt_id INTEGER REFERENCES request_attempts(id) ON DELETE CASCADE,
    session_id TEXT,
    turn_id TEXT,
    client_id TEXT,
    leg_id TEXT,
    provider_id TEXT,
    field TEXT,
    spec_ref TEXT,
    message_redacted TEXT NOT NULL DEFAULT '',
    wire_shape_json TEXT,
    context_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_diag_ts ON diagnostic_events(ts_utc DESC);
CREATE INDEX IF NOT EXISTS idx_diag_req ON diagnostic_events(request_id, attempt_no, id);
CREATE INDEX IF NOT EXISTS idx_diag_trace ON diagnostic_events(trace_id, id);
CREATE INDEX IF NOT EXISTS idx_diag_sev_code ON diagnostic_events(severity, event_code, ts_utc DESC);
CREATE INDEX IF NOT EXISTS idx_diag_log_fk ON diagnostic_events(request_log_id);
CREATE INDEX IF NOT EXISTS idx_diag_attempt_fk ON diagnostic_events(request_attempt_id); -- Tránh full-scan diagnostic_events khi retention cascade xóa request_attempts

-- 19. system_events — Sự kiện vòng đời ngoài request (startup, shutdown, RC05 audit, migration, retention, tray, pre-bridge auth, control-plane)
CREATE TABLE IF NOT EXISTS system_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('DEBUG', 'INFO', 'WARNING', 'ERROR')),
    category TEXT NOT NULL,
    event_code TEXT NOT NULL,
    component TEXT NOT NULL,
    message_redacted TEXT NOT NULL DEFAULT '',
    details_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_sys_ts ON system_events(ts_utc DESC);
CREATE INDEX IF NOT EXISTS idx_sys_sev_code ON system_events(severity, event_code, ts_utc DESC);
```

> **Quy tắc định dạng `ts_utc`:** Chuẩn ISO-8601 UTC với hậu tố `Z` và độ chính xác mili-giây (`strftime('%Y-%m-%dT%H:%M:%fZ')` trong Python `datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")`), sắp xếp từ điển (`ORDER BY ts_utc DESC`) khớp 100% thứ tự thời gian thực.

#### B. Cột Bổ Sung (Additive Columns) vào `request_logs` & `request_attempts`

Bổ sung vào `DDL_STATEMENTS` (bảng mới tạo) và `_GREENFIELD_COLUMN_MIGRATIONS` (cột thêm cho DB cũ, giữ nguyên mọi cột & `CHECK` constraint hiện tại):

1. **`request_logs` (+6 cột):**
   - `trace_id TEXT NOT NULL DEFAULT ''` — **QUAN TRỌNG về thứ tự migration:** Index `CREATE INDEX IF NOT EXISTS idx_logs_trace ON request_logs(trace_id)` **KHÔNG** đặt trong `DDL_STATEMENTS` (vì `init_database()` chạy `apply_schema()` trước `migrate_schema()` theo `schema_ddl/atom.py:102-103`, sẽ gây `sqlite3.OperationalError: no such column: trace_id` trên DB `16` bảng cũ như `data/nh_router.db`). Thay vào đó, `idx_logs_trace` bắt buộc được thực thi bên trong `migrate_schema()` **strictly AFTER** `ALTER TABLE request_logs ADD COLUMN trace_id TEXT NOT NULL DEFAULT ''`, và vẫn nằm trong `EXPECTED_INDEXES` để kiểm chứng post-init.
   - `session_source TEXT NOT NULL DEFAULT ''`
   - `turn_source TEXT NOT NULL DEFAULT ''`
   - `billing_certainty TEXT NOT NULL DEFAULT 'exact' CHECK (billing_certainty IN ('exact', 'estimated', 'unbilled'))`
   - `warning_count INTEGER NOT NULL DEFAULT 0`
   - `drift_count INTEGER NOT NULL DEFAULT 0`
2. **`request_attempts` (+8 cột):**
   - `attempt_uid TEXT NOT NULL DEFAULT ''`
   - `dst_proto TEXT NOT NULL DEFAULT ''`
   - `error_code TEXT NOT NULL DEFAULT ''`
   - `error_wire_shape_json TEXT NOT NULL DEFAULT ''`
   - `warnings_count INTEGER NOT NULL DEFAULT 0`
   - `cap_reached INTEGER NOT NULL DEFAULT 0`
   - `matched_window_id TEXT NOT NULL DEFAULT ''`
   - `recovered INTEGER NOT NULL DEFAULT 0`

### 6.3. Chứng minh Tương thích Ngược: Migration, `export_logs` (`SELECT r.*`) & `ui/dist/` (`Rule B10`)

1. **Migration an toàn trên DB cũ (`data/nh_router.db` hiện có 16 bảng):**
   - `schema_ddl.apply_schema(conn)` chạy `DDL_STATEMENTS` (`41` câu lệnh = `19` `CREATE TABLE IF NOT EXISTS` + `22` `CREATE INDEX IF NOT EXISTS` không phụ thuộc cột mới) để tạo 3 bảng mới (`schema_migrations`, `diagnostic_events`, `system_events`) và index đi kèm mà không chạm dữ liệu cũ.
   - `schema_ddl.migrate_schema(conn)` kiểm tra `PRAGMA table_info(table)` + `ALTER TABLE ... ADD COLUMN` cho `14` cột mới (cộng `6` cột cũ = **`20`** entries trong `_GREENFIELD_COLUMN_MIGRATIONS`), **sau đó** chạy `CREATE INDEX IF NOT EXISTS idx_logs_trace ON request_logs(trace_id)` (`+1` migrated index), chạy `UPDATE request_logs SET user_prompt = '' WHERE user_prompt != ''` để scrub prompt lịch sử trên DB cũ, và ghi bản ghi vào `schema_migrations` (`version = "0001_logging_v040"`).
   - **Hằng số guard tests chuẩn (nhất quán 100%, không mâu thuẫn):** `tests/atoms/test_L1_schema_ddl.py` và `tests/atoms/test_L1_schema_statements.py` hiện assert `16` bảng / `14` index / `30` DDL / `6` migrations; khi triển khai cập nhật chính xác thành: **`19` `EXPECTED_TABLES`**, **`23` post-init `EXPECTED_INDEXES`** (`14` cũ + `6` trên `diagnostic_events` gồm `idx_diag_attempt_fk` + `2` trên `system_events` + `1` `idx_logs_trace` tạo sau `ALTER TABLE`), **`41` `DDL_STATEMENTS` (`+1` migrated `idx_logs_trace` trong `migrate_schema()`)**, và **`20` `_GREENFIELD_COLUMN_MIGRATIONS`**.
2. **Tương thích `repo_logs_query.export_logs` (`SELECT r.*`):**
   - Trong `.\app\atoms\L1_persistence\repo_logs_query\atom.py:105,211-237`, `query_request_logs` dùng `SELECT r.* FROM request_logs r...`, và `export_logs` dùng lại trực tiếp kết quả `query_request_logs` để xuất `json` / `jsonl` / `csv`.
   - **Chứng minh an toàn:** `6` cột mới trên `request_logs` (`trace_id`, `session_source`, `turn_source`, `billing_certainty`, `warning_count`, `drift_count`) đều là **metadata scalar thuần túy** (không chứa prompt, không chứa payload, không chứa secret, không phải JSON lớn). Do đó:
     - Giữ `SELECT r.*` ở `query_request_logs` và `export_logs` **hoàn toàn an toàn**, giúp CSV/JSONL export tự động có thêm 6 cột metadata hữu ích và mọi cell vẫn đi qua `_csv_cell()` chống formula injection.
     - Toàn bộ JSON lớn hơn (`wire_shape_json`, `context_json`) được **tách sang `diagnostic_events` và `request_attempts.error_wire_shape_json`**, không phình bảng `request_logs` và không làm nặng CSV export.
3. **Tương thích `ui/dist/` (`Rule B10` — 0 sửa đổi trong `ui/`):**
   - `ui/src/screens/screen-logs.ts`, `screen-dashboard.ts`, `main.ts` giữ nguyên 100% hợp đồng:
     - `outcome_category` giữ nguyên `7` giá trị `CHECK`; `path_summary` giữ nguyên phân tách `" -> "`; `cache_pct`, `attempts[]`, `summary` keys, SSE event `"request_logged"` với 8 trường `{id, request_id, session_id, turn_id, client_id, outcome_category, status_code, cost_vnd}` giữ nguyên tuyệt đối.
     - `ui/` không đọc `user_prompt` nên đặt `user_prompt=""` không ảnh hưởng gì tới giao diện Web UI.
     - `test_b10_ui_untouched` tiếp tục PASS `100%`.

### 6.4. Chiến lược Ghi Non-Blocking (`L1_persistence/sqlite_log_writer/`)

Tuân thủ `Rule B6` (`L1/repo_*` là `Tx: participant`, còn atom sở hữu transaction phải có tên không bắt đầu bằng `repo_`):

- **Atom mới:** `app/atoms/L1_persistence/sqlite_log_writer/` (`Layer: L1_persistence`, `Tx: owner`, `<= 250` dòng).
- **Thành phần chính — `AsyncSqliteLogWriter`:**
  - Hàng đợi bounded trong RAM: `asyncio.Queue(maxsize=2048)` (chứa 3 loại item: `"request_bundle"`, `"diagnostic_event"`, `"system_event"`).
  - Worker chạy nền duy nhất (`_worker_task`) gom batch (tối đa `64` items/lô hoặc `flush_interval_ms = 200ms` tùy điều kiện nào tới trước), gọi `await asyncio.to_thread(_flush_batch_sync, db_path, batch)` mở đúng **1** `with transaction(db_path) as conn:` (`BEGIN IMMEDIATE`) cho cả lô, rồi gọi `repo_logs_write.record_request_log(...)` và `repo_logs_diagnostics.insert_diagnostic_events(...)` / `insert_system_events(...)` để lấy `request_log_id` & `request_attempt_id` gán FK cho `diagnostic_events` cùng lô!
  - **Cơ chế Backpressure & Không hỏng Request `200 OK` (`G06`):**
    - `enqueue_request_bundle(...)`, `enqueue_diagnostic_event(...)`, `enqueue_system_event(...)` dùng `queue.put_nowait(...)` (hoặc ưu tiên giữ `request_bundle` bằng cách chỉ rớt `DEBUG`/`INFO` event rời nếu hàng đợi > `85%`, và chỉ tăng `dropped_count` khi đầy cứng `2048`).
    - Nếu SQLite gặp lock tạm thời hoặc lỗi I/O khi flush lô: **không bao giờ** ném lỗi ngược lại vào `http_proxy` để biến phản hồi `200 OK` từ LLM thành `503`! Thay vào đó ghi fallback ra `nh-router.log` (structured JSON) và tăng bộ đếm `dropped_count`. Tương tự, các thao tác ghi DB đồng bộ tại `upstream_stream_outcome/atom.py:72,131,168,209-211` (`persist_credential_success`, `read_live_key_generation`, `persist_script_mutations`) phải được offload qua `asyncio.to_thread(...)` và bọc xử lý lỗi non-fatal trên nhánh `200 OK` sau khi đã nhận phản hồi hợp lệ từ upstream.
    - **Phát SSE `"request_logged"` strictly post-commit:** Callback `on_request_logged` **chỉ được gọi sau khi** `with transaction(db_path):` bên trong `_flush_batch_sync` đã commit thành công (kèm `id = log_pk` thật từ SQLite), tuyệt đối không phát ngay khi `enqueue_request_bundle` (tránh race condition với `ui/src/screens/screen-logs.ts:124-129` gọi `GET /api/logs/requests` ngay khi nhận SSE và đọc thấy `id: null` hoặc thiếu dòng).
  - **Shutdown Drain:** `await flush_and_close(timeout_s: float = 5.0)` gửi sentinel dừng, xả toàn bộ item còn trong `Queue` xuống SQLite trước khi đóng ứng dụng.
  - **Đăng ký Writer theo `app.state` & Event Loop (KHÔNG dùng `ContextVar`):** FastAPI `lifespan` chạy trong `anyio` task `Context` khác biệt hoàn toàn với các HTTP request task của `uvicorn` (nếu lưu writer bằng `ContextVar` trong `lifespan`, giá trị tại `http_proxy`/`ShieldedLogFlusher` sẽ luôn là `None`). Do đó, `AsyncSqliteLogWriter` bắt buộc được gắn vào `app.state.log_writer` **và** đăng ký vào registry theo event loop (`WeakKeyDictionary[asyncio.AbstractEventLoop, AsyncSqliteLogWriter]`, via `register_loop_writer` / `get_active_log_writer()`). `ShieldedLogFlusher` tra `get_active_log_writer()` (từ `asyncio.get_running_loop()` hoặc `app.state`) để enqueue non-blocking; nếu gọi lẻ trong unit test không có writer nền thì fallback `await asyncio.to_thread(flush_proxy_log_sync, ...)` với `_best_effort=True` mặc định sau khi đã gửi response thành công.

### 6.5. Retention, Giới hạn Dung lượng & `wal_checkpoint`

Mở rộng chu kỳ dọn dẹp tại `repo_logs_tags_wallet` + `repo_logs_diagnostics.purge_diagnostic_and_system_logs` và `app/main.py:_retention_loop`:

| Dữ liệu | Ngưỡng thời gian mặc định | Ngưỡng dung lượng tổng DB | Ghi chú xóa & checkpoint |
|---|---|---|---|
| `request_logs` (cascade `request_attempts` & linked `diagnostic_events`) | `NH_ROUTER_LOG_RETENTION_DAYS = 60` ngày | `NH_ROUTER_MAX_DB_MB = 512` MiB (tính `db_file_bytes + wal_file_bytes`) | Xóa theo batch (`batch_size=1000`, `max_batches=10`) cũ nhất trước khi vượt ngưỡng ngày **hoặc** khi tổng dung lượng vượt `NH_ROUTER_MAX_DB_MB`. |
| `diagnostic_events` (unlinked / `DEBUG` / `NH_WIRE_TRACE`) | `7` ngày với `DEBUG` và `NH_WIRE_TRACE` (`INFO`); `60` ngày với `INFO` khác/`NH_WIRE_ANOMALY` (`WARNING`)/`ERROR` | Tham gia ngưỡng `512` MiB (ưu tiên xóa `DEBUG` & `NH_WIRE_TRACE` trước khi xóa `request_logs`) | Khóa ngoại `ON DELETE CASCADE` (có `idx_diag_log_fk` và `idx_diag_attempt_fk`) tự dọn event gắn với `request_logs`/`request_attempts` bị xóa mà không full-scan. |
| `system_events`, `key_reveal_logs`, `wallet_snapshots` | `NH_ROUTER_AUDIT_RETENTION_DAYS = 180` ngày | Giữ tối đa khi DB chạm trần cứng (`NH_ROUTER_MAX_DB_MB`) | Xóa theo batch nhỏ, giữ audit lịch sử dài hơn request log. |
| **WAL Checkpoint** | Mỗi chu kỳ retention (hoặc khi file `-wal > 32 MiB`) | — | Chạy `PRAGMA wal_checkpoint(TRUNCATE)` trên kết nối autocommit / đã commit **hoàn toàn NGOÀI** `with transaction(db_path):` (`conn.in_transaction == False`, sau khi các batch xóa đã commit và nhả `get_db_lock`, thực thi qua `asyncio.to_thread`) để tránh `OperationalError` / kết quả busy `(1, -1, -1)` và không khóa cứng `AsyncSqliteLogWriter`. |

---

## 7. Bề mặt Truy vấn Agent-First (`nhctl ... --json` & Additive HTTP)

Mọi lệnh CLI đều xuất JSON envelope chuẩn của `cli_runtime_core`:
```json
{"ok": true, "command": "<cmd>", "data": {...}, "error": null, "next_suggested_commands": ["..."]}
```
và tuân thủ **7 Semantic Exit Codes** (`0=ok`, `2=validation`, `3=not_found`, `4=conflict`, `5=auth/RBAC`, `6=network_ssrf`, `7=internal`).

### 7.1. Các Lệnh CLI `nhctl` Mới & Mở Rộng (`L4a_cli`)

*(Ghi chú kiến trúc `B1` & Locking: `cli_logs_ask/atom.py` hiện đã dài `214/250` dòng, do đó các subcommand mới đặt vào atom mới `L4a_cli/cli_logs_diagnostics/` `<= 250` dòng và đăng ký dưới nhóm `nhctl logs ...`, còn `cli_logs_ask` chỉ thêm flag lọc vào `_add_filter_flags` trong giới hạn `250` dòng. Tất cả lệnh CLI chỉ đọc — `logs trace|diagnostics|system|requests|turns|show` và `doctor` — khi file DB tồn tại phải dùng helper `open_cli_ro_db()` mở `read_connection` (`?mode=ro`, `PRAGMA query_only = ON`) thay vì gọi `open_cli_db()` -> `init_database()` vốn lấy `BEGIN IMMEDIATE`, tránh tranh chấp write-lock với proxy/retention.)*

1. **Truy vết trọn vẹn 1 request từ đầu đến cuối (1 lệnh duy nhất):**
   ```powershell
   python.exe -m app.cli logs trace req-abc123 --json
   # Hoặc tra theo trace_id, lọc severity, hoặc lấy full wire_shape/context (mặc định --compact preview 512 bytes):
   python.exe -m app.cli logs trace trc-abc123 --severity WARNING --limit 100 --json
   python.exe -m app.cli logs trace req-abc123 --full --json
   ```
   - **Quyền RBAC:** `Permission.LOGS_READ` (`internal_assistant`, `external_agent`, `ui_admin`).
   - **Hành vi gọn ngữ cảnh & Fallback Pre-Bridge:**
     - **Chấp nhận cả `request_id` (`req-...`) lẫn `trace_id` (`trc-...`)**; nếu `request_logs` không có dòng (ví dụ lỗi pre-bridge `400/401/403/413/500/503` trước khi tạo `request_logs`), **fallback truy vấn `diagnostic_events` theo `request_id`/`trace_id`** và trả `"request": null` + `"attempts": []` + `"diagnostics": [...]` (chỉ thoát mã `3` `not_found` khi cả `request_logs` lẫn `diagnostic_events` đều trống).
     - **Mặc định `--compact` (`--full` để tắt):** Để tránh phình ngữ cảnh tới ~600 KB (~150k tokens) trên request fail 24 attempts, mặc định cắt preview `wire_shape` / `error_wire_shape` / `context` tại **`512` bytes** mỗi trường (gắn `"_preview_truncated": true` khi vượt) trừ khi Agent truyền `--full`.
   - **Schema `data` trả về (gọn, đủ ngữ cảnh cho Agent):**
     ```json
     {
       "request": {
         "request_id": "req-abc123",
         "trace_id": "trc-abc123",
         "timestamp": 1763942400.12,
         "session_id": "sess_1",
         "session_source": "header:x-session-id",
         "turn_id": "turn_1",
         "turn_source": "fallback",
         "outcome_category": "recovered",
         "status_code": 200,
         "leg_id": "leg_b",
         "provider_id": "prov_2",
         "model_id": "gpt-5",
         "protocol": "openai_responses",
         "billing_certainty": "exact",
         "warning_count": 2,
         "drift_count": 1,
         "final_error_class": "",
         "final_error_message": "",
         "route_reason": "leg_a failed 429; fallback leg_b"
       },
       "attempts": [
         {
           "attempt_no": 1,
           "attempt_uid": "req-abc123:a1",
           "leg_id": "leg_a",
           "dst_proto": "anthropic",
           "attempt_kind": "upstream_call",
           "status_code": 429,
           "error_class": "429",
           "error_code": "rate_limit_error",
           "script_action": "cooldown_next_leg",
           "cap_reached": false,
           "matched_window_id": "win_peak",
           "recovered": false,
           "warnings_count": 1,
           "error_wire_shape": {"http_status": 429, "dst_proto": "anthropic", "error_type": "rate_limit_error"}
         }
       ],
       "diagnostics": [
         {
           "id": 42,
           "ts_utc": "2026-11-24T00:00:00.120Z",
           "severity": "WARNING",
           "category": "response_drift",
           "event_code": "response_unknown_block_type",
           "source": "protocol_bridge.anthropic_messages",
           "attempt_no": 1,
           "leg_id": "leg_a",
           "field": "content[0].type",
           "spec_ref": "ANTHROPIC-2026#blocks",
           "message_redacted": "Unknown content block type",
           "wire_shape": {"type": "str(len=11)"}
         }
       ],
       "summary": {"attempts_total": 2, "diagnostics_total": 2, "by_severity": {"WARNING": 1, "DEBUG": 1}}
     }
     ```

2. **Truy vấn chéo các sự kiện chẩn đoán / drift / warning / error:**
   ```powershell
   python.exe -m app.cli logs diagnostics --severity WARNING --since 1h --limit 50 --json
   python.exe -m app.cli logs diagnostics --event-code response_missing_container --leg-id leg_a --json
   python.exe -m app.cli logs diagnostics --trace-id trc-abc123 --json
   ```
   - **Flags:** `--severity` (`DEBUG|INFO|WARNING|ERROR`), `--min-severity`, `--category`, `--event-code`, `--source`, `--request-id`, `--trace-id`, `--leg-id`, `--since` (`30m`, `1h`, `24h`, `7d`, hoặc ISO-8601 UTC), `--until`, `--limit` (`1..200`, mặc định `50`), `--page`.

3. **Truy vấn sự kiện hệ thống (startup, shutdown, RC05 audit, tray crash, dropped logs, pre-bridge auth):**
   ```powershell
   python.exe -m app.cli logs system --severity WARNING --since 24h --limit 50 --json
   python.exe -m app.cli logs system --category capability_audit --json
   ```
   - **Flags:** `--severity`, `--min-severity`, `--category`, `--event-code`, `--component`, `--since`, `--until`, `--limit`, `--page`.

4. **Mở rộng bộ lọc trên `nhctl logs requests --json` (và tương thích `logs turns` / `logs export`):**
   - Thêm flags: `--error-class`, `--warning-code`, `--trace-id`, `--since` (giữ nguyên toàn bộ flags cũ `--q`, `--outcome`, `--leg-id`, `--cache-status`, `--request-type`, `--client`, `--tag`). Vì `cli_logs_ask` dùng chung `_add_filter_flags` & `_filters(ns)` cho `requests`, `turns` và `export`, bắt buộc cập nhật đồng bộ chữ ký bộ lọc của `query_turn_logs()` (cùng `query_request_logs` / `export_logs`) trong `repo_logs_query` để `nhctl logs turns` không bị `TypeError`.

5. **Mở rộng `nhctl doctor --json`:**
   - Bổ sung vào `data.database` và `data.logging`: `db_size_bytes`, `wal_size_bytes`, `schema_migrations_latest`, `errors_24h`, `warnings_24h`, `drift_24h`, `system_errors_24h`, `log_files` (`nh-router.log`, `nh-router-tray.log` tồn tại/dung lượng).

### 7.2. Quy trình Tự Chẩn Đoán 1–2 Lệnh cho AI Agent

```powershell
# Bước 1: Kiểm tra tổng quan sức khỏe hệ thống & sự cố 24h gần nhất (1 lệnh)
python.exe -m app.cli doctor --json

# Bước 2A: Nếu thấy drift/warning/error tăng -> liệt kê top sự kiện gần nhất
python.exe -m app.cli logs diagnostics --min-severity WARNING --since 1h --limit 20 --json

# Bước 2B: Lấy request_id từ Bước 2A (hoặc header x-request-id) -> soi toàn bộ chuỗi attempt + wire_shape
python.exe -m app.cli logs trace <request_id> --json

# Bước 2C: Nếu nghi lỗi daemon / startup / RC05 / pre-bridge auth / drop queue
python.exe -m app.cli logs system --min-severity WARNING --since 24h --limit 30 --json
```

### 7.3. Additive Read-Only HTTP Endpoints (`L4b_http`, Không Đụng `ui/`)

Bổ sung các route chỉ đọc (dưới `Permission.LOGS_READ`, tuân thủ trần `<= 120` dòng/atom của `L4b_http` và không import `sqlite3` trực tiếp theo `Rule B4`):
- `GET /api/logs/requests/{request_id}/diagnostics` → trả `{request_id, trace_id, diagnostics: [...], summary: {...}}` (hỗ trợ `min_severity`, `limit`; fallback đọc `diagnostic_events` theo `request_id`/`trace_id` nếu `request_logs` chưa có dòng pre-bridge; chỉ trả `404` nếu cả `request_logs` lẫn `diagnostic_events` đều không có).
- `GET /api/logs/diagnostics` → query params `page`, `page_size`, `offset`, `limit`, `q`, `severity`, `min_severity`, `category`, `event_code`, `source`, `request_id`, `trace_id`, `leg_id`, `provider_id`, `client_id`, `session_id`, `turn_id`, `since`/`since_ts`, `until`/`until_ts`.
- `GET /api/logs/system` → query params `page`, `page_size`, `offset`, `limit`, `q`, `severity`, `min_severity`, `category`, `event_code`, `component`, `since`/`since_ts`, `until`/`until_ts`.

### 7.4. Mở rộng Hệ thống Lọc Logs `v0.5.0` (`APPROVED / IMPLEMENTED`, `2026-11-27`)

Nâng cấp toàn diện bộ lọc xuyên suốt `L0`, `L1`, `L3`, `L4a_cli`, `L4b_http` và Web UI (`ui/dist/` `v0.5.0`) mà **không sửa cấu trúc bảng (`0 ALTER TABLE`)**, bổ sung `4` Micro-Atoms mới (`119/119` `APPROVED`) và `5` selective/partial indexes trong `LOGGING_POST_MIGRATION_INDEXES`:

1. **Chuẩn hóa Time Bound (`L0/log_correlation.parse_time_bound` & `parse_utc_timestamp`):**
   - Hỗ trợ đồng nhất epoch `float`, ISO-8601 UTC và relative duration `^\d+(s|m|h|d|w)$` (không phân biệt hoa/thường: `15m`, `1h`, `6h`, `24h`, `7d`, `30d`, `60d`).
   - Mọi HTTP endpoint chấp nhận `since` / `until` (giữ `since_ts` / `until_ts` làm alias tương thích ngược; `since`/`until` ưu tiên khi truyền cả hai); mọi lệnh CLI `nhctl logs *` hỗ trợ `--since` / `--until`.
2. **Hợp đồng Bộ lọc Thống nhất (`L1/logs_filter_spec` + `L4b/http_logs_filter_params` + `L4a/cli_logs_filters`):**
   - **Tìm kiếm `q` (`16` cột, đã bỏ cột chết `user_prompt`):** `request_id`, `trace_id`, `session_id`, `turn_id`, `client_id`, `client_label`, `leg_id`, `provider_id`, `model_id`, `template_name`, `path_summary`, `provider_request_id`, `client_request_id`, `route_reason`, `final_error_class`, `final_error_message`.
   - **Multi-select CSV (100% tương thích ngược đơn trị):** `outcome`, `leg_id`, `client_id`, `tag`, `error_class`, `request_type`, `warning_code`, `trace_id`, `provider_id`, `model_id`, `template_id`, `session_id`, `turn_id`, `key_fingerprint`, `src_proto`, `dst_proto` (alias `protocol`), `config_version`, `status_code` (hỗ trợ mã số và dải `2xx`/`4xx`/`5xx`).
   - **Loại trừ (Exclusion CSV):** `exclude_outcome`, `exclude_client_id`, `exclude_leg_id`, `exclude_error_class`, `exclude_status_code`, `exclude_tag`.
   - **7 Cờ Triage Đặc thù (`bool | None`):** `has_failover`, `has_drift`, `has_warnings`, `has_turn_limit`, `has_rc11_recovery`, `protocol_bridged`, `exclude_disconnected`.
   - **Lọc Attempt (`EXISTS` trên `request_attempts`):** `attempt_kind` (`gate_blocked|upstream_call`), `gate_reason`, `script_action`, `error_code`.
   - **Ngưỡng số, Sắp xếp & Hiệu năng:** `min/max_latency_ms`, `min/max_cost_vnd`, `min/max_tokens`; `sort_by` whitelisted (`timestamp`, `latency_ms`, `cost_vnd`, `total_tokens`, `input_tokens`, `cached_tokens`, `warning_count`, `drift_count`, cộng `request_count`, `cache_pct` ở Turns view) + `sort_dir` (`desc|asc`); `include_summary=false` bỏ qua truy vấn `p95` khi lật trang; `turn_scope=turns|requests` + `HAVING` (`min_turn_requests`, `min_turn_cost_vnd`).
3. **Facets, Streaming Export & Turn-Requests (`L1/repo_logs_export_facets`):**
   - `GET /api/logs/facets` & `nhctl logs facets --json`: trả `total`, `outcomes` (tính bỏ qua chính filter `outcome`), `clients`, `providers`, `models`, `legs`, `templates`, `error_classes`, `status_codes`, `src_protos`, `dst_protos`, `warning_codes`, `tags`, `config_versions`, và `counters` (`has_failover`, `has_drift`, `has_warnings`, `has_turn_limit`, `has_rc11_recovery`, `protocol_bridged`, `disconnected`).
   - `GET /api/logs/export` & `nhctl logs export`: chuyển sang keyset streaming `O(N)` (`StreamingResponse` trên HTTP), hỗ trợ cả `4` view (`requests|turns|diagnostics|system`) và `3` định dạng (`jsonl|csv|json`).
   - `GET /api/logs/turns/{session_id}/{turn_id}/requests` & `nhctl logs turn-requests <session_id> <turn_id> --json`: hỗ trợ lọc nội bộ (`q`, `outcome`, `error_class`, `leg_id`, `offset`, `limit`).
   - `nhctl logs diagnostics` chuẩn hóa `--event-code` (giữ `--code` làm alias); `nhctl logs trace` hỗ trợ `--limit`, `--compact`, `--full`.
4. **SSE `request_logged` Metadata (Zero-Content) & `5` Chỉ mục Chọn lọc (`schema_logging_ddl`):**
   - Payload SSE `request_logged` (tại `L3/stream_log_flusher` & `L1/sqlite_log_writer`) bổ sung đủ `20` trường siêu dữ liệu (`id`, `request_id`, `trace_id`, `session_id`, `turn_id`, `client_id`, `provider_id`, `leg_id`, `model_id`, `request_type`, `src_proto`, `protocol`, `outcome_category`, `status_code`, `final_error_class`, `cost_vnd`, `latency_ms`, `warning_count`, `drift_count`, `config_version`) để FE khớp bộ lọc tại chỗ.
   - `5` post-migration indexes (tổng `30` indexes): `idx_logs_drift_ts`, `idx_logs_warn_ts` (partial `> 0`), `idx_attempts_leg_log`, `idx_diag_code_ts`, `idx_tags_type_tag`.

### 7.5. Mở rộng Tiến Độ Giới Hạn 3 Cấp (`limit_usage`) & Bảng Theo Dõi Phiên (`v0.5.1`, `APPROVED / IMPLEMENTED`, `2026-11-27`)

Bổ sung `5` Micro-Atoms mới (`124/124` `APPROVED`, `0` thay đổi DDL/Schema — tận dụng `idx_logs_turn`):
- **Làm giàu `limit_usage` (`L1/repo_logs_limit_index` #120 + `L1/repo_logs_limit_usage` #121):** Gắn mảng `limit_usage` (`level`, `scope`, `target_id`, `target_label`, `used`, `allow`, `max`, `exceeded`) lên toàn bộ bản ghi Request, Turn và Session (bao gồm `GET /api/logs/requests`, `/api/logs/requests/{id}`, `/api/logs/turns`, `/api/logs/turns/{sid}/{tid}/requests`, `/api/logs/sessions`, `/api/logs/sessions/{sid}/turns`, `/api/dashboard/metrics` `live_activity.requests|turns|sessions`, xuất luồng, và CLI `nhctl logs ... --json`). Giữ nguyên `20` khóa Zero-Content trên SSE `request_logged`.
- **Theo dõi theo Phiên (`L1/repo_logs_sessions` #122 + `L4a/cli_logs_sessions` #123 + `L4b/http_logs_sessions` #124):**
  - `GET /api/logs/sessions` & `nhctl logs sessions --json`: Tổng hợp theo `r.session_id` (lọc `r.session_id != ''`), hỗ trợ đủ bộ lọc hợp nhất, `session_scope=requests|sessions`, `min_session_requests`, `min_session_cost_vnd`, `sort_by` (gồm `turn_count`, `request_count`, `cache_pct`, `timestamp`, ...), và `summary` (`total_sessions`, `total_turns`, `total_requests`, `total_cost_vnd`, `avg_cache_pct`, `avg_cost_per_session_vnd`).
  - `GET /api/logs/sessions/{session_id}/turns` & `nhctl logs session-turns <session_id> --json`: Drill-down trả `{items: TurnLogItem[], session_totals: {...}}` cho giao diện mở rộng lồng cấp `Session → Turns → Requests`.
  - `GET /api/logs/export?view=sessions` & `nhctl logs export --view sessions`: Hỗ trợ xuất luồng `jsonl`/`csv`/`json` cho bảng phiên; `GET /api/dashboard/metrics` bổ sung `live_activity.sessions` (top `5`) và `session_id`/`turn_id`/`provider_id`/`leg_id` trên `live_activity.requests`.

---

## 8. Điều kiện Dừng / Dấu hiệu Hỏng & Mục "Chưa làm / Chưa verify"

### 8.1. Điều kiện Dừng & Dấu hiệu Hỏng (Dành cho Agent Triển Khai / Vận Hành)

Ngừng triển khai hoặc kích hoạt rollback ngay nếu xuất hiện một trong các dấu hiệu sau:
1. **Rò rỉ Canary / Zero-Content bị phá:** Bất kỳ test canary nào tìm thấy chuỗi prompt, thinking, tool arguments, `thoughtSignature`, API key, hoặc token ngắn `< 16` ký tự trong SQLite / `nh-router.log` / `nh-router-tray.log` / CSV export; hoặc `request_logs.user_prompt != ""` trên request `200 OK`.
2. **Vi phạm `Rule B10` (`ui/`):** `git status --short ui/` khác rỗng → phải khôi phục `ui/` ngay lập tức.
3. **Vi phạm Guard Kiến trúc `B1–B9`:**
   - `atom.py > 250` dòng (`L0–L3`, `L4a_cli`) hoặc `> 120` dòng (`L4b_http`).
   - `L1_persistence/repo_*` không khai báo `Tx: participant` hoặc tự gọi `.commit()`/`.rollback()`.
   - `L4b_http` import `sqlite3`, hoặc `app/cli/*` import trực tiếp ngoài `L4a_cli`/`app.config`/`app.cli`.
   - `SKILL.md` bị thêm bảng có cột 1 là `` `identifier` `` làm lệch `22` tools trong `test_b7_skill_tool_cli_parity`.
4. **Hỏng tương thích UI / Schema:** Thay đổi làm mất trường trong `/api/logs/*`, `/api/dashboard/metrics`, `/api/events` (`request_logged`), hoặc đổi `" -> "` trong `path_summary`.
5. **Contention / Rớt log bất thường:** `AsyncSqliteLogWriter.dropped_count > 0` dưới tải bình thường, hoặc request `200 OK` bị biến thành `503` do lỗi ghi log SQLite, hoặc `flush_and_close()` treo vượt `timeout_s=5.0`.
6. **Cảnh báo `test_b5_no_forbidden_filenames` trên workspace hiện tại:** Khi chạy `pytest tests/atoms/test_arch_guard.py`, nếu thấy `FAIL` tại `test_b5_no_forbidden_filenames` do `.\data\nh_router.db` tồn tại sẵn trên đĩa từ phiên chạy Tray cục bộ (`208,896` bytes, ghi nhận ngày `2026-11-24`), đó là artifact runtime cục bộ — cần di dời/sao lưu tạm trước khi chạy guard test sạch (không xóa mất DB của người dùng khi chưa hỏi).

### 8.2. Tình Trạng Triển Khai & Phạm Vi Đã / Chưa Verify (`2026-11-24`)

- **Đã triển khai hoàn tất (`P0–P5` trong `.`):**
  - `L0–L4b` mở rộng từ `91 → 99` Micro-Atoms `APPROVED` (bổ sung `L0/log_correlation`, `L1/schema_logging_ddl`, `L1/repo_logs_diagnostics`, `L1/sqlite_log_writer`, tách `L3/log_event_codec` + `L3/log_event_pipeline` tuân thủ trần `B1 <= 250L`, `L4a/cli_logs_diagnostics`, `L4b/http_logs_diagnostics`), `app/config.py`, `app/cli/tray.py`, và `app/main.py` (`AsyncSqliteLogWriter` + JSONL file handlers + `NH_SYS_STARTUP`/`NH_SYS_SHUTDOWN`/`NH_SYS_CAPABILITY_AUDIT` + selective retention & `TRUNCATE` size-cap checkpoint).
  - Khóa `Zero-Content` (`user_prompt == ""` trên proxy `200/4xx/5xx`, scrub trong migration `0001_logging_v040`), `499 client_disconnected`, `X-Trace-Id` end-to-end, `NH_CTRL_MUTATION` audit trên control-plane + `reveal_key`, và không sửa `ui/` (`Rule B10`) hay `<protocol-bridge>`.
- **Chưa verify ngoài phạm vi tự động / tùy chọn tương lai:**
  - Benchmark tải lớn độc lập `100+ req/s` kéo dài nhiều giờ (đã kiểm chứng đồng thời `12` requests async qua `test_logging_concurrency_e2e.py` với `AsyncSqliteLogWriter` & post-commit SSE ordering).
  - Kiểm chứng crash trực tiếp qua `pythonw.exe` GUI process thực trên Windows Desktop (đã kiểm chứng unit logic `NH_TRAY_CRASH` và `cli_tray_platform` `excepthook` trên CLI/pytest).
  - Migration thử nghiệm trực tiếp lên bản backup DB cục bộ `208,896` bytes trong scratch (đã kiểm chứng migration pre-`v0.4.0` → `19` bảng qua `test_L1_schema_ddl.py` & `test_logging_migration_and_retention.py`).
  - Các cải tiến tùy chọn đối với `<protocol-bridge>` (§4 trong `LOGGING-IMPLEMENTATION-PLAN.md`) chưa triển khai trong đợt này.
