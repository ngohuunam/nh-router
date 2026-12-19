# ATOM: L2_domain/draft_ops_route_policy

Status: APPROVED
Layer: L2_domain
Tx: owner
CLI: nhctl draft route-policy
Tool: set_route_policy (draft op)
Test File: tests/atoms/test_L2_draft_ops_route_policy.py
Verified At: 2026-12-17 09:05 (Asia/Saigon)

## 1. Trách nhiệm

Thay danh sách rule định tuyến cho một ô `(client_id, request_type)` trong bản nháp đang mở.

## 2. Hợp đồng

- `set_route_policy(conn, ctx, draft_id, *, client_id=None, client=None, request_type=None, type=None, policies, policy, now=None)` nhận đúng một trong `policies` (list) và `policy` (object).
- Rule nhận `template_id` hoặc `template`. Tham chiếu client/template được lưu dưới ID chuẩn. Các trường tùy chọn mặc định `model_aliases=[]`, `time_windows=[]`, `priority=0`, `enabled=true`.
- Lưu `client_route_policies` theo dạng `{client_id: {request_type: [policy]}}`; `policies=[]` xóa rule của ô đó, giữ nguyên các ô khác.
- Trả `draft_id`, `draft_revision`, `client_id`, `request_type` và `policies` chuẩn hóa.

## 3. Bất biến

- Dùng quyền `DRAFT_WRITE`, kiểm tra chủ sở hữu và trạng thái draft theo cơ chế hiện có. Không sửa cấu hình live.
- Dùng cùng bộ kiểm tra policy với bộ chọn tuyến. Ô có rule phải gán dây mặc định; rule không thay được assignment bắt buộc của `TEXT_TOOL`.
- Kiểm tra định danh nội bộ để không chuyển rule sang client mới tái sử dụng ID. Không trả định danh này cho caller.
- Client đang tắt vẫn sửa được policy; client đã stage xóa bị từ chối. Draft cũ thiếu key policy kế thừa policy live trước khi thay một ô.
- Dữ liệu không hợp lệ không làm tăng revision hoặc ghi op.

## 4. Kiểm chứng

- RED: 18 ca thất bại trước triển khai (op chưa được dispatch và validator chưa đọc route policy).
- Command: `python -m pytest -q tests/atoms/test_L2_draft_ops_route_policy.py tests/atoms/test_L2_draft_ops_engine.py tests/atoms/test_L2_draft_validator.py tests/atoms/test_L2_draft_diff_engine.py --tb=short`
- Passed: `22/22` (`test_L2_draft_ops_route_policy.py`), toàn cụm `39 passed`.
- Guard: `python -m pytest -q tests/atoms/test_arch_guard.py -k 'not test_b10_ui_untouched' --tb=short` → `9 passed, 1 deselected`; `atom.py` 93 dòng, tối đa 132 cột.
- Phủ thay/xóa một ô, alias đầu vào, tham chiếu, điều kiện giờ, fallback, quyền/chủ sở hữu, client mới/tái sử dụng ID, client stage xóa, draft cũ và diff điều kiện.
