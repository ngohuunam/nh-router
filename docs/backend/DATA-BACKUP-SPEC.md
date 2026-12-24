# DATA-BACKUP-SPEC

> **Trạng thái:** `APPROVED / P01 DECISION COMPLETE`
> **Ngày:** 2026-12-23
> **HEAD khảo sát:** `54db57c940cca55a19e27b1dfd417b5a9764066a`
> **nh-router:** `0.9.40`
> **Phạm vi:** hợp đồng export/import dữ liệu lâu bền, không chứa log

Tài liệu này là nguồn hợp đồng cho các pha P02–P11 của
[`docs/plans/DATA-BACKUP-PLAN.md`](../plans/DATA-BACKUP-PLAN.md). Nó chỉ mô tả
logical backup; không thay đổi code, schema live, key hay process đang phục vụ.
Mọi dữ liệu trong archive là untrusted input. Checksum chỉ phát hiện hỏng, không
phải chữ ký hay bằng chứng archive đáng tin.

## 1. Quyết định đã chốt

| Chủ đề | Quyết định P01 |
|---|---|
| Định dạng | ZIP `deflate` chứa JSON UTF-8 versioned; không chứa raw `.db`, WAL, SHM, free pages, SQL, pickle, `eval` hay executable. Entry path là POSIX relative, `/` duy nhất. |
| Archive version | `format_version: 1`; reader phải reject future major/unknown format, chỉ dùng adapter hữu hạn được đăng ký trong code. Không chạy DDL/SQL lấy từ archive. |
| Phạm vi DB | Include 13 bảng allowlist ở §2. Exclude 8 bảng ở §3. Thiếu một bảng include, cột chưa phân loại hoặc entry bắt buộc là lỗi rõ ràng, không bỏ qua âm thầm. |
| Secrets | Mặc định giữ ciphertext nguyên vẹn để phục hồi cùng master key. Chế độ portable explicit (`POST`/`--portable`, `KEY_REVEAL`) thêm `secrets/credentials.json` với API key/OAuth refresh/client token plaintext theo allowlist, không kèm `.secret_key`, env key, master key hoặc mật khẩu đăng nhập; ZIP không có passphrase và phải cảnh báo người giữ tệp. |
| Restore semantics | `replace` toàn bộ managed state trong archive, không merge và không tự sinh ID. Log/audit đích giữ nguyên. Archive rỗng hợp lệ và có nghĩa là xóa managed state sau khi preview/xác nhận rõ. |
| Tính nhất quán | DB export đọc từ một read transaction/WAL snapshot. Sidecar phải có hash/revision trước-sau; concurrent mutation trả conflict/retry hữu hạn. Không hứa atomic giữa SQLite và nhiều file JSON. |
| Quyền | Export legacy dùng catalog-read; portable export cần `Permission.KEY_REVEAL` + POST same-origin/CSRF/origin. Inspect/preflight/apply là control-plane admin/local CLI; client bearer và assistant không được gọi. Browser không được truyền server filesystem path. |
| Online restore | Chỉ apply khi coordinator chứng minh được admission block + drain + lock liên tiến trình. Nếu không, trả `offline_required`/`conflict`; không tự kill/restart daemon. |
| Logs | Không export/replace/xóa request, diagnostic, system, key-reveal hoặc file log. Audit event mới của thao tác quản trị được phép phát sinh sau commit nhưng không vào archive. |
| Browser | Server archive không tự đọc browser. Web UI ghép payload allowlist của đúng origin/profile hiện tại; apply server trước, browser sau, có receipt partial riêng. |
| Compatibility | Manifest ghi producer/schema fingerprint/coverage. Chỉ hỗ trợ current schema và các adapter đã nêu; không tự đoán cột, không hạ cấp schema bằng cách bỏ dữ liệu. |

Không còn quyết định `DRAFT` chặn triển khai P02. Các câu hỏi về passphrase,
key rotation, merge giữa hai archive, restore Antigravity file ngoài app và
zero-downtime không thuộc milestone này: contract đã chọn từ chối hoặc yêu cầu
thao tác thủ công rõ ràng.

## 2. Inventory SQLite hiện tại

Source `app/atoms/L1_persistence/schema_statements/atom.py` và các DDL mở rộng
hiện tạo **21 bảng**. Con số `16` trong `ATOM-DEV-GUIDE.md` là lịch sử, không
phải inventory hiện hành.

### 2.1. Bảng được export và restore

Mỗi bảng được lưu thành `db/<table>.json`, là mảng object theo thứ tự khóa chính
hoặc thứ tự ổn định được ghi trong manifest. Tên cột và kiểu JSON là contract;
`NULL`, integer, finite number, string Unicode và boolean phải giữ nghĩa.

| Bảng | Nội dung | Phụ thuộc/ghi chú |
|---|---|---|
| `providers` | catalog provider, quota/policy, protocol capabilities, pricing/extra | gốc của `legs`, phải insert trước |
| `legs` | model, capabilities, limits, error script, Antigravity config | FK `providers`; giữ `entity_revision`, `key_generation` |
| `leg_credentials` | credential metadata và ciphertext API/OAuth | FK `legs`; ciphertext không giải mã trong archive |
| `wallet_snapshots` | lịch sử số dư/biến động provider | FK `providers`; không phải request log |
| `templates` | routing templates | gốc của chain |
| `template_legs` | thứ tự leg trong template | FK `templates`/`legs` |
| `template_items` | leg/hook/sub-template chain và `config_json` | FK `templates`/`legs`; giữ thứ tự |
| `clients` | client identity, token hash/ciphertext/masked, continuity policy | token ciphertext cần cùng key; không đổi immutable identity |
| `client_assignments` | request type → template | FK `clients`/`templates` |
| `routing_state_meta` | current version, catalog revision, route policies | singleton `id=1`; ghi sau các entity |
| `routing_drafts` | draft đang mở/đã commit/discarded/invalidated và ops | giữ nguyên lịch sử trạng thái, không tự commit |
| `routing_versions` | snapshot/diff/history phục vụ undo | managed history, không coi là request audit |
| `antigravity_settings` | flag, reserved client id, model prefix và path metadata | chỉ giữ setting app; path ngoài máy không được copy/replay |

`routing_versions` và `wallet_snapshots` được include có chủ ý. Chúng có thể
trông như audit/history nhưng cần cho undo và đối soát tài chính.

### 2.2. Bảng không bao giờ vào archive

| Bảng | Lý do loại |
|---|---|
| `sessions` | runtime session/continuity telemetry, không phải cấu hình portable |
| `request_logs` | request/prompt/token/cache/outcome log; có `user_prompt` và provider metadata |
| `request_attempts` | attempt-level request log, error/body metadata và usage |
| `log_tags` | tag của request/turn log |
| `diagnostic_events` | wire/diagnostic telemetry, có liên kết tới log/attempt |
| `system_events` | lifecycle/control/system log |
| `key_reveal_logs` | audit việc mở key; giữ nguyên ở đích, không export |
| `schema_migrations` | metadata schema; target tự chạy schema/migration tin cậy |

Không suy luận exclusion từ tên file archive hay từ `LOGGING_TABLES`; exporter
phải dùng allowlist tĩnh ở trên và fail nếu schema có table/cột app-owned mới
chưa được phân loại.

### 2.3. Cột nhạy cảm

`leg_credentials.secret_ciphertext`, `leg_credentials.oauth_refresh_ciphertext`
và `clients.token_ciphertext` nằm trong payload DB dưới dạng ciphertext gốc. Chỉ
portable export explicit mới thêm `secrets/credentials.json` với mapping chính xác
`{table,id,column,value}` cho các cột này; value chỉ tồn tại trong RAM/staging và
được mã hóa lại bằng key đích trước khi tạo SQLite tạm.
`token_hash`, `masked_value`, `key_fingerprint`, `oauth_email` chỉ là metadata
theo schema và phải qua redaction/inspect policy; inspect/preview không trả giá
trị secret hoặc ciphertext. Không đưa `request_logs.user_prompt`, error body,
raw access token, env value hay daemon token vào bất kỳ envelope/manifest/log nào.

## 3. Inventory file, config và lifecycle

### 3.1. File app-owned

| Path/nguồn | Phân loại | Backup policy |
|---|---|---|
| `Settings.db_path` (mặc định `data/nh_router.db`) và WAL/SHM | managed DB | đọc logical allowlist; không copy bytes `.db`, `-wal`, `-shm` |
| `Settings.ui_users_path` (mặc định `data/ui_users.json`) | managed sidecar | include strict JSON `{version, users, client_owners}`; missing và corrupt là hai trạng thái khác nhau |
| `data/tray_config.json` qua `load_tray_config/save_tray_config` | app-owned config | include các field hợp lệ `host`, `port`, `bridge_log_level`, `allow_loopback_upstream`, `auto_start`, `tailnet_host`; validate lại, không replay path/PID |
| `data/.secret_key` hoặc key từ `NH_ROUTER_SECRET_KEY`, `NH_MASTER_KEY`, `ROUTER_MASTER_KEY` | key material | **exclude tuyệt đối**; operator chuyển key ngoài archive qua kênh an toàn |
| `Settings.daemon_state_path` (thường `data/daemon.json`) | ephemeral discovery | exclude `host/port/pid`; file được tạo/xóa theo lifespan |
| `data/logs/nh-router*.log`, `*.jsonl`, rotation và tray log | log files | exclude mọi file, kể cả rotated/temporary |
| RAM snapshot, bridge sidecar/LRU, model-check jobs, SSE ticket/task, lock/socket/PID | ephemeral runtime | exclude; tạo lại khi startup/refresh |

`ui_users_store` hiện fallback malformed JSON thành empty cho runtime. Backup
không được dùng fallback đó: đọc lỗi phải trả `sidecar_corrupt` và chặn export
hoặc yêu cầu người vận hành sửa/khôi phục file.

### 3.2. File không thuộc durable contract

`data/tokenrouter_pricing_ro.json`, `data/tokenrouter_llms_ro.txt` và
`data/tr_tree_ro.txt` là artifact/catalog read-only không có writer app được
định vị trong source hiện tại. Chúng không được đưa vào archive hoặc tự copy
sang máy đích; manifest ghi `external_or_unowned: not_captured`. Binary/build,
dependency, backup cũ, registry/autostart và file Antigravity ngoài các setting
DB cũng không được capture.

### 3.3. Config/env policy

Không dump `os.environ`. Các giá trị sau là `env-derived`/machine-local và chỉ
được ghi tên, coverage và cảnh báo thủ công: `NH_ROUTER_DATA_DIR`, `NH_ROUTER_DB`,
`NH_ROUTER_DB_PATH`, `NH_ROUTER_UI_USERS_FILE`, `NH_ROUTER_DAEMON_FILE`,
`NH_ROUTER_UI_DIST_DIR`, host/port, secret/daemon token, SSRF/local-origin,
log retention/rotation, DB cap, upstream timeout, stream recovery/session
continuity/replay client lists, bridge level và USD conversion. Khi restore,
đích tiếp tục dùng env/config hiện tại; preview phải nêu config cần restart hoặc
áp dụng thủ công, không tự sửa env.

## 4. Browser storage allowlist

Browser export chỉ được tạo trong origin đang mở và chỉ đọc các key chính xác,
qua validator sở hữu key. Không quét toàn bộ `localStorage` theo prefix rộng.

| Storage | Key | Portable? | Validator/ghi chú |
|---|---|---:|---|
| `localStorage` | `nh_active_user_id_v1` | Có | `all` hoặc user id hợp lệ; nếu `all` có thể omit |
| `localStorage` | `nh_ui_state_v1::<uid>` | Có | `LocalUserUiState` typed, chỉ tab/dashboard/providers/logs/studio preferences |
| `localStorage` | `nh_u_<uid>::color-scheme` | Có | chỉ `light`/`dark`; `auto` là absence |
| `localStorage` | `nh_u_<uid>::nh_col_<key>` | Có | key name bounded, value chỉ `0`/`1` |
| `localStorage` | `nh_u_<uid>::nh_error_script_library_v1` | Có | script schema hiện hành, tên 1..80, tối đa 100, preset/error map hợp lệ; giữ default snapshot độc lập |
| `localStorage` | `nh_u_<uid>::nh_logs_saved_presets_v1` | Có | preset filter typed, giới hạn kích thước/count ở codec |
| `sessionStorage` | `nh_active_draft_session_v1` | **Không** | tab-local pointer/cache; draft thật ở `routing_drafts` |
| `sessionStorage` | `nh_logs_view_state_v1` | **Không** | fallback tạm của Logs; bản local per-user mới là portable |
| `sessionStorage` | `nh:continuity:undo:<client_id>` | **Không** | rollback receipt gắn tab + exact revision |
| mọi key khác, auth/token/cookie, sessionStorage khác | — | **Không** | unknown/external data bị loại; không `localStorage.clear()` |

Browser payload phải ghi `origin_id` không chứa URL/token nhạy cảm, user scopes,
coverage từng key (`captured`, `absent`, `invalid`), schema version và checksum.
Nếu một key có JSON hỏng, export browser trả coverage partial hoặc fail theo
policy codec; không thay bằng `{}`. Restore browser sau server apply phải verify
user/client IDs, quota và rollback các key đã chạm. Kết quả `browser_failed` không
được báo là full success và không tự restore lại server.

## 5. Container và manifest contract

Archive v1 có cấu trúc tối thiểu:

```text
manifest.json
db/providers.json
db/legs.json
...
db/antigravity_settings.json
sidecars/ui_users.json
sidecars/tray_config.json
browser/state.json                 # tùy chọn, chỉ từ Web UI
```

`manifest.json` là object strict, không duplicate JSON key, `allow_nan=false`:

```json
{
  "format_version": 1,
  "producer": {"app": "nh-router", "version": "0.9.23"},
  "created_at": "RFC3339 UTC",
  "schema_family": "nh-router-sqlite",
  "schema_fingerprint": "sha256:<hex>",
  "coverage": {"server": "complete", "browser": "absent|complete|partial"},
  "managed_tables": ["providers", "..."],
  "excluded": ["request_logs", "..."],
  "entries": [{"path": "db/providers.json", "kind": "table", "row_count": 0,
               "bytes": 0, "sha256": "<hex>"}],
  "omissions": [],
  "requires_same_key": true
}
```

Manifest không chứa row values, ciphertext, secret/key fingerprint, absolute
path hay raw environment. `schema_fingerprint` được tính từ allowlist table và
column definitions tin cậy trong code, không từ DDL archive. Entry limits:

* tối đa 64 entries, 512 MiB uncompressed toàn archive, 256 MiB compressed;
* tối đa 64 MiB mỗi entry, 100:1 compression ratio, 10 triệu JSON rows tổng;
* reject absolute/drive/UNC/`..`, normalized duplicate, Windows case alias,
  symlink/extra ZIP type, duplicate manifest keys và non-finite number;
* reader bounded streaming, không `extractall`, không tin client header/size;
* writer ghi temp cùng volume, flush/fsync rồi atomic rename; không overwrite
  file tồn tại nếu không có `--force`/xác nhận rõ.

Checksum được kiểm trước inspect/preflight và trước apply lại. Archive bị thay
đổi sau preflight luôn stale, dù checksum nội bộ vẫn hợp lệ.

## 6. Restore contract

### 6.1. Trạng thái và thứ tự

1. `inspect`: đọc bounded bytes, kiểm path/manifest/checksum, chỉ trả metadata.
2. `preflight`: parse typed rows, kiểm schema/fan-out/PK/FK/check constraints,
   JSON semantic references, same-key decrypt probe trên fixture fields (không
   trả plaintext), target revision, sidecar hash và principal/TTL. Tạo staging
   temp sạch bằng schema code tin cậy; không mutate managed state, không network,
   probe provider, refresh OAuth hay dispatch upstream.
3. `lock/quiesce`: admission token chặn request mới và writer (CLI, HTTP,
   OAuth refresh, Tray, retention), drain request đang chạy, lock OS liên tiến
   trình và recheck target/archive/principal/TTL. Không đạt thì `conflict` hoặc
   `offline_required`.
4. `apply`: ghi journal `prepare`, backup sidecar cũ ở temp cùng volume, mở
   transaction SQLite `BEGIN IMMEDIATE` qua owner `sqlite_tx`, bật FK, replace
   đúng allowlist theo thứ tự child→parent khi delete và parent→child khi insert.
5. `commit`: fsync DB/sidecar/journal, chuyển journal `committed`, refresh
   snapshot/credential/session caches và notify không chứa secret. Refresh lỗi
   sau commit trả `persisted=true, runtime_synced=false`, không bắt client apply
   mù lần hai.
6. browser state (nếu có): áp sau server commit, từng key allowlist, rollback
   local keys nếu quota/permission/corrupt giữa chừng. Trả receipt độc lập.

DB replace order (contract, không phải SQL archive):

* delete `client_assignments`, `template_items`, `template_legs`,
  `routing_drafts`, `routing_versions`, `routing_state_meta`, `clients`,
  `templates`, `leg_credentials`, `legs`, `providers`, `wallet_snapshots`,
  `antigravity_settings` trong transaction có FK; log/audit tables không chạm;
* insert `providers` → `legs` → `leg_credentials`/`wallet_snapshots` →
  `templates` → `template_legs`/`template_items` → `clients` →
  `client_assignments` → `routing_state_meta` → drafts/versions →
  `antigravity_settings`;
* validate singleton/IDs trước commit; không update immutable client identity
  sang ID khác, không seed Assistant ngoài archive, không CASCADE vào log.

### 6.2. Journal và crash recovery

Journal là managed metadata ngoài archive, có bounded `operation_id`, archive
digest, target revision, principal id, timestamps và state:
`prepared → applying → committed` hoặc `recovery_required`. Mỗi sidecar replace
phải có temp + fsync + old-file reference. Không tuyên bố atomic across DB+JSON:
crash giữa các boundary chuyển `recovery_required`; startup phải chạy recovery
trước khi mở traffic, giữ admission block khi chưa nhất quán, và trả receipt
`recovery_required=true`. Rollback dùng logical DB transaction/backup staging,
không yêu cầu file SQLite bytes giống hệt vì WAL/page layout có thể thay đổi.

### 6.3. Error taxonomy

`archive_not_found`, `archive_too_large`, `archive_corrupt`, `checksum_mismatch`,
`unsupported_format`, `unsupported_schema`, `unknown_entry`, `path_unsafe`,
`duplicate_entry`, `zip_ratio_exceeded`, `sidecar_missing`, `sidecar_corrupt`,
`key_required`, `key_mismatch`, `invalid_fk`, `invalid_reference`,
`target_revision_stale`, `preflight_expired`, `principal_forbidden`,
`restore_lock_conflict`, `offline_required`, `quiesce_timeout`, `disk_full`,
`permission_denied`, `recovery_required`, `runtime_sync_failed`,
`browser_quota`, `browser_failed`. Error envelope chỉ có code/message redacted/
next action; không có stack trace, absolute path, ciphertext hay secret.

## 7. Public API dự kiến (P02–P08)

Tên module/atom có thể tách thêm để giữ B1–B10, nhưng semantics/signature sau
không đổi:

```python
def inspect_archive(
    source: Path | BinaryIO, *, limits: ArchiveLimits = DEFAULT_LIMITS
) -> BackupInspection: ...

def export_backup(
    db_path: DbPath, sidecars: BackupSidecarSources, *, destination: Path,
    browser: BrowserBackupPayload | None = None,
    principal: PrincipalContext, options: ExportOptions = ExportOptions()
) -> BackupExportReceipt: ...

def preflight_restore(
    source: Path | BinaryIO, *, target: BackupTarget,
    principal: PrincipalContext, ttl_s: int = 900
) -> BackupPreflight: ...

def apply_restore(
    preflight: BackupPreflight, *, confirmation: RestoreConfirmation,
    operation_id: str, coordinator: RestoreCoordinator
) -> BackupRestoreReceipt: ...
```

DTO bắt buộc phải có `archive_sha256`, `target_revision`, `principal_scope`,
`expires_at`, `coverage`, `diff`, `warnings`, `log_preserved=True` và các cờ
`persisted`, `runtime_synced`, `recovery_required`, `browser_pending`,
`browser_failed`. Preflight token bind exact archive digest + target revision +
principal + TTL; đổi bất kỳ thành phần nào phải preflight lại. CLI và HTTP chỉ là
adapter gọi core này, không có logic restore riêng.

### CLI/HTTP mapping

* CLI: `nhctl backup export|inspect|import --dry-run|import --apply --json`; `export --portable` yêu cầu `KEY_REVEAL` và chỉ dành cho kênh lưu trữ offline tin cậy;
  output theo envelope `ok/command/data/error/next_suggested_commands`, exit
  `0` OK, `2` validation, `3` not found, `4` conflict/lock/stale, `5` forbidden,
  `7` internal/recovery. Không truyền key qua argv/stdout.
* HTTP admin: `POST /api/backup/export`, `POST /api/backup/preflight` upload
  bounded, `POST /api/backup/apply`, `GET /api/backup/operations/{id}` và
  download response. `Cache-Control: no-store`, safe Content-Disposition,
  no token trong URL, CSRF/origin/auth hiện hành, body bounded. Browser không
  gửi server path; HTTP/CLI trả cùng diff/receipt trên cùng fixture.

## 8. Fixture matrix bắt buộc

| Fixture | Kỳ vọng | Pha |
|---|---|---|
| empty managed state | round-trip hợp lệ, row_count 0, không seed ngầm | P02/P03/P06 |
| full logical DB | đủ 13 bảng, Unicode/null/int/finite float/order giữ nguyên | P03/P11 |
| encrypted API/OAuth/client token | legacy cùng key phục hồi ciphertext dùng được; portable export re-key sang đích và đọc đúng plaintext giả; wrong key/thiếu mapping bị chặn; không leak | P03/P04/P11/P12 |
| WAL + concurrent read/write | export từ snapshot đủ, source không mutate; concurrent sidecar trả conflict | P03 |
| malformed JSON/duplicate key/nonfinite | reject, không thay bằng empty | P02/P03/P04 |
| missing/corrupt `ui_users.json` | phân biệt missing/corrupt, không fallback rỗng khi export | P03/P04 |
| valid `tray_config.json` + invalid field | valid capture; invalid preflight error, không replay PID/path | P03/P04 |
| sentinel in every excluded log table/file | sentinel vắng cả manifest, raw payload và decompressed entries | P02/P03/P11 |
| unknown table/column/entry/format future | reject rõ `unsupported_schema`/`unknown_entry` | P02/P04 |
| duplicate/path traversal/absolute/drive/UNC/symlink/zip bomb | reject bounded, không tạo file ngoài temp | P02 |
| FK/PK/check/JSON reference invalid | preflight fail, managed state và sidecar không đổi | P04 |
| stale target/archive/principal/TTL/replayed operation | conflict/expired/forbidden; apply không chạy | P04/P06/P07/P08 |
| two process/writer/request in flight | không apply khi chưa độc quyền; drain/lock release đúng | P05 |
| failure at DB/file/journal boundary + crash restart | journal recovery, không phục vụ half-state, log đích giữ nguyên | P05/P06/P11 |
| disk full/permission/cancel/notify failure | rollback hoặc receipt persisted/runtime_sync_failed đúng nghĩa | P06 |
| browser valid/unknown/corrupt/quota/user mismatch | chỉ allowlist; server-first; browser rollback/partial receipt | P09/P10/P11 |
| CLI/HTTP parity | cùng diff/error/receipt, redacted JSON, no server path | P07/P08 |

## 9. Version, compatibility và coverage policy

Archive format `1.x` chỉ thay đổi additive khi reader có thể giữ invariant; đổi
meaning, checksum algorithm hoặc restore semantics phải tăng major và reject
reader cũ. `producer.version` không quyết định tương thích một mình: dùng
`schema_family`, `schema_fingerprint`, coverage và adapter registry. Adapter phải
được test riêng, có tên/version, default rõ cho cột optional; không tự drop cột
future hoặc execute migration từ archive.

Coverage luôn là một trong `complete`, `partial`, `absent`, `not_available` cho
`server`, `browser`, `tray_config`, `ui_users`. “Full backup” chỉ được dùng khi
server allowlist và browser allowlist của đúng origin đều `complete`; CLI/server
không được tuyên bố browser complete. Restore preview phải hiển thị phần không
có, cùng-key requirement, log đích được giữ, log cũ có thể trỏ tới catalog khác,
config cần restart và offline requirement.

## 10. Security and non-goals

Không upload tự động, không gọi upstream, không probe credential, không tự
restart/kill daemon, không khôi phục registry/autostart/external Antigravity,
không merge hai archive, không rotate key/passphrase, không xóa log để làm IDs
“khớp”, không gửi secret trong stdout/SSE/log/test artifact (ngoại lệ có chủ đích là
bytes ZIP portable được tải xuống sau `KEY_REVEAL`). Archive legacy là backup
cùng-key; portable archive không mã hóa và không phải trusted package, nên phải
coi như bản plaintext chứa credential và xóa/giữ kín sau khi chuyển.
