# ATOM: L4b_http/http_proxy

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_proxy.py
Verified At: 2026-12-30

## 1. Trách Nhiệm Nguyên Tử
Từ 0.8.1, dùng cùng snapshot cho xác thực Client và khởi tạo ngân sách, trước khi đọc body.
Cung cấp FastAPI `router` cho mặt phẳng dữ liệu (Data Plane) qua HTTP gồm 8 endpoints: `GET /v1/models` và 7 route `POST` (`4x4` LLM bridging: `/v1/chat/completions`, `/v1/messages`, `/v1/responses`, `/v1beta/models/{model}:generateContent`, `/v1beta/models/{model}:streamGenerateContent`, cùng media passthrough `/v1/images/generations`, `/v1/videos/generations`), xác thực token client qua SHA-256 trên `RoutingSnapshot`, bảo vệ kích thước body (`413`), ủy quyền dịch giao thức & failover cho `L3_protocol_bridge/stream_and_response_bridge`, và phát SSE `"request_logged"` qua `SseHub`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu trong `__init__.py` (`__all__`): `ProxyAuthError`, `router` (`APIRouter`):
1. `async GET /v1/models` -> xác thực `proxy_client` / `internal_assistant` (`enabled=True`) trước khi gọi `await client_model_catalog.list_client_models(snapshot, client)` bằng cùng snapshot. Trả `{"object": "list", "data": [...]}` từ A: union upstream của đúng Client cùng aliases enabled/valid, không fallback sang model ID của leg toàn cục. Handler không nhận hay chuyển Client token cho listing atom.
2. `POST /v1/chat/completions`, `/v1/messages`, `/v1/responses`, `/v1beta/models/{model:path}:generateContent`, `/v1beta/models/{model:path}:streamGenerateContent`, `/v1/images/generations`, `/v1/videos/generations`:
   - Hỗ trợ 4 cách truyền token: `Authorization: Bearer <tok>`, `x-api-key`, `x-goog-api-key`, query `?key=<tok>` (xóa query param khỏi `endpoint_path` trước khi gọi `bridge_proxy_request`).
   - Kiểm tra `Content-Length` và tổng byte đọc theo chunk (`413 payload_too_large`). `RequestBudget` tính từ đầu handler, dùng chung cho đọc body (`408 request_timeout`), đợi singleflight và bridge.
   - Parse JSON object (`400 invalid_json`), dùng `starlette.datastructures.Headers(raw=...)` để lọc bỏ `authorization`/`x-api-key`/`x-goog-api-key` nhưng vẫn bảo toàn header lặp đa giá trị (ví dụ `X-Mock-Org`, `X-Mock-Scenario`, `Anthropic-Beta`) khi chuyển tiếp vào L3.
   - Gọi `bridge_proxy_request(...)` kèm `on_request_logged` giải nén `ev["event"], ev["data"]` vào `hub.broadcast(...)`; chuyển `snapshot_store` tường minh khi HTTP dùng store runtime để OAuth refresh publish đúng snapshot.
   - Sau khi đọc hết body, giám sát `http.disconnect` cả live, buffered, JSON và media. Hủy bridge và chờ cleanup trước khi trả quyền đọc cho response. Header idempotency nội bộ được lọc trước L3. Chỉ được gửi heartbeat SSE cho streaming có opt-in tương thích, lỗi sau headers dùng terminal theo giao thức.
   - Trả `JSONResponse` cho non-stream hoặc lỗi (`!res.ok`), hoặc `ClosingStreamingResponse` (`media_type="text/event-stream"`) truyền trực tiếp `res.stream_iter` (hoặc `res.chunks` nếu `None`), đóng tất định iterator trong `anyio.CancelScope(shield=True)` ở `finally:` của `stream_response` để chống rò rỉ stream/ContextVar khi client ngắt kết nối giữa chừng.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` / `L4a_cli` / `app.cli` / `app.main` (`Rule B4`).
- Thiếu hoặc sai token -> `401`; `GET /v1/models` với client tắt -> `403`; `POST` với client tắt đi qua `bridge_proxy_request` để ghi log `client_disabled` (`403`); mọi thông báo lỗi khử bí mật qua `redact_secrets`.
- Discovery giữ đủ Bearer, `x-api-key`, `x-goog-api-key`, query `?key=` qua auth helper. Auth lỗi không gọi A. Từ 0.9.46 A cho nguồn độc lập chạy đồng thời trong deadline tổng 30 giây, bỏ nguồn offline/network/HTTP/parse/decrypt lỗi hoặc chưa xong, giữ kết quả khỏe đã hoàn thành theo thứ tự nguồn/dedup rồi nối aliases. Tất cả nguồn lỗi vẫn HTTP 200 aliases/empty; không source 502/504. Chỉ lỗi nội bộ bất ngờ qua `ClientModelCatalogError` giữ safe `502 upstream_model_listing_failed`, message generic bằng `err_json_response`; không công khai URL/payload/secret. External cancellation đóng mọi task con trước khi truyền tiếp. GET helper tách `_probe_slot`, POST inference/probe giữ nguyên.
- Discovery không tạo routing leg; inference, cache identity, token filtering và retry giữ nguyên.
- Luôn gắn `x-request-id` trên response; SSE luôn có `cache-control: no-cache`, `x-accel-buffering: no`.

## 4. Kết Quả Kiểm Chứng (Cập nhật tại Bước 5)

### 0.9.46 — best-effort (2026-12-30)

- Command chung từ `D:/Code/nh-router`:

```powershell
python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L4b_client_model_discovery.py
```

- Receipt do Coordinator bàn giao: final A Verify `128 passed in 16.44s`, exit 0 (Client 38 / helper 6 / HTTP 84); R1 Verify `128 passed in 17.21s`, exit 0. Đây là hai run cùng phạm vi, không cộng thành full suite; B metadata không tự chạy pytest.
- Bao phủ nguồn lỗi trước/sau nguồn khỏe, all-fail aliases/empty, decrypt, deadline, thứ tự nguồn, auth/isolation, cancellation cleanup và helper HTTP thật không bị nguồn treo giữ slot POST.
- Upstream/Harness/OAuth/native/devices live và server reload chưa verify; các receipt 0.9.45 bên dưới là lịch sử.

### Verify độc lập B — 0.9.45 (lịch sử 2026-12-30)

- Command B bên dưới, receipt được Coordinator bàn giao cho C: `76 passed in 32.93s`, exit 0 (33 HTTP cases mới + regression).
- Targeted E2E B: `6 passed in 17.23s`, exit 0; chỉ receipt phạm vi này, không cộng run lặp hoặc suy thành full suite.
- Status APPROVED, Verified At 2026-12-30 áp dụng cho offline A/B; Gate toàn wave và live upstream/Harness/OAuth/devices/reload chưa verify trong vai C.

### B / W1 / Impl — bằng chứng lịch sử 2026-12-30

- Verify của B, chạy từ `D:/Code/nh-router` sau khi vai Test đồng bộ fixtures/assertions:

```powershell
python -m pytest -q tests/atoms/test_L4b_client_model_discovery.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_L4b_http_cloudcode_proxy.py tests/integration/test_client_routing_policy.py tests/integration/test_studio_model_change.py tests/integration/test_app_main.py
```

- Tại thời điểm Impl, discovery chưa APPROVED; phần này giữ bằng chứng lịch sử, receipt Verify độc lập ở trên là trạng thái hiện hành.
- Check Impl ngày 2026-12-30: `python -B -` chạy compile/import/line assertions và ASGI self-check trong process, exit 0 (`3.27s` cho command). Hai HTTP atom có `111` và `92` dòng vật lý. `33` response cases đạt: ba path GET, bốn token transports, hai Client, thiếu/sai/admin-only/disabled auth không gọi A, shape OpenAI/Gemini và hai lỗi generic `502`/`504`. Listing và rejection logger được mock; không có DB/upstream thật. Đây không phải kết quả pytest.
- Tại thời điểm Impl, Verify B chưa chạy: `tests/atoms/test_L4b_client_model_discovery.py` chưa tồn tại khi kiểm. `git diff --check` trên đúng bốn file Owns: exit 0. Cần vai Test đồng bộ fixtures/assertions rồi chạy command trên.
- Sai trước thay đổi: `/v1/models` lấy model ID từ mọi leg enabled toàn repo. Đúng theo contract mới: chỉ upstream sources và aliases của Client đã auth, qua shared atom A.
- Dừng nếu A đổi interface hoặc cần sửa ngoài bốn file B sở hữu. Không sửa test/version/ledger trong vai Impl.

### Kết quả lịch sử trước Client upstream discovery

- Passed: `18/18` (2026-12-13), `atom.py = 114` dòng. Kiểm thử disconnect trước headers trên OpenAI và Gemini cả khi cấu hình live mặc định. Giám sát sau khi đọc body cho mọi chế độ, thay thế điều kiện kích hoạt cũ của 0.7.15.
- Offline `tests/integration/test_continuity_http.py` PASS `9/9` với ASGI, MockTransport và SQLite tạm. Xác nhận heartbeat, retry giữ payload, 499 trong lúc chờ upstream hoặc retry, 408 cho chậm upload, không rò task/slot. Tổng 4 atom + integration + guard B1–B9 `63 passed, 1 deselected` trong `125.81s`. B10 loại riêng do đồng bộ phiên bản UI. Chưa kiểm tra mạng live.

### Kết quả lịch sử
- Command: `python.exe -m pytest -v tests/atoms/test_L4b_http_proxy.py tests/atoms/test_arch_guard.py`
- Passed: `13/13` (2026-12-06) (`test_L4b_http_proxy.py`) PASS (`atom.py = 120` lines), gồm buffered disconnect trước headers: không emit, một upstream call, socket đóng và slot về 0. Wait + proxy + architecture B1–B9: `28 passed, 1 deselected` (B10 do bump version/build UI được phép).
- Đã verify cùng toàn bộ `tests/integration/` (`test_L3_conformance_harness.py`, `test_app_main.py`, `test_mock_lab_external.py`).

## Provider opt-in verification (0.7.15, 2026-12-11)
Passed: `16/16` (2026-12-11), `atom.py = 120` lines. `test_buffered_proxy_disconnect_before_headers_closes_upstream` now runs × {env policy, provider toggle only} × {OpenAI `stream: true`, Gemini `:streamGenerateContent`}: no bytes emitted, one upstream call, upstream stream closed, stream slot back to 0. RED before the monitor change: **1 failed** (provider-only activation did not cancel). The monitor is enabled for streaming requests when any provider has strict `extra.buffered_stream_recovery is True`; with no activation the direct await path is unchanged.

## 5. Chưa làm / Chưa verify

- Receipt 0.9.46 A/R1 có tại §4; [Gate #2 của 0.9.46](../../../../docs/EVIDENCE.md) đạt 195 test ngày 2026-12-30, loại B10 do có thay đổi UI. Verify/E2E B 0.9.45 giữ nguyên trong phần lịch sử; không dùng chúng để claim Gate mới.
- Không kiểm upstream/OAuth live, Harness live, thiết bị/browser thật hoặc restart/deploy server.
- Version, CHANGELOG và bằng chứng toàn run do Coordinator/các vai kế tiếp sở hữu.
