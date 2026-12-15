# Giới hạn đầu ra & context của Provider/Leg — chuẩn khai báo `nh-router`

> **Vai trò:** nguồn tham chiếu duy nhất để **không phải dò lại** giới hạn thật của provider/model khi thêm, sửa hoặc audit leg. Mọi kết luận dưới đây đều kèm nguồn và ngày đo.
> **Cập nhật:** `2026-12-15` · **Chứng cứ đo thực:** [INV-20261215-006](../investigations/cases/INV-20261215-006-leg-max-output-limits.md) · **Chỉ mục điều tra:** [INDEX](../investigations/INDEX.md)
> **Quy trình cho agent:** [`skills/routing-studio-agent/SKILL.md`](../../skills/routing-studio-agent/SKILL.md) §7 · **Đọc kèm:** [`PROVIDERS-LEG-KEY-UX-CHANGE.md`](../PROVIDERS-LEG-KEY-UX-CHANGE.md), [`USER-GUIDE.md`](../guides/USER-GUIDE.md)

## 1. Luật cổng chặn và bất biến khai báo

### 1.1. Cổng so sánh gì

[`capability_and_gate/atom.py`](../../app/atoms/L2_domain/capability_and_gate/atom.py#L90-L164) chạy AND theo thứ tự: provider tạm dừng → key/OAuth khả dụng → capability (`TEXT`/`TOOL`/`VISION`/`IMAGE`/`VIDEO`) → `estimated_context_tokens > allow_context_up_to` → `requested_max_output > allow_output_up_to`. Trượt cổng thì leg bị **bỏ qua êm**, không phạt key, không tính lỗi.

- Ngưỡng output đọc từ **`allow_output_up_to`** (không phải `max_output`): `allow_out = 8192 if allow_out_raw is None else int(allow_out_raw)`, lý do khi chặn: `Max output {req_out} > {allow_out}`.
- **Context và output không cộng dồn** — hai cổng độc lập.
- `requested_max_output` do [`request_classifier/atom.py`](../../app/atoms/L2_domain/request_classifier/atom.py#L124-L136) đọc từ `max_output_tokens`, `max_completion_tokens`, `max_tokens`, `generationConfig.maxOutputTokens`; `None` = client không khai ⇒ không bị chặn output.

### 1.2. Bốn trường và cách khai

| Trường | Ý nghĩa | Quy tắc |
|---|---|---|
| `max_output` | Trần output **khai báo** của leg (capability) | = trần thật của provider/model. Validator buộc `allow_output_up_to <= max_output` ([`draft_validator/atom.py`](../../app/atoms/L2_domain/draft_validator/atom.py#L209-L214)) |
| `allow_output_up_to` | Ngưỡng **cổng** cho output | = trần thật. **Cấm** khai khống (cổng qua nhưng upstream lỗi khi output dài) và **cấm** khai thấp hơn trần thật (chặn oan leg dùng được) |
| `max_context` | Trần context khai báo | = context window thật |
| `allow_context_up_to` | Ngưỡng cổng cho context | = trần thật, cùng nguyên tắc. Nếu chưa chắc → **giữ nguyên + ghi "chưa rõ"**, không tự bịa số |

### 1.3. Leg free nằm ngoài phạm vi audit

Leg free = provider hoặc model có chữ `free` (`prov-*-free`, `*-free`) hoặc leg nằm trong template free (`tpl-free-good`, `tpl-free-text`, `tpl-free-vision`). Hiện có **33 provider free / 36 leg free**. Nhóm này khai theo catalog free của nhà cung cấp, **không** sửa khi audit leg non-free; nếu trạng thái free không rõ thì **liệt kê riêng và hỏi người dùng**, không tự sửa.

### 1.4. Trần client và bài kiểm bắt buộc

- Client Hermes (cả 5 id `cli-hermes`, `cli-hermes-isb`, `-1`, `-2`, `-3`) chốt `max_tokens = 32768` cho cả `TEXT_TOOL` và `VISION`, gán `tpl-hermes`. 99,981% request của fleet có output < 16384 token.
- **Bất biến:** mọi leg trong chuỗi Hermes phải có `allow_output_up_to >= 32768`; leg có trần thật < 32768 thì giữ số thật và **phải loại khỏi template client**, không nâng khống.
- Bài kiểm sau mỗi lần sửa: mô phỏng `max_output_tokens = 32768` cho toàn bộ leg non-free và xác nhận **không có** `gate_reason` chứa `Max output`, rồi gửi một request thật qua dây chỉ chứa leg non-free (xem §5 bước 7).

## 2. Bảng provider non-free (đang phục vụ template thật)

| Provider id | Tên / base_url | Protocol | Trạng thái | Model dùng bởi leg | Giới hạn thật **đã xác minh** | Nguồn | Mức tin cậy |
|---|---|---|---|---|---|---|---|
| `prov-cline` | Cline · `https://api.cline.bot/api/v1` | `openai` | `paused` | `cline-pass/deepseek-v4.1-flash-1017` | output **393216**, context **1048576** (max input 1048576) | Catalog ClinePass `catalog.generated.ts` (cline/cline commit `df56020eed56a6f375e39f04746968d41d0b4df6`, entry `cline-pass/deepseek-v4.1-flash-1017`), khoá `maxTokens`/`contextWindow`/`maxInputTokens` | Đã xác minh |
| `prov-example-relay` | api.example-relay.invalid · `https://api.example-relay.invalid` | `openai_responses` | `active` | `deepseek-v4.1-flash` | output **393216**, context **1000000** | `api-docs.deepseek.com/api/create-chat-completion` ("between 1 and 384K (393216)"); `models.dev` deepseek-flash `output 393216`; đỉnh thực đo 36.630 token | Đã xác minh |
| `prov-example-relay` | Apikey.fan · `https://api.example-relay.invalid` | `openai_responses` | `active` | `deepseek-flash-economy` | output **393216**, context **1000000** | Trang catalog của chính example-relay.invalid: "deepseek-flash — 1M context and 384K max output"; `models.dev` | Đã xác minh |
| `prov-example-relay` | Xingchi Api · `https://api.example-relay.invalid` | `openai_responses` | `active` | `gpt-6.3-astra` | **chưa rõ** (khai hiện tại 512000 hoặc 1000000). Vendor OpenAI ghi 128000 output / 1050000 ctx / 922000 input | `developers.openai.com/api/docs/models/gpt-6.3-astra` **xung đột** với relay: đã nhận `requested_max_output` 218000 (XING-9) và 215000 (XING-8, 402 request) rồi trả 200 | Xung đột — giữ nguyên |
| `prov-example-relay` | example-relay.invalid · `https://api.example-relay.invalid` | `openai_responses` | `active` | `gpt-6.3-astra` | **chưa rõ** (như trên; KEYRUO-2 từng nhận 218000 → 200) | như XING | Xung đột — giữ nguyên |
| `prov-antitools` | antitools · `http://127.0.0.1:8045` | `gemini_v1beta` | `paused` | `gemini-4-argon-medium`, `gemini-3.8-flash-low` | **chưa rõ**. `models.dev`: `gemini-4-argon` output **32768**, `gemini-3.8-flash` output **65536** | `models.dev/api.json`; không có catalog riêng của antitools, endpoint local đang không chạy (connection refused) | Không xác minh được |

> 33 provider còn lại đều thuộc nhóm free (`prov-*-free`) và nằm ngoài phạm vi tài liệu này (§1.3).

## 3. Bảng leg non-free hiện hành (20 leg)

Ảnh chụp `routing_state_meta = (133, 2227)` ngày `2026-12-15`. Cột "Đỉnh output thực đo" là **lower bound** từ `request_logs` (`status_code = 200`), không phải cam kết của provider.

| Leg | Provider / model | `max_output` | `allow_output_up_to` | `max_context` | `allow_context_up_to` | Đỉnh output thực đo | Trạng thái cổng 32768 |
|---|---|---|---|---|---|---|---|
| `CLI-1` | `prov-cline` / `cline-pass/deepseek-v4.1-flash-1017` | 393216 | 393216 | 1048576 | 1048576 | 15115 | Provider `paused` (không đổi) |
| `td-1` | `prov-example-relay` / `deepseek-v4.1-flash` | 393216 | 393216 | 1000000 | 1000000 | 7436 | OK |
| `td-2` | như trên | 393216 | 393216 | 1000000 | 1000000 | 36630 | OK |
| `td-3` | như trên | 393216 | 393216 | 1000000 | 1000000 | (chưa có ca 200) | OK |
| `FAN-1` | `prov-example-relay` / `deepseek-flash-economy` | 393216 | 393216 | 1000000 | 1000000 | 11056 | OK |
| `FAN-2` | như trên | 393216 | 393216 | 1000000 | 1000000 | (chưa có) | OK |
| `FAN-3` | như trên | 393216 | 393216 | 1000000 | 1000000 | 17549 | OK |
| `FAN-4` | như trên | 393216 | 393216 | 1000000 | 1000000 | 2346 | OK |
| `FAN-5` | như trên | 393216 | 393216 | 1000000 | 1000000 | 7429 | OK |
| `FAN-6` | như trên | 393216 | 393216 | 1000000 | 1000000 | (chưa có) | OK |
| `XING-1` | `prov-example-relay` / `gpt-6.3-astra` | 512000 | 512000 | 1000000 | 1000000 | 3935 | OK |
| `XING-2` | như trên | 512000 | 512000 | 1000000 | 1000000 | (không có key) | Chặn: thiếu key/OAuth |
| `XING-7` | như trên | 1000000 | 1000000 | 1000000 | 1000000 | 1414 | OK |
| `XING-8` | như trên | 512000 | 512000 | 1000000 | 1000000 | 10035 | OK |
| `XING-9` | như trên | 512000 | 512000 | 1000000 | 1000000 | 3708 | OK |
| `KEYRUO-1` | `prov-example-relay` / `gpt-6.3-astra` | 512000 | 512000 | 512000 | 512000 | — | OK |
| `KEYRUO-2` | như trên | 512000 | 512000 | 512000 | 512000 | 2500 | OK |
| `KEYRUO-3` | như trên | 1000000 | 1000000 | 1000000 | 1000000 | — | OK |
| `ANT-1` | `prov-antitools` / `gemini-4-argon-medium` | 65536 | 65536 | 218000 | 218000 | — | Chặn: provider `paused` |
| `ANT-2` | `prov-antitools` / `gemini-3.8-flash-low` | 65536 | 65536 | 218000 | 218000 | — | Chặn: provider `paused` |

Chuỗi Hermes phần non-free: `XING-7 → KEYRUO-3 → td-3 → FAN-3` (các chặng còn lại đi qua `tpl-free-good` trong `tpl-helper`). Cả 4 leg đều qua cổng ở 32768.

## 4. Nguồn tra cứu giới hạn theo provider (tra trước, đoán sau)

| Provider | Tra ở đâu | Ghi chú |
|---|---|---|
| `prov-cline` | `https://github.com/cline/cline` → `sdk/packages/llms/src/catalog/catalog.generated.ts` (raw: `raw.githubusercontent.com/cline/cline/<commit>/sdk/packages/llms/src/catalog/catalog.generated.ts`) | Tìm entry theo `model_id`; các khoá `contextWindow`, `maxInputTokens`, `maxTokens` |
| `prov-example-relay` | `https://example-relay.invalid/en/model` (trang danh mục; trang chi tiết từng model có thể 404) | Trang danh mục công bố "1M context and 384K max output" |
| `prov-example-relay` | `https://api-docs.deepseek.com/api/create-chat-completion` (vendor) + `https://models.dev/api.json` | Relay không công bố giới hạn riêng ⇒ dùng trần của model gốc |
| `prov-example-relay`, `prov-example-relay` | `https://developers.openai.com/api/docs/models/gpt-6.3-astra` (vendor) + log thực tế | **Bắt buộc** đối chiếu chéo log: nếu relay đã nhận giá trị > trần vendor mà vẫn 200 ⇒ kết luận "chưa rõ" |
| `prov-antitools` | `https://models.dev/api.json` mục `google` | Không có catalog riêng; alias có hậu tố effort (`-medium`, `-low`) nên cần xác minh mapping trước khi đổi |
| Bất kỳ provider mới | 1) trang model/catalog của chính provider; 2) `models.dev/api.json` theo provider key; 3) docs vendor của model gốc; 4) log 200 của chính leg | Ghi nguồn + ngày vào bảng §2 ngay khi xác minh |

## 5. Quy trình bắt buộc khi thêm provider/leg mới (hoặc audit lại)

1. **Thu thập**: `provider_id`, `base_url`, `protocol`, `auth_mode`, `model_id` từ `nhctl provider list --json` / `nhctl leg list --json`; ghi lại `routing_version` + `catalog_revision`.
2. **Tìm trần thật** theo §4. Nếu chỉ có số của vendor mà relay chưa kiểm chứng → ghi "chưa rõ", **không** điền số.
3. **Kiểm chứng chéo bằng DB** (§6 lệnh A): đỉnh `output_tokens` / `input_tokens` thực tế của đúng `(provider, model, leg)`, và mọi request có `requested_max_output` lớn hơn trần nghi ngờ mà vẫn `200` (bằng chứng xung đột).
4. **Khai báo**: `max_output = allow_output_up_to = trần thật`; context tương tự. Nhớ `allow <= max`.
5. **Nếu trần thật < 32768**: giữ số thật, ghi rõ leg **không phục vụ được Hermes** và đề xuất loại khỏi `tpl-hermes`; không nâng khống.
6. **Backup trước khi sửa**: sao lưu online DB vào `%LOCALAPPDATA%\NH-Router\backups\<stamp>-<lý do>\nh_router.db`, chạy `pragma integrity_check` + `foreign_key_check`, ghi SHA-256. Sửa qua `nhctl draft leg attr` (rồi `validate`/`simulate`/`commit`) hoặc `PATCH /api/legs/{id}` (§6 lệnh B) — snapshot publish nóng, **không cần restart**.
7. **Kiểm chứng** (§2 của INV-20261215-006): mô phỏng 32768 cho toàn bộ leg non-free, phải không còn `Max output`; sau đó gửi request thật `max_output_tokens = 32768` qua template **chỉ chứa leg non-free** (dựng bản sao DB cô lập + `TestClient`, vì dây thật luôn rơi vào template free) và xác nhận mọi `attempt.gate_reason` rỗng.
8. **Cập nhật tài liệu**: bảng §2/§3 của file này + thêm hồ sơ `INV-YYYYMMDD-NNN` theo [`INVESTIGATION-GUIDE`](../investigations/INVESTIGATION-GUIDE.md) nếu có phát hiện mới; cập nhật [`INDEX`](../investigations/INDEX.md).

## 6. Lệnh tái dùng (copy-paste)

### A. Đo đỉnh output/input thực tế (read-only)

```powershell
cd .
python.exe -B -X utf8 -c "import sqlite3; from pathlib import Path; c=sqlite3.connect(Path('data/nh_router.db').as_uri()+'?mode=ro&immutable=1',uri=True); c.row_factory=sqlite3.Row; [print(dict(r)) for r in c.execute(\"select leg_id,model_id,requested_max_output,output_tokens,status_code,timestamp from request_logs where status_code=200 and leg_id=?\", ('<LEG_ID>',))]"
```

### B. Sửa khai báo leg (atomic, publish nóng)

```powershell
$u='http://127.0.0.1:8000'; $h=@{Origin=$u}
Invoke-RestMethod -Method Patch -Uri "$u/api/legs/<LEG_ID>" -Headers $h -ContentType 'application/json' -Body '{"max_output":393216,"allow_output_up_to":393216}'
```

Gửi **cả hai** khoá để tránh side-effect đổi `allow` ngầm ([`http_catalog_legs/atom.py`](../../app/atoms/L4b_http/http_catalog_legs/atom.py#L82-L86)); kiểm tra lại bằng `GET /api/routing/state`. Sau khi PATCH, service publish snapshot nóng qua SSE `snapshot_reloaded`; `/health` chỉ đổi `catalog_revision`, `routing_version` giữ nguyên.

### C. Kiểm cổng 32768 cho mọi leg non-free

Chạy khối script trong [INV-20261215-006](../investigations/cases/INV-20261215-006-leg-max-output-limits.md) §2 (mục D): `read_connection` → `rebuild_snapshot_from_db` → `classify_request('/v1/responses', {'max_output_tokens': 32768})` → loại leg free bằng `expand_template_chain` → `evaluate_leg_gate` từng leg và đếm `reason`.

## 7. Lịch sử thay đổi khai báo

| Ngày | Leg | Trường | Cũ → Mới | Căn cứ |
|---|---|---|---|---|
| `2026-12-15` | `CLI-1` | `max_output`, `allow_output_up_to` | 512000 → 393216 | Catalog ClinePass `df56020` |
| `2026-12-15` | `CLI-1` | `max_context`, `allow_context_up_to` | 512000 → 1048576 | Catalog ClinePass `df56020` (`contextWindow`/`maxInputTokens`) |
| `2026-12-15` | `FAN-1` … `FAN-6` | `max_output`, `allow_output_up_to` | 512000 → 393216 | example-relay.invalid catalog "384K max output" + docs DeepSeek + `models.dev` |
| `2026-12-15` | `td-1`, `td-2`, `td-3` | `max_output`, `allow_output_up_to` | 512000 → 393216 | docs DeepSeek + `models.dev` |

## 8. Chưa xác minh / cần quyết

- **`gpt-6.3-astra` trên 2 relay XING/KEYRUO**: chưa biết trần thật; nếu siết theo vendor (128000) sẽ chặn oan dải 128k–218k mà relay đang nhận. Cần đo một request `max_output_tokens = 218000` có output dài thật trước khi kết luận.
- **`ANT-1`** khai `65536` trong khi `models.dev` ghi `gemini-4-argon` là `32768`: chưa xác minh alias `-medium`; provider đang `paused` nên chưa sửa. `ANT-1/2` còn khai context `218000` thấp hơn `1048576` của `models.dev` (nguy cơ chặn oan context).
- **XING/KEYRUO context `1000000`** cao hơn `922000` max input của vendor (khai khống 78.000) — chưa sửa vì relay riêng.
- Chưa có ca `200` cho `td-3`, `FAN-2`, `FAN-6`, `KEYRUO-1`, `KEYRUO-3`, `ANT-1`, `ANT-2` (cột "—" ở §3).
