# ATOM: L1_persistence/snapshot_ram_cache

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L1_snapshot_ram_cache.py
Verified At: 2026-12-13 18:23

## 1. Trách Nhiệm Nguyên Tử
Duy trì bản chụp định tuyến bất biến sâu (`RoutingSnapshot`) trong RAM để phục vụ tra cứu `O(1)` không khóa trên Data Plane (`L2`, `L3`, `L4b_http`) và đồng bộ hoán đổi đơn điệu (`(version, catalog_rev)`) an toàn đa luồng qua `SnapshotStore` / `snapshot_publish_lock`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - Dataclasses `@dataclass(frozen=True, slots=True)` (tái xuất từ `L1/snapshot_records`):
    - `SnapshotCredential` (`cred_id`, `leg_id`, `cred_type`, `label`, `secret_ciphertext` [repr=False], `masked_value`, `key_fingerprint`, `key_generation`, `oauth_email`, `oauth_refresh_ciphertext` [repr=False], `oauth_expires_at`, `status`, `cooldown_until`, `sort_order`, `max_requests_per_turn`, `allow_requests_per_turn`, `turn_limit_scope`)
    - `SnapshotProvider` (`id`, `name`, `prefix`, `base_url`, `protocol`, `auth_mode`, `billing_mode`, `status`, `balance_api_path`, `poll_interval_sec`, `last_balance_vnd`, `quota_unit`, `quota_limit`, `reset_day`, `quota_exhausted_until`, `protocol_capabilities`, `extra`, `max_requests_per_turn`, `allow_requests_per_turn`, `turn_limit_error_patterns`, `turn_limit_scope`)
    - `SnapshotLeg` (`id`, `provider_id`, `name`, `model_id`, `enabled`, `entity_revision`, `key_generation`, `capabilities`, `catalog_capabilities`, `protocol_capabilities`, `max_context`, `allow_context_up_to`, `max_output`, `allow_output_up_to`, `time_windows`, `error_script_preset`, `error_script`, `pricing`, `credentials`, `max_requests_per_turn`, `allow_requests_per_turn`, `turn_limit_scope`)
    - `SnapshotTemplate` (`id`, `name`, `sort_order`, `leg_ids`, `stop_on_turn_limit`, `items`)
    - `SnapshotClient` (`id`, `name`, `token_hash`, `token_ciphertext` [repr=False], `token_masked`, `enabled`, `is_internal`, `assignments`, `continuity_override`, `continuity_revision`)
    - `RoutingSnapshot` (`version`, `catalog_rev`, `built_at`, `providers_by_id`, `legs_by_id`, `credentials_by_id`, `templates`, `templates_by_id`, `template_legs`, `clients_by_id`, `token_hash_map`, `assignments`, `template_items`) kèm `get_client_by_token_hash`, `get_template_for_client`, `resolve_template`, `resolve_client`
  - `SnapshotStore` (với `snapshot_publish_lock`, `get_current_snapshot()`, `publish_snapshot(snapshot, *, force=False) -> bool`, `refresh_snapshot_from_db(db_path=None, *, force=False) -> RoutingSnapshot`, `reset()`)
  - Module-level helpers & singleton: `snapshot_publish_lock`, `get_default_store()`, `get_current_snapshot()`, `rebuild_snapshot_from_db(conn) -> RoutingSnapshot`, `publish_snapshot(snapshot, *, force=False) -> bool`, `refresh_snapshot_from_db(db_path=None, *, force=False) -> RoutingSnapshot`, `reset_snapshot_store()`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: none`: Không gọi `.commit()`, `.rollback()`, hay `sqlite3.connect()`. `rebuild_snapshot_from_db(conn)` và `refresh_snapshot_from_db` đọc toàn bộ các bảng cấu hình (bao gồm `template_items` và fallback về `template_legs` khi template chưa có dòng trong `template_items`) trong một `sqlite_tx.read_transaction(...)` (`BEGIN DEFERRED`, chống torn read); nếu file DB chưa tồn tại trên đĩa thì publish snapshot rỗng (`version=0, catalog_rev=0`) mà không tự tạo file DB rỗng, và `refresh_snapshot_from_db` luôn trả về `self._current` đang hoạt động (không trả snapshot cũ/rỗng đã bị monotonic guard từ chối).
- Bất biến sâu: mọi `dict` lồng nhau (kể cả bên trong `capabilities`, `protocol_capabilities`, `error_script`, `pricing`, `extra`, `time_windows`) được sao chép mới và bọc `MappingProxyType`, mọi `list` chuyển thành `tuple`.
- `rebuild_snapshot_from_db(conn)` dùng câu lệnh `SELECT` liệt kê cột tường minh và đọc theo vị trí `row[i]` nên hoạt động với cả `sqlite3.Row` lẫn `row_factory=None`; nếu bảng chưa tồn tại hoặc thiếu `routing_state_meta`, trả về `RoutingSnapshot(version=0, catalog_rev=0)` an toàn.
- `continuity_override` và `continuity_revision` được nạp cùng truy vấn client. `decode_client_continuity` từ chối dữ liệu hỏng bằng `CatalogValidationError` trước khi thay snapshot. Sau khi lưu riêng continuity, caller dùng `refresh_snapshot_from_db(..., force=True)` vì `version` và `catalog_rev` giữ nguyên.
- Các trường dùng `_parse_json_frozen` ghi cảnh báo và dùng `MappingProxyType({})` / `()` khi JSON sai cú pháp hoặc kiểu gốc. `leg_credentials` mồ côi bị bỏ qua an toàn.
- `publish_snapshot` chỉ hoán đổi khi `force=True` hoặc lần đầu publish hoặc `(snapshot.version, snapshot.catalog_rev) > (current.version, current.catalog_rev)`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_snapshot_ram_cache.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `15/15` (`test_L1_snapshot_ram_cache.py`)

## Audit regression contract (2026-12-02)
- Credential oauth_meta_json is assigned by keyword to immutable oauth_meta, never antigravity_config. AGY-AUD-06.
- Verified 2026-12-02: scoped atom suite 15/15 passed (combined seven-atom invocation: 64 passed, exit 0). Synthetic tokens, MockTransport and temporary DB only; live provider/browser not verified.
