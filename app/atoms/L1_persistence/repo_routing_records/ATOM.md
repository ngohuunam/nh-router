# ATOM: L1_persistence/repo_routing_records

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_routing_records.py
Verified At: 2026-11-23 06:30

## 1. Trách Nhiệm Nguyên Tử
Định nghĩa các lớp lỗi định tuyến (`RoutingRepoError`, `RoutingNotFoundError`, `RoutingConflictError`), dataclass bản ghi (`RoutingStateMeta`, `TemplateRecord`, `RoutingDraftRecord`, `RoutingVersionRecord`, `LiveRoutingState`), và bộ ép kiểu/giải mã hàng (`opt_int`, `req_int`, `req_str`, `opt_str`, `opt_bool`, `_to_draft`, `_to_version`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `REQUEST_TYPES`, `DRAFT_STATUSES`, `_DRAFT_COLS`, `_VER_COLS`, `RoutingRepoError`, `RoutingNotFoundError`, `RoutingConflictError`, `RoutingStateMeta`, `TemplateRecord`, `RoutingDraftRecord`, `RoutingVersionRecord`, `LiveRoutingState`, `_ts`, `opt_int`, `req_int`, `req_str`, `opt_str`, `opt_bool`, `_jloads`, `_to_draft`, `_to_version`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `LiveRoutingState.to_draft_state()` khởi tạo `leg_overrides={}`, `client_renames={}`, `deleted_client_ids=[]`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_routing_records.py`
- Passed: `2/2` (`test_L1_repo_routing_records.py`) (`atom.py` 198` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
