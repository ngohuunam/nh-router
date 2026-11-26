# ATOM: L4b_http/http_catalog_validation

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_catalog_validation.py
Verified At: 2026-11-26 23:05

## 1. Trách Nhiệm Nguyên Tử
Cung cấp các hàm kiểm tra và chuẩn hóa payload HTTP trước khi ghi vào catalog (`validate_key_patch_body`, `normalize_leg_error_script_body`), đảm bảo `PATCH /api/keys/{id}` chỉ nhận `status` thuộc `{"active", "disabled"}` và `POST/PATCH /api/legs` mở gói `{"preset", "rules"}` cho `error_script`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `validate_key_patch_body(body: Mapping[str, Any]) -> dict[str, Any]`
- `normalize_leg_error_script_body(body: Mapping[str, Any], cur_leg: Mapping[str, Any] | None = None) -> dict[str, Any]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` / `L4a_cli` (`Rule B4`).
- Từ chối body rỗng hoặc `status` ngoài `{"active", "disabled"}` (như `"dead"`, `"cooldown"`, `"reauth_required"`, bool/int) bằng `CatalogValidationError` (HTTP `400`).
- Mở gói `error_script` khi là mapping `{"preset", "rules"}`, chuẩn hóa đủ mapping `6/7` lớp (kể cả `auto_lock_keys` / `custom_rules`) ngay cả khi thiếu `error_script_preset`, hoặc hợp nhất subset `ERROR_CLASSES` đi kèm `error_script_preset`; không mở rộng `{}` rỗng thành `"standard"` khi `preset == "custom"` và giữ nguyên các object sai schema như `{"bogus": []}` để bộ kiểm tra ném lỗi `400`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_catalog_validation.py`
- Passed: `4/4` PASS (`atom.py`: `97` lines)
