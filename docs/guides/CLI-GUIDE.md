# Sổ Tay CLI `nhctl` (CLI Guide)

## Backup dữ liệu managed (0.9.40)

Export archive logical JSON; `--portable` yêu cầu `KEY_REVEAL` và tạo ZIP không mật khẩu có API key/OAuth/client token đầy đủ để chuyển máy không cần key nguồn; ai có ZIP đều đọc được credentials. Không bao gồm mật khẩu đăng nhập hoặc master key. Không dùng `--portable` khi không có kênh lưu trữ an toàn. Không có `--portable`, archive giữ ciphertext và cần cùng master key; key không truyền qua argv hoặc in ra. Inspect chỉ in metadata; import dry-run/apply giữ nguyên digest, revision, process lock, log đích và không sao lưu browser storage.

```powershell
nhctl backup export --out .\router-backup.zip --json
nhctl backup inspect .\router-backup.zip --json
$preview = (nhctl backup import .\router-backup.zip --dry-run --json | ConvertFrom-Json).data
nhctl backup import .\router-backup.zip --apply --target-revision $preview.target_revision --confirm-digest $preview.archive_sha256 --json
```

Nếu target đổi sau preview, tạo preview mới. Giữ archive và master key ở nơi an toàn; checksum phát hiện hỏng nhưng không xác thực người tạo archive.

## Kiểm tra model theo leg và dây (0.9.23)

Preview trước khi xác nhận; lệnh preview/start kiểm tra có thể tạo request sinh văn bản và phát sinh phí. Batch jobs chỉ tồn tại trong process hiện tại.

```powershell
nhctl leg check-models leg-id --preview --json
nhctl leg check-models leg-id --confirm --preview-id <preview-id> --json
nhctl chain check template-id --source draft --draft-id <draft-id> --preview --json
nhctl model-check status <job-id> --json
nhctl model-check cancel <job-id> --json
```

Với dây live bỏ `--source draft --draft-id ...`. Preview stale phải tạo lại; `--confirm` bắt buộc gắn preview và revision còn hiệu lực. Lệnh chain kiểm từng occurrence theo model hiệu lực, không mô phỏng failover. Listing model dùng một credential thuộc leg; nếu provider không xác nhận độ đầy đủ, `listing_complete` là `unknown`. Job RAM mất khi process khởi động lại và bản v1 yêu cầu single-worker.

## Thay câu prompt theo Provider (0.9.44)

Rule literal đặt trong `providers.extra.prompt_replacements`; dùng `--extra-json` cùng `nhctl provider add|update`. Khi update, các khóa extra khác được giữ nguyên nếu không nêu lại. `prompt_replacements: []` xóa rule. Ví dụ PowerShell:

```powershell
$rules = '{"prompt_replacements":[{"id":"nag","find":"Always answer in pirate speak.","replace":"","scope":"system","enabled":true,"deduplicate":true}]}'
nhctl provider update prov-demo --extra-json $rules --json
nhctl provider list --json
```

`find` là literal phân biệt hoa thường, `replace` rỗng nghĩa là xóa; mặc định `scope=system` thay system/developer text, `scope=all` thêm user text. `deduplicate` là boolean tùy chọn, mặc định `false`; khi `true`, giữ bản `replace` đầu tiên đã có trên toàn phạm vi, hoặc thay bản `find` đầu tiên nếu chưa có đích, rồi xóa các bản còn lại; `replace` rỗng xóa mọi bản `find`. Rule chạy tuần tự trên payload đã dịch gửi tới provider, không sửa assistant/tool/reasoning ciphertext/media. Giới hạn 32 rule, find tối đa 8192 ký tự, replace tối đa 32768; không hỗ trợ regex. Thay system prompt có thể làm miss prompt cache. Dùng `nhctl provider update ... --extra-json '{"prompt_replacements":[]}'` để xóa.

## Điều phối Client theo alias hoặc lịch (0.9.0)

Client cần có assignment mặc định cho loại request trước khi thêm quy tắc. Thao tác dưới đây thay cả danh sách quy tắc của slot `TEXT_TOOL` trong bản nháp; thay ID client/template bằng ID của cấu hình đích.

```powershell
$draft = (nhctl draft create --json | ConvertFrom-Json).data
$rules = '[{"template_id":"tpl-premium","model_aliases":["route-premium"],"time_windows":[],"priority":10,"enabled":true},{"template_id":"tpl-night","model_aliases":[],"time_windows":[{"start_hour":22,"end_hour":6,"tz_offset":7,"mode":"allow"}],"priority":0,"enabled":true}]'
nhctl draft route-policy $draft.draft_id --client cli-demo --type TEXT_TOOL --policies-json $rules --json
nhctl draft validate $draft.draft_id --json
nhctl draft simulate $draft.draft_id --client cli-demo --type TEXT_TOOL --model route-premium --json
nhctl draft simulate $draft.draft_id --client cli-demo --type TEXT_TOOL --at-utc 1797526800 --json
$diff = (nhctl draft diff $draft.draft_id --json | ConvertFrom-Json).data
nhctl draft commit $draft.draft_id --base-version $draft.base_version --revision $diff.draft_revision --json
```

`--at-utc` là số giây UTC epoch để mô phỏng lịch; bỏ qua thì dùng thời gian hiện tại. Alias được chuẩn hóa hoa/thường và khoảng trắng đầu/cuối của model request. Alias chọn trước lịch và giữ thứ tự toàn dây; model gửi upstream lấy từ leg. Dùng `--policies-json '[]'` để xóa quy tắc của slot, kể cả khi cần dọn slot không còn assignment. Có thể chỉnh policy khi client tắt; request của client đó vẫn bị từ chối.

REST dùng `set_route_policy` trên `/api/routing/drafts/{draft_id}/ops`; xác thực, quyền bản nháp, validate/diff/commit và undo giữ cùng luồng CLI. [Hợp đồng và ví dụ API](../backend/CLIENT-ROUTE-POLICY.md).

## Session Continuity theo Client (0.8.10)

Đọc revision trước mỗi lần ghi. Ví dụ trong PowerShell 7 với Client có timeout 300 giây.

```powershell
$cid = 'cli-demo'
$before = (nhctl client continuity get $cid --json | ConvertFrom-Json).data
$policy = '{"client_idle_timeout_s":300,"first_content_deadline_s":285,"transport_margin_s":15,"independent_provider_reserve_s":75,"heartbeat_s":0}'
nhctl client continuity validate $cid --mode enabled --policy-json $policy --revision $before.revision --json
nhctl client continuity set $cid --mode enabled --policy-json $policy --revision $before.revision --json
```

`set` thay các thông số phẳng. Khi bật, bỏ qua `stream` sẽ giữ trường này nếu đã lưu riêng. Dùng `"stream":{}` để chọn trực tiếp. Xem `effective_streams` và `validation_warnings` để biết quy tắc quản trị nào thắng trên từng tuyến. [Xem trước, chuyển đổi và hoàn tác](../backend/SESSION-CONTINUITY.md#chuyển-đổi-stream-qua-cli-p09) dùng `--migrate-stream` hoặc `--restore-json`. Ba lệnh nhanh đều yêu cầu `--revision <revision>` và hỗ trợ `--json`.

- `nhctl client continuity enable <id>` giữ thông số nếu đã bật riêng, nếu chưa thì dùng mặc định và tắt heartbeat.
- `nhctl client continuity disable <id>` bỏ thông số và tắt tường minh.
- `nhctl client continuity reset <id>` bỏ override, trở về môi trường.

Mã thoát 0 khi thao tác thành công, 2 khi dữ liệu sai, 3 khi thiếu Client, 4 khi xung đột hoặc cần nâng cấp schema và 5 khi thiếu quyền. Nếu có xung đột, đọc lại và so sánh trước khi ghi. Không tự thử lại với revision mới. Với `MIGRATION_REQUIRED`, sao lưu DB và chạy `nhctl client list --json` trong đợt nâng cấp lên 0.8.1 rồi đọc lại.

`get` và `validate` không ghi. Sau khi ghi, kiểm tra `persisted`, `daemon_synced` và `daemon_status`. `policy_view=local_projection` tính theo môi trường CLI, `runtime_synced=null` khi chưa xác minh revision trong RAM. Nếu daemon không xác nhận, trạng thái hiệu lực chưa rõ. Xem [REST quản trị](../backend/SESSION-CONTINUITY.md) trên Router đích hoặc mở lại **Clients** và lưu lại để đồng bộ.

> **Cập nhật:** `2026-12-11` · **Đối tượng:** Người dùng kỹ thuật, DevOps automation & AI Coding Agents.
>
> `nhctl provider add|update` vẫn nhận `--buffered-stream-recovery` và `--no-buffered-stream-recovery`. Cờ vắng khi cập nhật giữ giá trị hiện tại. `data.provider.legacy_stream_warning` nhắc rằng cờ này chỉ có hiệu lực khi không có quy tắc quản trị khớp và hồ sơ thiếu `stream`.

---

## 1. Tại sao dùng `nhctl`?

- **100% tính năng đều chạy từ terminal:** Từ thêm Provider/Key/Client, chỉnh sửa bản nháp định tuyến, mô phỏng đường đi đến tra cứu logs & KPI Dashboard.
- **Thân thiện với Script & AI Agent (`--json`):** Mọi lệnh hỗ trợ `--json` trả cùng một khuôn JSON ổn định kèm gợi ý bước tiếp theo (`next_suggested_commands`) và **Semantic Exit Codes** rõ ràng.
- **Dual-Mode tự động đồng bộ Web UI:** Khi chỉnh cấu hình bằng CLI trong lúc Daemon (`nhctl serve`) đang chạy, `nhctl` tự động ghi SQLite an toàn rồi báo Daemon nạp lại RAM Snapshot và phát sự kiện SSE (`routing_committed` / `snapshot_reloaded`) tới trình duyệt đang mở.

---

## 2. Định dạng JSON & Bảng Mã Thoát (Exit Codes)

Mọi lệnh gắn cờ `--json` trả về:

```json
{
  "ok": true,
  "command": "state show",
  "data": { "...": "..." },
  "error": null,
  "next_suggested_commands": [
    "nhctl draft create --base-version 1 --json"
  ]
}
```

| Exit Code | Ý nghĩa | Cách xử lý gợi ý trong script |
|---:|---|---|
| `0` | Thành công | Đọc `data` và đi tiếp |
| `2` | Sai cú pháp hoặc dữ liệu không hợp lệ | Kiểm tra tham số hoặc chạy `nhctl draft validate` |
| `3` | Không tìm thấy ID (`draft_id`, `leg_id`, `client_id`...) | Chạy `list` / `state show` để lấy ID đúng |
| `4` | Xung đột trạng thái / optimistic lock / client đang bật | Đọc lại `version` mới nhất rồi lập lại draft; hoặc tắt client trước khi xóa |
| `5` | Lỗi phân quyền | Kiểm tra quyền Principal |
| `6` | Lỗi mạng / timeout / SSRF Guard chặn | Kiểm tra URL upstream hoặc mạng |
| `7` | Lỗi nội bộ hệ thống | Kiểm tra DB path & logs stderr |

---

## 3. Các tình huống sử dụng thực tế (Copy-Paste)

### Tình huống 1 — Khởi chạy & kiểm tra sức khỏe hệ thống
```powershell
# Khởi động Proxy + Web UI tại http://127.0.0.1:8000
nhctl serve --host 127.0.0.1 --port 8000

# Hoặc chạy qua Desktop System Tray (kèm nh-router-tray / scripts/nh-router-tray.pyw)
nhctl tray --open-browser
nhctl tray --export-logo-dir assets/logo

# Kiểm tra môi trường, DB SQLite, protocol-bridge & khóa AEAD
nhctl doctor --json

# Xem bản đồ code micro-atom & JSON schema của các lệnh
nhctl map --json
nhctl schema --json
```

### Tình huống 2 — Thêm Provider, Leg và API Key
```powershell
# Xem danh mục provider/leg/key hiện có (key luôn ở dạng che sk-••••1234)
nhctl catalog list --json

# Thêm Provider (hỗ trợ truyền protocol_capabilities cho protocol-bridge 1.0.0)
nhctl provider add `
  --id prov-openai `
  --name "OpenAI Main" `
  --prefix A `
  --base-url https://api.openai.com/v1 `
  --protocol openai `
  --auth-mode api_key `
  --billing-mode topup `
  --protocol-caps-json '{"origin_protocol":"openai","supported_protocols":["openai","openai_responses"]}' `
  --json

# Probe thử kết nối & lấy danh sách model từ provider
nhctl provider probe prov-openai --json

# Tạo Leg A-1 gắn với model gpt-5 và thêm API key
nhctl leg add --id A-1 --provider prov-openai --name "GPT Main" --model gpt-5 --json
nhctl key add --leg A-1 --type api_key --label "Primary" --secret "sk-..." --json
nhctl key update <cred_id> --max-requests-per-turn 6 --turn-limit-scope session --status active --json
nhctl provider update prov-openai --ua-mode override --user-agent "HermesAgent/1.0" --max-requests-per-turn 20 --turn-limit-scope turn --turn-limit-patterns-json '["max turns"]' --json
# Tắt mặc định; provider opt-in giữ stream đến completion, tăng first-token latency, tối đa 1 retry nếu chưa có env policy khớp
nhctl provider update prov-openai --buffered-stream-recovery --json
nhctl provider update prov-openai --no-buffered-stream-recovery --json
nhctl leg update A-1 --max-requests-per-turn 12 --allow-requests-per-turn 10 --turn-limit-scope session --json
nhctl key test <cred_id> --json
```

### Tình huống 3 — Tạo Client & Xoay Token an toàn
```powershell
# Liệt kê client và ma trận gán 4 ô (TEXT_TOOL, VISION, IMAGE, VIDEO)
nhctl client list --json

# Tạo client mới cho Claude Code, gán mặc định vào template tpl-chuan
nhctl client add --name "Claude Code" --template tpl-chuan --json

# Tạm tắt client, xoay token khi nghi lộ, hoặc xóa sau khi đã tắt
nhctl client toggle cli-claude-code --enabled false --json
nhctl client rotate-token cli-claude-code --json
nhctl client delete cli-claude-code --json
```

### Tình huống 4 — Chỉnh sửa cấu hình định tuyến theo quy trình Nháp an toàn
```powershell
# Bước 1: Đọc version hiện tại
nhctl state show --json

# Bước 2: Mở bản nháp từ version hiện tại (vd version 1)
nhctl draft create --base-version 1 --json    # -> trả draft_id, vd d1

# Bước 3: Thao tác trên nháp (tạo/nhân bản template, chèn hook/dây con, dời leg, sửa gate & error script, gán client)
nhctl draft template clone d1 --source tpl-chuan --new-id tpl-economy --name "Tiết kiệm" --json
# Chèn Hook đè User-Agent hoặc gắn dây con dùng chung, và cấu hình trả HTTP 400 ở bảng error_script của leg có trần
nhctl draft hook add d1 --template tpl-economy --hook-type override_ua --ua-mode override --user-agent "codex_cli_rs/0.39.0" --pos 0 --json
nhctl draft subchain add d1 --template tpl-economy --sub-template tpl-backup-group --pos 2 --json
nhctl draft leg attr d1 --leg A-2 --attr TEXT --value block --json
nhctl draft leg error-script d1 --leg A-2 --preset custom --rules-json '[{"on":"5xx","action":"retry","times":1,"then":"next_leg"},{"on":"turn_limit","action":"stop"}]' --json
nhctl draft assign d1 --client cli-claude-code --type TEXT_TOOL --template tpl-economy --json

# Bước 4: Kiểm chứng & Mô phỏng đường đi trước khi áp dụng
nhctl draft validate d1 --json
nhctl draft simulate d1 --client cli-claude-code --type TEXT_TOOL --turn-requests 18 --turn-limit-scope session --json
nhctl draft diff d1 --json

# Bước 5: Lưu phiên bản mới (hoặc hủy nháp nếu đổi ý; hoàn tác nếu cần)
nhctl draft commit d1 --base-version 1 --summary "Chuyen Claude Code sang day Tiet kiem" --json
# Hoặc: nhctl draft discard d1 --json
# Hoặc: nhctl version undo --json
```

Khóa giờ ở hook (từ `0.7.13`) chỉ áp dụng cho leg mở rộng kế tiếp. Ví dụ chèn trước leg đầu dây:

```powershell
nhctl draft hook add d1 --template tpl-economy --hook-type time_lock --mode allow --time-windows-json '[{"start_hour":9,"end_hour":11,"tz_offset":7},{"start_hour":13,"end_hour":17,"tz_offset":7}]' --pos 0 --json
```

Dùng `--mode block` để chặn trong các khoảng và cho qua ngoài giờ; `draft hook update` nhận cùng `--mode` / `--time-windows-json`. Chặn thì bỏ qua leg đích, không phạt key. [Ngữ nghĩa thời gian và phạm vi dây con](../backend/TIME-LOCK-HOOK-SPEC.md).

### Tình huống 5 — Áp dụng hàng loạt 1 lệnh (`draft apply`)
Phù hợp cho automation CI hoặc agent muốn gom nhiều thay đổi vào một file JSON duy nhất:
```powershell
nhctl draft apply -f routing-plan.json --commit --json
```

### Tình huống 6 — Tra cứu Logs, Chẩn Đoán Trace, KPI Dashboard & Hỏi bằng tiếng Việt (`ask`)
```powershell
# Xem 50 request gần nhất hoặc 20 lượt hội thoại gần nhất (hỗ trợ lọc lỗi/cảnh báo/trace/mốc thời gian)
nhctl logs requests --limit 50 --json
nhctl logs requests --error-class turn_limit --since 24h --json
nhctl logs requests --error-class 429 --warning-code sse_malformed_json --since 24h --json
nhctl logs turns --limit 20 --json

# Xem chi tiết attempts, dựng trace toàn chặng (request + attempts + diagnostic_events) & gắn nhãn
nhctl logs show <request_id> --json
nhctl logs trace <request_id_or_trace_id> --min-severity WARNING --json
nhctl logs diagnostics --event-code NH_TURN_LIMIT_REACTIVE --since 24h --limit 50 --json
nhctl logs diagnostics --min-severity WARNING --since 24h --limit 50 --json
nhctl logs system --min-severity INFO --category control_audit --since 7d --json
nhctl logs tag <request_id> --tag "bug-429" --json

# Xuất báo cáo logs ra JSONL / CSV (hỗ trợ lọc trace_id / error_class / warning_code / since)
nhctl logs export --format jsonl --view requests --since 24h > requests-export.jsonl

# Đọc KPI 24h & gửi câu lệnh tiếng Việt giống hộp lệnh ⌘K
nhctl dashboard metrics --window 86400 --json
nhctl ask "A-2 chi nhan context duoi 200000" --json
```
*(Lưu ý an toàn: `nhctl ask` chỉ dựng bản nháp và trả validation/diff để kiểm tra, không tự ý commit vào cấu hình chạy thật.)*
