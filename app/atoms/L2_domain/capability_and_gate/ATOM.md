# ATOM: L2_domain/capability_and_gate

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_capability_and_gate.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Đánh giá cổng AND-gate 7 bước cho một `leg` (hỗ trợ đồng nhất cả `SnapshotProvider`/`SnapshotLeg`/`SnapshotCredential` và `Mapping` dict từ `repo_catalog_clients` / draft override) dựa trên `RequestProfile` và thời điểm UTC, đồng thời kiểm tra khớp khung giờ (`match_time_window`), chồng chéo khung giờ chuẩn hóa UTC (`windows_overlap`) và hợp lệ hóa danh sách khung giờ (`validate_time_windows`). Được gọi bởi `L2/routing_selector`, `L2/billing_and_cost`, `L2/draft_verify_commit`, và `L3/outbound_translator`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `CAPABILITY_KEYS: tuple[str, ...] = ("TEXT", "TOOL", "VISION", "IMAGE", "VIDEO")`
  - `PAUSED_GATE_REASONS: frozenset[str] = frozenset({"Leg đang tắt trên dây này", "Leg/Provider đang tạm dừng"})`
  - `DEFAULT_SHORT_COOLDOWN_WAIT_S: float = 15.0`
  - `DEFAULT_TZ_OFFSET: float = 7.0`
  - `@dataclass(frozen=True, slots=True) class GateResult(allowed: bool, reason: str = "", price_modifier: float = 1.0, matched_window: str | None = None, matched_window_id: str | None = None, matched_window_label: str | None = None)`
  - `GateDecision = GateResult` (alias tương thích ngược)
  - `is_paused_gate_reason(reason: str | None) -> bool` — nhận diện 2 lý do tạm dừng/tắt cấu hình tĩnh để `_run_route` bỏ qua lặng lẽ và `simulate()` gắn nhãn `skipped`
  - `evaluate_leg_gate(leg: SnapshotLeg | Mapping[str, Any], provider: SnapshotProvider | Mapping[str, Any] | None, profile: RequestProfile | Mapping[str, Any], at_utc: datetime | float | int | None = None, *, short_cooldown_wait_s: float = DEFAULT_SHORT_COOLDOWN_WAIT_S) -> GateResult`
  - `has_usable_credential(leg: SnapshotLeg | Mapping[str, Any], *, now_ts: float | None = None, short_cooldown_wait_s: float = DEFAULT_SHORT_COOLDOWN_WAIT_S) -> bool`
  - `match_time_window(time_windows: Sequence[Mapping[str, Any]], at_utc: datetime | float | int | None = None) -> Mapping[str, Any] | None`
  - `windows_overlap(windows: Sequence[Mapping[str, Any]]) -> bool`
  - `validate_time_windows(windows: Sequence[Mapping[str, Any]]) -> list[str]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- 7 bước đánh giá tuần tự short-circuit:
  1. `provider is None` hoặc `provider.status != "active"` hoặc `not leg.enabled` -> `reason="Leg/Provider đang tạm dừng"`.
  2. `provider.billing_mode == "subscription"` và `quota_exhausted_until > now_ts` -> `reason="Hết quota subscription tới ngày reset"`.
  3. Không có credential khả dụng (`active`, hoặc `cooldown` với `cooldown_until <= now_ts` hoặc `cooldown_until - now_ts <= short_cooldown_wait_s`; bỏ qua `dead`/`reauth_required`) -> `reason="Không có key/OAuth khả dụng"`.
  4. Kiểm tra **duy nhất** `legs.capabilities` (tuyệt đối không đọc `protocol_capabilities`) theo thứ tự xác định `CAPABILITY_KEYS`: thiếu key hoặc `supported is False` -> `f"Không có {cap}"`; `mode == "block"` -> `f"{cap} Block"`.
  5. `estimated_context_tokens > allow_context_up_to` -> `f"Context {tokens} > {allow_up_to}"` (`{tokens}` bắt buộc là số nguyên đầu tiên trong chuỗi).
  6. `requested_max_output is not None and requested_max_output > allow_output_up_to` -> `f"Max output {out} > {allow_output_up_to}"` (bảo toàn `0` vs `None`).
  7. `time_windows`: `DEFAULT_TZ_OFFSET = 7.0` chỉ khi `tz_offset is None` (bảo toàn `0`), hỗ trợ giờ lẻ và khung giờ qua đêm (`start_hour > end_hour`). `mode == "block"` -> `f"Khung giờ {label} Block"`; `mode == "allow"` -> `price_modifier = float(modifier)`; không khớp khung nào -> `price_modifier = 1.0`.
- `windows_overlap`: quy đổi về vòng tròn UTC `[0, 24)` dạng nửa mở `[a, b)` nên hai khung giờ kề nhau (`[8, 12)` và `[12, 17)`, hoặc `[22, 6)` và `[6, 22)`) không chồng chéo, và bắt được chồng chéo xuyên múi giờ (`tz_offset` khác nhau).
- `validate_time_windows`: kiểm tra `0 <= start_hour < 24`, `0 <= end_hour <= 24`, `start_hour != end_hour`, `tz_offset` trong `[-12, 14]`, `mode in {"allow", "block"}`, `modifier >= 0`, và `not windows_overlap(windows)`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_capability_and_gate.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `13/13` (`test_L2_capability_and_gate.py`) (`atom.py` `160` lines)
- Chưa verify: Tích hợp runtime với `L2/routing_selector`, `L2/draft_verify_commit`, `L3/outbound_translator` (kiểm chứng ở các pha sau).
