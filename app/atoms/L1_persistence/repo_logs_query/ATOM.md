# ATOM: L1_persistence/repo_logs_query

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_logs_query.py
Verified At: 2026-11-25 00:44

## 1. Trách Nhiệm Nguyên Tử
Truy vấn phân trang `request_logs` (`query_request_logs`) và `turns` (`query_turn_logs`), chi tiết request (`get_request_detail`), danh sách request trong turn (`get_turn_requests` — kèm `cache_pct` trên từng row con), và xuất CSV/JSONL/JSON (`export_logs`) theo ranh giới `Tx: participant`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `_cache_pct`, `_build_where`, `_tags_map`, `query_request_logs`, `query_turn_logs`, `get_request_detail`, `get_turn_requests`, `export_logs`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `_build_where` thoát `%`, `_`, `\` trong tìm kiếm `LIKE`, ánh xạ `outcome="gate_blocked_only"` -> `gate_blocked_all` và `outcome="200"` -> `status_code = 200`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_logs_query.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `6/6` (`test_L1_repo_logs_query.py`) (`atom.py` 246 lines)
- Ghi chú: `export_logs` cố định `page_size=200` trên mọi trang và cắt lát phần dư `[: lim - len(items)]` để không dịch chuyển `OFFSET`.
