# Portable Backup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking. Không tự tạo subagent; chỉ dùng nếu người dùng chọn rõ ràng.

**Goal:** Sửa lỗi tải khi chưa có sidecar và xuất ZIP không mật khẩu chứa API key/token để khôi phục độc lập master key nguồn.

**Architecture:** Giữ snapshot ciphertext nguyên vẹn, thêm entry portable được allowlist. Staging chuyển plaintext sang ciphertext của đích trước khi tạo SQLite tạm; recovery nội bộ không portable. HTTP xuất secret chuyển sang POST + KEY_REVEAL.

**Tech Stack:** Python/FastAPI/SQLite, cryptography hiện có, Lit/TypeScript, pytest/Vitest/Vite; không dependency mới.

**Spec:** docs/superpowers/specs/2026-12-23-portable-backup-design.md

## Global Constraints

- Không xuất master key; không in secret vào log/DTO/test output; chỉ dùng secret giả trong kiểm thử.
- Atom L0–L3/L4a tối đa 250 dòng, L4b tối đa 120 dòng; 3 file ATOM.md/__init__.py/atom.py; giữ DAG.
- TDD đỏ trước sửa; preserve dirty worktree; không commit hoặc restart backend live.
- UI Light DOM, không thêm dependency; patch bump đồng bộ app/__init__.py, pyproject.toml, ui/package.json/lockfile và SPEC/CHANGELOG/README/AGENTS ở root/app/ui; npm run build và tests/test_design_spec.py bắt buộc.

## Review Focus

- Sidecar vắng hợp lệ khác sidecar tồn tại nhưng hỏng; test không ghi nguồn và phát hiện xuất hiện giữa snapshot.
- Không thể chuyển máy nếu còn một ciphertext không có secret tương ứng; test đủ API/OAuth/client và missing/extra/duplicate mapping.
- GET/CSRF/principal không được thành đường xuất plaintext; test endpoint và CLI read-only principal.
- Recovery ZIP còn trên đĩa không được chứa plaintext; test rollback/recovery dùng ciphertext-only.
- Preflight không được giữ plaintext hay tiết lộ key; kiểm DTO/error và SQLite tạm bằng giá trị giả.

---

### Task 1: Sidecar mặc định khi chưa từng lưu

**Files:** Modify app/atoms/L1_persistence/backup_snapshot/atom.py và ATOM.md; tests/atoms/test_L1_backup_snapshot.py; tests/integration/test_backup_export.py.

**Interfaces:** Giữ `collect_backup_snapshot(db_path=None, data_dir=None) -> BackupSnapshot` và `export_backup(...) -> bytes`.

- [x] Viết test tách missing khỏi corrupt: missing ui_users cho `{version:1,users:[],client_owners:{}}`; missing tray dùng Settings tương đương runtime; assert không tạo file nguồn, corrupt vẫn `sidecar_corrupt`, file xuất hiện giữa hai lần đọc gây `sidecar_changed`.
- [x] Chạy `python -m pytest tests/atoms/test_L1_backup_snapshot.py -q` và xác nhận đỏ vì `sidecar_missing`.
- [x] Sửa `_read_sidecars` dùng default bytes chỉ khi đường dẫn không tồn tại; dùng marker thiếu riêng trong sidecar_hashes để phát hiện thay đổi. Đường dẫn tồn tại không phải regular file vẫn fail closed. Cập nhật ATOM.md.
- [x] Chạy test snapshot/export + `tests/atoms/test_arch_guard.py -k 'not test_b10_ui_untouched'` và ghi biên nhận.

### Task 2: Portable secrets và staging khóa đích

**Files:** Create app/atoms/L0_foundation/backup_secret_transfer/{ATOM.md,__init__.py,atom.py}, tests/atoms/test_L0_backup_secret_transfer.py. Modify L0_foundation/backup_archive, L1_persistence/backup_snapshot, L1_persistence/backup_staging; tests/atoms/test_L0_backup_archive.py, test_L1_backup_staging.py và snapshot tests.

**Interfaces:** Atom mới `encode_secret_transfer(rows: dict, *, key: str | bytes | None = None) -> bytes` và `rekey_secret_transfer(rows: dict, payload: bytes, *, key: str | bytes | None = None) -> dict`. Không import L1 từ L0. Thêm keyword `portable: bool = False, key: str | bytes | None = None` vào `export_backup`; codec nhận `requires_same_key: bool = True`. Giữ default encrypted cho caller nội bộ cũ.

- [x] Viết test export khóa A, rekey khóa B; assert secret giả đúng sau decrypt B, decrypt A thất bại; đủ ba field, optional refresh rỗng hợp lệ, duplicate/missing/extra/wrong-type entries bị từ chối và input rows không mutate.
- [x] Viết test archive manifest/entry nhất quán; portable flag không có payload hoặc payload không có flag tương ứng phải bị chặn; legacy ciphertext giữ hành vi sai khóa.
- [x] Chạy test mới xác nhận đỏ do API chưa tồn tại.
- [x] Implement JSON `{version:1, entries:[{table,id,column,value}]}`; mapping chính xác mọi encrypted field có giá trị; loại trùng/thừa/thiếu, chỉ string, không lộ value trong exception. Dùng decrypt_secret/encrypt_secret hiện có, không sửa crypto.
- [x] Snapshot export portable thêm `secrets/credentials.json`; codec allowlist/kind secret và manifest flag chính xác. Không dùng portable cho recovery `export_backup` mặc định.
- [x] Staging kiểm tra manifest và mapping, rekey trước `_create_stage`; legacy vẫn `_validate_key`. Plaintext chỉ trong RAM, không nằm trong `rows` output.
- [x] Chạy `python -m pytest tests/atoms/test_L0_backup_secret_transfer.py tests/atoms/test_L0_backup_archive.py tests/atoms/test_L1_backup_snapshot.py tests/atoms/test_L1_backup_staging.py -q` và guard. Cập nhật biên nhận ATOM.

### Task 3: HTTP/CLI và khôi phục hoàn chỉnh

**Files:** Modify http_backup, http_backup_preflight, cli_backup, backup_preflight và ATOM liên quan. Tests test_L4b_http_backup.py, test_L4a_cli_backup.py, integration/test_backup_http.py, test_backup_cli.py, test_backup_restore.py.

**Interfaces:** POST /api/backup/export trả ZIP portable; GET /api/backup/export giữ ciphertext-only. Preflight DTO `requires_same_key` lấy từ chế độ đã kiểm tra thay vì hardcode; warnings portable `plaintext_credentials` hoặc legacy `requires_same_key`.

- [x] Viết test POST thiếu CSRF 403, cùng origin 200 và chứa secret giả; GET không có entry secrets; external/read-only CLI bị chặn xuất portable. Chạy xác nhận đỏ.
- [x] Adapter POST yêu cầu KEY_REVEAL; CLI export yêu cầu KEY_REVEAL và portable=True. Không đổi quyền API khác; no-store cho cả lỗi.
- [x] Derive warnings/DTO từ manifest đã staging hợp lệ; không dùng plaintext làm preflight metadata. Các binding digest/revision/principal/TTL giữ nguyên.
- [x] Test end-to-end isolated DB: export A -> preflight B -> apply -> decrypt API/OAuth/client bằng B thành công, log đích giữ nguyên. Test rollback/recovery không có plaintext trong recovery ZIP, legacy key mismatch giữ nguyên.
- [x] Chạy toàn cụm backup + guard, ghi kết quả; không tác động DB hoặc master key live.

### Task 4: UI cảnh báo, phiên bản và kiểm chứng

**Files:** Modify ui/src/api/backup.ts, ui/src/components/app/backup/nh-backup-panel.ts/spec.md, ui/src/__tests__/backup.test.ts, các docs backup và version sources.

**Interfaces:** `exportUiBackup` giữ return type nhưng dùng POST export. UI warnings thêm `plaintext_credentials`; legacy `requires_same_key` vẫn hiển thị.

- [x] Nạp modern-web-guidance trước sửa UI và đọc spec liên quan. Viết test đỏ fetch POST, cảnh báo ZIP chứa API key/token đầy đủ và không mật khẩu; preview portable không yêu cầu khóa cũ, legacy vẫn yêu cầu.
- [x] Sửa fetch POST same-origin/no-store, copy UI cảnh báo rõ, không hiển thị raw server error. Không đổi layout/API public component.
- [x] Đọc lại version hiện hành để tránh đè thay đổi ngoài phiên; tăng patch đồng bộ sources/lockfile/docs. Cập nhật DATA-BACKUP-STATUS, UI-SPEC, OPERATIONS và CLI-GUIDE theo hợp đồng mới; ghi tài liệu cũ là lịch sử.
- [x] Chạy `npx vitest run` và `npm run build` từ ui; `python -m pytest tests/test_design_spec.py tests/atoms/test_arch_guard.py -k 'not test_b10_ui_untouched' -q` từ root; chạy suite backup integration/atoms và suite dự án theo quy định.
- [x] Review final diff; xác nhận không thêm secret thật, không tác động routing/cache. Báo test counts thật, mọi failure và chưa verify/rollout. Không commit.
