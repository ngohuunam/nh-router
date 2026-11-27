# ATOM: L1_persistence/repo_logs_export_facets

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_logs_export_facets.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Repository `Tx: participant` thực hiện xuất nhật ký dạng luồng O(N) bằng keyset cursor (`iter_export_logs` & `export_logs` cho 4 view `requests|turns|diagnostics|system`, định dạng `csv|jsonl|json` có chống CSV formula injection), tổng hợp thống kê facets động theo ngữ cảnh lọc (`query_log_facets`), và truy vấn có lọc các request trong một lượt prompt (`query_turn_requests`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `fetch_tags_map`, `format_turn_row`, `query_turn_requests`, `query_log_facets`, `iter_export_logs`, `export_logs`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `query_log_facets` tính `outcomes` bỏ qua riêng bộ lọc `outcome` để UI chip luôn hiển thị số đếm chính xác trong ngữ cảnh cửa sổ/filter hiện tại.
- `iter_export_logs` dùng keyset streaming O(N), tuyệt đối không lặp `COUNT(*)` hay `p95_latency_ms` mỗi lô; `_csv_cell` vô hiệu hóa công thức CSV (`=`, `+`, `-`, `@`, `\t`, `\r`, `\n`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_logs_export_facets.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `5/5` (`test_L1_repo_logs_export_facets.py`) PASS
