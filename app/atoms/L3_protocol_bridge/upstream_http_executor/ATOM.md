# ATOM: L3_protocol_bridge/upstream_http_executor

Status: IMPLEMENTED
Layer: L3_protocol_bridge
Tx: owner
CLI: none
Tool: none
Test File: tests/atoms/test_L3_upstream_http_executor.py
Verified At: 2026-12-15 23:57 Asia/Saigon
Passed: `32/32` ngoại tuyến, gồm trần 1/2/3 cho RC11 live và script dừng đúng lượt cuối; BUG-01 đạt `5/5` ở [turn_limit_recheck](../../../../tests/integration/test_turn_limit_recheck.py); BUG-10 đạt 3 ca ở [test_continuity_incident](../../../../tests/integration/test_continuity_incident.py#L187) và ca phụ lục 10. `atom.py` giữ `250` dòng (B1). Chờ kiểm lại B10 trên cây tích hợp sạch. Chưa rollout.

## 1. Trách Nhiệm Nguyên Tử
0.8.12: dùng kế hoạch replay theo request, tách sidecar và giữ Retry-After khi hết ứng viên. Không dispatch sau khi hết hạn hay khi probe đã có chủ.
Session Continuity: kiểm tra deadline, cancellation và `max_dispatches` tường minh trước prepare, send, prime và backoff. Không áp trần ngầm theo số dispatch; loop chỉ loại failure domain trong request hiện tại. Giữ thứ tự và mọi gate khi chuyển provider.
Thực thi HTTP upstream cho `L3_protocol_bridge` theo vòng lặp `(leg x credential)` (`RC04`) cùng `L2/error_script_engine`, bảo vệ SSRF & DNS-TOCTOU IP pinning (`L0/ssrf_net_guard`, `follow_redirects=False`), phục hồi đơn-lần HTTP 400 (`RC11`) cho live/JSON thông thường trước byte đầu (`await resp.aread()` + đóng stream cũ trước khi retry), tắt `RC11` khi `opts.stream_recovery_budget` tồn tại để giữ nguyên payload/cache identity, điều phối semaphore đồng thời cho SSE stream (`stream_max_concurrency` / `stream_slot_wait_sec` -> `503 StreamConcurrencyError`) với `OpenUpstreamStream.aclose()` giải phóng idempotent, đồng bộ SQLite credential/provider quota (`Tx: owner`) + `refresh_snapshot_from_db`, và passthrough JSON cho `/v1/images/generations`, `/v1/videos/generations`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `StreamConcurrencyError(RuntimeError)` (`http_status = 503`, `code = "stream_concurrency_exceeded"`)
  - `PinnedOutboundTarget(target, canonical_url, pinned_url, host_header, sni_hostname)`
  - `ExecutionOptions(db_path, aead_key, inbound_headers, passthrough_mock_headers, include_stream_usage, ssrf_resolve_dns, pin_dns_ip, stream_slot_limit, stream_slot_wait_sec, now_ts, refresh_snapshot)`
  - `AttemptTrace(...)` (bảo toàn casing `headers`, deep-copy `payload_wire`, `recovered`, `action_suffix`, `to_attempt_dict()`)
  - `OpenUpstreamStream(...)` với `async def aclose()` idempotent
  - `StreamConsumerResult(ok, status_code, body, chunks, usage, error_message, warnings, live_iter)`
  - `UpstreamExecutionOutcome(...)` (`known_secrets` có `repr=False` trên cả `OpenUpstreamStream` và `UpstreamExecutionOutcome`)
  - `get_active_stream_count() -> int`
  - `reset_stream_semaphores() -> None`
  - `async def acquire_stream_slot(limit: int | None = None, wait_sec: float | None = None) -> Callable[[], None]`
  - `prepare_pinned_target(url: str, *, resolve_dns: bool = True, allow_loopback: bool | None = None, allowed_hosts: Iterable[str] | None = None) -> PinnedOutboundTarget`
  - `build_pinned_request_args(pinned: PinnedOutboundTarget, headers: Mapping[str, str], *, http_client: httpx.AsyncClient | None = None, pin_dns_ip: bool | None = None) -> tuple[str, dict[str, str], dict[str, Any] | None]`
  - `async def execute_upstream_request(inbound: InboundContext, selection: RouteSelection, *, http_client: httpx.AsyncClient | None = None, sidecar: SidecarStore | None = None, options: ExecutionOptions | None = None, stream_consumer: Callable[[OpenUpstreamStream], Awaitable[StreamConsumerResult]] | None = None, non_stream_translator: Callable[[dict[str, Any], ResolvedLegBridge, RequestTranslation], StreamConsumerResult] | None = None) -> UpstreamExecutionOutcome`
  - `async def execute_media_passthrough(endpoint_path: str, payload: Mapping[str, Any], selection: RouteSelection, *, http_client: httpx.AsyncClient | None = None, options: ExecutionOptions | None = None) -> UpstreamExecutionOutcome`

## 3. Bất Biến & Các Trường Hợp Lỗi
- BUG-10 · Khi `BudgetLimit` handler ghi trace `504` timeout rồi phía sau chỉ còn `gate_blocked`, executor giữ trace timeout theo đối tượng (`limited_trace`) và chỉ trả `504 final_error` khi `last_dispatched_attempt(attempts) is limited_trace`; lần gửi mới sau đó thay thế kết quả cũ, còn chưa từng gửi vẫn đi `503 gate_blocked_all`. Không so chuỗi `error_message` của phần tử cuối.
- BUG-07 · Ngay trước khi gọi `handle_attempt_failure`, executor tính `failure_ts` tại thời điểm nhận lỗi (hoặc `opts.now_ts` khi cố định) để cooldown/`Retry-After` tính từ lúc lỗi tới, không cộng từ đầu request; upstream chậm không còn ghi hạn cooldown ở quá khứ. `ts` đầu request giữ cho trace, gate và các đường 2xx.
- BUG-01 · Sau backoff, mỗi lần gửi lại phải kiểm tra usage mới của provider, leg và key đích theo `turn` hoặc `session`. Giữ snapshot đầu vào, cursor và issuer. Khi hết lượt, ghi `gate_blocked`, xử lý `turn_limit` của leg và không trừ lượt gửi. Không tự chọn lại key đầu tiên.
- `0.8.13` truyền số đo gốc của request tới `send_upstream_attempt` qua mọi lần thử, kể cả sau khi dựng lại lịch sử.
- P08 truyền quyết định Error Script vào ngân sách để phân biệt lệnh dừng với trần tổng. Không đổi hành động, status hay số lần gửi.
- P05: dùng số lần gửi thật để áp dụng `max_dispatches` nếu operator đặt tường minh. Mặc định không giới hạn theo số gửi. Giữ bộ đếm riêng cho retry cùng cặp, giữ lượt cho backup hợp lệ và không mở thêm vòng retry sau RC11. Gate và lỗi trước khi gửi không trừ lượt.
- Buffered recovery dùng `prepare_bounded_wire` + `bounded_send`: deadline/byte/dispatch budget dùng chung cho mọi retry/fallback; `recovery_fn` trả `None` để tắt RC11. `handle_attempt_failure` áp policy thay error script: transient đủ điều kiện có một same-pair retry trước gated fallback; denial dừng. Live đã commit không retry mạng. Xem [STREAM-RECOVERY](../../../../docs/backend/STREAM-RECOVERY.md).
- Mọi URL outbound (bao gồm retry `RC11` và `execute_media_passthrough`) đi qua `inspect_outbound_url(..., resolve_dns=opts.ssrf_resolve_dns)` trong threadpool (`anyio.to_thread.run_sync`) và `follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS` (`False`). Vi phạm SSRF thật (`SsrfBlockedError` ngoài `dns_resolution_failed`) chuyển thẳng `next_leg` (không retry trên cùng leg); riêng `dns_resolution_failed` được phân loại lỗi mạng `5xx` để giữ Cache-Safe `retry(1)` và không tăng failure streak.
- Khi `http_client._transport` là `httpx.AsyncHTTPTransport` (không có `_mounts`) hoặc `pin_dns_ip=True`, URL được ghim về IP đã kiểm tra (`pinned_url`) kèm `Host: host_header` và `extensions={"sni_hostname": ...}` để triệt tiêu DNS rebinding TOCTOU.
- `OutboundClientError` dừng ngay (`400`, `outcome_category="client_4xx"`, không failover); `OutboundLegPolicyError` chuyển sang leg tiếp theo (theo dõi `any_leg_dispatched` + `last_resp_err_body` để lỗi `502`/upstream từ leg đã gọi thật không bị che bởi `CapabilityViolationError` từ leg bị skip trước đó; chỉ khi mọi leg đều từ chối bởi policy mới trả `last_cap_err.http_status` + `to_error_dict()`); `OutboundCredentialError` kích hoạt `ErrorScriptCursor`.
- Truyền `warnings=rec_warnings` vào `build_recovery_request(..., err_raw)` (giữ nguyên raw `str`/`bytes` khi HTTP 400 non-JSON / JSON array), đồng bộ lại `ctx.attempt_no` qua `sync_attempt_log_context(len(attempts) + 1)` sau khi `send_upstream_attempt` (kể cả RC11 retry) trả về, re-slice `att_w` sau `handle_stream_success` để giữ `cres.warnings` trên nhánh lỗi, cộng thời gian `stream_consumer` vào `ms`, và truyền `stream_wire_trace` vào `UpstreamExecutionOutcome`.
- Khi `non_stream_translator` ném `InvalidProtocolPayloadError` trên HTTP 200 thiếu container, không gọi `_persist_2xx` mà phân loại `502`/`5xx` để failover và giữ `wire_shape` nếu mọi leg thất bại.
- `ErrorScriptCursor` luôn được seed `tried_key_ids=(c0_id,)`, kiểm tra `key_generation` từ DB (nếu có `db_path`) để bỏ qua mutation cũ (`skipped_stale_generation`), ghi mutation/quota trong `sqlite_tx.transaction(db_path)` rồi gọi ngay `refresh_snapshot_from_db(db_path)`.
- Khi 2xx và có `db_path`, cập nhật `last_used_at` + `inc_requests=1` trong `sqlite_tx.transaction(db_path)`; mọi lỗi quanh `_persist_2xx` hoặc `resp.aread()` đều đóng stream (`aclose()`) an toàn.
- Không bao giờ làm rò rỉ slot semaphore khi timeout/lỗi/hủy; giữ nguyên casing `AttemptTrace.headers` cho `RouterConformanceHarness`.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -v tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_arch_guard.py`
- Passed: `28/28` (`test_L3_upstream_http_executor.py`) PASS (`2026-11-29`), `atom.py` `250` dòng (`<= 250`) sau bản vá BUG-01 `2026-12-15`.
- Đã verify: Live TCP `AsyncHTTPTransport` với `mock_lab` External (`39/39`) và `RouterConformanceHarness` (`7/7 + RC11`).


## Buffered recovery verification (0.7.7)
Passed: `28/28`. Atom tests passed in the final 106-test owned regression run (2026-12-06); Final architecture guard: 9 passed, 1 deselected (B10 excluded for parent-authorized version/UI build), 30.48s at 2026-12-06 19:23 Asia/Saigon. Initial new-atom imports were RED before implementation. Synthetic streams, MockTransport and isolated SQLite only; no paid/live requests or process changes.
