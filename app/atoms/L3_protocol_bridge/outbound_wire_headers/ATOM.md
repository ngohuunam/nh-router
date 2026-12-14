# ATOM: L3_protocol_bridge/outbound_wire_headers

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_outbound_wire_headers.py
Verified At: 2026-11-25

## 1. Trách Nhiệm Nguyên Tử
Phân loại lỗi dịch outbound (`OutboundClientError`, `OutboundLegPolicyError`, `OutboundCredentialError`), dựng `issuer_id` (`RC02`), giải mã AEAD secret credential, dựng auth headers & URL đích (`RC07`), và hợp nhất headers không phân biệt hoa thường (`anthropic-beta` union, `X-Mock-*`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `resolve_issuer_id`: một nguồn tính issuer cho cả dịch và kiểm tra trước dispatch.
- `_AUTH_HEADER_KEYS`, `OutboundClientError`, `OutboundLegPolicyError`, `OutboundCredentialError`
- `build_issuer_id`, `decrypt_credential_secret`, `build_auth_headers`, `build_upstream_url`, `extract_provider_headers`, `merge_upstream_headers`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Secret rỗng hoặc lỗi giải mã AEAD ném `OutboundCredentialError`.
- Ký tự điều khiển hoặc xung đột trong `X-Mock-Org`/`X-Mock-Scenario` ném `OutboundClientError` (`400`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_outbound_wire_headers.py`
- Passed: `4/4` PASS (`atom.py`: `228` lines)

## Audit regression contract (2026-12-02)
- Codex /backend-api/codex root appends /responses without /v1; full endpoint and ordinary OpenAI URLs retain their contracts. AGY-AUD-02.
- Verified 2026-12-02: scoped atom suite 4/4 passed (combined seven-atom invocation: 64 passed, exit 0). Synthetic tokens, MockTransport and temporary DB only; live provider/browser not verified.
