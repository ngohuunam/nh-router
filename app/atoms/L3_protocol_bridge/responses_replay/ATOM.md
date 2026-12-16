# L3_protocol_bridge/responses_replay

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_responses_replay.py
Verified At: 2026-12-16 Asia/Saigon
Passed: `57/57` là mốc cũ; bước 5 đạt `382 passed, 1 deselected` ở cụm liên quan; bước 7 trên `d07b114` (`0.8.34`) đạt `2840 passed, 1 deselected`, gồm test atom và B1–B9; B10 riêng `1 passed`. Bước 8 đối chiếu `171d8d9` (`0.8.35`): source/test atom không đổi từ `d07b114`; không chạy lại full suite. `atom.py` hiện 184 dòng.

## Hợp đồng

`compatible_payload(payload: Mapping[str, Any], *, resume_interrupted: bool = False, drop_ciphertext: bool = False) -> tuple[dict[str, Any] | None, str]` kiểm tra bản gốc trước khi dịch Responses sang Responses cho issuer mới. Hàm thuần, không quyết định chuyển tuyến hay mở khóa. Caller chịu trách nhiệm về opt-in, giao thức, ngân sách, issuer và sidecar.

- Thành công trả bản sao sâu và `compatible`. Bỏ reasoning mã hóa không chứa nội dung hiển thị và `id` của item. Giữ nguyên `call_id`, thứ tự lịch sử, công cụ, tham số, kết quả, hướng dẫn và khóa cache. `include` vẫn có thể yêu cầu mã hóa mới.
- SDK có thể bỏ reasoning thiếu ciphertext, kể cả `summary`; validator mặc định vẫn chặn thiếu ciphertext bằng `invalid_history` trước khi dịch. Với reasoning có ciphertext và summary hợp lệ, khi còn đủ lượt user cùng phản hồi assistant/cặp công cụ hoặc thỏa `resume_interrupted`, cho phép bỏ item đó và trả `compatible_without_summary`. Không chuyển summary thành nội dung assistant. `compaction` bị từ chối bằng `opaque_history`.
- Bản vá 0.8.32: với `drop_ciphertext=True` (mặc định `False`, giữ nguyên hành vi caller cũ), item `reasoning` thiếu `encrypted_content` không còn trả `invalid_history` mà bị bỏ khỏi history và đặt `omitted_summary = needs_response = True` như đường summary hợp lệ; có ít nhất một item bị bỏ vì thiếu ciphertext thì trả `cold_resume`. Chỉ điều kiện này được nới: `summary` sai dạng, khóa lạ/`content`, `status != completed` và mọi kiểm tra ngoài reasoning giữ nguyên mã lỗi. Caller chỉ gọi chế độ hạ cấp khi client thuộc danh sách fallback tường minh.
- Từ chối trả `None` và mã cố định. `stateful_reference` cho tham chiếu trạng thái, `opaque_history` cho dạng chưa hỗ trợ, `invalid_history` cho cấu trúc lỗi, `invalid_tool_history` cho quan hệ call/output sai, `missing_history` nếu thiếu đầu vào người dùng và `unsupported_summary` nếu không đủ điều kiện bỏ tóm tắt.
- Không gọi `build_recovery_request` vì SDK dùng API này cho lỗi HTTP 400 và có thể xóa sidecar. Khi dựng lại request, caller sử dụng bản sao với `sidecar=None` để không nạp lại ciphertext hoặc item ID.

## Phạm vi

Cho `cli-dsh` đã bật replay, chấp nhận summary chuẩn của lượt gián đoạn khi còn tin nhắn user và yêu cầu tiếp theo hoặc kết quả công cụ đầy đủ trước summary cuối. Giữ nguyên nội dung hiển thị và kiểm tra toàn bộ lịch sử. Mặc định vẫn kiểm tra nghiêm ngặt cho caller khác.

Chỉ nhận lịch sử dạng mảng có user. Chấp nhận tin nhắn văn bản, ảnh qua `image_url` và tệp gửi kèm qua `file_data`, với những thuộc tính mà SDK giữ được. Từ chối tham chiếu tệp từ xa qua `file_id`, công cụ native, dạng item chưa hỗ trợ, cặp công cụ thiếu hoặc trùng và `call_id` trùng với ID item. Chấp nhận nhiều lời gọi song song và kết quả khác thứ tự. Không thay đổi các trường hợp cùng issuer.

Nếu `previous_response_id` hoặc `conversation` có giá trị, không thể chứng minh các lượt phụ thuộc đã có đầy đủ nên từ chối. Nếu giá trị là `null`, bỏ khóa trên bản sao. Giữ nguyên kiểm tra stateless ở đầu vào.

## Kiểm chứng

Kết quả mới của bản vá `0.8.32–0.8.33` và integration nằm trong [bàn giao bước 5–7](../../../../docs/backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md). Kiểm chứng dưới đây là baseline lịch sử trước vòng đời replay hiện hành; không dùng giới hạn của baseline để phủ nhận các kết quả bước 5–7. Toàn bộ bằng chứng vẫn là ngoại tuyến, chưa có upstream/client receipt thật.

`python -m pytest -q tests/atoms/test_L3_responses_replay.py tests/atoms/test_L3_issuer_fence.py tests/atoms/test_arch_guard.py` cùng 5 ca tích hợp của `test_continuity_protocol.py` kiểm tra issuer và sidecar cũ đạt 87/87 trên bản sao tạm từ `2b8542d` chỉ thêm hai atom và test tương ứng. Bộ test ban đầu báo thiếu `compatible_payload`. Sau khi hoàn thiện, SDK `protocol_bridge` 1.0.0 đã cài xác nhận alias, lịch sử công cụ và cache trong yêu cầu đã dịch, đồng thời xác nhận SDK bỏ reasoning thiếu ciphertext. Chưa kiểm chứng với upstream thật hoặc vòng đời chuyển tuyến mới tại executor.
