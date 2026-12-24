# ATOM: L4a_cli/cli_backup

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl backup export|inspect|import
Tool: none
Test File: tests/atoms/test_L4a_cli_backup.py
Verified At: 2026-12-23
Passed: `3/3`

## 1. Trách Nhiệm Nguyên Tử
Cung cấp CLI Agent-First cho export, inspect chỉ metadata, import dry-run và apply qua core backup chung. Không thêm HTTP hoặc browser storage.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `register_commands(subparsers, common) -> None`
- Export ghi archive bằng temporary file cùng thư mục và atomic replace; mặc định không ghi đè.
- Import dùng `NH_ROUTER_SECRET_KEY`/cấu hình runtime, không nhận key qua argv.
- Apply cần `--confirm-digest` bằng chính `archive_sha256` và `--target-revision` từ dry-run; sử dụng OS process lock, core revalidation/journal và runtime snapshot refresh.
- Kết quả chỉ chứa metadata, diff hoặc receipt; không trả archive bytes, key, ciphertext, staged rows hay absolute path.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Export, inspect, dry-run không sửa managed target.
- Permission CLI theo principal hiện hành; apply yêu cầu `Permission.CATALOG_MUTATE`.
- Thiếu file → exit 3; input sai → 2; stale/lock/offline → 4; permission → 5; lỗi nội bộ → 7.
- Log đích không bị thay đổi. Browser coverage luôn absent vì CLI không sở hữu browser storage.

## 4. Kết Quả Kiểm Chứng
2026-12-23: `tests/atoms/test_L4a_cli_backup.py`, `tests/integration/test_backup_cli.py`, architecture/design/version checks: `27 passed, 1 deselected`. B10 UI-untouched được loại theo policy version bump.
