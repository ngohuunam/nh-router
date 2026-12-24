# ATOM: L4b_http/http_backup

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_backup.py
Verified At: 2026-12-23
Passed: `5/5`

## 1. Trách Nhiệm Nguyên Tử
Expose the admin-only logical backup download over ASGI using the shared snapshot core. Upload/preflight and apply live in separate adapters to meet the HTTP atom line budget.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `GET /api/backup/export` downloads a generated ZIP with no-store and fixed safe filename.
- Requires control-plane catalog-read authorization and explicit UI-admin identity; proxy and assistant bearer identities are rejected.

## 3. Bất Biến & Các Trường Hợp Lỗi
- No arbitrary server path, multipart parsing, token-in-URL, key/archive in response, or cacheable response.
- Export runs blocking core IO via `asyncio.to_thread` and never accepts a server path.

## 4. Kiểm Chứng
See P08 results in `docs/backend/DATA-BACKUP-STATUS.md`.
