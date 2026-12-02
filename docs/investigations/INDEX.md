# Chỉ Mục Hồ Sơ Điều Tra Request & Sự Cố Live (`docs/investigations/`)

> **Nguồn sự thật quy trình, rules (`IR-01`..`IR-05`) & khuôn mẫu hồ sơ:** [`INVESTIGATION-GUIDE.md`](file:///d:/Code/nh-router/docs/investigations/INVESTIGATION-GUIDE.md)  
> **Skill tác chiến nhanh cho AI Agent:** [`skills/request-investigation/SKILL.md`](file:///d:/Code/nh-router/skills/request-investigation/SKILL.md)  
> **Cập nhật:** `2026-12-02` (`v0.5.22`)

---

## 0. Lệnh Tra Ngược Nhanh (Copy-Paste)

```powershell
# Tìm mọi hồ sơ hoặc lịch sử bug liên quan đến request_id, event_code, provider_id hoặc từ khóa triệu chứng
Select-String -Path "d:\Code\nh-router\docs\investigations\**\*.md","d:\Code\nh-router\SPEC.md" -Pattern "<req_id|event_code|provider_id|tu_khoa>"
```

---

## 1. Danh Mục Hồ Sơ Điều Tra Chi Tiết (`docs/investigations/cases/`)

| Mã INV | Ngày | Request mẫu / Phạm vi | Mã sự kiện / HTTP | Provider / Leg | Triệu chứng & Root Cause tóm tắt | Phán quyết | Hồ sơ |
|---|---|---|---|---|---|---|---|
| **`INV-20261128-001`** | `2026-11-28` | `req-ba4b60ca03434533bc6b72f8708fde03` (`RL 836`, chuỗi `RL 833..836`) | `200 OK` · `WARNING` `sse_unknown_event_type` (`response.relay_ready`) | `prov-xingchi-api` / `XING-5` (`gpt-6.1-sol`) | Relay trung gian của Xingchi chèn `response.relay_ready` giữa luồng SSE khi chuyển kênh phụ, trùng khớp 4 lượt sụt KV-Cache (`97.59% → 42.06%`); `cli-dsh` (`tap_mode=False`) đã lọc sạch `31→28` frames nhưng không được ignore mù quáng | `UPSTREAM_PROXY_RELAY_DRIFT` (`KEEP_WARNING`) | [`INV-20261128-001`](file:///d:/Code/nh-router/docs/investigations/cases/INV-20261128-001-xingchi-relay-ready-warning.md) |
| **`INV-20261129-001`** | `2026-11-29` | `req-a3b53055634946bcb7418b066de119dc` (`RL 1813`, chuỗi `RL 1808..1813`) | `502` · `ssrf_blocked` (`dns_resolution_failed`) | `prov-xingchi-api` / `XING-5` · `prov-apikey-fan` / `FAN-5` | Đứt mạng/DNS host `48s` (`e1dexpress` Event 27 + `Hyper-V-VmSwitch`) làm `getaddrinfo` lỗi, bị gộp thành `ssrf_blocked` (`force_next_leg=True`, bỏ qua `retry(1)`), block event loop tới `1,104.9 ms` và ghi `attempt.latency_ms=0.0` | `ROUTER_OR_BRIDGE_BUG` + `HOST_NETWORK_DNS_OUTAGE` (`FIXED_IN_V0518`) | [`INV-20261129-001`](file:///d:/Code/nh-router/docs/investigations/cases/INV-20261129-001-dns-outage-misclassified-as-ssrf-blocked.md) |
| **`INV-20261129-002`** | `2026-11-29` | `req-2c3af7d9ff784c68be4213dcbfd21dfe` (`RL 2107`, chuỗi `RL 2105..2115`) | `404` · `NH_TURN_LIMIT_BLOCKED` + `NH_WIRE_TRACE` (`upstream_turn_limit`) | `prov-xingchi-api` / `XING-5` · `prov-cline` / `CLI-1` | `XING-5` bị Proactive Gate chặn (`104/105`, `scope=session`) nên xoay sang `CLI-1` (đúng thiết kế); `CLI-1` trả `404` (`stop`) do `prov-cline.protocol=openai_responses`, nhưng `wire_trace_recorder` quét `any(...)` dính `gate_reason` của `XING-5` nên gắn nhầm nhãn `upstream_turn_limit` | `EXPECTED_ROUTING_BEHAVIOR` + `ROUTER_CLASSIFIER_BUG` (`FIXED_IN_V0520`) | [`INV-20261129-002`](file:///d:/Code/nh-router/docs/investigations/cases/INV-20261129-002-xing5-turn-limit-failover-to-cli1-404-misclassified.md) |
| **`INV-20261202-001`** | `2026-12-02` | `req-2c4180265540419f8a069213ae839520` (`RL 4478`) · `req-8e5cff1efccf4f67b9abddb764b6ec38` (`RL 4266`) | `200 OK` · `502 cyber_policy` (`XING-5`) + `sse_unknown_delta_keys` (`CLI-1`) + `sidecar_issuer_mismatch` | `prov-xingchi-api` / `XING-5` · `prov-cline` / `CLI-1` | `RL 4478`: `XING-5` chạm Proactive Gate `104/105` → `CLI-1` `200 OK` (`99.52%` cache). `RL 4266`: `XING-5` `502 cyber_policy` 2 lần → failover `CLI-1` `200 OK` (`93.54%` cache); mẫu `cyber_policy` cứu được `2/5` (`40%`) ngay trên `retry(1)`. Đã vá trong `v0.5.22`: thêm `provider_metadata` & `reasoning_details`, thêm UI `supports_chat_tools_with_reasoning`, và tách `attempt.latency_ms` ở `stream_live_sse` | `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` + `BENIGN_VENDOR_SPEC_TELEMETRY` (`FIXED_IN_V0522`) | [`INV-20261202-001`](file:///d:/Code/nh-router/docs/investigations/cases/INV-20261202-001-cli1-unknown-delta-keys-and-xing5-cyber-policy-failover.md) |

---

## 2. Bảng Tra Ngược Nhanh Theo Triệu Chứng & Mã Chẩn Đoán

| Triệu chứng / `event_code` / Trạng thái gặp phải | Ý nghĩa kỹ thuật cần kiểm tra ngay | Hồ sơ / Mã đối chiếu |
|---|---|---|
| `sse_unknown_event_type` với **`response.relay_ready`** | Proxy relay bên thứ 3 chuyển kênh phụ giữa luồng; **bắt buộc đối chiếu `cached_tokens / input_tokens`** của chuỗi lân cận và kiểm tra `tap_mode` — **CẤM ignore im lặng (`IR-01`)** | [`INV-20261128-001`](file:///d:/Code/nh-router/docs/investigations/cases/INV-20261128-001-xingchi-relay-ready-warning.md) |
| `sse_unknown_event_type` với `codex.rate_limits` / `codex.response.metadata` / `responsesapi.websocket_timing` / `response.metadata` / `keepalive` | Telemetry chính chủ vendor đã được xử lý no-op ở `protocol-bridge` (`v0.5.8`); nếu vẫn tái xuất hiện, kiểm tra bản cài editable `D:\Code\protocol-bridge` hoặc restart daemon | [`SPEC.md`](file:///d:/Code/nh-router/SPEC.md) (`SSE-TELEMETRY-DEDUPE-058`) |
| `request_attempts.warnings_count > request_logs.warning_count` | Kiểm tra xem có `DEBUG` event (vd `effort_clamped`) trong `diagnostic_events` không — bình thường `request_logs.warning_count` chỉ đếm `WARNING`/`ERROR`. Nếu có nhiều `WARNING` khác tên bị gộp thành `1` ở bản cũ `<= 0.5.7`, đối chiếu `bridge_warning_dedupe_key` | [`INV-20261128-001`](file:///d:/Code/nh-router/docs/investigations/cases/INV-20261128-001-xingchi-relay-ready-warning.md) §3.2 · [`SPEC.md`](file:///d:/Code/nh-router/SPEC.md) (`SSE-TELEMETRY-DEDUPE-058`) |
| `400 session_turn_limit_exceeded` ở phiên tiếp tục từ ngoài vào router | Đếm `prior_session_turns` (`inbound_history_turns` #128) và `ext_hwm` trong `turn_session_tracker` | [`SPEC.md`](file:///d:/Code/nh-router/SPEC.md) (`SESSION-RESUME-TURN-SYNC-0510`) |
| `405 Method Not Allowed` (`NH_HTTP_METHOD_NOT_ALLOWED`) tại `http_spa_static` | Client gọi path thiếu `/v1` hoặc có tiền tố lạ rơi vào `_SpaStaticFiles`; đối chiếu `AdaptiveProxyPathMiddleware` (`http_proxy_path_adapter` #127) | [`SPEC.md`](file:///d:/Code/nh-router/SPEC.md) (`ADAPTIVE-PROXY-PATH-059`) |
| `499 client_disconnected` kèm `latency_ms` phình bất thường hoặc mất `NH_WIRE_TRACE` | Rò rỉ async generator không gọi `aclose()` / nhiễm `ContextVar` khi hủy `StreamingResponse` | [`SPEC.md`](file:///d:/Code/nh-router/SPEC.md) (`STREAM-CLOSE-057`) |
| `200 OK` SSE rớt `response.failed` ngay sau các frame prelude rỗng | Lỗi relay pool upstream phát sau khi mở HTTP 200; kiểm tra `PreCommitSseShield` (#126) & `stream_health_guard` (#125) | [`SPEC.md`](file:///d:/Code/nh-router/SPEC.md) (`STREAM-053`, `STREAM-054`) |
| `502 ssrf_blocked` với `error_code = dns_resolution_failed` (`"DNS failed for ..."`) | Phân biệt đứt mạng/DNS host (`getaddrinfo` `OSError`) với vi phạm SSRF thật (`blocked_ip`/`loopback_disabled`); kiểm tra DNS live + Windows Event Log (`e1dexpress`/`VmSwitch`) và 3 lỗi phân loại/blocking/latency (`ssrf_ip_policy`, `upstream_http_probe`, `upstream_attempt_io`) | [`INV-20261129-001`](file:///d:/Code/nh-router/docs/investigations/cases/INV-20261129-001-dns-outage-misclassified-as-ssrf-blocked.md) |
| `404` / `4xx` trên leg sau nhưng `NH_WIRE_TRACE` lại ghi `upstream_turn_limit` (`Hết lượt prompt (upstream → 400)`) | Kiểm tra xem `attempt 1` trước đó có bị `gate_blocked` do `NH_TURN_LIMIT_BLOCKED` không (`wire_trace_recorder.classify_error_stage()` dòng `64` dùng `any(...)` trên toàn bộ `attempts`) | [`INV-20261129-002`](file:///d:/Code/nh-router/docs/investigations/cases/INV-20261129-002-xing5-turn-limit-failover-to-cli1-404-misclassified.md) |
| Chuỗi thử bị rác bởi `gate_blocked` của leg đang tạm dừng/tắt trên dây | Kiểm tra `PAUSED_GATE_REASONS` & `upstream_http_executor._run_route` | [`SPEC.md`](file:///d:/Code/nh-router/SPEC.md) (`SKIP-PAUSED-056`) |
| `sse_unknown_delta_keys` (`['provider_metadata']`, `['reasoning_details']`) trên `prov-cline` (`CLI-1`) | Gateway Cline trả thêm metadata chi phí/routing và reasoning trong `choices[0].delta`; kiểm tra tương quan KV-cache chuỗi lân cận và hành vi `tap_mode` ở `stream_openai.py` / `openai_chat.py` | [`INV-20261202-001`](file:///d:/Code/nh-router/docs/investigations/cases/INV-20261202-001-cli1-unknown-delta-keys-and-xing5-cyber-policy-failover.md) |
| `sidecar_issuer_mismatch` (`tool_crypto`) khi failover sang leg/provider khác | Hành vi bảo vệ Zero-Bloat trong `turn_state.py` tránh nạp crypto metadata từ issuer cũ sang issuer mới cùng turn; kiểm tra `expected_issuer_fp != actual_issuer_fp` | [`INV-20261202-001`](file:///d:/Code/nh-router/docs/investigations/cases/INV-20261202-001-cli1-unknown-delta-keys-and-xing5-cyber-policy-failover.md) |
| `502 cyber_policy` (`"flagged for possible cybersecurity risk"`) trên `prov-xingchi-api` (`XING-5`) | Không tắt `retry(1)` vội (đã cứu `2/5` request tại `retry(1)` giữ 100% KV-cache); nếu fail 2 lần thì `next_leg` chuyển leg dự phòng bình thường | [`INV-20261202-001`](file:///d:/Code/nh-router/docs/investigations/cases/INV-20261202-001-cli1-unknown-delta-keys-and-xing5-cyber-policy-failover.md) |

---

## 3. Chỉ Mục Tiền Lệ Điều Tra Live Trước `v0.5.11` (Lưu Vết Trong `SPEC.md` §4 & `CHANGELOG.md`)

Các phiên điều tra live trước khi lập thư mục `docs/investigations/` được ghi nhận đầy đủ trong [`SPEC.md`](file:///d:/Code/nh-router/SPEC.md) §4 và [`CHANGELOG.md`](file:///d:/Code/nh-router/CHANGELOG.md):

| Mã trong `SPEC.md` | Phiên bản | Request / Bản ghi gốc | Tóm tắt nguyên nhân & Điểm sửa |
|---|---|---|---|
| `STREAM-053` | `v0.5.3` | `req-f5463ebf87284c3eb281e0cd195c5406` (`RL 479`, `470`, `376`) | Upstream `XING-1` gửi `8` prelude rỗng rồi `response.failed` → thêm `stream_health_guard` (#125) & `stream_precommit_shield` (#126) + giữ `"include"` |
| `STREAM-054` | `v0.5.4` | `req-b4e7619ab38642dbb80f0534645cb835` (`RL 587`, `288.1s`) | Cửa sổ `180s` quá hẹp cho long-stream & `keepalive` xả shield sớm → mở rộng `900s`, progressive `45s→90s→180s`, khóa Cache-Safe Priority #1 |
| `SKIP-PAUSED-056` | `v0.5.6` | `req-1d7de95a94c64cbd90850bd3263ee768` | Leg tạm dừng vẫn ghi `AttemptTrace(gate_blocked)` → bỏ qua lặng lẽ ở `_run_route()` & tô `skipped` trong `simulate()` |
| `STREAM-CLOSE-057` | `v0.5.7` | `req-084a8e10185e46e7b55304a3077f4586` (`RL 776`, `628.95s`, `RL 365`, `564`) | Starlette `StreamingResponse` không `aclose()` khi cancel → thêm `ClosingStreamingResponse`, pure ASGI `_SecurityHeadersMiddleware`, chụp `(own_ctx, own_col, own_secs)` |
| `SSE-TELEMETRY-DEDUPE-058` | `v0.5.8` | `req-20e23b1259904607976311dc6efaaa9a` (`RL 789`) | Bỏ qua telemetry Codex/WebSocket trên `stream_responses.py` & sửa cross-dedupe 4-tuple `bridge_warning_dedupe_key` |
| `ADAPTIVE-PROXY-PATH-059` | `v0.5.9` | Live `dsh` / `pi-ai` (`405 Method Not Allowed`) | Path thiếu `/v1` hoặc có tiền tố lặp rơi vào `_SpaStaticFiles` → thêm `http_proxy_path_adapter` (#127) & `NH_HTTP_METHOD_NOT_ALLOWED` |
| `SESSION-RESUME-TURN-SYNC-0510` | `v0.5.10` | `RL 191` / `ATT 203` & `RL 322` / `ATT 535` | Phiên tiếp tục giữa chừng có `0` lượt `2xx` trong router → thêm `inbound_history_turns` (#128), `prior_session_turns` & bù `ext_hwm` |
