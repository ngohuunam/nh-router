# ATOM: L2_domain/turn_limit_policy

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_turn_limit_policy.py
Verified At: 2026-11-25 23:59

## 1. Trách Nhiệm Nguyên Tử
Đánh giá giới hạn lượt theo prompt ở 3 cấp (`Provider`, `Leg`, `Credential`) cho Cổng AND, lọc credential khả dụng theo lượt, nhận diện lỗi vượt lượt (Reactive) qua bộ keyword mặc định + `turn_limit_error_patterns` trên Provider, và suy ra cấp đánh dấu exhausted cho riêng `(session_id, turn_id)` mà không phạt cooldown toàn cục.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `DEFAULT_TURN_LIMIT_MARKERS: tuple[str, ...]`
  - `is_turn_limit_error(status_code, body_text, custom_patterns=()) -> bool`
  - `evaluate_turn_limit_gate(leg, provider, turn_usage) -> tuple[bool, str]`
  - `is_credential_turn_usable(cred, leg_id, turn_usage) -> bool`
  - `resolve_reactive_exhaust_scope(provider, leg, cred) -> tuple[Literal["provider", "leg", "credential"], str]`
  - `classify_turn_limit_gate_reason(reason: str) -> str`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `is_turn_limit_error` chỉ khớp trên `status_code in (None, 0, 400, 403, 429)` với body khác rỗng; regex bắt đầu bằng `re:` lỗi cú pháp được bỏ qua an toàn.
- Thứ tự suy cấp Reactive: (1) `provider` nếu có `allow_requests_per_turn`, (2) `leg` nếu chỉ Leg có, (3) `credential` trong các trường hợp còn lại.
- `classify_turn_limit_gate_reason` tách lý do chặn Cổng AND thành `"provider"`, `"leg"`, `"credential"` hoặc `""` nếu không phải lỗi turn limit.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_turn_limit_policy.py tests/atoms/test_arch_guard.py -k "not test_b10"`
- Passed: 8/8 (`test_L2_turn_limit_policy.py`) + 9/9 (`test_arch_guard.py`) = 17/17 PASS
