# ATOM: L3_protocol_bridge/upstream_http_probe

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_upstream_http_probe.py
Verified At: 2026-11-24 22:15

## 1. Trách Nhiệm Nguyên Tử
Thực thi HTTP GET probe `/models` & `balance_api_path` an toàn SSRF (`probe_http_get_json`, `probe_target_http`), và gửi từng attempt HTTP upstream (`send_upstream_attempt`) kèm IP pinning, slot semaphore SSE, đo đúng elapsed `latency_ms` cả khi timeout/lỗi mạng sau lúc gửi, và callback phục hồi đơn-lần `RC11` (`recovery_fn`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `probe_http_get_json`, `probe_target_http`, `send_upstream_attempt`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS` (`False`) và SSRF pinning luôn được áp dụng trước khi gửi request.
- Luôn giải phóng stream slot trong `finally` nếu không chuyển quyền sở hữu `OpenUpstreamStream`.
- Nếu lỗi SSRF chặn trước khi gửi HTTP thì `latency_ms = 0.0`; nếu timeout/lỗi mạng phát sinh trong `send()`/`probe` thì trả về thời gian trôi thực tế (ms).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_upstream_http_probe.py`
- Passed: `4/4` (`atom.py`: `250` lines); post-audit targeted rerun `37 passed` (DNS/SSRF latency + architecture guards); fail-closed SSRF reports `0.0 ms`, DNS resolution failures retain elapsed latency.
