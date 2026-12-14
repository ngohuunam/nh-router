# ATOM: L3_protocol_bridge/stream_and_response_bridge

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none
Tool: none
Test File: tests/atoms/test_L3_stream_and_response_bridge.py
Verified At: 2026-12-14 Asia/Saigon
Passed: `24/24` (P08, ngoại tuyến)

## 1. Trách Nhiệm Nguyên Tử
Từ 0.8.1, nếu thiếu ngân sách từ caller, dùng override Client trong snapshot đầu vào khi tạo ngân sách.
Nhận RequestBudget từ ingress hoặc tạo tại bridge. Truyền qua ExecutionOptions và generator, ghi 499 đúng một lần nếu hủy trước prime. Kết quả sau prime do live generator quản lý.
Cầu nối phản hồi non-stream & SSE streaming (`RC07` unalias, `RC08` stream-to-non-stream, `RC09` Tap Mode + chặn failover sau byte đầu tiên + chặn frame giả `[DONE]`/`message_stop` khi stream đứt, `RC12` inclusive token billing), đồng thời cung cấp `ShieldedLogFlusher` (`asyncio.shield`, `Tx: owner`) ghi `request_logs`/`request_attempts`/`sessions` đúng 1 lần trước khi phát hook SSE `"request_logged"`, và facade thống nhất `bridge_proxy_request(...)` cho `L4b_http/http_proxy` (giữ `http_proxy <= 120` dòng).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `StreamBridgeError(RuntimeError)` & `StreamPreByteFailure(StreamBridgeError)`
  - `@dataclass(frozen=True, slots=True) class BridgedResponse(ok, status_code, is_stream, headers, body, stream_iter, chunks, usage, outcome_category, attempts, warnings, request_id, session_id, turn_id)`
  - `@dataclass(slots=True) class ShieldedLogFlusher(...)` với `async def flush_once(self) -> int | None`
  - `format_sse_error_event(src_proto: str, message: str, *, code: str = "stream_error") -> bytes`
  - `build_request_logged_sse_event(log_data: Mapping[str, Any], *, log_pk: int | None = None) -> dict[str, Any]`
  - `flush_proxy_log_sync(db_path: DbPath, log_data: Mapping[str, Any], attempts: Sequence[Mapping[str, Any]], *, known_secrets: Iterable[str] = ()) -> int`
  - `translate_non_stream_response(raw_body, *, up_proto, src_proto, target_model, issuer_id, session_id, sidecar, unalias_tools, dst_caps, client_caps) -> tuple[dict[str, Any], CanonicalUsage, list[DiagnosticWarning]]`
- `async def consume_upstream_stream(open_stream: OpenUpstreamStream, *, src_proto: Any, session_id: str, sidecar: Any, client_caps: Any, bridge_to_json: bool, recovery: StreamBuffer | None = None, continuity: RequestBudget | None = None) -> StreamConsumerResult` (re-export từ `stream_sse_consumer`, implementation tại `stream_buffered_recovery`).
  - `async def iter_live_sse_stream(open_stream, *, inbound, selection, client_caps, sidecar, db_path=None, on_request_logged=None, start_mono=0.0, config_version=1, client=None, prior_session_turns=0, continuity=None, metadata_only=False) -> AsyncIterator[bytes]`
  - `async def bridge_proxy_request(*, endpoint_path, headers, payload, client, snapshot, request_id, db_path=None, snapshot_store=None, http_client=None, sidecar=None, on_request_logged=None, buffer_stream=False, options=None, continuity=None) -> BridgedResponse`

## 3. Bất Biến & Các Trường Hợp Lỗi
- 0.8.12: stage phản hồi JSON trước khi commit và giữ dấu vết issuer trong sidecar cho Responses. Generator trống không báo thành công.
- P08 dùng `metadata_only` cho log lỗi và thành công của hồ sơ stream mới, gồm cả các lần thử đã hủy bỏ. Khi HTTP hủy bridge vì `router_deadline`, ghi 504. Client ngắt kết nối vẫn ghi 499.
- P07 chốt `stream` một lần từ ngân sách ingress và candidate đầu đủ điều kiện. Hồ sơ mới đang bật dùng Error Script P06 cả live và buffered. Khi chuyển tuyến vẫn giữ chế độ cũ của request. JSON giữ nguyên. Policy quản trị khớp giữ đường tương thích với giới hạn riêng.
- `cache_hit_guard` lấy usage cuối JSON hoặc buffered một lần trước khi ghi log. Live do generator quản lý. Tách trạng thái theo DB của request.
- Luôn kiểm `tr.is_complete and tr.terminal_error is None` sau `tail = tr.finalize()`; khi stream bị cắt ngang (`not tr.is_complete and tr.terminal_error is None`), TUYỆT ĐỐI không yield `tail` (tránh phát frame `[DONE]`/`message_stop`/`response.completed` giả của `BaseStreamTranslator.finalize()`).
- `resolve_stream_recovery` xét candidate stream đầu qua gate, có provider và credential dùng được. Thứ tự ưu tiên là tuple nội bộ tường minh (rỗng tắt), policy môi trường khớp, hồ sơ `stream` rồi mới đến cờ provider cũ. Dùng cùng bộ đệm qua mọi attempt. Buffered giữ nội dung tới completion/EOF/close hợp lệ và tắt RC11. Xem [STREAM-RECOVERY](../../../../docs/backend/STREAM-RECOVERY.md).
- Live không chọn policy: khi `bytes_yielded == 0`, `iter_live_sse_stream` ném `StreamPreByteFailure`; `_prime_live` / `_PrimedStreamIter` cho phép xử lý lỗi trong vòng error-script trước byte đầu. Khi `bytes_yielded > 0`, cấm retry mạng/failover; live dùng `stream_terminal_error.format_terminal_sse_error(src_proto, terminal_error=None, *, message='', error_class='stream_error', known_secrets=())` để phát đúng một terminal lỗi chuẩn hóa, giữ cause/upstream_code đã redact, không completion giả. `format_sse_error_event` vẫn là export tương thích, không phải formatter của terminal live hiện hành. Lỗi sau commit ghi `cost_vnd=0.0`, `total_tokens=0`, `outcome_category="final_error"`.
- HTTP 200 thiếu container JSON (`InvalidProtocolPayloadError`) chạy qua `non_stream_translator` bên trong `(leg x cred)` loop trước `_persist_2xx`, failover sang leg kế nếu còn và bảo toàn `wire_shape` + trả `502` (`outcome_category="final_error"`) nếu mọi leg đều lỗi.
- `bridge_proxy_request` gộp `db_path` và `headers -> inbound_headers` vào `ExecutionOptions` kể cả khi `options` được truyền vào, truyền `requested_model` (`inbound.model` hoặc `payload["model"]`) vào `select_candidate_legs(...)` để ưu tiên leg khớp model trước khi failover, lọc trùng `Content-Type` / `Cache-Control` không phân biệt hoa thường, chỉ gắn nhãn `(gate)` cho `attempt_kind == "gate_blocked"`, khử trùng lặp `buffered_stream.warnings`, drain `sidecar.drain_warnings()` + phát `emit_attempt_bridge_warnings` theo từng attempt across non-stream / buffered-stream / error outcomes, và truyền tiếp `error_wire_shape`, `error_class`, `terminal_error`, `wire_trace` từ `StreamPreByteFailure` trong `_prime_live` vào `stream_wire_trace` của `record_wire_trace_event`.
- `ShieldedLogFlusher.flush_once()` khóa `flushed = True`, ghi SQLite trong `sqlite_tx.transaction(db_path)` đồng bộ trước mọi `await`, rồi mới gọi `on_request_logged` dưới `asyncio.shield`, nuốt lỗi callback để không làm hỏng tính bền vững DB. Live giữ cleanup/log dưới shield; buffered consumer đóng attempt trước apply staged sidecar, dùng deadline recovery và cleanup lỗi/cancel tối đa 1 giây. `bridge_proxy_request` ghi log kết quả buffered sau consumer; consumer không tự gọi `ShieldedLogFlusher.flush_once()`.
- `path_summary` dùng `L2/routing_selector.format_path_summary` (ASCII `" -> "`), bảo toàn `cached_tokens == 0` qua `L2/billing_and_cost` (`RC12`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_stream_and_response_bridge.py tests/atoms/test_arch_guard.py`
- Passed: `22/22` (`test_L3_stream_and_response_bridge.py`) PASS (`2026-11-25`), `atom.py` `249` dòng (`<= 250`).
- Đã verify: Live HTTP SSE với `L4b_http/http_proxy` + `mock_lab` External (`39/39`) + `tests/integration/test_app_main.py`.


## Buffered recovery verification (0.7.7)
Passed: `22/22`. Atom tests passed in the final 106-test owned regression run (2026-12-06); Final architecture guard: 9 passed, 1 deselected (B10 excluded for parent-authorized version/UI build), 30.48s at 2026-12-06 19:23 Asia/Saigon. Initial new-atom imports were RED before implementation. Synthetic streams, MockTransport and isolated SQLite only; no paid/live requests or process changes.

## Provider opt-in (0.7.15, 2026-12-11)
No production change in this atom: `resolve_stream_recovery` (owned by `stream_recovery_budget`) now falls back to strict `provider.extra.buffered_stream_recovery is True` when no policy matches; the §3 contract states the precedence. Re-run `22/22` PASS (2026-12-11). Integration `test_stream_recovery_contract.py` `58/58` includes the same-pair retry case activated by provider only, in both tap and replay.
PREFLIGHT VÀ CANCEL: `continuity` được nhận từ ingress hoặc tạo tại bridge, truyền qua `ExecutionOptions` và generator live/buffered. Lỗi preflight (`StatelessGuardError`, `InvalidProtocolPayloadError`, `SelectorNotFoundError`) và `StreamConcurrencyError` đều `finish()` đúng một lần kèm `outcome` riêng, để log `NH_REQUEST_DEADLINE_EXHAUSTED` phân biệt được nguyên nhân. Hủy trước khi prime ghi 499 dưới shield, đóng log đúng một lần.
