# ATOM: L2_domain/stream_health_guard

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_stream_health_guard.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Nhận diện các lỗi nhất thời từ upstream relay / backend pool không đồng nhất (`is_upstream_relay_pool_error`) để phân loại về `5xx` (có thể retry / failover) thay vì dừng cứng `4xx`, đồng thời duy trì bộ đếm lỗi giữa luồng (mid-stream burst) có giới hạn dung lượng trên RAM (`max 4096` khóa `(leg_id, cred_id)`, thread-safe, zero SQLite/DDL) tuân thủ nguyên tắc **Cache-Safe là ưu tiên số 1**: không xoay hay hạ ưu tiên key sau 1–2 lỗi đơn lẻ, nới cửa sổ trượt lên `900s` (hứng 3 lần rớt long-stream nối tiếp) với progressive backoff (`45s -> 90s -> 180s`), và bảo vệ lịch sử rớt long-stream khỏi bị các tool-call `< 60s` thành công xóa trắng.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `DEFAULT_STREAM_BURST_WINDOW_S = 900.0`
  - `DEFAULT_STREAM_BURST_THRESHOLD = 3`
  - `DEFAULT_STREAM_BURST_COOLDOWN_S = 45.0`
  - `DEFAULT_STREAM_BURST_MAX_COOLDOWN_S = 180.0`
  - `DEFAULT_STREAM_RECOVERY_MIN_DURATION_S = 60.0`
  - `DEFAULT_STREAM_RECOVERY_SUCCESS_COUNT = 3`
  - `is_upstream_relay_pool_error(body_text: str) -> bool`
  - `record_mid_stream_failure(leg_id: str, cred_id: str, *, now: float | None = None, window_s: float = DEFAULT_STREAM_BURST_WINDOW_S, threshold: int = DEFAULT_STREAM_BURST_THRESHOLD, cooldown_s: float = DEFAULT_STREAM_BURST_COOLDOWN_S, max_cooldown_s: float = DEFAULT_STREAM_BURST_MAX_COOLDOWN_S) -> tuple[int, float]`
  - `record_mid_stream_success(leg_id: str, cred_id: str, *, duration_s: float | None = None, min_recovery_duration_s: float = DEFAULT_STREAM_RECOVERY_MIN_DURATION_S, recovery_successes: int = DEFAULT_STREAM_RECOVERY_SUCCESS_COUNT, now: float | None = None) -> None`
  - `get_mid_stream_cooldown_until(leg_id: str, cred_id: str, *, now: float | None = None) -> float`
  - `clear_stream_health_state() -> None`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `is_upstream_relay_pool_error` so khớp không phân biệt hoa thường cho các mẫu relay/pool (`this account only supports`, `requires responses for tool calls`, `unable to forward upstream stream`, `our servers are currently overloaded`, `upstream request failed`, `upstream_error`, và `encrypted content` kết hợp `could not be verified` hoặc `could not be decrypted`).
- Khóa `(leg_id, cred_id)` rỗng được bỏ qua an toàn (`(0, 0.0)` / `0.0` / no-op).
- Giới hạn tối đa `4096` mục trong RAM; loại bỏ mục cũ nhất khi đầy; tự cắt bỏ timestamp `< ts - window_s` và cooldown hết hạn `<= ts`.
- Khi `len(kept) >= threshold`, thời gian cooldown tăng lũy tiến `min(max_cooldown_s, cooldown_s * 2**(len(kept) - threshold))` (`45s -> 90s -> 180s`).
- `record_mid_stream_success`:
  - `duration_s is None` hoặc `duration_s >= 60.0s`: xóa sạch ngay cả lịch sử lỗi lẫn cooldown.
  - `duration_s < 60.0s` (tool-call ngắn): KHÔNG hủy cooldown đang chạy (`cd_until > ts`); khi chưa cooldown, `1–2` thành công ngắn giữ nguyên lịch sử rớt (tránh tool-call đơn lẻ xóa trí nhớ long-stream), nhưng `3` thành công ngắn liên tiếp (`recovery_successes=3`) xóa sạch lịch sử rớt để key khỏe mạnh không bị cooldown oan vì vài lỗi rời rạc trong `900s` (bảo toàn Prompt Cache).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_stream_health_guard.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `6/6` (`test_L2_stream_health_guard.py`) (`atom.py` `153` lines)
