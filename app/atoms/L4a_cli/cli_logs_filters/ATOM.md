# ATOM: L4a_cli/cli_logs_filters

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: nhctl logs requests|turns|facets|turn-requests|export|diagnostics|system | Tool: none
Test File: tests/atoms/test_L4a_cli_logs_filters.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Cung cấp các hàm đăng ký cờ `argparse` dùng chung và trích xuất/kiểm chứng bộ lọc cho toàn bộ lệnh `nhctl logs *` (request, turn, facets, turn-requests, export, diagnostics, system), phân tích `--since`/`--until` qua `L0_foundation/log_correlation.parse_time_bound`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu trong `__init__.py` (`__all__`):
- `SEV_CHOICES`, `pos_int`, `non_neg_int`, `parse_time_flag`, `validate_severity`
- `add_request_filter_flags`, `extract_request_filters`, `extract_sort_and_turn_opts`
- `add_diagnostic_filter_flags`, `add_system_filter_flags`, `extract_diagnostic_filters`, `extract_system_filters`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 250` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `L4b_http` / `app.main` (`Rule B4`).
- Mọi giá trị cờ không hợp lệ (`--since`/`--until`, `--cache-status`, `--severity`, `--status-code`, `--config-version`, `--sort-by`, `--min-turn-requests`, v.v.) ném `CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", ...)` (exit code `2`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_logs_filters.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `4/4` (`test_L4a_cli_logs_filters.py`) PASS
