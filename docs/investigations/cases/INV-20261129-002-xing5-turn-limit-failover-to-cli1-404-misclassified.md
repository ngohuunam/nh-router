# INV-20261129-002 — `XING-5` Hết Lượt Phiên (`104/105`) Nhảy Sang `CLI-1` (`404 Not Found`) Và Bị `NH_WIRE_TRACE` Gắn Nhãn Nhầm `upstream_turn_limit` (`RL 2107`)

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261129-002` |
| **Ngày xảy ra / điều tra** | Xảy ra `2026-11-29T16:22:59.740Z` – `16:23:03.138Z` (`23:22:59–23:23:03 +07:00`) · Điều tra `2026-11-29T23:26+07:00` |
| **Request chính** | `req-2c3af7d9ff784c68be4213dcbfd21dfe` (`request_logs.id = 2107`, `request_attempts.id = 3216, 3217`, `diagnostic_events.id = 6028, 6029, 6030, 6031`) |
| **Chuỗi liên quan** | `RL 2086..2106` (`FAN-5` `200 OK`), `RL 2107` (`req-2c3af7d9ff784c68be4213dcbfd21dfe`, `CLI-1` `404`), `RL 2108..2115` (`CLI-1` `200 OK`), `RL 2116..2118` (`XING-5` `200 OK` ở session khác) |
| **Session / Turn** | `session-b89a39d3-3228-4d55-bd94-e994dfc6b599` / `turn_11_1033a5dc` (`trace_id = trc-2c3af7d9ff784c68be4213dcbfd21dfe`, `prior_session_turns = 0`) |
| **Client / Template / Leg / Provider** | `cli-dsh` (`dsh`, `TEXT_TOOL`, `77` tools) → `tpl-dsh` (`config_version = 43`, dây `XING-5 → CLI-1 → FAN-5`) · `XING-5` (`prov-xingchi-api`, `gpt-6.1-sol`, `gate_blocked`) · `CLI-1` (`prov-cline`, `https://api.cline.bot/api/v1`, `cline-pass/deepseek-v4.1-flash-1017`, `sk_••••••••3ecf`) |
| **Mã lỗi / Cảnh báo** | `HTTP 404` (`outcome_category = client_4xx`, `final_error_class = 4xx`, `script_action = stop`) · `NH_TURN_LIMIT_BLOCKED` (`XING-5`) · `NH_WIRE_TRACE` gắn nhãn nhầm `upstream_turn_limit` (`Hết lượt prompt (upstream → 400)`) |
| **Phán quyết** | `EXPECTED_ROUTING_BEHAVIOR` (`XING-5` hết lượt phiên → nhảy `CLI-1`; `CLI-1` `404` → `stop` do `prov-cline.protocol = openai_responses`) + `ROUTER_CLASSIFIER_BUG` (**`FIXED_IN_V0520`** — `404`/`405` tự `next_leg` không phạt key và `wire_trace_recorder` không còn gán nhầm `upstream_turn_limit`) |

---

## 1. Tóm tắt kết luận (Đọc 30 giây)

1. **Tại sao nhảy từ `XING-5` sang `CLI-1`?**
   - `prov-xingchi-api` đang cấu hình `max_requests_per_turn = 105`, `allow_requests_per_turn = 104`, `turn_limit_scope = "session"`. Trong `session-b89a39d3-3228-4d55-bd94-e994dfc6b599`, `prov-xingchi-api` đã đạt đúng **`104`** lượt `2xx`.
   - Khi `RL 2107` vào router, `routing_candidate_picker` chặn chủ động (`attempt 1`, `attempt_kind = "gate_blocked"`, `NH_TURN_LIMIT_BLOCKED`, `phase = "proactive"`): `"Hết lượt phiên Provider (104/105, xoay ở 104)"`. Vì đây là **proactive gate** (chủ động xoay leg khi hết ngưỡng phiên, không phải lỗi từ upstream), router tự động chuyển sang leg tiếp theo trong dây `tpl-dsh` là **`CLI-1`**.
2. **Tại sao `CLI-1` bị `404` và KHÔNG nhảy tiếp sang `FAN-5`?**
   - Trước đó 6 giây (`RL 2106`, `23:22:57`), `CLI-1` bị chặn tại gate (`Max output 215000 > 128000`) nên nhảy sang `FAN-5` (`200 OK`).
   - Đến `RL 2107` (`23:23:03`), giới hạn `max_output` của `CLI-1` đã được nâng lên `512000`, nên `CLI-1` qua được gate và gửi upstream. Tuy nhiên lúc đó `prov-cline` đang cấu hình `protocol = "openai_responses"` (gửi vào `/responses` trên `https://api.cline.bot/api/v1`), khiến Cline trả `404 {"error":"Not Found","success":false}`.
   - Theo `error_script` chuẩn của `CLI-1`, `4xx = [{"action": "stop"}]`, nên `attempt 2` ghi `script_action = "stop"` và **dừng hẳn tại `CLI-1`**, không nhảy tiếp sang `FAN-5`.
   - Sau đó `70` giây (`RL 2108`, `23:24:13`), `prov-cline.protocol` đã chuyển sang `"openai"`, nên `RL 2108..2115` trên `CLI-1` đều đạt `200 OK`.
3. **Bug thật phát hiện ở `NH_WIRE_TRACE` (`wire_trace_recorder/atom.py` dòng `60–69`):**
   - `classify_error_stage()` trong nhánh `outcome_category == "client_4xx"` dùng `any(classify_turn_limit_gate_reason(...) for a in attempts)`. Vì `attempt 1` (`XING-5`) có `gate_reason = "Hết lượt phiên Provider..."` và `last_a` (`attempt 2`, `CLI-1`) có `attempt_kind == "upstream_call"`, hàm **gán nhầm** lỗi `404 Not Found` của `CLI-1` thành `{"code": "upstream_turn_limit", "label": "Hết lượt prompt (upstream → 400)", "source": "upstream_turn_limit"}` (dù `status_code = 404`, `error_class = "4xx"`, `error_code = ""`).

---

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

```powershell
cd d:\Code\nh-router

# 1. Lấy trace & diagnostic_events của request chính
C:\Python314\python.exe -m app.cli --json logs trace req-2c3af7d9ff784c68be4213dcbfd21dfe
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id req-2c3af7d9ff784c68be4213dcbfd21dfe

# 2. Đối chiếu chuỗi RL 2105..2109 và số lượt 2xx của prov-xingchi-api trong session (SQLite Read-Only)
@'
import sqlite3, json
conn = sqlite3.connect("file:d:/Code/nh-router/data/nh_router.db?mode=ro", uri=True)
conn.row_factory = sqlite3.Row
cnt = conn.execute("""
SELECT COUNT(*) AS c FROM request_logs
WHERE session_id = ? AND provider_id = 'prov-xingchi-api' AND status_code >= 200 AND status_code < 300
""", ("session-b89a39d3-3228-4d55-bd94-e994dfc6b599",)).fetchone()["c"]
print("prov-xingchi-api 2xx in session:", cnt)
rows = conn.execute("""
SELECT request_log_id, attempt_no, leg_id, provider_id, attempt_kind, gate_reason, status_code, error_class, script_action
FROM request_attempts WHERE request_log_id IN (2106, 2107, 2108) ORDER BY request_log_id, attempt_no
""").fetchall()
print(json.dumps([dict(r) for r in rows], indent=2, ensure_ascii=False))
'@ | C:\Python314\python.exe -
```

---

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

| `id` | Giờ local (`+07:00`) | `turn_id` | `src_proto -> dst_proto` | Leg cuối | Status | `path_summary` | Ghi chú |
|---:|---|---|---|---|---:|---|---|
| `2105` | `23:22:45` | `turn_11_1033a5dc` | `openai_responses -> openai_responses` | `FAN-5` | `200` | `XING-5 (gate) -> CLI-1 (gate) -> FAN-5` | `CLI-1` bị chặn `Max output 215000 > 128000` |
| `2106` | `23:22:57` | `turn_11_1033a5dc` | `openai_responses -> openai_responses` | `FAN-5` | `200` | `XING-5 (gate) -> CLI-1 (gate) -> FAN-5` | `CLI-1` vẫn bị chặn `Max output` |
| **`2107`** | `23:23:03` | `turn_11_1033a5dc` | `openai_responses -> openai_responses` | **`CLI-1`** | **`404`** | `XING-5 (gate) -> CLI-1 (4xx)` | `CLI-1` mở `max_output=512000`, gọi `/responses` trên Cline → `404`, `script_action="stop"`; `NH_WIRE_TRACE` gắn nhầm `upstream_turn_limit` |
| `2108` | `23:24:13` | `turn_13_b4614c7e` | `openai_responses -> openai` | `CLI-1` | `200` | `XING-5 (gate) -> CLI-1` | `prov-cline.protocol` đổi sang `openai` → `200 OK` |
| `2109..2115` | `23:24:23–23:25:09` | `turn_9_68db8a9d`, `turn_10_ac610dce` | `openai_responses -> openai` | `CLI-1` | `200` | `XING-5 (gate) -> CLI-1` | `CLI-1` ổn định `200 OK`, cache `78.68%–98.68%` |

---

## 4. Phân tích cơ chế & Vị trí lỗi trong mã nguồn

1. **Cơ chế định tuyến (Hoạt động đúng thiết kế):**
   - `XING-5` (`prov-xingchi-api`) có `turn_limit_scope = "session"`, `max_requests_per_turn = 105`, `allow_requests_per_turn = 104`. Khi đạt `104` request `2xx` trong `session-b89a39d3-3228-4d55-bd94-e994dfc6b599`, Proactive Gate chặn `XING-5` và chuyển tiếp sang `CLI-1` (`turn_limit` / `gate_blocked` không dừng chuỗi).
   - `CLI-1` trả `404 Not Found` (`4xx`), khớp `error_script["4xx"] = [{"action": "stop"}]`, nên dừng trả lỗi về client mà không failover sang `FAN-5`.
2. **Lỗi phân loại trong [`wire_trace_recorder/atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py#L60-L69):**
   - Khi `outcome_category == "client_4xx"`, điều kiện `any(classify_turn_limit_gate_reason(...) for a in attempts)` đọc nhầm `gate_reason` của `attempt 1` (`XING-5`) rồi kết hợp với `last_a.attempt_kind == "upstream_call"` (`attempt 2`, `CLI-1`), tạo ra nhãn sai `"Hết lượt prompt (upstream → 400)"` cho lỗi `HTTP 404` không liên quan đến turn limit.
   - Kiểm tra toàn DB `diagnostic_events`: tại thời điểm điều tra chỉ có `1` bản ghi dính lỗi này là `RL 2107` (`req-2c3af7d9ff784c68be4213dcbfd21dfe`).

---

## 5. Nhận định SAI → Sự thật ĐÚNG

| Nhận định SAI (dễ hiểu nhầm từ log/UI) | Sự thật ĐÚNG (đã kiểm chứng trên DB & code) |
|---|---|
| `RL 2107` bị lỗi ở `XING-5` rồi nhảy sang `CLI-1`, hoặc `CLI-1` bị lỗi `Hết lượt prompt (upstream → 400)` | `XING-5` **không** bị lỗi upstream mà bị **Proactive Gate** chặn do đạt ngưỡng `104/105` lượt phiên trên `prov-xingchi-api` nên xoay sang `CLI-1`. Tại `CLI-1`, lỗi thật là **`HTTP 404 Not Found`** (gọi sai protocol `openai_responses` lên Cline API) và đã **dừng (`stop`)** tại `CLI-1`. Nhãn `Hết lượt prompt (upstream → 400)` là bug phân loại trong `wire_trace_recorder.classify_error_stage()`. |

---

## 6. Kiểm tra `tap_mode = False` & `tap_mode = True` (`IR-03`)

- `RL 2107` thất bại trước byte đầu (`status_code = 404`, `stream_started = False`), không đi vào nhánh SSE stream (`StreamEmitter` hay `tap_passthrough`).

---

## 7. Điều kiện dừng / Dấu hiệu hỏng (`Stop Conditions`)

- Nếu `outcome_category == "client_4xx"` và `last_a` là `upstream_call` với `status_code != 400` hoặc `error_code != "turn_limit_reached"`, `NH_WIRE_TRACE` tuyệt đối không được gắn `error_stage.code = "upstream_turn_limit"`.

---

## 8. Chưa làm / Chưa verify

- **Chưa sửa code** `d:\Code\nh-router\app\atoms\L3_protocol_bridge\wire_trace_recorder\atom.py` (chưa bỏ `any(...)` trên các attempt `gate_blocked` trước đó khi `last_a` là `upstream_call` non-turn-limit `4xx`), vì phiên này chỉ yêu cầu điều tra nguyên nhân.
- Chưa xác minh lịch sử audit log thao tác UI chính xác lúc sửa `CLI-1.max_output` (`128000 → 512000`) và `prov-cline.protocol` (`openai_responses → openai`) trong khoảng `23:22:57–23:24:13`.

---

## 9. Tài liệu & Mã nguồn liên quan

- [`d:\Code\nh-router\app\atoms\L3_protocol_bridge\wire_trace_recorder\atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py#L60-L69)
- [`d:\Code\nh-router\tests\atoms\test_l3_wire_trace_recorder.py`](file:///d:/Code/nh-router/tests/atoms/test_l3_wire_trace_recorder.py)
- [`d:\Code\nh-router\docs\investigations\INDEX.md`](file:///d:/Code/nh-router/docs/investigations/INDEX.md)
