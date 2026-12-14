# ATOM: L4b_http/http_proxy_heartbeat

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_proxy_heartbeat.py
Verified At: 2026-12-14

## 1. Trách nhiệm
Gửi comment SSE trong khi bridge chờ kết quả đầu tiên, chỉ ở đường streaming đã bật heartbeat.

## 2. Hợp đồng
`HeartbeatResponse` nhận factory tạo tác vụ bridge, protocol, headers và `RequestBudget`. Sau một chu kỳ `heartbeat_s` vẫn chờ kết quả, gửi headers SSE 200 rồi comment `: keepalive` trực tiếp xuống client ngoài translator, shield và buffer. Nếu kết quả đã chốt, dừng heartbeat kể cả trong lúc lưu log. Một watcher giữ quyền đọc ASGI duy nhất.

## 3. Bất biến
Sau heartbeat, `openai_low_cache_paused` giữ mã gốc và số giây `retry_after` trong một lỗi SSE duy nhất. Trước heartbeat, giữ 429 và header HTTP `Retry-After`.
Không retry tại HTTP, không phát nội dung hoặc completion giả. Khi lỗi sau headers dùng duy nhất một terminal đúng protocol. Chờ cleanup của upstream và đóng iterator kể cả khi send lỗi, bị hủy hoặc client ngắt kết nối.

P08 ghi nhận mốc headers khi ASGI gửi thành công `http.response.start`. Kiểm tra lại trạng thái bridge sau lần gửi này. Nếu bridge đã chốt kết quả trong lúc chờ, bỏ comment chưa gửi và chỉ chuyển tiếp nội dung hoặc lỗi SSE. Giữ nguyên hạn nội dung đầu và hạn tổng.

## 4. Kiểm chứng
- Passed: `11/11` (2026-12-14), 87 dòng. RED tái hiện comment thừa khi bridge đã chốt trong lúc gửi headers. GREEN kiểm tra thêm trường hợp ngắt giữa lần gửi comment đầu tiên, ghi nhận headers nhưng chưa đếm heartbeat.
- P08 đạt `8/8` ca trong `tests/integration/test_unified_recovery_http.py` với ASGI, MockTransport và SQLite tạm. Bao phủ retry thành công ở cả hai chế độ, lỗi 401/504 sau heartbeat, ngắt trong lúc đọc hoặc chờ retry khi bật và tắt heartbeat. Chưa thử trên mạng live.
- Passed: `9/9` (2026-12-13), 86 dòng. `C:/Python314/python.exe -m pytest -q tests/atoms/test_L4b_http_proxy_heartbeat.py`. Bốn giao thức giữ `upstream_code`, mỗi lỗi sau headers chỉ một terminal. Bao phủ chờ log, hủy, send lỗi và deadline. Guard B1–B9 PASS.
- Thử riêng bằng `httpx.MockTransport` với OpenAI Python 1.12.0 và Anthropic Python 0.84.0. Hai comment liên tiếp chưa tạo sự kiện SDK. Delta thật tạo kết quả đầu tiên. Chưa xác nhận timeout của client hoặc mạng live.
