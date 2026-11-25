# BUG-BACKLOG-0.3.8 — 25 Bug Còn Lại Từ Đợt Kiểm Toán 45 Bug (2026-11-25)

> **Đọc cho Agent.** Nguồn gốc: đợt kiểm toán sâu 4 luồng Teamwork (`2026-11-25`) phát hiện tổng cộng **45 bug thật** trên toàn dự án. Bản **`0.3.8`** đã ưu tiên vá tận gốc **20 bug (`BUG-01`..`BUG-20`)** — xem [`SPEC.md`](../SPEC.md) và [`CHANGELOG.md`](../CHANGELOG.md). File này lưu đầy đủ **25 bug còn lại (`REM-01`..`REM-25`)** kèm 4 điểm phụ nhỏ (`EX-01`..`EX-04`).
>
> **Cập nhật hoàn tất (`v0.3.9`, `2026-11-25`):** Toàn bộ **25/25 bug (`REM-01`..`REM-25`)** cùng **`EX-01` và `EX-04`** **ĐÃ ĐƯỢC VÁ & XÁC MINH** trong bản **`0.3.9`** (`ui/dist/` đã rebuild nhúng `"0.3.9"`). Riêng **`EX-02`** (`upstream_stream_outcome/atom.py:220`) và **`EX-03`** (`sse_event_hub/atom.py:99`) giữ trạng thái **`DEFERRED / OUT-OF-SCOPE`**.
>
> - **Repo root:** `d:\Code\nh-router` · **Python:** `C:\Python314\python.exe` · **Frontend:** `d:\Code\nh-router\ui`
> - **Baseline đo tại mốc `2026-11-25` (khi lập backlog `v0.3.8`):**
>   - Backend `0.3.8`: `100/100` Micro-Atoms `APPROVED`; `tests/test_design_spec.py` `14/14` PASS; full backend `733/734` PASS (`733/733` ngoài `test_b10_ui_untouched`).
>   - Frontend `0.3.8`: `35/35` file, `114/114` Vitest PASS; `ui/dist/` `"0.3.8"`.
> - **Kết quả đo thực tế sau khi vá xong ở `v0.3.9` (`2026-11-25`):**
>   - Backend `0.3.9`: `100/100` Micro-Atoms `APPROVED`; `tests/test_design_spec.py` **`14/14` PASS**; `tests/atoms/test_arch_guard.py` **`9/10` PASS** (`B1–B9` 100% PASS); Tier 5 E2E **`24/24` PASS**; full backend **`765/766` PASS** (**`765/765`** ngoài `test_b10_ui_untouched`).
>   - Frontend `0.3.9`: **`35/35` file, `129/129` Vitest PASS** (`11.96s`); `npx tsc --noEmit` exit `0`; `npm run build` (`3.29s`, `ui/dist/` nhúng `"0.3.9"`).
> - **Phân bổ 25 bug (`24` Medium, `1` Low — tất cả `ĐÃ VÁ — v0.3.9`):**
>   - Nhóm A (`L0_foundation` / `L1_persistence` / `L2_domain`): **7 bug** (`REM-01`..`REM-07`) — **`ĐÃ VÁ — v0.3.9`**
>   - Nhóm B (`L3_protocol_bridge` & `app/main.py`): **6 bug** (`REM-08`..`REM-13`) — **`ĐÃ VÁ — v0.3.9`**
>   - Nhóm C (`L4a_cli`, `L4b_http` & System Tray): **7 bug** (`REM-14`..`REM-20`) — **`ĐÃ VÁ — v0.3.9`**
>   - Nhóm D (Frontend `ui/src/` & Hợp đồng UI↔Backend): **5 bug** (`REM-21`..`REM-25`) — **`ĐÃ VÁ — v0.3.9`**

---

## 1. Bảng Tra Cứu Nhanh 25 Bug (`REM-01`..`REM-25`)

| ID | Mức độ | Nhóm / Nguồn gốc | Đường dẫn:dòng (mốc `0.3.8`) | Tóm tắt lỗi | Trạng thái (`v0.3.9`) |
|---|---|---|---|---|---|
| `REM-01` | Medium | A · Explorer 1 #6 (`L1/repo_logs_write`) | `d:\Code\nh-router\app\atoms\L1_persistence\repo_logs_write\atom.py:196-210` | `record_request_log` gặp `status_code=None`/`latency_ms=None` gây `TypeError`, rollback cả batch | **ĐÃ VÁ — v0.3.9** (`test_L1_repo_logs_write.py` `5/5`) |
| `REM-02` | Medium | A · Explorer 1 #7 (`L1/repo_catalog_providers`) | `d:\Code\nh-router\app\atoms\L1_persistence\repo_catalog_providers\atom.py:164-171,176-198` | `create_provider`/`update_provider` truyền `None` cho `plan_name`/3 cột `TEXT NOT NULL` khác gây HTTP `409` | **ĐÃ VÁ — v0.3.9** (`test_L1_repo_catalog_providers.py` `4/4`) |
| `REM-03` | Medium | A · Explorer 1 #8 (`L1/repo_catalog_legs`) | `d:\Code\nh-router\app\atoms\L1_persistence\repo_catalog_legs\atom.py:149,213` | `create_leg`/`update_leg` không kiểm tra `capabilities`/`catalog_capabilities`, lọt `mode="bogus"` | **ĐÃ VÁ — v0.3.9** (`test_L1_repo_catalog_legs.py` `5/5`, Tier 5 `24/24`) |
| `REM-04` | Medium | A · Explorer 1 #9 (`L1/repo_logs_tags_wallet`) | `d:\Code\nh-router\app\atoms\L1_persistence\repo_logs_tags_wallet\atom.py:89,124-143` | `_del_batch` xóa `routing_versions` thiếu `ORDER BY version ASC`, có thể lệch với `fold_rows` | **ĐÃ VÁ — v0.3.9** (`test_L1_repo_logs_tags_wallet.py` `5/5`) |
| `REM-05` | Medium | A · Explorer 1 #10 (`L2/error_script_rules`) | `d:\Code\nh-router\app\atoms\L2_domain\error_script_rules\atom.py:128` | `_norm_step` để lọt `seconds=nan`/`inf` ở dạng mapping vì `<= 0` trả `False` | **ĐÃ VÁ — v0.3.9** (`test_L2_error_script_rules.py` `3/3`) |
| `REM-06` | Medium | A · Explorer 1 #11 (`L2/assistant_ask_nl`) | `d:\Code\nh-router\app\atoms\L2_domain\assistant_ask_nl\atom.py:32,47` | `ask_natural_language` gán cứng `actor_id="assistant:cmdk"` dù caller là `external_agent` | **ĐÃ VÁ — v0.3.9** (`test_L2_assistant_ask_nl.py` `7/7`) |
| `REM-07` | Medium | A · Explorer 1 #12 (`L2/draft_validator`) | `d:\Code\nh-router\app\atoms\L2_domain\draft_validator\atom.py:130-135` | `_validate_state` từ chối `error_script: None` trong `leg_overrides`, lệch `overlay_draft_state` | **ĐÃ VÁ — v0.3.9** (`test_L2_draft_validator.py` `4/4`) |
| `REM-08` | Medium | B · Explorer 2 #7 (`L3/stream_and_response_bridge` + 2 atom) | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\stream_and_response_bridge\atom.py:44-63,162-164` | Stream lỗi đánh rơi `StreamConsumerResult.wire_trace` & `StreamPreByteFailure.terminal_error` | **ĐÃ VÁ — v0.3.9** (`test_L3_*` + `redact_nested_secrets`) |
| `REM-09` | Medium | B · Explorer 2 #8 (`L3/upstream_http_executor`, `upstream_stream_outcome`) | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\upstream_stream_outcome\atom.py:165-174,186` | `request_attempts.latency_ms` chỉ đo tới lúc nhận header `200`, thiếu thời gian đọc stream/`504` | **ĐÃ VÁ — v0.3.9** (`test_L3_upstream_http_executor.py` `19/19`, `stream_sse_consumer` `7/7`) |
| `REM-10` | Medium | B · Explorer 2 #9 (`L3/stream_live_sse`) | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\stream_live_sse\atom.py:210-217` | Mid-stream timeout gán cứng HTTP `502` thay vì `504` và bỏ sót `tr.warnings` trên `AttemptTrace` | **ĐÃ VÁ — v0.3.9** (`test_L3_stream_live_sse.py` `9/9`) |
| `REM-11` | Medium | B · Explorer 2 #10 (`app/main.py`, `L3/log_event_pipeline`) | `d:\Code\nh-router\app\main.py:170-263`, `log_event_pipeline/atom.py:105-124` | `lifespan` rò task/file handle nếu startup lỗi; `"app"` logger ở `NOTSET` làm rớt `DEBUG` JSONL | **ĐÃ VÁ — v0.3.9** (`test_app_main.py` + `test_L3_log_event_pipeline.py` `5/5`) |
| `REM-12` | Medium | B · Explorer 2 #11 (`L3/stream_log_flusher`) | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\stream_log_flusher\atom.py:151-166` | Phần còn lại sau `BUG-03`: khi `await fut` trả `None` bị return sớm, bỏ qua hook & `SqliteTxError` | **ĐÃ VÁ — v0.3.9** (`test_L3_stream_log_flusher.py` `3/3`) |
| `REM-13` | Medium | B · Explorer 2 #12 (`L3/upstream_http_probe`, `bridge_diagnostics`) | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\upstream_http_probe\atom.py:139-145` | RC11 `400` retry hoàn nguyên `ctx.attempt_no`; `emit_bridge_warnings` ngoài vòng lặp mất `attempt_no` | **ĐÃ VÁ — v0.3.9** (`test_L3_upstream_attempt_io.py` `6/6`, `bridge_diagnostics` `4/4`) |
| `REM-14` | Medium | C · Explorer 3 #5 (`L4a/cli_catalog_legs_keys`) | `d:\Code\nh-router\app\atoms\L4a_cli\cli_catalog_legs_keys\atom.py:94-121` | `nhctl leg update --max-context` nổ `Invalid context/output bounds` (lệch parity HTTP `PATCH`) | **ĐÃ VÁ — v0.3.9** (`test_L4a_cli_catalog_legs_keys.py` `3/3`) |
| `REM-15` | Medium | C · Explorer 3 #6 (`L4a/cli_catalog_providers`) | `d:\Code\nh-router\app\atoms\L4a_cli\cli_catalog_providers\atom.py:129,151` | `nhctl provider add/update --base-url` sai thoát `EXIT_NETWORK (6)` thay vì `EXIT_VALIDATION (2)` | **ĐÃ VÁ — v0.3.9** (`test_L4a_cli_catalog_providers.py` `4/4`, SSRF exit `6` preserved) |
| `REM-16` | Medium | C · Explorer 3 #8 (`L4a/cli_tray_app`) | `d:\Code\nh-router\app\atoms\L4a_cli\cli_tray_app\atom.py:231-236` | `nhctl tray` thoát `EXIT_OK (0)` ngay cả khi `run_tray()` thất bại trả `1` | **ĐÃ VÁ — v0.3.9** (`test_L4a_cli_tray_app.py` `5/5`) |
| `REM-17` | Medium | C · Explorer 3 #9 (`L4a/cli_tray_platform`) | `d:\Code\nh-router\app\atoms\L4a_cli\cli_tray_platform\atom.py:216-250` | `configure_tray_logging` chồng trùng `excepthook` và tạo file DB rỗng `0` bảng khi crash sớm | **ĐÃ VÁ — v0.3.9** (`test_L4a_cli_tray_platform.py` `8/8`) |
| `REM-18` | Medium | C · Explorer 3 #10 (`L4b/http_agent_auth`) | `d:\Code\nh-router\app\atoms\L4b_http\http_agent_auth\atom.py:48-73` | `require_agent_ctx` chấp nhận 2 header auth xung đột và không log `NH_HTTP_CTRL_REJECTED` | **ĐÃ VÁ — v0.3.9** (`test_L4b_http_agent_auth.py` `4/4`) |
| `REM-19` | Medium | C · Explorer 3 #11 (`L4a/cli_logs_ask`) | `d:\Code\nh-router\app\atoms\L4a_cli\cli_logs_ask\atom.py:39-54` | `nhctl logs requests\|turns\|export --since -5` nhận timestamp âm (`EXIT_OK`), lệch HTTP | **ĐÃ VÁ — v0.3.9** (`test_L4a_cli_logs_ask.py` `6/6`) |
| `REM-20` | Low | C · Explorer 3 #12 (`L4a/cli_system_commands`) | `d:\Code\nh-router\app\atoms\L4a_cli\cli_system_commands\atom.py:193-213` | `nhctl serve --port 0/70000` sửa `os.environ` trước rồi nổ `EXIT_INTERNAL (7)` thay vì `2` | **ĐÃ VÁ — v0.3.9** (`test_L4a_cli_system_commands.py` `4/4`) |
| `REM-21` | Medium | D · `UI-04` (`ui/nh-error-script-dialog`, `nh-segmented`) | `d:\Code\nh-router\ui\src\components\studio\error-script-dialog\nh-error-script-dialog.ts:143` | Từ trạng thái `"custom"` không bấm quay lại preset `"Chuẩn"` (`"standard"`) được | **ĐÃ VÁ — v0.3.9** (`nh-segmented.test.ts` `7/7`, `nh-error-script-dialog.test.ts` `4/4`) |
| `REM-22` | Medium | D · `UI-05` (`ui/screen-logs`, `nh-quick-filter`) | `d:\Code\nh-router\ui\src\screens\screen-logs.ts:288-311,535-541,651-658` | `_load()` thiếu sequence guard (race đổi tab), double fetch khi xóa lọc, `turnChildren` cũ khi SSE về | **ĐÃ VÁ — v0.3.9** (`ui-bugfixes.test.ts` `10/10`) |
| `REM-23` | Medium | D · `UI-06` (`ui/screen-providers-dialogs`) | `d:\Code\nh-router\ui\src\screens\screen-providers-dialogs.ts:125` | Dropdown protocol thiếu `"openai_responses"` và `"gemini_v1beta"`, mở sửa bị chọn nhầm `"Anthropic"` | **ĐÃ VÁ — v0.3.9** (`screens.test.ts` `11/11`) |
| `REM-24` | Medium | D · `UI-07` (`ui/screen-studio`, `draft-store`, `nh-command-palette`) | `d:\Code\nh-router\ui\src\screens\screen-studio.ts:95-105,563`, `draft-store.ts:62-84` | Nháp rỗng từ `"Mô phỏng"` kẹt `base_version` cũ gây `409` sau `⌘K`/Undo/external commit | **ĐÃ VÁ — v0.3.9** (`nh-command-palette.test.ts` `3/3`, `regressions.test.ts` `8/8`) |
| `REM-25` | Medium | D · `UI-08` (`ui/screen-clients`, `nh-assign-cell`) | `d:\Code\nh-router\ui\src\screens\screen-clients.ts:241-257`, `nh-assign-cell.ts:25-27` | `_stageAssign` lỗi (`409`) nhưng `<select>` vẫn giữ giá trị bị từ chối trong DOM | **ĐÃ VÁ — v0.3.9** (`ui-bugfixes.test.ts` `10/10`) |

---

## 2. Chi Tiết 25 Bug Theo Nhóm (Kèm Bối Cảnh `B1–B10` & Cách Sửa)

### Nhóm A — `L0_foundation`, `L1_persistence`, `L2_domain` (`REM-01`..`REM-07`)

#### `REM-01` (`Medium`) — `record_request_log` nổ `TypeError` khi attempt chứa giá trị `None`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L1_persistence\repo_logs_write\atom.py:196-210` (`225L` → `~229L`, trong trần `250L`)
- **Triệu chứng / Tái hiện:** Gọi `record_request_log(conn, {"request_id": "r1"}, attempts=[{"leg_id": "L1", "status_code": None}])` ném `TypeError: int() argument must be a string, a bytes-like object or a real number, not 'NoneType'`. Trong `AsyncSqliteLogWriter._flush_batch_sync`, lỗi này làm rollback cả batch (tối đa 64 requests).
- **Nguyên nhân gốc:** Dòng 156–157 kiểm tra `None` ở cấp `log_data`, nhưng dòng 196–210 gọi trực tiếp `int(att.get("status_code", 0))` / `float(att.get("latency_ms", 0.0))` — fail khi key tồn tại nhưng mang giá trị `None`.
- **Hướng sửa (`B1–B10`):** Thêm 2 helper `_att_int(att, key, default=0)` và `_att_flt(att, key, default=0.0)` trả `default` khi `att.get(key) is None`, áp dụng tại dòng 196–210.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`atom.py:107-120,211-226`, `240L`, `tests/atoms/test_L1_repo_logs_write.py` `5/5` PASS).

#### `REM-02` (`Medium`) — `create_provider`/`update_provider` trả `409 NOT NULL` khi truyền `None` cho 4 cột `TEXT NOT NULL`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L1_persistence\repo_catalog_providers\atom.py:164-171,176-198` (**`249L` — sát trần `250L`**)
- **Triệu chứng / Tái hiện:** `create_provider(conn, {..., "plan_name": None})` hoặc `update_provider(conn, pid, {"plan_name": None})` (tương tự với `last_balance_raw`, `quota_source_note`, `last_ping_status`) ném `CatalogConflictError: Provider conflict: NOT NULL constraint failed: providers.plan_name` (HTTP `409`).
- **Nguyên nhân gốc:** `_PROV_EMPTY_STR` định nghĩa 7 cột `TEXT NOT NULL DEFAULT ''`, nhưng `_coerce_prov_scalar` và `create_provider` chỉ ép rỗng 3 cột (`topup_url`, `manage_url`, `balance_api_path`).
- **Hướng sửa (`B1–B10`):** Thu gọn định dạng tuple `_PROV_FLT` ở dòng 74–85 về 3 dòng để giữ file `<= 245L`, bổ sung đủ `*_PROV_EMPTY_STR` vào vòng lặp ép kiểu ở `create_provider` (dòng 170) và trong `_coerce_prov_scalar` (`""` nếu `None`, ném `CatalogValidationError` nếu `bool` hoặc không phải `str`).
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`atom.py:74-77,162,175-180`, `247L`, `tests/atoms/test_L1_repo_catalog_providers.py` `4/4` PASS).

#### `REM-03` (`Medium`) — `create_leg`/`update_leg` không validate `capabilities` và `catalog_capabilities`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L1_persistence\repo_catalog_legs\atom.py:149,213` (`235L` → `~246L`)
- **Triệu chứng / Tái hiện:** `create_leg(conn, {..., "capabilities": {"TEXT": {"supported": True, "mode": "bogus"}}})` lưu thành công không báo lỗi, nhưng sau đó làm gãy `validate_draft` (`('P-1.capabilities.TEXT.mode không hợp lệ',)`) và `evaluate_leg_gate`.
- **Nguyên nhân gốc:** Đã có `_chk_pcaps`, `_chk_tw`, `_chk_es`, nhưng thiếu kiểm tra cho `capabilities` và `catalog_capabilities`.
- **Hướng sửa (`B1–B10`):** Thêm `_chk_gate_caps(caps, field)` kiểm tra mỗi mục là `Mapping`, `mode` thuộc `{"allow", "block"}` (nếu có) và `supported` là `bool` (nếu có), gọi trong cả `create_leg` và `update_leg`.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`atom.py:132-140,160-161,228-229`, `249L`, `tests/atoms/test_L1_repo_catalog_legs.py` `5/5` PASS & Tier 5 `24/24` PASS).

#### `REM-04` (`Medium`) — `purge_expired_logs` xóa `routing_versions` không có `ORDER BY`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L1_persistence\repo_logs_tags_wallet\atom.py:89,124-143` (`232L` → `~234L`)
- **Triệu chứng / Tái hiện:** Khi số bản ghi `routing_versions` đủ điều kiện xóa vượt quá `batch_size * max_batches`, `fold_rows` (dòng 125) chọn `ORDER BY version ASC LIMIT bs*mb`, còn `_del_batch` (dòng 89) chạy `DELETE FROM routing_versions WHERE version IN (SELECT version FROM routing_versions WHERE ... LIMIT bs)` thiếu `ORDER BY`.
- **Nguyên nhân gốc:** Không có `ORDER BY version ASC`, SQLite query planner không bảo đảm xóa đúng tập phiên bản cũ nhất đã được `fold_rows` gộp vào `v1.leg_states`.
- **Hướng sửa (`B1–B10`):** Thêm `order_by: str = ""` cho `_del_batch` (nối `ORDER BY {order_by}` khi có giá trị) và truyền `order_by="version ASC"` ở dòng 143 cho `routing_versions`.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`atom.py:77-99,146-148`, `237L`, `tests/atoms/test_L1_repo_logs_tags_wallet.py` `5/5` PASS).

#### `REM-05` (`Medium`) — `_norm_step` chấp nhận `cooldown_key.seconds` là `NaN` hoặc `Inf`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L2_domain\error_script_rules\atom.py:128` (`216L` → `~217L`)
- **Triệu chứng / Tái hiện:** `normalize_error_script({"5xx": [{"action": "cooldown_key", "seconds": float("nan")}, {"action": "next_leg"}]}, preset="custom", fill_missing=False)` thành công và lưu `seconds: nan` (tương tự `float("inf")`).
- **Nguyên nhân gốc:** Phép so sánh `float(s) <= 0` trả về `False` cho `NaN` và `+Inf`.
- **Hướng sửa (`B1–B10`):** Import `math` và sửa dòng 128 thành `if isinstance(s, bool) or not isinstance(s, (int, float)) or not math.isfinite(float(s)) or float(s) <= 0:`.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`atom.py:9,112-115,127-137`, `223L`, bổ sung chặn `OverflowError` `10**400`; `tests/atoms/test_L2_error_script_rules.py` `3/3` PASS).

#### `REM-06` (`Medium`) — `ask_natural_language` mặc định owner `"assistant:cmdk"`, chặn `external_agent` gọi `validate_draft`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L2_domain\assistant_ask_nl\atom.py:32,47` (`87L` → `~89L`)
- **Triệu chứng / Tái hiện:** Gọi `ask_natural_language(db, "tạo template mới tên FastOne", ctx=InvocationContext("external_agent", "agent:cursor"))` trả `draft_id`, rồi gọi ngay `validate_draft(db, res.draft_id, ctx=ext_ctx)` bị `ControlPlanePermissionError: Draft owned by 'assistant:cmdk'`.
- **Nguyên nhân gốc:** Hàm gán mặc định `actor_id="assistant:cmdk"` kể cả khi `ctx` đã truyền `actor_id` của `external_agent` hoặc `internal_assistant` (hiện chỉ `L4a/cli_logs_ask:186` tự vá vòng bên ngoài).
- **Hướng sửa (`B1–B10`):** Đổi tham số mặc định thành `actor_id: str | None = None`, chọn `ctx.actor_id` khi `ctx is not None and ctx.principal in ("external_agent", "internal_assistant")`, mặc định còn lại là `"assistant:cmdk"`.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`atom.py:32,47-53`, `93L`, `tests/atoms/test_L2_assistant_ask_nl.py` `7/7` PASS).

#### `REM-07` (`Medium`) — `draft_validator._validate_state` từ chối `leg_overrides.*.fields.error_script: None`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L2_domain\draft_validator\atom.py:130-135` (`229L` → `~231L`)
- **Triệu chứng / Tái hiện:** Validate nháp có `leg_overrides={"P-1": {"fields": {"error_script": None}}}` báo lỗi `P-1.error_script: custom preset requires explicit rules or base_script`, trong khi `overlay_draft_state` (`L2/routing_overlay_view/atom.py:165-174`) chấp nhận bình thường.
- **Nguyên nhân gốc:** Dòng 132 mặc định preset `"custom"` và bỏ sót `base_script=live_legs[str(lid)].get("error_script")` khi gọi `normalize_error_script`.
- **Hướng sửa (`B1–B10`):** Đồng bộ logic tính `eff_p = str(fields.get("error_script_preset") or live_p or "standard")` và `base_es` theo đúng `overlay_draft_state`.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`atom.py:130-140`, `234L`, `tests/atoms/test_L2_draft_validator.py` `4/4` PASS).

---

### Nhóm B — `L3_protocol_bridge` & `app/main.py` (`REM-08`..`REM-13`)

#### `REM-08` (`Medium`) — Luồng stream lỗi đánh rơi `wire_trace` và `StreamPreByteFailure.terminal_error`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L3_protocol_bridge\stream_and_response_bridge\atom.py:44-63,162-164` (`249L`), `d:\Code\nh-router\app\atoms\L3_protocol_bridge\upstream_stream_outcome\atom.py:197-200` (`248L`), `d:\Code\nh-router\app\atoms\L3_protocol_bridge\upstream_exec_types\atom.py:173` (`249L`)
- **Triệu chứng / Tái hiện:** Gửi request non-stream/buffered hoặc live stream qua upstream SSE mà upstream phát `event: error` hoặc đứt giữa chừng; kiểm tra bảng diagnostics thấy thiếu `stream_wire_trace` / `terminal_error` trong `NH_WIRE_TRACE` và phân loại lỗi.
- **Nguyên nhân gốc:** `_prime_live` bỏ `exc.terminal_error` và `exc.error_class` khi tạo `StreamConsumerResult`; `handle_stream_success` bỏ `cres.wire_trace` ở dòng 200; `_log_bridge_error` không truyền `stream_wire_trace` cho `record_wire_trace_event`.
- **Hướng sửa (`B1–B10`):** Thêm `stream_wire_trace: dict[str, Any] | None = None` vào `UpstreamExecutionOutcome` (`249L -> 250L`), forward `cres.wire_trace` và giữ `exc.terminal_error` trong `_prime_live`; vì cả 3 atom đều sát trần `250L`, chuyển helper tạo/chuyển lỗi sang `stream_log_flusher` hoặc `wire_trace_recorder`.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`upstream_exec_types` `247L` `4/4`, `stream_log_flusher` `247L` `3/3`, `stream_sse_consumer` `236L` `7/7`, `stream_live_sse` `240L` `9/9`, `stream_and_response_bridge` `250L` `21/21`, `upstream_stream_outcome` `244L` `3/3`, kèm `redact_nested_secrets` trong `_pre_byte_term_error`).

#### `REM-09` (`Medium`) — `request_attempts.latency_ms` chỉ đo tới lúc nhận header `200 OK`, bỏ qua thời gian chờ stream/`504`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L3_protocol_bridge\upstream_http_executor\atom.py:178-183,203-208` (`250L`), `d:\Code\nh-router\app\atoms\L3_protocol_bridge\upstream_stream_outcome\atom.py:165-174,186` (`248L`)
- **Triệu chứng / Tái hiện:** Upstream trả header `200 OK` (`Content-Type: text/event-stream`) sau `10ms`, rồi treo tới khi nổ `httpx.ReadTimeout` (`504`). Giá trị `request_attempts.latency_ms` vẫn chỉ ghi ~`10ms`.
- **Nguyên nhân gốc:** `send_upstream_attempt` tính `ms` ngay khi `client.send(..., stream=True)` nhận xong header (`upstream_http_probe/atom.py:161`), không cộng thêm thời gian chạy `stream_consumer` cho `prov_t` hay nhánh thất bại.
- **Hướng sửa (`B1–B10`):** Ghi `t_stream0 = time.perf_counter()` trong `handle_stream_success` trước `await stream_consumer(os_obj)`, cộng `(time.perf_counter() - t_stream0) * 1000.0` vào `ms` cho cả `prov_t` lẫn đường return lỗi.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`upstream_stream_outcome` `244L` `3/3`, `upstream_http_executor` `247L` `19/19`, `stream_sse_consumer` `236L` `7/7` — cập nhật cả `stream_ok=True` qua `merge_live_attempt_traces`).

#### `REM-10` (`Medium`) — `stream_live_sse` log mid-stream timeout là `502` (thay vì `504`) và bỏ sót `tr.warnings`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L3_protocol_bridge\stream_live_sse\atom.py:210-217` (`245L`)
- **Triệu chứng / Tái hiện:** (a) Live SSE stream trả >= 1 byte rồi dính `httpx.ReadTimeout` (`err_cls == "timeout"`), nhưng `request_logs.status_code` & `request_attempts.status_code` bị ghi là `502`; (b) Live SSE thành công (`stream_ok=True`) có cảnh báo drift/parser trong `tr.warnings` nhưng `request_attempts.warnings_count` không tăng.
- **Nguyên nhân gốc:** Dòng 210 gán cứng `final_st = 499 if aborted else (200 if stream_ok else 502)` bỏ qua `err_cls == "timeout"`, và dòng 211 giữ nguyên `eff_atts = open_stream.attempts` chỉ chứa cảnh báo pre-stream.
- **Hướng sửa (`B1–B10`):** Dùng `504 if err_cls == "timeout" else 502`, và khi `stream_ok and eff_atts and tr is not None and tr.warnings`, cập nhật `eff_atts[-1]` bằng `serialize_warnings((*open_stream.warnings, *tr.warnings))` (tách helper sang `stream_sse_consumer` nếu sát `250L`).
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`stream_live_sse` `240L` `9/9`, `stream_sse_consumer` `236L` `7/7`).

#### `REM-11` (`Medium`) — `app/main.py` rò task/file handle khi startup lỗi & logger `"app"` để `NOTSET`
- **Vị trí:** `d:\Code\nh-router\app\main.py:170-263`, `d:\Code\nh-router\app\atoms\L3_protocol_bridge\log_event_pipeline\atom.py:105-124` (`173L`)
- **Triệu chứng / Tái hiện:** (a) Nếu `warmup_bridge_pool()` hoặc ghi file daemon lỗi lúc startup trong `lifespan`, `AsyncSqliteLogWriter._worker_task`, `_LOOP_WRITERS` và `RotatingFileHandler` bị rò không dọn; (b) Chạy với `NH_BRIDGE_LOG_LEVEL=DEBUG` khi root logger ở `WARNING` làm các log `DEBUG` trên logger `"app"` (vd từ `stream_and_response_bridge`) không vào `data/logs/nh-router.jsonl`.
- **Nguyên nhân gốc:** Các bước khởi tạo trong `lifespan` nằm ngoài `try: yield finally: ...`; `bridge_diagnostics` chỉ đặt level cho `protocol_bridge`, còn `attach_runtime_file_handlers` chỉ đặt level cho handler `h_main` chứ không đặt cho logger `"app"`.
- **Hướng sửa (`B1–B10`):** Khởi tạo biến null-safe và đưa toàn bộ chuỗi startup vào `try: ... finally:` trong `app/main.py`; đặt/khôi phục level logger `"app"` trong `attach_runtime_file_handlers`/`detach_runtime_file_handlers`.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`app/main.py`, `log_event_pipeline` `203L` `5/5`, `tests/integration/test_app_main.py` PASS).

#### `REM-12` (`Medium`) — `ShieldedLogFlusher` return sớm khi `await fut` trả `None` *(phần còn lại sau `BUG-03`)*
- **Vị trí:** `d:\Code\nh-router\app\atoms\L3_protocol_bridge\stream_log_flusher\atom.py:151-166` (`250L`)
- **Lưu ý phân tách:** Nửa lỗi treo `done_fut` trong `AsyncSqliteLogWriter.flush_and_close` đã được vá ở **`BUG-03` (`0.3.8`)**. Mục `REM-12` chỉ theo dõi phần còn lỗi ở `stream_log_flusher`.
- **Triệu chứng / Tái hiện:** Khi `_flush_batch_sync` bắt exception hoặc worker dừng làm `fut` trả `None` trên một request lỗi (`status_code != 200`), `self.log_pk = await fut; return self.log_pk` tại dòng 156–157 kết thúc ngay, bỏ qua cả callback `on_request_logged` lẫn nhánh `raise SqliteTxError` khi `not self._best_effort`.
- **Hướng sửa (`B1–B10`):** Khi `self.log_pk is None` sau `await fut`, nếu `not self._best_effort and int(self.log_data.get("status_code") or 0) != 200` thì fallback sync hoặc ném `SqliteTxError`, đồng thời vẫn chạy `on_request_logged` (đặt helper bên `log_event_pipeline` nếu `stream_log_flusher` chạm trần `250L`).
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`stream_log_flusher/atom.py:152-171`, `247L`, `tests/atoms/test_L3_stream_log_flusher.py` `3/3` PASS).

#### `REM-13` (`Medium`) — `ExitStack` RC11 hoàn nguyên `ctx.attempt_no` & `emit_bridge_warnings` ngoài vòng lặp mất `attempt_no`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L3_protocol_bridge\upstream_http_probe\atom.py:139-145` (`200L`), `d:\Code\nh-router\app\atoms\L3_protocol_bridge\stream_and_response_bridge\atom.py:55-56,221-224` (`249L`), `d:\Code\nh-router\app\atoms\L3_protocol_bridge\bridge_diagnostics\atom.py:157` (`239L`)
- **Triệu chứng / Tái hiện:** (a) Gặp RC11 `400` retry (`r_idx == 1`) rồi sau đó attempt này fail (`500`/`NH_ES_CAP_REACHED`): `ExitStack` trong `send_upstream_attempt` thoát sớm nên `ctx.attempt_no` quay về `N` trong khi `attempts` đã thêm bản ghi `N`, làm các sự kiện tiếp theo gán sai `attempt_no`; (b) Failover qua 2 leg đều có cùng warning `(code, field)` (vd `effort_clamped`): `emit_bridge_warnings` gọi sau vòng lặp với `ctx.attempt_no is None` nên `dedupe_key=(code, field, None)` gộp mất warning của attempt sau.
- **Nguyên nhân gốc:** Vòng đời `ExitStack` kết thúc trước `handle_attempt_failure`/`handle_non_stream_success`, và việc emit warning bị đẩy ra ngoài phạm vi `bind_log_context(attempt_no=...)`.
- **Hướng sửa (`B1–B10`):** Phát `att_w` ngay trong vòng `bind_log_context(attempt_no=..., ...)` của `_run_route` (hoặc truyền rõ `attempt_no`), và re-bind `attempt_no=len(attempts) + 1` sau khi `rc11` xảy ra qua helper ở `upstream_attempt_io`.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`upstream_attempt_io` `177L` `6/6`, `upstream_http_executor` `247L` `19/19`, `bridge_diagnostics` `247L` `4/4`, `stream_and_response_bridge` `250L` `21/21`, `stream_live_sse` `240L` `9/9`).

---

### Nhóm C — `L4a_cli`, `L4b_http` & System Tray (`REM-14`..`REM-20`)

#### `REM-14` (`Medium`) — `nhctl leg update --max-context`/`--max-output` thiếu parity với HTTP `PATCH`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L4a_cli\cli_catalog_legs_keys\atom.py:94-121` (`198L` → `~212L`)
- **Triệu chứng / Tái hiện:** Tạo leg mặc định (`max_context=128000, allow_context_up_to=128000`) rồi chạy `nhctl --json leg update L1 --max-context 64000` bị `CatalogValidationError: Invalid context/output bounds` (exit `2`), trong khi `PATCH /api/legs/L1` (`http_catalog_legs/atom.py:79-90`) tự điều chỉnh `allow_*` và đồng bộ `catalog_capabilities`.
- **Nguyên nhân gốc:** `_cmd_leg_update` đẩy thẳng `patch` vào `update_leg()` mà không có bước đồng bộ `allow_context_up_to` / `allow_output_up_to` / `catalog_capabilities` như `http_catalog_legs.patch_leg`.
- **Hướng sửa (`B1–B10`):** Trước `update_leg`, kiểm tra `mx in patch and al not in patch` để điều chỉnh `allow_*` và đồng bộ `catalog_capabilities` khi patch `capabilities` khớp đúng với `http_catalog_legs`.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`cli_catalog_legs_keys` `215L`, `tests/atoms/test_L4a_cli_catalog_legs_keys.py` `3/3` PASS).

#### `REM-15` (`Medium`) — `nhctl provider add/update --base-url` sai trả `EXIT_NETWORK (6)` thay vì `EXIT_VALIDATION (2)`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L4a_cli\cli_catalog_providers\atom.py:129,151` (`239L`)
- **Triệu chứng / Tái hiện:** `nhctl --json provider add --name Bad --prefix B --base-url not-a-url --protocol openai` thoát với mã `6` (`BLOCKED_SCHEME`) thay vì `2` (`VALIDATION_ERROR`), khác với `POST /api/providers` (HTTP `400`) và `--topup-url` (exit `2`).
- **Nguyên nhân gốc:** Hai lệnh CLI gọi thừa `validate_provider_base_url(..., resolve_dns=False)` làm văng `SsrfBlockedError` trực tiếp ra `map_exception_to_exit` (`EXIT_NETWORK`), trong khi `repo_catalog_providers._chk_url` vốn tự gọi và chuyển thành `CatalogValidationError` (`EXIT_VALIDATION`).
- **Hướng sửa (`B1–B10`):** Bỏ 2 lệnh pre-call thừa tại dòng 129 và 151 (hoặc bọc `SsrfBlockedError` sang `CatalogValidationError`, giữ import `SsrfBlockedError` nếu `_cmd_provider_probe` vẫn dùng).
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`cli_catalog_providers` `247L`, `_URL_SYNTAX_CODES = {"blocked_scheme", "missing_host"}` → `EXIT_VALIDATION (2)`, SSRF khác → `EXIT_NETWORK (6)`; `test_L4a_cli_catalog_providers.py` `4/4` PASS).

#### `REM-16` (`Medium`) — `nhctl tray` thoát `EXIT_OK (0)` ngay cả khi `run_tray()` thất bại trả `1`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L4a_cli\cli_tray_app\atom.py:231-236` (`246L` → `<= 250L`)
- **Triệu chứng / Tái hiện:** Khi có sẵn instance tray khác (`SingleInstanceGuard.acquire()` trả `False` → `run_tray()` trả `1`), chạy `nhctl --json tray` lại in `{"ok": true, "data": {"exit_code": 1}}` và thoát `0`, trái với `nh-router-tray` (`app/cli/tray.py:23`) thoát `1`.
- **Nguyên nhân gốc:** `_cmd_tray` trả thẳng `CliResult(data={"exit_code": rc})` cho mọi giá trị `rc`.
- **Hướng sửa (`B1–B10`):** Nếu `rc != 0`, ném `CliCommandError(EXIT_CONFLICT, "TRAY_START_FAILED", f"Tray exited with code {rc}")`.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`cli_tray_app` `248L`, `tests/atoms/test_L4a_cli_tray_app.py` `5/5` PASS).

#### `REM-17` (`Medium`) — `configure_tray_logging` chồng trùng `excepthook` & tạo DB rỗng `0` bảng khi crash sớm
- **Vị trí:** `d:\Code\nh-router\app\atoms\L4a_cli\cli_tray_platform\atom.py:216-250` (**`250L` — đang chạm trần `B1`**)
- **Triệu chứng / Tái hiện:** Gọi `configure_tray_logging(tmp_path, db_path=tmp_path/"new.db")` 2 lần rồi kích hoạt `sys.excepthook(...)`: log ghi 2 dòng `NH_TRAY_CRASH` trùng lặp và `new.db` bị tạo thành file SQLite rỗng `0` bảng (sau đó fail `INSERT INTO system_events`).
- **Nguyên nhân gốc:** `prev_hook = sys.excepthook` không kiểm tra sentinel nên bọc chồng nhiều lớp; và `app/cli/tray.py:14-15` gọi `configure_tray_logging` trước khi uvicorn khởi tạo DB, nên `write_system_event_sync` mở `transaction(db_path)` tạo file trắng 0 bảng.
- **Hướng sửa (`B1–B10`):** Gắn sentinel `_nh_prev_hook` để gỡ hook cũ trước khi gán mới, và chỉ gọi `write_system_event_sync` khi `Path(db_path).is_file()` (lưu ý rút gọn vài dòng thừa trong file để không vượt trần `250L`).
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`cli_tray_platform` `241L`, `_NhTrayExcepthook` + `Path(self.db_path).is_file()`, `tests/atoms/test_L4a_cli_tray_platform.py` `8/8` PASS).

#### `REM-18` (`Medium`) — `require_agent_ctx` nhận header auth trùng xung đột & bỏ sót audit `NH_HTTP_CTRL_REJECTED`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L4b_http\http_agent_auth\atom.py:48-73` (`112L` → `<= 120L`)
- **Triệu chứng / Tái hiện:** Gửi `POST /api/agent/tool` kèm `[("X-Agent-Token", "<valid>"), ("X-Agent-Token", "bogus")]` vẫn trả `200` thay vì từ chối; khi từ chối `403`, không có sự kiện `NH_HTTP_CTRL_REJECTED` trong `system_events` (lệch với `http_control_support` và `http_proxy`).
- **Nguyên nhân gốc:** Dùng `hdrs.get(...)` chỉ đọc giá trị đầu tiên thay vì kiểm tra trùng lặp qua `principal_auth._hdr` / `hdrs.getlist(...)`, và thiếu lời gọi `record_http_rejection`.
- **Hướng sửa (`B1–B10`):** Dùng `_hdr` từ `L0/principal_auth` (hoặc check `getlist` duy nhất) và ghi `record_http_rejection` khi trả `403`.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`L0/principal_auth/__init__.py`, `http_agent_auth` `117L`, `tests/atoms/test_L4b_http_agent_auth.py` `4/4` PASS).

#### `REM-19` (`Medium`) — `nhctl logs requests|turns|export --since` nhận timestamp âm
- **Vị trí:** `d:\Code\nh-router\app\atoms\L4a_cli\cli_logs_ask\atom.py:39-54` (`245L`)
- **Triệu chứng / Tái hiện:** `nhctl --json logs requests --since -5` thoát `0` (`EXIT_OK`), trong khi HTTP (`http_logs_tags_export._norm_since:34`, `http_logs_diagnostics._since`) và `cli_logs_diagnostics` (`BUG-13`) từ chối giá trị `< 0`.
- **Nguyên nhân gốc:** Dòng 45 chỉ kiểm tra `if math.isfinite(v): return v`.
- **Hướng sửa (`B1–B10`):** Sửa dòng 45 thành `if math.isfinite(v) and v >= 0:` (ném `CliCommandError` nếu `< 0` trước khi rơi xuống nhánh ISO).
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`cli_logs_ask` `245L`, `tests/atoms/test_L4a_cli_logs_ask.py` `6/6` PASS).

#### `REM-20` (`Low`) — `nhctl serve --port`/`--host` thiếu validate biên, sửa env rồi nổ `EXIT_INTERNAL (7)`
- **Vị trí:** `d:\Code\nh-router\app\atoms\L4a_cli\cli_system_commands\atom.py:193-213` (`213L` → `~220L`)
- **Triệu chứng / Tái hiện:** `nhctl --json serve --port 70000` (hoặc `--port 0`) ghi `os.environ["NH_ROUTER_PORT"]` rồi mới fail trong `uvicorn`/`Settings` với `EXIT_INTERNAL (7)` thay vì `EXIT_VALIDATION (2)`.
- **Nguyên nhân gốc:** `_cmd_serve` không kiểm tra `host.strip()` và `1 <= port <= 65535` trước khi ghi `os.environ` và gọi `uvicorn.run`.
- **Hướng sửa (`B1–B10`):** Kiểm tra `host` khác rỗng và `1 <= port <= 65535` đầu hàm, ném `CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", ...)` nếu sai.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`cli_system_commands` `225L`, `tests/atoms/test_L4a_cli_system_commands.py` `4/4` PASS).

---

### Nhóm D — Frontend `ui/src/` & Hợp Đồng UI↔Backend (`REM-21`..`REM-25`)

#### `REM-21` (`Medium`, `UI-04`) — Dialog Error Script từ `"custom"` không bấm quay lại preset `"Chuẩn"` được
- **Vị trí:** `d:\Code\nh-router\ui\src\components\studio\error-script-dialog\nh-error-script-dialog.ts:143`, `d:\Code\nh-router\ui\src\components\common\segmented\nh-segmented.ts:39-48`
- **Triệu chứng / Tái hiện:** Mở `<nh-error-script-dialog>`, sửa/xóa bước trên `5xx` (làm `_draftPreset = "custom"`), sau đó bấm tab `"Chuẩn"` (`"standard"`): không có sự kiện `nh-change`, script không reset về chuẩn.
- **Nguyên nhân gốc:** `nh-error-script-dialog.ts:143` ép `_draftPreset === "custom"` thành `"standard"`, và `nh-segmented.ts:43` fallback về index `0` (`"standard"`), nên bấm `"Chuẩn"` bị chặn bởi `if (option.value === previousValue) return;` tại dòng 48.
- **Hướng sửa:** Thêm `@property({ type: Boolean, attribute: "allow-unmatched" }) allowUnmatched = false;` trong `nh-segmented` (giữ hành vi mặc định cho `nh-segmented.test.ts`), trả `-1` từ `_selectedIndex` khi `allowUnmatched` bật mà không khớp (vẫn giữ `tabIndex=0` ở nút hợp lệ đầu tiên), và truyền `?allow-unmatched=${true}` + `.value=${this._draftPreset}` từ `nh-error-script-dialog`.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`nh-segmented.ts`, `nh-error-script-dialog.ts`, `segmented/spec.md`; `nh-segmented.test.ts` `7/7`, `nh-error-script-dialog.test.ts` `4/4` PASS).

#### `REM-22` (`Medium`, `UI-05`) — `NhScreenLogs._load()` đua request bất đồng bộ, gọi trùng khi xóa lọc & `turnChildren` bị cũ
- **Vị trí:** `d:\Code\nh-router\ui\src\screens\screen-logs.ts:288-311,535-541,651-658`, `d:\Code\nh-router\ui\src\components\common\quick-filter\nh-quick-filter.ts:50-59`
- **Triệu chứng / Tái hiện:** (a) Đang tải `/api/logs/requests` chậm rồi bấm qua `"Theo Lượt prompt"` (`/api/logs/turns` xong trước): khi response `requests` về sau, `total` và `summary` bị ghi đè sai sang dữ liệu của `requests`; (b) Bấm `"Xóa lọc"` phát đồng thời `nh-filter-reset` và `nh-filter-change` gọi `_load(true)` 2 lần liền; (c) Turn đang mở bung không làm mới `turnChildren` khi có `request_logged` SSE mới.
- **Nguyên nhân gốc:** `_load()` thiếu monotonic `_loadSeq` / `AbortController`; `@nh-filter-reset` ở dòng 541 tự gọi `_load(true)` trùng với `@nh-filter-change` ngay sau nó; `_onSse` không xóa/nạp lại cache `turnChildren`.
- **Hướng sửa:** Thêm `private _loadSeq = 0;` (và `AbortController` nếu cần), bỏ qua kết quả nếu `seq !== this._loadSeq || targetView !== this.viewMode`; bỏ `_load(true)` thừa trong `@nh-filter-reset`; xóa/reload `turnChildren` đang mở khi `viewMode === "turns"` nhận SSE mới.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`screen-logs.ts` kèm `_nextTurnChildSeq`/`_turnChildSeq`, `ui-bugfixes.test.ts` `10/10` PASS).

#### `REM-23` (`Medium`, `UI-06`) — Dialog Providers thiếu protocol `"openai_responses"` và `"gemini_v1beta"`
- **Vị trí:** `d:\Code\nh-router\ui\src\screens\screen-providers-dialogs.ts:125`
- **Triệu chứng / Tái hiện:** Tạo provider có `protocol: "openai_responses"` hoặc `"gemini_v1beta"` (được Backend `d:\Code\nh-router\app\atoms\L1_persistence\repo_catalog_providers\atom.py:32` hỗ trợ), rồi bấm `"Sửa"` trên UI: `<select>` không có option khớp nên hiển thị nhầm `"Anthropic"`.
- **Nguyên nhân gốc:** Danh sách options ở dòng 125 chỉ có `anthropic`, `openai`, `gemini`, `other`.
- **Hướng sửa:** Thêm `{ value: "openai_responses", label: "OpenAI Responses (/v1/responses)" }` và `{ value: "gemini_v1beta", label: "Google Gemini (v1beta)" }` (kèm option fallback động nếu `pf.protocol` là giá trị ngoài danh sách).
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`screen-providers-dialogs.ts`, `screens.test.ts` `11/11` PASS).

#### `REM-24` (`Medium`, `UI-07`) — Nháp rỗng từ `"Mô phỏng"` ở Studio gây `409 Version conflict` sau `⌘K`/Undo/external commit
- **Vị trí:** `d:\Code\nh-router\ui\src\screens\screen-studio.ts:95-105,563`, `d:\Code\nh-router\ui\src\lib\draft-store.ts:62-84`, `d:\Code\nh-router\ui\src\components\app\command-palette\nh-command-palette.ts:113-121`
- **Triệu chứng / Tái hiện:** Ở Studio `version: 2`, bấm `"Mô phỏng"` → `"Chạy mô phỏng"` (tạo nháp rỗng `changes_count=0, base_version=2` lưu vào `draft-store`), sau đó commit bằng `⌘K` hoặc `nhctl` lên `version: 3`, rồi sửa leg ở Studio và commit sẽ dính `409 Version conflict`.
- **Nguyên nhân gốc:** `ensureActiveDraft` trả lại nháp cache bất kể `base_version` lệch nếu `changes_count === 0`; `NhScreenStudio` không nghe `nh-sse-event` (`routing_committed`/`snapshot_reloaded`); `nh-command-palette` commit xong không xóa nháp rỗng trong `draft-store`.
- **Hướng sửa:** Trong `ensureActiveDraft`, nếu `cachedSession.changes_count === 0 && baseVersion !== undefined && cachedSession.base_version !== baseVersion` thì hủy/xóa nháp cũ; subscribe `nh-sse-event` trong `NhScreenStudio`; xóa `draft-store` khi `getActiveDraft()?.changes_count === 0` sau khi `⌘K` commit.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`draft-store.ts`, `screen-studio.ts`, `nh-command-palette.ts`, `screen-clients.ts`; `nh-command-palette.test.ts` `3/3`, `regressions.test.ts` `8/8` PASS).

#### `REM-25` (`Medium`, `UI-08`) — Dropdown gán template ở Clients giữ nguyên giá trị bị từ chối khi `_stageAssign` lỗi
- **Vị trí:** `d:\Code\nh-router\ui\src\screens\screen-clients.ts:241-257`, `d:\Code\nh-router\ui\src\components\clients\assign-cell\nh-assign-cell.ts:25-27`
- **Triệu chứng / Tái hiện:** Đổi dropdown template của client từ `"tpl-std"` sang `"tpl-2"` khi server trả lỗi `409`: toast lỗi hiện lên nhưng `<select>` trên DOM vẫn hiển thị `"tpl-2"` thay vì quay lại `"tpl-std"`.
- **Nguyên nhân gốc:** `NhSelect._onChange` và `NhAssignCell._onSelectChange` gán `.value` đồng bộ trước khi `_stageAssign` await API; khi API lỗi, giá trị hiệu lực trên `NhScreenClients` không đổi nên Lit dirty-check bỏ qua không render lại `<nh-assign-cell>`.
- **Hướng sửa:** Trong nhánh `catch` của `_stageAssign`, gán lại `.value` trên `nh-assign-cell` tương ứng (và `nh-select` bên trong) về `this._effectiveSlotTpl(...)`.
- **Trạng thái (`v0.3.9`):** **ĐÃ VÁ — v0.3.9** (`nh-select.ts`, `screen-clients.ts`; `ui-bugfixes.test.ts` `10/10` PASS).

---

## 3. Đã Sửa / Bẫy Tránh Lặp Lại & 4 Điểm Phụ Nhỏ (`EX-01`..`EX-04`)

### 3.1. Bẫy tránh lặp lại cho Agent
- **Không làm lại các bug đã vá:** `BUG-01..BUG-20` (`SPEC.md` / `CHANGELOG.md` `v0.3.8`) và `B01..B15` (`docs/BUG-AUDIT-0.3.8.md`) đã sửa và có test xanh. Riêng `REM-12` chỉ còn phần trong `stream_log_flusher/atom.py:151-166` (phần `sqlite_log_writer` đã sửa ở `BUG-03`).
- **Cảnh báo trần kích thước `Rule B1` (`atom.py <= 250L` với `L0–L3`/`L4a`, `<= 120L` với `L4b`):** các atom đang sát/chạm trần gồm `repo_catalog_providers` (`249L`), `stream_and_response_bridge` (`249L`), `upstream_stream_outcome` (`248L`), `upstream_exec_types` (`249L`), `upstream_http_executor` (`250L`), `stream_log_flusher` (`250L`), `cli_tray_platform` (`250L`). Nếu thêm logic vượt trần, **phải tách helper sang atom anh em thấp tầng hơn cùng luồng DAG** (cấm `;` packing hoặc vượt 140 cột).
- **Quy chuẩn khi sửa Nhóm D (`REM-21..REM-25`):** theo `AGENTS.md` §0, mọi thay đổi mã nguồn (`ui/src/**`, `app/**`) bắt buộc nâng SemVer patch, rebuild `cd d:\Code\nh-router\ui && npm run build`, chạy `npx vitest run` & `tests/test_design_spec.py`; đồng thời lưu ý `test_arch_guard.py::test_b10_ui_untouched` sẽ fail trên working tree cho tới khi commit thay đổi ở `ui/`.

### 3.2. Phụ lục — 4 điểm nhỏ ngoài 25 bug (`EX-01`..`EX-04`)
| ID | Vị trí | Mô tả ngắn | Trạng thái (`v0.3.9`) |
|---|---|---|---|
| `EX-01` | `d:\Code\nh-router\ui\src\components\logs\attempt-list\nh-attempt-list.ts:94` | Khi attempt có `status_code=200` nhưng `error_class="stream_error"`, badge trạng thái `HTTP 200` vẫn tô màu xanh (`"success"`) dù `outcome` đã là `"error"` sau `BUG-18` | **ĐÃ VÁ — v0.3.9** (đánh giá `a.outcome === "error"` trước 2xx fallback; `nh-attempt-list.test.ts` `2/2`, `ui-bugfixes.test.ts`) |
| `EX-02` | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\upstream_stream_outcome\atom.py:220` | `int(_f(cand.provider, "reset_day", 1))` vẫn có thể ném `ValueError` nếu dict provider có `reset_day` không phải số (sót từ `B13`) | **DEFERRED / OUT-OF-SCOPE** (ngoài phạm vi `REM-01..25`) |
| `EX-03` | `d:\Code\nh-router\app\atoms\L3_protocol_bridge\sse_event_hub\atom.py:99` | `json.dumps` cho `initial_data` thiếu `default=str` (sót từ `B08`) | **DEFERRED / OUT-OF-SCOPE** (ngoài phạm vi `REM-01..25`) |
| `EX-04` | `d:\Code\nh-router\SPEC.md:106` | Typo đường dẫn `atom:144-210,452-460` (đúng là `screen-providers.ts:144-215,452-461`) và lệch nhẹ số dòng tham chiếu ở `BUG-06` (`86` vs `95`), `BUG-18` (`716-718` vs `779-781,785-786`) | **ĐÃ VÁ — v0.3.9** (`SPEC.md` §4 đã sửa typo & đồng bộ số dòng `BUG-03,06,07,08,10,11,12,18,19,20`) |

---

## 4. Trạng Thái Hoàn Thành (`v0.3.9`) & Điều Kiện Dừng

- **Đã vá & xác minh (`2026-11-25`, `v0.3.9`):** Toàn bộ **25/25 bug (`REM-01`..`REM-25`)** cùng **`EX-01`** (`nh-attempt-list.ts:94`) và **`EX-04`** (`SPEC.md` §4) đã được sửa tận gốc kèm regression tests (bao gồm cập nhật `tests/e2e/test_tier5_adversarial.py::test_tier5_gate_nan_time_window_and_falsy_supported_zero_blocked` để xác minh cả `400` theo `REM-03` và `503 gate_blocked_all` qua SQLite + `/api/internal/reload-snapshot`):
  - Backend: `100/100` atoms `APPROVED` (mọi `atom.py` đều `<= 250L` với `L0–L3`/`L4a` và `<= 120L` với `L4b`), `test_arch_guard.py` `B1–B9` **`9/9` PASS**, `test_design_spec.py` **`14/14` PASS**, Tier 5 **`24/24` PASS**, full backend **`765/766` PASS** (**`765/765`** ngoài `test_b10_ui_untouched`).
  - Frontend: `35/35` files, **`129/129` Vitest PASS** (`11.96s`), `npx tsc --noEmit` exit `0`, `npm run build` (`3.29s`, `ui/dist/` nhúng `"0.3.9"`).
- **Còn để ngỏ (`DEFERRED / OUT-OF-SCOPE`):** `EX-02` (`upstream_stream_outcome/atom.py:220`) và `EX-03` (`sse_event_hub/atom.py:99`).
- **Điều kiện dừng khi triển khai sửa sau này:** Dừng và kiểm tra lại kiến trúc ngay nếu bất kỳ `atom.py` nào vượt `250` dòng (`L0–L3`, `L4a_cli`) / `120` dòng (`L4b_http`), xuất hiện `;` packing, dòng `> 140` cột, hoặc `tests/atoms/test_arch_guard.py` (`B1–B9`) báo FAIL.

---

## 5. Lệnh Kiểm Chứng (Copy-Paste)

```powershell
# 1. Kiểm tra Guard Kiến trúc B1–B10 & Đặc tả UI/Docs
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/test_design_spec.py tests/atoms/test_arch_guard.py

# 2. Kiểm tra theo từng nhóm atom khi sửa REM-01..REM-20
C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_logs_write.py tests/atoms/test_L1_repo_catalog_providers.py tests/atoms/test_L1_repo_catalog_legs.py tests/atoms/test_L1_repo_logs_tags_wallet.py tests/atoms/test_L2_error_script_rules.py tests/atoms/test_L2_assistant_ask_nl.py tests/atoms/test_L2_draft_validator.py
C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_stream_and_response_bridge.py tests/atoms/test_L3_upstream_stream_outcome.py tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L3_stream_live_sse.py tests/atoms/test_L3_stream_log_flusher.py tests/atoms/test_L3_upstream_http_probe.py tests/atoms/test_L3_log_event_pipeline.py
C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_catalog_legs_keys.py tests/atoms/test_L4a_cli_catalog_providers.py tests/atoms/test_L4a_cli_tray_app.py tests/atoms/test_L4a_cli_tray_platform.py tests/atoms/test_L4b_http_agent_auth.py tests/atoms/test_L4a_cli_logs_ask.py tests/atoms/test_L4a_cli_system_commands.py

# 3. Kiểm tra Frontend & rebuild ui/dist/ khi sửa REM-21..REM-25
cd d:\Code\nh-router\ui; npx vitest run; npx tsc --noEmit; npm run build; cd d:\Code\nh-router
```
