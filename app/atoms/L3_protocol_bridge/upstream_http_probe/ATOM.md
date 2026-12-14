# ATOM: L3_protocol_bridge/upstream_http_probe

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_upstream_http_probe.py
Verified At: 2026-12-14 21:05 Asia/Saigon
Passed: `14/14` ngoại tuyến, gồm đo lại H trước khi gửi RC11.

Kết quả ngày 2026-12-13
Passed: `13/13` offline. Giữ status 400/401/403/429 khi body lỗi đọc dở cả JSON và SSE. Kiểm tra số lượt trước và sau khi gửi bằng MockTransport. Đóng response một lần, không kiểm chứng live.

## 1. Trách Nhiệm Nguyên Tử
Kiểm tra lại budget sau DNS trước từng client.send kể cả RC11. Không sửa payload để khắc phục route loop.
Thực thi HTTP GET probe `/models` & `balance_api_path` an toàn SSRF (`probe_http_get_json`, `probe_target_http`), và gửi từng attempt HTTP upstream (`send_upstream_attempt`) kèm IP pinning, slot semaphore SSE, đo đúng elapsed `latency_ms` cả khi timeout/lỗi mạng sau lúc gửi, và callback phục hồi đơn-lần `RC11` (`recovery_fn`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `probe_http_get_json`, `probe_target_http`, `send_upstream_attempt`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `0.8.13` đo `eff_payload` đích Responses sau kiểm tra probe và trước `charge_dispatch`, kể cả khi RC11 thay `eff_tx`. Số đo chỉ phục vụ chẩn đoán.
- 0.8.12: xác nhận probe sau DNS, trước khi trừ lượt. Ghi riêng thời điểm headers upstream.
- P05: mỗi `client.send` trừ đúng một lượt chung, gồm cả lần RC11 live. Chuẩn bị request, chờ slot và lỗi trước khi gửi không tiêu lượt buffered.
- `follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS` (`False`) và SSRF pinning luôn được áp dụng trước khi gửi request.
- Luôn giải phóng stream slot trong `finally` nếu không chuyển quyền sở hữu `OpenUpstreamStream`.
- Nếu lỗi SSRF chặn trước khi gửi HTTP thì `latency_ms = 0.0`; nếu timeout/lỗi mạng phát sinh trong `send()`/`probe` thì trả về thời gian trôi thực tế (ms).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_upstream_http_probe.py`
- Passed: `8/8` (2026-12-06 synthetic MockTransport run). Four observed HTTP 400/401/403/429 responses followed by ReadError were RED before fix and GREEN after fix; preserve original denial status. Buffered raw-byte accounting includes error bodies; cleanup is shielded and bounded to one second. No live calls.


## Buffered recovery verification (0.7.7)
Passed: `8/8`. Atom tests passed in the final 106-test owned regression run (2026-12-06); Final architecture guard: 9 passed, 1 deselected (B10 excluded for parent-authorized version/UI build), 30.48s at 2026-12-06 19:23 Asia/Saigon. Initial new-atom imports were RED before implementation. Synthetic streams, MockTransport and isolated SQLite only; no paid/live requests or process changes.
