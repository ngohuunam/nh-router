# ATOM: L4b_http/http_catalog

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_catalog.py
Verified At: 2026-12-14 08:04 Asia/Saigon

## 1. Trách Nhiệm Nguyên Tử
Cung cấp FastAPI `router` cho toàn bộ thao tác đọc/ghi Catalog qua HTTP (`/api/routing/catalog`, `/api/providers*`, `/api/legs*`, `/api/keys*`), kiểm tra `ui_admin` + CSRF/permissions, tái sử dụng `L3_protocol_bridge` để validate `protocol_capabilities` và probe/test model/balance an toàn qua SSRF guard.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- P10 POST/PATCH Provider trả `legacy_stream_warning` giống CLI nếu có trường đệm cũ. Giữ quy tắc merge và không ghi cảnh báo vào DB.
Xuất khẩu trong `__init__.py` (`__all__`): `router` (`APIRouter`) với 12 endpoints:
1. `GET /api/routing/catalog` (`Permission.CATALOG_READ`) -> `{"providers": [...], "legs": [...]}` (không lộ `secret_ciphertext`).
2. `POST /api/providers` (`Permission.CATALOG_MUTATE`) -> tự sinh `prefix` nếu rỗng/thiếu; truyền `caps_validator=make_catalog_caps_validator()`; refresh snapshot + SSE `"snapshot_reloaded"`.
3. `PATCH /api/providers/{provider_id}` (`Permission.CATALOG_MUTATE`) -> từ chối patch rỗng (`400`), kiểm tra `caps_validator`; refresh + SSE `"snapshot_reloaded"`.
4. `DELETE /api/providers/{provider_id}` (`Permission.CATALOG_MUTATE`) -> `409` nếu còn legs; refresh + SSE `"snapshot_reloaded"`; trả `{"ok": True, "deleted": True, "provider_id": provider_id}`.
5. `POST /api/providers/{provider_id}/probe` (`Permission.CATALOG_MUTATE`, ủy quyền `http_catalog_probe`) -> kiểm tra `timeout > 0` hữu hạn (`400`), chọn `cred_id` chỉ định (thuộc provider) hoặc credential theo thứ hạng ưu tiên (`api_key` `active` -> `active` -> `api_key` non-`dead` -> non-`dead` -> còn lại), gọi upstream qua `L3/upstream_http_executor.probe_target_http` (`normalize_provider_protocol`, `build_auth_headers`, `prepare_pinned_target`, `build_pinned_request_args`, `get_async_http_client()`); nếu có `balance_api_path`, chỉ gửi auth headers khi cùng `(scheme, netloc)` với `base_url`; thành công trả `200` `{"ok": True, "provider_id", "models": list[str], "latency_ms", ...}` (gồm cả `"balance"` & `"balance_vnd"` nếu đọc được) + cập nhật `last_ping_*` và `record_wallet_snapshot`; lỗi upstream/SSRF/thiếu cred trả `200` `{"ok": False, "provider_id", "models": [], "error": redact_secrets(...)}` + cập nhật `last_ping_status="error"` (`404` nếu provider không tồn tại).
6. `POST /api/legs` (`Permission.CATALOG_MUTATE`) -> mặc định `name = model_id` nếu rỗng/thiếu; `caps_validator=make_catalog_caps_validator(model_id)`; refresh + SSE `"snapshot_reloaded"`.
7. `PATCH /api/legs/{leg_id}` (`Permission.CATALOG_MUTATE`) -> từ chối patch rỗng (`400`); tự clamp `allow_context_up_to <= max_context` (và `allow_output_up_to <= max_output`) khi chỉ hạ `max_*` mà không truyền `allow_*`; `caps_validator=make_catalog_caps_validator(model_id)`; refresh + SSE `"snapshot_reloaded"`.
8. `DELETE /api/legs/{leg_id}` (`Permission.CATALOG_MUTATE`) -> `409` nếu nằm trong `template_legs`; refresh + SSE `"snapshot_reloaded"`; trả `{"ok": True, "deleted": True, "leg_id": leg_id}`.
9. `POST /api/legs/{leg_id}/keys` (`Permission.CATALOG_MUTATE`) -> `add_leg_credential(...)`; refresh + SSE `"snapshot_reloaded"`.
10. `DELETE /api/keys/{cred_id}` (`Permission.CATALOG_MUTATE`) -> `delete_leg_credential(...)`; refresh + SSE `"snapshot_reloaded"`; trả `{"ok": True, "deleted": True, "cred_id": cred_id}`.
11. `POST /api/keys/{cred_id}/reveal` (`Permission.KEY_REVEAL`, ủy quyền `http_catalog_keys`) -> `reveal_api_key(..., confirmed=(body.get("confirmed") is True))`, trả `JSONResponse({"cred_id": cred_id, "secret": secret}, headers={"Cache-Control": "no-store"})`.
12. `POST /api/keys/{cred_id}/test` (`Permission.CATALOG_READ`, ủy quyền `http_catalog_keys`) -> kiểm tra `timeout > 0` hữu hạn, probe qua `probe_target_http(...)`, trả `200` `{ok: True, cred_id, leg_id, models, models_count, latency_ms}` hoặc `200` `{ok: False, cred_id, models: [], error: redact_secrets(...), latency_ms}`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` / `L4a_cli` / `app.cli` / `app.main` (`Rule B4`).
- Không lộ plaintext secret trong `GET /api/routing/catalog`, `probe`, hay `test` error messages (luôn qua `redact_secrets(..., known_secrets=...)`).
- `POST /api/keys/{cred_id}/reveal` bắt buộc `confirmed=True`, `cred_type == "api_key"`, `ui_admin` + CSRF (`403` cho `proxy_client` hoặc thiếu CSRF), header `Cache-Control: no-store`.
- Tách biệt hoàn toàn `capabilities` (Routing Gate UI) với `protocol_capabilities` (`validate_capability_layers(..., strict_config=True)`).

- `POST/PATCH /api/providers` dùng shared L1 để lưu `extra.buffered_stream_recovery` bool và trả `400` cho giá trị non-bool. Omission/extra partial giữ giá trị đang lưu và unrelated extra, false được lưu tường minh; GET catalog trả lại trong `extra`. Không đổi adapter/schema DB.

## 4. Kết Quả Kiểm Chứng
- Command từ repo root `D:/Code/nh-router`: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_catalog.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `9/9` (P10). POST/PATCH trả cảnh báo, giữ `extra.buffered_stream_max_duration_s` dạng số nguyên 1–3600. PATCH sai trả 400 và giữ nguyên `catalog_rev`.
- RED trước sửa production: HTTP create nhận non-bool; GREEN kiểm tra create/patch/GET/DB tạm roundtrip, preserve partial extra và snapshot revision không đổi khi patch bị từ chối.
- Chưa kiểm tra uvicorn/DB live và `ui/dist/` E2E. B10 chạy riêng.
