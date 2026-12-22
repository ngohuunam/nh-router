# ATOM: L3_protocol_bridge/outbound_translator

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_outbound_translator.py
Verified At: 2026-12-15

## 1. Trách Nhiệm Nguyên Tử
Dịch request theo từng cặp `(leg x credential)` bên trong vòng lặp failover (`RC04`), dựng `issuer_id` (`RC02`: mặc định `f"{leg_id}:{cred_id}"`, hoặc `f"{provider_id}:shared"` khi `provider.extra.issuer_scope == "provider"` kèm `@<X-Mock-Org>` khi `NH_PASSTHROUGH_MOCK_HEADERS=1`), phân loại lỗi dịch giao thức (`OutboundClientError` 400 dừng ngay vs `OutboundLegPolicyError` chuyển leg), giải mã AEAD secret credential và dựng auth headers, dựng URL đích (`RC07` tương thích cả root URL lẫn `/v1` và Gemini `action_suffix`), hợp nhất headers không phân biệt hoa thường (`Anthropic-Version` ghi đè, `anthropic-beta` union không trùng, `X-Mock-Org`/`X-Mock-Scenario` theo `NH_PASSTHROUGH_MOCK_HEADERS`), và hỗ trợ dựng lại wire cho retry `RC11`. Được gọi bởi `L3/upstream_http_executor` (M4.2).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Từ 0.8.12, `resolve_issuer_id` được dùng chung cho kiểm tra khả năng replay và dựng wire. Giữ nguyên scope và hậu tố `X-Mock-Org`.
- Export trong `__init__.py` (`__all__`):
  - `OutboundClientError` (`http_status`, `code`, `spec_ref`, `details`, `bridge_err`, `to_error_dict()`)
  - `OutboundLegPolicyError` (`http_status`, `code`, `spec_ref`, `details`, `bridge_err`, `to_error_dict()`)
  - `OutboundCredentialError(ValueError)`
  - `@dataclass(frozen=True, slots=True) class OutboundTranslation(tx, issuer_id, dst_proto, target_model, leg_id, cred_id, url, headers, base_headers, upstream_stream, warnings)`
  - `build_issuer_id(leg_id: str, cred_id: str) -> str`
  - `decrypt_credential_secret(cred: SnapshotCredential | Mapping[str, Any], *, aead_key: str | bytes | None = None) -> str`
  - `build_auth_headers(dst_proto: str, secret: str, *, auth_mode: str = "api_key", cred_type: str = "api_key") -> dict[str, str]`
  - `build_upstream_url(base_url: str, dst_proto: str, target_model: str, action_suffix: str = "") -> str`
  - `merge_upstream_headers(base_headers, extra_headers, *, inbound_headers=None, passthrough_mock_headers=None, include_anthropic_inbound=True) -> dict[str, str]`
  - `translate_for_attempt(...) -> OutboundTranslation`
  - `rebuild_translation_wire(tx: RequestTranslation, *, base_url: str, target_model: str, base_headers: Mapping[str, str], inbound_headers: Mapping[str, str] | None = None, passthrough_mock_headers: bool | None = None) -> tuple[str, dict[str, str]]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- 0.8.17 — Codex Responses dùng một `User-Agent` duy nhất ở lần gửi đầu và RC11. Hook `override_ua` hoặc `set_headers` đặt UA được ưu tiên hơn Provider, bất kể cách viết hoa tên header. Override trống giữ UA client. Chỉ dùng UA mặc định Codex khi chưa có UA hiệu lực.
- `(StatelessGuardError, InvalidProtocolPayloadError)` -> `OutboundClientError` (dừng ngay, HTTP 400, cấm failover).
- `(CapabilityViolationError, UnsupportedFeatureError)` -> `OutboundLegPolicyError` (thoát vòng credential, failover sang leg khác).
- `decrypt_credential_secret` thiếu/rỗng hoặc lỗi `CryptoError` -> `OutboundCredentialError` (không lộ ciphertext/secret trong thông báo lỗi hay `repr`).
- `merge_upstream_headers` duyệt `inbound_headers.multi_items()` khi có (hoặc `.items()`) để giữ nguyên toàn bộ `Anthropic-Beta` / `anthropic-version` lặp lại từ `httpx.Headers` / Starlette `Headers`, chỉ cho phép allowlist (`anthropic-version`, `anthropic-beta` khi `include_anthropic_inbound=True`; `X-Mock-Org`, `X-Mock-Scenario` khi `allow_mock=True`); lọc bỏ header xác thực cạnh tranh (`authorization`, `x-api-key`, `x-goog-api-key`) từ `provider.extra` trước khi áp `auth_hdrs`, và chặn rò rỉ `Host`, `Content-Length`, `X-Admin-Token`.
- `issuer_scope="provider"` chỉ hợp lệ khi toàn bộ leg/credential của provider dùng chung 1 ranh giới org/issuer upstream (như `mock_lab`); mặc định luôn dùng `f"{leg_id}:{cred_id}"`. Khi `allow_mock=True`, `_resolve_mock_headers` chỉ strip khoảng trắng ngang `" \t"` (`str(rv).strip(" \t")`) rồi chuẩn hóa đồng nhất `X-Mock-Org`/`X-Mock-Scenario` cho cả `issuer_id` và `headers`, từ chối ký tự điều khiển ASCII (`ord(c) < 32` hoặc `127`, kể cả `\r`/`\n`/`\x1f` ở đầu/cuối hoặc đứng một mình) và header lặp khác giá trị bằng `OutboundClientError` (`400`); khi `NH_PASSTHROUGH_MOCK_HEADERS=0` (`allow_mock=False`), `X-Mock-Org` và `X-Mock-Scenario` bị bỏ qua/tước hoàn toàn khỏi cả `issuer_id` và `headers`.
- Prompt replacement lấy từ `provider.extra.prompt_replacements`, áp dụng sau dịch protocol và trước gửi; literal phân biệt hoa thường, tuần tự. Mặc định chỉ sửa system/developer; `scope=all` thêm user turn. Không sửa assistant/model, tool, Responses reasoning/ciphertext, Gemini thought hoặc media part.
- `NH_PROMPT_REPLACED` chỉ ghi protocol đích và map rule ID → số lần khớp; không lưu find/replace hay prompt. Không match giữ nguyên translation.

## 4. Kết Quả Kiểm Chứng
- `python.exe -m pytest -q tests/atoms/test_L3_outbound_translator.py`: **38 passed**, 2026-12-22.
- Các atom gọi tới liên quan: **154 passed** (prompt replacer, policy/catalog Provider, translator, attempt IO, HTTP executor, CLI/HTTP catalog).
- Chưa verify provider thật hoặc DB/runtime live.

## Audit regression contract (2026-12-02)
- Command: `python.exe -m pytest -q tests/atoms/test_L3_outbound_translator.py`
- Passed: `28/28` (includes the expired/fresh snapshot-only Codex refresh regression), verified 2026-12-02.
- Guard command: `python.exe -m pytest -q tests/atoms/test_L3_outbound_translator.py tests/atoms/test_L3_codex_token_refresh.py tests/atoms/test_arch_guard.py -k "not test_b8_no_monkeypatch_empty_tests_or_skip_abuse and not test_b10_ui_untouched"`
- Guard result: `43 passed, 2 deselected` (exit 0). The excluded repository-wide checks currently flag a pre-existing `pytest.skip()` in `tests/atoms/test_L2_antigravity_surface_sync.py` and existing dirty UI files.

## Audit regression contract (2026-12-02)
- When `db_path` is omitted, refresh uses snapshot credential fields and decrypts the refresh ciphertext with `key=aead_key`; it never enters the DB-authoritative loader. With a supplied `db_path`, the loader still reads/persists the authoritative DB generation and updates SnapshotStore. Stable issuer identity and Codex headers are retained. AGY-AUD-01/02.
- Regression uses custom AEAD key, HTTPX MockTransport, a poisoned `NH_ROUTER_DB` setting and a loader trap. Expired credentials refresh; fresh credentials do not make a request. Existing singleflight regressions remain covered by the Codex refresh atom tests. No live provider/browser verification.
