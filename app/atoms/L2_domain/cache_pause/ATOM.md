# ATOM: L2_domain/cache_pause

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L2_cache_pause.py
Verified At: 2026-12-14 15:53 Asia/Saigon
Passed: `39/39` (offline only, no rollout)

## Hợp đồng

Nhận diện mã `openai_low_cache_paused` trong lỗi HTTP 429, 502 và terminal SSE qua `error_script_evidence`. Chỉ dùng `code` hoặc `upstream_code` có cấu trúc. Với `upstream_error`, `server_error` hoặc `error` thiếu mã và loại trên HTTP 429/502, cho phép thêm một lớp JSON nguyên vẹn trong `message` dài tối đa 65.536 ký tự. Không nhận lỗi xác thực, hết số dư, payload sai hay trạng thái mâu thuẫn làm tín hiệu tạm dừng.

`retry_after_seconds(response_headers, *, now=None)` đọc `Retry-After` theo số giây hoặc HTTP-date. Thời gian dương giới hạn 1–3600 giây. Trả `None` nếu thiếu hoặc không hợp lệ. `pause_seconds` dùng thêm giá trị dự phòng `NH_LOW_CACHE_PAUSE_S` mặc định 60. Error Script vẫn quyết định `stop`, `next_leg` và giới hạn lượt. Với tín hiệu tạm dừng, bỏ `retry`, `next_key` và không ghi thay đổi credential vào DB.

`record_pause(pid, cid, gen, headers, *, now=None)` và `pause_remaining(pid, cid, gen, *, now=None)` trả số giây còn lại cho từng bộ provider, credential và generation. Không rút ngắn thời hạn đã ghi. `acquire_probe(pid, cid, gen, *, now=None)` cho qua các key bình thường, khóa độc quyền một lần thử trong 60 giây sau khi hết hạn. `probe_success(pid, cid, gen)` chỉ gỡ khóa thử, không hủy lần tạm dừng mới. Lưu RAM của tiến trình tối đa 4096 mục. `clear_pause_state()` dùng cho kiểm thử.

## Kiểm chứng

`python -m pytest -q tests/atoms/test_L2_cache_pause.py` kiểm tra mã lỗi có cấu trúc, mẫu `permission_error`, các lớp bọc 502 và SSE, Error Script, giới hạn thời gian, 20 yêu cầu thử đồng thời, mở lại và phân tách generation. Chưa thử lưu lượng upstream thật hay nhiều tiến trình.
