# Kế hoạch vá — Replay thất bại thì hạ cấp cold-resume

**Trạng thái** `RED_VERIFIED` · Đã hoàn tất bước 2 ngày 2026-12-16. Tiếp theo là [bước 3 trong §10](#10-checklist-thực-hiện-thứ-tự-bắt-buộc) trên cây làm việc đã có bản vá `0.8.32` chưa commit. · **Ngày lập gốc:** 2026-12-15 · **Refresh:** 2026-12-16 · **Phiên gốc:** điều tra [INV-20261215-004](../investigations/cases/INV-20261215-004-dsh-summary-only-replay.md) / [INV-20261215-005](../investigations/cases/INV-20261215-005-zai-context.md)
**Phiên bản đích:** patch tiếp theo sau HEAD tại thời điểm code (là `0.8.32` nếu HEAD vẫn là `0.8.31`); tên tệp giữ hậu tố `0.8.21` như mốc lịch sử vì `0.8.21` đã dùng cho Logs và `0.8.22` đã dùng cho BUG-04
**Chủ sở hữu code dự kiến:** `app/config.py`, `L3_protocol_bridge/responses_replay`, `L3_protocol_bridge/replay_route`, `L2_domain/session_continuity` (chỉ thêm tham số `severity` cho `event()`)

> Tài liệu này là **bản giao việc**, không phải đặc tả đã chốt. Phiên code phải tự kiểm chứng lại từng dòng code trên HEAD trước khi sửa. Số liệu DB dưới đây đo lại trên `data/nh_router.db` ngày 2026-12-16 bằng kết nối `mode=ro`; số liệu ngày 2026-12-15 giữ nguyên kèm nhãn để đối chiếu.

### Bàn giao bước 2 · 2026-12-16

- Đã kiểm tra 5 ca §7 có sẵn và bổ sung đối chứng. Ca `off` giữ fallback cho `cli-dsh` khi tắt replay. Dò dự phòng kiểm cả hai leg cùng provider khi tạm nghỉ hoặc hết quota, không gửi request và không phát `NH_REPLAY_DEGRADED`. Ca thành công kiểm `prompt_cache_key`, thứ tự `call_id`, nội dung wire và SSE hoàn tất đúng một lần.
- Tái hiện RED trên worktree tạm từ `b6605c2` (`0.8.31`) với 4 tệp test của cây làm việc. Chạy cụm §7 kèm `tests/atoms/test_L2_session_continuity.py` bằng `python.exe -B -m pytest -q -p no:cacheprovider` được **15 failed, 172 passed**. Trong đó có 2 lỗi ở tuyến replay, 5 lỗi cấu hình, 6 lỗi thiếu `drop_ciphertext`, 1 lỗi dò dự phòng và 1 lỗi severity. Đã dọn worktree tạm.
- Cùng bộ test trên bản vá `0.8.32` có sẵn đạt **185 passed, 2 failed**. Ca `test_replay_fallback_contrasts[missing_and_broken]` nhận `400 replay_blocked` với `invalid_history` khi vừa thiếu ciphertext vừa thiếu kết quả công cụ, 0 lần gửi. Theo §5.2, bước 4 cần giữ `invalid_tool_history` từ lần kiểm tra thứ hai trong `ReplayRoute.context()` khi hạ cấp thất bại. B10 báo hai thay đổi có sẵn ở `ui/AGENTS.md` và `ui/package.json`.
- **Bước 3** đối chiếu cấu hình có sẵn với §5.1 và chạy riêng `test_cold_resume_env_independent_of_replay_env`. Giữ các thay đổi chưa commit. Các mô tả trước bản vá và prompt ở §11 dưới đây thuộc mốc `0.8.31`.

### Bàn giao refresh 2026-12-16 (lịch sử trước bước 2)

- HEAD `b6605c2` (`0.8.31`), cây làm việc sạch trừ tệp chưa theo dõi `docs/design/sse-request-logged-schema-v1.json` (không thuộc phạm vi bản vá).
- Chưa triển khai bất kỳ phần nào: trong `app/` và `tests/` không có `drop_ciphertext`, `NH_REPLAY_DEGRADED`, `NH_RESPONSES_REPLAY_FALLBACK_CLIENTS` hay 5 test mới ở §7. `app/config.py:117-122` và `responses_replay/atom.py:102-116,154-176` còn nguyên văn như bản lập gốc.
- Baseline đã đo 2026-12-16: `tests/atoms/test_L3_replay_route.py` + `test_L3_responses_replay.py` + `test_L3_continuity_route.py` = **132 passed**. Runtime cục bộ đã đo bằng tiến trình Python riêng: mặc định `replay=('cli-dsh',)`, `cold=('cli-zcode',)`; đặt replay `cli-dsh,cli-zcode` kèm cold `cli-zcode` → `cold=()`; replay `off` → cả hai `()`. Chưa có trường fallback.
- Trần B1 là ràng buộc cứng của bản vá: `replay_route/atom.py` hiện **248/250 dòng**, `continuity_route/atom.py` **249/250**, `responses_replay/atom.py` 176/250, `session_continuity/atom.py` 235/250. Xem §5.4 trước khi viết code.
- File này là phiên chỉ sửa tài liệu (`*.md`) nên **không** nâng version; phiên code mới nâng patch và đồng bộ mọi nguồn ở §6.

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

## 2. Bằng chứng đo được (DB live, chỉ đọc)

### 2.1 Số lượt `replay_blocked` theo client

Đo lại ngày 2026-12-16 trên `request_logs.final_error_message`:

| client | số lượt | leg ghi nhận |
|---|---|---|
| `cli-dsh` | 34 | 28 (không gắn leg) + 6 `KEYRUO-1` |
| `cli-zcode` | 14 | `GRQ-1` (5), `NOV-2` (3), `FAN-6` (1), 5 không leg |
| `cli-hermes-isb-1` | 9 | `GRQ-1` |
| `cli-hermes-isb-2` | 11 | `GRQ-1` |

Tổng 68 lượt (số hermes tăng so với 3/6 lúc lập gốc ngày 2026-12-15; hai client kia không đổi). Truy vấn tái hiện:

```sql
SELECT client_id, leg_id, COUNT(*) n FROM request_logs
WHERE final_error_message LIKE '%replay_blocked%'
GROUP BY client_id, leg_id ORDER BY n DESC;
```

### 2.2 Lỗi decrypt 502 (nhánh "cho replay nhưng issuer không giải mã được")

Đo lại ngày 2026-12-16 trên `request_attempts.error_message` (bảng `attempts` trong bản nháp gốc không tồn tại; join `request_attempts.request_log_id = request_logs.id` nếu cần cột client):

| leg | số lần |
|---|---|
| `XING-2` | 19 |
| `XING-1` | 1 |
| `XING-5` | 1 |

SQL: `LOWER(COALESCE(a.error_message,'')) LIKE '%decrypt%'` trên `request_attempts a`. Trên `request_logs.final_error_message` chỉ còn 1 lượt (`cli-bao-cao`/`XING-1`) vì lỗi decrypt là lỗi từng attempt, không phải lỗi cuối. Phân bổ theo client lúc lập gốc: `cli-zcode`/`XING-2` 19 lần `5xx`, `cli-bao-cao`/`XING-1` 1 lần `stream_error`, `cli-dsh`/`XING-5` 1 lần `5xx`.

### 2.3 Vì sao hermes "tự chạy"

Hermes dùng dây `tpl-hermes` gồm `XING-7` (Responses) + `GRQ-1`/`BEA-1`/`UNO-1` (**chat-only**). Khi failover sang leg chat, bridge dịch Responses → Chat và **ciphertext rụng ngay trong bước dịch**, nên không có cửa gửi ciphertext sang nhà lạ. Đo được lúc lập gốc: `cli-hermes-isb-1` = 179 lượt `openai_responses` trên `XING-7`, còn `GRQ-1/BEA-1` toàn `openai`. `cli-hermes-isb-2` = 255 lượt `XING-7`, `GRQ-1/UNO-1` toàn `openai`.

Đây là **tai nạn cấu trúc dây**, không phải fence/replay: một khi leg dự phòng là chat-only thì payload đã mất ciphertext trước khi fence xét.

### 2.4 Điểm mấu chốt đã bỏ sót trong cấu hình hiện tại

`app/config.py:117-122` (còn nguyên trên HEAD `0.8.31`):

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

Tức là đường "hạ cấp bỏ ciphertext" của zcode **bị tắt bởi chính lệnh bật replay**. Đây là lý do phổ biến nhất khiến người ta thấy "bật allowlist rồi vẫn lỗi": họ vừa bật replay, vừa vô tình phá cold-resume. Tài liệu hiện tại (`SESSION-CONTINUITY.md:11-13`) chỉ ghi phục hồi mặc định của ZCode khi *chưa* đặt biến replay; **không** ghi việc replay và cold_resume loại trừ nhau.

---

## 3. Đường code hiện tại (HEAD `0.8.31`, phải đọc lại trước khi sửa)

### 3.1 Quyết định replay

`app/atoms/L3_protocol_bridge/replay_route/atom.py` (248 dòng):

- `:88-89` khởi tạo: `enabled = client in settings.responses_replay_clients`, `cold_resume = client in settings.responses_cold_resume_clients` (client chỉ xét khi `src_proto == 'openai_responses'`).
- `:103-132` `bind()` chọn leg có issuer sở hữu ciphertext; chỉ leg tĩnh bị tắt mới bị gạt. BUG-02 (`0.8.18`) ghi thêm `verified_issuer` tại `:128-129` để `available_credentials()` (`:153-160`) ưu tiên key khớp issuer trong cùng leg.
- `:187-192` `validate()` → gate của leg (`evaluate_chain_leg_gate`), fail = `ReplayBlocked('replay_gate')`.
- **`:194-214` `context()`** — chỗ phát lỗi người dùng gặp:
  - `same = not unverified and fence.allow(issuer)`; nếu owners lệch issuer → `same = False`.
  - `if not self.enabled and issuer != resume_issuer: raise ReplayBlocked('issuer_mismatch')` → 400 `issuer_mismatch`.
  - `if src_proto/up_proto không cùng Responses: raise ReplayBlocked('issuer_mismatch')`.
  - Nếu `enabled`: gọi `compatible_payload(inbound.original_payload, resume_interrupted=...)` tại `:205-207`; nếu trả `None` và chưa có `plan` → `raise ReplayBlocked(self.reason)` tại `:211-212` → **400 `invalid_history`** khi lý do là vậy.
- `:216-238` `prepare()` — chốt issuer, chuẩn bị wire, ghi event `NH_ISSUER_REPLAY` với `replay_mode=self.reason if cross else 'same_issuer'` tại `:237`.
- `:245-248` `skip_reason()` — lưu `self.blocked = reason` và phát `NH_REQUEST_DEADLINE_PRESSURE` với `replay_blocked_reason`.

Lưu ý lệch so với bản nháp gốc: `context()` ở `:194-214` (HEAD), không phải `:192-212` (cây làm việc `0.8.20`).

### 3.2 Vì sao `invalid_history`

`app/atoms/L3_protocol_bridge/responses_replay/atom.py` (176 dòng):

- `:102-116` item `reasoning`: kiểm tra `summary` (`:105-111`), khóa lạ/`content` (`:112-113`, ra `opaque_history`), rồi bắt buộc `status == completed` **và** `encrypted_content` còn thật tại `:114-115`: không có thì `invalid_history`. Item `reasoning` hợp lệ bị bỏ khỏi history (`continue`, không append) — bản replay độc lập vốn đã không mang reasoning.
- `:154-176` `compatible_payload(payload, *, resume_interrupted=False)` trả `(payload, reason)` hoặc `(None, reason)`; reason là những mã sau: `stateful_reference`, `invalid_history`, `missing_history`, `invalid_tool_history`, `unsupported_summary`, `opaque_history`, `compatible`, `compatible_without_summary`.

Nghĩa là: lịch sử có `reasoning` **đã bị strip ciphertext từ lượt trước** (do chính router cold-resume, hoặc SDK/DSH không gửi lại), thì replay không thể dựng payload, và hiện **không có nhánh nào cứu**. Đó chính là `invalid_history` của người dùng. Đã kiểm chứng trực tiếp trên HEAD: reasoning chỉ có `summary` hợp lệ mà thiếu ciphertext vẫn trả `invalid_history` (bước `:114-115` chạy trước khi bỏ item), kể cả khi có assistant message tiếp theo.

Caller duy nhất của `compatible_payload()` trong `app/` là `replay_route/atom.py:205` (qua re-export ở `responses_replay/__init__.py:2`). `can_backup()` (`replay_route/atom.py:162-185`) cũng gọi `context()` khi dò tuyến (`:171`) — điểm này quyết định vị trí phát telemetry ở §5.3.

### 3.3 Trả lỗi cho client

`app/atoms/L3_protocol_bridge/continuity_route/atom.py:219-231` `exhausted()` (file 249 dòng):

```python
if self.replay.delay and not self.budget.dispatches:
    return fail(429, 'final_error', '429', CACHE_PAUSE_CODE, rh={'retry-after': str(self.replay.delay)})
if self.replay.blocked and not self.budget.dispatches:
    code = 'replay_blocked'
    return fail(400, 'client_4xx', '4xx', code, {'error': {'code': code, 'message': self.replay.blocked}})
```

Không có dispatch nào được ghi (không tốn token, không chạm upstream) — hành vi đúng về mặt an toàn, sai về mặt sẵn sàng. Bản vá **không** sửa nhánh cuối này; nhánh hạ cấp nằm trong `context()` để `exhausted()` không bao giờ thấy `blocked` ở ca đủ điều kiện.

---

## 4. Nguyên nhân gốc (3 tầng, phải sửa cả 3 nếu muốn "không bao giờ fail")

| # | Tầng | Hiện trạng | Hệ quả |
|---|---|---|---|
| N1 | Cấu hình | Có `NH_RESPONSES_REPLAY_CLIENTS` thì `cold_resume` bị ép về `()` (`config.py:121-122`) | Không thể vừa replay vừa hạ cấp; bật replay phá đường thoát của zcode |
| N2 | Logic | `ReplayRoute.context()` `:204-212` chỉ có một đường; `compatible_payload` trả `None` = chết | `invalid_history`, `unsupported_summary`, `stateful_reference` đều thành 400 |
| N3 | Failover | `exhausted()` `:222-224` coi `replay.blocked` là lỗi client cuối cùng | Không có "best effort": không gửi được bản replay thì thà 400 còn hơn thử cấu hình an toàn hơn |

---

## 5. Thiết kế bản vá (chọn A, phụ B)

### 5.1 A1. Cấu hình độc lập (N1)

Ba biến môi trường, parser dùng chung một helper cấp module trong `app/config.py` (giữ nguyên ngữ nghĩa hiện tại của replay: strip từng token, bỏ token rỗng, bỏ `off` không phân biệt hoa thường, bỏ token chứa `*`):

| Biến | Trường `Settings` | Mặc định khi vắng mặt |
|---|---|---|
| `NH_RESPONSES_REPLAY_CLIENTS` | `responses_replay_clients` | `('cli-dsh',)` như hôm nay |
| `NH_RESPONSES_COLD_RESUME_CLIENTS` | `responses_cold_resume_clients` | Giữ hành vi cũ: `('cli-zcode',)` nếu `NH_RESPONSES_REPLAY_CLIENTS` cũng vắng mặt, ngược lại `()` |
| `NH_RESPONSES_REPLAY_FALLBACK_CLIENTS` | `responses_replay_fallback_clients` | `()` |

Tiền lệ (precedence) chốt cứng, có test §7.4 khóa lại:

- Chưa đặt biến nào → replay `('cli-dsh',)`, cold `('cli-zcode',)`, fallback `()`. Không đổi hành vi hiện trường.
- Đặt replay, không đặt cold → cold `()` như hôm nay (tương thích ngược; các ca `off`/`other_clients` ở `tests/atoms/test_L3_replay_route.py:411-432` phải giữ nguyên kết quả).
- Đặt cả replay và cold → cold theo biến cold (đây là sửa chữa N1).
- Đặt replay `off` kèm cold tường minh → cold theo biến cold. **Thay đổi hành vi có chủ đích so với hôm nay** (nay cả hai đều `()`); phải nêu rõ trong `CHANGELOG.md` và `SESSION-CONTINUITY.md`.
- Fallback mặc định rỗng: không client nào tự động được hạ cấp.

### 5.2 A2. `compatible_payload(drop_ciphertext=True)` (N2)

Thêm tham số từ khóa `drop_ciphertext: bool = False` vào `compatible_payload()` và luồng xuống `_history()` trong cùng file. Chữ ký mặc định `False` giữ nguyên hành vi cho caller hiện tại.

Ngữ nghĩa khi `drop_ciphertext=True` — chỉ nới **đúng một** điều kiện tại `responses_replay/atom.py:114-115`:

- Item `reasoning` thiếu `encrypted_content` không còn trả `invalid_history`; item bị bỏ khỏi history như reasoning hợp lệ vẫn bị bỏ (`continue`).
- Mọi kiểm tra còn lại giữ nguyên: hình dạng `summary` (`:105-111`, sai → `unsupported_summary`), khóa lạ/`content` (`:112-113`, sai → `opaque_history`), `status != completed` vẫn → `invalid_history`. Ngoài nhánh reasoning: `stateful_reference`, `invalid_tool_history` (cặp công cụ thiếu/trùng), `missing_history` (thiếu lượt user), `opaque_history` ở payload/tool đều chặn như cũ.
- Khi bỏ reasoning vì thiếu ciphertext: đặt `omitted_summary = needs_response = True` giống đường summary hợp lệ (`:111`), để các chốt cuối (`:129-130`, `:147-148`) vẫn phán quyết `unsupported_summary` khi lịch sử không đủ điều kiện bỏ tóm tắt. Ca đuôi chỉ có summary + lượt user tiếp theo khi không có `resume_interrupted` vẫn bị chặn như cũ ở chế độ thường; chế độ hạ cấp cũng không tự cứu ca này nếu `needs_response` chưa được đáp ứng.
- Trả reason `cold_resume` khi có ít nhất một item bị bỏ vì thiếu ciphertext; nếu không item nào rơi vào diện nới lỏng thì giữ reason cũ (`compatible`/`compatible_without_summary` hoặc mã lỗi gốc).
- Nguyên tắc bất biến: **không** chuyển reasoning thành text/message, **không** bịa assistant message, không đổi message/tool/`function_call`/`function_call_output`, bảo toàn thứ tự và kiểm tra `pending`/`seen`.

Luồng mới trong `ReplayRoute.context()` (thay khối `:204-212`):

1. Giữ nguyên toàn bộ điều kiện cũ khi client **không** thuộc danh sách fallback → hành vi hôm nay (`400`).
2. Khi `self.enabled` và client thuộc `responses_replay_fallback_clients`, bản thường trả `None`: gọi lại `compatible_payload(..., drop_ciphertext=True)` (cùng `resume_interrupted` như lần đầu); nếu trả payload → dùng làm `self.plan`, đặt `self.reason = 'cold_resume'`, lưu lý do gốc vào `self.degraded_from` để ghi log.
3. Nếu lần hạ cấp vẫn `None` → `ReplayBlocked(<reason của lần hạ cấp>)` như cũ (không nuốt lỗi). Vì chỉ điều kiện ciphertext khác đi, các lỗi không liên quan ciphertext giữ nguyên mã gốc.
4. **Không** đổi hành vi khi `replay` tắt hoàn toàn (client không thuộc `responses_replay_clients` → vẫn `issuer_mismatch` nếu issuer lệch; fallback không tự bật replay).

Thêm trường khởi tạo trong `ReplayRoute.__init__`: `self.fallback = client in settings.responses_replay_fallback_clients`, `self.degraded_from = ''`, `self.degraded_emitted = False`.

### 5.3 A3. Log/telemetry (N3)

Event mới `NH_REPLAY_DEGRADED`: `category=recovery`, `severity=WARNING`, trường `replay_blocked_reason=<degraded_from>`, `degraded_to='cold_resume'`; `client_id`/`session_id`/`leg_id`/`provider_id` đã có trong ngữ cảnh qua `record_context_event` (`app/atoms/L0_foundation/log_correlation/atom.py:224-240`) nên không cần truyền tay. Không log ciphertext, không log body.

Hai điểm bắt buộc vì hạ tầng hiện tại:

- `RequestBudget.event()` ở `app/atoms/L2_domain/session_continuity/atom.py:192-199` hardcode `'severity': 'INFO'` (`:198`). Thêm tham số từ khóa `severity: str = 'INFO'` truyền xuống dict sự kiện; mọi caller cũ giữ nguyên `INFO`. Đây là thay đổi tương thích ngược duy nhất ngoài hai atom replay.
- Chỉ phát **một lần mỗi request** tại `prepare()` khi bản hạ cấp thật sự được chuẩn bị để gửi: ở cuối khối `if issuer:` sau `prepare_bounded_wire` đã qua các chốt issuer/wire, với điều kiện `cross` và `self.reason == 'cold_resume'` và chưa phát, kèm cờ `self.degraded_emitted`. Tuyệt đối không phát trong `context()` vì `can_backup()` gọi `context()` để dò tuyến (dịch khô) — phát ở đó sẽ log "đã hạ cấp" cho những request chưa từng gửi. Event `NH_ISSUER_REPLAY` hiện có vẫn phát như cũ với `replay_mode='cold_resume'` ở ca này.

Bổ sung taxonomy `docs/backend/LOGGING-SPEC.md` §3.3 (`:178-211`): thêm dòng `NH_REPLAY_DEGRADED` **và** dòng `NH_ISSUER_REPLAY` (hiện chưa có dòng nào cho mã này trong §3.3 dù DB đã ghi 1671 sự kiện `INFO`; ghi chú là việc dọn nợ tài liệu kèm theo).

### 5.4 Ràng buộc trần B1 (250 dòng/atom)

Đo ngày 2026-12-16: `replay_route/atom.py` 248 dòng, `continuity_route/atom.py` 249, `responses_replay/atom.py` 176, `session_continuity/atom.py` 235, `app/config.py` 172.

- `responses_replay` (+~12 dòng) và `session_continuity` (+~2 dòng) và `config.py` còn đủ chỗ — sửa trực tiếp.
- `replay_route` chỉ còn 2 dòng headroom; nhánh hạ cấp + hai cờ + phát event ước tính +9–11 dòng → **vượt trần**. Phương án đã duyệt trước (không phải dừng hỏi): chuyển `AttemptStore` sang atom mới `L3_protocol_bridge/replay_store` với `ATOM.md` và test riêng, giữ DAG một chiều (atom mới không import `replay_route`). Lưu ý `_digest` hiện dùng chung cho cả `ReplayRoute.bind()`/`context()` (`:125`, `:196`), nên atom mới phải xuất hàm này (đặt tên công khai, ví dụ `digest_id`) và `replay_route` import lại từ đó. Đồng thời `replay_route/__init__.py` re-export `AttemptStore` để caller hiện tại (`stream_and_response_bridge/atom.py:34` import `AttemptStore` từ gói `replay_route`) không đổi. Chỉ tách khi diff thật vượt 250 dòng; ghi quyết định vào `ATOM.md` của cả hai atom.
- Cấm đạt trần bằng nén dòng, `;` packing hoặc giấu logic trong `__init__.py` (guard B1 kiểm cả ba). `continuity_route/atom.py` **không** sửa trong bản vá này (249 dòng, `exhausted()` giữ nguyên).

### 5.5 B. (phụ, khuyến nghị làm cùng) Khóa issuer theo session

Thêm trường `issuer_lock` vào `SESSION-CONTINUITY.md` §4 (không đổi REST/UI trong bản vá này): khi client bật `replay`, fence ưu tiên leg thuộc đúng issuer sở hữu ciphertext (đã làm ở `available_credentials()` `:153-160` từ BUG-02); bổ sung: nếu issuer sở hữu không còn leg khả dụng → log `NH_ISSUER_UNAVAILABLE` và *không* coi đó là lỗi client nếu fallback bật.

### 5.6 Ràng buộc tương tác với BUG-01..04 (đã chốt ở `ROUTING-FIX-PLAN-0.8.15.md:93-103`)

- Provider đang `paused` (BUG-03) hoặc `quota_paused` (BUG-04) không được thành backup chỉ vì có payload hạ cấp: `has_backup()`/`can_backup()` giữ nguyên thứ tự và các tập pause hiện tại.
- Bản hạ cấp vẫn chịu gate hiện hành (`replay_gate` tại `validate()`), trần dispatch/byte, deadline monotonic của `RequestBudget`, `turn_limit → stop` (BUG-01 `resend_gate`), disconnect và lựa chọn direct/live/buffered. Không tạo ngân sách mới, không retry sau khi upstream đã commit nội dung; sidecar/usage chỉ lưu từ lần gửi thành công.
- Cùng issuer hợp lệ giữ nguyên payload gốc kể cả ciphertext; replay thường còn dựng được thì không hạ cấp (test §7.3 khóa).

---

## 6. Phạm vi thay đổi dự kiến

| File | Việc | Loại |
|---|---|---|
| `app/config.py:117-122` | helper parser dùng chung; `NH_RESPONSES_COLD_RESUME_CLIENTS` độc lập với tiền lệ §5.1; thêm `NH_RESPONSES_REPLAY_FALLBACK_CLIENTS` | sửa |
| `app/atoms/L3_protocol_bridge/responses_replay/atom.py` | thêm tham số `drop_ciphertext` + nhánh bỏ reasoning thiếu ciphertext (chỉ nới `:114-115`) | sửa (giữ chữ ký cũ mặc định `False`) |
| `app/atoms/L3_protocol_bridge/replay_route/atom.py` | nhánh hạ cấp trong `context()` + cờ `fallback`/`degraded_from`/`degraded_emitted` + event tại `prepare()` | sửa |
| `app/atoms/L3_protocol_bridge/replay_store/` (`ATOM.md`, `__init__.py`, `atom.py`) | chỉ khi tràn trần B1: tiếp nhận `AttemptStore` như §5.4 | mới, có điều kiện |
| `app/atoms/L2_domain/session_continuity/atom.py:192-199` | `event()` nhận `severity` từ khóa, mặc định `INFO` | sửa nhỏ |
| `app/atoms/L3_protocol_bridge/replay_route/ATOM.md`, `responses_replay/ATOM.md` (+ `replay_store/ATOM.md` nếu tách) | hợp đồng mới, số dòng, kết quả kiểm chứng | docs |
| `docs/backend/SESSION-CONTINUITY.md` §4 (`:107`), bullet issuer (`:231`), §14 (`:381`) | tiền lệ 3 biến độc lập; hợp đồng hạ cấp và giới hạn mới; phân biệt "replay" này với replay của single-flight ở §14 | docs |
| `docs/backend/LOGGING-SPEC.md` §3.3 | taxonomy `NH_REPLAY_DEGRADED` + bổ sung dòng thiếu `NH_ISSUER_REPLAY` | docs |
| `docs/backend/ROUTING-FIX-PLAN-0.8.15.md` (mục phối hợp replay) | cập nhật mục phối hợp sau khi bản vá landed (tránh hai nguồn mâu thuẫn) | docs |
| `tests/atoms/test_L3_replay_route.py` | ca hạ cấp + đối chứng §7 | test |
| `tests/atoms/test_L3_responses_replay.py` | unit `drop_ciphertext` §7 | test |
| `tests/atoms/test_L3_continuity_route.py` | chỉ khi `session_continuity.event()` đổi chữ ký: khẳng định severity mặc định/bổ sung | test |
| `tests/atoms/test_L3_replay_store.py` | chỉ khi tách atom ở §5.4 | test |
| `AGENTS.md`, `CHANGELOG.md`, `SPEC.md`, `README.md`, `app/AGENTS.md`, `ui/AGENTS.md` | đồng bộ version đích + mục kế hoạch đã triển khai | docs |
| `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `desktop/flying-logs/Cargo.toml` (+ lockfile liên quan nếu có) | version; `tests/test_design_spec.py:460-500` kiểm cả 5 nguồn này | code+docs |

`ui/` **không** đổi mã nguồn; chỉ bump version trong `ui/package.json` và rebuild `ui/dist/` (`Rule B10` yêu cầu hiển thị version khớp).

---

## 7. Test phải viết (RED trước)

Đặt tên theo hợp đồng mới, tham chiếu style sẵn có `tests/atoms/test_L3_replay_route.py:37-71` (fixture `exchange()`: leg `XING-8` có `rs_old` ciphertext `OPAQUE_A`, cặp công cụ `c1`/`c2` đủ hai chiều, `set_disabled(ex, 'XING-8')` ép đường dựng lại lịch sử như nhánh `cold=True`).

1. `test_replay_degraded_to_cold_resume_when_ciphertext_missing`
   - client `cli-dsh` trong cả hai allowlist `replay` + `fallback`;
   - giữ `rs_old` có ciphertext để kích hoạt `IssuerFence`, giữ đủ hai cặp công cụ và thêm một `reasoning` có `summary` hợp lệ nhưng thiếu `encrypted_content`. Tắt `XING-8` như nhánh `cold=True` để buộc dựng lại lịch sử trước lần gửi đầu.
   - kỳ vọng: `result.ok` và **đúng** số request kỳ vọng theo fixture (không chỉ `>= 1`); wire **không** chứa ciphertext và không chứa text summary; body vẫn có `prior`/`result-1/2`; **không** có 400; đúng một sự kiện `NH_REPLAY_DEGRADED` severity `WARNING` với `replay_blocked_reason=invalid_history`, `degraded_to=cold_resume`, và không có chuỗi ciphertext trong `context_json`.
2. `test_replay_fallback_disabled_keeps_400`
   - cùng payload nhưng client **không** trong `fallback` → vẫn `400 replay_blocked` với message `invalid_history`, 0 request (chống hồi quy cho hành vi cũ).
3. `test_replay_still_replays_when_compatible`
   - history đủ ciphertext → `NH_ISSUER_REPLAY` xuất hiện với `replay_mode` không phải `cold_resume`, **không** có `NH_REPLAY_DEGRADED` (giữ cache/quality).
4. `test_cold_resume_env_independent_of_replay_env` (tham số hóa các tổ hợp §5.1)
   - chưa đặt gì → replay `('cli-dsh',)`, cold `('cli-zcode',)`, fallback `()`;
   - `NH_RESPONSES_REPLAY_CLIENTS='cli-dsh,cli-zcode'` một mình → cold `()` (tương thích ngược);
   - thêm `NH_RESPONSES_COLD_RESUME_CLIENTS='cli-zcode'` → cold `('cli-zcode',)` (bắt N1);
   - replay `off` + cold tường minh → cold theo biến cold;
   - `off`/`*` trong fallback bị lọc như replay.
5. `test_drop_ciphertext_never_invents_reasoning` (unit, `test_L3_responses_replay.py`)
   - payload có `reasoning` với `summary` hợp lệ và ciphertext → kết quả bỏ item, **không** sinh `assistant` text mới;
   - reasoning thiếu ciphertext + summary hợp lệ + có assistant tiếp theo → trả payload với reason `cold_resume`;
   - đối chứng vẫn chặn: `status != completed` → `invalid_history`; khóa lạ trên reasoning → `opaque_history`; summary sai hình dạng → `unsupported_summary`; cặp công cụ thiếu → `invalid_tool_history` kể cả khi `drop_ciphertext=True`.

Đối chứng bắt buộc đi kèm (trong cùng các test trên hoặc ca riêng):

- Replay tắt toàn bộ nhưng fallback bật → giữ `issuer_mismatch` nếu issuer lệch (fallback không tự bật replay).
- History hỏng kiểu `broken` (thiếu kết quả công cụ) với fallback bật → vẫn `400 invalid_tool_history`, không hạ cấp.
- `can_backup()` dò tuyến trong ca hạ cấp được → **không** phát `NH_REPLAY_DEGRADED` cho lần dò; sự kiện chỉ xuất hiện ở lần `prepare()` thật.
- Provider đứng trước đang paused/quota cạn (fixture BUG-03/04) → payload hạ cấp không biến provider đó thành backup.

Chạy:

```powershell
cd .
python.exe -m pytest -q tests/atoms/test_L3_replay_route.py tests/atoms/test_L3_responses_replay.py tests/atoms/test_L3_continuity_route.py tests/atoms/test_L3_issuer_fence.py tests/atoms/test_arch_guard.py
```

Không được `pytest.skip()`; exit 5 = FAIL. RED phải được chứng minh đỏ trước khi sửa code (bước 2), gồm đủ 5 ca + đối chứng.

---

## 8. Tác động cache-safe & rủi ro

- **Cache:** hạ cấp chỉ xảy ra khi replay bất khả thi; khi replay thành công, payload giữ nguyên → không phá prefix cache. Không xoay key, không đổi thứ tự leg.
- **Chất lượng:** bỏ item `reasoning` = mất chain-of-thought của lượt cũ; chấp nhận vì phương án thay thế là 400. Đổi lại không có dispatch nghĩa là không chạm upstream.
- **Không** chuyển `reasoning` thành message (điều `:102-116` cấm) — giữ bất biến "không bịa lịch sử".
- **Không** nới cho client ngoài allowlist; mặc định `fallback=()` để zero regression.
- Hệ quả cấu hình cần nêu khi phát hành: replay `off` kèm biến cold tường minh nay được tôn trọng (trước đây bị ép `()`); người vận hành đang dựa vào hành vi ép cũ sẽ thấy cold-resume bật lại với đúng danh sách đã khai báo.

---

## 9. Điều kiện dừng — phải hỏi người dùng, không tự đoán

1. Nếu phát hiện `replay` và `cold_resume` còn bị ép loại trừ ở **nơi khác** ngoài `config.py:117-122` → dừng, ghi lại vị trí, không sửa lung. (Đã rà ngày 2026-12-16: hai trường chỉ được đọc ở `replay_route`.)
2. Nếu DSH thực tế **không** gửi `reasoning` mà thay bằng `summary`-only ở mọi lượt → giả thuyết N2 sai; dừng để điều tra lại caller trước khi code nhánh mới.
3. Nếu `compatible_payload` đang được dùng ở nơi khác với kỳ vọng cố định `invalid_history` (grep `compatible_payload` toàn repo) → liệt kê caller, không đổi chữ ký mặc định. (Đã rà ngày 2026-12-16: caller duy nhất trong `app/` là `replay_route:205`.)
4. Nếu phải đổi public REST/UI để bật fallback → **không** làm trong bản vá này; ghi thành TODO cho patch sau.
5. Nếu tách `AttemptStore` ở §5.4 không giữ được re-export tương thích hoặc phá DAG/test hiện có → dừng ở bước đo dòng, trình bày phương án thay thế thay vì nén dòng.
6. Nếu `severity=WARNING` cho event hạ cấp đòi hỏi sửa hạ tầng log ngoài `session_continuity.event()` → dừng, ghi phạm vi phát sinh, không tự mở rộng.

---

## 10. Checklist thực hiện (thứ tự bắt buộc)

1. **[ĐẠT 2026-12-16]** `git status`, `git rev-parse HEAD` và đối chiếu 4 tệp backend với HEAD `0.8.31` (`b6605c2`). Xem bàn giao refresh ở đầu tài liệu.
2. **[ĐẠT 2026-12-16]** Kiểm chứng 5 test §7 và các đối chứng (RED). Xem [bàn giao bước 2](#bàn-giao-bước-2--2026-12-16) ở đầu tài liệu.
3. Sửa `config.py` (N1) — helper parser + biến cold độc lập + biến fallback; chạy test 4.
4. Thêm `drop_ciphertext` (N2) trong `responses_replay`; thêm `severity` cho `session_continuity.event()`; thêm nhánh hạ cấp + cờ + event trong `replay_route` (N3). Đo số dòng ngay: nếu `replay_route/atom.py` vượt 250, thực hiện tách `replay_store` theo §5.4 trước khi sang bước 5.
5. GREEN toàn bộ test §7 + `tests/atoms/test_arch_guard.py`; chạy lại hồi quy BUG-01..04 liên quan issuer/replay/pause/quota (`test_L3_replay_route.py`, `test_L3_continuity_route.py`, integration issuer/quota) và chứng minh fallback bật/tắt, replay tắt, history đủ/hỏng, gate chặn, dry-run không phát event.
6. Bump patch đích ở mọi nguồn §6 (gồm `desktop/flying-logs/Cargo.toml`); rebuild `ui/dist/` (chỉ đổi version); kiểm `tests/test_design_spec.py::test_version_single_source_of_truth_synced`.
7. `python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/ -k "not test_b10_ui_untouched"`; ghi riêng kết quả B10 nếu vướng thay đổi có sẵn của người dùng.
8. Cập nhật `docs/backend/SESSION-CONTINUITY.md` §4/bullet issuer/§14 + `LOGGING-SPEC.md` §3.3 + `ATOM.md` các atom đã chạm + mục phối hợp trong `ROUTING-FIX-PLAN-0.8.15.md` + `CHANGELOG.md` ở version đích.
9. Viết hồ sơ `INV-YYYYMMDD-NNN` tiếp theo còn trống trong ngày làm việc nếu phát hiện mới trong lúc code (các số `INV-20261215-001..009` đã dùng hết); cập nhật `INDEX.md`.
10. Không commit khi chưa được lệnh.

### Bàn giao đối chiếu bước 1 · 2026-12-16 (thay cho bàn giao 2026-12-15)

- HEAD `b6605c2` (`0.8.31`). `app/config.py:117-122` và `responses_replay/atom.py:102-116,154-176` khớp nguyên văn bản lập gốc. `ReplayRoute.context()` ở `:194-214` (HEAD), `prepare()` ở `:216-238`, `skip_reason()` ở `:245-248`. `RouteGuard.exhausted()` ở `continuity_route/atom.py:219-231`, xét pause 429 trước 400 `replay_blocked` khi chưa gửi — giữ nguyên thiết kế đó, bản vá chèn nhánh hạ cấp ở `context()` chứ không sửa `exhausted()`.
- `ReplayRoute.context()` là nơi duy nhất trong ứng dụng gọi `compatible_payload()` (`:205`). `can_backup()` cũng gọi `context()` khi dò tuyến (`:171`, dùng bởi `has_backup()` trong `continuity_route`) — vì vậy event hạ cấp chỉ được phát trong `prepare()` kèm cờ chống trùng, không phát khi dò.
- Kiểm tra trực tiếp `compatible_payload` và `IssuerFence` với dữ liệu giả: history đủ ciphertext trả `compatible` (reasoning bị bỏ khỏi bản sao như cũ); reasoning chỉ có summary hợp lệ mà thiếu ciphertext trả `invalid_history` cả khi có assistant tiếp theo lẫn ở đuôi; thiếu kết quả công cụ trả `invalid_tool_history`; đủ ciphertext kèm lượt user tiếp theo sau summary gián đoạn trả `compatible_without_summary` khi có `resume_interrupted`. Nếu chỉ có summary và không có dữ liệu ràng buộc issuer thì `restricted=False`, router bỏ qua nhánh dựng lại — fixture RED phải có phần ràng buộc (`rs_old` ciphertext) như §7.
- Hai test `test_only_full_stateless_native_input_is_eligible` và `test_refuses_malformed_history` kiểm tra `invalid_history` tại `tests/atoms/test_L3_responses_replay.py:151,162`. Giữ nguyên hành vi mặc định của chúng khi `drop_ciphertext=False`.
- **Tiếp theo** là RED theo §7 (5 ca + đối chứng). Giữ các ca ZCode `off` và `other_clients` khi chưa đặt biến cold-resume (`tests/atoms/test_L3_replay_route.py:411-432`). Số dòng tại HEAD: `replay_route/atom.py` 248, `continuity_route/atom.py` 249 — bản giao việc ngày 2026-12-15 ghi continuity 256 dòng là của cây làm việc `0.8.20` chưa commit, không còn đúng với HEAD.

---

## 11. Prompt mở phiên mới (copy-paste)

```
Đọc docs/backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md (bản refresh 2026-12-16
theo HEAD 0.8.31) và docs/investigations/cases/INV-20261215-004-dsh-summary-only-replay.md
cùng mục "Phối hợp với kế hoạch replay fallback" trong
docs/backend/ROUTING-FIX-PLAN-0.8.15.md trước khi làm.

Mục tiêu: bản vá "replay thất bại thì hạ cấp cold-resume" cho patch tiếp theo sau
HEAD hiện tại, mặc định TẮT (NH_RESPONSES_REPLAY_FALLBACK_CLIENTS rỗng). Làm đúng
checklist §10 của plan, RED (5 test §7 + đối chứng) → GREEN. Không đổi mặc định của
bất kỳ test/hiện trường nào đang chạy; không đổi REST/UI; tuân thủ trần B1 250 dòng
ở replay_route/atom.py (đã duyệt phương án tách replay_store trong §5.4 nếu tràn);
không commit.

Bắt đầu bằng: đọc lại app/config.py:110-130,
app/atoms/L3_protocol_bridge/replay_route/atom.py:82-248,
app/atoms/L3_protocol_bridge/responses_replay/atom.py:89-176,
app/atoms/L2_domain/session_continuity/atom.py:192-199,
app/atoms/L3_protocol_bridge/continuity_route/atom.py:219-231,
tests/atoms/test_L3_replay_route.py:37-90 và báo chênh lệch so với plan.
```

---

## 12. Chưa làm / Chưa verify tại thời điểm refresh bước 1

- **Chưa** sửa code gì cho bản vá này (cả phiên lập gốc và refresh đều chỉ đọc DB `mode=ro`, đọc source, viết docs). Các bản `0.8.22`–`0.8.31` sau đó chạm `replay_route`/`continuity_route` ở BUG-01..04 nhưng không triển khai nhánh fallback.
- **Chưa** kiểm chứng live: toàn bộ số liệu là SQLite đã log; chưa replay lại request thật, chưa có client receipt.
- **Đã kiểm chứng ngoại tuyến** `get_settings()` trên HEAD `0.8.31` trong tiến trình Python riêng (2026-12-16): không đặt biến → replay `('cli-dsh',)`, cold `('cli-zcode',)`; replay `cli-dsh,cli-zcode` + cold `cli-zcode` → cold `()`; replay `off` → cả hai `()`. Chưa có trường fallback. Chưa kiểm chứng trên tiến trình phục vụ đang chạy.
- **Chưa** đo tác động chất lượng khi bỏ `reasoning` ở session dài (chỉ là thiết kế, cần rollout canary theo `§13 SESSION-CONTINUITY`).
- **Chưa** quyết định có thêm `issuer_lock` (mục B) vào cùng bản vá hay để patch sau.

---

## 13. Env vận hành — copy-paste và kiểm chứng

### 13.1 Trước bản vá: không env nào cứu được 400 `invalid_history`

| Biến | Hành vi hôm nay | Kết quả |
|---|---|---|
| `NH_RESPONSES_REPLAY_CLIENTS=cli-dsh,cli-zcode` | replay bật cho zcode | `cold_resume` bị ép `()` (`config.py:121-122`) → zcode mất đường bỏ ciphertext, 502/400 nhiều hơn |
| `NH_RESPONSES_REPLAY_CLIENTS=off` | tắt replay **và** xoá luôn cold_resume | dsh rơi vào `issuer_mismatch` → vẫn 400 |
| không set gì | như mặc định (replay `cli-dsh`, cold `cli-zcode`) | dsh vẫn `invalid_history` khi history thiếu ciphertext |

Biện pháp duy nhất trước bản vá: **mở session DSH mới** (history sạch, không còn `reasoning` thiếu ciphertext của lượt cũ).

### 13.2 Sau bản vá: set 3 biến (không phải 1)

```powershell
setx NH_RESPONSES_REPLAY_CLIENTS "cli-dsh,cli-zcode"
setx NH_RESPONSES_COLD_RESUME_CLIENTS "cli-zcode,cli-dsh"
setx NH_RESPONSES_REPLAY_FALLBACK_CLIENTS "cli-dsh,cli-zcode"
```

- `REPLAY` + `COLD_RESUME`: biến thứ hai là **mới** trong bản vá (tách khỏi biến replay, hết bị ép `()`); khi vắng mặt vẫn giữ tiền lệ §5.1 để tương thích ngược.
- `REPLAY_FALLBACK_CLIENTS`: cờ bật "replay dựng payload không được → hạ cấp cold-resume thay vì 400". Mặc định rỗng, phải bật tay.

`setx` ghi vào `HKCU\Environment` (User-level): **chỉ process tạo sau mới thấy** → phải mở cửa sổ PowerShell mới và restart router (`nhctl serve` / tray).

### 13.3 Kiểm chứng runtime (bắt buộc sau khi restart)

```powershell
python.exe -c "from app.config import get_settings as g; s=g(); print('replay:', s.responses_replay_clients); print('cold:', s.responses_cold_resume_clients); print('fallback:', getattr(s,'responses_replay_fallback_clients','CHUA CO FIELD'))"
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
cd .
python.exe -m pytest -q tests/atoms/test_L3_replay_route.py tests/atoms/test_L3_responses_replay.py tests/atoms/test_arch_guard.py
python.exe -m pytest -q tests/test_design_spec.py
```

Sau khi tái hiện lượt lỗi bằng client dsh: log phải có đúng một `NH_REPLAY_DEGRADED` (WARNING) cho lượt gửi hạ cấp thật, thay vì chỉ `NH_REQUEST_DEADLINE_PRESSURE` + `replay_blocked_reason=invalid_history` rồi kết thúc 400.
