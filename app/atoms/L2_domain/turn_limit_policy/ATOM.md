# ATOM: L2_domain/turn_limit_policy

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_turn_limit_policy.py
Verified At: 2026-11-25 19:50

## 1. Trách Nhiệm Nguyên Tử
Đánh giá giới hạn lượt theo prompt/phiên ở 3 cấp (`Provider`, `Leg`, `Credential`) cho Cổng AND theo `turn_limit_scope` (`"turn"` / `"session"`), kiểm tra `is_leg_stop_on_turn_limit` từ `error_script["turn_limit"]`, lọc credential khả dụng theo lượt/phiên, nhận diện lỗi vượt lượt (Reactive), và suy ra `(entity_level, entity_id, limit_scope)` không phạt cooldown toàn cục.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `DEFAULT_TURN_LIMIT_MARKERS: tuple[str, ...]`
  - `is_turn_limit_error`, `parse_sim_failure`, `with_reactive_exhaust`
  - `evaluate_turn_limit_gate(leg, provider, turn_usage) -> tuple[bool, str]`
  - `is_credential_turn_usable(cred, leg_id, turn_usage) -> bool`
  - `resolve_reactive_exhaust_target(provider, leg, cred) -> tuple[Literal["provider", "leg", "credential"], str, Literal["turn", "session"]]`
  - `resolve_reactive_exhaust_scope(provider, leg, cred)` (giữ tương thích cho M3)
  - `classify_turn_limit_gate_reason(reason: str) -> str`
  - `is_leg_stop_on_turn_limit(leg) -> bool`, `is_template_stop_on_turn_limit(template) -> bool`, `build_turn_limit_400_payload(...)`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `is_turn_limit_error` chỉ khớp trên `status_code in (None, 0, 400, 403, 429)` với body khác rỗng; regex bắt đầu bằng `re:` lỗi cú pháp được bỏ qua an toàn. Khi `sse_terminal=True`, status 502 được phép; chỉ nhận `session_turn_limit_exceeded` trong mapping terminal nhất quán, không nhận JSON trùng khóa hoặc mã nằm trong văn bản thường. Nhánh SSE không dùng regex custom.
- Thứ tự suy cấp Reactive: (1) `provider` nếu có `allow_requests_per_turn`, (2) `leg` nếu chỉ Leg có, (3) `credential` trong các trường hợp còn lại.
- `classify_turn_limit_gate_reason` nhận diện cả `"hết lượt prompt"`, `"hết lượt phiên"`, và `"prompt turn limit"`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_turn_limit_policy.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `11/11` (`test_L2_turn_limit_policy.py`) + `11/11` (`test_arch_guard.py`) = `22/22` PASS (2026-12-15, BUG-06); `atom.py` `≤250` dòng. Giữ `APPROVED` cho hợp đồng đã kiểm; regression SSE có thêm các ca đối chứng trong test này.
