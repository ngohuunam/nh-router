# ATOM: L1_persistence/repo_routing_snapshot

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_routing_snapshot.py
Verified At: 2026-12-25 18:49

## 1. Trách Nhiệm Nguyên Tử
Truy vấn trạng thái định tuyến live (`get_routing_state_meta`, `list_templates`, `get_live_routing_state`, `build_initial_draft_state`), lịch sử phiên bản (`get_version`, `get_previous_version`, `list_recent_versions`, `list_versions_after`), và thực thi các bước ghi đè snapshot an toàn FK (`_apply_client_mutations`, `_replace_templates_and_assignments`, `_apply_leg_overrides`) theo ranh giới `Tx: participant`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `get_routing_state_meta`, `list_templates`, `get_live_routing_state`, `build_initial_draft_state`, `backfill_v1_leg_states`, `get_version`, `get_previous_version`, `list_recent_versions`, `list_versions_after`, `_apply_client_mutations`, `_replace_templates_and_assignments`, `_apply_leg_overrides`.
- `get_live_routing_state` trả `clients[].unused_capabilities` từ cột JSON để UI bỏ qua cảnh báo thiếu nối có chủ đích.
- `_replace_templates_and_assignments` gỡ `unused_capabilities` của loại đã được gán template khi commit/undo, để waiver không che cảnh báo nếu assignment sau đó bị bỏ.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `_apply_leg_overrides` kiểm tra `base_entity_revision` khi `check_rev=True` và merge `capabilities` từng phần vào JSON hiện có của leg.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -v tests/atoms/test_L1_repo_routing_snapshot.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `5/5` (`test_L1_repo_routing_snapshot.py`)
- Bổ sung 2026-12-25: `tests/atoms/test_L1_repo_routing_snapshot.py` và `tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`: `14 passed, 1 deselected`.
