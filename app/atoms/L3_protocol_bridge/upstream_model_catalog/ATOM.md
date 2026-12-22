# ATOM: L3_protocol_bridge/upstream_model_catalog

Status: SPECIFIED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_upstream_model_catalog.py
Verified At: pending

## 1. Trách Nhiệm Nguyên Tử
Đọc danh sách model từ API provider bằng credential của đúng leg, không ghi trạng thái.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `list_upstream_models(provider, leg, credential, secret, timeout_s=30.0, http_client=None) -> ModelCatalogResult`.
- Trả model IDs theo thứ tự API, khử trùng lặp chính xác; `listing_complete` là `unknown` vì không suy diễn metadata completeness.
- Ném lỗi HTTP/network/timeout/SSRF/JSON/body-limit và `ValueError` khi input/giới hạn không hợp lệ. Giữ nguyên `CancelledError`.

## 3. Bất Biến
- Credential phải thuộc leg và leg phải thuộc provider; secret chỉ dùng để dựng header của request, không giữ trong kết quả.
- Tối đa một GET listing request, không pagination; tối đa 30 giây và `MAX_PROBE_BYTES` body.
- Trên 200 model khác nhau thì reject, không truncate. Không DB, persistence, catalog/runtime-state update hoặc retry.
- URL/headers dùng builder và SSRF pinning hiện hữu; response được đóng khi hoàn tất/hủy.

## 4. Edge Cases
- Hỗ trợ payload dạng `{data:[...]}`, `{models:[...]}` hoặc list trực tiếp; item nhận `id`, fallback `name`, hoặc string.
- ID rỗng/không phải string bị bỏ qua; giữ nguyên casing và thứ tự ID.
- Completeness là `unknown` cả khi endpoint trả danh sách hợp lệ; không có pagination contract đã chứng minh.

## 5. Kiểm Chứng
- MockTransport kiểm tra endpoint, auth cùng credential, thứ tự/dedupe/cap và lỗi/body limit; không gọi upstream thật.
