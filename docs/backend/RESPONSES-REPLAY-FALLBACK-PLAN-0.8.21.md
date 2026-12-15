# Kế hoạch vá 0.8.21 — Replay thất bại thì hạ cấp cold-resume

**Trạng thái:** `IN_PROGRESS` · Đã xong bước 1 của §10, tiếp theo là bước 2 (RED) · **Ngày lập:** 2026-12-15 · **Phiên gốc:** điều tra [INV-20261215-004](../investigations/cases/INV-20261215-004-dsh-summary-only-replay.md) / [INV-20261215-005](../investigations/cases/INV-20261215-005-zai-context.md)
**Phiên bản đích:** `0.8.21` (SemVer patch, bắt buộc theo `AGENTS.md` §0)
**Chủ sở hữu code dự kiến:** `L3_protocol_bridge/replay_route`, `L3_protocol_bridge/responses_replay`, `app/config.py`

> Tài liệu này là **bản giao việc**, không phải đặc tả đã chốt. Phiên code phải tự kiểm chứng lại từng dòng code trên HEAD trước khi sửa. Mọi số liệu bằng chứng bên dưới đã đo trên DB live `data/nh_router.db` ngày 2026-12-15 (chỉ đọc).

---

## 1. Vấn đề người dùng báo

Client DSH (`cli-dsh`) đã **bật allowlist replay** (`NH_RESPONSES_REPLAY_CLIENTS` chứa `cli-dsh`) nhưng vẫn chết một lượt:

```
This turn failed
nh-router API error (400): {"code":"replay_blocked","message":"invalid_history"}
```

Kỳ vọng của người dùng: *"lỗi thì nhảy sang nhà khác chạy tiếp, không bao giờ fail"* — giống `cli-hermes-isb-1/2` đang tự chạy.

Thực tế: allowlist replay **không** phải là cơ chế "luôn chạy tiếp". Nó chỉ nới điều kiện *được phép* gửi history Responses sang issuer khác. Khi history không tái dựng được (thiếu ciphertext), router chặn cục bộ bằng `400 replay_blocked` — và **không có đường hạ cấp**.

---

## 2. Bằng chứng đo được (DB live, 2026-12-15)

### 2.1 Số lượt `replay_blocked` theo client

| client | số lượt | leg ghi nhận |
|---|---|---|
| `cli-dsh` | 34 | 28 (không gắn leg) + 6 `KEYRUO-1` |
| `cli-zcode` | 14 | `GRQ-1` (5), `NOV-2` (3), `FAN-6` (1), 5 không leg |
| `cli-hermes-isb-1` | 3 | `GRQ-1` |
| `cli-hermes-isb-2` | 6 | `GRQ-1` |

Truy vấn tái hiện:

```sql
SELECT client_id, leg_id, COUNT(*) n FROM request_logs
WHERE final_error_message LIKE '%replay_blocked%'
GROUP BY client_id, leg_id ORDER BY n DESC;
```

### 2.2 Lỗi decrypt 502 (nhánh "cho replay nhưng issuer không giải mã được")

| client | leg | lớp lỗi | số lần |
|---|---|---|---|
| `cli-zcode` | `XING-2` | `5xx` | 19 |
| `cli-bao-cao` | `XING-1` | `stream_error` | 1 |
| `cli-dsh` | `XING-5` | `5xx` | 1 |

SQL: `LOWER(COALESCE(a.error_message,'')) LIKE '%decrypt%'`.

### 2.3 Vì sao hermes "tự chạy"

Hermes dùng dây `tpl-hermes` gồm `XING-7` (Responses) + `GRQ-1`/`BEA-1`/`UNO-1` (**chat-only**). Khi failover sang leg chat, bridge dịch Responses → Chat và **ciphertext rụng ngay trong bước dịch**, nên không có cửa gửi ciphertext sang nhà lạ. Đo được: `cli-hermes-isb-1` = 179 lượt `openai_responses` trên `XING-7`, còn `GRQ-1/BEA-1` toàn `openai`. `cli-hermes-isb-2` = 255 lượt `XING-7`, `GRQ-1/UNO-1` toàn `openai`.

Đây là **tai nạn cấu trúc dây**, không phải fence/replay: một khi leg dự phòng là chat-only thì payload đã mất ciphertext trước khi fence xét.

### 2.4 Điểm mấu chốt đã bỏ sót trong cấu hình hiện tại

`app/config.py:117-122`:

```python
responses_replay_clients: tuple[str, ...] = field(default_factory=lambda: tuple(
    cid.strip() for cid in os.getenv('NH_RESPONSES_REPLAY_CLIENTS', 'cli-dsh').split(',')
    if cid.strip() and cid.strip().lower() != 'off' and '*' not in cid))
# An explicit replay policy replaces the default, including this single-route recovery.
responses_cold_resume_clients: tuple[str, ...] = field(default_factory=lambda: (
    () if 'NH_RESPONSES_REPLAY_CLIENTS' in os.environ else ('cli-zcode',)))
```

Hệ quả khi đặt `setx NH_RESPONSES_REPLAY_CLIENTS "cli-dsh,cli-zcode"`:

1. `replay` có `cli-dsh, cli-zcode`;
2. `cold_resume` **mất trắng** vì biến replay xuất hiện → `()`.

Tức là đường "hạ cấp bỏ ciphertext" của zcode **bị tắt bởi chính lệnh bật replay**. Đây là lý do phổ biến nhất khiến người ta thấy "bật allowlist rồi vẫn lỗi": họ vừa bật replay, vừa vô tình phá cold-resume. Tài liệu hiện tại (`SESSION-CONTINUITY.md` §14:381) chỉ ghi replay dừng ở 409; **không** ghi việc replay và cold_resume loại trừ nhau.

---

## 3. Đường code hiện tại (phải đọc lại trên HEAD trước khi sửa)

### 3.1 Quyết định replay

`app/atoms/L3_protocol_bridge/replay_route/atom.py`:

- `:82-100` khởi tạo: `enabled = client in settings.responses_replay_clients`, `cold_resume = client in settings.responses_cold_resume_clients`.
- `:102-131` `bind()` chọn leg có issuer sở hữu ciphertext; chỉ leg tĩnh bị tắt mới bị gạt.
- `:185-190` `validate()` → gate của leg (`evaluate_chain_leg_gate`), fail = `ReplayBlocked('replay_gate')`.
- **`:192-212` `context()`** — chỗ phát lỗi người dùng gặp:
  - `same = not unverified and fence.allow(issuer)`; nếu owners lệch issuer → `same = False`.
  - `if not self.enabled and issuer != resume_issuer: raise ReplayBlocked('issuer_mismatch')` → 400 `issuer_mismatch`.
  - `if src_proto/up_proto không cùng Responses: raise ReplayBlocked('issuer_mismatch')`.
  - Nếu `enabled`: gọi `compatible_payload(inbound.original_payload, resume_interrupted=...)`; nếu trả `None` → `raise ReplayBlocked(self.reason)` → **400 `invalid_history`**.
- `:214-236` `prepare()` — chốt issuer, ghi event `NH_ISSUER_REPLAY`, validate wire.
- `:243-246` `skip_reason()` — lưu `self.blocked = reason` và phát `NH_REQUEST_DEADLINE_PRESSURE` với `replay_blocked_reason`.

### 3.2 Vì sao `invalid_history`

`app/atoms/L3_protocol_bridge/responses_replay/atom.py`:

- `:102-116` item `reasoning` phải `status == completed` **và** `encrypted_content` còn thật:
  `if item.get("status","completed") != "completed" or not _present(item.get("encrypted_content")): return [], "invalid_history"`.
  Không có item `reasoning` nào được phép "trống ciphertext".
- `:154-176` `compatible_payload()` trả `(payload, reason)` hoặc `(None, reason)`; reason là những mã sau:
  `stateful_reference`, `invalid_history`, `missing_history`, `invalid_tool_history`, `unsupported_summary`, `opaque_history`.

Nghĩa là: lịch sử có `reasoning` **đã bị strip ciphertext từ lượt trước** (do chính router cold-resume, hoặc SDK/DSH không gửi lại), thì replay không thể dựng payload, và hiện **không có nhánh nào cứu**. Đó chính là `invalid_history` của người dùng.

### 3.3 Trả lỗi cho client

`app/atoms/L3_protocol_bridge/continuity_route/atom.py:217-229` `exhausted()`:

```python
if self.replay.blocked and not self.budget.dispatches:
    code = 'replay_blocked'
    return fail(400, 'client_4xx', '4xx', code, {'error': {'code': code, 'message': self.replay.blocked}})
```

Không có dispatch nào được ghi (không tốn token, không chạm upstream) — hành vi đúng về mặt an toàn, sai về mặt sẵn sàng.

---

## 4. Nguyên nhân gốc (3 tầng, phải sửa cả 3 nếu muốn "không bao giờ fail")

| # | Tầng | Hiện trạng | Hệ quả |
|---|---|---|---|
| N1 | Cấu hình | Có `NH_RESPONSES_REPLAY_CLIENTS` thì `cold_resume` bị ép về `()` (`config.py:120-122`) | Không thể vừa replay vừa hạ cấp; bật replay phá đường thoát của zcode |
| N2 | Logic | `ReplayRoute.context()` `:198-210` chỉ có một đường; `compatible_payload` trả `None` = chết | `invalid_history`, `unsupported_summary`, `stateful_reference` đều thành 400 |
| N3 | Failover | `exhausted()` `:220-222` coi `replay.blocked` là lỗi client cuối cùng | Không có "best effort": không gửi được bản replay thì thà 400 còn hơn thử cấu hình an toàn hơn |

---

## 5. Thiết kế bản vá (chọn A, phụ B)

### A. Hạ cấp cold-resume khi replay không dựng được payload (mặc định TẮT)

**Hợp đồng mới:** `NH_RESPONSES_REPLAY_FALLBACK_CLIENTS` — danh sách client được phép hạ cấp.
Mặc định `()` để không đổi hành vi bất kỳ test/hiện trường nào.

Luồng mới trong `ReplayRoute.context()` (`:198-212`):

1. Giữ nguyên toàn bộ điều kiện cũ khi client **không** thuộc danh sách fallback → hành vi hôm nay (`400`).
2. Khi client thuộc danh sách fallback **và** `compatible_payload(...)` trả `None`:
   - gọi hàm mới `compatible_payload(..., drop_ciphertext=True)` (xem A2);
   - nếu trả payload → dùng payload đó (`self.plan`), phát event `NH_REPLAY_DEGRADED` với `cause=<reason cũ>` và tiếp tục gửi;
   - nếu vẫn `None` → `ReplayBlocked(reason_cuối)` như cũ (không nuốt lỗi).
3. **Không** đổi hành vi khi `replay` tắt hoàn toàn (client không thuộc `responses_replay_clients` → vẫn `issuer_mismatch` nếu issuer lệch).

**A2. `compatible_payload(drop_ciphertext=True)`** (mới, cùng file `responses_replay/atom.py`):

- Bỏ **toàn bộ** item `type == "reasoning"` (không thể tái tạo, không được bịa) — đây là điểm khác biệt so với `:112-116`: khi cờ bật thì *không* trả `invalid_history` vì thiếu ciphertext, chỉ cần item `reasoning` có `summary` hợp lệ hoặc bị bỏ.
- Nguyên tắc: **không** chuyển reasoning thành text, **không** đổi message/assistant/tool; chỉ loại item không thể chuyển.
- Bảo toàn thứ tự và toàn bộ `function_call`/`function_call_output`/`message`; `pending`/`seen` vẫn kiểm như cũ.
- Trả `reason = 'cold_resume'` khi phải hạ cấp để log phân biệt.

**A3. Log/telemetry:** event `NH_REPLAY_DEGRADED` (`severity=WARNING`, `category=recovery`) với `replay_blocked_reason`, `client_id`, `session_id`, `leg_id`, `degraded_to='cold_resume'`; bổ sung taxonomy `LOGGING-SPEC.md` §3.3. Không log ciphertext, không log body.

**A4. Cấu hình vận hành khuyến nghị (không đổi mặc định):**
`replay="cli-dsh,cli-zcode"`, `fallback="cli-dsh,cli-zcode"`, cold_resume giữ `('cli-zcode',)` hoặc thêm dsh tùy người dùng — nhưng **không loại trừ nhau nữa**: cho phép `NH_RESPONSES_COLD_RESUME_CLIENTS` đè độc lập, không bị ép `()` bởi biến replay (sửa `config.py:120-122`). Đây là N1.

### B. (phụ, khuyến nghị làm cùng) Khóa issuer theo session

Thêm trường `issuer_lock` vào `SESSION-CONTINUITY.md` §4 (không đổi REST/UI trong 0.8.21): khi client bật `replay`, fence ưu tiên leg thuộc đúng issuer sở hữu ciphertext (đã làm ở `available_credentials()` `:152-159`); bổ sung: nếu issuer sở hữu không còn leg khả dụng → log `NH_ISSUER_UNAVAILABLE` và *không* coi đó là lỗi client nếu fallback bật.

---

## 6. Phạm vi thay đổi dự kiến

| File | Việc | Loại |
|---|---|---|
| `app/config.py:117-122` | tách `NH_RESPONSES_COLD_RESUME_CLIENTS` độc lập; thêm `NH_RESPONSES_REPLAY_FALLBACK_CLIENTS` | sửa |
| `app/atoms/L3_protocol_bridge/responses_replay/atom.py` | thêm tham số `drop_ciphertext` + nhánh bỏ `reasoning` | sửa (giữ chữ ký cũ mặc định `False`) |
| `app/atoms/L3_protocol_bridge/replay_route/atom.py:198-212` | nhánh hạ cấp + event `NH_REPLAY_DEGRADED` | sửa |
| `docs/backend/SESSION-CONTINUITY.md` §4, §14 | hợp đồng 2 biến độc lập + giới hạn mới | docs |
| `docs/backend/LOGGING-SPEC.md` §3.3 | taxonomy `NH_REPLAY_DEGRADED` | docs |
| `tests/atoms/test_L3_replay_route.py` | case hạ cấp | test |
| `tests/atoms/test_L3_responses_replay.py` | unit `drop_ciphertext` | test |
| `AGENTS.md`, `CHANGELOG.md`, `SPEC.md`, `README.md`, `app/AGENTS.md`, `ui/AGENTS.md` | đồng bộ `0.8.21` | docs |
| `app/__init__.py`, `pyproject.toml`, `ui/package.json` | version | code |

`ui/` **không** đổi mã; `ui/package.json` chỉ bump version và rebuild `ui/dist/` (`Rule B10` yêu cầu hiển thị version khớp).

---

## 7. Test phải viết (RED trước)

Đặt tên theo hợp đồng mới, tham chiếu style sẵn có `tests/atoms/test_L3_replay_route.py:37-71`.

1. `test_replay_degraded_to_cold_resume_when_ciphertext_missing`
   - client `cli-dsh` trong cả hai allowlist `replay` + `fallback`;
   - giữ `rs_old` có ciphertext để kích hoạt `IssuerFence`, giữ đủ hai cặp công cụ và thêm một `reasoning` có `summary` hợp lệ nhưng thiếu `encrypted_content`. Tắt `XING-8` như nhánh `cold=True` để buộc dựng lại lịch sử trước lần gửi đầu. Giữ `broken` làm đối chứng cho lỗi thiếu kết quả công cụ.
   - kỳ vọng: `result.ok` và `len(ex.requests) >= 1`; wire **không** chứa ciphertext; body vẫn có `prior`/`result-1/2`; **không** có 400.
2. `test_replay_fallback_disabled_keeps_400`
   - cùng payload nhưng client **không** trong `fallback` → vẫn `400 replay_blocked` (chống hồi quy cho hành vi cũ).
3. `test_replay_still_replays_when_compatible`
   - history đủ ciphertext → `NH_ISSUER_REPLAY` xuất hiện, **không** hạ cấp (giữ cache/quality).
4. `test_cold_resume_env_independent_of_replay_env`
   - `monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS','cli-dsh,cli-zcode')` + `NH_RESPONSES_COLD_RESUME_CLIENTS='cli-zcode'`
   - `get_settings().responses_cold_resume_clients == ('cli-zcode',)` (bắt N1).
5. `test_drop_ciphertext_never_invents_reasoning` (unit, `test_L3_responses_replay.py`)
   - payload có `reasoning` với `summary` hợp lệ và ciphertext → kết quả bỏ item, **không** sinh `assistant` text mới.

Chạy:

```powershell
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -q tests/atoms/test_L3_replay_route.py tests/atoms/test_L3_responses_replay.py tests/atoms/test_L3_continuity_route.py
```

Không được `pytest.skip()`; exit 5 = FAIL.

---

## 8. Tác động cache-safe & rủi ro

- **Cache:** hạ cấp chỉ xảy ra khi replay bất khả thi; khi replay thành công, payload giữ nguyên → không phá prefix cache. Không xoay key, không đổi thứ tự leg.
- **Chất lượng:** bỏ item `reasoning` = mất chain-of-thought của lượt cũ; chấp nhận vì phương án thay thế là 400. Đổi lại không có dispatch nghĩa là không chạm upstream.
- **Không** chuyển `reasoning` thành message (điều `:102-116` cấm) — giữ bất biến "không bịa lịch sử".
- **Không** nới cho client ngoài allowlist; mặc định `fallback=()` để zero regression.

---

## 9. Điều kiện dừng — phải hỏi người dùng, không tự đoán

1. Nếu phát hiện `replay` và `cold_resume` còn bị ép loại trừ ở **nơi khác** ngoài `config.py:120-122` → dừng, ghi lại vị trí, không sửa lung.
2. Nếu DSH thực tế **không** gửi `reasoning` mà thay bằng `summary`-only ở mọi lượt → giả thuyết N2 sai; dừng để điều tra lại caller trước khi code nhánh mới.
3. Nếu `compatible_payload` đang được dùng ở nơi khác với kỳ vọng cố định `invalid_history` (grep `compatible_payload` toàn repo) → liệt kê caller, không đổi chữ ký mặc định.
4. Nếu phải đổi public REST/UI để bật fallback → **không** làm trong 0.8.21; ghi thành TODO sau `0.8.22`.

---

## 10. Checklist thực hiện (thứ tự bắt buộc)

1. **[ĐẠT 2026-12-15]** `git status` và đối chiếu 4 tệp backend với HEAD. Xem bàn giao bên dưới.
2. Thêm 4 test §7 (RED) → chạy, chứng minh đỏ, dán output vào phiên.
3. Sửa `config.py` (N1) — tách biến; chạy `test 4`.
4. Thêm `drop_ciphertext` (N2) + nhánh `context()` + event (N3).
5. GREEN toàn bộ test §7 + `tests/atoms/test_arch_guard.py`.
6. Bump `0.8.21` ở 3 nguồn + docs theo `AGENTS.md` §0.1; rebuild `ui/dist/` (chỉ đổi version).
7. `C:\Python314\python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/ -k "not test_b10_ui_untouched"`.
8. Cập nhật `docs/backend/SESSION-CONTINUITY.md` §4/§14 + `LOGGING-SPEC.md` §3.3 + `CHANGELOG.md#0821--2026-12-15`.
9. Viết `INV-20261215-006` nếu phát hiện mới trong lúc code; cập nhật `INDEX.md`.
10. Không commit khi chưa được lệnh.

### Bàn giao bước 1 · 2026-12-15

- `main` tại `32b6d49` (`0.8.16`), bản làm việc `0.8.20` có thay đổi chưa commit. `app/config.py:117–122` và `responses_replay/atom.py:102–116,154–176` khớp HEAD. Trong bản làm việc, `ReplayRoute.context()` ở dòng 194–214 (HEAD 180–200), `prepare()` ở 216–238. `RouteGuard.exhausted()` bắt đầu ở dòng 226 (HEAD 188), xét 429 trước 400 `replay_blocked` khi chưa gửi.
- `ReplayRoute.context()` là nơi duy nhất trong ứng dụng gọi `compatible_payload()` (dòng 205). `can_backup()` cũng gọi `context()` khi dò tuyến (dòng 171). Tránh ghi sự kiện hạ cấp chỉ vì dò tuyến. Hai test `test_only_full_stateless_native_input_is_eligible` và `test_refuses_malformed_history` kiểm tra `invalid_history` tại `tests/atoms/test_L3_responses_replay.py:151,162`. Giữ nguyên hành vi mặc định.
- Kiểm tra trực tiếp `compatible_payload(..., resume_interrupted=True)` và `IssuerFence` với dữ liệu giả cho thấy lịch sử hỗn hợp trả `invalid_history`, thiếu kết quả công cụ như `broken` trả `invalid_tool_history`, đủ ciphertext và có lượt user tiếp theo trả `compatible_without_summary`. Nếu chỉ có summary và không có dữ liệu ràng buộc khác thì `restricted=False`, router bỏ qua nhánh dựng lại.
- **Tiếp theo** là RED theo §7 (4 ca cấu hình/định tuyến và 1 ca unit). Giữ các ca ZCode `off` và `other_clients` khi chưa đặt biến cold-resume (`tests/atoms/test_L3_replay_route.py:411–432`). Lưu ý trước bước 5, `replay_route/atom.py` đã có 248 dòng và `continuity_route/atom.py` có 256 dòng, vượt trần B1 250 dòng ở tệp thứ hai ngay từ bản làm việc đầu phiên.

---

## 11. Prompt mở phiên mới (copy-paste)

```
Đọc docs/backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md và
docs/investigations/cases/INV-20261215-004-dsh-summary-only-replay.md trước khi làm.

Mục tiêu: bản vá 0.8.21 "replay thất bại thì hạ cấp cold-resume", mặc định TẮT
(NH_RESPONSES_REPLAY_FALLBACK_CLIENTS rỗng). Làm đúng checklist §10 của plan,
theo quy trình RED → GREEN. Không đổi mặc định của bất kỳ test/hiện trường nào
đang chạy; không đổi REST/UI; không commit.

Bắt đầu bằng: đọc lại app/config.py:110-130,
app/atoms/L3_protocol_bridge/replay_route/atom.py:82-246,
app/atoms/L3_protocol_bridge/responses_replay/atom.py:1-176,
app/atoms/L3_protocol_bridge/continuity_route/atom.py:217-229,
tests/atoms/test_L3_replay_route.py:37-90 và báo chênh lệch so với plan.
```

---

## 12. Chưa làm / Chưa verify

- **Chưa** sửa code gì trong phiên lập kế hoạch này (chỉ đọc DB `mode=ro`, đọc source, viết docs).
- **Chưa** kiểm chứng live: toàn bộ số liệu là SQLite cũ đã log; chưa replay lại request thật, chưa có client receipt.
- **Đã kiểm chứng ngoại tuyến** `get_settings()` trên `0.8.20` trong tiến trình Python riêng. Khi không đặt biến, replay là `('cli-dsh',)` và cold-resume là `('cli-zcode',)`. Đặt replay `cli-dsh,cli-zcode` thì cold-resume là `()` cả khi có và khi thiếu `NH_RESPONSES_COLD_RESUME_CLIENTS=cli-zcode`. Đặt replay `off` cùng biến cold-resume đó cũng trả `()` cho cả hai. Chưa có trường fallback. Chưa kiểm chứng trên tiến trình phục vụ.
- **Chưa** đo tác động chất lượng khi bỏ `reasoning` ở session dài (chỉ là thiết kế, cần rollout canary theo `§13 SESSION-CONTINUITY`).
- **Chưa** quyết định có thêm `issuer_lock` (mục B) vào cùng bản vá hay để 0.8.22.

---

## 13. Env vận hành — copy-paste và kiểm chứng

### 13.1 Trước bản vá: không env nào cứu được 400 `invalid_history`

| Biến | Hành vi hôm nay | Kết quả |
|---|---|---|
| `NH_RESPONSES_REPLAY_CLIENTS=cli-dsh,cli-zcode` | replay bật cho zcode | `cold_resume` bị ép `()` (`config.py:120-122`) → zcode mất đường bỏ ciphertext, 502/400 nhiều hơn |
| `NH_RESPONSES_REPLAY_CLIENTS=off` | tắt replay **và** xoá luôn cold_resume | dsh rơi vào `issuer_mismatch` → vẫn 400 |
| không set gì | như mặc định (replay `cli-dsh`, cold `cli-zcode`) | dsh vẫn `invalid_history` khi history thiếu ciphertext |

Biện pháp duy nhất trước bản vá: **mở session DSH mới** (history sạch, không còn `reasoning` thiếu ciphertext của lượt cũ).

### 13.2 Sau bản vá: set 3 biến (không phải 1)

```powershell
setx NH_RESPONSES_REPLAY_CLIENTS "cli-dsh,cli-zcode"
setx NH_RESPONSES_COLD_RESUME_CLIENTS "cli-zcode,cli-dsh"
setx NH_RESPONSES_REPLAY_FALLBACK_CLIENTS "cli-dsh,cli-zcode"
```

- `REPLAY` + `COLD_RESUME`: biến thứ hai là **mới** trong bản vá (tách khỏi biến replay, hết bị ép `()`).
- `REPLAY_FALLBACK_CLIENTS`: cờ bật "replay dựng payload không được → hạ cấp cold-resume thay vì 400". Mặc định rỗng, phải bật tay.

`setx` ghi vào `HKCU\Environment` (User-level): **chỉ process tạo sau mới thấy** → phải mở cửa sổ PowerShell mới và restart router (`nhctl serve` / tray).

### 13.3 Kiểm chứng runtime (bắt buộc sau khi restart)

```powershell
C:\Python314\python.exe -c "from app.config import get_settings as g; s=g(); print('replay:', s.responses_replay_clients); print('cold:', s.responses_cold_resume_clients); print('fallback:', getattr(s,'responses_replay_fallback_clients','CHUA CO FIELD'))"
```

Kỳ vọng (bản đã vá):

```
replay: ('cli-dsh', 'cli-zcode')
cold: ('cli-zcode', 'cli-dsh')
fallback: ('cli-dsh', 'cli-zcode')
```

Nếu in `CHUA CO FIELD` → router đang chạy bản **chưa vá**; khi đó 3 biến chưa có tác dụng và biến replay vẫn phá cold-resume như §13.1.

### 13.4 Kiểm chứng sau khi vá (offline, không cần mạng)

```powershell
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -q tests/atoms/test_L3_replay_route.py tests/atoms/test_L3_responses_replay.py
C:\Python314\python.exe -m pytest -q tests/test_design_spec.py
```

Sau khi tái hiện lượt lỗi bằng client dsh: log phải có `NH_REPLAY_DEGRADED` (một lần) thay vì `NH_REQUEST_DEADLINE_PRESSURE` + `replay_blocked_reason=invalid_history`.
