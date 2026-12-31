# ATOM: L1_persistence/repo_catalog_cred_order

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_catalog_cred_order.py
Verified At: 2026-12-26 09:51

## 1. Trách Nhiệm Nguyên Tử
Cấp `sort_order` kế tiếp khi thêm/nhân bản key và ghi thứ tự gọi key của một leg bằng hoán vị đầy đủ, nguyên tử trong transaction của caller.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `next_credential_sort_order(conn, leg_id) -> int`: `MAX(sort_order) + 1`, leg rỗng trả `0`.
- `reorder_leg_credentials(conn, leg_id, cred_ids, *, now=None) -> list[dict]`: trả đủ credential theo thứ tự mới; mỗi phần tử có `sort_order` từ `0`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `cred_ids` phải là mảng không rỗng, đúng tập id hiện có của leg, không thiếu/trùng/id lạ → `CatalogValidationError` trước mọi ghi.
- Không đổi `status`, secret, lịch sử sử dụng hay cooldown; chỉ `sort_order`, revision leg và `catalog_revision`. Không commit/rollback.
- `Tx: participant`; được import bởi `repo_catalog_creds` (cùng tầng) để append key mới/sao chép.

## 4. Kết Quả Kiểm Chứng
- Test: `tests/atoms/test_L1_repo_catalog_cred_order.py` và `tests/atoms/test_L1_repo_catalog_creds.py::test_credential_add_appends_and_reorder_is_an_atomic_permutation`
- Passed: `1/1` (`test_L1_repo_catalog_cred_order.py`); nhóm test credential/HTTP key PASS ngày 2026-12-26.
- Chưa verify: thao tác UI và runtime live (đang triển khai UI).
