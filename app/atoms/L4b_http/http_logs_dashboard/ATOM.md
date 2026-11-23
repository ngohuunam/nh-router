# ATOM: L4b_http/http_logs_dashboard

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_logs_dashboard.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Cung cấp FastAPI `router` cho toàn bộ endpoint Dashboard KPIs, tra cứu nhật ký Request/Turn, chi tiết attempt, gắn/gỡ Tag, và xuất CSV/JSONL/JSON (`/api/dashboard/metrics`, `/api/logs/*`) qua lớp mỏng `L4b_http`, kiểm tra quyền `ui_admin` + CSRF qua `require_control_ctx`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu trong `__init__.py` (`__all__`): `router` (`APIRouter`) với 9 endpoints:
1. `GET /api/dashboard/metrics` (`Permission.DASHBOARD_READ`, `window_seconds: int = Query(default=86400, ge=1, le=31536000)`) -> `query_dashboard_metrics(rx, window_seconds=...)` (đủ 9 khóa top-level).
2. `GET /api/logs/tags` (`Permission.LOGS_READ`, `target_type: str | None = None`) -> kiểm tra `target_type in (None, "request", "turn")` (`400`), trả `{"tags": list_tags(rx, target_type=target_type)}`.
3. `GET /api/logs/requests` (`Permission.LOGS_READ`, `page >= 1`, `1 <= page_size <= 200`, 7 bộ lọc `q, outcome, leg_id, cache_status, request_type, client_id, tag`) -> `query_request_logs(...)` (`" -> "` trong `path_summary`).
4. `GET /api/logs/turns` (`Permission.LOGS_READ`, cùng pagination + 7 bộ lọc) -> `query_turn_logs(...)`.
5. `GET /api/logs/requests/{request_id}` (`Permission.LOGS_READ`) -> `get_request_detail(rx, request_id)` (`404` nếu `None`).
6. `GET /api/logs/turns/{session_id}/{turn_id}/requests` (`Permission.LOGS_READ`, `offset >= 0`, `1 <= limit <= 200`) -> `get_turn_requests(...)`.
7. `POST /api/logs/requests/{request_id}/tags` (`Permission.LOGS_TAG`, `{tag: str}`) -> kiểm tra request tồn tại (`404`), `tag` khác rỗng (`400`), `run_rw(..., refresh=False)` gọi `add_log_tag(...)`, trả `{"ok": True, "tag": rec["tag"], "color_index": rec["color_index"]}`.
8. `DELETE /api/logs/requests/{request_id}/tags/{tag}` (`Permission.LOGS_TAG`) -> kiểm tra request tồn tại (`404`), `tag` khác rỗng (`400`), `run_rw(..., refresh=False)` gọi `remove_log_tag(...)`, trả `{"ok": True, "tag": clean, "removed": removed}`.
9. `GET /api/logs/export` (`Permission.LOGS_EXPORT`, `format` alias `fmt="jsonl"`, `view="requests"`, `1 <= max_rows <= 50000`, 7 bộ lọc) -> `export_logs(...)` (`400` nếu `format`/`view` không hợp lệ), trả `Response` kèm `Content-Type` và `Content-Disposition: attachment; filename="nh-router-logs-{view}.{fmt}"`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 90` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` / `L4a_cli` / `app.cli` / `app.main` (`Rule B4`).
- `cache_status` ngoài `{"", "hit", "miss"}` trả `400`; `POST`/`DELETE` tag bắt buộc same-origin CSRF (hoặc `NH_ADMIN_TOKEN`).
- Không lộ `client_token` hay secret trong response export/logs.

## 4. Kết Quả Kiểm Chứng (Cập nhật tại Bước 5)
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_logs_dashboard.py tests/atoms/test_arch_guard.py`
- Passed: `3/3` (`test_L4b_http_logs_dashboard.py`) PASS (`atom.py = 90` lines)
- Chưa verify: Live uvicorn server và `ui/dist/` E2E (thuộc Pha 6).
