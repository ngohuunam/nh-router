# ATOM: L4b_http/http_proxy_response

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_proxy_response.py
Verified At: 2026-12-13

## 1. Trách nhiệm
Ánh xạ kết quả bridge sang response HTTP, giữ nguyên status khi chưa gửi headers.

## 2. Hợp đồng
`proxy_response(result, headers, budget)` tạo JSONResponse hoặc response SSE có giám sát disconnect. `monitor_send` giới hạn thời gian ghi theo `hard_end` khi bật policy. `bridge_failure` ánh xạ lỗi database sang 503, ngoại lệ khác sang 500. `stream_protocol(path, payload)` xác định protocol hỗ trợ streaming theo L3. `read_proxy_body(request, max_bytes, budget)` giới hạn thời gian và dung lượng khi đọc.

## 3. Bất biến
Không sửa payload. Không chuyển media và Gemini generateContent thành SSE. Giữ `x-request-id`, `x-trace-id`, bỏ hop-by-hop headers. Đóng iterator sau send lỗi và disconnect, kể cả ASGI 2.4.

## 4. Kiểm chứng
- Passed: `10/10` (2026-12-13), 111 dòng. `C:/Python314/python.exe -m pytest -q tests/atoms/test_L4b_http_proxy_response.py` bao phủ protocol, ASGI 2.4 và backpressure khi gửi JSON/SSE. Guard B1–B9 PASS. Chưa kiểm chứng socket live.
