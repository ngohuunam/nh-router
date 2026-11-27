# ATOM: L4b_http/http_logs_filter_params

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_logs_filter_params.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Cung cấp các FastAPI `Depends()` parser và hàm kiểm chứng tham số lọc cho toàn bộ HTTP log endpoints (`/api/logs/requests`, `/api/logs/turns`, `/api/logs/facets`, `/api/logs/export`, `/api/logs/diagnostics`, `/api/logs/system`), bao gồm alias `since`/`since_ts`, `until`/`until_ts` (epoch, ISO-8601, relative duration), multi-select CSV, exclusions, boolean triage flags, attempt filters và numeric ranges.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu trong `__init__.py` (`__all__`):
- `parse_sev_param(raw, name="min_severity") -> str`
- `parse_time_param(primary, alias=None, name="since") -> float | None`
- `parse_opt_int_param(raw, name, *, min_val=0) -> int | None`
- `parse_opt_bool_param(raw, default=None) -> bool | None`
- `build_log_filters(...) -> dict[str, Any]`
- `parse_request_log_filters(...) -> dict[str, Any]`
- `parse_turn_extras(...) -> dict[str, Any]`
- `parse_diagnostic_filters(...) -> dict[str, Any]`
- `parse_system_filters(...) -> dict[str, Any]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` / `L4a_cli` / `app.cli` / `app.main` (`Rule B4`).
- Mọi tham số sai định dạng (`cache_status`, `since`/`until`, `severity`, `status_code`, `config_version`, boolean, numeric, `sort_by`, `turn_scope`) đều trả HTTP `400` qua `to_http_error`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_logs_filter_params.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `5/5` (`test_L4b_http_logs_filter_params.py`) PASS
