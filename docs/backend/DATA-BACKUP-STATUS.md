# DATA-BACKUP-STATUS

> **P03 — `APPROVED / SNAPSHOT EXPORT COMPLETE`**
> **Ngày:** 2026-12-23
> **HEAD khảo sát:** `54db57c940cca55a19e27b1dfd417b5a9764066a`
> **Version source hiện tại:** `0.9.25`
> **Phạm vi ghi:** exporter persistence, tests và tài liệu trạng thái/version đồng bộ

## 1. Kết luận pha

P03 đã hoàn tất exporter logical snapshot trên codec P02. `collect_backup_snapshot` đọc đúng 13 bảng managed trong `read_transaction` và strict-parse hai sidecar; `export_backup` gọi ZIP codec chỉ sau khi read transaction đóng. Ciphertext được giữ nguyên. Missing/corrupt sidecar và schema có cột ngoài contract bị từ chối. P03 không ghi DB/file, không đọc bảng log, không export raw DB/WAL/SHM hoặc key.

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
