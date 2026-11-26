# ATOM: L4a_cli/cli_catalog_validation

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4a_cli_catalog_validation.py
Verified At: 2026-11-26 23:05

## 1. Trách Nhiệm Nguyên Tử
Chuẩn hóa payload `--error-script-json` / `error_script` cho CLI `nhctl leg add|update` đạt tương đương hoàn toàn (parity) với `L4b_http/http_catalog_validation` mà không phụ thuộc `L4b_http`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `normalize_cli_leg_error_script(data: Mapping[str, Any], conn: sqlite3.Connection | None = None, leg_id: str | None = None) -> dict[str, Any]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 250` dòng (`Rule B1`), `Tx: none` (`Rule B6`), chỉ import `L1_persistence.repo_catalog_legs` và `L2_domain.error_script_engine` (không import `L4b_http`, `Rule B4`).
- Mở gói `{"preset", "rules"}`, chuẩn hóa đủ mapping `6/7` lớp (kể cả `auto_lock_keys` / `custom_rules`) ngay cả khi thiếu `error_script_preset`, và hợp nhất tập luật bộ phận (`set(es_raw) <= set(ERROR_CLASSES)`) khi đi kèm `error_script_preset` (trên `update`, lấy `cur_leg["error_script"]` làm nền khi `conn` và `leg_id` được truyền).
- Không mở rộng `{}` rỗng thành `"standard"` khi `preset == "custom"` (để bộ kiểm tra ném lỗi exit `2`); giữ nguyên payload sai schema như `{"bogus": []}` để `_chk_es_strict` từ chối exit `2`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_catalog_validation.py`
- Passed: `3/3` PASS (`atom.py`: `66` lines)
