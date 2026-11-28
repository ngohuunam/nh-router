# ATOM: L1_persistence/turn_session_tracker

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L1_turn_session_tracker.py
Verified At: 2026-11-28

## 1. Trách Nhiệm Nguyên Tử
Chuẩn hóa `turn_limit_scope` (`'turn' | 'session'`) và `turn_limit_error_patterns`, đồng thời duy trì bộ đếm trạng thái theo phiên `(db_key, session_id)` trong RAM LRU cache (`4096` entries, TTL `7200s`) gồm tổng số lượt `2xx` (`tot`), mức bù đơn điệu `ext_hwm = max(prev_po, max(0, history_turns - tot))` (`po`), kèm lazy hydrate từ SQLite `request_logs` (`WHERE session_id = ? AND (status_code BETWEEN 200 AND 299 OR prior_session_turns > 0)` — chỉ cộng `tot`/entity map trên `2xx`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `TURN_LIMIT_SCOPES`, `SessionUsageSnapshot` (có `prior_session_turns: int = 0`), `TurnSessionStore`
  - `normalize_turn_limit_scope(raw, *, default="turn") -> Literal["turn", "session"]`
  - `normalize_turn_limit_patterns(raw) -> list[str]`
  - `get_session_usage(db_path, session_id, session_source="", *, history_turns=0, now=None) -> SessionUsageSnapshot`
  - `record_session_success`, `mark_session_exhausted`, `reset_turn_session_store`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: none`: chỉ đọc `request_logs` qua `read_transaction(...)` khi cache miss; không ghi/commit DB.
- Không bỏ qua session tracking khi chỉ `turn_source == "fallback"` — chỉ bỏ qua khi `session_id` rỗng hoặc `session_source == "fallback"`.
- `weakref.finalize` tự dọn cache khi in-memory `sqlite3.Connection` bị GC.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_turn_session_tracker.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `4/4` (`test_L1_turn_session_tracker.py`)
