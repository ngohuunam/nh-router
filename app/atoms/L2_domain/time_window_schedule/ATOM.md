# ATOM: L2_domain/time_window_schedule

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_time_window_schedule.py
Verified At: 2026-11-23 06:34

## 1. Trách Nhiệm Nguyên Tử
Đối chiếu khung giờ theo múi giờ cục bộ (hỗ trợ qua đêm `start_hour > end_hour`), kiểm tra hợp lệ cấu hình `time_windows`, và phát hiện chồng lấn khoảng UTC (`match_time_window`, `validate_time_windows`, `windows_overlap`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `DEFAULT_TZ_OFFSET`, `_as_utc`, `match_time_window`, `validate_time_windows`, `windows_overlap`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `start_hour in [0, 24)`, `end_hour in [0, 24]`, `start_hour != end_hour`, `tz_offset in [-12, 14]`, `mode in {'allow', 'block'}`, `modifier >= 0`.
- Khung giờ qua đêm (`22 -> 04`) được tách thành tối đa 2 khoảng UTC trước khi kiểm tra giao nhau.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_time_window_schedule.py`
- Passed: `2/2` (`test_L2_time_window_schedule.py`) (`atom.py` 136` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
