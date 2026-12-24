# DATA-BACKUP-STATUS

> **P12 — `READY FOR REVIEW / PORTABLE CREDENTIAL TRANSFER`**
> **Ngày:** 2026-12-23
> **Version:** `0.9.40`
> **Phạm vi:** ZIP portable passwordless, API key/token plaintext allowlist, POST/KEY_REVEAL và UI warning.

P12 thêm entry `secrets/credentials.json` được allowlist, chứa API key/OAuth refresh/client token đầy đủ để khôi phục độc lập master key nguồn. ZIP không có mật khẩu; bất kỳ ai có tệp đều đọc được các giá trị này. Không xuất master key hoặc mật khẩu đăng nhập. `POST /api/backup/export` cùng origin yêu cầu `Permission.KEY_REVEAL`; `GET` giữ ciphertext-only và yêu cầu cùng `NH_ROUTER_SECRET_KEY`. Staging re-key plaintext trong RAM sang khóa đích trước SQLite tạm; preflight chỉ phát warning `plaintext_credentials`/`requires_same_key`, không trả secret.

Kiểm chứng P12: focused UI backup **12/12**; full Vitest **58 files / 329 tests PASS**; build **233 modules PASS**; backup backend **77 passed**; arch/design **24 passed, 1 deselected** sau cập nhật `ATOM.md`. Chưa kiểm screen reader/forced-colors/thiết bị thật, HTTP server thật hoặc rollout live.

> **P09 — `READY FOR REVIEW / WEB BROWSER STORAGE CODEC`**
> **Ngày:** 2026-12-23
> **Version:** `0.9.31`
> **Phạm vi:** allowlist browser storage, ZIP browser entry/manifest, server-first restore adapter và UI tests.

P09 thêm `ui/src/lib/backup-storage.ts` với exact key allowlist, validators, origin SHA-256, checksum, per-key coverage và rollback local khi write lỗi. `ui/src/api/backup.ts` gắn `browser/state.json` vào ZIP, cập nhật manifest entry/checksum/coverage, gửi raw archive đến preflight và chỉ restore local sau server `persisted=true`. Unknown/session/auth keys không được ghi; browser lỗi sau server commit trả `browser_failed` riêng, không đảo server.

Kiểm chứng: focused backup tests `8 passed`; full UI `57 files / 314 tests PASS`; UI build `227 modules` PASS. Chưa kiểm browser live/Chromium.

> **P10 — `READY FOR REVIEW / BACKUP UI`**
> **Ngày:** 2026-12-23
> **Version:** `0.9.32`
> **HEAD đối chiếu:** `db6ead6` (working tree chưa commit)

P10 thêm `<nh-backup-panel>` và tab shell Sao lưu. Luồng hiển thị phạm vi/exclusions/cùng key, export/download, ZIP preflight, preview diff/coverage/warnings/log preservation, modal xác nhận riêng, native progress và kết quả tách server/runtime/browser. Apply chỉ được gọi bởi nút xác nhận trong preview; không tự chạy restore khi chọn tệp. Browser failure sau server commit có thể thử lại riêng; kết quả apply không xác định bị khóa cho đến khi người vận hành đối soát. Modern Web Guidance được áp dụng cho native dialog/progress, focus safety, responsive intrinsic layout và keyboard.

## Kiểm chứng

- `cd ui && npx vitest run src/__tests__/backup.test.ts` → **9 passed** (trước sửa **4 failed / 5 passed**). Không cho xác nhận khi chưa rõ yêu cầu khóa, số liệu diff sai kiểu, thiếu bảo đảm giữ log hoặc preview hết hạn. Phân biệt phạm vi Tray, người dùng UI và trình duyệt; nếu thiếu thông tin Tray/người dùng thì báo chưa rõ. Luôn cảnh báo về liên kết nhật ký cũ.
- `npx vitest run --reporter=dot --testTimeout=20000` → **58 files / 323 tests PASS**. Hai lượt trước lần lượt có timeout 5s ở `studio-selection.test.ts:124` và sai lệch timing `client-route-policy.test.ts:65`; ca Studio và bộ Clients chạy riêng đều pass, không sửa test ngoài P10.
- `cd ui && npm run build` → TypeScript + Vite PASS, **233 modules**, UI version `0.9.32`, `main-C_fELTGc.js`. Số liệu cuối thay cho mốc trước đó 319 tests/232 modules và 320 tests/233 modules.
- `python -m pytest tests/atoms/test_arch_guard.py tests/test_design_spec.py -q -k "not test_b10_ui_untouched"` → **24 passed, 1 deselected** (B10 bị loại đúng vì pha UI bắt buộc sửa UI); chạy lại `python -m pytest tests/test_design_spec.py -q` → **15 passed**.
- Production bundle chạy qua Chromium `145.0.7632.6`, **6/6**: desktop `1440px`, mobile `390px` và `320px`, mỗi độ rộng ở light/dark. Kiểm tạo/download ZIP, tệp hỏng, cùng-key mismatch, coverage/diff/warnings, thông điệp phạm vi/key/log, mở/xác nhận destructive dialog, Tab/Escape/Enter/Space, focus vào Hủy và trả về trigger, partial browser failure, browser-only retry và khóa apply lặp khi mất kết quả. Mọi request do fixture cùng origin phục vụ; **0 live/upstream calls**, không chạy trên DB/backend sống. `pageErrors=[]` cả sáu cấu hình, không tràn ngang ở root hoặc panel; control cao `44px` trở lên trên mobile.
- Bằng chứng giả đã redact: `artifacts/backup-qa/verify.py`, `artifacts/backup-qa/result.json`, `preview-*.png`, `confirm-*.png`. Failure đầu tiên cho thấy tên ZIP dài gây overflow desktop; component đổi thành min-inline-size/intrinsic wrap và sau đó ma trận pass. Một lỗi fixture dashboard (`cost_per_turn` thiếu) được sửa trong script; không đổi API hoặc product code vì lỗi fixture.
- `python artifacts/backup-qa/verify.py` kiểm thêm sáu tab mobile cùng hàng (trước sửa tab thứ sáu lệch 44px), hai thẻ desktop lệch không quá 1px, nút mở từ ô `nh-table` không kích hoạt `nh-row-click`, Escape trả focus, 8 phản hồi backup giả `no-store` mỗi cấu hình và 1 lần mô phỏng mất phản hồi. Kiểm trong fixture production, không sửa Showcase; header của máy chủ thật không được kiểm lại bằng script này.
- Lượt cuối kiểm thêm Tray vắng/người dùng có mặt, xác nhận ghi đè thiết lập trình duyệt, nút xác nhận nằm trọn trong viewport và dialog không tràn. Không đưa token preflight vào preview hoặc query URL, không gửi marker storage bị loại trong header hoặc payload browser; apply chỉ gửi DTO xác nhận. Không lưu ZIP vào bộ bằng chứng.

> **P11 — `READY FOR REVIEW / CROSS-SURFACE ACCEPTANCE`**
> **Ngày:** 2026-12-23
> **Version:** `0.9.32` (chỉ thêm test và tài liệu trong pha này)

P11 bổ sung fixture round-trip độc lập trên hai DB/`data_dir` cô lập. Nguồn được seed đủ 13 bảng managed, `ui_users.json`, `tray_config.json` và ciphertext API key/client token; đích có state và sidecar khác biệt cùng 8 bảng log/audit riêng. Restore dùng cùng master key, preflight/staging thật và core apply; so sánh logical payload/schema fingerprint sau restore. Các bảng `sessions`, `request_logs`, `request_attempts`, `log_tags`, `diagnostic_events`, `system_events`, `key_reveal_logs`, `schema_migrations` không có trong archive và giữ nguyên từng row ở đích.

## Kiểm chứng P11

- `python -m pytest -q tests/integration/test_backup_restore.py` → **2 passed in 4.20s**. Ca mới `test_full_logical_round_trip_on_different_target_preserves_all_excluded_logs` kiểm đủ 13 bảng non-empty, sidecar replacement, cùng-key decrypt probe, logical equality và log exclusion độc lập; ca failure-injection P06 vẫn pass.
- Archive source được đọc bằng `inspect_archive`; không có `db/<excluded-table>.json` và byte marker `LOG_ONLY_source` không xuất hiện trong ZIP. Snapshot đích sau apply khớp toàn bộ `payloads` và `schema_fingerprint` của source; excluded rows trước/sau apply khớp chính xác.
- Ciphertext không được giải mã hoặc in ra; test chỉ dùng key fixture trong process. Không có network/upstream/live DB/process restart; đây là bằng chứng cô lập cho contract, không phải rollout.
- Các kiểm tra P10 đã ghi ở trên vẫn là biên nhận UI/build Chromium hiện hành: Vitest **58 files / 323 tests**, build **233 modules**, arch/design **24 passed + 1 deselected** và design/version **15 passed**. P11 không sửa `ui/src/` hoặc product source nên không rebuild lại artifact.

## Giới hạn P11

- Chưa chứng minh screen reader, forced-colors/high contrast, thiết bị thật, power-loss/kill cứng trên filesystem, live daemon/Tray/OAuth writer, cross-origin HTTP với server thật hoặc production rollout.
- Cùng key chỉ được kiểm bằng key fixture giống nhau trong hai DB cô lập; chưa chuyển key qua secret manager hay kênh vận hành thực tế. Checksum chỉ phát hiện hỏng, không xác thực người tạo archive.
- Browser storage coverage vẫn do P09/P10 ghi nhận (`server/runtime/browser` tách riêng); test round-trip này không tự tuyên bố browser state hoặc UI apply đã được restore.
- Khi apply mất phản hồi, giữ nguyên guard/TTL và yêu cầu đối soát thủ công như P10; không tự replay. Không tuyên bố atomic chung giữa SQLite và sidecar hoặc zero-downtime rollout.

## Quyết định giao diện

1. Vai trò: cung cấp backup/restore do quản trị viên chủ động gọi, không trở thành wizard toàn app.
2. Khoảng cách: tạo archive hoặc kiểm tra archive trước, chỉ apply sau khi xem preview và xác nhận riêng.
3. Nhiệt độ: trung tính khi đọc/export, danger chỉ tại hành động thay dữ liệu; lỗi có bước khắc phục bằng chữ.
4. Sức chứa: diff gọn theo các nhóm/table đã biết; ở 320px xếp dọc, giữ wrapping và không cắt tệp/tên cảnh báo.
5. Motif: dùng card/token/dialog hiện hữu; hình thức xuất phát từ `DATA-BACKUP-PLAN.md` §3.3/§6 P10 và `UI-SPEC.md` §18, không có mockup tập trung tương ứng.

## Bàn giao

Files P10 chính: `ui/src/components/app/backup/nh-backup-panel.ts`, `ui/src/components/app/backup/nh-backup-panel.styles.ts`, `ui/src/components/app/backup/backup-preflight.ts`, `ui/src/components/app/backup/spec.md`, `ui/src/components/app/backup/design.svg`, `ui/src/__tests__/backup.test.ts`, `ui/src/app/backup-nav.css`, `ui/dist/`, `docs/design/UI-SPEC.md`, `CHANGELOG.md` và artifact QA ở trên. `app/AGENTS.md`, root `AGENTS.md`, `SPEC.md`, `README.md`, version files cũng đồng bộ `0.9.32`. Các thay đổi P10 trước đó tại `ui/src/main.ts`, `ui/src/styles/app.css`, `ui/src/__tests__/app.test.ts`, `ui/AGENTS.md` nằm ngoài danh sách ghi tường minh; cần lưu ý khi review phạm vi.

API P08 chỉ có export, preflight và apply, không có endpoint đối soát operation hay hủy preflight. Khi mất phản hồi apply, UI lưu cờ trong sessionStorage, chặn chọn lại tệp sau reload và yêu cầu đối soát thủ công; không tự suy luận kết quả hay phát lại apply. Hủy preview không giải phóng slot server trước TTL 900 giây. Không lưu token hoặc ZIP vào sessionStorage.

Chưa verify: screen reader thật, forced-colors/high contrast, thiết bị cảm ứng thật, live backend/DB, Chromium với API server thật, cross-origin restore và production rollout. Không có test backup end-to-end browser với ASGI live; acceptance P10 dùng production UI build và API fixtures. P11 cần đọc contract P01–P10, status này và `DATA-BACKUP-SPEC.md`; chạy integration round-trip/security và so log exclusion độc lập theo pha.

> **P07 — `APPROVED / CLI BACKUP EXPORT AND RESTORE COMPLETE`**
> **Ngày:** 2026-12-23
> **HEAD khảo sát:** `54db57c940cca55a19e27b1dfd417b5a9764066a`
> **Version source hiện tại:** `0.9.29`
> **Phạm vi ghi:** P07 CLI backup export/inspect/import dry-run/apply, tests và tài liệu/version đồng bộ

## 1. Kết luận pha

P07 hoàn tất `nhctl backup export|inspect|import --dry-run|--apply` bằng các core archive/snapshot/preflight/coordinator/restore dùng chung. Export dùng sibling temp + flush/fsync + atomic replace, mặc định không overwrite; inspect chỉ trả metadata; dry-run trả diff/revision; apply bắt buộc digest xác nhận và target revision từ dry-run, sau đó dựa vào OS process lock và core revalidation/journal. CLI không báo browser storage đã backup; coverage browser là `absent`. Log đích được giữ nguyên. P08/P09/P10 và audit writer ngoài process vẫn chưa nằm trong pha này.

Đã xác minh source hiện tại có **21 SQLite tables**: **13 managed tables** được backup và **8 log/audit/schema tables** bị loại. Con số 16 bảng trong `docs/backend/ATOM-DEV-GUIDE.md` là lịch sử. `ui_users.json` và `tray_config.json` là sidecar managed; `.secret_key`, `daemon.json`, runtime cache/locks/PID, file log và artifact TokenRouter không portable.

## 2. Inventory quyết định

| Nhóm | Quyết định |
|---|---|
| SQLite managed | `providers`, `legs`, `leg_credentials`, `wallet_snapshots`, `templates`, `template_legs`, `template_items`, `clients`, `client_assignments`, `routing_state_meta`, `routing_drafts`, `routing_versions`, `antigravity_settings` |
| SQLite excluded | `sessions`, `request_logs`, `request_attempts`, `log_tags`, `diagnostic_events`, `system_events`, `key_reveal_logs`, `schema_migrations` |
| Ciphertext | Giữ `leg_credentials.secret_ciphertext`, `oauth_refresh_ciphertext`, `clients.token_ciphertext`; cùng master key bắt buộc; không export key/plaintext |
| DB source | WAL read snapshot/logical JSON; không raw DB/WAL/SHM, không DELETE log |
| Sidecars | `ui_users.json` strict + hash/revision; `tray_config.json` validated fields; missing/corrupt không được fallback thành empty khi backup |
| Ephemeral | `daemon.json`, RAM snapshot, bridge/model-check/SSE state, lock/socket/PID, retention runtime bị loại |
| Files | `data/logs/**`, rotations, `.secret_key`, TokenRouter read-only artifacts, build/dependency/external Antigravity paths bị loại |
| Browser allowlist | active user, per-user UI state, theme, collapse, error-script library/default, Logs presets; mọi sessionStorage/auth/unknown key bị loại |
| Restore | replace managed state, giữ nguyên log đích, không merge/rotate ID, server apply trước browser apply |
| Concurrency | coordinator admission + drain + OS/process lock + target recheck; không chứng minh được thì `offline_required` |
| Crash | journal `prepared → applying → committed` hoặc `recovery_required`; startup recovery trước traffic |
| Compatibility | ZIP JSON v1, checksum integrity only, finite adapter registry, future format/schema reject |

## 3. Hợp đồng artifact đã bàn giao

`docs/backend/DATA-BACKUP-SPEC.md` là contract chi tiết: manifest/entry layout, bounded limits, exact table/file/browser keys, restore order, API signatures, errors, compatibility, security và fixture matrix. Payload dự kiến `manifest.json`, `db/<table>.json`, `sidecars/ui_users.json`, `sidecars/tray_config.json` và tùy chọn `browser/state.json`; không có raw database/log.

DTO/receipt giữ `archive_sha256`, `target_revision`, principal/TTL, coverage/diff/warnings, `log_preserved`, `persisted`, `runtime_synced`, `recovery_required`, `browser_pending`, `browser_failed`.

## 4. Atom/API handoff

| Pha | Atom/file dự kiến | Public responsibility | Fixture trọng tâm |
|---|---|---|---|
| P02 | `L0_foundation/backup_archive` (tách codec nếu B1 cần) | `ArchiveLimits`, manifest/JSON codec, bounded ZIP reader/writer, checksum/path/ratio guards | round-trip, Unicode, empty, duplicate key/path, symlink, truncation, hash mismatch, zip bomb, future version |
| P03 | `L1_persistence/backup_snapshot` | `export_backup`, read snapshot allowlist, sidecar consistency, coverage | WAL/concurrent writer, đủ 13 bảng, excluded-log sentinel, corrupt/missing sidecar |
| P04 | `L1_persistence/backup_staging` + `L2_domain/backup_preflight` | staging, PK/FK/check/reference/key/revision/hash/TTL validation, diff | wrong key, dangling FK/JSON reference, stale target, no mutation |
| P05 | `L1_persistence/backup_journal` + `L2_domain/backup_coordination` | journal, OS/process lock, admission/quiesce/drain, recovery | 2 processes, request in flight, timeout/cancel, dead owner, restart recovery |
| P06 | `L1_persistence/backup_restore` + `L2_domain/backup_restore_flow` | ordered DB replace, sidecar journal, refresh, idempotent receipt | DB/file/journal failures, disk/permission, crash, notify failure, log preservation |
| P07 | `L4a_cli/cli_backup` | export/inspect/import dry-run/apply, envelope/exit mapping | in-process CLI, overwrite, confirmation, stale/idempotency/offline, redaction |
| P08 | `L4b_http/http_backup` | bounded upload/download/preflight/apply/status, auth/CSRF/no-store | ASGI parity, origin/auth, body limit, filename/path, replay, cleanup |
| P09 | UI storage/API adapter | exact browser key codec, server-first apply, local rollback | valid/unknown/corrupt/quota/user mismatch/session exclusion |
| P10 | one backup UI component | export/inspect/preview/confirm/apply/result states | Vitest/build/Chromium desktop-mobile light-dark keyboard/focus |

Atom names are implementation proposals; preserve responsibility/DAG and amend phase status if B1 requires a split. P01 adds no atom code.

## 5. Failure points

1. Archive checksum/format/path/ratio/entry bounds precede parse; no `extractall` or filesystem escape.
2. DB snapshot and sidecar hashes are consistent; concurrent mutation yields conflict.
3. Preflight mutates neither source state nor runtime and makes no network/OAuth calls.
4. Lock covers admission and all writers; otherwise `offline_required`.
5. DB commit and sidecar replace are not falsely described as atomic; journal recovers each crash boundary.
6. Post-commit refresh/notify errors preserve `persisted=true` and separate runtime/browser status.
7. Excluded log sentinels are absent from archive and unchanged at restore target.

## 6. Version/coverage handoff

P01 only changes Markdown, so no version bump. Later code changes follow `AGENTS.md` version/build/guard rules; P09/P10 follow `modern-web-guidance` and UI build rules. `complete` applies only to captured coverage; CLI/server-only reports browser `absent` or `not_available`.

## 7. Kiểm chứng P01

Đã đọc kế hoạch nguồn, `app/config.py`, schema DDL, `sqlite_tx`, `ui_users_store`, Tray config/key, UI storage writers, lifecycle và Operations guide. Đã phân loại trực tiếp 21 bảng, sidecar/runtime/log files và browser keys; không đọc/giải mã secret thật. Không sửa product code, UI, schema, DB live, key hoặc kế hoạch nguồn.

## 7b. Kiểm chứng P02

- `python -m pytest -q tests/atoms/test_L0_backup_archive.py tests/atoms/test_arch_guard.py tests/test_design_spec.py -k "not test_b10_ui_untouched"` → `34 passed, 1 deselected` (B10 is intentionally excluded because the mandatory `0.9.24` version bump changes tracked `ui/` files).
- Coverage: round-trip Unicode/empty, checksum/truncation, duplicate/path traversal/Windows alias/symlink, duplicate JSON/non-finite/future format, entry/ratio/nesting bounds; fixtures giả tại `tests/fixtures/backup/`.
- Codec public API: `ArchiveLimits`, `BackupInspection`, `ArchiveError`, `encode_archive`, `inspect_archive`; reader không gọi `extractall`, không mở DB/network và chỉ nhận allowlist payload.

Các kiểm tra bổ sung trước bàn giao: `npm run build` tại `ui/` đạt `227 modules`; `git diff --check` không có lỗi whitespace. `test_b10_ui_untouched` không dùng trong P02 vì package/version bump của phiên này là bắt buộc.

## 8. Chưa verify / không tuyên bố

P02 chưa triển khai exporter/persistence snapshot, staging/preflight, journal/coordination/restore, CLI/HTTP route, browser adapter, crash injection, process lock thực tế, Chromium QA, cross-machine round-trip, key transfer, restart/rollout hay upstream/live verification. Đây là phạm vi các pha P03+; codec bounded và fixture/test của P02 đã hoàn tất.

## 7c. Kiểm chứng P03

- `python -m pytest -q tests/atoms/test_L1_backup_snapshot.py tests/integration/test_backup_export.py` → `5 passed`.
- `python -m pytest -q tests/atoms/test_L1_backup_snapshot.py tests/integration/test_backup_export.py tests/atoms/test_arch_guard.py tests/test_design_spec.py -k "not test_b10_ui_untouched"` → `29 passed, 1 deselected` (B10 loại vì version bump bắt buộc sửa tracked UI metadata).
- Integration WAL: test mở và neo read snapshot trước khi writer commit; archive có row pre-write, DB nguồn có đủ row trước/sau, journal mode vẫn `wal`.
- Bao phủ 13 entry DB, sidecar UI/Tray, ciphertext nguyên vẹn, marker log vắng trong payload bytes và toàn archive; log nguồn không đổi; sidecar thiếu/hỏng và cột managed lạ fail closed.
- Atom `backup_snapshot/atom.py`: 231 dòng, trong B1 ≤250; archive encoding chạy sau khi transaction đóng. `npm run build` đạt `227 modules`, version `0.9.25` được nhúng trong artifact.

## 8b. Chưa verify / không tuyên bố P03

Chưa triển khai/verify staging, preflight, journal, restore, lock/admission/quiesce, CLI/HTTP, browser backup, crash recovery, process lock thật, cross-machine key transfer, live export hoặc rollout. Sidecar pair được phát hiện thay đổi qua hash đọc trước/sau; filesystem không cung cấp transaction chung với SQLite. Các bảo đảm online đồng bộ DB+sidecar vẫn phụ thuộc coordinator ở P05+.

## 7d. Kiểm chứng P04

- `python -m pytest -q tests/atoms/test_L1_backup_staging.py tests/atoms/test_L2_backup_preflight.py tests/integration/test_backup_preflight.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` → `23 passed, 1 deselected`.
- `python -m pytest -q tests/test_design_spec.py` → `15 passed`; `cd ui && npx vitest run` → `55 files / 306 tests PASS`; `npm run build` → `227 modules`, UI version `0.9.26`.
- Coverage: valid archive and target entity diff; malformed archive, wrong/missing key, invalid FK, dangling Antigravity/draft/version JSON references, stale target revision; staging temp is removed, and integration compares managed payloads before/after preflight.
- Staging runs only trusted DDL in a temporary SQLite database with foreign keys/check constraints enabled, validates all stored ciphertext with the supplied key, and returns staged rows for a later restore phase. Preflight reads target through the P03 snapshot API and reports per-table add/remove/replace/unchanged counts; it does not write the target or call upstream.

## 8c. Chưa verify / không tuyên bố P04

Chưa apply restore, lock/admission/quiesce, journal/recovery, CLI/HTTP integration, browser backup, cross-machine key transfer, live process behavior, crash injection hay rollout; các phần này thuộc P05+.

## 7e. Kiểm chứng P05

- `python -m pytest -q tests/atoms/test_L1_backup_journal.py tests/atoms/test_L2_backup_coordination.py tests/integration/test_backup_exclusivity.py` → 13 passed (5 journal, 5 coordinator, 3 integration).
- Process test dùng multiprocessing `spawn`: process đang giữ lock làm contender nhận `restore_lock_conflict`; sau owner thoát, contender lấy được lock. Request đang chạy được drain trước khi exclusive slot cấp; timeout và cancellation đều mở lại admission.
- Journal round-trip/recovery marker, duplicate JSON keys, non-finite timestamp, kích thước/fields sai và lỗi atomic replace được kiểm tra. Startup helper giữ traffic đóng khi journal là `prepared`, `applying`, `recovery_required` hoặc malformed; HTTP admission trả 409 khi quiescing.
- `app/main.py` giữ OS lock theo DB trong suốt lifespan. Startup kiểm tra journal trước DB init, snapshot refresh, daemon state và traffic; lỗi startup không yield ứng dụng và finally nhả lock. Không kill process.
- `python -m pytest -q tests/atoms/test_L1_backup_journal.py tests/atoms/test_L2_backup_coordination.py tests/integration/test_backup_exclusivity.py tests/atoms/test_arch_guard.py tests/test_design_spec.py -k "not test_b10_ui_untouched"` → 36 passed, 1 deselected.
- `cd ui && npm run build` → `227 modules` PASS; UI package version `0.9.27`. P05 chỉ đổi UI version metadata, không đổi UI source.

## 8d. Chưa verify / không tuyên bố P05

P05 dựng contract coordinator/journal và startup gate, chưa thực hiện apply/rollback recovery hoặc nối CLI/Tray/OAuth legacy writers. Writer đó phải được chặn hoặc tích hợp trước restore apply trong P06. Chưa kiểm live daemon, crash injection tại DB/sidecar boundary, HTTP route backup, browser state hoặc rollout. Lock chỉ chứng minh process ownership với các tiến trình cùng dùng lock protocol.

## 7f. Kiểm chứng P06

- `python -m pytest -q tests/atoms/test_L1_backup_restore.py tests/atoms/test_L2_backup_restore_flow.py tests/integration/test_backup_restore.py tests/integration/test_backup_exclusivity.py tests/atoms/test_L4a_cli_tray_daemon.py tests/atoms/test_arch_guard.py tests/test_design_spec.py -k "not test_b10_ui_untouched"` → `41 passed, 1 deselected`.
- Fault injection tại sidecar replace, DB apply và commit-journal xác nhận rollback giữ nguyên payload 13 bảng/hai sidecar, log sentinel giữ nguyên; refresh failure trả `persisted=true`, `runtime_synced=false`.
- Thêm kiểm tra `write_journal` đã persist `committed` rồi mới báo lỗi; apply giữ trạng thái committed thay vì rollback và phát receipt sai. Lỗi xảy ra trước commit marker vẫn phục hồi logical state cũ.
- Integration startup dùng recovery archive thật, phục hồi các state `prepared`/`applying`/`recovery_required`; malformed journal vẫn chặn startup. P06 startup recovery chạy dưới process lock trước `_startup_db_and_cooldowns`.
- `cd ui && npm run build` → `227 modules`, version `0.9.28` (build version đã chạy trước sửa regression test; không có thay đổi UI).

## 8e. Chưa verify / không tuyên bố P06

Chưa thử hard-kill ở mọi lệnh hệ thống tệp, Windows power-loss durability, browser/CLI restore flow, live/OAuth/Tray concurrent writers, process rollout hoặc cross-machine restore. `backup_coordination` chỉ điều phối ứng dụng HTTP đang chạy; writer ngoài ứng dụng chưa được chứng minh khóa chung. Không tuyên bố rollout.

## 7g. Kiểm chứng P07

- `python -m pytest -q tests/atoms/test_L4a_cli_backup.py tests/integration/test_backup_cli.py tests/atoms/test_arch_guard.py tests/test_design_spec.py -k "not test_b10_ui_untouched"` → `27 passed, 1 deselected`.
- Bao phủ schema registration, JSON envelope/exit code, đường dẫn có khoảng trắng, atomic output/no-overwrite, inspect metadata-only, dry-run/digest confirmation, target revision stale, process lock conflict, offline apply, log preservation và không leak key/archive.
- Apply không có `--target-revision` do dry-run trả về bị từ chối; core preflight kiểm stale trước xác nhận digest và core restore kiểm lại target dưới lock.
- Version `0.9.29`; UI production build → `227 modules`.

## 8f. Chưa verify / không tuyên bố P07

Chưa kiểm live daemon hoặc Tray/OAuth writer cạnh tranh, browser state, cross-machine key transfer, crash/power-loss trên filesystem thật, rollout hoặc P08 HTTP parity. Atomic rename/durability chỉ được kiểm qua implementation và fixture cục bộ; không tuyên bố bảo đảm power-loss.

## 7h. Kiểm chứng P08

- HTTP atoms `http_backup`, `http_backup_preflight`, `http_backup_apply` đạt `APPROVED`; adapters tuân B1 ≤120 dòng và giữ đúng DAG L4b.
- `python -m pytest tests/atoms/test_L4b_http_backup.py tests/integration/test_backup_http.py tests/e2e/test_tier1_cli_and_control_plane.py -q` → `40 passed`; integration concurrency/cleanup regression added afterwards → `3 passed`.
- `python -m pytest tests/atoms/test_arch_guard.py tests/test_design_spec.py -q -k "not test_b10_ui_untouched"` → `24 passed, 1 deselected`; B10 bị loại có chủ đích do version metadata UI bắt buộc đồng bộ P08. Cụm cuối cùng gồm ba HTTP atom, integration, E2E, arch và design/version: `65 passed, 1 deselected`.
- `cd ui && npm run build` → TypeScript + Vite thành công, `227 modules`, UI version `0.9.30`.
- ASGI kiểm auth admin/proxy, CSRF/origin sai, bounded ZIP/body, no-store cả lỗi, filename cố định và bỏ qua path query; integration kiểm preflight/apply core parity, digest mismatch, token replay, actor mismatch, target revision stale dưới coordinator, log preservation và SSE chỉ sau persist. Upload admission được giữ trước khi đọc body và nhả trong `finally`; apply JSON được đọc streamed với giới hạn 16 KiB. Archive upload tối đa 256 MiB; một preflight pending mỗi process, TTL 900 giây.

## 8g. Chưa verify / không tuyên bố P08

Không chạy browser hoặc kiểm thiết bị thật; coverage browser vẫn `absent`. Chưa kiểm live daemon, upstream, cross-machine key transfer, hard-kill/power-loss hay mọi failure point của journal trên filesystem thật; chưa rollout. HTTP test chạy ASGI cô lập với SQLite/sidecars giả và coordinator process lock riêng.
