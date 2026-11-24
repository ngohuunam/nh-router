# BUG-AUDIT-0.3.8 — 15 bug đã tìm, tái hiện và sửa (2026-11-25)

> Agent: **Antigravity** · Session Ref: `20260125-0621`
> Đọc cho agent. Repo root: `d:\Code\nh-router`. Python: `C:\Python314\python.exe`.
> Baseline trước sửa (đo 2026-11-25 06:24): `tests/atoms tests/integration tests/test_design_spec.py` → 2 FAIL (B15, B14 dưới đây), còn lại PASS.
> Repro scratch: `C:\Users\ngohu\.gemini\antigravity\scratch\` (ngoài repo, không phải nguồn sự thật).

## Danh sách bug (đã SAI → hành vi ĐÚNG)

| ID | Atom / file | Triệu chứng (SAI) | Sửa (ĐÚNG) |
|---|---|---|---|
| B01 | `L0 crypto_aead` `_RE_JSON_SECRET`, `_RE_PYDICT_SECRET` | `{"password":"p\"ass"}` → `{"password":"[REDACTED]"ass"}` (rò đuôi `ass`) | Regex chấp nhận escape `\\.`; đuôi không còn rò |
| B02 | `L0 crypto_aead` `_RE_QUERY_SECRET` | `password=hunter2secret`, body form `client_secret=abc&x=1`, `https://u:pw123456@host/x` không bị che | Tiền tố `(?:^|[?&\s])` + pattern userinfo URL |
| B03 | `L1 sqlite_log_writer` `_flush_batch_sync`/`_worker_loop` | 1 item hỏng (`attempt_no:"zz"` → ValueError) làm worker chết vĩnh viễn, future không resolve, queue đầy | Bắt `Exception`, trả kết quả lỗi, worker tiếp tục |
| B04 | `L0 ssrf_ip_policy` `_check_ip_policy` | `http://[fec0::1]/` được cho qua (site-local IPv6) | Chặn `ip.is_site_local` |
| B05 | `L3 log_event_codec` `_is_sensitive_key` | `auth_token`, `bearer_token`, `Cookie`, `proxy-authorization`, `x-auth-token` không bị che; `{"api_key": 12345}` / `{"password": {...}}` lọt | Khớp theo substring; khóa nhạy cảm → `[REDACTED]` với mọi giá trị khác None |
| B06 | `L3 upstream_exec_types` `acquire_stream_slot` | `stream_slot_wait_sec=0` → 503 ngay cả khi còn slot (`wait_for(timeout=0)`) | Thử acquire không chặn khi slot rảnh; chỉ `wait_for` khi đã khóa |
| B07 | `L3 log_event_codec` `cap_json_bytes` | `cap_json_bytes({"a": '"'*3000}, max_bytes=1000)` → 1927 byte | Cắt snippet lặp cho tới khi ≤ `max_bytes` |
| B08 | `L3 sse_event_hub` | payload không JSON-serialize được (datetime) làm generator chết, subscriber bị hủy | `json.dumps(..., default=str)` |
| B09 | `L3 outbound_wire_headers` `extract_provider_headers` | tên header `X Bad:Name` được nhận, lỗi mơ hồ lúc gửi | Chỉ nhận tên header RFC token; còn lại bỏ |
| B10 | `L2 error_script_classifier` | HTTP 429 `insufficient_quota` bị coi là rate limit (cooldown 15s, thử lại mãi) | 429 + `insufficient_quota`/`insufficient_balance`/`payment_required` xử lý như hết tiền (nhánh 402) |
| B11 | `L2 error_script_rules` `_norm_step` | `cooldown_key(0s)` hợp lệ dạng chuỗi nhưng dạng mapping bị từ chối; xoay key thành no-op | Dạng chuỗi cũng từ chối `seconds <= 0` |
| B12 | `L2 draft_diff_engine` | override capability thiếu `mode` báo thay đổi giả (`TEXT=None`); đổi `supported` không báo | So sánh `{**live, **override}` với `live` |
| B13 | `L2 error_script_classifier` `next_reset_ts`, `routing_selector` | `reset_day="abc"` → ValueError làm hỏng phân loại lỗi | Mặc định `1` khi không phải số |
| B14 | `tests/atoms/test_arch_guard.py::test_b5_no_forbidden_filenames` | Fail khi `data/nh_router.db` (file runtime, gitignored) tồn tại trên máy dev | Chỉ fail nếu file bị git track |
| B15 | `tests/atoms/test_L2_capability_and_gate.py:157` | Kỳ vọng `"Không có VISION"` nhưng mặc định hợp lệ (`supported:true, mode:block`) cho `"VISION Block"` (khớp ATOM.md) | Test sửa kỳ vọng `"VISION Block"` |

## Phát hiện CHƯA sửa (cố ý, cần quyết định của chủ repo)

| ID | Mô tả | Lý do hoãn |
|---|---|---|
| D1 | `crypto_aead._resolve_fernet_key`: không đặt `NH_ROUTER_SECRET_KEY` → khóa Fernet tạm thời mỗi tiến trình, secret trong DB không giải mã được sau restart | Cần quyết định thiết kế (lưu khóa vào `data_dir` hay từ chối mã hóa) |
| D2 | Token daemon mặc định `nh-local-daemon` (`app/config.py`) là hằng công khai | Đổi sang token ngẫu nhiên phá CLI `reload-snapshot`; cần thiết kế `daemon.json` |
| D3 | SSE bare-CR line ending (`stream_live_sse._split_lf`) không tách dòng | Hiếm trong thực tế; cần xử lý ranh giới `\r`|`\n` giữa chunk |
| D4 | `upstream_http_probe` / `stream_*` `aread()` đọc nguyên body không giới hạn (chỉ đọc code, chưa chạy repro) | Chưa verify |

## Chưa verify / chưa review
`repo_*`, `schema_*`, `log_correlation`, `app/cli/tray.py`, `routing_overlay_view`, `draft_verify_commit`, `assistant_nl_*`, `inbound_*`, `outbound_translator`, `bridge_client_pool` chưa được rà soát. L4a/L4b: ~90 request TestClient + probe CLI không tìm thấy bug.

## Lệnh kiểm chứng
```powershell
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -q tests/atoms/test_bugfix_0_3_8.py
C:\Python314\python.exe -m pytest -q tests/atoms tests/integration tests/test_design_spec.py
```
Kết quả sau sửa: xem `CHANGELOG.md` mục `[0.3.8]`.
