# ATOM: L1_persistence/repo_logs_limit_index

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_logs_limit_index.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Nạp quy tắc giới hạn lượt 3 cấp từ SQLite catalog (`providers`, `legs`, `leg_credentials`), dựng chỉ mục sự kiện `2xx` theo lô không N+1 (dùng `idx_logs_turn`), đánh giá ngưỡng `used`/`exceeded` (gồm chính xác cấp reactive `provider -> leg -> credential`), và sắp xếp ưu tiên chặt nhất trước.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `load_catalog_limit_rules`, `fetch_2xx_index`, `build_group_entries`, `sort_limit_entries`, `has_matching_rule`, `chunks`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- Chỉ đếm `status_code BETWEEN 200 AND 299`; bỏ qua `turn_source == "fallback"` với `turn` scope và `session_source == "fallback"` với `session` scope.
- Không tự ý đánh dấu `exceeded=True` lên cấp khác khi đã có cấp chạm `used >= allow`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_logs_limit_index.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `1/1` (`test_L1_repo_logs_limit_index.py`) PASS
