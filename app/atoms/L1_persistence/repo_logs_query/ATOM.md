# ATOM: L1_persistence/repo_logs_query

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_logs_query.py
Verified At: 2026-11-23 23:00

## 1. Trách Nhiệm Nguyên Tử
Truy vấn phân trang `request_logs` (`query_request_logs`) và `turns` (`query_turn_logs`), chi tiết request (`get_request_detail`), danh sách request trong turn (`get_turn_requests` — kèm `cache_pct` trên từng row con), và xuất CSV/JSONL/JSON (`export_logs`) theo ranh giới `Tx: participant`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `_cache_pct`, `_build_where`, `_tags_map`, `query_request_logs`, `query_turn_logs`, `get_request_detail`, `get_turn_requests`, `export_logs`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `_build_where` thoát `%`, `_`, `\` trong tìm kiếm `LIKE`, ánh xạ `outcome="gate_blocked_only"` -> `gate_blocked_all` và `outcome="200"` -> `status_code = 200`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_logs_query.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `3/3` (`test_L1_repo_logs_query.py`) + guard `B1–B9` (`atom.py` `237` lines; bỏ qua `test_b10_ui_untouched` vì `ui/` đang sửa trước khi commit)
- Chưa verify: Chạy lại toàn bộ 628 tests backend (chỉ sửa `get_turn_requests` trong `repo_logs_query`).
