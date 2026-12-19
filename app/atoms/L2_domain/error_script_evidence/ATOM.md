# ATOM: L2_domain/error_script_evidence

Status: IMPLEMENTED
Layer: L2_domain
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L2_error_script_evidence.py
Verified At: 2026-12-16 18:56 Asia/Saigon
Passed: cụm classifier/engine/terminal/budget/tích hợp/B1–B9/design `341 passed, 1 deselected` (0.8.37, ngoại tuyến, chưa rollout). Giữ IMPLEMENTED vì B10 bị loại khi đồng bộ version UI bắt buộc.

## Contract
`gateway_concurrency_limit` ở `code` chính xác của terminal SSE hoặc HTTP error envelope được nhận diện là relay `502/server_error` trước commit, kể cả khi không có type/status. Guard auth/quota/policy/invalid vẫn thắng; mã gần giống, type đơn lẻ, message trích dẫn và JSON trùng khóa không xác nhận relay. Bảng Error Script đã lưu (nhóm `5xx` hoặc custom rule khớp) quyết định hành động; không thêm retry/đổi key/leg riêng ngoài bảng.

`upstream_http2_stream_error` ở `code` chính xác của terminal SSE hoặc HTTP error envelope là lỗi relay `502/server_error`, cùng quy tắc với `upstream_stream_read_error`. Guard auth/quota/policy/invalid vẫn thắng. Không nhận mã gần giống, trích dẫn trong message hay `type` đơn lẻ. Trước commit, Error Script quyết định retry/next_key/next_leg/stop; sau commit và các giới hạn hiện hữu vẫn dừng.

`confirmed_subscription_quota(body)` yêu cầu mã chính xác `insufficient_quota`, `insufficient_balance`, `insufficient_funds` hoặc `payment_required` ở gốc, `error` hoặc `response.error`. Chấp nhận `permission_error` cùng mã quota trên HTTP 403 khi các mã, loại và trạng thái không mâu thuẫn. Không suy từ message, JSON trong message, mã gần giống hoặc JSON trùng khóa. Caller giữ ràng buộc subscription và trạng thái HTTP.

HTTP 503 có `code=API_KEY_AUTH_OVERLOADED` ở gốc, `error` hoặc `response.error` là `503/server_error` khi các trường có cấu trúc nhất quán. Không suy từ văn bản, mã gần giống, `type`, HTTP khác hay terminal SSE. Giữ ưu tiên từ chối nếu có bằng chứng mâu thuẫn. Error Script quyết định retry và chuyển tuyến trước commit.

`classify_evidence` trả `status=429`, `wire_code=openai_low_cache_paused` khi mã tạm dừng ở `code` hoặc `upstream_code` của gốc, `error` hoặc `response.error`. Nhận `permission_error` đi cùng mã chính xác trên HTTP 429, 502 và terminal SSE. Đọc thêm một lớp JSON lỗi nguyên vẹn trong `message` của `upstream_error`, `server_error` hoặc `error` thiếu mã và loại trên HTTP 429/502. Không chấp nhận JSON trùng khóa, mã gần giống hoặc trích dẫn tự do. Giữ ưu tiên cho bằng chứng từ chối mâu thuẫn.

P06: `confirmed_inactive(body)` chỉ xác nhận `code` đúng `USER_INACTIVE` ở gốc, `error` hoặc `response.error` khi không có mã, trạng thái hay loại lỗi mâu thuẫn. Không suy từ message, type hoặc JSON lỗi. Caller kiểm tra nguồn HTTP 401 hoặc terminal SSE.

`classify_evidence(body, *, http_status=0, message='', error_class='stream_error') -> ErrorEvidence` reads an HTTP error envelope or structured SSE terminal. The result carries canonical status, wire code and exact loop / transient relay flags. No body or secret is retained. `allow_rc11(status_code, body)` permits ordinary 400 recovery and excludes route loops.

Auth, quota, policy and genuine invalid request evidence win over transient labels. HTTP 400 loop classification requires exact `error.code=request_loop_detected`. Loop classification never searches free text or JSON embedded in messages. A generic invalid_request_error wrapper alone can accompany an exact loop. Unknown, malformed or contradictory 400 evidence stays non-retryable. No mutation, I/O or credential access.

`legacy_pool_mismatch(body_text: str) -> bool` retains narrow live handling for Responses-only account mismatch and encrypted content verification failures after denial checks. Buffered HTTP 400 requires structured evidence.

## Verification
`python.exe -m pytest tests/atoms/test_L2_error_script_evidence.py tests/integration/test_continuity_relay.py` runs synthetic requests and isolated SQLite. Focused run across seven atoms, integration, RC11 regression and architecture guard passed 189 tests in 52.52 s. B10 was deselected for the version build.
