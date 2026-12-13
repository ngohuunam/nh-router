# CONTINUITY-AUDIT — Ba vòng audit Session Continuity `0.8.0`

**Ngày audit:** 2026-12-13 (Asia/Saigon).
**Repository:** `D:\Code\nh-router` — branch `main`, HEAD `68c0b0c` (không commit, không push trong phiên này).
**Đối tượng review:** toàn bộ thay đổi chưa commit so với HEAD, gồm 11 atom mới, 6 file integration mới, các atom cũ bị sửa và tài liệu.
**Trạng thái:** FIXED_VERIFIED cho các mục trong §2; mục §3 là hành vi đúng thiết kế, không phải lỗi.
**Phạm vi:** offline — fake clock, `httpx.MockTransport`, ASGI fixture, SQLite `tmp_path`. Không đọc/ghi DB live, không giải mã secret, không gọi provider thật, không restart daemon.

Hợp đồng tính năng: [SESSION-CONTINUITY](SESSION-CONTINUITY.md). Bằng chứng trước/sau trên incident: [CONTINUITY-INCIDENT](CONTINUITY-INCIDENT.md). Hồ sơ gốc: [INV-20261213-002](../investigations/cases/INV-20261213-002-xing-preheader-timeout-loop.md).

## 1. Cách chạy lại

```powershell
Set-Location D:\Code\nh-router
C:\Python314\python.exe -m pytest -q tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/ -k "not test_b10_ui_untouched"
C:\Python314\python.exe -m pytest -q tests/integration/test_continuity_incident.py
C:\Python314\python.exe -m pytest -q tests/atoms/test_arch_guard.py
```

Bỏ `-k` để chạy đủ; `test_b10_ui_untouched` sẽ fail vì worktree đã dirty sẵn ở `ui/` từ trước phiên (xem §4).

## 2. Lỗi tìm được trong audit và cách sửa

Mỗi mục đều được tái hiện bằng test RED trước khi sửa, rồi GREEN sau khi sửa. ID dùng để tra cứu trong phiên sau.

| ID | Vòng | Mức | Lỗi | Cách sửa | Regression |
|---|---|---|---|---|---|
| SC-AUD-01 | R1 | P0 | Timer header deadline cũ vẫn hủy request sau khi heartbeat đã mở HTTP: sau khi headers gửi đi, `asyncio.timeout` của attempt vẫn hết hạn tại `header_deadline_s` và giết request đang chạy bình thường | `continuity_route.attempt()` gắn `b.header_callback = release_header_limit`; callback `timer.reschedule(loop.time() + b.attempt_remaining())`, chỉ cài khi `b.policy.enabled and b.header_end < min(b.attempt_end, b.first_end)`, xóa trong `finally`, gọi từ `RequestBudget.headers()` khi `first_header < header_deadline_s` | `test_L3_continuity_route.py::test_headers_release_only_header_timer` |
| SC-AUD-02 | R1 | P0 | Idle timeout của ingress có thể tiêu hết cửa sổ chính, không còn chỗ cho provider dự phòng: `skip()` chưa biết domain trước dispatch đầu nên phép trừ reserve không áp dụng | `skip()` bind `self.domain` ngay candidate đầu tiên | `test_L2_session_continuity.py::test_ingress_can_consume_primary_window` |
| SC-AUD-03 | R1 | P1 | Route loop không để lại bằng chứng SQLite: chỉ có trong bộ nhớ, `finish()` không có `recovery_outcome` cho loop | `RequestBudget.failed('upstream_route_loop')` phát `NH_UPSTREAM_ROUTE_LOOP` (`failure_scope='provider'`, `upstream_code='request_loop_detected'`); `finish()` thêm `recovery_outcome` (`cancel_source` → success/recovered/post_commit_failure/route_loop/self.reason) | `test_continuity_incident.py` (assert event + outcome) |
| SC-AUD-04 | R1 | P1 | Byte của body lỗi không được tính vào ngân sách: `first_upstream_byte_ms`/`deadline_remaining_ms` thiếu chi phí đọc body lỗi | `upstream_http_probe` gọi `opts.continuity.upstream_byte()` sau khi đọc body lỗi không rỗng | `test_continuity_incident.py` (`first_upstream_byte_ms == 2000`) |
| SC-AUD-05 | R1 | P1 | Nhiều nguyên nhân kết thúc bị gộp vào một event `exhausted`: preflight, capacity, buffer limit không phân biệt được | `bridge_proxy_request` đặt `budget.outcome` (`invalid_payload`, `unassigned_type`, `stream_capacity`, `recovery.limit.code`) trước `finish()` | `test_continuity_http.py`, `test_continuity_flight.py` |
| SC-AUD-06 | R1 | P0 | Mất HTTP status của body lỗi JSON: `httpx` đọc hết body trong `client.post`, nếu `aread()` ném thì 400/401/403/429 thành status 0 | `client.send(req, stream=True)`, `aread()` trong `try/finally` với `anyio.move_on_after(1.0, shield=True)` + `aclose()`, đường lỗi luôn `aclose()` và trả `_safe_hdrs(resp.headers)` | `test_L3_upstream_http_probe.py::test_http_client_error_headers_survive_read_failure` (12 case: status × stream) |
| SC-AUD-07 | R3 | P0 | Một 5xx chứa chuỗi kiểu `client_not_allowed` bị nâng thành auth denial 401 và phạt key | `error_script_evidence.classify_evidence`: `text = fields` khi `http_status >= 500`, không trộn message/detail; denial thật phải có status 4xx cấu trúc | `test_L2_error_script_classifier.py::test_pool_mismatch_must_not_override_denial_or_quoted_loop`, `test_L2_error_script_classifier.py::test_classify_upstream_relay_pool_errors_as_5xx_and_keep_genuine_4xx`, `test_v048_tier2_ua_keys_and_403_boundaries.py::test_v048_t2_e2_403_client_not_allowed_text_on_401_or_500_not_misclassified` |
| SC-AUD-08 | R3 | P1 | Frame SSE bị chia giữa hai chunk bị bỏ qua khi phát hiện semantic; frame chỉ có khoảng trắng bị tính nhầm là nội dung | `stream_progress.LiveProgress.observe` giữ `_buffer`, ghép phần dư: `text = (self._buffer + chunk...).replace('\r\n','\n')`, `*frames, self._buffer = text.split('\n\n')`, kiểm `_buffer` riêng | `test_L3_stream_progress.py` (gemini same-frame, whitespace) |
| SC-AUD-09 | R2 | P2 | SSE hub test flaky do `sleep(0.01)` — nguồn flake là test, không phải code | thay bằng `asyncio.Event` `connected`/`published` | `test_L3_sse_event_hub.py::test_sse_hub_broadcast_validation_and_delivery` |
| SC-AUD-10 | R1 | P2 | `upstream_http_executor` và `stream_and_response_bridge` import thừa symbol, `__init__.py` re-export sai nguồn | thu gọn import, `__init__.py` re-export từ module nguồn thật (`outbound_translator`, `upstream_http_probe`, `stream_log_flusher`) | `python -c "from ... import *"` OK + `test_arch_guard.py` |

### Nhận định SAI → Sự thật ĐÚNG

- **SAI:** "`request_loop_detected` là lỗi payload nên dừng là đúng." → **ĐÚNG:** đây là lỗi định tuyến của relay, có `error.code` cấu trúc; phải là lỗi hạ tầng phạm vi provider, được retry/next_leg và ưu tiên domain độc lập.
- **SAI:** "Buffered phải deny mọi 4xx vì 4xx là lỗi client." → **ĐÚNG:** quyết định theo semantic evidence, không theo HTTP status thô; live và buffered phải cùng kết luận cho cùng một lỗi.
- **SAI:** "Heartbeat gia hạn được deadline." → **ĐÚNG:** heartbeat chỉ mở HTTP và giữ kết nối; hard deadline và first-content deadline không đổi.
- **SAI:** "Đã gửi headers là không đổi được upstream." → **ĐÚNG:** vẫn đổi được khi downstream chỉ nhận heartbeat; sau khi đã có semantic content mới là bất khả.
- **SAI:** "Timer attempt dùng chung cho cả chờ headers và chờ nội dung." → **ĐÚNG:** phải reschedule khi headers xong, nếu không request khỏe bị giết oan.

### Điều kiện dừng/đánh giá lại khi sửa

- Nếu budget chỉ còn ít hơn một attempt tối thiểu, router phải kết thúc có kiểm soát thay vì dispatch rồi hủy ngay — kiểm bằng `NH_REQUEST_DEADLINE_EXHAUSTED` + không sidecar.
- Nếu `independent_provider_reserve_s >= first_content_deadline_s` hoặc `heartbeat_s >= min(first, header)`, cấu hình bị từ chối lúc khởi động, không âm thầm cắt.
- Nếu template không có provider khác domain, reserve chỉ tốn chỗ: `has_backup()` phải trả `False` và không skip gì.

## 3. Không phải lỗi — hành vi đúng thiết kế

- Không retry sau khi đã gửi semantic content; chỉ terminal error đúng giao thức.
- Client đã đóng kết nối: dọn tài nguyên, dừng dispatch, không cố cứu lượt.
- Single-flight là opt-in; client không gửi key thì vẫn có thể tạo hai request chồng.
- Replay chỉ cho body JSON text-only đã hoàn thành; tool call/reasoning/stream trả 409.
- Reserve dùng latency trong cùng request; latency history theo provider/model chưa triển khai.

## 4. B10 và baseline dirty tree

`tests/atoms/test_arch_guard.py::test_b10_ui_untouched` fail trong lần chạy đầy đủ. Đây là baseline của worktree, không phải regression của `0.8.0`:

| File | mtime | Nguồn |
|---|---|---|
| `ui/src/screens/screen-providers-dialogs.ts` | 2026-12-11 22:47:32 | thay đổi có trước phiên |
| `ui/src/screens/screen-providers.ts` | 2026-12-11 23:16:47 | thay đổi có trước phiên |
| `ui/src/__tests__/screens.test.ts` | 2026-12-11 23:17:06 | thay đổi có trước phiên |
| `ui/package.json`, `ui/package-lock.json` | 2026-12-13 15:11:43 | bump version bắt buộc `0.7.14` → `0.8.0` |
| `ui/AGENTS.md` | 2026-12-13 15:26:20 | đồng bộ header version bắt buộc |

Atom đầu tiên của phiên này (`app/atoms/L2_domain/session_continuity/atom.py`) được ghi lúc 2026-12-13 15:32:25, muộn hơn toàn bộ các mốc trên. Guard `test_b10_ui_untouched` không bị sửa. `git diff --stat ui/` = 6 file, 171 insertions, 5 deletions.

## 5. Kiểm chứng sau audit

| Lần chạy | Lệnh | Kết quả |
|---|---|---|
| Suite đầy đủ (sau khi sửa audit + tài liệu) | `pytest -q tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/` | `1 failed, 2132 passed` — 1015.90s; failure duy nhất là B10 (§4) |
| Suite đầy đủ (trước khi viết CONTINUITY-AUDIT) | cùng lệnh | `1 failed, 2132 passed` — 1187.31s; cùng một B10 |
| Arch guard | `pytest -q tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` | 9 passed, 1 deselected — 14.68s |
| Design spec | `pytest -q tests/test_design_spec.py` | 15 passed — 1.65s |
| Toàn bộ continuity (11 atom mới + 6 integration) | 17 file `test_continuity_*` / `test_L*_continuity*` | 237 passed — 25.27s |
| Regression nêu trong bảng §2 | 7 node id (route, session, probe, hub, classifier ×2, e2e) | 14 passed — 8.49s |
| Continuity + design spec | 6 file `test_continuity_*` + design spec | 127 passed — 20.18s |
| Incident fixture | `pytest -q tests/integration/test_continuity_incident.py` | 16/16 — 32.96s |
| Protocol 4×4 | `pytest -q tests/integration/test_continuity_protocol.py` | 57 scenario — 64/64 |
| Atom mới | 11 file `tests/atoms/test_*` | 125 passed — 11.33s |

Lint: còn 4 cảnh báo ruff đều có từ trước và ngoài phạm vi phiên — `app/atoms/L4a_cli/cli_tray_app/atom.py:63` E731, `tests/atoms/test_L3_stream_recovery_budget.py:151` E731, `tests/atoms/test_L4b_http_catalog.py:5` F401, `tests/integration/test_stream_recovery_contract.py:15` F401.

## 6. Chưa làm / chưa verify

- Chưa rollout, chưa reload daemon, chưa đổi cấu hình production; toàn bộ là **offline verified**.
- Chưa có client receipt trực tiếp cho `RL 39990`; hành vi client A/B với SSE comment chưa đo trên SDK thật.
- Reserve động theo latency history provider/model/request type: đã đánh giá, chưa triển khai.
- `NH_SESSION_CONTINUITY` chưa có bề mặt CLI/UI.
- Tỉ lệ thành công thực tế của `td-2` / `FAN-5` với VISION chưa xác nhận ngoài mẫu lịch sử 15/15.
