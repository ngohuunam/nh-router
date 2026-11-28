# ATOM: L1_persistence/turn_usage_tracker

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L1_turn_usage_tracker.py
Verified At: 2026-11-28

## 1. Trách Nhiệm Nguyên Tử
Chuẩn hóa cặp giới hạn lượt (`max_requests_per_turn`, `allow_requests_per_turn`), chuẩn hóa danh sách `turn_limit_error_patterns` trên Provider, và duy trì bộ đếm + trạng thái cạn lượt kết hợp cả 2 phạm vi `"turn"` (theo `(session_id, turn_id)`) và `"session"` (theo `session_id` qua `L1/turn_session_tracker`) trong RAM LRU cache (`4096` entries, TTL `7200s`) kèm lazy hydrate `2xx` từ SQLite `request_logs`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `TurnUsageSnapshot` (có `session_prior_turns: int = 0`, `provider_used(..., scope="turn"|"session")`, `leg_used(..., scope=...)`, `cred_used(..., scope=...)` tự cộng `session_prior_turns` khi `scope == "session"`, `is_provider_exhausted(..., scope=...)`, `is_leg_exhausted(..., scope=...)`, `is_cred_exhausted(..., scope=...)`), `TurnUsageStore`
  - `default_allow_requests_per_turn(max_turns: int) -> int`
  - `normalize_turn_limit_pair(...) -> tuple[int | None, int | None]`
  - `normalize_turn_limit_patterns(raw) -> list[str]`
  - `get_turn_usage(db_path, session_id, turn_id, turn_source="", session_source="", *, history_turns=0, now=None) -> TurnUsageSnapshot`
  - `record_turn_success(db_path, session_id, turn_id, *, provider_id, leg_id, cred_id="", key_fingerprint="", turn_source="", session_source="", now=None) -> TurnUsageSnapshot`
  - `mark_turn_exhausted(db_path, session_id, turn_id, *, scope, entity_id, turn_source="", session_source="", limit_scope="turn", now=None) -> TurnUsageSnapshot`
  - `reset_turn_usage_store() -> None`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: none`: chỉ đọc `request_logs` qua `read_transaction(...)` khi cache miss; không ghi/commit DB.
- Mặc định `allow = max(1, max - 2)` khi chỉ cung cấp `max_requests_per_turn`; ràng buộc `1 <= allow <= max`; đặt `max = None` xóa cả `allow = None`.
- Bỏ qua đếm/chặn phạm vi `"turn"` khi `turn_source == "fallback"` hoặc `session_id`/`turn_id` rỗng, nhưng vẫn ghi nhận/hydrate phạm vi `"session"` miễn `session_id` hợp lệ và `session_source != "fallback"`.
- `cred_used` dùng `max(cred_counts, fp_counts, uniform_count)` theo từng `scope` để tránh đếm trùng giữa RAM và SQLite hydration.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_turn_usage_tracker.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `7/7` (`test_L1_turn_usage_tracker.py`)
