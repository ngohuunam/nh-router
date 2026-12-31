# ATOM: L4b_http/http_cloudcode_proxy

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_cloudcode_proxy.py
Verified At: 2026-12-30

## 1. Trách Nhiệm Nguyên Tử
Cung cấp FastAPI router cho CloudCode (`/v1internal:*`), AICode (`/v1alpha:*`, `/v1main:*`), Gemini Client-scoped discovery (`GET /v1beta/models` cùng trailing slash), và Gemini countTokens cục bộ.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `router`.
- `async GET /v1beta/models` và `/v1beta/models/` xác thực Client enabled bằng `authenticate_proxy_client` trước khi `await client_model_catalog.list_client_models(snapshot, client)` với cùng snapshot. Giữ Bearer, `x-api-key`, `x-goog-api-key`, query `?key=`; không chuyển Client token cho A.
- Trả `{"models": [{"name": "models/<ID>", "supportedGenerationMethods": ["generateContent", "streamGenerateContent", "countTokens"]}]}` theo thứ tự ID upstream/alias A trả về. Không lấy model/limit/displayName từ BYOM toàn cục; không quảng cáo phương thức chưa được router hỗ trợ.
- `POST /v1beta/models/{model:path}:countTokens` vẫn dùng `estimate_gemini_count_tokens` cục bộ, giữ auth và JSON guards cũ; discovery không gọi inference hay countTokens.
- Native `/v1internal:{action}`, `/v1internal/{rest:path}`, `/v1alpha:{action}`, `/v1alpha/{rest:path}`, `/v1main:{action}`, `/v1main/{rest:path}` giữ `_dispatch_google_upstream` và `is_aicode` cũ, không nối vào catalog A.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: none`, không import `sqlite3`, `<= 120` dòng (`Rule B1`, `B4`, `B6`).
- Discovery auth lỗi trả `401`/`403` trước A; permission denial trả `403 permission_denied`. Từ 0.9.46 A cho nguồn độc lập chạy đồng thời trong deadline tổng 30 giây, bỏ nguồn offline/network/HTTP/parse/decrypt lỗi hoặc chưa xong, giữ kết quả khỏe đã hoàn thành theo thứ tự nguồn/dedup rồi nối aliases. Tất cả nguồn lỗi vẫn HTTP 200 aliases/empty; không source 502/504. Chỉ lỗi nội bộ bất ngờ qua `ClientModelCatalogError` giữ safe `502 upstream_model_listing_failed`, message generic bằng `err_json_response`; không công khai URL/payload/secret. External cancellation đóng mọi task con trước khi truyền tiếp. GET helper tách `_probe_slot`, POST inference/probe giữ nguyên.
- Không thay inference routing, retry, cache identity, native auth/transport hoặc state ownership.

## 4. Kết Quả Kiểm Chứng

### 0.9.46 — best-effort (2026-12-30)

- Command chung từ `D:/Code/nh-router`:

```powershell
python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L4b_client_model_discovery.py
```

- Receipt do Coordinator bàn giao: final A Verify `128 passed in 16.44s`, exit 0 (Client 38 / helper 6 / HTTP 84); R1 Verify `128 passed in 17.21s`, exit 0. Đây là hai run cùng phạm vi, không cộng thành full suite; B metadata không tự chạy pytest.
- Bao phủ nguồn lỗi trước/sau nguồn khỏe, all-fail aliases/empty, decrypt, deadline, thứ tự nguồn, auth/isolation, cancellation cleanup và helper HTTP thật không bị nguồn treo giữ slot POST.
- Upstream/Harness/OAuth/native/devices live và server reload chưa verify; các receipt 0.9.45 bên dưới là lịch sử.

### Verify độc lập B — 0.9.45 (lịch sử 2026-12-30)

- Command B bên dưới, receipt được Coordinator bàn giao cho C: `76 passed in 32.93s`, exit 0 (33 HTTP cases mới + regression).
- Targeted E2E B: `6 passed in 17.23s`, exit 0; chỉ receipt phạm vi này, không cộng run lặp hoặc suy thành full suite.
- Status APPROVED, Verified At 2026-12-30 áp dụng cho offline A/B; Gate toàn wave và live upstream/Harness/OAuth/devices/reload chưa verify trong vai C.

### B / W1 / Impl — bằng chứng lịch sử 2026-12-30

Verify từ `D:/Code/nh-router`, sau khi vai Test đồng bộ discovery tests và fixtures:

```powershell
python -m pytest -q tests/atoms/test_L4b_client_model_discovery.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_L4b_http_cloudcode_proxy.py tests/integration/test_client_routing_policy.py tests/integration/test_studio_model_change.py tests/integration/test_app_main.py
```

Tại thời điểm Impl, discovery chưa APPROVED; kết quả phần Impl bên dưới chỉ là lịch sử, receipt Verify độc lập ở trên là trạng thái hiện hành.

Check Impl ngày 2026-12-30: compile/import/line assertions qua `python -B -`, exit 0; atom này `92` dòng vật lý (`http_proxy` `111`), đều dưới trần `120`. Cùng command (`3.27s`) chạy ASGI self-check với auth helper thật: `33` response cases trên OpenAI/Gemini, bốn token transports, hai Client, auth-before-listing và lỗi generic `502`/`504`, dùng listing/logger mock, không dùng DB/upstream thật. Không phải pytest. File `tests/atoms/test_L4b_client_model_discovery.py` chưa tồn tại nên chưa chạy verify B; `git diff --check` bốn file Owns exit 0.

### Kết quả lịch sử

- Command: `python.exe -m pytest -v tests/atoms/test_L4b_http_cloudcode_proxy.py tests/atoms/test_arch_guard.py`
- Passed: `1/1` (`test_L4b_http_cloudcode_proxy.py`)

## 5. Audit native CloudCode / Antigravity

- `cloudcode_catalog_injector.inject_byom_models_into_catalog` có mục đích riêng: `byom/<alias>`, thinking variants, slots `MODEL_PLACEHOLDER_M334..M365`, grouped models và `gemini-pro-orchestrator`; role flags được inject riêng cho experiments/AICode config. Giữ toàn bộ builder và dispatch native.
- Injector dùng `snapshot.resolve_antigravity_legs()`, không nhận Client; native virtual catalog hiện không có hợp đồng Client-scoped upstream union như hai endpoint discovery. Đây là giới hạn độc lập, không mở rộng scope/inference của B để thay nó.
- Sai trước thay đổi: Gemini discovery thường dùng `build_gemini_models_list(snapshot)` chỉ từ Antigravity legs. Đúng: hai route GET Gemini thường dùng catalog A của Client; builder native vẫn ở atom cũ.
- Audit tĩnh giới hạn tại handler và injector trong Reads B; chưa xác nhận native upstream client, OAuth hay interoperability live. Không có nhu cầu compatibility buộc sửa ngoài Owns từ thay đổi hai GET hiện tại.

## 6. Chưa làm / Chưa verify

- Receipt 0.9.46 A/R1 có tại §4; [Gate #2 của 0.9.46](../../../../docs/EVIDENCE.md) đạt 195 test ngày 2026-12-30, loại B10 do có thay đổi UI. Verify B 0.9.45 giữ nguyên trong phần lịch sử; không dùng số PASS cũ thay Gate mới.
- Không kiểm native/OAuth/real upstream/Harness live, countTokens trên thiết bị thật hoặc server reload/deploy.
- Dừng nếu cần đổi API A, native compatibility hoặc ghi ngoài bốn file B. Version/docs release/ledger thuộc vai khác.
