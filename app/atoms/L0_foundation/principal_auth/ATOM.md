# ATOM: L0_foundation/principal_auth

Status: APPROVED
Layer: L0_foundation
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L0_principal_auth.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Định nghĩa ma trận phân quyền deny-by-default cho 4 principals (`proxy_client`, `ui_admin`, `external_agent`, `internal_assistant`), ánh xạ `22/22` công cụ `SKILL.md`, kiểm tra sở hữu draft và `draft_revision` (`ui_admin` optional cho `⌘K`, agent strict, `internal_assistant` cấm commit/undo/reveal), kiểm tra CSRF same-origin (`ui/src/`), xác thực `X-Daemon-Token`, và cấp/tiêu thụ vé SSE dùng một lần (`SseTicketStore`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `Principal`, `VALID_PRINCIPALS`, `Permission`, `PERMISSION_MATRIX`, `CSRF_REQUIRED_FOR_UI_ADMIN`, `TOOL_PERMISSION_MAP`
  - `ControlPlanePermissionError(PermissionError)`, `SseTicketError(ControlPlanePermissionError)`
  - `InvocationContext(principal, actor_id, csrf_verified=False)`
  - `has_permission`, `require_permission`, `require_tool_permission`, `require_draft_access`, `requires_strict_draft_revision`
  - `is_loopback_client`, `verify_same_origin_csrf`, `build_ui_admin_context`, `require_daemon_token`, `validate_agent_id`, `_hdr`
  - `SseTicketRecord`, `SseTicketStore`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Deny-by-default: principal lạ, permission lạ, hoặc tool lạ đều trả `False` / ném `ControlPlanePermissionError` (`http_status=403`, `cli_exit_code=5`).
- `internal_assistant` bị chặn cứng khỏi `commit`, `undo_version`, `reveal`, `catalog:mutate`, `client:mutate`, `clients:read_tokens`, `sse:ticket`, `sse:stream`, `logs:export`, `logs:tag`.
- `ui_admin` yêu cầu `csrf_verified=True` cho các thao tác mutate (`POST/PATCH/DELETE`), cho phép truy cập draft của `"assistant:cmdk"` và không ép `draft_revision` bắt buộc.
- So sánh token (`X-Daemon-Token`, `X-Admin-Token`, `Authorization: Bearer`) dùng `_const_eq` mã hóa UTF-8 trước `hmac.compare_digest` để token non-ASCII thất bại an toàn (`False` / `ControlPlanePermissionError` `403`, không ném `TypeError` `500`).
- `is_loopback_client` phân tích trực tiếp qua `ipaddress.ip_address` và kiểm tra `addr.ipv4_mapped.is_loopback` để nhận diện đúng IPv6-mapped IPv4 loopback dạng chuẩn như `::ffff:7f00:1`; `_origin_matches` từ chối `Origin` có `path`/`query`/`fragment` (RFC 6454) trong khi vẫn cho phép ở `Referer`.
- `SseTicketStore` kiểm tra `ttl_seconds` hữu hạn (`math.isfinite`) > 0 (chặn `NaN`/`inf`/`bool`/non-numeric) và `max_tickets` là `int` >= 1 (chặn `bool`/float), dùng `threading.Lock`, `secrets.token_urlsafe(32)`, tiêu thụ nguyên tử đúng 1 lần (`require_consume` ném `SseTicketError` `401` nếu thiếu/hết hạn/đã dùng), chặn `proxy_client` & `internal_assistant`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L0_crypto_aead.py tests/atoms/test_L0_ssrf_net_guard.py tests/atoms/test_L0_principal_auth.py tests/atoms/test_arch_guard.py tests/test_design_spec.py`
- Passed: 13/13 (`test_L0_principal_auth.py`) + 10/10 (`test_arch_guard.py`) = 22/22 PASS (`atom.py` 234` lines)
- Chưa verify: Tích hợp runtime với `L4a_cli`, `L4b_http`, và `ui/dist/` (sẽ kiểm chứng ở Pha 4A–6).
