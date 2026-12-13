# Hướng Dẫn Vận Hành & Bảo Mật `nh-router` (Operations Guide)

> **Cập nhật 2026-12-13** · Quản trị viên hệ thống, người vận hành local/server.
>
> **Hướng dẫn phiên bản 0.7.15:** Provider có thể bật buffered recovery mặc định tắt; đọc policy precedence, latency/deadline, credential limits và rollout/drain bên dưới cùng [hợp đồng chi tiết](../backend/STREAM-RECOVERY.md).

---

## 1. Biến môi trường cốt lõi

| Biến môi trường | Ý nghĩa | Khuyến nghị Production |
|---|---|---|
| `NH_ROUTER_HOST` / `NH_ROUTER_PORT` | Địa chỉ lắng nghe và cổng HTTP/Proxy của router (mặc định `127.0.0.1:8000`). | Giữ `127.0.0.1` khi dùng cá nhân cục bộ; đổi sang `0.0.0.0` hoặc qua System Tray (`data/tray_config.json`) nếu chia sẻ LAN/Tailscale. |
| `NH_ROUTER_SECRET_KEY` | Khóa AEAD (Fernet) dùng để mã hóa/giải mã API key, OAuth refresh token và client token trong SQLite. | **Bắt buộc đặt cố định.** Nếu bỏ trống, mỗi tiến trình CLI/uvicorn sẽ sinh khóa tạm riêng — riêng System Tray (`nh-router-tray` / `nhctl tray`) tự sinh và giữ khóa bền vững tại `data/.secret_key`, lưu cấu hình tại `data/tray_config.json` và ghi log xoay vòng ra `data/logs/nh-router.log`. |
| `NH_ROUTER_DB` | Đường dẫn tới file SQLite cơ sở dữ liệu (mặc định vùng `data/nh_router.db`). | Dùng ổ SSD cục bộ hỗ trợ khóa file (tránh mount SMB/NFS cho SQLite WAL). |
| `NH_ALLOW_LOOPBACK_UPSTREAM` | Mặc định `0` (tắt). Chỉ khi đặt `=1` mới cho phép gọi upstream ở `127.0.0.1` / `localhost`. | **Luôn giữ `0` ở production.** Chỉ bật `=1` khi chạy kiểm thử tích hợp hoặc `mock_lab` local. |
| `NH_BRIDGE_LOG_LEVEL` | Mức log opt-in cho logger `"protocol_bridge"` và `app` (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`). | **Khuyến nghị `WARNING` (mặc định).** Bật `DEBUG` tạm thời khi cần theo dõi request coercions (`wire_shape=None`) hoặc sidecar TTL/LRU diagnostics; luôn giữ `propagate=False` và chỉ xuất `wire_shape` đã ẩn danh. |
| `NH_ROUTER_MAX_DB_MB` / `NH_DIAG_DEBUG_RETENTION_DAYS` | Trần dung lượng DB+WAL (`512` MB, tối thiểu `32` MB) và hạn lưu `diagnostic_events` mức `DEBUG` (`7` ngày). | Giữ mặc định để tự động purge FIFO khi vượt dung lượng và giữ bảng SQLite gọn nhẹ. |
| `NH_ROUTER_UPSTREAM_READ_TIMEOUT` | Thời gian chờ đọc response headers / mỗi chunk upstream (`httpx.ReadTimeout`, mặc định `300.0` giây), không phải tổng thời gian request. | Tách biệt với deadline buffered `max_duration_s` và timeout chờ headers của client/reverse proxy; tăng read timeout không gia hạn deadline buffered. |
| `NH_STREAM_RECOVERY_POLICIES` | JSON list policy có tên, mặc định `[]` giữ live streaming; opt-in buffered theo exact `client_ids` hoặc `leg_ids` (khai cả hai phải khớp cả hai). Policy khớp thắng provider toggle. | Xem [STREAM-RECOVERY](../backend/STREAM-RECOVERY.md) cho schema, budgets, giới hạn credential và rollout/drain. Cũng có thể bật riêng từng provider bằng `extra.buffered_stream_recovery`; chỉ áp dụng cho stream/candidate đủ điều kiện. |
| `NH_SESSION_CONTINUITY` | JSON mặc định `{}` (tắt khi không có cấu hình riêng). Cung cấp giá trị kế thừa và trần theo provider/leg. | Từ 0.8.1 dùng Clients để quản lý từng ứng dụng. Cấu hình môi trường sai khiến Router từ chối khởi động. Xem [hợp đồng](../backend/SESSION-CONTINUITY.md). |
| `NH_LOG_QUEUE_MAXSIZE` / `NH_LOG_FILE_MAX_BYTES` / `NH_LOG_FILE_BACKUPS` | Hàng đợi `AsyncSqliteLogWriter` (`2048`) và kích thước/số file xoay vòng `data/logs/nh-router.jsonl` (`10 MiB` × `5`). | Không đặt `maxsize < 128`; giữ JSONL log tách riêng khỏi DB để điều tra sự cố kể cả khi SQLite bận. |

---

### 1.1. Buffered recovery opt-in (hợp đồng cập nhật 2026-12-07)

Policy môi trường được chọn theo client và leg đầu tiên đủ static/runtime gate, provider và usable credential; policy khớp thắng provider toggle và giữ chế độ buffered qua retry/fallback. Nếu không có policy khớp, `extra.buffered_stream_recovery=true` trên provider candidate bật default `max_bytes=8388608` (8 MiB upstream+translated SSE qua mọi attempt), `max_duration_s=120` giây chung cho prepare/HTTP/consume/retry/fallback, `max_retries=1` (một dispatch thêm). Thiếu/tắt boolean là `false`; API/UI/CLI validate actual boolean, update giữ extra keys khác. Tuple nội bộ explicit overrides (empty tuple disables); `None` xét env rồi provider. Với budget mặc định, attempt đầu + same-pair retry dùng hết lượt; fallback cần budget lớn hơn và vẫn qua gate. Không xả sớm buffer khi chạm giới hạn. RAM còn parser/canonical/sidecar overhead ngoài wire-byte budget.

Buffered chờ completion hợp lệ, EOF và đóng attempt trước khi phát nội dung. Mặc định client/reverse proxy phải cho phép chờ headers. Nếu bật riêng heartbeat SSE, lớp HTTP có thể mở kết nối và gửi chú thích trong lúc chờ. Mốc nội dung và ngân sách buffered vẫn giữ nguyên. Lỗi read timeout và deadline tổng là hai giới hạn độc lập. Cleanup lỗi/cancel có grace tối đa 1 giây ngoài deadline, không dùng để dispatch thêm. Codex OAuth refresh đồng bộ bị từ chối trước HTTP (`400 / buffer_unsupported_credential`). Leg buộc upstream non-stream bị từ chối (`400 / buffer_requires_upstream_stream`). Không tự chuyển live để vượt giới hạn.

Chưa verify rollout/drain thực tế hoặc upstream thật. Chuẩn bị cấu hình trên release riêng, drain request/stream hiện hành trước chuyển traffic; không restart/reload process đang phục vụ để bật policy. Khi không có front proxy/drain, cần cửa sổ bảo trì, không cam kết zero downtime. Quy trình và giới hạn chi tiết tại [STREAM-RECOVERY §2–4](../backend/STREAM-RECOVERY.md).

### 1.2. Session Continuity (0.8.1)

Chọn một Client để thử theo [hướng dẫn Web UI](USER-GUIDE.md). Lưu bản cấu hình và revision trước khi chỉnh. Request mới nhận snapshot ngay khi đồng bộ thành công. Lượt đang chạy giữ nguyên ngân sách ban đầu qua cả retry và chuyển tuyến. Kiểm tra `runtime_synced` qua Web UI hoặc GET quản trị trên đúng tiến trình phục vụ.

Khi cần đặt giá trị kế thừa, cấu hình sau chỉ áp dụng cho `cli-dsh`. Bỏ `default` để Client khác mặc định tắt. `"default":{}` sẽ bật cho các Client kế thừa. Chỉ dùng mẫu 300 giây nếu biết thời gian chờ của ứng dụng.

```json
{"clients":{"cli-dsh":{"client_idle_timeout_s":300,"first_content_deadline_s":285,"transport_margin_s":15,"independent_provider_reserve_s":75}}}
```

`heartbeat_s` chỉ bật sau khi xác nhận client chịu được SSE comment `: keepalive`; mặc định `0` (tắt) và không được đặt trong `default` — phải opt-in theo từng client. Provider/leg chỉ siết trần chứ không nới: `cap = min(providers[id], legs[id])`.

Theo dõi `NH_REQUEST_DEADLINE_EXHAUSTED`, `NH_PROVIDER_FAILOVER_SELECTED`, `NH_UPSTREAM_ROUTE_LOOP`, tỉ lệ `499`/`502`/`504`, `recovery_outcome` và `provider_attempt_count` trên request dài. Khi UI báo chưa đồng bộ, kiểm tra quyền truy cập SQLite và nhật ký hệ thống, tải lại rồi lưu lại. Với nhiều tiến trình, xác minh từng tiến trình vì mỗi tiến trình giữ snapshot riêng.

**Hoàn tác ngay** bằng **Tắt riêng** hoặc nhập lại bản cũ. **Khôi phục kế thừa** xóa override và có thể bật lại theo môi trường. Thay biến môi trường không xóa override. [Hợp đồng và REST](../backend/SESSION-CONTINUITY.md) mô tả chi tiết.

**Nâng hoặc hạ phiên bản** trong cửa sổ bảo trì sau khi drain. Trước khi nâng hãy sao lưu SQLite nhất quán bằng cơ chế backup của SQLite. Startup 0.8.1 tự thêm hai cột trên `clients`. Không xóa cột bằng tay. Bản 0.8.0 không áp dụng override và từng bật khi môi trường là `{}`. Khi cần hạ, dùng bản sao lưu tương thích, đối chiếu các thay đổi sau thời điểm sao lưu và đặt rõ `{"default":{"enabled":false}}` nếu cần tắt. Không chạy song song hai phiên bản trên cùng DB.

## 2. Các bất biến bảo mật bắt buộc

1. **Chống SSRF (`L0/ssrf_net_guard`):**
   - Kiểm tra cú pháp URL khi lưu vào catalog, và phân giải DNS thực (`resolve_dns=True`) ngay trước khi tạo kết nối HTTP outbound tới nhà cung cấp (`proxy`, `provider probe`, `key test`).
   - Mọi địa chỉ nội bộ, link-local (`169.254.169.254`), `0.0.0.0`, và loopback mặc định đều bị từ chối. Ngay cả khi bật `NH_ALLOW_LOOPBACK_UPSTREAM=1` để test local, địa chỉ metadata cloud (`169.254.169.254`) vẫn bị chặn tuyệt đối.
2. **Bảo mật Secret & Nhật ký Audit:**
   - API keys của provider không bao giờ xuất hiện nguyên dạng trong `request_logs`, `request_attempts`, SSE events, hay file export — thông báo lỗi upstream luôn được lọc bỏ `Bearer ...` / `sk-...` trước khi lưu.
   - Structured Drift Diagnostics (`L3/bridge_diagnostics` + logger `"protocol_bridge"`) dùng `summarize_wire_shape()` và `redact_error_summary()` kèm `redact_secrets()` trước khi xuất log JSON hoặc `error_wire_shape`, bảo đảm **0 rò rỉ** prompt, text, tool arguments, `thinking`, `signatures`, hay opaque secrets.
   - Hành động bấm mở xem API key đầy đủ qua UI (`POST /api/keys/{cred_id}/reveal` yêu cầu `{"confirmed": true}`) hoặc CLI trả kèm header `Cache-Control: no-store` và được ghi dấu thời gian/tác nhân vào bảng `key_reveal_logs`.
3. **Bảo vệ Client đang hoạt động & Client nội bộ:**
   - Không thể xóa Client khi `enabled = true` hoặc `is_internal = true` (`HTTP 409` / CLI exit `4`). Phải tắt (`enabled = false`) trước rồi mới xóa hoặc stage xóa qua draft.
4. **Phân quyền 4 Principal:**
   - `client_bearer`: chỉ gọi Data Plane (`/v1/*`, `/v1beta/*`), không đọc/sửa Admin API.
   - Trợ lý `⌘K` (`nhctl ask` / `/api/assistant/ask`): chỉ đọc state và đề xuất thay đổi trên bản nháp (`draft`), không tự `commit`, `undo_version` hay đọc key plaintext.
   - Quản trị UI (`ui_admin`) & CLI cục bộ (`agent_local_cli`): toàn quyền quản trị theo quy trình kiểm chứng.

---

## 3. Quản lý dữ liệu SQLite WAL, Backup & Lưu trữ 60 ngày

- Cơ sở dữ liệu chạy ở chế độ **`WAL` (`journal_mode = WAL`, `foreign_keys = ON`)**, hỗ trợ đọc song song từ Proxy trong khi Control Plane ghi theo giao dịch rõ ràng (`BEGIN IMMEDIATE`).
- **Sao lưu an toàn khi Daemon đang chạy:** Không copy thô chỉ file `.db` vì có thể bỏ sót dữ liệu nằm trong `-wal`. Hãy dùng lệnh backup nóng chuẩn của SQLite (hoặc sao chép đồng bộ lúc đã dừng `nhctl serve`):
  ```powershell
  sqlite3 data/nh_router.db ".backup 'backups/nh_router-backup.db'"
  ```
- **Chính sách giữ log & File Logs JSONL:** `request_logs`, `request_attempts` và `diagnostic_events` (`!= DEBUG`) được lưu **60 ngày** (`NH_ROUTER_LOG_RETENTION_DAYS`), sự kiện mức `DEBUG` lưu **7 ngày** (`NH_DIAG_DEBUG_RETENTION_DAYS`), và `system_events` / audit (`NH_CTRL_MUTATION`, `routing_versions`, `key_reveal_logs`) lưu **180 ngày** (`NH_ROUTER_AUDIT_RETENTION_DAYS`); tiến trình `_retention_loop` tự kiểm tra trần `NH_ROUTER_MAX_DB_MB` và chạy `run_wal_checkpoint_autocommit`. Log JSONL runtime được ghi tại `data/logs/nh-router.jsonl` và `data/logs/nh-router-error.jsonl` (cùng `data/logs/nh-router-tray.log` khi chạy Tray). Trước khi dọn log cũ, hãy export định kỳ bằng `nhctl logs export --format jsonl`.

---

## 4. Đọc đúng chỉ số Token & Chi phí VNĐ (`RC12`)

Khi đối soát hóa đơn với Dashboard hoặc `nhctl logs show`:
- Các chỉ số `CanonicalUsage` tuân thủ chuẩn **inclusive** của `protocol-bridge`:
  - `input_tokens` **đã bao gồm** `cached_tokens` và `cache_write_tokens` (Anthropic) / `tool_use_prompt_tokens` (Gemini).
  - `output_tokens` **đã bao gồm** `reasoning_tokens` (`thinking` / `thoughtsTokenCount`).
- Vì vậy:
  - **Tổng token thanh toán** = `input_tokens + output_tokens` *(tuyệt đối không cộng `cached_tokens` lần thứ hai)*.
  - **Uncached input** = `max(0, input_tokens - (cached_tokens or 0) - cache_write_tokens)`.
  - **`saved_vnd`** là phần chênh lệch giữa giá gốc nếu không cache (`official_cost_vnd`) và chi phí thực trả sau áp dụng đơn giá cache + khung giờ (`cost_vnd`).

---

## 5. Xử lý sự cố thường gặp (Troubleshooting)

| Triệu chứng | Nguyên nhân phổ biến | Cách khắc phục |
|---|---|---|
| CLI báo lỗi giải mã AEAD hoặc Web UI không probe được key đã tạo bằng CLI | CLI và Daemon chạy với 2 giá trị `NH_ROUTER_SECRET_KEY` khác nhau (hoặc đang dùng khóa tạm). | Đặt cùng `NH_ROUTER_SECRET_KEY` cho mọi terminal/service rồi thêm lại key. |
| Client nhận `HTTP 400` với mã `StatelessGuardError` ngay cả khi có nhiều Leg | Client gửi tham số phụ thuộc server trạng thái (`previous_response_id`, `background: true`, `store: true`, `conversation`, `item_reference`) không tương thích khi router chuyển hãng động (`RC06`). | Tắt chế độ stateful ở phía client SDK hoặc cấu hình gửi toàn bộ lịch sử chuẩn thay vì `previous_response_id`. |
| Bấm Lưu (`commit`) bị báo xung đột (`HTTP 409` / CLI exit `4`) | Cấu hình thật (`current_version`) hoặc bản nháp (`draft_revision`) đã có người/agent khác sửa trước đó. | Gọi `nhctl state show --json` / tải lại trang Studio, mở nháp mới từ version hiện tại rồi áp lại thay đổi. |
| Không xóa được Client trong tab Clients | Client đang ở trạng thái bật (`enabled=true`) hoặc là client hệ thống nội bộ (`is_internal=true`). | Tắt toggle kích hoạt của Client trước khi bấm xóa (riêng client nội bộ không được phép xóa). |
| Probe nhà cung cấp chạy ở `127.0.0.1` báo bị chặn SSRF | `NH_ALLOW_LOOPBACK_UPSTREAM` đang ở mặc định (`0`). | Chỉ bật `$env:NH_ALLOW_LOOPBACK_UPSTREAM = "1"` trong môi trường kiểm thử cục bộ; tắt ngay trên production. |
| Chạy `nhctl draft commit` từ terminal nhưng trình duyệt Web UI không tự cập nhật | Daemon chạy ở cổng khác hoặc chưa nhận reload notify; kết nối SSE `/api/events` đã hết hạn. | Kiểm tra `nhctl doctor --json` / làm mới tab trình duyệt để cấp lại ticket SSE. |
