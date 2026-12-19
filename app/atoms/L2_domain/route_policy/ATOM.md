# ATOM: L2_domain/route_policy

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_route_policy.py
Verified At: 2026-12-17

## 1. Trách Nhiệm Nguyên Tử

Phân giải policy chọn template theo client, loại request, model alias và cửa sổ giờ cố định UTC offset.

## 2. Hợp Đồng Đầu Vào / Đầu Ra

- `resolve_policy_template(source, client_id, request_type, requested_model, at_utc)` trả về `template_id | None`.
- `validate_route_policies(policies, client_assignments, template_ids)` trả về danh sách lỗi, không sửa input.
- `is_policy_alias_match(...)` phân biệt alias chọn dây với lịch chọn dây để selector giữ thứ tự.
- `iter_route_model_aliases(route_policies, client_id, template_ids)` liệt kê alias hợp lệ, bật và không trùng.
- Policy có các trường `template_id`, `model_aliases`, `time_windows`, `priority`, `enabled`; field lạ bị từ chối.

## 3. Bất Biến & Các Trường Hợp Lỗi

- Model request được chuẩn hóa bằng `strip().casefold()` trước khi so alias chính xác,
  ưu tiên trước time window và theo `priority` giảm dần.
- Rule time window `block` bị bỏ qua; rule `allow` khớp được chọn theo `priority` giảm dần.
- Rule phải khai báo ít nhất một alias hoặc time window; rule `enabled: false` không được chọn.
- Template không tồn tại, client/type không hợp lệ, alias rỗng/trùng, priority không phải số nguyên không âm,
  hoặc time window không hợp lệ đều là lỗi validation.
- Không có policy hoặc policy không khớp trả `None`, để selector dùng client assignment cố định.
- Mỗi slot policy phải có default assignment cùng request type và template mặc định tồn tại.
- Cửa sổ giờ là lịch hằng ngày theo UTC offset cố định, nửa kín `[start_hour, end_hour)`, hỗ trợ qua nửa đêm.

## 4. Kết Quả Kiểm Chứng

- RED: lần chạy đầu lỗi import `iter_route_model_aliases` chưa được triển khai.
- Command: `python -m pytest -q tests/atoms/test_L2_route_policy.py`
- Passed: `31/31`, 2026-12-17.
- Resolver/selector liên quan và regression mô phỏng CLI/HTTP: `107/107` PASS;
  architecture guard: `9/9` PASS, bỏ `test_b10_ui_untouched`.
- Regression chuẩn hóa model: `5` ca RED trước sửa, GREEN sau `strip().casefold()` ở resolver và kiểm tra alias;
  alias có khoảng trắng hoặc tab/xuống dòng vẫn giữ thứ tự dây, kể cả trùng model leg phía sau.
