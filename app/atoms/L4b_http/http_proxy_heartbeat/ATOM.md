# ATOM: L4b_http/http_proxy_heartbeat

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_proxy_heartbeat.py
Verified At: 2026-12-13

## 1. Trách nhiệm
Gửi comment SSE trong khi bridge chờ kết quả đầu tiên, chỉ ở đường streaming đã bật heartbeat.

## 2. Hợp đồng
`HeartbeatResponse` nhận factory tạo tác vụ bridge, protocol, headers và `RequestBudget`. Sau một chu kỳ `heartbeat_s` vẫn chờ kết quả, gửi headers SSE 200 rồi comment `: keepalive` trực tiếp xuống client ngoài translator, shield và buffer. Nếu kết quả đã chốt, dừng heartbeat kể cả trong lúc lưu log. Một watcher giữ quyền đọc ASGI duy nhất.

## 3. Bất biến
Không retry tại HTTP, không phát nội dung hoặc completion giả. Khi lỗi sau headers dùng duy nhất một terminal đúng protocol. Chờ cleanup của upstream và đóng iterator kể cả khi send lỗi, bị hủy hoặc client ngắt kết nối.

## 4. Kiểm chứng
- Passed: `9/9` (2026-12-13), 86 dòng. `C:/Python314/python.exe -m pytest -q tests/atoms/test_L4b_http_proxy_heartbeat.py`. Bốn giao thức giữ `upstream_code`, mỗi lỗi sau headers chỉ một terminal. Bao phủ chờ log, hủy, send lỗi và deadline. Guard B1–B9 PASS.
- Thử riêng bằng `httpx.MockTransport` với OpenAI Python 1.12.0 và Anthropic Python 0.84.0. Hai comment liên tiếp chưa tạo sự kiện SDK. Delta thật tạo kết quả đầu tiên. Chưa xác nhận timeout của client hoặc mạng live.
