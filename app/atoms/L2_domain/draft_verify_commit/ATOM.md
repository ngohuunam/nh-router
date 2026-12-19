# ATOM: L2_domain/draft_verify_commit

Status: APPROVED
Layer: L2_domain
Tx: owner
CLI: nhctl draft validate|diff|commit, nhctl version undo
Tool: validate, diff, commit, undo_version
Test File: tests/atoms/test_L2_draft_verify_commit.py
Verified At: 2026-12-17 08:59

## 1. Trách Nhiệm Nguyên Tử
Kiểm chứng toàn diện bản nháp định tuyến (8 quy tắc lỗi + 3 cảnh báo), sinh báo cáo diff có cờ phá hủy (`is_destructive`) và danh sách `affected_templates`/`affected_clients`, chốt bản nháp nguyên tử (`Tx: owner` qua `sqlite_tx.transaction()`) kèm hoán đổi `RoutingSnapshot` trên RAM (`snapshot_ram_cache`), và hoàn tác cấu hình topology theo phiên bản (`undo_version`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu tường minh trong `__init__.py` (`__all__`):
- **Exception:** `DraftValidationError(RoutingRepoError)` (`http_status=400`, `cli_exit_code=2`, `errors`, `warnings`)
- **Dataclasses (`frozen=True, slots=True`):**
  - `ValidationResult(valid, errors, warnings)` -> `.to_dict()`
  - `DiffResult(draft_id, base_version, draft_revision, changes_count, summary_lines, is_destructive, affected_templates, affected_clients)` -> `.to_dict()`
  - `CommitResult(version, catalog_revision, diff_summary, diff_lines, committed_by, committed_at, warnings, draft_id=None, target_version=None)` -> `.to_dict()`
- **Functions:**
  - `validate_draft(conn, draft_id, *, ctx=None) -> ValidationResult`
  - `diff_draft(conn, draft_id, *, ctx=None) -> DiffResult`
  - `commit_draft(conn, ctx, draft_id, *, base_version, draft_revision=None, summary="", db_path=None, publish_ram=True, now=None) -> CommitResult`
  - `undo_version(conn, ctx, *, target_version=None, db_path=None, publish_ram=True, now=None) -> CommitResult`

## 3. Bất Biến & Các Trường Hợp Lỗi
- **8 Error Rules:** (1) Thiếu `TEXT_TOOL` trên client ngoài không bị xóa (miễn `is_internal`); (2) `template_id` không tồn tại hoặc chuỗi rỗng / trùng ID/tên/leg; (3) Leg không tồn tại trong bảng `legs`; (4) `capabilities[cap].mode == 'allow'` khi `catalog_capabilities[cap].supported == False`; (5) `0 < allow_context_up_to <= max_context` và `0 < allow_output_up_to <= max_output`; (6) `validate_time_windows`; (7) `error_script_preset` & `validate_error_script`; (8) xung đột `base_entity_revision` với `legs.entity_revision` (trả `409` khi commit).
- **3 Warnings:** (1) Template gán cho `(client, request_type)` bị chặn 100%; (2) Leg tắt / provider paused / 0 active credentials; (3) `stream_error` có bước `retry`.
- **Commit & Undo:** `commit_draft` kiểm `Permission.DRAFT_COMMIT` (`internal_assistant` & `proxy_client` bị chặn `403`), `base_version`, `requires_strict_draft_revision(ctx)` (`ui_admin` optional, agent/CLI strict), merge client mới tạo khi draft đang mở (M1 caveat), và ghi `leg_states`/`prev_leg_states` vào snapshot phiên bản. `undo_version` khôi phục cả topology lẫn toàn bộ thuộc tính `legs` (`enabled`, `capabilities`, `allow_context_up_to`, `allow_output_up_to`, `time_windows`, `error_script_preset`, `error_script`) về đúng trạng thái tại `target_version` (kể cả baseline `v1`), không động token/secret, xử lý client tạo sau `target_version`. Sau `transaction()`, cập nhật `RoutingSnapshot` dưới `snapshot_publish_lock` với `force=True`.
- **Route policies:** commit/undo lưu và khôi phục `client_route_policies` cùng identity của client. Policy trong draft/phiên bản cũ không được áp lại cho client đã xóa rồi tạo lại cùng ID. Undo snapshot legacy thiếu `client_route_policies` khôi phục `{}`; commit draft legacy thiếu key này kế thừa policy live hiện tại.

## 4. Kết Quả Kiểm Chứng
- Command: `python -m pytest -q tests/atoms/test_L1_repo_routing_drafts.py tests/atoms/test_L2_draft_verify_commit.py`
- Passed: `12/12` (`test_L2_draft_verify_commit.py`) + `5/5` (`test_L1_repo_routing_drafts.py`) = `17/17` PASS (`atom.py` = 248 dòng).
- Chưa verify: Tích hợp `assistant_ask_nl`, `L4a_cli`, `L4b_http`.
