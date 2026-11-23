# ATOM: L1_persistence/repo_logs_metrics

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_logs_metrics.py
Verified At: 2026-11-23 05:42

## 1. Trách Nhiệm Nguyên Tử
Ghi nhận nhật ký siêu dữ liệu request/attempt/session (`sessions`, `request_logs`, `request_attempts`), thẻ gắn nhãn (`log_tags`), truy vấn phân trang cho Logs Requests & Turns, tổng hợp KPI/biểu đồ Dashboard, thống kê theo leg (`get_leg_stats`), dọn dữ liệu theo chu kỳ 60/180 ngày theo lô `1000` (`purge_expired_logs`), và xuất CSV/JSONL/JSON theo ranh giới `Tx: participant`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`, 13 hàm):
  - `upsert_session(conn, *, session_id, prefix_hash='', last_prompt_tokens=0, last_output_tokens=0, is_stale=False, consecutive_errors=0, last_active_ts=None, turn_counter=None, last_user_prompt_hash='', last_turn_id='') -> None`
  - `record_request_log(conn, log_data, attempts=(), *, known_secrets=()) -> int`
  - `query_request_logs(conn, *, page=1, page_size=50, q='', outcome='', leg_id='', cache_status='', request_type='', client_id='', tag='') -> dict[str, Any]`
  - `query_turn_logs(conn, *, page=1, page_size=50, q='', outcome='', leg_id='', cache_status='', request_type='', client_id='', tag='') -> dict[str, Any]`
  - `get_request_detail(conn, request_id) -> dict[str, Any] | None`
  - `get_turn_requests(conn, session_id, turn_id, *, offset=0, limit=10) -> dict[str, Any]`
  - `list_tags(conn, *, target_type=None) -> list[dict[str, Any]]`
  - `add_log_tag(conn, target_id, tag, *, target_type='request', color_index=None, now=None) -> dict[str, Any]`
  - `remove_log_tag(conn, target_id, tag, *, target_type='request') -> bool`
  - `query_dashboard_metrics(conn, window_seconds=86400, *, now=None) -> dict[str, Any]`
  - `get_leg_stats(conn, leg_id, *, window_seconds=86400, now=None) -> dict[str, Any] | None`
  - `purge_expired_logs(conn, *, log_retention_days=60, audit_retention_days=180, batch_size=1000, max_batches=1, now=None) -> dict[str, int]`
  - `export_logs(conn, *, fmt='jsonl', view='requests', max_rows=10000, **filters) -> str`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: Không bao giờ gọi `.commit()`, `.rollback()`, `.executescript()`, hoặc `sqlite3.connect()`. Hoạt động độc lập với `conn.row_factory`.
- `RC12`: `total_tokens = input_tokens + output_tokens` (không cộng chồng `cached_tokens` hay `cache_write_tokens`). Lưu cả `cache_write_tokens` và `reasoning_tokens` trên cả `request_logs` và `request_attempts`.
- `session_id` trống fallback thành `f"sess_{request_id}"`; `turn_id` trống fallback thành `f"single_{request_id}"`. `path_summary` và `path_full` luôn chuẩn hóa dấu nối ASCII `" -> "`.
- Mọi `final_error_message` và `attempt.error_message` đi qua `L0/crypto_aead.redact_secrets(..., known_secrets=known_secrets)` trước khi ghi SQLite; không bao giờ lưu `client_token`.
- Bộ lọc chung `_build_where`: thoát ký tự `%`, `_`, `\` trong `q`; ánh xạ `outcome="gate_blocked_only"` -> `outcome_category = 'gate_blocked_all'` và `outcome="200"` -> `status_code = 200`; `leg_id` khớp cả `r.leg_id` lẫn `request_attempts.leg_id`.
- `query_dashboard_metrics`: DB rỗng trả KPI = 0, `token_summary = {"input": 0, "output": 0, "cache_read": 0}`, `chart_series = []`; DB có dữ liệu trả đủ 9 khóa top-level khớp FE (`screen-dashboard.ts`) và 24 buckets theo cửa sổ thời gian.
- `purge_expired_logs`: xóa theo lô `WHERE id IN (SELECT id FROM ... LIMIT ?)` (không phụ thuộc `SQLITE_ENABLE_UPDATE_DELETE_LIMIT`), bảo vệ `version = 1`, `routing_state_meta.current_version`, và `1000` version mới nhất trong `routing_versions`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_logs_metrics.py tests/atoms/test_arch_guard.py`
- Passed: 4/4 (`test_L1_repo_logs_metrics.py`) + 10/10 (`test_arch_guard.py`) = 14/14 PASS (`atom.py` 229` dòng)
- Chưa verify: Tương tác thời gian thực với `L3/stream_and_response_bridge`, `L4a_cli/cli_logs_ask`, và `L4b_http/http_logs_dashboard`.
