# SKILL.md — Agent CLI `nhctl` & Routing Studio Skill (`v1.2.0`)

> **Phiên bản:** `1.2.0` (Router `v0.9.29`) | **Cập nhật:** `2026-12-23` (thêm CLI backup export/inspect/import)
> **Mục tiêu:** Quy chuẩn thao tác cấu hình định tuyến, catalog, client và nhật ký của `nh-router` bằng **CLI `nhctl ... --json` (ưu tiên số 1)** hoặc HTTP JSON (`/api/agent/tool`), thay cho thao tác click giao diện.  
> **Trạng thái triển khai (`2026-11-27`):** Đã triển khai hoàn tất trong `L2_domain` + `L4a_cli` + `L4b_http` (`v0.5.4`, **`126/126` atoms `APPROVED`**, **`22/22` tool parity** đã kiểm chứng bằng `nhctl schema --json` và `nhctl map --json`).

---

## 1. Mô hình miền — phải thuộc trước khi thao tác

- **Template dây** gồm các bước có thứ tự trong `template_items` với `leg`, `hook` (`override_ua`/`set_headers`/`time_lock`/`cache_hit_guard`) và `template` sub-chain có chống chu trình và hỗ trợ Diamond DAG. Template không gắn cứng với loại request nào.
- **Client:** một ứng dụng gọi router (`Claude Code`, `Cursor`, `Cline`, `Codex`, `Gemini CLI`...). Mỗi client có tối đa `4` ô — một ô cho mỗi loại request; mỗi ô **gán (assign) đúng 1 template**. Ô `TEXT_TOOL` là **bắt buộc**; ba ô còn lại (`VISION`, `IMAGE`, `VIDEO`) để trống được — request thuộc loại chưa nối trả lỗi ngay.
- **Loại request:** phân loại NGAY Ở ĐẦU VÀO theo endpoint + payload — `TEXT_TOOL` (chat không ảnh; tool là phụ kiện của chat), `VISION` (chat có ảnh; kể cả ảnh+tool), `IMAGE`, `VIDEO`.
- **Leg (node):** một cặp `Provider + Model`, kèm credentials của nó. Một leg là thực thể độc lập: có thể nằm trong dây của nhiều template, sửa một chỗ ăn mọi nơi.
- **Thuộc tính của leg:**
  - Capability Routing Gate (`legs.capabilities_json`): `TEXT`, `TOOL`, `VISION`, `IMAGE`, `VIDEO` (`allow`/`block`), `max_context` / `allow_context_up_to`, `max_output` / `allow_output_up_to`, khung giờ giá `time_windows` (`allow`/`block` + hệ số).
  - **Giới hạn output/context là hợp đồng, không phải số trang trí:** cổng đọc `allow_output_up_to` (mặc định `8.192` khi bỏ trống) và `allow_context_up_to`, hai cổng **không cộng dồn**; validator buộc `allow <= max`. Khai khống thì cổng qua nhưng upstream lỗi khi output dài; khai thiếu thì chặn oan leg dùng được. Trần thật tra theo [PROVIDER-LIMITS](../../docs/backend/PROVIDER-LIMITS.md) §4, quy trình đầy đủ ở §7 bên dưới.
  - **Trần client đang chạy:** Hermes (`cli-hermes*`, `tpl-hermes`) giữ `max_tokens = 32768`. Leg có trần thật `< 32768` phải khai đúng số thật và bị loại khỏi template đó — **không** nâng khống lên 32768.
  - Năng lực dịch giao thức `protocol-bridge` (`protocol_capabilities_json` trên Provider & Leg): `origin_protocol`, `supported_protocols`, `thinking_api_style`, `supported_efforts`, `supports_sampling_params`, `native_tools_policy`, v.v. — **tách biệt hoàn toàn** với Capability Routing Gate.
- **Cổng (AND Gate):** phép `AND` của mọi điều kiện thuộc tính. Trượt cổng → nhảy êm sang leg kế, không tính là lỗi.
- **Kịch bản xử lý lỗi:** riêng từng leg, chạy khi đã gọi vào leg và thất bại (`5xx`, `429`, `4xx`, `timeout`, `stream_error`, `key_exhausted`, `turn_limit`) với chuỗi hành động (`retry(n)`, `next_key`, `next_leg`, `stop`). `turn_limit` mặc định `next_leg` và chỉ cho phép `stop` (`return_400`, HTTP `400`) khi leg có ngưỡng `max_requests_per_turn > 0` hiệu lực. Từ `0.8.38`, HTTP `403 client_not_allowed` theo bảng `4xx` hoặc custom rule trước SSE; `standard` dừng403, không ép failover hoặc tự phạt credential.
- **Ngoại lệ kịch bản lỗi — buffered recovery opt-in:** bật riêng theo provider bằng `extra.buffered_stream_recovery=true` (default false) hoặc policy router. Provider toggle dùng default 8 MiB/120s/1 additional dispatch chỉ khi không có policy môi trường khớp; policy khớp có precedence và budget riêng. Explicit `ExecutionOptions` tuple overrides, tuple rỗng disables. Recovery giữ output đến completion, retry transient cùng `(leg_id, cred_id)` rồi fallback qua gate khi còn budget; auth/quota/policy/invalid-request dừng, RC11 payload-changing recovery tắt, live đã commit không retry mạng/nối response. Tăng thời gian tới output và có thể tăng phí; xem [hợp đồng, giới hạn và rollout](../../docs/backend/STREAM-RECOVERY.md).
- **Bất biến:** thứ tự trong dây = thứ tự duyệt; chi phí không tham gia sắp xếp thứ tự dây. **Cache-Safe là ưu tiên số 1:** luôn bám dính `(leg_id, cred_id)` để bảo toàn Prompt Cache và `encrypted_content`; ưu tiên `retry(1)` cùng key trước khi `next_key`/`next_leg` khi gặp lỗi tiền-byte.

---

Hợp đồng `time_lock` hiện hành tại [TIME-LOCK-HOOK-SPEC](../../docs/backend/TIME-LOCK-HOOK-SPEC.md): Allow/Block đảo kết quả ngoài lịch; chỉ khóa leg kế tiếp sau mở rộng, không phạt key, UA/header tiếp tục cộng dồn. Trước khi sửa lịch, đọc ví dụ, điều kiện validation và giới hạn kiểm chứng trong tài liệu đó.

## 2. Bề mặt điều khiển chuẩn cho Agent (`nhctl` CLI & `/api/agent/tool`)

Backup managed state bằng `nhctl backup export|inspect|import` theo hướng dẫn trong [CLI-GUIDE](../../docs/guides/CLI-GUIDE.md#backup-dữ-liệu-managed-0929). Trước apply, lưu `archive_sha256` và `target_revision` từ dry-run; truyền cả hai vào apply. Dừng daemon để nhả process lock. CLI không bao gồm browser storage; log không export và log đích được giữ nguyên. Không truyền master key qua argv.

> **Ưu tiên Agent-First (`nhctl`):** Khi chạy trên máy chủ có shell, Agent gọi trực tiếp **`nhctl ... --json`** (hoặc `python -m app.cli ... --json`). Mọi lệnh trả về JSON envelope thống nhất:
> `{"ok": true|false, "command": "...", "data": {...}, "error": null|{"code": "...", "message": "..."}, "next_suggested_commands": [...]}`
> kèm **Semantic Exit Codes:** `0` (OK) · `2` (validation/tham số) · `3` (không tìm thấy) · `4` (conflict/revision/đang bật) · `5` (auth) · `6` (mạng/upstream/SSRF) · `7` (lỗi nội bộ).  
> **Dual-Mode Sync:** Khi Daemon (`nhctl serve`) đang chạy, lệnh ghi của `nhctl` tự gửi tín hiệu `POST /api/internal/reload-snapshot` để cập nhật RAM Snapshot và phát SSE **`routing_committed`** / `snapshot_reloaded` tới Web UI ngay lập tức.

### 2.1. Đọc trạng thái & Tra cứu (`Read — 3 tools`)

| Tool ID (`/api/agent/tool`) | Lệnh CLI `nhctl` tương ứng | Tham số chính & Ghi chú |
|---|---|---|
| `get_route_state` | `nhctl state show [--template <tid>] --json` | Toàn bộ sơ đồ template → leg → thuộc tính → ma trận client × loại + `version` |
| `list_catalog` | `nhctl catalog list --json` | Toàn bộ `providers`, `legs`, `protocol_capabilities`, `credentials` (đã che bí mật) |
| `get_leg_stats` | `nhctl leg stats <leg_id> [--window 86400] --json` | Tỉ lệ 200, latency, chi phí, số lần failover tới — chỉ đọc |

### 2.2. Sửa trên bản nháp (`Draft — 14 tools`, không chạm cấu hình thật trước Commit)

| Tool ID | Lệnh CLI `nhctl` tương ứng | Ghi chú & Ràng buộc |
|---|---|---|
| `create_draft` | `nhctl draft create --base-version <v> --json` | Mở draft từ một `version` cụ thể, trả `draft_id` + `draft_revision` |
| `create_template` | `nhctl draft template create <draft_id> --id <tid> --name <n> --json` | Template mới với dây rỗng |
| `clone_template` | `nhctl draft template clone <draft_id> --source <src> --new-id <id> --name <n> --json` | Nhân bản dây của template gốc |
| `rename_template` | `nhctl draft template rename <draft_id> --id <tid> --name <n> --json` | Đổi tên template trong nháp |
| `reorder_templates` | `nhctl draft template reorder <draft_id> --order <t1,t2,...> --json` | Đổi thứ tự dọc các lane template |
| `delete_template` | `nhctl draft template delete <draft_id> --id <tid> --json` | PHÁ HỦY (§5) — bị chặn nếu còn ô `(client, type)` đang gán template này |
| `assign_template` | `nhctl draft assign <draft_id> --client <cid> --type <rt> --template <tid\|null> --json` | Không được ngắt (`null`) ô `TEXT_TOOL` |
| `stage_client_changes` | `nhctl draft client-stage <draft_id> --client <cid> [--name <n>] [--delete] --json` | Stage đổi tên hoặc xóa client đã tắt trong nháp |
| `add_leg` | `nhctl draft leg add <draft_id> --template <tid> --leg <lid> [--pos <idx>] --json` | Leg phải tồn tại trong catalog |
| `remove_leg` | `nhctl draft leg remove <draft_id> --template <tid> --leg <lid> --json` | Chỉ gỡ khỏi dây của template đó |
| `move_leg` | `nhctl draft leg move <draft_id> --template <tid> --leg <lid> --pos <idx> --json` | Đổi thứ tự duyệt trong dây |
| `set_attribute` | `nhctl draft leg attr <draft_id> [--template <tid>] --leg <lid> --attr <name> --value <val> [--expected-revision <r>] --json` | `enabled` (truyền `--template <tid>` để bật/tắt riêng trên dây; bỏ qua để bật/tắt toàn hệ thống), capability (`allow`/`block`), `max_context`, `max_output`, `time_windows`, `turn_limit_scope` (`turn`/`session`); hoặc `attr=items` cho dây `template_items` (`leg`, `hook`, `template`) |
| `set_error_script` | `nhctl draft leg error-script <draft_id> --leg <lid> --preset <p> [--rules-json '<json>'] [--expected-revision <r>] --json` | Ghi đè kịch bản 7 lớp (`5xx`, `429`, `4xx`, `timeout`, `stream_error`, `key_exhausted`, `turn_limit`: `stop` khóa theo ngưỡng hiệu lực) |
| `discard_draft` | `nhctl draft discard <draft_id> --json` | Hủy nháp |

### 2.3. Kiểm chứng, Chốt & Hoàn tác (`Verify / Commit — 5 tools`) + Batch 1-Shot

| Tool ID | Lệnh CLI `nhctl` tương ứng | Trả về / Ràng buộc |
|---|---|---|
| `validate` | `nhctl draft validate <draft_id> --json` | `{valid, errors, warnings}` — chặn thiếu `TEXT_TOOL`, dây rỗng, chu trình sub-chain, `turn_limit -> stop` không đủ ngưỡng, mâu thuẫn capability |
| `simulate` | `nhctl draft simulate <draft_id> [--client <cid> \| --template <tid>] --type <rt> [--turn-requests <n>] [--turn-limit-scope turn\|session] --json` | Đường đi từng bước (`steps[]`, gồm hook & sub-chain mở rộng, `path_summary` ASCII `" -> "`, `final_status`) |
| `diff` | `nhctl draft diff <draft_id> --json` | `summary_lines[]`, `is_destructive`, `affected_templates`, `affected_clients` |
| `commit` | `nhctl draft commit <draft_id> --base-version <v> [--revision <r>] --summary "..." --json` | Version mới; trả exit `4` (`conflict`) nếu `base_version` hoặc `revision` lệch |
| `undo_version` | `nhctl version undo [--target-version <v>] --json` | Hoàn tác bằng version mới; không khôi phục secret/token cũ |
| *(Batch 1-Shot)* | `nhctl draft apply -f <plan.json> [--commit] --json` | Thực thi chuỗi ops → validate → diff → (tùy chọn) commit trong 1 lệnh |

### 2.4. Lệnh Quản trị Catalog, Hooks, Sub-Chains, Clients & Logs (`nhctl` Only / Admin)

```powershell
# Provider (UA 3 chế độ, custom headers, turn_limit_scope & protocol_capabilities) & Probe
nhctl provider list --json
nhctl provider add --id prov-a --name "OpenAI Main" --prefix A --base-url https://api.openai.com/v1 --protocol openai --auth-mode api_key --billing-mode topup --ua-mode fallback --user-agent "HermesAgent/1.0" --headers-json '{"X-Custom":"1"}' --turn-limit-scope turn --protocol-caps-json '{"origin_protocol":"openai"}' --json
nhctl provider update prov-a --ua-mode override --user-agent "codex_cli_rs/0.39.0" --extra-headers-json '{"X-Client":"codex"}' --turn-limit-scope session --json
# Bật/tắt buffered recovery riêng cho Provider; không truyền cờ khi update sẽ giữ trạng thái hiện tại
nhctl provider update prov-a --buffered-stream-recovery --json
nhctl provider update prov-a --no-buffered-stream-recovery --json
nhctl provider probe <provider_id> --json

# Leg & Credentials (secret được mã hóa AEAD; status active/disabled; turn_limit_scope)
nhctl leg list --json
# Sau khi thêm leg: xác định trần thật (catalog provider / models.dev / docs vendor) rồi khai
# max_output + allow_output_up_to theo docs/backend/PROVIDER-LIMITS.md §5 (không khai khống; chưa rõ thì giữ nguyên)
nhctl leg add --id A-1 --provider prov-a --name "GPT Main" --model gpt-5 --turn-limit-scope turn --error-script-preset standard --json
nhctl leg update A-1 --turn-limit-scope session --error-script-json '{"turn_limit":[{"action":"stop"}]}' --json
nhctl key add --leg A-1 --type api_key --label "Primary" --secret "<SECRET>" --json
nhctl key update <cred_id> --status active --max-requests-per-turn 6 --turn-limit-scope session --json
nhctl key test <cred_id> --json

# Chain Hook Nodes & Composable Sub-Chains trong bản nháp
# cache_hit_guard chỉ xét leg tiếp theo. Dự phòng có usage cache giúp tự mở lại. Xem docs/backend/CACHE-HIT-GUARD.md.
nhctl draft hook add <draft_id> --template <tid> --hook-type cache_hit_guard --pos 0 --json
# time_lock chỉ gắn leg kế tiếp sau mở rộng dây con; nhiều khóa AND, leg disabled vẫn tiêu thụ khóa.
nhctl draft hook add <draft_id> --template <tid> --hook-type time_lock --mode allow --time-windows-json '[{"start_hour":9,"end_hour":11,"tz_offset":7},{"start_hour":13,"end_hour":17,"tz_offset":7}]' --pos 0 --json
nhctl draft hook update <draft_id> --template <tid> --index 0 --mode block --json
nhctl draft hook add <draft_id> --template <tid> --hook-type override_ua --ua-mode override --user-agent "codex_cli_rs/0.39.0" --pos 0 --json
nhctl draft hook update <draft_id> --template <tid> --index 0 --headers-json '{"X-App":"cli"}' --json
nhctl draft hook move <draft_id> --template <tid> --index 0 --to-index 1 --json
nhctl draft hook remove <draft_id> --template <tid> --index 1 --json
nhctl draft subchain add <draft_id> --template <tid> --sub-template <sub_tid> --pos 1 --json
nhctl draft subchain move <draft_id> --template <tid> --index 1 --to-index 0 --json
nhctl draft subchain remove <draft_id> --template <tid> --sub-template <sub_tid> --json
nhctl draft simulate <draft_id> --client <cid> --turn-requests 18 --turn-limit-scope session --json

# Clients & Token
nhctl client list --json
nhctl client add --name "Claude Code" --template tpl-chuan --json
nhctl client toggle <client_id> --enabled true|false --json
nhctl client rotate-token <client_id> --json
nhctl client delete <client_id> --json          # Exit 4 nếu client đang enabled hoặc is_internal

# Logs, Dashboard, Hộp lệnh NL & Chẩn đoán hệ thống
nhctl logs requests --limit 50 --json
nhctl logs turns --limit 20 --json
nhctl logs show <request_id> --json
nhctl logs tag <request_id> --tag <label> --json
nhctl logs export --format jsonl --view requests --json
nhctl dashboard metrics --window 86400 --json
nhctl ask "bỏ C-1 khỏi template Chuẩn" --json
nhctl map --json
nhctl schema --json
nhctl doctor --json
nhctl serve --host 127.0.0.1 --port 8000
```

---

## 3. Quy trình bắt buộc (không nhảy bước)

1. `get_route_state` (`nhctl state show --json`) — đọc trạng thái hiện tại, ghi nhớ `version`.
2. Đối chiếu tên người dùng nói ("A-2", "template Tiết kiệm") với ID thật trong state/catalog. Tên không tồn tại → **HỎI LẠI**, không tự bịa.
3. `create_draft` từ `version` vừa đọc.
4. Áp các thao tác sửa lên draft (`add_leg`, `remove_leg`, `move_leg`, `set_attribute`, `set_error_script`, `assign_template`...).
5. `validate` — có lỗi thì sửa draft hoặc báo người dùng, không commit khi còn lỗi.
6. `simulate` cho MỌI loại request bị ảnh hưởng bởi thay đổi.
7. `diff` → trình người dùng nếu thao tác thuộc nhóm phá hủy (§5); còn lại commit luôn khi người dùng đã ra lệnh rõ.
8. `commit` — gặp `conflict` (exit `4`) thì quay lại bước 1, lập kế hoạch lại trên state mới.
9. Báo cáo: `version` mới + tóm tắt `diff` + kết quả `simulate`.

---

## 4. Dịch ngôn ngữ tự nhiên → thao tác (dùng cho Agent & Hộp lệnh `⌘K`)

| Người dùng nói | Thao tác |
|---|---|
| "cho Cline dùng template Tiết kiệm" | `assign_template(Cline, <mọi loại>, template_Tiết_kiệm)` — hỏi lại nếu chỉ một số loại |
| "vision của Claude Code dùng dây Vision mạnh" | `assign_template(Claude_Code, VISION, template_Vision_mạnh)` |
| "tạo template riêng cho Cursor từ Chuẩn" | `clone_template(Chuẩn, "Cursor riêng")` rồi `assign_template(Cursor, <loại liên quan>, template_mới)` |
| "A-2 chặn text" / "đừng cho text vào A-2" | `set_attribute(A-2, TEXT, block)` |
| "A-2 chỉ nhận context dưới 200k" | `set_attribute(A-2, max_context, allow_up_to=200000)` |
| "giờ peak đừng chạy B-1" | `set_attribute(B-1, time_window{khung peak đã khai}, block)` |
| "lỗi 5xx thử lại 1 lần rồi nhảy" | `set_error_script(leg, [{on:5xx, action:retry, times:1, then:next_leg}])` |
| "429 thì đổi key, hết key thì nhảy" | `set_error_script(leg, [{on:429, action:next_key, then:next_leg}])` |
| "đưa B-1 lên đầu dây" | `move_leg(template, B-1, to_index=0)` |
| "bỏ C-1 khỏi template Chuẩn" | `remove_leg(template_Chuẩn, C-1)` |

---

## 5. Hàng rào an toàn

- Không bao giờ bịa provider/model/key/leg chưa có trong catalog.
- Không `allow` một capability mà model không có (`validate` sẽ chặn).
- Không trộn khóa cấu hình Routing Gate UI (`TEXT/TOOL/VISION`) vào `protocol_capabilities_json` của `protocol-bridge`.
- Thao tác phá hủy — `delete_template`, gỡ leg cuối cùng của một dây, đổi gán template của client đang chạy production khi người dùng chưa ra lệnh rõ — phải trình `diff` và chờ xác nhận.
- Một task = một draft. Không sửa song song hai draft trên cùng template.
- `conflict` version không bao giờ được giải quyết bằng ghi đè cưỡng bức.
- **Cache-Safe là ưu tiên số 1:** CẤM tự ý đảo thứ tự dây (`move_leg`, `reorder_templates`), đổi gán template production, hoặc cấu hình rule nhảy/cooldown key quá gắt ngay sau `1` lỗi đơn lẻ (`cooldown_key` từ lần #1) khi người dùng chưa yêu cầu rõ — việc xoay key sớm phá vỡ Prompt Cache (`78–99%` hit rate) và có thể gây lỗi xác minh `encrypted_content` trên OpenAI Responses. Luôn ưu tiên `retry(1)` trên cùng key trước `next_key`/`next_leg`.
- Thay đổi thuộc tính của leg ảnh hưởng MỌI template chứa leg đó — phải `simulate` các template liên quan và nêu rõ trong báo cáo.

---

## 6. Ví dụ trọn gói (CLI `nhctl`)

Lệnh: *"tạo template Tiết kiệm từ Chuẩn, gán cho Cline ở TEXT_TOOL; trong template đó bỏ C-1 ra, A-2 chặn text, lỗi 5xx của A-2 thì thử lại 1 lần rồi mới nhảy"*

```powershell
nhctl state show --json                                            # version 42
nhctl draft create --base-version 42 --json                        # draft d7
nhctl draft template clone d7 --source Chuẩn --new-id t-tk --name "Tiết kiệm" --json
nhctl draft leg remove d7 --template t-tk --leg C-1 --json
nhctl draft leg attr d7 --leg A-2 --attr TEXT --value block --json
nhctl draft leg error-script d7 --leg A-2 --preset custom --rules-json '[{"on":"5xx","action":"retry","times":1,"then":"next_leg"}]' --json
nhctl draft assign d7 --client Cline --type TEXT_TOOL --template t-tk --json
nhctl draft validate d7 --json                                     # valid: true
nhctl draft simulate d7 --template t-tk --type TEXT_TOOL --json    # A-1 -> B-1
nhctl draft simulate d7 --template t-tk --type VISION --json       # A-1 -> A-2 -> B-1
nhctl draft commit d7 --base-version 42 --summary "Tạo template Tiết kiệm" --json   # version 43 + SSE routing_committed
```

*(Định danh leg/template dùng ID ổn định, không dùng vị trí hiển thị — kéo thả trên UI không làm agent lạc tham chiếu.)*

---

## 7. Giới hạn đầu ra & context — bắt buộc mỗi khi thêm provider/leg

> **Nguồn sự thật:** [`docs/backend/PROVIDER-LIMITS.md`](../../docs/backend/PROVIDER-LIMITS.md) — bảng 6 provider non-free + 20 leg, nguồn catalog từng provider, lịch sử sửa. **Hồ sơ đo thực:** [`INV-20261215-006`](../../docs/investigations/cases/INV-20261215-006-leg-max-output-limits.md).
>
> **Luật:** cổng so `requested_max_output` với `allow_output_up_to` (mặc định `8.192` nếu bỏ trống), context so với `allow_context_up_to`, không cộng dồn; validator buộc `allow <= max`. Chưa xác định được trần thật thì **giữ nguyên + ghi "chưa rõ"**, không bịa số.

**Checklist 8 bước (tóm tắt `PROVIDER-LIMITS.md` §5):**

1. Đọc `nhctl provider list --json` / `nhctl leg list --json`; ghi lại `routing_version` + `catalog_revision`.
2. Tra trần thật: catalog của chính provider → `https://models.dev/api.json` (theo provider key) → docs vendor của model gốc.
3. Kiểm chứng chéo DB (read-only): đỉnh `output_tokens`/`input_tokens` của đúng leg; mọi request `requested_max_output` lớn hơn trần nghi ngờ mà vẫn `200` là **bằng chứng xung đột** (relay khác vendor) ⇒ kết luận "chưa rõ", không đổi.
4. Khai `max_output = allow_output_up_to = trần thật`; context khai cùng nguyên tắc.
5. Trần thật `< 32768` (trần Hermes): giữ số thật, ghi rõ leg không phục vụ được Hermes và đề xuất loại khỏi `tpl-hermes`; **không** nâng khống.
6. Backup DB (`%LOCALAPPDATA%\NH-Router\backups\<stamp>-<lý do>\nh_router.db`) + `integrity_check`/`foreign_key_check` + SHA-256. Sửa qua `nhctl draft leg attr` (validate → simulate → commit) hoặc `PATCH /api/legs/{id}` gửi **cả hai** khoá `max_output` + `allow_output_up_to`; snapshot publish nóng, không cần restart.
7. Kiểm chứng: mô phỏng `max_output_tokens = 32768` cho toàn bộ leg non-free → không còn `Max output`; gửi request thật qua template **chỉ chứa leg non-free** (bản sao DB cô lập + `TestClient`) → mọi `attempt.gate_reason` rỗng.
8. Cập nhật bảng §2/§3 của `PROVIDER-LIMITS.md` + hồ sơ `INV-*` và `INDEX.md` nếu có phát hiện mới.

**Leg free:** provider/model có chữ `free` hoặc leg trong `tpl-free-good`/`tpl-free-text`/`tpl-free-vision` nằm **ngoài phạm vi** audit leg non-free; nếu chưa rõ trạng thái free thì liệt kê riêng và hỏi người dùng, không tự sửa.
