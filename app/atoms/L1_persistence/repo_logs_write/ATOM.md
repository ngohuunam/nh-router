# ATOM: L1_persistence/repo_logs_write

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_logs_write.py
Verified At: 2026-12-03 14:43

## 1. Trách Nhiệm Nguyên Tử
Ghi nhận nhật ký `sessions`, `request_logs`, và `request_attempts` theo ranh giới `Tx: participant`, chuẩn hóa `path_summary` ASCII `" -> "`, áp dụng `redact_secrets` cho thông điệp lỗi, và tính `total_tokens = input_tokens + output_tokens` (`RC12`). Được gọi bởi `L1_persistence/repo_logs_metrics`, `L3`, `L4b_http`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `_ts`, `_rows`, `_norm_path`, `upsert_session`, `record_request_log`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `record_request_log` ném `ValueError` nếu thiếu `request_id`; fallback `session_id = f"sess_{req_id}"` và `turn_id = f"single_{req_id}"`.
- `record_request_log` ép giá trị `None` trong từng attempt dict qua `_att_int`/`_att_flt`/`_att_str` về mặc định cột (`attempt_no=idx`, `attempt_kind="upstream_call"`, `billing_certainty="exact"`, `timestamp=ts`, `0`/`0.0`/`""`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_logs_write.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `7/7` (`test_L1_repo_logs_write.py`), 2026-12-03. Regex-like distinct session/turn linkage and fresh usage hydration covered. RED: 2 failed with stored identity `[REDACTED]`; targeted implementation GREEN before final architecture run.

Fix contract 2026-12-03: request_id, trace_id, session_id, turn_id, client_id, provider_id, leg_id, template_id and key_fingerprint are correlation/routing keys, preserved exactly after existing normalization. Redaction remains mandatory on display metadata; request/session linkage and fresh turn/session usage hydration must remain consistent for regex-like IDs.
