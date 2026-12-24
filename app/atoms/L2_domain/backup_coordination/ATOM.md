# ATOM: L2_domain/backup_coordination

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_backup_coordination.py
Verified At: 2026-12-23

## 1. Trách Nhiệm Nguyên Tử

Điều phối admission/drain restore và khóa OS liên tiến trình theo DB canonical path.

## 2. Hợp Đồng Đầu Vào / Đầu Ra

- `RestoreCoordinator(db_path, timeout_s)` mở process lock; context manager giải phóng đúng owner.
- `admit()` là context manager đếm request đang chạy; `quiesce()` chặn request mới và drain request cũ với timeout.
- `restore_exclusive()` chỉ cấp slot trong coordinator sở hữu process lock; timeout trả `CoordinationError`.

## 3. Bất Biến & Các Trường Hợp Lỗi

- Dùng `flock` trên POSIX và byte-range lock `msvcrt` trên Windows; lock file tồn tại không có nghĩa lock đang bận.
- Không xóa lock file, không terminate process. Lock OS tự nhả khi owner chết.
- Khi quiesce timeout, admission mở lại; journal recovery không nhất quán thì app không mở traffic.

## 4. Kết Quả Kiểm Chứng

- Command: `python -m pytest -v tests/atoms/test_L2_backup_coordination.py`
- Passed: 5/5 coordinator test cases, including real spawned process contention, request drain, timeout/cancellation cleanup and ownership-required restore.
- Chưa verify: mọi writer CLI/Tray/OAuth cũ tham gia coordinator; P06 phải chặn hoặc route các writer đó.
