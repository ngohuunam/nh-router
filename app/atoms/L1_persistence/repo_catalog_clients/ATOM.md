# ATOM: L1_persistence/repo_catalog_clients

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_catalog_clients.py
Verified At: 2026-12-25 17:20

## 1. Trách Nhiệm Nguyên Tử
Thực thi toàn bộ CRUD SQLite cho danh mục upstream (`providers`, `legs`, `leg_credentials`, `key_reveal_logs`, `wallet_snapshots`) và khách hàng (`clients`, `client_assignments`) theo hợp đồng `Tx: participant`, tách biệt `legs.capabilities_json` khỏi `protocol_capabilities_json`, bảo vệ SSRF ở biên lưu danh mục, mã hóa AEAD thông tin bí mật, và đồng bộ `routing_state_meta.catalog_revision`, `legs.entity_revision`, `legs.key_generation`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - Ngoại lệ: `CatalogRepoError(http_status=400, cli_exit_code=2)`, `CatalogValidationError`, `CatalogNotFoundError(404, 3)`, `CatalogConflictError(409, 4)`.
  - Hằng mặc định: `DEFAULT_LEG_CAPABILITIES`, `DEFAULT_ERROR_SCRIPT`.
  - Providers & Wallet: `list_catalog(conn)`, `get_provider(conn, provider_id)`, `create_provider(conn, data, *, now=None, caps_validator=None)`, `update_provider(conn, provider_id, patch, *, now=None, caps_validator=None)`, `delete_provider(conn, provider_id, *, now=None)`, `record_wallet_snapshot(conn, provider_id, balance_vnd, *, note='', anomaly_threshold_pct=50.0, now=None)`, `list_wallet_snapshots(conn, provider_id=None, *, limit=50)`.
  - Legs & Credentials: `get_leg(conn, leg_id, *, include_credentials=True)`, `create_leg(conn, data, *, now=None, caps_validator=None)`, `update_leg(conn, leg_id, patch, *, now=None, caps_validator=None)`, `delete_leg(conn, leg_id, *, now=None)`, `add_leg_credential(conn, leg_id, data, *, now=None)`, `get_credential_secret_for_runtime(conn, cred_id)`, `update_credential_status(conn, cred_id, *, status=None, cooldown_until=None, last_error=None, expected_key_generation=None, last_used_at=None, inc_requests=0, now=None)`, `delete_leg_credential(conn, cred_id, *, now=None)`, `reveal_api_key(conn, ctx, cred_id, *, confirmed=False, now=None)`, `clean_expired_cooldowns(conn, now=None)`.
  - Clients: `list_clients(conn, ctx=None)`, `get_client(conn, client_id, ctx=None)`, `create_client(conn, data, *, now=None)`, `update_client(conn, client_id, patch, *, now=None)`, `rotate_client_token(conn, client_id, *, new_token=None, now=None)`, `delete_client(conn, client_id, *, now=None)`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `get_client` và `list_clients` liệt kê cột tường minh, giữ nguyên giao diện cũ. Chỉ `repo_client_continuity` quản lý override và revision continuity. `delete_client` xóa cùng hàng chứa hai cột này.
- `Tx: participant`: mọi hàm nhận `conn: sqlite3.Connection` do caller sở hữu transaction; cấm gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`. Hoạt động độc lập với `conn.row_factory` (`None` hoặc `sqlite3.Row`).
- `base_url` của provider luôn đi qua `validate_provider_base_url(base_url, resolve_dns=False)` (`SsrfBlockedError` -> `CatalogValidationError`).
- `protocol_capabilities` (hoặc `protocol_capabilities_json`) phải là `dict`, cấm chứa khóa UI Gate (`TEXT`, `TOOL`, `VISION`, `IMAGE`, `VIDEO`), và gọi `caps_validator` nếu được truyền.
- `list_catalog` / `get_leg` không bao giờ trả `secret_ciphertext` hay `oauth_refresh_ciphertext`; hỗ trợ các trường JSON đã giải mã (`capabilities`, `catalog_capabilities`, `protocol_capabilities`, `time_windows`, `error_script`, `pricing`, `extra`).
- `create_leg` tự sinh ID `{prefix}-{n}` nếu thiếu, cung cấp `DEFAULT_LEG_CAPABILITIES` và `DEFAULT_ERROR_SCRIPT` khi FE bỏ qua, kiểm tra `0 < allow_context_up_to <= max_context` và `0 < allow_output_up_to <= max_output`.
- `add_leg_credential` / `delete_leg_credential` tăng `legs.key_generation += 1`, `legs.entity_revision += 1`, `catalog_revision += 1`. `update_credential_status` kiểm tra `expected_key_generation` để chống ghi đè lỗi thời. Truy vấn `leg_credentials` luôn sắp xác định theo `ORDER BY sort_order ASC, created_at ASC, rowid ASC, id ASC`.
- `reveal_api_key`: bắt buộc `require_permission(ctx, Permission.KEY_REVEAL)` (kể cả `csrf_verified=True` với `ui_admin`), `confirmed=True`, `cred_type == 'api_key'`; giải mã và ghi `key_reveal_logs`.
- `delete_provider` chặn nếu còn `legs`; `delete_leg` chặn nếu còn `template_legs` (`CatalogConflictError`).
- `list_clients` / `get_client`: trả `token` giải mã chỉ khi `has_permission(ctx, Permission.CLIENTS_READ_TOKENS)`; trả `""` nếu chỉ có `Permission.CLIENTS_READ_MASKED`; ném `ControlPlanePermissionError` nếu không có quyền.
- `unused_capabilities`: mặc định `[]`; chỉ nhận `VISION`, `IMAGE`, `VIDEO`, không trùng và không chấp nhận `TEXT_TOOL`. Đây là miễn cảnh báo theo client, không xóa assignment và không thay đổi kiểm tra 422 của runtime.
- `rotate_client_token` chặn nếu client bị tắt (`enabled == 0`); `delete_client` chặn nếu `enabled == 1` hoặc `is_internal == 1`; `update_client` chặn tắt hoặc đổi tên `is_internal == 1`.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -v tests/atoms/test_L1_repo_catalog_clients.py tests/atoms/test_arch_guard.py`
- Passed: `10/10` (`test_L1_repo_catalog_clients.py`)
- Chưa verify: Tương tác thực tế với `L2_domain`, `L4a_cli`, `L4b_http` và `validate_capability_layers(..., strict_config=True)`.
