# ATOM: L4b_http/http_routing

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: get_route_state, list_catalog, get_leg_stats, create_draft, create_template, clone_template, rename_template, reorder_templates, delete_template, assign_template, stage_client_changes, add_leg, remove_leg, move_leg, set_attribute, set_error_script, discard_draft, validate, simulate, diff, commit, undo_version
Test File: tests/atoms/test_L4b_http_routing.py
Verified At: 2026-12-07 17:44 +07:00

## 1. Trách Nhiệm Nguyên Tử
Cung cấp FastAPI `router` cho toàn bộ control-plane định tuyến qua HTTP (`/api/routing/*`, `/api/assistant/ask`, `/api/agent/tool`, `/api/agent/tools`), giữ nguyên hợp đồng UI Studio / `⌘K` (`ui_admin`, `draft_revision` optional khi `commit`, SSE `"routing_committed"`) và cổng công cụ 22-tool cho `external_agent` (tách biệt auth/CSRF, bắt buộc `draft_revision` khi `commit`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu trong `__init__.py` (`__all__`): `router` (`APIRouter`) với 11 endpoints:
1. `GET /api/routing/state` (`Permission.STATE_READ`, query `template_id?`, `template?`) -> `get_route_state(...)`.
2. `POST /api/routing/undo` (`Permission.VERSION_UNDO`, `{target_version?}`) -> `undo_version(...).to_dict()` + refresh snapshot + SSE `"routing_committed"`.
3. `POST /api/routing/drafts` (`Permission.DRAFT_WRITE`, `{base_version?}`) -> `create_draft(...)`.
4. `GET /api/routing/drafts/{draft_id}/diff` (`Permission.DRAFT_READ`) -> `diff_draft(...).to_dict()`.
5. `POST /api/routing/drafts/{draft_id}/ops` (`Permission.DRAFT_WRITE`, `{tool, args?}`) -> `apply_draft_op(...)`.
6. `POST /api/routing/drafts/{draft_id}/validate` (`Permission.DRAFT_READ`) -> `validate_draft(...).to_dict()`.
7. `POST /api/routing/drafts/{draft_id}/simulate` (`Permission.DRAFT_READ`, `{client|client_id?, template|template_id?, request_type|type?, has_tool?, estimated_context_tokens|context_tokens?, requested_max_output|max_output?, simulated_failures?}`) -> kiểm tra `require_draft_access` & `d.status == "open"`, trả `simulate(...).to_dict()` (`" -> "` trong `path_summary`).
8. `POST /api/routing/drafts/{draft_id}/commit` (`Permission.DRAFT_COMMIT`, `{base_version, draft_revision|revision?, summary?}`) -> `commit_draft(...).to_dict()` (`draft_revision` optional cho `ui_admin` `⌘K`) + refresh snapshot + SSE `"routing_committed"`.
9. `DELETE /api/routing/drafts/{draft_id}` (`Permission.DRAFT_WRITE`) -> `discard_draft(...)`.
10. `POST /api/assistant/ask` (`Permission.ASSISTANT_ASK`, `{prompt}`) -> `ask_natural_language(get_db_path(request), prompt, ctx=ctx).to_dict()`.
11. `POST /api/agent/tool` & `POST /api/agent/tools` (`{tool, args?}`) -> xác thực `external_agent` độc lập qua `_require_agent_ctx`, kiểm tra `require_tool_permission`, điều phối đủ 22 tools (+ alias `"undo"`), bắt buộc `draft_revision` khi `commit`, phát SSE `"routing_committed"` khi `commit` và `undo_version`/`undo`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 55` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` / `L4a_cli` / `app.cli` / `app.main` (`Rule B4`).
- `/api/agent/tool` không dùng `require_control_ctx`: từ chối `x-api-key`, `x-goog-api-key`, `Authorization: Bearer <client_token>`, cross-origin `Origin`, non-loopback (`403`); hỗ trợ `NH_AGENT_TOKEN` / `NH_ADMIN_TOKEN`; chặn mọi `X-Agent-Id` thuộc namespace đặc quyền (`ui:`, `assistant:`, `cli:`, `client:`, `daemon:`, `system:`, `ui_admin`, `internal_assistant`, `proxy_client`) với `403`; ép `InvocationContext("external_agent", ...)` nên `reveal_key` / `catalog_mutate` / `client_mutate` bị từ chối `403` và `commit` thiếu `draft_revision` bị `409`.
- Số nguyên tham số (`base_version`, `draft_revision`, `target_version`, `estimated_context_tokens`, `requested_max_output`) từ chối `bool`/`float` với HTTP `400`; `get_leg_stats` từ chối `float`/`Infinity`/`NaN` với `400`; `simulate` truyền `requested_model`/`model`, cho phép `requested_max_output == 0`, và từ chối `estimated_context_tokens < 0`, `requested_max_output < 0` và `simulated_failures` không hợp lệ với `400`.

## 4. Kết Quả Kiểm Chứng (Cập nhật tại Bước 5)
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_routing.py tests/atoms/test_arch_guard.py`
- Passed: `17/17` (`tests/atoms/test_L4b_http_routing.py`) PASS. Hai mode time_lock đi qua draft → validate → simulate → commit → state/snapshot; bốn cấu hình lỗi trả 400 và không đổi diff. Snapshot được đối chiếu nội dung sau khi bỏ lớp frozen tuple/mappingproxy.
- Chưa verify: Live uvicorn server và `ui/dist/` E2E (thuộc Pha 6).
