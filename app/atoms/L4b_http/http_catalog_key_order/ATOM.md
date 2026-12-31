# ATOM: L4b_http/http_catalog_key_order

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_catalog_key_order.py
Verified At: 2026-12-26 09:51

## 1. Trách Nhiệm Nguyên Tử
Nhận hoán vị đầy đủ `cred_ids` của một leg, cập nhật thứ tự gọi key đã lưu và phát sự kiện làm mới snapshot.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `POST /api/legs/{leg_id}/keys/reorder`, body `{"cred_ids": ["...", "..."]}` → `{"ok": true, "leg_id": "...", "credentials": [...]}`.
- Yêu cầu quyền `CATALOG_MUTATE`; audit `NH_CTRL_MUTATION` action `reorder_keys`, component `http.key`, target là leg; SSE `snapshot_reloaded`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Thiếu/trùng/id lạ/thiếu key hoặc sai kiểu → 400, không đổi thứ tự hay revision; trả key theo thứ tự mới. Không chứa secret.
- Đổi thứ tự chỉ ảnh hưởng thứ tự thử key active; key `disabled`/cooldown vẫn do runtime lọc như trước.

## 4. Kết Quả Kiểm Chứng
- Test: `tests/atoms/test_L4b_http_catalog_key_order.py` và `tests/atoms/test_L4b_http_catalog_keys.py::test_http_key_reorder_persists_order_and_rejects_bad_permutations`
- Passed: `1/1` (`test_L4b_http_catalog_key_order.py`); nhóm test credential/HTTP key PASS ngày 2026-12-26.
- Chưa verify: thao tác UI và runtime live (đang triển khai UI).
