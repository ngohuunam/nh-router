# ATOM: L1_persistence/logs_filter_spec

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L1_logs_filter_spec.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Bộ xây dựng thuần túy (`Tx: none`) cho truy vấn lọc nhật ký `v0.5.0`: phân tách danh sách đa trị CSV, boolean triage, status code/class (`2xx`/`4xx`/`5xx`), ngưỡng số, cột `q` mở rộng (`16` cột, loại bỏ cột chết `user_prompt`), mệnh đề `WHERE`/`ORDER BY`/`HAVING` tham số hóa, và helper tạo payload Zero-Content SSE `request_logged` (`20` trường).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `Q_SEARCH_COLS`, `REQUEST_SORT_COLS`, `TURN_SORT_COLS`, `SSE_REQUEST_LOGGED_DEFAULTS`, `TURN_AGG_SELECT`
  - `like_pattern`, `cache_pct`, `split_csv`, `parse_opt_bool`, `parse_int_csv`
  - `build_request_logged_sse_data`, `build_order_by`, `build_turn_having`, `build_request_where`

Internal `build_request_where` optionally accepts `exact_session_id: str | None` and `exact_turn_id: str | None`; these add parameterized equality clauses without CSV splitting. Existing public CSV parameters retain their semantics.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: none`: không mở kết nối SQLite hay thực thi SQL; toàn bộ giá trị động gắn qua `?` để chống SQL injection và whitelist tên cột `sort_by`/`sort_dir`.
- Loại trừ hoàn toàn cột chết `user_prompt` khỏi tìm kiếm `q`; `SSE_REQUEST_LOGGED_DEFAULTS` đảm bảo Zero-Content tuyệt đối.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_logs_filter_spec.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `5/5` (`test_L1_logs_filter_spec.py`) PASS
