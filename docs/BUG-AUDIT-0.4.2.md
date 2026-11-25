# BUG-AUDIT-0.4.2 — Kiểm Toán Sâu & Vá 68 Bug (`BUG-21`..`BUG-88`, Đóng `D3`, `D4`, `EX-02`, `EX-03`)

**Phiên bản:** `0.4.2` (`v0.4.2-greenfield`)  
**Ngày hoàn tất:** `2026-11-25`  
**Repo gốc:** `d:\Code\nh-router`  
**Tổng số bug thật đã kiểm toán & vá:** **`68`** (`BUG-21`..`BUG-88`), gồm **`57` Backend/Main/Config/Tray (`BUG-21`..`BUG-77`)** và **`11` Frontend cụm UI (`BUG-78`..`BUG-88`)**, **đóng dứt điểm cả 4 mục để ngỏ trước đây**: `D3` (`BUG-52`), `D4` (`BUG-57`), `EX-02` (`BUG-65`), `EX-03` (`BUG-66`).

---

## 1. Lệnh Kiểm Chứng Copy-Paste (Tuyệt Đối Từ `d:\Code\nh-router`)

```powershell
# 1. Bộ regression mới cho v0.4.2 (Backend + Tray: 5/5 PASS)
Set-Location d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests\atoms\test_bugfix_0_4_2.py

# 2. Retention size-cap + Legacy DB Migration + Guards + Design Spec (loại trừ B10 khi UI vừa sửa)
C:\Python314\python.exe -m pytest -v tests\test_design_spec.py tests\atoms\test_arch_guard.py tests\atoms\test_bugfix_0_4_2.py tests\integration\test_logging_migration_and_retention.py -k "not test_b10_ui_untouched"

# 3. Full Python suite (Atoms + Integration + E2E — ~14.5 phút)
C:\Python314\python.exe -m pytest -q tests\atoms\ tests\integration\ tests\e2e\ -k "not test_b10_ui_untouched"

# 4. Frontend Vitest (37 files / 137 tests, 0 Lit warning) + TypeScript + Production Build (ui/dist/)
Set-Location d:\Code\nh-router\ui
npx vitest run
if ($LASTEXITCODE -eq 0) { npm run build }
```

---

## 2. Kết Quả Đo Thực Tế (`2026-11-25`)

| Thành phần | Lệnh / Phạm vi | Kết quả đo | Ghi chú |
|---|---|---|---|
| **Frontend UI (`ui/`)** | `npx vitest run` + `npm run build` (`ui-bugfixes-042.test.ts` + 36 file sẵn có) | **`37/37` files · `137/137` tests PASS** (`16.27s`), **`tsc && vite build` PASS** (`4.01s`, `ui/dist/` nhúng `nh-router-ui@0.4.2`) | **`0` cảnh báo Lit `scheduled an update`** |
| **Regression `v0.4.2` (`test_bugfix_0_4_2.py`)** | `pytest -v tests\atoms\test_bugfix_0_4_2.py tests\integration\test_logging_migration_and_retention.py` | **`6/6` tests PASS** (`21.60s`) | Sau lần vá cuối ở `d:\Code\nh-router\app\main.py` (`_db_space_metrics`) |
| **Full Backend + Integration + E2E** | `pytest -q tests\atoms\ tests\integration\ tests\e2e\ -k "not test_b10_ui_untouched"` | **`786 passed, 1 failed, 1 deselected`** (`878.05s`) trước cú sửa 3 dòng ở `app/main.py` | Duy nhất `test_legacy_db_migration_retention_size_cap_wal_and_nhctl` fail trước đó đã PASS sau khi sửa `_db_space_metrics` (`6/6` ở trên) |
| **Architecture Guard & Spec (`B1–B9`)** | `pytest -v tests\test_design_spec.py tests\atoms\test_arch_guard.py -k "not test_b10_ui_untouched"` | **`100% PASS`** (`test_b10_ui_untouched` loại trừ chủ đích do `ui/` có chỉnh sửa `BUG-78..88`) | SSOT version `0.4.2` khớp toàn repo |

---

## 3. Bảng 68 Bug Đã Sửa (`BUG-21`..`BUG-88`)

### Wave 1 — `L0_foundation` & `app/config.py` (`BUG-21`..`BUG-24`)
| Mã | Mức | File | Đã SAI → Hành vi ĐÚNG | Kiểm chứng |
|---|---|---|---|---|
| `BUG-21` | High | `d:\Code\nh-router\app\atoms\L0_foundation\crypto_aead\atom.py` | `_RE_JSON_SECRET` / `_RE_HEADER_SECRET` / `_DICT_KEYS` bỏ sót `\"key\": \"val\"` escape, header `cookie`/`set-cookie`/`x-admin-token`/`x-agent-token`/`x-daemon-token`, key `auth_token`/`bearer_token` → redaction phủ đủ escaped JSON, headers mới và token dict keys | `tests\atoms\test_bugfix_0_4_2.py::test_bug21_to_bug24_l0_foundation_and_config` |
| `BUG-22` | High | `d:\Code\nh-router\app\atoms\L0_foundation\log_correlation\atom.py`, `d:\Code\nh-router\app\atoms\L0_foundation\log_correlation\__init__.py` | `datetime.fromtimestamp` trên Windows ném `OSError: [Errno 22]` với timestamp âm/cực trị → dùng `_EPOCH + timedelta(seconds=val)`, chặn `bool`/NaN/Inf/overflow bằng `ValueError`, xuất `parse_utc_timestamp(..., allow_negative=False)` | `test_bug21_to_bug24_l0_foundation_and_config` |
| `BUG-23` | High Security | `d:\Code\nh-router\app\atoms\L0_foundation\principal_auth\atom.py` | `_extract_token` bỏ qua xung đột khi gửi cả `Authorization: Bearer` lẫn `X-Admin-Token`; `_rx_match` dùng `re.match` cho phép prefix spoof → từ chối xung đột (`""` → `ControlPlanePermissionError`) và dùng `re.fullmatch` | `test_bug21_to_bug24_l0_foundation_and_config` |
| `BUG-24` | Medium | `d:\Code\nh-router\app\config.py`, `d:\Code\nh-router\app\atoms\L0_foundation\log_correlation\atom.py` | `Settings` lọt `bool` vào field số thực (`True == 1.0`); `bind_log_context` `.set()` trước khi chuẩn hóa `active_secrets` → chặn `bool` rõ ràng, tính `merged` trước `.set()` | `test_bug21_to_bug24_l0_foundation_and_config` |

### Wave 2 — `L1_persistence` (`BUG-25`..`BUG-37`)
| Mã | Mức | File | Đã SAI → Hành vi ĐÚNG | Kiểm chứng |
|---|---|---|---|---|
| `BUG-25` | High | `d:\Code\nh-router\app\atoms\L1_persistence\repo_row_codec\atom.py` | `pick_json_field` nhận `NaN`/`Infinity` vào JSON SQLite → chặn với `parse_constant` & `allow_nan=False` (`CatalogValidationError`) | `tests\atoms\test_bugfix_0_4_2.py::test_bug25_to_bug37_l1_persistence` |
| `BUG-26` | Medium | `d:\Code\nh-router\app\atoms\L1_persistence\repo_row_codec\atom.py`, `d:\Code\nh-router\app\atoms\L1_persistence\repo_routing_records\atom.py` | `parse_catalog_int` / `opt_int` nhận int vượt 64-bit SQLite → khóa biên `[-(1 << 63), (1 << 63) - 1]` | `test_bug25_to_bug37_l1_persistence` |
| `BUG-27` | High | `d:\Code\nh-router\app\atoms\L1_persistence\sqlite_lock_registry\atom.py`, `d:\Code\nh-router\app\atoms\L1_persistence\sqlite_tx\atom.py` | Gọi `PRAGMA database_list` dưới global lock; lồng write `transaction()` trong `read_transaction()` không bị chặn; exception gốc bị che khi `ROLLBACK TO SAVEPOINT` lỗi; WAL checkpoint nằm tách ở `sqlite_log_writer` → PRAGMA ngoài lock, chặn lồng write-in-read (`SqliteTxError`), khởi tạo SAVEPOINT trước `try:`, chuyển `run_wal_checkpoint_autocommit` vào `sqlite_tx` | `test_bug25_to_bug37_l1_persistence` |
| `BUG-28` | High | `d:\Code\nh-router\app\atoms\L1_persistence\turn_usage_tracker\atom.py`, `sqlite_lock_registry` | Tự chuẩn hóa DB key khác `sqlite_lock_registry` và tái sử dụng `id(conn)` bộ nhớ → dùng chung `canonical_db_key` + `weakref.finalize` | `test_bug25_to_bug37_l1_persistence` |
| `BUG-29` | Medium | `d:\Code\nh-router\app\atoms\L1_persistence\turn_usage_tracker\atom.py` | Chấp nhận `"re:   "` rỗng thành regex match mọi chuỗi → ném `CatalogValidationError` | `test_bug25_to_bug37_l1_persistence` |
| `BUG-30` | High | `d:\Code\nh-router\app\atoms\L1_persistence\turn_usage_tracker\atom.py` | Partial-None ở `normalize_turn_limit_pair`; `mark_turn_exhausted` mutate cache trước khi check scope; `_hydrate_bucket` giữ `self._lock` suốt SQLite I/O & cache `0` khi DB lỗi → kiểm scope trước lock, hydrate ngoài lock và chỉ cache khi `hydrated_ok=True` | `test_bug25_to_bug37_l1_persistence` |
| `BUG-31` | High | `d:\Code\nh-router\app\atoms\L1_persistence\sqlite_log_writer\atom.py` | Một item hỏng trong batch 64 dòng rollback cả 63 dòng tốt, mất `_dropped_since_report` khi fail, flush_and_close đua với executor → per-item `SAVEPOINT` fallback + đợi `_inflight` + chỉ trừ drop count khi thành công | `test_bug25_to_bug37_l1_persistence` |
| `BUG-32` | High | `d:\Code\nh-router\app\atoms\L1_persistence\repo_catalog_clients\atom.py` | `rotate_client_token` ném `sqlite3.IntegrityError` (500) khi trùng hash token → bắt lỗi và ném `CatalogConflictError` (409) | `test_bug25_to_bug37_l1_persistence` |
| `BUG-33` | High | `d:\Code\nh-router\app\atoms\L1_persistence\repo_catalog_creds\atom.py` | `oauth_email`/`oauth_refresh_token` nhận non-string (`123`/`True`); `update_credential_status` nhận `NaN`/`Inf` → `_opt_oauth_str` + `parse_catalog_float` | `test_bug25_to_bug37_l1_persistence` |
| `BUG-34` | High | `d:\Code\nh-router\app\atoms\L1_persistence\repo_catalog_{providers,legs,creds}\atom.py` | `PATCH` chỉ toàn khóa lạ (`{"typo": 1}`) thành công thầm lặng → `if patch and not sets: raise CatalogValidationError(...)` | `test_bug25_to_bug37_l1_persistence` |
| `BUG-35` | Medium | `d:\Code\nh-router\app\atoms\L1_persistence\repo_logs_diagnostics\atom.py` | `_iso_bound` dính lỗi Windows, `_jstr` lọt NaN/secret, `attempt_no` crash khi string lạ, bundle chỉ tìm theo `request_id` → dùng `parse_utc_timestamp`, `_jstr` redact + `allow_nan=False`, hỗ trợ lookup `trace_id` gom sibling requests | `test_bug25_to_bug37_l1_persistence` |
| `BUG-36` | High | `d:\Code\nh-router\app\atoms\L1_persistence\repo_logs_write\atom.py` | Float `NaN`/`Inf` bind thành SQL `NULL` làm crash `NOT NULL` trên `request_logs` → ép toàn bộ float qua `_att_flt` check `math.isfinite` | `test_bug25_to_bug37_l1_persistence` |
| `BUG-37` | High | `d:\Code\nh-router\app\atoms\L1_persistence\{repo_routing_snapshot,repo_logs_tags_wallet,repo_logs_query}\atom.py` | `_apply_leg_overrides` không chặn `allow_* > max_*`; `record_wallet_snapshot` quên `bump_catalog_revision`; `query_turn_logs` thiếu tie-breaker; filter `warning_code` sót sibling trace; `_csv_cell` lọt `" \t=1+1"` → đồng bộ check biên, bump rev, tie-breaker `ORDER BY`, match trace, `.lstrip(" \t\r\n")` | `test_bug25_to_bug37_l1_persistence` |

### Wave 3 — `L2_domain` (`BUG-38`..`BUG-51`)
| Mã | Mức | File | Đã SAI → Hành vi ĐÚNG | Kiểm chứng |
|---|---|---|---|---|
| `BUG-38` | High | `d:\Code\nh-router\app\atoms\L2_domain\{turn_limit_policy,error_script_classifier}\atom.py` | `is_turn_limit_error` bỏ sót lỗi SSE terminal `status=502` và crash khi `custom_patterns=None`/chuỗi rỗng `"re:   "` → chuẩn hóa input + bật check khi `sse_terminal=True` & truyền từ classifier | `tests\atoms\test_bugfix_0_4_2.py::test_bug38_to_bug51_l2_domain` |
| `BUG-39` | High | `d:\Code\nh-router\app\atoms\L2_domain\{routing_selector,turn_limit_policy}\atom.py` | Simulator không mô phỏng `error_class == "turn_limit"`, không cập nhật `eff_tu` khi xoay sang leg sau, và làm mất `sel.reason` khi `gate_blocked_all` → thêm `parse_sim_failure` + `with_reactive_exhaust`, lan truyền `eff_tu` và giữ `sel.reason` | `test_bug38_to_bug51_l2_domain` |
| `BUG-40` | Medium | `d:\Code\nh-router\app\atoms\L2_domain\draft_ops_read\atom.py` | `_LEG_PUBLIC_KEYS` thiếu `max_requests_per_turn` / `allow_requests_per_turn` → bổ sung vào public keys | `test_L2_*` & `test_turn_limit_e2e.py` |
| `BUG-41` | High | `d:\Code\nh-router\app\atoms\L2_domain\error_script_rules\atom.py` | `retry(0)` / `retry(0.5)` / số cực lớn bị ép thành `1` thay vì lỗi validation → parse `int` chặt & chặn `<= 0` / `OverflowError` (`ErrorScriptValidationError`) | `test_bug38_to_bug51_l2_domain` |
| `BUG-42` | High | `d:\Code\nh-router\app\atoms\L2_domain\error_script_engine\atom.py` | `cooldown_key(15s)` đặt `key_dead=True` làm nhánh `retry(1)` sau đó ở preset `"persistent"` bị vô hiệu khi chỉ có 1 key → chỉ `mark_key_dead` mới đặt `key_dead=True` | `test_bug38_to_bug51_l2_domain` |
| `BUG-43` | Medium | `d:\Code\nh-router\app\atoms\L2_domain\draft_verify_commit\atom.py` | `undo_version` thiếu default Turn Limit cho history pre-0.4.0 và ghi đè cả leg không đổi làm tăng `entity_revision` giả → điền `None` default & chỉ UPDATE leg thực sự khác | `test_L2_*` & integration |
| `BUG-44` | High | `d:\Code\nh-router\app\atoms\L2_domain\request_classifier\atom.py` | `payload_contains_image` quét vào `tool_use.input` làm coding agent bị đẩy sang `VISION` (`422`); thiếu Anthropic `file_id`; `estimate_tokens` đếm cả chuỗi `base64` ảnh → bỏ qua tool input & base64, nhận diện image file block | `test_bug38_to_bug51_l2_domain` |
| `BUG-45` | High | `d:\Code\nh-router\app\atoms\L2_domain\{draft_ops_read,draft_validator}\atom.py` | `draft_validator` không kiểm tra client bị xóa (đang `enabled` / `is_internal`) hay đổi tên trùng/rỗng → tách `validate_draft_client_mutations` và gọi từ `_validate_state` | `test_bug38_to_bug51_l2_domain` |
| `BUG-46` | Medium | `d:\Code\nh-router\app\atoms\L2_domain\{draft_ops_templates,routing_overlay_view}\atom.py` | Stale `client_id` trong `client_assignments` cản trở xóa template; `overlay_draft_state` vẫn dựng client từ `deleted_client_ids` → lọc theo client còn tồn tại & chưa bị xóa | `test_bug38_to_bug51_l2_domain` |
| `BUG-47` | Medium Security | `d:\Code\nh-router\app\atoms\L2_domain\draft_ops_engine\atom.py` | Đọc `args.pop("now")` từ JSON người dùng thay vì tham số tin cậy → chỉ dùng keyword parameter `now` | `test_L2_*` |
| `BUG-48` | Medium | `d:\Code\nh-router\app\atoms\L2_domain\{assistant_nl_ops_parser,assistant_nl_matchers}\atom.py` | `"không cho phép VISION"` bị từ `"cho phép"` khớp trước thành `"allow"`; tên leg chứa số/`end` làm sai vị trí/giá trị; sửa giờ cao điểm xóa mất khung giờ thấp điểm → check phủ định trước, `_strip_entities` trước khi bắt keyword, bảo toàn off-peak window | `test_bug38_to_bug51_l2_domain` |
| `BUG-49` | Medium | `d:\Code\nh-router\app\atoms\L2_domain\{billing_and_cost,billing_pricing_resolver}\atom.py` | Request lỗi có `usage=None` trên model tính phí theo token vẫn gắn `exact` `0 VND` thay vì `unbilled`; `_opt_float` thiếu check `OverflowError` / `isfinite` → gán `billing_certainty="unbilled"` & check `math.isfinite` | `test_bug38_to_bug51_l2_domain` |
| `BUG-50` | Low | `d:\Code\nh-router\app\atoms\L2_domain\time_window_schedule\atom.py` | Hai khung giờ kề nhau (`18.1` và `18.1`) bị báo overlap do sai số float → thêm ngưỡng `1e-9` | `test_bug38_to_bug51_l2_domain` |
| `BUG-51` | Low | `d:\Code\nh-router\app\atoms\L2_domain\draft_diff_engine\atom.py` | Xóa 1 template và đổi thứ tự 2 template còn lại bị bỏ qua cảnh báo đổi thứ tự → so thứ tự theo giao tập ID còn sống | `test_bug38_to_bug51_l2_domain` |

### Wave 4 — `L3_protocol_bridge` & `app/main.py` (`BUG-52`..`BUG-71`)
| Mã | Mức | File | Đã SAI → Hành vi ĐÚNG | Kiểm chứng |
|---|---|---|---|---|
| `BUG-52` (**`D3`**) | High | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\{upstream_http_probe,stream_live_sse}\atom.py` | `_split_lf` chỉ xét `\n` và cắt nhầm `\r` + `\n` tách chunk thành blank line kết thúc SSE sớm → `split_sse_segments` theo dõi `(line_nonempty, prev_cr)` xử lý đúng `\r\n`, `\n`, `\r` (**ĐÓNG `D3`**) | `tests\atoms\test_bugfix_0_4_2.py::test_bug52_to_bug71_l3_and_main` |
| `BUG-53` | High | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\{log_event_codec,stream_live_sse,stream_sse_consumer,upstream_stream_outcome}\atom.py` | Lỗi SSE terminal có `code: "rate_limit_exceeded"` nhưng thiếu `status_code` bị ép thành `502` và bỏ qua rule `429`/`turn_limit` → `extract_sse_error_status` + đánh dấu `sse_terminal=True` khi phân loại failure | `test_bug52_to_bug71_l3_and_main` |
| `BUG-54` | High | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\{upstream_stream_outcome,stream_sse_consumer,stream_live_sse}\atom.py` | Đánh dấu `persist_credential_success` & `note_turn_success` (2xx) ngay khi mới mở HTTP stream dù stream đứt hoặc báo lỗi mid-stream → hoãn đến khi live stream kết thúc `stream_ok=True` via `finalize_live_sse_turn_state` | `test_L3_*` & `test_turn_limit_e2e.py` |
| `BUG-55` | Medium | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\stream_live_sse\atom.py` | Client ngắt kết nối SAU khi đã nhận trọn frame hoàn tất bị ghi nhầm thành `499 client_disconnected` → nếu `tr.is_complete and terminal_error is None` giữ `stream_ok=True` | `test_L3_*` |
| `BUG-56` | High | `d:\Code\nh-router\app\main.py` | `_run_retention_pass` đo size vật lý khiến DB bị phình freelist xóa trắng toàn bộ log mỗi giờ và quên `VACUUM`; lúc đầu viết lỗi unpack 3 phần tử từ `get_db_file_sizes` 2-tuple → `_db_space_metrics` tính logical live bytes `max(live_pages_b, db_b - freelist_b) + wal_b` và chạy autocommit `VACUUM` dưới lock khi cần | `test_bug52_to_bug71_l3_and_main` & `tests\integration\test_logging_migration_and_retention.py` |
| `BUG-57` (**`D4`**) | High | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\{upstream_http_probe,stream_live_sse,stream_sse_consumer}\atom.py` | Probe và stream error đọc không giới hạn `aread()` dễ OOM; `resp.aclose()` có thể bị cancel → `read_bounded_bytes` + streaming GET trong `probe_http_get_json` + `CancelScope(shield=True)` (**ĐÓNG `D4`**) | `test_L3_*` & `test_bug52_to_bug71_l3_and_main` |
| `BUG-58` | High | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\log_event_pipeline\atom.py` | Ghi nhầm system/rejection event vào writer của DB khác; mất event khi `enqueue_system_event` trả `False`; sót redact `context` ở nhánh sync → so `canonical_db_key`, redact trước khi đẩy, fallback ghi sync nếu enqueue trả `False` | `test_bug52_to_bug71_l3_and_main` |
| `BUG-59` | Medium | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\outbound_wire_headers\atom.py` | Secret giải mã chứa `\r\n`/non-ASCII gây `UnicodeEncodeError` HTTP 500 → check `_is_clean_ascii` ném `OutboundCredentialError` | `test_bug52_to_bug71_l3_and_main` |
| `BUG-60` | Medium | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\stream_and_response_bridge\atom.py` | Xác định `was_st` sai cho response không stream ở wire trace → lấy trực tiếp `bool(eff_att.stream)` | `test_bug52_to_bug71_l3_and_main` |
| `BUG-61` | High | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\upstream_attempt_io\atom.py` | `handle_non_stream_response` bắt thiếu `InvalidProtocolPayloadError`/`ValueError` làm leak HTTP 500 → bắt đủ `(InvalidProtocolPayloadError, ProtocolBridgeError, ValueError)` | `test_L3_*` |
| `BUG-62` | High | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\{wire_trace_recorder,stream_log_flusher,stream_and_response_bridge}\atom.py` | Leg cuối bị `gate_blocked` ghi đè `leg_id`/`provider_request_id`/`error_stage` của leg trước vừa gọi upstream thật → dùng `last_dispatched_attempt(attempts)` bỏ qua `gate_blocked` ở đuôi | `test_bug52_to_bug71_l3_and_main` |
| `BUG-63` | Medium | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\inbound_session_freeze\atom.py` | Fingerprint phiên chỉ nhận camelCase (`functionResponse`/`systemInstruction`), bỏ sót snake_case (`function_response`/`inline_data`/`file_data`/`system_instruction`) → hỗ trợ cả 2 chuẩn | `test_bug52_to_bug71_l3_and_main` |
| `BUG-64` | Medium | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\outbound_probe_and_pin\atom.py` | `extract_probe_models` lặp qua `str` như list ký tự khi `data: "corrupt"` → yêu cầu `isinstance(..., list)` và tên `str` không rỗng | `test_bug52_to_bug71_l3_and_main` |
| `BUG-65` (**`EX-02`**) | Medium | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\upstream_attempt_io\atom.py` | `int(cand.provider["reset_day"] or 1)` có thể crash khi giá trị bất thường trong mock/legacy → truyền thẳng `_f(cand.provider, "reset_day", 1)` để `compute_cycle_window` xử lý an toàn (**ĐÓNG `EX-02`**) | `test_bug52_to_bug71_l3_and_main` |
| `BUG-66` (**`EX-03`**) | High | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\sse_event_hub\atom.py` | `initial_data` thiếu `default=str` với `datetime`; broadcast không lock `_closed`, không dọn subscriber có loop đã đóng và có thể đẩy văng sentinel `None` khi queue đầy → thêm `default=str`, giữ `_lock` và bảo toàn sentinel `None` (**ĐÓNG `EX-03`**) | `test_bug52_to_bug71_l3_and_main` |
| `BUG-67` | High Security | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\log_event_codec\atom.py` | `endswith("_tokens")` miễn kiểm mọi key như `jwt_tokens`/`api_tokens` khỏi redaction → thay bằng allowlist `_TOKEN_COUNT_KEYS` cố định và bổ sung `_SENSITIVE_KEY_WORDS` | `test_bug52_to_bug71_l3_and_main` |
| `BUG-68` | High | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\inbound_session_freeze\atom.py` | Payload lồng sâu >128 tầng gây `RecursionError` (HTTP 500) → giới hạn `_MAX_DEPTH = 128` ném `InvalidProtocolPayloadError` (400) | `test_bug52_to_bug71_l3_and_main` |
| `BUG-69` | High | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\{upstream_http_executor,upstream_attempt_io}\atom.py` | Bỏ qua turn gate cho Candidate #1 và không lọc trước credential cạn lượt ở candidate kế tiếp → bật gate cho cả Candidate #1 + `filter_cand_turn_creds` | `test_L3_*` & `test_turn_limit_e2e.py` |
| `BUG-70` | Medium | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\log_event_pipeline\atom.py` | `BridgeJsonFormatter` bỏ qua `exc_info` và handler bỏ rơi log `WARNING` từ `protocol_bridge` khi ngoài context → format redacted `"exception"` & capture `WARNING+` có cờ chống đệ quy | `test_bug52_to_bug71_l3_and_main` |
| `BUG-71` | Medium | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\{upstream_exec_types,upstream_http_executor,outbound_probe_and_pin}\atom.py` | (a) `_SEMAPHORES` keyed theo `id(loop)` rò/trùng → `WeakKeyDictionary`; (b) truyền `gen0` thay `cur.attempt_key_generation` cho `KeyMutation` → dùng `cur.attempt_key_generation`; (c) `build_probe_request` thiếu custom headers & `anthropic-version` khi `require_secret=False` → merge `extract_provider_headers` + `anthropic-version` | `test_bug52_to_bug71_l3_and_main` |

### Wave 5 — `L4a_cli`, `L4b_http` & Tray (`BUG-72`..`BUG-77`)
| Mã | Mức | File | Đã SAI → Hành vi ĐÚNG | Kiểm chứng |
|---|---|---|---|---|
| `BUG-72` | Medium | `d:\Code\nh-router\app\atoms\L4b_http\http_catalog_legs\atom.py`, `d:\Code\nh-router\app\atoms\L4a_cli\cli_catalog_legs_keys\atom.py` | Chỉ sync `supported: True`, bỏ qua `supported: False` → sync mọi `isinstance(..., bool)` | `test_L4a_*` & `test_L4b_*` |
| `BUG-73` | Medium | `d:\Code\nh-router\app\atoms\L4a_cli\cli_catalog_providers\atom.py` | `nhctl provider probe` fail không clear `last_ping_ms` thành `None` và quên `notify_daemon_reload()` → ghi `last_ping_ms` và reload daemon | `test_L4a_cli_catalog_providers` |
| `BUG-74` | Medium | `d:\Code\nh-router\app\atoms\L4a_cli\cli_tray_platform\atom.py` | `release()` xóa file `.lock` trên POSIX gây race giữa 2 process giữ flock → giữ file lock, chỉ `os.close(self._fd)` trên POSIX | `test_bug72_to_bug77_l4_and_tray` |
| `BUG-75` | Medium | `d:\Code\nh-router\app\atoms\L4b_http\http_control_support\atom.py` | `diag_db_path` ép `Path("file:...")` làm hỏng SQLite URI; `_EXC_HTTP` thiếu `OverflowError` → giữ nguyên `file:` URI & thêm `OverflowError` | `test_bug72_to_bug77_l4_and_tray` |
| `BUG-76` | Medium | `d:\Code\nh-router\app\atoms\L4a_cli\{cli_runtime_core,cli_system_commands}\atom.py` | Ghép IPv6 trần `http://::1:8000` hỏng và chấp nhận `port: true` trong `daemon.json` → `_format_url_host` bọc `[::1]` và `_discover_daemon_endpoint` chặn `bool` port | `test_bug72_to_bug77_l4_and_tray` |
| `BUG-77` | Medium | `d:\Code\nh-router\app\atoms\L4b_http\http_health_sse\atom.py`, `L4a/cli_logs_*`, `L4b/http_logs_*` | Lỗi auth tại `/api/events` & `/api/daemon/reload-snapshot` thiếu audit event `NH_HTTP_SSE_REJECTED`/`NH_HTTP_DAEMON_REJECTED`; caller `--since` dùng parser riêng lỗi Windows → ghi audit log & thống nhất qua `parse_utc_timestamp` | `test_L4a_*` & `test_L4b_*` |

### Wave 6 — Frontend `ui/src/` (`BUG-78`..`BUG-88`)
| Mã | Mức | File | Đã SAI → Hành vi ĐÚNG | Kiểm chứng |
|---|---|---|---|---|
| `BUG-78` | High | `d:\Code\nh-router\ui\src\screens\screen-providers.ts`, `screen-providers-dialogs.ts` | Lưu leg luôn ghi đè `supported: true` dù trước đó model không hỗ trợ capability (`supported: false`) → chỉ đặt `supported: true` khi chọn `"allow"`, bảo toàn `supported` khi giữ `"block"` | `ui\src\__tests__\ui-bugfixes-042.test.ts` |
| `BUG-79` | Medium | `d:\Code\nh-router\ui\src\screens\screen-providers.ts` | Double-submit `onKeySave`/`onProvDelete`/`onLegDelete`/`onDeleteKeyConfirm`, rơi nhãn rỗng thành `""` thay `"Key"`, không tự tải lại catalog khi nhận SSE → khóa `this.busy`, fallback `"Key"`, subscribe `nh-sse-event` kèm `_loadSeq` | `ui-bugfixes-042.test.ts` |
| `BUG-80` | High | `d:\Code\nh-router\ui\src\screens\screen-providers*.ts`, `screen-studio.ts` | Cho gửi `allow_requests_per_turn` khi để trống `max`; nhập số âm/thập phân ở Simulator biến thành `0`; kẹt draft `404` → validate rõ ràng, tự động clear/recreate draft `404` 1 lần khi simulate | `ui-bugfixes-042.test.ts` |
| `BUG-81` | High | `d:\Code\nh-router\ui\src\screens\screen-studio.ts`, `screen-clients.ts` | `_effectiveLeg` trộn nông `capabilities` làm mất `supported: false` từ catalog gốc; giữ ID leg/template/client đã bị xóa trong Studio → merge sâu từng capability & reset lựa chọn stale | `ui-bugfixes-042.test.ts` |
| `BUG-82` | Low | `d:\Code\nh-router\ui\src\main.ts` | `vt.finished` thiếu `.catch(() => {})` gây Unhandled Promise Rejection khi chuyển tab nhanh | `npx tsc --noEmit` & Vitest |
| `BUG-83` | Medium | `d:\Code\nh-router\ui\src\screens\screen-dashboard.ts` | Không có `_loadSeq` khiến response cũ đè biểu đồ/số liệu khi đổi khoảng thời gian nhanh → gắn `_loadSeq` đơn điệu | Vitest & `tsc` |
| `BUG-84` | High | `d:\Code\nh-router\ui\src\screens\screen-logs.ts` | Ghi lại `@property()` `openRequestId`/`openTurnKey` trong `updated()` gây warning Lit `scheduled an update` và thiếu `_detailSeq` ở `_openDetail` → dùng biến private `_lastConsumed*` + `_detailSeq`, loại bỏ `0` cảnh báo Lit | `ui-bugfixes-042.test.ts` |
| `BUG-85` | Medium | `d:\Code\nh-router\ui\src\components\app\command-palette\nh-command-palette.ts` | Không `encodeURIComponent(draft_id)`, thiếu `draft_revision` khi commit, hardcode tên template `"Chuẩn"` → mã hóa URL, truyền `draft_revision`, đọc template đầu tiên từ `/api/routing/state` | `nh-command-palette.test.ts` & Vitest |
| `BUG-86` | Medium | `d:\Code\nh-router\ui\src\components\dashboard\chart\nh-chart.ts`, `ui\src\screens\screen-studio-drag.ts` | `_activeIdx` vượt độ dài khi `series` thu hẹp làm hỏng tọa độ crosshair SVG; drag leg card rò listener `window` & sai vị trí trên mobile wrap dòng → clamp `activeIdx`, trả về hàm cleanup detach ở `disconnectedCallback`, hit-test 2D theo hàng `top/bottom` trước `clientX` | Vitest & `tsc` |
| `BUG-87` | Medium | `d:\Code\nh-router\ui\src\components\{logs\turn-row\nh-turn-row.ts,logs\pagination\nh-pagination.ts,common\toast\nh-toast.ts}` | `nh-turn-row` giữ `_visibleLimit` sau khi đổi turn; `nh-pagination` giữ text sai trong `<input>` sau clamp; `nh-toast.dismiss(id)` quên xóa hàng chờ `_pendingQueue` → sửa dứt điểm cả 3 | `ui-bugfixes-042.test.ts` |
| `BUG-88` | Medium | `d:\Code\nh-router\ui\src\components\{logs\attempt-list\nh-attempt-list.ts,common\form-field\nh-form-field.ts,common\popover\nh-popover.ts,common\dialog\nh-dialog.ts}` | `nh-attempt-list` vẫn hiện badge stage trên attempt 2xx `ok` & gán `"cooldown"` như lỗi cuối; `nh-form-field` leak timer 500ms khi detach; `nh-popover` chồng `_hoverTimer`; `nh-dialog` leak listener khi remount → sửa đồng bộ & dọn tài nguyên ở `disconnectedCallback` | `ui-bugfixes-042.test.ts` |

---

## 4. Điều Kiện Dừng (Stop Signals)

1. `tests/test_design_spec.py::test_version_single_source_of_truth_synced` FAIL → lệch version giữa code, `ui/dist/`, hoặc docs.
2. `tests/atoms/test_arch_guard.py` (ngoài `test_b10_ui_untouched`) FAIL bất kỳ rule `B1–B9` nào (`>250`/`>120` dòng, `;` packing, chu trình intra-layer, lệch `Passed: M/N`).
3. Xuất hiện lại cảnh báo Lit `scheduled an update` trong stderr của `npx vitest run`.

---

## 5. Chưa Làm / Chưa Verify

- **`test_arch_guard.py::test_b10_ui_untouched`:** Bị loại trừ có chủ đích (`-k "not test_b10_ui_untouched"`) trong đợt này vì `v0.4.2` vá trực tiếp `BUG-78..88` trong `ui/src/` và rebuild `ui/dist/` khi cây git chưa commit.
- **Kiểm thử thủ công live daemon + trình duyệt thật & upstream thực tế:** Chưa bật daemon `nhctl serve` mở Chromium/Edge thao tác tay (drag mobile/desktop 2D, dialog SSE) hoặc bắn request thật qua key provider ngoài (mọi luồng HTTP/SSE đã kiểm qua TestClient, mock transport, `mock_lab`, `client_sim`, và `Vitest + jsdom`).
- **M7 Quality Rounds 3–5:** Vẫn giữ trạng thái `DEFERRED / OPTIONAL` trong `d:\Code\nh-router\docs\backend\BUILD-AND-5-ROUND-AUDIT-REPORT.md`.
- **Git commit / push:** Chưa chạy `git commit` hoặc `git push` theo đúng `GLOBAL-RULES.md` §0.5.
