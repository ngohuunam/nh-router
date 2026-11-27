# ATOM: L1_persistence/repo_logs_limit_usage

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_logs_limit_usage.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Nạp cấu hình giới hạn lượt 3 cấp (`providers`, `legs`, `leg_credentials`) và tính toán trường `limit_usage` theo lô (không N+1, tận dụng `idx_logs_turn`) cho từng dòng request, dòng lượt prompt (turn), và dòng phiên (session) trên cả dữ liệu mới lẫn lịch sử SQLite `request_logs`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `load_catalog_limit_rules(conn) -> dict[str, Any] | None`
  - `enrich_request_limit_usage(conn, items) -> list[dict[str, Any]]`
  - `enrich_turn_limit_usage(conn, items) -> list[dict[str, Any]]`
  - `enrich_session_limit_usage(conn, items) -> list[dict[str, Any]]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- Fast-path: nếu không có provider/leg/credential nào cấu hình giới hạn, gán `limit_usage = []` với `0` truy vấn `request_logs`.
- Chỉ các dòng `status_code BETWEEN 200 AND 299` làm tăng `used`; `turn` scope bỏ qua `turn_source == "fallback"`; `session` scope vẫn đếm khi `turn_source == "fallback"` miễn `session_source != "fallback"` và `session_id != ""`.
- Ngữ nghĩa `exceeded`: cấp có `used >= allow` luôn `True`; chỉ khi `final_error_class == "turn_limit"` mà chưa cấp nào `used >= allow` mới đánh dấu đúng cấp reactive ưu tiên (`provider -> leg -> credential`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_logs_limit_usage.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `5/5` (`test_L1_repo_logs_limit_usage.py`) PASS
