# ATOM: L2_domain/model_check_plan

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_model_check_plan.py
Verified At: 2026-12-22

## 1. Trách Nhiệm Nguyên Tử
Dựng snapshot target bất biến, không chứa secret, cho kiểm tra model một leg hoặc từng occurrence trong dây từ effective live/draft view đã được caller xác thực. Không đọc DB, gọi mạng, listing model hoặc mutation.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `ModelCheckTarget`: metadata nguồn/revision, occurrence path, provider/leg/model/protocol, credential identity an toàn, entity/key revisions, hook context, status và skip reason.
- `ModelCheckPlan`: scope, source, revision, draft ID, immutable targets, blocked/errors.
- `plan_model_check(snapshot, *, scope, target_id, source, revision, draft_id=None, include_disabled=False, now_ts, mid_stream_cooldowns=None) -> ModelCheckPlan`.
- Snapshot là effective mapping `providers_by_id`, `legs_by_id`, `templates_by_id`; draft đã được overlay trước khi gọi. Snapshot đầu vào không bị sửa.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Source chỉ là `live` hoặc `draft`; draft bắt buộc có ID. Mọi target giữ model hiệu lực từ đúng snapshot và metadata revision.
- Chọn credential đầu tiên đủ điều kiện theo `(sort_order, credential ID)` trong status `active`, không cooldown (cả snapshot và `mid_stream_cooldowns` được truyền từ caller) và OAuth chưa hết hạn; planner thuần không đọc state RAM toàn cục. Không fallback sau khi bắt đầu probe. Chỉ `provider.extra.auth_optional is True` cho phép target không key.
- Không bao giờ copy secret/ciphertext, raw headers hoặc credential fingerprint vào target. Target và hook/header snapshot là frozen.
- Disabled provider/leg/occurrence và thiếu eligible credential được giữ thành item skipped; `include_disabled=True` chỉ bỏ qua skip cho provider/leg/occurrence tắt, không bỏ qua dead/cooldown/expired credential.
- Chain expansion giữ occurrence order, duplicates, subchain và hook context. Missing template/leg, cycle, cấu trúc item sai hoặc depth >16 chặn toàn plan trước khi có target runnable.
- Chain scope không gọi model listing, không gửi generation, không ghi cấu hình hay health.
- Input scope/ID/source sai ném `ValueError`; target không thấy ném `LookupError`.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -q tests/atoms/test_L2_model_check_plan.py tests/atoms/test_L2_chain_expander.py tests/atoms/test_L2_draft_validator.py tests/atoms/test_arch_guard.py tests/integration/test_studio_model_change.py -k "not test_b10_ui_untouched"`
- Passed: `53 passed, 1 deselected` (2026-12-22).
- Chưa verify: upstream listing/generation và actual send; thuộc pha sau.
