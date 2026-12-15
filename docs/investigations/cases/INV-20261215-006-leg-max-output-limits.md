# INV-20261215-006 — Khai báo `allow_output_up_to` của leg lệch trần thật; Hermes 32768 bị chặn

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261215-006` |
| **Ngày xảy ra / điều tra** | `2026-12-15 15:50:24 +07:00` (`08:50:24Z`) |
| **Bối cảnh** | Machine `NHN-LENOVO`, service `0.8.19`, `routing_version = 133`, `catalog_revision = 2218 → 2227` |
| **Phạm vi** | 20 leg non-free / 6 provider; 36 leg free bị loại trừ theo yêu cầu người dùng |
| **Backup** | `%LOCALAPPDATA%\NH-Router\backups\20261215-141804-leg-limits\nh_router.db` (gốc, r128/2211) · `…\20261215-145220-prepatch-leg-limits\nh_router.db` (trước khi sửa `CLI-1`) · `…\20261215-155024-prepatch-deepseek-output\nh_router.db` (trước khi sửa nhóm DeepSeek) |
| **Tài liệu chuẩn** | [`docs/backend/PROVIDER-LIMITS.md`](../../backend/PROVIDER-LIMITS.md) |
| **Phán quyết** | `CLIENT_INBOUND_ISSUE` (client hỏi vượt trần) + **config drift** khai khống/khai thiếu; không phải lỗi mã nguồn |

## 1. Tóm tắt kết luận

- Cổng so sánh `requested_max_output` với **`allow_output_up_to`** ([`capability_and_gate/atom.py:90-164`](../../../app/atoms/L2_domain/capability_and_gate/atom.py#L90-L164)); `max_output` chỉ là trần khai báo mà validator buộc `allow <= max`.
- 20 leg non-free chia 4 nhóm: `CLI-1` (Cline), `td-1..3` (DeepSeek relay), `FAN-1..6` (apikey.fan), `XING-1/2/7/8/9` + `KEYRUO-1/2/3` (relay astra), `ANT-1/2` (antitools `paused`).
- **Sửa được 10 leg có trần thật xác minh**: `CLI-1` (output 512000 → 393216, context 512000 → 1048576) và 9 leg DeepSeek (`td-1..3`, `FAN-1..6`) output 512000 → 393216, context giữ 1000000.
- **Giữ nguyên 10 leg vì "chưa rõ"**: 8 leg `gpt-6.3-astra` (docs OpenAI 128000 output **xung đột** với relay đã nhận 218000/215000 rồi trả 200) và `ANT-1/2` (alias antitools không có catalog, provider `paused`, endpoint local không chạy).
- Không leg nào có trần thật < 32768 (thấp nhất 65536) ⇒ **không leg nào cần loại khỏi template Hermes**.
- Sau khi sửa: mô phỏng 32768 cho 20 leg → 16 `OK`, 3 provider `paused`, 1 thiếu key, **0** `Max output`; request thật 32768 → HTTP 200 qua `td-3`, cả 3 attempt có `gate_reason` rỗng.

## 2. Lệnh tái hiện và truy vấn kiểm chứng

```powershell
# A) Ảnh chụp khai báo hiện tại (control plane)
Invoke-RestMethod http://127.0.0.1:8000/api/routing/state | ConvertTo-Json -Depth 6

# B) Đỉnh output thực đo theo leg (read-only; lower bound)
cd d:\Code\nh-router
C:\Python314\python.exe -B -X utf8 -c "import sqlite3; from pathlib import Path; c=sqlite3.connect(Path('data/nh_router.db').as_uri()+'?mode=ro&immutable=1',uri=True); c.row_factory=sqlite3.Row; [print(dict(r)) for r in c.execute(\"select leg_id,model_id,max(output_tokens) peak_out,max(input_tokens) peak_in,count(*) n from request_logs where status_code=200 and leg_id in ('CLI-1','XING-7','XING-8','XING-9','KEYRUO-2','td-1','td-2','td-3','FAN-1','FAN-3','FAN-4','FAN-5') group by leg_id,model_id order by peak_out desc\")]"

# C) Bằng chứng xung đột của relay astra: request lớn vẫn 200
C:\Python314\python.exe -B -X utf8 -c "import sqlite3; from pathlib import Path; c=sqlite3.connect(Path('data/nh_router.db').as_uri()+'?mode=ro&immutable=1',uri=True); c.row_factory=sqlite3.Row; [print(dict(r)) for r in c.execute(\"select leg_id,requested_max_output,status_code,count(*) n from request_logs where model_id='gpt-6.3-astra' and status_code=200 and requested_max_output>=215000 group by leg_id,requested_max_output,status_code\")]"
```

Khối (D) — kiểm cổng 32768 cho toàn bộ leg non-free, đúng luồng thật:

```python
import os
os.environ.setdefault('NH_ROUTER_SECRET_KEY', open('data/.secret_key').read().strip())
from app.atoms.L1_persistence.sqlite_tx import read_connection
from app.atoms.L1_persistence.snapshot_ram_cache import rebuild_snapshot_from_db
from app.atoms.L2_domain.capability_and_gate import evaluate_leg_gate
from app.atoms.L2_domain.request_classifier import classify_request
from app.atoms.L2_domain.chain_expander import expand_template_chain

with read_connection('data/nh_router.db') as db:
    snap = rebuild_snapshot_from_db(db)
chain = lambda tid: [s.leg_id for s in expand_template_chain(tid, snap.templates_by_id).steps]
excluded = {lid for t in snap.templates if 'free' in (t.name + ' ' + t.id).lower() for lid in chain(t.id)}
excluded |= {l.id for l in snap.legs_by_id.values()
             if 'free' in (l.provider_id + ' ' + l.model_id + ' ' + snap.providers_by_id[l.provider_id].name).lower()}
prof = classify_request('/v1/responses', {'model': 'gpt-6.3-astra', 'max_output_tokens': 32768,
                                           'input': 'Reply with the single word OK.', 'stream': False})
reasons = {}
for leg in (l for l in snap.legs_by_id.values() if l.id not in excluded):
    g = evaluate_leg_gate(leg, snap.providers_by_id[leg.provider_id], prof)
    reasons.setdefault(g.reason or 'OK', []).append(leg.id)
print(reasons)  # không được có khoá bắt đầu bằng 'Max output'
```

## 3. Số liệu thực đo và chuỗi lân cận

| Leg | Provider / model | Trần khai cũ (`max_output`/`allow_output`) | Trần đã xác minh | Đỉnh output thực đo |
|---|---|---|---|---|
| `CLI-1` | cline / `cline-pass/deepseek-v4.1-flash-1017` | 512000 / 512000 (ctx 512000) | 393216 (ctx 1048576) | 15115 |
| `td-1` | trungdungth / `deepseek-v4.1-flash` | 512000 / 512000 (ctx 1000000) | 393216 | 7436 |
| `td-2` | như trên | 512000 / 512000 | 393216 | 36630 |
| `td-3` | như trên | 512000 / 512000 | 393216 | — |
| `FAN-1` | apikey.fan / `deepseek-flash-economy` | 512000 / 512000 (ctx 1000000) | 393216 | 11056 |
| `FAN-2` | như trên | 512000 / 512000 | 393216 | — |
| `FAN-3` | như trên | 512000 / 512000 | 393216 | 17549 |
| `FAN-4` | như trên | 512000 / 512000 | 393216 | 2346 |
| `FAN-5` | như trên | 512000 / 512000 | 393216 | 7429 |
| `FAN-6` | như trên | 512000 / 512000 | 393216 | — |
| `XING-1` | xingchi / `gpt-6.3-astra` | 512000 / 512000 (ctx 1000000) | **chưa rõ** (vendor 128000) | 3935 |
| `XING-2` | như trên | 512000 / 512000 | chưa rõ | — (không key) |
| `XING-7` | như trên | 1000000 / 1000000 | chưa rõ | 1414 |
| `XING-8` | như trên | 512000 / 512000 | chưa rõ | 10035 |
| `XING-9` | như trên | 512000 / 512000 | chưa rõ | 3708 |
| `KEYRUO-1` | keyruo / `gpt-6.3-astra` | 512000 / 512000 (ctx 512000) | chưa rõ | — |
| `KEYRUO-2` | như trên | 512000 / 512000 | chưa rõ | 2500 |
| `KEYRUO-3` | như trên | 1000000 / 1000000 | chưa rõ | — |
| `ANT-1` | antitools / `gemini-4-argon-medium` | 65536 / 65536 (ctx 218000) | chưa rõ (`models.dev` 32768) | — |
| `ANT-2` | antitools / `gemini-3.8-flash-low` | 65536 / 65536 (ctx 218000) | chưa rõ (`models.dev` 65536) | — |

**Cổng 32768 sau khi sửa** (20 leg, `classify_request('/v1/responses', max_output_tokens=32768)`):

| `gate_reason` | Leg |
|---|---|
| `OK` (16) | `FAN-1..6`, `KEYRUO-1/2/3`, `XING-1`, `XING-7`, `XING-8`, `XING-9`, `td-1/2/3` |
| `Leg/Provider đang tạm dừng` (3) | `ANT-1`, `ANT-2`, `CLI-1` |
| `Không có key/OAuth khả dụng` (1) | `XING-2` |
| `Max output … > …` (**0**) | — |

**Request test thật** (`max_output_tokens = 32768`, build `0.8.19`, DB cô lập + template chỉ chứa leg non-free):

| Lần | Kết quả | Đường đi | Request | `gate_reason` từng attempt |
|---|---|---|---|---|
| #1 (trước khi sửa nhóm DeepSeek) | `200` trong `29,26 s` | `XING-7 (403) → KEYRUO-3 (403) → td-3 (200)` | `req-7e439ed49f3f48d193e6e6b0fdb0f0ae` | rỗng / rỗng / rỗng |
| #2 (sau khi sửa) | `200` trong `59,0 s` | `XING-7 (403) → KEYRUO-3 (403) → td-3 (200)` | `req-5272bdef99704021a7c0b06dd871b025` | rỗng / rỗng / rỗng |

Backup #3 → hiện tại: chỉ 9 leg `FAN`/`td` đổi ở `max_output` + `allow_output_up_to` (kèm `entity_revision`, `updated_at`); `templates`, `template_items`, `template_legs`, `client_assignments`, `routing_drafts`, `providers.status`, `legs.enabled`, `clients` không đổi; 36 leg free không bị chạm.

## 4. Cơ chế ghi nhận

- `GET /api/routing/state` — control plane: `version`, `catalog_revision`, `legs[].max_output/allow_output_up_to/max_context/allow_context_up_to`, `templates`, `clients`, `client_assignments`.
- `request_logs` — `leg_id`, `model_id`, `requested_max_output`, `output_tokens`, `input_tokens`, `status_code`, `path_full`; dùng để lấy **lower bound** đỉnh output và bằng chứng relay chấp nhận giá trị lớn.
- `request_attempts` — `gate_reason`, `attempt_kind`, `script_action` (`next_leg`/`retry`), để chứng minh cổng không chặn.
- `NH_CTRL_MUTATION` / `NH_GATE_BLOCKED_LEG` trong `diagnostic_events` — vết sửa khai báo và vết chặn cổng (ví dụ `BEA-1` `Max output 512000 > 393216` ở [INV-20261215-003](INV-20261215-003-bea-output.md)).

## 5. Nhận định SAI → Sự thật ĐÚNG

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| "Khai `max_output` cao là vô hại vì cổng chỉ đọc `allow_output_up_to`." | Validator buộc `allow <= max`; khai `max` khống để đẩy `allow` khống là nguồn gốc của "cổng qua nhưng upstream lỗi khi output dài". |
| "Relay astra nhận 218000 và trả 200 ⇒ trần thật ≥ 218000." | HTTP 200 chỉ chứng minh tham số được chấp nhận, không chứng minh đã sinh được >128000 token output; chưa có ca output dài tương ứng ⇒ **chưa rõ**. |
| "Đỉnh 36.630 token của `td-2` chứng minh trần 512000 là hợp lý." | Đó là lower bound output thực, không phải trần provider; trần thật lấy từ catalog/docs (393216). |
| "Leg free cũng phải sửa cho đồng bộ." | Leg free (`prov-*-free`, model `*-free`, template free) khai theo catalog free riêng — **không** sửa, **không** test. |
| "Sửa leg phải restart service." | `PATCH /api/legs/{id}` publish snapshot nóng (SSE `snapshot_reloaded`); `/health` vẫn `0.8.19`, `routing_version` giữ 133, chỉ `catalog_revision` tăng. |
| "Dây Hermes thật đủ để kiểm cổng ở 32768." | Mọi dây thật đều rơi vào `tpl-free-good`/`tpl-free-text`; để cô lập cổng phải dựng DB sao lưu + template chỉ chứa leg non-free rồi gọi `TestClient`. |

## 6. Phán quyết và hành động

**Phán quyết:** `CLIENT_INBOUND_ISSUE` cho triệu chứng chặn (`Max output <req> > <allow>`) + **config drift** (khai khống/khai thiếu) là nguyên nhân gốc. Không có lỗi mã nguồn: gate, classifier, validator và draft flow đều đúng hợp đồng.

**Khuyến nghị làm ngay (đã làm):**
1. `CLI-1`: `max_output`/`allow_output_up_to` `512000 → 393216`, `max_context`/`allow_context_up_to` `512000 → 1048576` — căn cứ catalog ClinePass commit `df56020`.
2. `td-1..3`, `FAN-1..6`: `max_output`/`allow_output_up_to` `512000 → 393216` — căn cứ docs DeepSeek (`max_tokens ≤ 384K`) + catalog apikey.fan ("384K max output") + `models.dev`.
3. Ghi chuẩn khai báo vào [`docs/backend/PROVIDER-LIMITS.md`](../../backend/PROVIDER-LIMITS.md) + quy trình §7 của [`skills/routing-studio-agent/SKILL.md`](../../../skills/routing-studio-agent/SKILL.md) + dòng chỉ mục trong `AGENTS.md` §1 và `INDEX.md`.

**Tùy chọn tối ưu (chưa làm, cần người dùng quyết):**
1. Đo một request `max_output_tokens = 218000` có nội dung dài trên `XING-9`/`XING-8` để chốt trần relay astra; nếu thực sự bị clamp xuống 128000 thì hạ 8 leg astra về 128000 và ghi rõ hệ quả.
2. Hạ `ANT-1` về `32768` sau khi xác minh alias `gemini-4-argon-medium` khi provider `antitools` bật lại.
3. Rà `allow_context_up_to` của `XING`/`KEYRUO` (1000000 vs max input 922000) và `ANT` (218000 vs 1048576) khi có căn cứ.

**Giữ nguyên theo thiết kế:** 36 leg free; trạng thái `paused` của `prov-cline`/`prov-antitools`; thứ tự dây và gán client.

**Tác động Prompt Cache:** đổi `allow_output_up_to`/`max_output` không đổi payload, không đổi `(leg_id, cred_id)` hay thứ tự dây ⇒ không phá tiền tố cache.

## 7. Điều kiện dừng

- Đã đạt: 10 leg có căn cứ tài liệu được sửa đúng trần thật; 20 leg non-free có kết luận rõ (số mới hoặc "chưa rõ" + lý do xung đột); mô phỏng 32768 không còn `Max output`; request thật 32768 trả 200 với `gate_reason` rỗng; DB/state/backup đối chiếu khớp; không leg nào < 32768.
- Dừng điều tra sâu hơn khi: (a) chưa có request output dài trên relay astra để phân định 128000 vs ≥218000; (b) `prov-antitools` còn `paused` và endpoint local không chạy nên không xác minh alias được.

## 8. Chưa làm / Chưa verify

- Chưa chốt trần thật của `gpt-6.3-astra` trên `prov-xingchi-api` và `prov-keyruo-com` (xung đột vendor 128000 vs relay chấp nhận 218000/215000). Chưa hạ 8 leg này.
- Chưa xác minh `gemini-4-argon-medium` có cùng trần `32768` như `gemini-4-argon`; chưa bật lại `prov-antitools` để đo.
- Chưa sửa `allow_context_up_to` của `XING`/`KEYRUO` (1000000 > 922000 max input vendor) và `ANT-1/2` (218000 < 1048576) — thiếu căn cứ relay.
- Chưa có ca `200` thực tế cho `td-3`, `FAN-2`, `FAN-6`, `KEYRUO-1`, `KEYRUO-3`, `ANT-1`, `ANT-2`; các đỉnh output ở §3 chỉ là lower bound của các leg đã có ca.
- Không kiểm chứng được việc upstream thật sự **sinh** output > 393216 trên `td`/`FAN` (không gửi request đốt quota lớn); chỉ khẳng định trần theo catalog/docs.
- Không sửa mã nguồn, không đổi thứ tự dây, không bật/tắt leg/provider nào.

## 9. Kiểm chứng chéo

- [`docs/backend/PROVIDER-LIMITS.md`](../../backend/PROVIDER-LIMITS.md) §2–§3 khớp `GET /api/routing/state` (`routing_version 133`, `catalog_revision 2227`) và DB live.
- Ba bản backup: `integrity_check = ok`, `foreign_key_check` rỗng; backup #3 `sha256 0cc338ea1232552db8445e967abe23c9e8a9f0cd33a3cbd5a74ba89fe460cce2`, dung lượng 282.279.936 B, meta `(133, 2218)`.
- Đối chiếu chéo với [INV-20261215-003](INV-20261215-003-bea-output.md) (`BEA-1` `Max output 512000 > 393216` → `td-2` chỉ sinh 473/816/242 token): cùng bản chất **client hỏi vượt trần leg**.
- Tiền lệ liên quan: [INV-20261129-001](INV-20261129-001-dns-outage-misclassified-as-ssrf-blocked.md) (`CLI-1` bị chặn `Max output 215000 > 128000`) và [INV-20261203-001](INV-20261203-001-xing2-midstream-failed-sequence-regression.md) (`FAN-3.allow_output_up_to = 65536` thời điểm đó) — cho thấy trần leg đã bị chỉnh tay nhiều lần mà không có tài liệu chuẩn, đúng lý do ra đời `PROVIDER-LIMITS.md`.
