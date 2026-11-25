# ATOM: L1_persistence/repo_logs_tags_wallet

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_logs_tags_wallet.py
Verified At: 2026-11-25 09:24

## 1. Trách Nhiệm Nguyên Tử
Quản lý gắn nhãn log (`list_tags`, `add_log_tag`, `remove_log_tag`), dọn dữ liệu hết hạn theo lô (`purge_expired_logs`), và lưu/truy vấn ảnh chụp số dư ví (`record_wallet_snapshot`, `list_wallet_snapshots`) theo ranh giới `Tx: participant`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `list_tags`, `add_log_tag`, `remove_log_tag`, `purge_expired_logs`, `record_wallet_snapshot`, `list_wallet_snapshots`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `purge_expired_logs` xóa `routing_versions` theo lô với `ORDER BY version ASC LIMIT ?` khớp đúng thứ tự `fold_rows` gộp vào `v1.leg_states`, và luôn giữ `version = 1`, `current_version`, và `1000` phiên bản gần nhất.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_logs_tags_wallet.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `5/5` (`test_L1_repo_logs_tags_wallet.py`) (`atom.py` `237` lines)
