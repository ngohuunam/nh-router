# ATOM: L2_domain/routing_overlay_view

Status: IMPLEMENTED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_routing_overlay_view.py
Verified At: 2026-12-07

## 1. Trách Nhiệm Nguyên Tử
Cung cấp các kiểu kết quả định tuyến (`CandidateLegDecision`, `RouteSelection`, `SimResult`), giải mã ID/tên (`resolve_client`, `resolve_template`), phủ trạng thái bản nháp lên catalog (`overlay_draft_state`, `build_live_routing_view`), lọc credential khả dụng (`iter_usable_credentials`), và định dạng chuỗi đường đi ASCII (`format_path_summary`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `RoutingSelectorError`, `SelectorValidationError`, `SelectorNotFoundError`, `SimulationTargetNotFoundError`, `CandidateLegDecision`, `RouteSelection`, `SimResult`, `_v`, `_cid`, `_ts`, `_src_maps`, `resolve_client`, `resolve_template`, `overlay_draft_state`, `build_live_routing_view`, `iter_usable_credentials`, `format_path_summary`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `overlay_draft_state` không ghi DB, giữ client mới thêm trong `client_assignments`, và chuẩn hóa `error_script` khi đổi preset.
- `format_path_summary` dùng `" -> "` (ASCII) và rút gọn chuỗi > 3 hops thành `"{first} -> ... (+N leg) -> {last}"`.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -v tests/atoms/test_L2_routing_overlay_view.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `5/5` (`tests/atoms/test_L2_routing_overlay_view.py`), 2026-12-07.
- Architecture B1-B8 passed in the final combined runtime/caller/HTTP run; B9 passed separately after the verified test-count metadata update (1 passed, 9 deselected, 6.88s). B10 excluded for concurrent authorized UI/version work.

## Time-lock candidate metadata
- `CandidateLegDecision.cache_guard` retains the immutable guard key for a single occurrence across selection and dispatch.
- `CandidateLegDecision.hook_time_locks: tuple[Mapping[str, Any], ...] = ()` appends optional runtime metadata without changing previous positional arguments. It retains occurrence-specific locks for simulation reevaluation; it never modifies leg/provider/payload data.

## Bản vá model draft 0.9.15 (2026-12-22)
- Áp dụng `model_id` vào view nháp bằng `req_str`, không ghi catalog/live khi preview.
- Cụm integration + draft ops/diff/overlay: 29 passed; atom giữ 250 dòng, không packing.
- Cụm integration + draft ops/diff/overlay/validator/commit + design/version và B1–B9: 76 passed, 1 deselected (2026-12-22). B10 loại vì đồng bộ UI/version theo yêu cầu; giữ IMPLEMENTED chờ B10 trên cây sạch.
