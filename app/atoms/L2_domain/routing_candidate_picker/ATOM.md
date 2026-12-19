# ATOM: L2_domain/routing_candidate_picker

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_routing_candidate_picker.py
Verified At: 2026-12-17

## 1. Trách Nhiệm Nguyên Tử
Chọn chuỗi leg ứng viên (`select_candidate_legs`, `select_client_route`) theo `(client, request_type)` hoặc `template`, ưu tiên ổn định `requested_model`, đánh giá cổng AND theo từng leg (kể cả đồng bộ `_eligible_ignore_turn` với `get_mid_stream_cooldown_until` trong RAM để không phát nhầm `NH_TURN_LIMIT_CRED_SKIPPED` cho key đang burst cooldown), và phát log (`diagnostic_events` + JSONL `LOGGER`) cho cả `NH_GATE_BLOCKED_*`, `NH_TURN_LIMIT_BLOCKED` (`WARNING`) và `NH_TURN_LIMIT_CRED_SKIPPED` (`INFO`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `select_candidate_legs`, `select_client_route`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Client tắt trả `403` (`client_disabled`); thiếu assignment trả `422` (`unassigned_type`); mọi leg bị chặn trả `503` (`gate_blocked_all`), tách riêng thông điệp `"Mọi leg trong chuỗi đều đang tạm dừng"` (kèm `all_paused: True` trên `NH_GATE_BLOCKED_ALL`) khi toàn bộ chuỗi tạm dừng và `"Mọi leg trong chuỗi đều hết lượt prompt"` khi các leg active còn lại đều cạn lượt.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -v tests/atoms/test_L2_routing_candidate_picker.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `12/12` (`tests/atoms/test_L2_routing_candidate_picker.py`), 2026-12-17.
- Route-policy regressions: `29/29`; resolver/selector liên quan `94/94`; architecture guard `9/9` PASS, bỏ B10.
## Time-lock gate contract
- Resolve `cache_hit_guard` per client, root template, leg and hook in the current database namespace before picking credentials.
- Expanded occurrence locks are evaluated through `chain_hook_policy.evaluate_chain_leg_gate` before credential selection, using the same resolved `at_utc` as other gates. A denial has no credential mutation or cooldown.
- The decision carries `hook_time_locks` for simulation reevaluation; requested-model promotion preserves the bound occurrence.

## Requested-model ordering contract (BUG-09, 0.8.28)
- Thứ tự ưu tiên khi có `requested_model`: nhóm alias Antigravity khớp trước, rồi các leg có `model_id` khớp chính xác trong phần còn lại, cuối cùng là fallback; mỗi lần xuất hiện trong dây mở rộng chỉ nằm trong đúng một nhóm và thứ tự tương đối trong từng nhóm được giữ nguyên.
- Alias route policy chọn template và giữ nguyên thứ tự dây mở rộng kể cả khi trùng model thật của leg sau.
  Lịch policy và assignment mặc định vẫn sắp theo `requested_model`; `gemini-pro-orchestrator` vẫn được ưu tiên
  trong template đã chọn khi `unlock_orchestrator` bật. Default assignment phải tồn tại trước khi áp policy.
