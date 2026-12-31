# INV-20261230-001 — Client model discovery 502 vì Muse local từ chối kết nối

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261230-001` |
| **Ngày điều tra** | `2026-12-30 05:20:36Z` (`12:20:36 +07:00`, mốc chốt bằng chứng) |
| **Agent / Session Ref** | Codex / `01a2c517-524e-7723-a7b3-fe7cfad9fb1e` |
| **Request chính** | Screenshot `GET /v1/models` trả 502; không có request ID trong ảnh |
| **Chuỗi liên quan** | Hai listing preview chẩn đoán; không có inference request của Client trong kết quả truy vấn 10 dòng gần nhất |
| **Session / Turn** | Không áp dụng cho GET discovery |
| **Client / Template / Leg / Provider** | `cli-uncen`; TEXT_TOOL/VISION → `tpl-uncen` / `A6TUP-3` / `prov-a6api-topup`; IMAGE → `tpl-image-gen` / `MUSE-1` / `prov-muse` |
| **Mã lỗi** | Client 502; Muse listing preview 500; `httpx.ConnectError: All connection attempts failed`; TCP `ConnectionRefusedError`, Windows 10061 |
| **Phiên bản Router lúc kiểm tra** | `0.9.45`, routing version `411`, catalog revision `23301` |
| **Phán quyết** | `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` (nguồn local không nhận kết nối) + `EXPECTED_ROUTING_BEHAVIOR` (all-or-error theo contract) |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Router đang chạy đúng `0.9.45` ở cả loopback và địa chỉ HTTPS Tailscale trong ảnh. Client `cli-uncen` được xác định bằng masked token, không đọc hoặc giải mã token. Catalog của Client bao gồm cả nguồn TEXT_TOOL/VISION A6 và nguồn IMAGE Muse.

A6 trả 197 model IDs qua listing helper thật. Muse được cấu hình `http://127.0.0.1:18610/v1`; TCP tới cổng 18610 trả connection refused 10061. Log runtime ghi `All connection attempts failed`. Vì discovery có contract all-or-error, một nguồn lỗi khiến toàn bộ GET trả generic 502 thay vì catalog thiếu nguồn. Không có bằng chứng cần vá source cho lỗi này.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Chạy tại máy đang chạy Router, không phải máy client từ xa:

```powershell
Set-Location 'D:/Code/nh-router'
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health'
Test-NetConnection -ComputerName '127.0.0.1' -Port 18610 -InformationLevel Quiet
```

Trong checkpoint này `/health` trả `status=ok`, version `0.9.45`; TCP Muse thất bại. Dừng chẩn đoán kết nối khi cổng vẫn đóng; không thử inference hay đọc/decrypt secret để thay thế.

Để đối chiếu catalog qua runtime hiện có, chỉ tạo preview RAM và GET listing; không start model-check job/inference:

```powershell
$catalogHealth = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health'
$catalogPreview = @{scope='leg_models'; source='live'; expected_version=$catalogHealth.routing_version; leg_id='MUSE-1'} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/model-checks/preview' -Headers @{Origin='http://127.0.0.1:8000'} -ContentType 'application/json' -Body $catalogPreview
```

Lệnh dùng cơ chế admin loopback/CSRF sẵn có. Không đổi xác thực nếu server yêu cầu admin token; dùng phiên quản trị hợp lệ. Nếu routing version đổi, lấy lại health, không bỏ kiểm tra revision. Preview thành công của A6 chỉ xác nhận helper listing; không thay thế một Fetch end-to-end bằng Client token.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

Đo ngày `2026-12-30`, trước mốc chốt `05:20:36Z`:

| Kiểm tra | Kết quả |
|---|---|
| `/health` loopback và HTTPS Tailscale trong ảnh | Cả hai HTTP 200, `0.9.45`, routing `411`, catalog `23301` |
| Preview listing `A6TUP-3` | HTTP 200, 197 model IDs, 1.175 giây |
| Preview listing `MUSE-1` | HTTP 500 generic, 2.282 giây |
| Runtime log lúc `05:19:21.400Z` | `http_control_support`: `All connection attempts failed`, stack `httpx` / `httpcore` kết nối upstream |
| TCP trực tiếp `127.0.0.1:18610` | `ConnectionRefusedError`, Windows 10061 |
| SELECT 10 inference requests gần nhất của `cli-uncen` | 0 dòng |

Không có inference/session/leg timeline để áp dụng so sánh ±5..10 hoặc tỷ lệ cache; discovery GET không có SSE/tap mode. Không suy inference thành công/thất bại từ các preview này. SQLite chỉ mở `mode=ro`, chỉ lấy Client masked token, assignments, chain, provider và credential metadata; không lấy secret plaintext.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

- `app/atoms/L3_protocol_bridge/client_model_catalog/atom.py`: duyệt tất cả loại assignment và policy của Client, mở rộng chain rồi gọi từng nguồn usable. Bất kỳ exception của nguồn đều trở thành safe `502 upstream_model_listing_failed`.
- `app/atoms/L3_protocol_bridge/upstream_model_catalog/atom.py`: dựng GET catalog qua `outbound_probe_and_pin`, thực hiện kết nối và đọc response có giới hạn. Không có response của Muse để parse vì TCP bị từ chối.
- `app/atoms/L4b_http/http_model_check_preview/atom.py`: đường chẩn đoán dùng cùng listing helper, để runtime hiện hữu xử lý credential; không inspect/decrypt secret trong công cụ điều tra. Preview chỉ sống trong RAM/TTL, không sửa DB hoặc catalog.
- OpenAI `/v1/models` và Gemini `/v1beta/models` cùng dùng owner `list_client_models`; rủi ro nguồn local offline áp dụng cho cả hai. Native CloudCode virtual catalog giữ contract riêng, không thuộc sự cố này.
- Không chạm `protocol-bridge`, inference routing, cache identity, Error Script, credential order/status hoặc SSE. `tap_mode=False/True` không được thực thi trong GET discovery và không bị thay đổi.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

- Chưa reload bản mới → Health ở cả hai địa chỉ đã là `0.9.45`; không cần restart Router để giải quyết một cổng upstream đang đóng.
- Chỉ có nguồn TEXT_TOOL mới ảnh hưởng Fetch của client coding → IMAGE cũng là assignment của Client và thuộc union theo contract hiện hành; Muse có thể khiến Fetch thất bại dù A6 listing tốt.
- Plan DONE / offline Gate PASS bảo đảm mọi live Fetch thành công → Gate chứng minh implementation theo fixtures/guards; availability của từng upstream vẫn là điều kiện vận hành độc lập.
- HTTP 500 từ preview chứng minh catalog A6 sai → Preview A6 trả 197 IDs; lỗi kết nối nằm ở Muse. Public discovery vẫn chuẩn hóa thành 502 theo contract khác với preview.

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Khuyến nghị làm ngay:** khởi động/khôi phục đúng dịch vụ hoặc tunnel Muse được cấu hình tại `127.0.0.1:18610` trên máy Router. Sau khi TCP nhận kết nối, thử Fetch lại trong Harness. Chưa xác định owner/launcher của dịch vụ đó nên không tự chạy tiến trình suy đoán.

**Tùy chọn cấu hình:** nếu Client `cli-uncen` không còn cần IMAGE, người quản trị có thể gỡ assignment IMAGE qua draft → validate → diff → commit hiện hữu. Đây là thay đổi chức năng, cần quyết định tường minh; điều tra này không tự áp dụng. Không tắt Muse hoặc đổi assignment chung cho Client khác.

**Giữ nguyên theo thiết kế:** all-or-error, Client scoping, generic errors, timeout và bounds. Không thêm fallback model leg toàn cục hoặc âm thầm bỏ nguồn lỗi. Mọi thay đổi sang partial-success cần contract/plan riêng. Không cần sửa source hoặc tăng version cho kết luận sự cố vận hành này; cache và cả hai tap mode giữ nguyên.

Đã thực hiện: đọc metadata read-only, hai runtime listing previews, health và TCP check, lưu hồ sơ/INDEX/CHANGELOG/EVIDENCE. Không start inference job, restart server, mở tunnel, đổi live config hoặc commit/push.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Cổng 18610 còn từ chối kết nối: dừng retry discovery; khôi phục owner dịch vụ trước.
- Nếu TCP đã nhận kết nối nhưng Muse catalog vẫn lỗi, mở lại điều tra bằng lỗi/response đã redaction; không dùng plaintext secret hoặc tắt SSRF/auth guards.
- Chỉ khi mọi nguồn catalog đều thành công mà Fetch vẫn 502 mới tiếp tục xem xét bug trong shared Client catalog/HTTP shape. Thu status, thời điểm và request ID nếu có.
- Không dùng screenshot 502 để kết luận lỗi inference/cache hay tự thay contract all-or-error.

## 8. Chưa làm / Chưa verify

- Chưa khôi phục dịch vụ/tunnel Muse, chưa đổi assignment hoặc live DB/config.
- Chưa Fetch end-to-end lại bằng Client token sau khi Muse hồi phục; không đọc/decrypt token hoặc key.
- Không có request ID/timestamp gốc của screenshot, nên không gán chắc screenshot cho preview mới; kết nối Muse đang lỗi được tái hiện độc lập.
- Chưa test Gemini end-to-end, native CloudCode/OAuth, máy/OS/browser khác; parity nhận định từ shared L3 path, không phải device test.
- Không chạy lại pytest/Vitest/full suite vì chỉ ghi tài liệu, không thay source/tests/runtime behavior. Các receipt Gate/build `0.9.45` trước đó giữ phạm vi offline riêng.


## 9. Correction hợp đồng 0.9.46 (2026-12-30)

Sections 1–8 giữ nguyên bằng chứng và kết luận theo contract `0.9.45` tại mốc `05:20:36Z`: A6 trả 197 IDs / 1.175 giây, Muse TCP refused 10061. Đây không phải phép đo lại trên `0.9.46`; không sửa các số liệu lịch sử thành kết quả rollout.

Nhận định SAI → ĐÚNG sau thay đổi yêu cầu: “phải giữ all-or-error / chưa cần sửa source” chỉ đúng với contract 0.9.45 lúc điều tra. [Plan best-effort 0.9.46](../../backend/CLIENT-MODELS-BEST-EFFORT-PLAN.md) thay phần đó: OpenAI/Gemini discovery chạy các nguồn độc lập đồng thời trong deadline tổng 30 giây; bỏ nguồn offline/network/HTTP/parse/decrypt lỗi hoặc chưa xong, giữ kết quả khỏe đã hoàn thành theo thứ tự nguồn, dedup rồi nối aliases Client. Mọi nguồn lỗi vẫn HTTP 200 aliases/empty; không source 502/504. Lỗi nội bộ bất ngờ vẫn safe `502 upstream_model_listing_failed`.

GET helper tách khỏi `_probe_slot` của POST sau khi hồi quy chứng minh source treo có thể chặn source khỏe cùng provider hoặc provider khác. Giữ validation, SSRF/auth, deadline/body/model bounds, cancellation cleanup và POST inference/probe. Auth/scoping, inference/cache/config/runtime và Native CloudCode virtual catalog riêng giữ nguyên; không sửa live assignment hoặc khởi động Muse/Router.

Receipt offline do Coordinator bàn giao ngày `2026-12-30`, cùng command:

```powershell
Set-Location 'D:/Code/nh-router'
python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L4b_client_model_discovery.py
```

- Final A Verify: `128 passed in 16.44s`, exit 0 (Client 38 / helper 6 / HTTP 84).
- R1 Verify: `128 passed in 17.21s`, exit 0; cùng phạm vi, không cộng hai run thành full suite.
- Điều kiện dừng mới: Gate 0.9.46 lỗi, lỗi auth/scoping, source treo chặn source khỏe hoặc task con sống quá request thì dừng release và báo Coordinator; không nới assertion hoặc đọc secret để vượt lỗi.
- [Gate #2 của 0.9.46](../../EVIDENCE.md) đạt 195 test ngày 2026-12-30. Chưa refetch Harness bằng Client token sau rollout, upstream/OAuth/native/devices live, server reload hoặc khôi phục Muse. Không có số đo availability/live mới.
