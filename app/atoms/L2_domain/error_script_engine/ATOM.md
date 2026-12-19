# ATOM: L2_domain/error_script_engine

Status: IMPLEMENTED
Layer: L2_domain
Tx: none
CLI: none
Tool: set_error_script
Test File: tests/atoms/test_L2_error_script_engine.py
Verified At: 2026-12-16 19:55 Asia/Saigon
Passed: cụm hồi quy `200/200` (ngoại tuyến, gồm test atom và B1–B9/design; B10 loại khi đồng bộ version UI bắt buộc, chưa rollout)

## 1. Trách Nhiệm Nguyên Tử
Chuẩn hóa và hợp lệ hóa Error Script đa định dạng (`standard`, `persistent`, `fail_fast`, `custom`; UI dict `NhErrorScriptMap`, CLI list `[{on, action, times?, seconds?, then?}]`, và bước dạng chuỗi `"retry(1)"` / `"cooldown_key(15s)"`), phân loại lỗi upstream có thứ tự (bảo vệ key subscription qua `provider_quota_exhausted`), vận hành máy trạng thái con trỏ `ErrorScriptCursor` với giới hạn `6`/`24` và kiểm tra `key_generation`, đồng thời lọc bí mật khỏi thông điệp lỗi qua `L0/crypto_aead.redact_secrets`. Được gọi bởi `L2/routing_selector`, `L2/draft_ops_engine`, `L2/draft_verify_commit`, và `L3/upstream_http_executor`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - Constants: `MAX_ATTEMPTS_PER_LEG = 6`, `MAX_TOTAL_ATTEMPTS = 24`, `ERROR_CLASSES`, `STEP_ACTIONS`, `VALID_PRESETS`, `PRESET_SCRIPTS`
  - Exception: `ErrorScriptValidationError(ValueError)` (`http_status=400`, `cli_exit_code=2`, `code="INVALID_ERROR_SCRIPT"`)
  - Dataclasses (`frozen=True, slots=True`): `FailureClassification`, `KeyMutation`, `ErrorScriptCursor`, `ErrorScriptDecision`
  - `normalize_error_script(rules: Any, *, preset: str = "standard", base_script: Mapping[str, Any] | None = None, fill_missing: bool = True) -> dict[str, list[dict[str, Any]]]`
  - `validate_error_script(script: Mapping[str, Any]) -> tuple[list[str], list[str]]`
  - `is_insufficient_funds(body_text: str) -> bool`
  - `next_reset_ts(reset_day: int, *, now: float | None = None) -> float`
  - `classify_upstream_failure(*, status_code: int | None = None, body_text: str = "", exc: BaseException | None = None, stream_started: bool = False, is_timeout: bool = False, billing_mode: str = "topup", reset_day: int = 1, is_oauth: bool = False, now: float | None = None) -> FailureClassification`
  - `step_error_script(cursor: ErrorScriptCursor, classification: FailureClassification, script: Mapping[str, Sequence[Mapping[str, Any]]] | None, available_keys: Sequence[Any] = (), *, current_key_generation: int | None = None, now: float | None = None) -> ErrorScriptDecision`
  - `sanitize_error_message(message: str | BaseException | None, *, known_secrets: Iterable[str] = (), max_length: int = 2000) -> str`

## 3. Bất Biến & Các Trường Hợp Lỗi
- HTTP `403 client_not_allowed` trước SSE đi qua bảng `4xx` hoặc custom rule như direct/JSON. Guard không ép `next_leg`/`stop`; `force_stop` có sẵn và giới hạn vẫn thắng. Terminal SSE, 401 mơ hồ và 403 khác giữ guard hiện hữu.
- HTTP `404/405` trước commit phải giữ quyền điều khiển của nhóm `4xx` và custom rules; guard không tự thay bằng `stop` hoặc `next_leg`. Giữ các giới hạn thời gian/lượt gửi và chốt sau commit.
- BUG-05: HTTP 403 chỉ giữ `provider_quota_exhausted`, hạn reset và `force_next_leg` khi mã quota có cấu trúc nhất quán. Không suy từ message/trích dẫn; giữ `force_stop`, giới hạn, 401 mơ hồ và các bằng chứng denial mâu thuẫn.
- Với `failure_kind=openai_low_cache_paused`, giữ quy tắc `429` của leg và custom rule đã khớp. Không thử lại credential vừa bị tạm dừng, không khóa chết key và không ghi cooldown vào SQLite. Caller ghi thời hạn vào `cache_pause` theo generation. Giữ trần lượt gửi và lệnh dừng của script.
- P06: `guard_stream_failure` giữ nguyên script của leg. Chỉ 401 upstream xác nhận `USER_INACTIVE` được đi theo `key_exhausted`. Dừng khi 401 mơ hồ, từ chối payload/policy, terminal chưa rõ hoặc chạm giới hạn. Tôn trọng 429, quota provider, turn limit, loop và relay đã phân loại. Không cho custom rule phạt key khi bắt buộc đổi leg trong hồ sơ mới.
- A route loop always skips custom rules, retries, credential mutations and key rotation. The global cap may still force stop.
- `normalize_error_script`: giữ nguyên lớp rỗng tường minh (ví dụ `{"5xx": []}`) để `validate_error_script` bắt lỗi; từ chối tên lớp lỗi, action hoặc JSON không hợp lệ bằng `ErrorScriptValidationError`.
- `validate_error_script(script) -> (errors, warnings)`: bắt buộc đủ 6 lớp không rỗng; bước cuối phải là `next_leg` hoặc `stop`; `mark_key_dead` không được đứng cuối và phải theo sau bởi `next_key`/`next_leg`/`stop`; `stream_error` chứa `retry` phát sinh warning.
- `classify_upstream_failure`: thứ tự ưu tiên `stream_started` (`stream_error`, `force_stop=True`) -> timeout (`timeout`) -> `402`/`401`/`403` (subscription + `402`/hết tiền -> `provider_quota_exhausted` kèm `next_reset_ts(reset_day)` và `force_next_leg=True`, không đánh dấu key dead; topup + `402`/hết tiền -> `key_exhausted`; `401`/`403` khác -> `credential_failure`) -> `429` -> `4xx` (`is_client_4xx=True`) -> `5xx`/lỗi mạng.
- `step_error_script`: kiểm tra `current_key_generation != cursor.attempt_key_generation` trước mọi đột biến trạng thái key (`skipped_stale_generation=True`); bỏ qua `custom_rules` với `ssrf_blocked`, `turn_limit`, và `provider_quota_exhausted`; ánh xạ `mark_key_dead` trên OAuth sang `reauth_required`; reset `key_retry_count = 0` khi `next_key`; cưỡng chế trần `MAX_ATTEMPTS_PER_LEG = 6` (`next_leg`) và `MAX_TOTAL_ATTEMPTS = 24` (`stop`).
- `sanitize_error_message`: chuyển đổi an toàn `None`/`BaseException`/giá trị bất kỳ thành `str`, ủy quyền `redact_secrets` xóa toàn bộ token/key, cắt độ dài an toàn nếu `max_length > 0`.

## 4. Kết Quả Kiểm Chứng
- `0.8.38`: guard giữ quyền quyết định của nhóm4xx/custom cho HTTP403 `client_not_allowed` trước SSE; force_stop/limited vẫn thắng, terminal SSE giữ dừng. Cụm hồi quy `200 passed,1 deselected in38.67s`; [biên nhận RED/GREEN và giới hạn](../../../../docs/investigations/cases/INV-20261216-007-xing8-client-not-allowed.md).
- `0.8.34`: HTTP `404/405` trước SSE đi tới kịch bản của leg trong guard; test riêng xác nhận nhóm `4xx` và custom rule đều chọn `next_key`. RED → GREEN như [hồ sơ điều tra](../../../../docs/investigations/cases/INV-20261216-001-cflai-404-next-leg.md). Cụm caller và B1–B9 đạt `175 passed, 1 deselected`; B10 loại do đồng bộ version bắt buộc, chưa ghi APPROVED trên cây dirty.
- Command: `python.exe -m pytest -v tests/atoms/test_L2_error_script_engine.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Historical result before continuity work was `8/8`.
