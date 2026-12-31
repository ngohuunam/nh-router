# Điều phối Client — 0.9.0

Client giữ endpoint và token hiện tại, còn Router chọn dây theo model alias hoặc khung giờ hằng ngày. Assignment hiện có là dây mặc định cho từng loại `TEXT_TOOL`, `VISION`, `IMAGE`, `VIDEO`.

## Cách dùng

1. Tạo các dây trong Studio và gán dây mặc định tại Clients.
2. Bấm **Điều phối** trong hàng client, chọn loại request và thêm quy tắc.
3. Chọn dây đích; nhập alias như `route-fast`, `route-night`, hoặc khung giờ như `22:00–06:00`, UTC+7.
4. **Lưu vào bản nháp**, kiểm tra diff/mô phỏng rồi **Áp dụng** ở Clients.
5. Ở ứng dụng client, giữ nguyên provider/base URL/API key và chọn `route-fast` trong ô model để dùng dây đó. `/v1/models` bổ sung aliases được bật của chính client đã xác thực, khử trùng cùng catalog upstream theo Client (xem mục discovery bên dưới).

Ví dụ: client dùng dây Chuẩn mặc định; lịch `22:00–06:00` chọn dây Đêm; alias `route-premium` chọn dây Cao cấp vào mọi thời điểm. Nếu model không khớp alias, lịch được xét; không khớp lịch thì dùng Chuẩn. Chuyển dây được quyết định lúc nhận request mới; request đang chạy giữ snapshot cũ.

## Model discovery theo Client (0.9.46)

GET `/v1/models`, `/v1beta/models` và `/v1beta/models/` xác thực Client enabled trước mọi truy cập upstream; Client token không được chuyển upstream. Catalog là ordered union từ provider/credential usable của dây mặc định TEXT_TOOL/VISION/IMAGE/VIDEO và policy enabled/valid của đúng Client (mọi khung giờ hợp lệ), mở rộng cả subchain. Bỏ occurrence/leg tắt, provider không active và key không usable. Local auth-optional giữ no-key behavior. Cùng source provider/key chỉ listing một lần dù nằm ở nhiều leg; key khác vẫn riêng. Khử trùng ID chính xác rồi giữ các alias enabled/valid của Client.

Các nguồn chạy độc lập đồng thời trong deadline tổng 30 giây; bỏ nguồn offline/network/HTTP/parse/decrypt lỗi. Hết deadline hủy nguồn chưa xong, giữ kết quả khỏe đã hoàn thành theo thứ tự nguồn ban đầu, khử trùng ID rồi nối aliases. Không có nguồn hoặc tất cả nguồn lỗi vẫn HTTP 200 aliases/empty; không fallback model ID của leg toàn cục và không source 502/504. Lỗi nội bộ bất ngờ vẫn safe `502 upstream_model_listing_failed`, không công khai URL/payload/secret. External cancellation đóng mọi task con trước khi truyền ra ngoài. GET helper không dùng `_probe_slot` của POST inference/model-check; giữ validation, SSRF/auth, deadline/body/model bounds và interface. Không retry/pagination/cache/persist hay thay đổi config/runtime. Upstream IDs không tự tạo routing leg: inference tiếp tục dùng model leg đã cấu hình, cache/retry không đổi. Native CloudCode virtual catalog giữ mục đích riêng, hiện chưa Client-scoped; đã audit code, chưa live.

Nhận định SAI → ĐÚNG: all-or-error 0.9.45 làm một nguồn Muse offline phá Fetch dù A6 khỏe; 0.9.46 bỏ riêng nguồn lỗi. GET listing dùng chung slot POST từng khiến nguồn treo chặn nguồn khỏe; nay độc lập. Hai định dạng discovery vẫn lấy chung catalog theo Client đã auth, không phải toàn bộ model leg toàn repo/riêng Antigravity. Dừng nếu cần nới scope sang native/inference hoặc nếu verify lỗi. Chưa verify live upstream, OAuth, Harness, thiết bị thật và rollout.

Verify offline từ repo root:

```powershell
Set-Location 'D:/Code/nh-router'
python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L4b_client_model_discovery.py
```

Receipt được Coordinator bàn giao ngày 2026-12-30: final A Verify `128 passed in 16.44s`, exit 0 (Client 38 / helper 6 / HTTP 84); R1 Verify cùng lệnh `128 passed in 17.21s`, exit 0. Không cộng hai run trùng thành full-suite count. [Gate #2 của 0.9.46](../EVIDENCE.md) đạt 195 test, loại B10 do có thay đổi UI. Chi tiết [CHANGELOG 0.9.46](../../CHANGELOG.md#0946--2026-12-30).

## Hợp đồng dữ liệu và thứ tự

`client_route_policies` có dạng `client_id → request_type → list[rule]`:

```json
{
  "cli-example": {
    "TEXT_TOOL": [
      {"template_id":"tpl-premium","model_aliases":["route-premium"],"time_windows":[],"priority":10,"enabled":true},
      {"template_id":"tpl-night","model_aliases":[],"time_windows":[{"start_hour":22,"end_hour":6,"tz_offset":7,"mode":"allow"}],"priority":0,"enabled":true}
    ]
  }
}
```

- Xét alias khớp chính xác sau chuẩn hóa hoa/thường và khoảng trắng bao quanh model request, rồi lịch, cuối cùng assignment. Alias khai báo phải không rỗng, không có khoảng trắng đầu/cuối và không trùng sau chuẩn hóa trong cùng client/type; khoảng trắng bên trong được giữ.
- Alias và lịch trong cùng quy tắc là hai cách chọn độc lập: alias khớp vẫn chọn dây ngoài khung giờ. Alias không khớp có thể chọn quy tắc qua lịch.
- `priority` là số nguyên không âm, số lớn trước; hòa giữ thứ tự danh sách. Quy tắc tắt hoặc đích không tồn tại không được chọn ở runtime. Validator từ chối đích không tồn tại kể cả rule tắt.
- Mỗi slot có policy cần assignment nền hợp lệ. Không có assignment trả 422 trước khi xét policy; client tắt trả 403. `policies: []` xóa policy của slot và cho phép dọn cả khi assignment đã thiếu.
- Giờ có dạng số thập phân (`22.5` là 22:30), bắt đầu thuộc `[0,24)`, kết thúc thuộc `[0,24]`, không bằng nhau; đầu gồm, cuối loại trừ. Khoảng qua nửa đêm hợp lệ, độ lệch UTC từ -12 đến +14, mặc định +7. `allow` chọn dây khi khớp; `block` bỏ quy tắc trong khoảng đó rồi xét quy tắc sau. Ngoài mọi khoảng không chọn quy tắc. Không hỗ trợ ngày trong tuần hoặc múi giờ DST trong phiên bản này.
- Alias chọn toàn dây, giữ thứ tự sau mở rộng hook/sub-chain; model gửi upstream lấy từ leg. Nếu được bật, vai trò Antigravity `gemini-pro-orchestrator` vẫn được ưu tiên trong dây đã chọn. Lịch và assignment giữ hành vi ưu tiên model hiện có.

## CLI và API

```powershell
nhctl draft create --json
nhctl draft route-policy <draft_id> --client cli-example --type TEXT_TOOL --policies-json '[{"template_id":"tpl-night","model_aliases":["route-night"],"time_windows":[],"priority":0,"enabled":true}]' --json
nhctl draft simulate <draft_id> --client cli-example --type TEXT_TOOL --model route-night --at-utc 1797526800 --json
nhctl draft validate <draft_id> --json
nhctl draft diff <draft_id> --json
nhctl draft commit <draft_id> --base-version <version> --revision <draft_revision> --json
```

Generic `POST /api/routing/drafts/{draft_id}/ops` dùng body:

```json
{"tool":"set_route_policy","args":{"client_id":"cli-example","request_type":"TEXT_TOOL","policies":[]}}
```

Thao tác thay cả danh sách của một slot, không ghi live trực tiếp. Quyền `assign_template`, quyền sở hữu draft và kiểm tra CSRF/Origin hiện hữu vẫn bắt buộc. CLI và HTTP mô phỏng nhận `at_utc` là số giây UTC epoch hữu hạn; HTTP dùng cùng selector với runtime. Không thêm vào map 22 tool assistant cố định.

## Lưu trữ và giới hạn phiên

Policy nằm trong routing metadata, bản nháp, phiên bản và RAM snapshot bất biến; commit cùng transaction với routing. Undo phiên bản cũ chưa có policy khôi phục `{}`. Client xóa thì policy live bị dọn; nonce identity bất biến ngăn draft/undo lịch sử gắn policy cũ vào client mới trùng ID. Không công khai identity qua read model API.

Xóa dây bị chặn nếu policy còn tham chiếu (kể cả rule tắt). Xóa/đổi policy trước hoặc stage xóa client phù hợp. Xóa client giữ nguyên log và lịch sử phiên bản.

Đổi dây có thể đổi provider/model và giảm prompt cache. Các guard Responses về issuer/ciphertext/lịch sử vẫn quyết định có thể tiếp tục trên nguồn mới hay không; chính sách điều phối không cho phép gửi ciphertext sang nguồn khác, không bỏ lịch sử, không bổ sung retry ngầm hoặc đổi Error Script. Các gate của leg, key và giới hạn vẫn được thực thi sau khi chọn dây.

## Kiểm chứng

Kiểm thử dùng SQLite tạm, ASGI và MockTransport: policy runtime/snapshot, draft/validate/diff, commit/undo và ID reuse, CLI/HTTP với thời điểm giả lập, discovery theo client và request bốn giao thức. Kết quả cụ thể của bản phát hành ghi tại [CHANGELOG](../../CHANGELOG.md#090--2026-12-17). Không dùng thử nghiệm này làm bằng chứng đã rollout tiến trình live hoặc upstream thật.

### Modern Web Guidance

Đã tra cứu các guide `dialog`, `forms`, `accessibility`, `css-layout` và `responsive-design`. Editor dùng các component có sẵn: modal `<dialog>` gốc, form có tên truy cập, nhóm `fieldset/legend`, nhãn/hint của control và vùng lỗi nhận focus khi lưu sai. Biểu mẫu một cột, phần thân cuộn độc lập, chân hộp thoại giữ thao tác lưu/hủy; cập nhật danh sách/SSE không thay nội dung đang sửa.

Chromium headless với bundle production và API giả lập đạt 4/4 cấu hình `1440×900` / `390×900`, sáng/tối. Đã kiểm mở nút trong bảng, nhập alias/lịch qua nửa đêm, đổi slot không mất dữ liệu, lưu đúng một op và mở lại, focus trong modal, Tab và Esc. Dialog rộng lần lượt `720px` / `358px`; phần thân `scrollWidth == clientWidth` (`678px` / `316px`), không có lỗi JavaScript. Chưa kiểm screen reader, cảm ứng thật hoặc Safari/Firefox.

Bundle đang phục vụ đã có `0.9.0`; backend live còn `0.8.38` tại lần kiểm tra, nên chưa xác nhận tính năng chạy trên tiến trình live. Khởi động lại backend rồi tải lại Web để đồng bộ trước khi dùng **Lưu vào bản nháp**.
