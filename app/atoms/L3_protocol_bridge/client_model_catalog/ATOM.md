# ATOM: L3_protocol_bridge/client_model_catalog

Status: SPECIFIED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_client_model_catalog.py
Current Contract: 0.9.46 best-effort (verified 2026-12-30)

## 1. Trách nhiệm

Trả catalog upstream chỉ từ những nguồn thuộc Client đã được xác thực bởi caller.
Không sở hữu snapshot, credential, quota, cooldown hoặc cache.

## 2. Contract

- `async list_client_models(snapshot: RoutingSnapshot, client: SnapshotClient) -> list[dict[str, object]]`.
- `ClientModelCatalogError(status_code, code)` giữ message generic, không giữ URL, secret hoặc upstream error.
- Đi theo assignments TEXT_TOOL → VISION → IMAGE → VIDEO rồi các policy hợp lệ đang bật của đúng Client.
  Policy dùng cùng kiểm tra cấu trúc/target với catalog aliases hiện hữu; mọi time window hợp lệ đều được discovery.
- Mở rộng subchain bằng `expand_template_chain`; bỏ occurrence tắt, leg tắt, provider không active hoặc thiếu.
  `iter_usable_credentials` quyết định credential availability, gồm cooldown và local auth-optional không có key.
- Dedupe source bằng provider ID, credential type và secret đã giải mã trong runtime. Cùng key ở nhiều leg chỉ listing một lần;
  key khác nhau vẫn listing riêng. Không dùng Client token và không decrypt secret trong công cụ phát triển.
- Giữ thứ tự nguồn và thứ tự ID upstream; khử trùng ID chính xác, phân biệt hoa/thường.
  Nối các alias enabled/valid của đúng Client bằng `iter_route_model_aliases`.
  Mỗi item có `id`, `object: model`, `created: 0`, `owned_by: nh-router`.
- Chạy đồng thời từng source distinct; hợp nhất kết quả hoàn thành theo thứ tự nguồn ban đầu, không theo thời gian hoàn thành.
- Không có nguồn khả dụng hoặc mọi source lỗi/hết deadline: trả aliases hợp lệ hoặc `[]` cho caller HTTP 200.
  Không fallback sang model ID cấu hình trên leg. `/v1/models`, `/v1beta/models` và `/v1beta/models/` dùng chung contract này;
  native CloudCode catalog giữ riêng.

## 3. Giới hạn và lỗi

- Thu thập nguồn và listing dùng chung deadline 30 giây với AnyIO cancel scope và task group.
  Checkpoint giữa các credential cho phép hủy trong lúc duyệt nguồn; decrypt đồng bộ không thể bị ngắt giữa một lời gọi.
- Reuse `list_upstream_models`: một GET mỗi source, SSRF pinning, auth builders, bounded body và giới hạn model hiện hữu.
- Lỗi HTTP/network/parse/decrypt hoặc timeout riêng chỉ loại source đó, không log lỗi/URL/secret upstream.
- Deadline tổng hủy task chưa xong, giữ kết quả đã hoàn thành và luôn nối aliases; caller vẫn trả HTTP 200.
- External cancellation truyền nguyên trạng sau khi task group đóng toàn bộ task con; không có task listing sống quá request.
- Lỗi nội bộ ngoài xử lý từng source vẫn được bọc generic 502 / `upstream_model_listing_failed`.
- Không retry, pagination, persistence, inference hoặc sửa quota/cooldown. Discovery không bảo đảm ID đã có routing leg.
- Dedupe secret chỉ sống trong bộ nhớ của lời gọi; không log, trả về hoặc lưu secret vào state dùng chung.

## 4. Verify và điều kiện dừng

Chạy từ `D:/Code/nh-router`:

```powershell
python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L4b_client_model_discovery.py
```

Dừng nếu cần đổi auth/interface hoặc ghi ngoài `atom.py` và `ATOM.md` trong vai Impl.
Test role sở hữu regression files; các assertion all-or-error/cancellation tuần tự của 0.9.45 cần được thay theo plan hiện hành.
Không gọi upstream thật để verify; chỉ receipt độc lập mới được đổi trạng thái hiện hành thành APPROVED.

## 5. Chưa làm / Chưa verify

- Contract 0.9.46 đã qua [Verify độc lập và Gate #2](../../../../docs/EVIDENCE.md) ngày 2026-12-30. Verify đạt 128 test (38 của atom này), Gate đạt 195 test, loại B10 do có thay đổi UI. Các receipt 0.9.45 tại mục 6–7 chỉ có giá trị lịch sử, không chứng minh best-effort.
- Chưa kiểm upstream live, DB live, secret live, refresh OAuth, thiết bị thật hoặc khả năng routing của từng ID.
- Không thay version, CHANGELOG hoặc ledger trong atom A; Coordinator sở hữu bước đồng bộ toàn thay đổi.

## 6. Bằng chứng lịch sử 0.9.45 — phiên A / W1 / Impl

Các receipt dưới đây kiểm contract tuần tự all-or-error đã bị thay thế, không phải kết quả của 0.9.46.

- `python -m pytest -q tests/atoms/test_L3_upstream_model_catalog.py`: exit 0, `3 passed in 2.56s`.
  File test Client mới chưa tồn tại tại thời điểm chọn test nên chưa chạy verify đầy đủ của atom.
- Self-check import/interface/AST: exit 0; `atom.py` có 99 dòng vật lý, dưới trần 250 dòng.
- Self-check runtime bằng fixture RAM và mock module: exit 0; kiểm Client isolation, cùng key chỉ một lần,
  union key khác nhau, aliases, lỗi generic 502, source timeout 502, tổng timeout 504 và cancellation cleanup.
  Decrypt/listing được mock; không dùng DB, secret hoặc upstream live.
- Đã dùng 9 batch công cụ; batch bổ sung dành cho trust-boundary/cancellation self-check theo waiver trong plan.
- Tại thời điểm Impl: SPECIFIED, chưa APPROVED; trạng thái lịch sử này được thay thế bởi receipt Verify mục 7.

## 7. Verify độc lập A lịch sử 0.9.45 — 2026-12-30

- Command lịch sử: `python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py`.
- Receipt được Coordinator bàn giao cho C: `30 passed in 3.20s`, exit 0 (27 tests mới + 3 tests helper hiện hữu); không cộng thêm run helper/Impl lịch sử. Status APPROVED, Verified At 2026-12-30 áp dụng cho kiểm chứng offline này.
- Nhận định SAI → ĐÚNG: model IDs không lấy từ mọi leg cấu hình; catalog upstream chỉ thuộc nguồn usable của Client đã auth, giữ aliases và không tự tạo routing leg.
- HTTP consumers có receipt B riêng: `76 passed in 32.93s`, exit 0; targeted E2E `6 passed in 17.23s`, exit 0. Không phải Gate toàn wave hoặc full suite.
- Chưa verify live upstream/Harness, OAuth refresh, thiết bị thật hoặc rollout/reload.

## 8. Receipt Impl 0.9.46 — 2026-12-30 (chưa Verify độc lập)

- Lệnh Verify tại mục 4 chạy đúng một lần: exit 1, `14 failed, 49 passed in 8.94s`.
  Các failure đều là assertion contract 0.9.45: 3 ca lỗi source đòi generic 502, 1 ca deadline đòi 504,
  1 ca cancellation đòi chỉ source đầu được chạy và 9 ca HTTP đòi 502/504 thay cho catalog HTTP 200.
  Ca cancellation vẫn nhận đúng loại cancellation và đóng request; assertion tuần tự không còn áp dụng khi chạy đồng thời.
- Assert self-check qua `python -B -` với fixture snapshot RAM và mock decrypt/listing: exit 0,
  `6 best-effort assert scenarios passed; synthetic RAM/mocks only`.
  Bao phủ lỗi trước/sau nguồn tốt, lỗi decrypt, source/model dedup, thứ tự hoàn thành đảo ngược,
  Client isolation/aliases, mọi nguồn lỗi có/không aliases, deadline giữ nguồn tốt đồng thời đóng nguồn treo,
  external cancellation đóng cả hai task con và lỗi nội bộ generic 502.
- Đây là self-check của Impl, không thay regression tests hoặc receipt Test/Verify độc lập; status ở bước Impl là SPECIFIED.
- Không truy cập DB/secret/upstream live, không restart server hoặc sửa tests/version/ledger/EVIDENCE.
