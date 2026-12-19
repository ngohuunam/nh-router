# ATOM: L1_persistence/repo_routing_drafts

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_routing_drafts.py
Verified At: 2026-12-17 08:59

## 1. Trách Nhiệm Nguyên Tử
Lưu trữ và cập nhật nguyên tử trạng thái định tuyến (`templates`, `template_legs`, `client_assignments`, `routing_state_meta`), bản nháp (`routing_drafts`), lịch sử phiên bản (`routing_versions`), và ghi đè thuộc tính `legs` khi commit/undo theo ranh giới `Tx: participant` (`conn: sqlite3.Connection`), giữ nguyên token client và credential.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Hằng & Ngoại lệ: `REQUEST_TYPES`, `DRAFT_STATUSES`, `RoutingRepoError(http_status=400, cli_exit_code=2)`, `RoutingNotFoundError(404, 3)`, `RoutingConflictError(409, 4)`.
- Dataclasses (`@dataclass(frozen=True, slots=True)`):
  - `RoutingStateMeta(current_version, catalog_revision, updated_at, updated_by, summary)`
  - `TemplateRecord(id, name, sort_order, leg_ids, created_at, updated_at)` + `to_dict()`
  - `RoutingDraftRecord(draft_id, base_version, draft_revision, owner_principal, state, ops, status, created_by, created_at, updated_at)`
  - `RoutingVersionRecord(version, snapshot, diff_summary, diff_lines, committed_by, committed_at)` + `to_summary_dict()`
  - `LiveRoutingState(meta, templates, clients, client_assignments)` + `to_api_dict()`, `to_draft_state()`
- Functions (`__all__` 25 symbols): `get_routing_state_meta`, `list_templates`, `get_live_routing_state`, `build_initial_draft_state`, `backfill_v1_leg_states`, `create_draft`, `get_draft`, `list_drafts`, `update_draft`, `discard_draft`, `invalidate_stale_open_drafts`, `get_version`, `get_previous_version`, `list_recent_versions`, `apply_routing_snapshot`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: Không bao giờ gọi `.commit()`, `.rollback()`, `.executescript()`, hoặc `sqlite3.connect()`. Mọi `SELECT` dùng chỉ mục vị trí cột để chạy được với cả `row_factory=None` và `sqlite3.Row`.
- Thứ tự áp dụng FK-safe trong `apply_routing_snapshot`: (1) kiểm tra `new_version > meta.current_version` và `draft.status == 'open'` nếu truyền `draft_id`; (2) xóa `deleted_client_ids` (chặn nếu `enabled=1` hoặc `is_internal=1`); (3) đổi tên `client_renames`; (4) xóa `client_assignments` -> `template_legs` -> `templates` (giữ `created_at` của template cũ); (5) chèn `templates` và `template_legs` (thiếu `leg_id` -> `RoutingConflictError`); (6) chèn `client_assignments` hợp lệ; (7) áp dụng `leg_overrides` (kiểm tra `base_entity_revision` nếu `check_entity_revisions=True`, merge `capabilities` từng phần vào `legs.capabilities_json` hiện tại, tăng `entity_revision += 1`); (8) ghi `routing_versions` (chỉ chứa snapshot định tuyến, không bí mật); (9) cập nhật `routing_state_meta`; (10) đánh dấu `'invalidated'` các draft `'open'` cũ có `base_version < new_version`.
- `update_draft` / `discard_draft`: chặn mọi thao tác nếu draft không ở trạng thái `'open'` hoặc `expected_revision` lệch (`RoutingConflictError`).
- Undo (`apply_routing_snapshot` với `check_entity_revisions=False, ignore_missing_leg_overrides=True`): khôi phục topology phiên bản cũ sang `current_version + 1` mà không hoàn tác `clients.token_*` hay `leg_credentials`.
- `apply_routing_snapshot` lưu `client_route_policies` vào `routing_state_meta.route_policies_json` và snapshot phiên bản; khi có `client_route_policy_identities`, chỉ giữ policy có identity khớp client hiện tại. `filter_stale_route_policies` được xuất qua package để dùng chung khi commit/undo.

## 4. Kết Quả Kiểm Chứng
- Command: `python -m pytest -q tests/atoms/test_L1_repo_routing_drafts.py tests/atoms/test_L2_draft_verify_commit.py`
- Passed: 5/5 (`test_L1_repo_routing_drafts.py`) + 12/12 (`test_L2_draft_verify_commit.py`) = 17/17 PASS (`atom.py` 225 dòng).
- Đã verify qua L2: commit/clear/undo policy, snapshot legacy thiếu policy và client bị xóa rồi tạo lại cùng ID. Chưa verify SSE `routing_committed`.
