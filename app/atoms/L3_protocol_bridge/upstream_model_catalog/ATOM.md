# ATOM: L3_protocol_bridge/upstream_model_catalog

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_upstream_model_catalog.py
Verified At: 2026-12-30 07:13:16 UTC (R1, offline MockTransport)
Passed: 6/6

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
- GET listing không dùng `_probe_slot` của POST inference/model-check: nguồn treo không chặn nguồn khỏe cùng provider hoặc provider khác. Không thêm limiter/config; deadline, body/model bounds vẫn áp dụng cho từng source.

## 4. Edge Cases
- Hỗ trợ payload dạng `{data:[...]}`, `{models:[...]}` hoặc list trực tiếp; item nhận `id`, fallback `name`, hoặc string.
- ID rỗng/không phải string bị bỏ qua; giữ nguyên casing và thứ tự ID.
- Completeness là `unknown` cả khi endpoint trả danh sách hợp lệ; không có pagination contract đã chứng minh.

## 5. Kiểm Chứng
- MockTransport kiểm tra endpoint, auth cùng credential, thứ tự/dedupe/cap và lỗi/body limit; không gọi upstream thật.
- Hồi quy dùng helper HTTP thật với ba stream treo trước nguồn khỏe (cùng/khác provider); external cancellation truyền ra sau khi toàn bộ task con và stream được đóng.
- Lệnh từ repo root `D:/Code/nh-router`: `python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L4b_client_model_discovery.py`.
- Nhận định SAI → ĐÚNG: slot dùng chung với inference bảo vệ listing; thực tế semaphore toàn cục bị giữ trước lock provider, nên nhiều key treo có thể chặn cả nguồn khỏe ở provider khác. GET listing cần độc lập với slot POST.
- Điều kiện dừng: cần đổi auth, inference, interface, SSRF/bounds hoặc file ngoài R1 Owns thì báo coordinator; không nới test của A.
- Receipt R1 (2026-12-30): lệnh trên exit `0`, raw summary `128 passed in 17.46s`; helper `6 passed` (3 test cũ + 2 ca cùng/khác provider + 1 ca external cancellation). Toàn bộ test HTTP của A giữ nguyên; không cần correction.
- Risk: GET listing không còn trần hai slot của inference; nhiều source có thể mở request đồng thời, vẫn giữ deadline và body/model bounds từng source. Không thêm limiter khi chưa có yêu cầu.
- Chưa làm / Chưa verify: không gọi API/DB live, không restart, commit hoặc push. Không kiểm thiết bị/OAuth, full suite hoặc release metadata/version/build ngoài R1 Owns.
