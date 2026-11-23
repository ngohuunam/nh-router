# ATOM: L1_persistence/repo_routing_snapshot

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_routing_snapshot.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Truy vấn trạng thái định tuyến live (`get_routing_state_meta`, `list_templates`, `get_live_routing_state`, `build_initial_draft_state`), lịch sử phiên bản (`get_version`, `get_previous_version`, `list_recent_versions`, `list_versions_after`), và thực thi các bước ghi đè snapshot an toàn FK (`_apply_client_mutations`, `_replace_templates_and_assignments`, `_apply_leg_overrides`) theo ranh giới `Tx: participant`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `get_routing_state_meta`, `list_templates`, `get_live_routing_state`, `build_initial_draft_state`, `backfill_v1_leg_states`, `get_version`, `get_previous_version`, `list_recent_versions`, `list_versions_after`, `_apply_client_mutations`, `_replace_templates_and_assignments`, `_apply_leg_overrides`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `_apply_leg_overrides` kiểm tra `base_entity_revision` khi `check_rev=True` và merge `capabilities` từng phần vào JSON hiện có của leg.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_routing_snapshot.py`
- Passed: `3/3` (`test_L1_repo_routing_snapshot.py`) (`atom.py` 245` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
