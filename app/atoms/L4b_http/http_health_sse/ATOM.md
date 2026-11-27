# ATOM: L4b_http/http_health_sse

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_health_sse.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Cung cấp FastAPI `router` cho `/health`, `/api/sse/ticket`, `/api/events`, và `/api/internal/reload-snapshot`, đồng thời cung cấp các helper HTTP dùng chung cho tầng `L4b_http`: `SseHub`, truy cập `app.state`, xác thực `require_control_ctx`, chuẩn hóa lỗi `to_http_error`, và wrapper `run_ro` / `run_rw` (ủy quyền transaction cho `L1_persistence/sqlite_tx`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu trong `__init__.py` (`__all__`):
- `ALLOWED_SSE_EVENTS: frozenset[str]` = `{"connected", "snapshot_reloaded", "routing_committed", "request_logged"}`
- `SSE_KEEPALIVE_SEC: float` = `10.0`
- `SseHub(keepalive_sec: float = SSE_KEEPALIVE_SEC, max_queue: int = 256)`
  - `.subscribe() -> asyncio.Queue[tuple[str, dict[str, Any]]]`
  - `.unsubscribe(q) -> None`
  - `.broadcast(event: str, data: Mapping[str, Any] | None = None) -> int`
  - `.close() -> None`
  - `.stream_events(initial_data: Mapping[str, Any] | None = None) -> AsyncIterator[bytes]`
- `get_db_path(request: Request) -> Path | str`
- `diag_db_path(request: Request) -> Path | str | None`
- `audit_mutation(request: Request, ctx: InvocationContext, action: str, target_type: str, target_id: str = "", summary: Any = None) -> None`
- `get_snapshot_store(request: Request) -> SnapshotStore`
- `get_sse_hub(request: Request) -> SseHub`
- `get_sse_tickets(request: Request) -> SseTicketStore`
- `to_http_error(exc: Exception) -> HTTPException`
- `no_store_json(data: Any, status_code: int = 200) -> JSONResponse`
- `require_control_ctx(request: Request, permission: Permission | str | None = None) -> InvocationContext`
- `emit_sse_event(request: Request, event: str, data: Mapping[str, Any] | None = None) -> int`
- `run_ro(request: Request, fn: Callable[[Any], Any]) -> Any`
- `run_rw(request: Request, fn: Callable[[Any], Any], *, refresh: bool = True, sse_event: str | None = None) -> Any`
- `router: APIRouter`:
  - `GET /health` -> `{"status": "ok", "version", "routing_version", "catalog_revision", "active_streams"}`
  - `POST /api/sse/ticket` -> `{"ticket": str}`
  - `GET /api/events?ticket=...` -> `ClosingStreamingResponse(media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})`
  - `POST /api/internal/reload-snapshot` -> `{"ok": True, "version", "routing_version", "catalog_revision"}`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 95` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` / `L4a_cli` / `app.cli` / `app.main` (`Rule B4`).
- Khi `NH_ADMIN_TOKEN` rỗng/chưa đặt, `require_control_ctx` từ chối (`403`) mọi request mang `Authorization`, `x-api-key`, `x-goog-api-key`, `X-Agent-Id`, hoặc `X-Agent-Token` để chặn bypass qua `Origin` loopback.
- `to_http_error` ưu tiên `exc.http_status`; map `CryptoError -> 500` trước `ValueError -> 400`, `PermissionError -> 403`, `LookupError -> 404`, `SqliteTxError -> 503`; giữ nguyên `DraftValidationError.errors` dạng `{"errors": [...], "message": msg}` và khử bí mật qua `redact_secrets`.
- `GET /api/events` tiêu thụ ticket 1 lần (`401` nếu thiếu/sai/tái sử dụng), không kiểm tra `Origin`, phát ngay `event: connected`, phát `: keep-alive\n\n` khi hết hạn `keepalive_sec`, và luôn `unsubscribe` trong `finally`.
- `POST /api/internal/reload-snapshot` kiểm tra `X-Daemon-Token` (`403` nếu sai), làm mới `SnapshotStore` từ DB (`force=True`) và phát cả `"snapshot_reloaded"` lẫn `"routing_committed"`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_health_sse.py tests/atoms/test_arch_guard.py`
- Passed: `10/10` (`test_L4b_http_health_sse.py`) PASS (`atom.py = 113` lines)
- Chưa verify: Live uvicorn server và `ui/dist/` E2E (thuộc M5.2 / Pha 6).
