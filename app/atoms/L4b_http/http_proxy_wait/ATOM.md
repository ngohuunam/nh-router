# ATOM: L4b_http/http_proxy_wait

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_proxy_wait.py
Verified At: 2026-12-06

## 1. Trách nhiệm nguyên tử
Chờ thao tác bridge trước HTTP headers đồng thời theo dõi ASGI disconnect sau khi request body đã được đọc hết.

## 2. Hợp đồng
`await_proxy_bridge(request, operation)` trả nguyên kết quả/exception của operation. `http.disconnect` hoặc hủy task cha hủy operation, chờ cleanup hoàn tất và phát `CancelledError`; không gửi headers/heartbeat hoặc retry riêng. Thoát bình thường phải dừng receive watcher trước khi trả quyền sở hữu receive cho StreamingResponse.

## 3. Bất biến
Không sửa payload, retry policy, DB hoặc stream bytes. Không còn task chạy sau khi hàm kết thúc. Nếu kết quả stream hoàn tất đồng thời disconnect, đóng iterator chưa chuyển giao. Giới hạn atom 120 dòng.

## 4. Kiểm chứng

Lệnh PowerShell copy-paste (offline; phiên docs này không chạy lại test):

```powershell
Set-Location D:/Code/nh-router
C:/Python314/python.exe -m pytest -q tests/atoms/test_L4b_http_proxy_wait.py
```

- Passed: `6/6` (2026-12-06).

TDD 2026-12-06: 4 tests đầu RED (missing implementation); GREEN 6/6 gồm operation result/error, disable monitor, parent cancel, disconnect và race iterator chưa chuyển giao. Proxy HTTP thật qua in-process ASGI + MockTransport/tmp SQLite 13/13 PASS; root cụm proxy/wait + B1–B9: 28 passed, 1 deselected (B10 do version/build UI được phép), 102.91s. Atom 51 dòng. Chưa kiểm socket upstream live.
