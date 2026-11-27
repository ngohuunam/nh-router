# ATOM: L1_persistence/repo_logs_sessions

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_logs_sessions.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Repository `Tx: participant` cung cấp truy vấn nhật ký tổng hợp theo phiên (`query_session_logs`), truy vấn các lượt prompt trong một phiên (`query_session_turns`), xuất theo lô cho chế độ `view="sessions"` (`iter_export_session_batches`), và các hàm kiểm chứng `ORDER BY` / `HAVING` riêng cho bảng Session — kèm làm giàu `limit_usage`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `SESSION_SORT_COLS`, `SESSION_AGG_SELECT`
  - `build_session_order_by(sort_by="timestamp", sort_dir="desc") -> str`
  - `build_session_having(min_session_requests=None, min_session_cost_vnd=None) -> tuple[str, list[Any]]`
  - `query_session_logs(conn, ...) -> dict[str, Any]`
  - `query_session_turns(conn, session_id, ...) -> dict[str, Any]`
  - `iter_export_session_batches(conn, ...) -> Iterator[list[dict[str, Any]]]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- Luôn lọc `r.session_id != ''` để không trả phiên rỗng.
- `summary` luôn bao gồm `total_sessions`, `total_turns`, `total_requests`, `total_cost_vnd`, `avg_cache_pct`, `avg_cost_per_session_vnd`.
- DAG một chiều trong `L1_persistence`: không import `repo_logs_export_facets`, `repo_logs_query`, hay `repo_logs_metrics`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_logs_sessions.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `3/3` (`test_L1_repo_logs_sessions.py`) PASS
