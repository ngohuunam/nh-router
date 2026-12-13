# ATOM: L4b_http/http_proxy_wait

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_proxy_wait.py
Verified At: 2026-12-13

## 1. Trách nhiệm nguyên tử
Giám sát `http.disconnect` trong lúc chờ bridge hoặc ghi stream sau khi đọc xong request body. Mỗi giai đoạn chỉ có một coroutine giữ quyền đọc ASGI.

## 2. Hợp đồng
`await_proxy_bridge(request, operation)` trả nguyên kết quả/exception của operation. `http.disconnect` hủy operation, chờ cleanup hoàn tất và phát `DownstreamDisconnected` (lớp con `CancelledError`). Khi stream đã bắt đầu, lớp ghi response xử lý riêng tín hiệu này. Hủy task cha giữ nguyên `CancelledError`. Thoát bình thường dừng watcher trước khi trả quyền đọc cho response.

## 3. Bất biến
Không sửa payload, retry policy, DB hoặc stream bytes. Không còn task chạy sau khi hàm kết thúc. Nếu kết quả stream hoàn tất đồng thời disconnect hoặc parent cancel trong lúc dừng watcher, đóng iterator chưa chuyển giao đúng một lần. Ưu tiên disconnect đã xếp hàng trước dispatch. Giới hạn atom 120 dòng.

## 4. Kiểm chứng

- Passed: `8/8` (2026-12-13), 95 dòng. Gồm hủy khi watcher đang dừng, disconnect sẵn trước dispatch và đóng iterator chưa bàn giao. Đã chạy guard B1–B9. Chưa kiểm chứng socket live.

Lệnh PowerShell offline

```powershell
Set-Location D:/Code/nh-router
C:/Python314/python.exe -m pytest -q tests/atoms/test_L4b_http_proxy_wait.py
```

- Passed: `6/6` (2026-12-06).

TDD 2026-12-06: 4 tests đầu RED (missing implementation); GREEN 6/6 gồm operation result/error, disable monitor, parent cancel, disconnect và race iterator chưa chuyển giao. Proxy HTTP thật qua in-process ASGI + MockTransport/tmp SQLite 13/13 PASS; root cụm proxy/wait + B1–B9: 28 passed, 1 deselected (B10 do version/build UI được phép), 102.91s. Atom 51 dòng. Chưa kiểm socket upstream live.
