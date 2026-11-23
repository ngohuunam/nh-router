# ATOM: L4b_http/http_agent_gateway

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: get_route_state, list_catalog, get_leg_stats, create_draft, create_template, clone_template, rename_template, reorder_templates, delete_template, assign_template, stage_client_changes, add_leg, remove_leg, move_leg, set_attribute, set_error_script, discard_draft, validate, simulate, diff, commit, undo_version
Test File: tests/atoms/test_L4b_http_agent_gateway.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Cung cấp `router` cổng công cụ 22-tool cho `external_agent` (`POST /api/agent/tool` và `/api/agent/tools`), điều phối đủ 22 tools (+ alias `"undo"`), ép `draft_revision` khi `commit` và phát SSE `"routing_committed"`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `router: APIRouter`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 74` dòng (`Rule B1`), `Tx: none` (`Rule B6`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_agent_gateway.py`
- Passed: `2/2` PASS (`atom.py`: `74` lines)
