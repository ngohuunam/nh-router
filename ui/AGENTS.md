# AGENTS.md — `ui/` — Chỉ dẫn bắt đầu mỗi phiên làm việc UI (AI Agent)

**Hiện hành `0.9.46` (2026-12-30).** GET `/v1/models` và `/v1beta/models` (cùng trailing slash Gemini) auth Client trước rồi lấy ordered union upstream từ provider/key usable của dây mặc định và policy enabled/valid, gồm subchain; dedup nguồn/ID, giữ aliases của Client, không fallback model leg toàn cục. Các nguồn độc lập chạy đồng thời trong deadline tổng 30 giây: bỏ source offline/network/HTTP/parse/decrypt lỗi hoặc chưa xong khi hết hạn, giữ kết quả khỏe đã hoàn thành theo thứ tự nguồn. Tất cả nguồn lỗi vẫn HTTP 200 aliases/empty; không source 502/504, chỉ lỗi nội bộ bất ngờ giữ safe `502 upstream_model_listing_failed`. GET listing không dùng `_probe_slot`; POST inference/probe giữ nguyên. ID upstream không tự tạo routing leg; auth/inference/cache/retry/config/runtime giữ nguyên. Native CloudCode giữ virtual catalog riêng, hiện chưa Client-scoped; đã audit code, chưa live/OAuth/devices. Hợp đồng, lệnh copy-paste, nhận định SAI → ĐÚNG và điều kiện dừng: [SPEC §2.1](../SPEC.md#21-model-discovery-theo-client-0946-2026-12-30).

**Bản trước `0.9.44` (2026-12-26).** Providers → Thay câu prompt (JSON) hỗ trợ boolean tùy chọn `deduplicate` trên từng rule. Hint ghi rõ `true` giữ một bản đích/xóa bản cũ và trùng; mặc định tắt. Form giữ JSON qua PATCH; backend xác thực strict bool và áp dụng trên toàn scope ở payload wire sau dịch giao thức. Thay system prompt có thể làm miss cache; chưa kiểm upstream live.

**Bản trước `0.9.43` (2026-12-26).** Providers: mỗi thẻ credential có tay nắm kéo dọc, nút lên/xuống (vô hiệu ở biên hoặc khi đang lưu) và công tắc native `role="switch"` cho API key; tất cả credential kể cả OAuth đều đổi được thứ tự, chỉ API key có công tắc. Reorder gọi `POST /api/legs/{leg_id}/keys/reorder`, toggle gọi PATCH key; UI lạc quan, tuần tự hóa bằng busy, hoàn tác và tải lại catalog khi lỗi. Không đổi định tuyến/cache, giữ Kích hoạt lại, P12 và các màn hình khác.

### Modern Web Guidance — Hint JSON prompt replacement 0.9.44

Helper text trong `nh-form-field` nêu hành vi opt-in và hệ quả của `deduplicate: true`; placeholder vẫn là ví dụ JSON ngắn. Hint hiện hữu của field tiếp tục cung cấp mô tả gắn với control, không phụ thuộc placeholder để truyền trạng thái mặc định. Kiểm chứng: test `screens.test.ts` xác nhận hint, đọc JSON đã lưu và PATCH giữ `deduplicate: true`; chưa kiểm screen reader thật.

### Modern Web Guidance — Sắp xếp và bật/tắt key 0.9.43

- Mỗi credential là một hàng trong danh sách ngữ nghĩa (`role="list"` / `role="listitem"`), tay nắm là `<button>` thật trong Light DOM có `aria-label` "Kéo sắp xếp key …"; bàn phím dùng nút lên/xuống có nhãn đầy đủ, không phụ thuộc kéo thả. Công tắc là `<input type="checkbox" role="switch">` bọc trong `<label>`, có focus-visible trên track, trạng thái xong báo bằng toast hiện hữu; khi bận toàn bộ nút và công tắc bị khóa. Kéo dùng pointer capture, marker trước/sau, hủy bằng Escape và dọn listener khi rời màn hình. Vùng chạm coarse 44px; reduced-motion và forced-colors được xử lý.
- Thay đổi lạc quan giữ đúng thứ tự gọi ngay, API trả danh sách chuẩn hóa thì dùng kết quả đó; lỗi khôi phục thứ tự/trạng thái trước, hiện toast lỗi rồi tải lại catalog để đồng bộ server. Không gọi API khi ở biên, khi bận hoặc khi thả về đúng vị trí cũ.
- Kiểm chứng: Vitest **63 files / 350 tests PASS** (5 test mới cho Providers); `npm run build` **236 modules**, bundle `0.9.43`; Chromium production **4/4** cấu hình (1440px sáng/tối, 1024px sáng, 390px sáng): toggle bật/tắt qua PATCH, nút lên/xuống, kéo thả, marker và cleanup, rollback khi reorder lỗi 500, không tràn ngang, không lỗi console ngoài 500 cố ý của mock; mobile control đo được 44px. Ảnh/kết quả: `artifacts/provider-key-order-qa/`. Chưa kiểm screen reader thật, thiết bị cảm ứng thật hoặc backend live; chưa restart backend.

**Bản trước `0.9.42` (2026-12-25).** Clients cho phép **Không dùng** từng loại tùy chọn `VISION` / `IMAGE` / `VIDEO`, bỏ cảnh báo thiếu dây có chủ đích ở Clients/Studio mà không xóa assignment hay miễn HTTP 422; bảng Clients gọn hơn, bỏ token/24h khỏi hàng, cuộn trong vùng riêng và giữ header + cột Client dính. Kế thừa quản lý cảnh báo toast 0.9.41, P12 portable backup, kiểm tra model/dây và P10 Sao lưu.

### Modern Web Guidance — Miễn cảnh báo theo Client và bảng Clients gọn 0.9.42

- Kiểm soát có nhãn rõ: native option **Không dùng** chỉ có ở loại tùy chọn chưa gán; loại đã gán template không có. Chọn **Không dùng** lưu ngay qua PATCH có xác nhận `role="status"` (toast hiện hữu), không xóa draft assignment; các PATCH liên tiếp trên cùng client được tuần tự hóa để không mất miễn trước đó. Khi gán template lại, waiver được gỡ trước rồi mới ghi draft; lỗi khôi phục giá trị ô. Miễn cảnh báo chỉ áp dụng cho giao diện, runtime vẫn fail-closed 422.
- Bảng dùng vùng cuộn riêng có thể focus bằng bàn phím, sticky `thead` và cột định danh Client để không mất ngữ cảnh khi cuộn ngang; cột Client có tooltip tên đầy đủ. Không thêm màu-only signal; nút Chi tiết dùng `nh-button` ghost nhỏ. Coarse target vẫn theo component nút/switch hiện hữu; chưa kiểm screen reader/thiết bị cảm ứng thật.
- Kiểm chứng: Vitest **62 files / 345 tests PASS**; `npm run build` **236 modules**, bundle `0.9.42`; backend CRUD/draft/HTTP/arch guard và design spec (trừ B10) **66 passed, 1 deselected**. Chromium production **4/4** cấu hình (1440px sáng/tối, 1024px sáng, 390px sáng): không lỗi console, không tràn body; desktop đủ cột không cuộn ngang; 1024/390 cuộn ngang được tới cột cuối, sticky header/cột Client giữ vị trí cả hai chiều; ẩn cảnh báo và hint khi miễn nhưng assignment đã có vẫn giữ. Ảnh/kết quả: `artifacts/clients-waiver-qa/`. Chưa restart backend live.

### Modern Web Guidance — Quản lý cảnh báo toast 0.9.41

Dùng `nh-dialog` gốc (Escape, lớp nền, trả focus), label bọc checkbox và `role="switch"` cho công tắc nhóm, `aria-expanded`/`aria-controls` cho nút mở rộng, `role="status"` cho phản hồi thao tác; nút topbar có `aria-label` và giữ label-in-name. Vùng chạm coarse 44px, tiêu đề dài wrap, danh sách cuộn trong dialog, tôn trọng `prefers-reduced-motion`. Kiểm chứng: Vitest **61 files / 339 tests PASS**, `npm run build` **236 modules**, design/version **15 passed**, bundle `0.9.41`. Chưa kiểm trình duyệt thủ công/screen reader/thiết bị thật trong phiên này (headless Edge treo, đã dừng tiến trình QA).

**Bản trước `0.9.15` (2026-12-22).** Model chọn trong Inspector đi vào draft, diff và mô phỏng; chỉ **Áp dụng** mới đổi model upstream. Kiểm tra model vẫn inline, không toast trùng lặp; mobile giữ dock/drawer và desktop giữ cột Inspector 312px.

**Bản trước `0.9.14` (2026-12-22).** Kiểm tra model trong Leg Inspector hiển thị kết quả ngay trong panel, không phát toast trùng lặp; Routing Studio mobile giữ dock/drawer Inspector với bộ chọn nhanh Dây/Leg, backdrop, vùng cuộn riêng, đóng bằng ×/Escape/chạm nền và trả focus về dock. Desktop giữ cột Inspector 312px; không đổi API định tuyến.

### Modern Web Guidance — Chọn model và draft Routing Studio 0.9.15

Giữ lựa chọn model trong draft cho tới khi người dùng bấm **Áp dụng**; cập nhật nội dung đang chọn và mô phỏng nhất quán, không tự commit routing live khi chọn. Forms guidance: thay đổi lựa chọn chỉ ghi draft, không tự áp dụng routing live; state kết quả cần thông báo ngữ nghĩa và validation ở backend. Kiểm chứng: backend/integration/B1–B9/design-version **76 passed, 1 deselected**, Vitest **55 files / 302 tests PASS**, build **227 modules PASS**, version **0.9.15**. Regression kiểm tra diff/preview, HTTP payload trước/sau commit và undo catalog/snapshot; model fake, không gọi provider thật. Không restart backend; chưa kiểm luồng đổi model trên process live.

### Modern Web Guidance — Kiểm tra model inline 0.9.14

Giữ phản hồi tại nơi thao tác, không dùng toast bổ sung cho kết quả đã hiện trong Inspector; giữ live region `aria-live="polite"`, trạng thái đang chạy và khóa nút chống gửi trùng. Vitest **55 files / 302 tests PASS**, build **227 modules PASS**, design/version **15 passed**. Chromium production **4/4 cấu hình** desktop 1440px/mobile 390px × sáng/tối: thành công, lỗi model, HTTP và mạng đều hiện inline, **16/16 kết quả, 0 toast**, không lỗi JavaScript/tràn ngang hoặc request ghi ngoài dự kiến. Kiểm tra model được mock, không gọi upstream thật. Bằng chứng: `artifacts/model-check-inline-qa/`. Không restart backend; chưa kiểm screen reader/thiết bị cảm ứng thật.

### Modern Web Guidance — Inspector mobile 0.9.13

Đã đối chiếu layout co giãn, select/button có nhãn, vùng chạm tối thiểu 44px, focus khi mở/đóng, giữ Tab trong drawer và reduced-motion. `npx vitest run`: **55 files / 300 tests PASS**; `npm run build`: **227 modules PASS**, bundle `0.9.13`; `python -m pytest tests/test_design_spec.py -q`: **15 passed**. Chromium production **6/6 cấu hình PASS**: mobile 390px sáng/tối, 360px tối, 320px sáng; desktop 1440px sáng/tối. Kiểm đổi Dây/Leg trong drawer, cuộn riêng/khóa nền, ×/Escape/backdrop, trả focus, nút Chẩn đoán và select Dây không tràn, desktop giữ panel 312px; không lỗi JavaScript/tràn ngang hoặc request ghi API. Regression bổ sung xác nhận leg dùng chung vẫn hiện đúng dây đang chọn và select Leg đồng bộ khi đổi dây liên tiếp. Script, ảnh và số đo tại `artifacts/inspector-mobile-dock-qa/`. Backend live vẫn `0.9.11`, UI hiển thị cảnh báo lệch với `0.9.13`; không restart backend. Chưa kiểm thiết bị cảm ứng thật, screen reader thật hoặc forced-colors; chưa đánh dấu nghiệm thu accessibility đầy đủ.

**Bản trước `0.9.12` (2026-12-21).** Model picker trong form Leg và Routing Studio Inspector nạp mới danh sách từ provider API mỗi lần mở, không lấy từ cấu hình model của người dùng.

**Bản trước `0.9.11` (2026-12-21).** Model picker trong form Leg nạp mới danh sách từ provider API mỗi lần mở, không lấy từ cấu hình model của người dùng.

**Bản trước `0.9.10` (2026-12-21).** Đồng bộ version Web với thay đổi launcher `nhctl flying-logs`; không đổi mã giao diện.

**Bản trước `0.9.9` (2026-12-21).** Routing Studio Inspector bỏ hai dòng gợi ý dưới switch phạm vi để gọn giao diện; giữ nguyên nhãn và hành vi. Kế thừa bố cục tab Cổng / Giới hạn / Chẩn đoán của `0.9.8`.

### Modern Web Guidance — Error Script dir-3 và xóa kịch bản 0.9.6

Đã đối chiếu biểu mẫu, vùng chạm pointer coarse và kiểm soát trạng thái: native select/input/button có nhãn; xóa chỉ bật cho bản đã lưu khi host có `remove`; xác nhận `role="group"` ngay trong panel, `Giữ lại` không đổi dữ liệu, xác nhận gỡ tên khỏi thư viện nhưng giữ draft và không đóng dialog. Đổi preset/bản lưu khi có sửa dở phải xác nhận, lỗi cũ không dính sang bản mới. Nguồn ở `nh-ui` (`error-script-dialog`: `ScriptLibraryPanel` tách file riêng, API `presetLibrary.remove?`); Router chỉ cập nhật vendor/compatibility test/state. Kiểm chứng 2026-12-20: `nh-ui` `35 files / 160 tests` PASS, pack + cài lại vendor, Router build `227 modules`; Router UI `54 files / 289 tests` PASS (một ca timing `client-route-policy.test.ts:65` flake ở lượt full đầu, chạy riêng `6/6` PASS; chạy lại toàn bộ PASS `54 files / 289 tests`), design/version `15 passed`; Playwright Chromium production 4/4 cấu hình desktop `1440×1100` / mobile `390×844` × sáng/tối: lưu/mặc định/trùng tên, Giữ lại/Mở kịch bản khi draft bẩn, xóa Giữ lại/Xóa khỏi thư viện; không lỗi JavaScript/tràn ngang, không request ghi API, mobile control đo được `44px`. Ảnh/log/script: `artifacts/error-script-panel-dir3-qa/`. Chưa kiểm screen reader thật/forced-colors; editor cũ còn nợ trần dòng nên giữ `TESTED`.

**Bản trước `0.9.2` (2026-12-20).** [Thẻ leg](../docs/design/UI-SPEC.md#10-trang-routing-studio): chip năng lực (TEXT/TOOL/VISION/IMAGE/VIDEO) đổi từ chữ sang icon `nh-popover` tooltip; notice cooldown/tạm dừng/cổng chặn/lỗi cũng thành icon + tooltip, giữ `aria-label` đầy đủ; số liệu 24h của leg active vẫn là chữ. Nguồn nằm ở `nh-ui` (`packages/router-ui/src/components/leg-card`), router chỉ giữ compatibility entry và vendor tgz.

**Bản trước `0.9.1` (2026-12-19).** [Routing Studio](../docs/design/UI-SPEC.md#10-trang-routing-studio) tìm kiếm leg/dây/provider/model, chỉ mở lane được chọn, ghim và sắp xếp lane; dây fallback dùng lưới compact và mọi chỉnh sửa thứ tự dùng draft hiện có.

### Modern Web Guidance — Thư viện Error Script 0.9.5

Native input/select/button có label và role=status; flex-wrap, mobile pointer coarse cao 44px. Router `54 files / 288 tests`, build `227 modules`, design/version `15 passed`; thư viện `35 files / 159 tests` PASS. Chromium production kiểm 4/4 cấu hình desktop/mobile 390px × sáng/tối: lưu/nạp tên, báo trùng, mặc định cho + Leg, giữ sau reload, Tab và Hủy; không tràn ngang/lỗi JavaScript, không ghi catalog/draft. Ảnh và biên nhận tại `artifacts/error-script-library-qa/`. Chưa kiểm screen reader/forced-colors; editor cũ còn nợ trần dòng nên phần mở rộng giữ TESTED.

### Modern Web Guidance — Thẻ leg 0.9.2

Đã đối chiếu button icon-only + tooltip: `nh-popover` giữ `aria-label` mô tả đầy đủ, trigger là `<button>` thật trong Light DOM, chip/notice không thêm vào thứ tự tab ngoài cần thiết của `nh-popover`. Kiểm chứng 2026-12-20: Vitest `nh-leg-card` 4 ca và toàn bộ router UI `52 files / 282 tests` PASS; `npm run build` `225 modules`; Playwright Chromium trên bundle production (Studio thật `111` thẻ leg + dựng thêm thẻ cooldown/cổng chặn): hover/focus mở tooltip, mobile `390px` vùng chạm `44×44`, không tràn ngang, không lỗi console. Ảnh/log ở `artifacts/leg-card-icon-qa/`. Chưa kiểm screen reader thật và `forced-colors`.

### Modern Web Guidance — Routing Studio 0.9.1

Kiểm thử tự động và Chromium: đang hoàn tất. Đặc tả đã cập nhật theo hướng A đã được người dùng chọn; không đổi API định tuyến.

### Modern Web Guidance — Điều phối 0.9.0

Đã đối chiếu dialog/form/accessibility/layout và kiểm Chromium production ở desktop/mobile `390px`, sáng/tối, Tab/Esc, mở từ bảng, đổi slot, lưu/mở lại. `50 files / 267 tests` PASS, build `223 modules`; không lỗi JavaScript hoặc tràn ngang trong 4 cấu hình. [Chi tiết và giới hạn kiểm chứng](../docs/backend/CLIENT-ROUTE-POLICY.md#modern-web-guidance). Bundle `0.9.0` đã được phục vụ nhưng backend live còn `0.8.38`, cần restart trước khi dùng API mới.

**Phiên bản hiện hành `0.8.38` (2026-12-16).** Web đồng bộ phiên bản với [HTTP403 client_not_allowed theo Error Script](../CHANGELOG.md#0838--2026-12-16). Chỉ đồng bộ package/lockfile và rebuild `ui/dist/`; giữ nguyên mã giao diện.

**Bản trước `0.8.37` (2026-12-16).** Web đồng bộ phiên bản với [bản vá gateway concurrency theo Error Script](../CHANGELOG.md#0837--2026-12-16). Chỉ đồng bộ package/lockfile và rebuild `ui/dist/`; giữ nguyên mã giao diện.

**Bản trước `0.8.36` (2026-12-16).** Web đồng bộ phiên bản với [mặc định bộ đệm 256 MiB](../CHANGELOG.md#0836--2026-12-16). Chỉ đồng bộ package/lockfile và rebuild `ui/dist/`; giá trị xem trước lấy từ backend dùng chung `DEFAULT_BUFFER_MAX_BYTES`.

**Bản trước `0.8.35` (2026-12-16).** Web đồng bộ phiên bản với [bản vá SSE HTTP/2](../CHANGELOG.md#0835--2026-12-16). Chỉ đồng bộ package/lockfile và rebuild `ui/dist/`; giữ nguyên mã giao diện.

**Bản trước `0.8.34` (2026-12-16).** Web đồng bộ phiên bản với [bản vá HTTP 404/405 theo Error Script](../CHANGELOG.md#0834--2026-12-16). Chỉ đồng bộ package/lockfile và rebuild `ui/dist/`; giữ nguyên mã giao diện.

**Bản trước `0.8.33` (2026-12-16).** Web đồng bộ phiên bản với [bản vá lỗi từ chối cold-resume](../CHANGELOG.md#0833--2026-12-16). Giữ nguyên mã giao diện; chỉ đồng bộ package/lockfile và rebuild `ui/dist/`.

**Bản trước `0.8.32` (2026-12-16).** Web đồng bộ phiên bản với [bản vá replay fallback](../CHANGELOG.md#0832--2026-12-16). Giữ nguyên mã giao diện; chỉ bump `ui/package.json` và rebuild `ui/dist/`.

**Bản trước `0.8.31` (2026-12-16).** Web đồng bộ phiên bản với [bản vá VERIFY BUG-06](../CHANGELOG.md#0830--2026-12-16). Giữ nguyên mã giao diện.

**Bản trước `0.8.29` (2026-12-15).** Web đồng bộ phiên bản với [bản vá BUG-10](../CHANGELOG.md#0829--2026-12-15). Giữ nguyên mã giao diện.

**Bản trước `0.8.28` (2026-12-15).** [BUG-09](../CHANGELOG.md#0828--2026-12-15). Giữ nguyên mã giao diện.

**Bản trước `0.8.27` (2026-12-15).** Web đồng bộ phiên bản với [bản vá BUG-08](../CHANGELOG.md#0827--2026-12-15). Giữ nguyên mã giao diện.

**Bản trước `0.8.26` (2026-12-15).** Web đồng bộ phiên bản với [bản vá BUG-07](../CHANGELOG.md#0826--2026-12-15). Giữ nguyên mã giao diện.

**Bản trước `0.8.25` (2026-12-15).** Logs áp dụng payload SSE `request_logged` trực tiếp (bundle đầy đủ có `tags`/`limit_usage`); API chỉ còn resync khi kết nối lại và đối soát định kỳ.

**Bản trước `0.8.24` (2026-12-15).** Web đồng bộ phiên bản với [bản vá BUG-06](../CHANGELOG.md#0824--2026-12-15). Giữ nguyên mã giao diện.

**Bản trước `0.8.23` (2026-12-15).** Web đồng bộ phiên bản với [bản vá BUG-05](../CHANGELOG.md#0823--2026-12-15). Giữ nguyên mã giao diện.

**Bản trước `0.8.22` (2026-12-15).** Web đồng bộ phiên bản với [bản vá BUG-04](../CHANGELOG.md#0822--2026-12-15). Giữ nguyên mã giao diện.

**Bản trước `0.8.21` (2026-12-15).** [Logs → Chi tiết request](../docs/design/UI-SPEC.md#14-trang-logs) hiển thị các lượt bỏ qua trước khi gửi theo thứ tự chẩn đoán. Chỉ dùng `context.skipped_leg_id` của chính request.

**Bản trước `0.8.20` (2026-12-15).** Web đồng bộ phiên bản với [bản vá BUG-03](../CHANGELOG.md#0820--2026-12-15). Giữ nguyên logic giao diện.

**Bản trước `0.8.19` (2026-12-15).** Web đồng bộ phiên bản với [bản vá BUG-01](../CHANGELOG.md#0819--2026-12-15). Giữ nguyên logic giao diện.

**Bản trước `0.8.18` (2026-12-15).** Web đồng bộ phiên bản với [bản vá BUG-02](../CHANGELOG.md#0818--2026-12-15). Giữ nguyên logic giao diện.

**Bản trước `0.8.17` (2026-12-15).** [Form Provider](../docs/design/UI-SPEC.md#131-provider) gửi PATCH xóa UA và header đã lưu. Cho phép override trống.

**Bản trước `0.8.16` (2026-12-15).** Web đồng bộ phiên bản với bản vá phân loại HTTP 503. Giữ nguyên mã giao diện.

**Bản trước `0.8.15` (2026-12-14).** Web đồng bộ với bản vá DSH. Giữ nguyên mã giao diện.

**Bản trước `0.8.14` (2026-12-14).** Web đồng bộ phiên bản với [bản vá ZCode](../docs/investigations/cases/INV-20261214-008-zcode-issuer.md). Giữ nguyên mã giao diện.

**Bản trước `0.8.13` (2026-12-14).** Web đồng bộ phiên bản với [phép đo lịch sử Responses](../docs/backend/HISTORY-TURN-POOL.md). Giữ nguyên mã giao diện.

**Bản trước `0.8.12` (2026-12-14).** Web đồng bộ phiên bản với bản sửa [phục hồi DSH](../docs/investigations/cases/INV-20261214-004-dsh-replay.md). Giữ nguyên mã giao diện.

**Bản trước `0.8.11` (2026-12-14).** P11 dùng [Clients → Bảo vệ phiên](../docs/design/UI-SPEC.md#15-trang-clients) để chọn cách trả stream, xem trước, chuyển đổi và hoàn tác. Provider không gửi lại cờ đệm hoặc thời lượng cũ.

**Bản trước `0.8.10` (2026-12-14).** P10 thêm `effective_streams`, `stream_preview` và `rollback` vào [REST quản trị](../docs/backend/SESSION-CONTINUITY.md#rest-quản-trị). Web chỉ đồng bộ phiên bản.

**Bản trước `0.8.9` (2026-12-14).** P09 bổ sung chuyển đổi và hoàn tác hồ sơ stream qua CLI. Web chỉ đồng bộ phiên bản. [Ghi chú phát hành](../CHANGELOG.md#089--2026-12-14).

**Bản trước `0.8.8` (2026-12-14).** Web chỉ đồng bộ phiên bản. P08 xử lý lỗi sau heartbeat qua SSE và phân biệt các lý do dừng phục hồi trong log backend. [Ghi chú phát hành](../CHANGELOG.md#088--2026-12-14).

**Bản trước `0.8.7` (2026-12-14).** P07 tích hợp hồ sơ Bảo vệ phiên mới vào bridge ở backend. Web chỉ đồng bộ phiên bản. Công tắc bộ đệm trong Providers vẫn giữ nguyên. [Ghi chú phát hành](../CHANGELOG.md#087--2026-12-14).

**Bản trước `0.8.6` (2026-12-14).** Web chỉ đồng bộ phiên bản. P06 thêm nhánh Error Script cho hồ sơ mới, dừng khi gặp `401` chưa rõ nguyên nhân. Bridge vẫn dùng cơ chế cũ đến khi tích hợp hồ sơ ở P07. [Ghi chú phát hành](../CHANGELOG.md#086--2026-12-14).

**Bản trước `0.8.5` (2026-12-14).** Trong Studio, dùng **+ Hook** để thêm `cache_hit_guard` trước leg cần theo dõi. Hook chỉ áp dụng cho leg kế tiếp sau khi mở rộng dây con. [Hợp đồng](../docs/backend/CACHE-HIT-GUARD.md), [ghi chú phát hành](../CHANGELOG.md#085--2026-12-14).

**Bản trước `0.8.4` (2026-12-13).** Form Providers hiển thị số giây khi bật bộ đệm, mặc định 240. Dùng `nh-form-field` dạng số, báo lỗi ngay tại ô khi lưu. [Đặc tả](../docs/design/UI-SPEC.md#131-provider), [ghi chú phát hành](../CHANGELOG.md#084--2026-12-13).

**Bản trước `0.8.3` (2026-12-13).** Đồng bộ phiên bản Web với bộ đếm gửi upstream của Session Continuity. Mã giao diện giữ nguyên. [Hợp đồng](../docs/backend/SESSION-CONTINUITY.md), [ghi chú phát hành](../CHANGELOG.md#083--2026-12-13).

**Bản trước `0.8.0` (2026-12-13).** Đồng bộ phiên bản Web với bản session continuity và adaptive failover. [Hợp đồng, kiểm chứng và rollout](../docs/backend/SESSION-CONTINUITY.md), [ghi chú phát hành](../CHANGELOG.md#080--2026-12-13).

**Bản vá trước `0.7.16` (2026-12-13).** Đồng bộ phiên bản và build Web cho thay đổi menu Tray **Mở NH Logs**. [Kiểm chứng](../CHANGELOG.md#0716--2026-12-13).

**Bản vá trước `0.7.15` (2026-12-11):** Provider form thêm switch buffered stream recovery, default off, strict hydration từ `extra.buffered_stream_recovery`; chỉ gửi boolean trong POST/PATCH khi bật hoặc khi người dùng đổi switch, không chèn `false` vào provider chưa từng bật; hint nêu rõ delayed output và retry cost. [Hợp đồng UI](../docs/design/UI-SPEC.md), [backend](../docs/backend/STREAM-RECOVERY.md), [kết quả build/kiểm chứng](../CHANGELOG.md#0715--2026-12-11).

**Bản vá trước `0.7.14` (2026-12-11):** Đồng bộ package/lockfile/artifact với telemetry VISION backend; phiên này không sửa UI source. [Hợp đồng và lệnh tra log](../docs/backend/VISION-REQUEST-TELEMETRY.md), [kết quả build/kiểm chứng](../CHANGELOG.md#0714--2026-12-11).

**Bản vá trước `0.7.13` (2026-12-07):** Studio thêm `+ Hook → Khóa thời gian`, chọn Allow/Block, thêm/xóa nhiều khoảng giờ và chỉnh UTC offset (mặc định +7). Inspector nêu rõ đảo kết quả ngoài giờ và phạm vi một leg kế tiếp sau mở rộng dây con. [Hợp đồng](../docs/backend/TIME-LOCK-HOOK-SPEC.md), [kết quả và giới hạn kiểm chứng](../CHANGELOG.md#0713--2026-12-07).

**Bản vá trước `0.7.12` (2026-12-07):** Inspector dùng ghi chú thông tin "Hook ở cuối template này", phân biệt chạy riêng với dùng làm dây con; không mặc định khuyên di chuyển hook đang tác động lên leg của dây cha. Regression UI và chain expander khóa ngữ nghĩa này. [Kết quả và giới hạn kiểm chứng](../CHANGELOG.md#0712--2026-12-07).

**Bản vá trước `0.7.11` (2026-12-07):** UX Studio `+ Hook` chỉ có `override_ua` / `set_headers`; thêm cuối dây như Leg bất kể node đang chọn, chọn hook mới trong Inspector. Kéo thả / nút trái-phải dùng thứ tự hỗn hợp hiện có. Inspector giải thích cộng dồn xuống leg phía sau, ghi đè giá trị trùng và cảnh báo cuối dây (di chuyển trước leg đích hoặc thêm leg). [Hợp đồng UI-SPEC §10](../docs/design/UI-SPEC.md#10-trang-routing-studio); kết quả test/build và giới hạn browser verification tại [CHANGELOG](../CHANGELOG.md#0711--2026-12-07).

**Bản vá trước `0.7.10` (2026-12-07):** Hợp nhất ba branch Dependabot: Vite `^7.3.7`, Vitest `^5.1.1`, đồng bộ package/lockfile/artifact. Kết quả và hướng dẫn tooling hiện hành tại [CHANGELOG](../CHANGELOG.md#0710--2026-12-07).

**Bản vá trước `0.7.9` (2026-12-07):** Đồng bộ package/lockfile/artifact với bản vá status pre-byte SSE. Không thay `ui/src/`; [bằng chứng chốt commit](../docs/backend/STREAM-RECOVERY.md#7-chốt-commit-079-2026-12-07). Chưa kiểm browser/live traffic.

**Bản vá trước `0.7.8` (2026-12-07):** Đồng bộ package/lockfile/artifact với bản vá shared terminal classifier `upstream_stream_read_error` (`INV-20261207-001`). Không thay `ui/src/`; bằng chứng build hiện hành ghi tại [CHANGELOG](../CHANGELOG.md#078--2026-12-07), kết quả 0.7.7 bên dưới là lịch sử. Chưa kiểm browser/live traffic.

**Bản vá trước `0.7.7` (2026-12-06):** Đồng bộ package/artifact với terminal SSE và buffered recovery backend; không sửa `ui/src/`. Kết quả build/test hiện hành được ghi tại [STREAM-RECOVERY](../docs/backend/STREAM-RECOVERY.md); số liệu dưới đây là lịch sử.

**Bản vá trước `0.7.6` (2026-12-03):** Đồng bộ package/build với ba bản vá audit backend (legacy SDK, telemetry zero-content và owner context); không đổi `ui/src/`. Kiểm chứng: `45` files / `213` tests PASS; `npm run build` PASS (`215` modules), bundle nhúng `0.7.6`; chưa kiểm browser live.

**Bản vá trước `0.7.5` (2026-12-03):** Đồng bộ package/build với telemetry zero-content của `PreCommitSseShield` và atom tách `L3/stream_post_byte_outcome`; không thay đổi `ui/src/`.

**Bản vá trước `0.7.4` (2026-12-03):** Nhánh JSON gateway opt-in `chat_response_envelope=data`, mặc định tắt; giữ chuẩn Chat/SSE và usage/cache. Xem [ghi chú bản vá](../docs/backend/CHAT-RESPONSE-ENVELOPE-COMPAT.md).

**Bản vá trước `0.7.3` (2026-12-03):** Native title/footer lấy version Cargo, bổ sung guard chống lệch version. Kiểm chứng cuối và giới hạn H-01..H-04 tại [audit §10](../docs/BUG-AUDIT-0.7.1.md). Phiên 0.7.2 bên dưới là lịch sử.

**Bản vá trước `0.7.2` (2026-12-03):** Đồng bộ package/build với bản vá FL-AUD-01..05. Kết quả kiểm chứng mới tại [audit](../docs/BUG-AUDIT-0.7.1.md); giữ nguyên hành vi consumer Web UI.

**Baseline `0.7.1` (2026-12-03):** Đồng bộ package/build với backend SSE schema v1 và cửa sổ Rust + Slint. Không thay đổi `ui/src/`; Web UI vẫn tải lại theo cơ chế live hiện có, chưa dùng bundle để upsert tại chỗ.

**Baseline `0.7.0` (2026-12-03):** Đồng bộ package/build 0.7.0 với cửa sổ log nổi native Windows; không thay đổi `ui/src/`. Xem [FLYING-LOGS-SPEC](../docs/design/FLYING-LOGS-SPEC.md).

**Bản vá trước `0.6.2` (2026-12-02):** Đồng bộ version với ba bản vá backend/launcher sau review; không đổi UI source trong phiên này. Kết quả build/kiểm chứng hiện hành tại [audit §10](../docs/BUG-AUDIT-0.6.0.md#10-kết-quả-vá-bổ-sung-062).

**Bản vá `0.6.1` (2026-12-02):** Clone BYOM mặc định disabled và alias rỗng; giữ edit/key-copy và kiểm payload reserved client cho fresh sync. `213/213` Vitest PASS across `45` files; `npm run build` PASS → `ui/dist/` `0.6.1`. Chưa kiểm browser live; xem [audit](../docs/BUG-AUDIT-0.6.0.md).

**Baseline `0.6.0` (2026-12-02):** Bổ sung `<nh-antigravity-sync-card>` trong `screen-clients.ts`, nút `Quét Local LLM`, section `Google Antigravity (BYOM)` trong form Leg, và kết nối/nhập/xem quota ChatGPT Codex trong `screen-providers.ts` (`208/208` Vitest PASS across `44` files). Rebuild `ui/dist/` `0.6.0`.

**Bản vá trước `0.5.22` (2026-12-02):** Thêm select `Reasoning kèm Tools (Chat API)` (`protocol_capabilities.supports_chat_tools_with_reasoning`) trong form Provider & Leg (`screen-providers-dialogs.ts`, `screen-providers.ts`) kèm test hồi quy ở `screens.test.ts` (`16/16` PASS). Rebuild `ui/dist/` `0.5.22`.

**Bản vá trước `0.5.21` (2026-12-01):** UI dùng artifact `@nh/ui` + `@nh/router-ui` `0.1.0` từ `<nh-ui>`; component cũ là compatibility entry. Router sở hữu HTTP/SSE, draft, user storage và adapter collapse/preset. Thư viện đang ở giai đoạn pilot; xem `docs/design/UI-LIBRARY-MIGRATION.md`.


**Bản vá trước `0.5.20` (2026-11-29):** đồng bộ phiên bản và rebuild `ui/dist/` `0.5.20` cho bản vá backend `INV-20261129-002` (không thay đổi `ui/src/`).

**Bản vá trước `0.5.19` (2026-11-29):** Studio Inspector mặc định trống khi chưa có lựa chọn đã lưu; khôi phục leg/lane/hook/sub-chain theo từng user trong trình duyệt, loại bỏ lựa chọn không còn hợp lệ và ưu tiên leg điều hướng tường minh. Bổ sung 12 test hồi quy; đồng bộ phiên bản và rebuild UI `0.5.19`.

**Bản vá trước `0.5.18` (2026-11-29):** đồng bộ phiên bản và rebuild `ui/dist/` `0.5.18` cho bản vá backend `INV-20261129-001` (không thay đổi `ui/src/`).

**Bản vá trước `0.5.17` (2026-11-29):** modal User chờ form render trước khi mở và giữ DOM khi đóng, tránh thay đổi chiều cao giữa animation; hủy pending open khi đã đóng. Thêm 2 test hồi quy trong `app.test.ts`; UI build `0.5.17`.

**Bản vá trước `0.5.16` (2026-11-29):** đồng bộ active user qua `storage` giữa các tab; khôi phục URL Logs theo user mới; collapse chưa có state trở về giá trị `open` ban đầu. Test hồi quy trong `ui-state-users.test.ts`; số liệu `0.5.15` bên dưới là baseline.

> **Đọc file này ĐẦU TIÊN khi chạm vào `.\ui\`.** Nó là điểm vào: thứ tự đọc tài liệu,
> lệnh copy-paste, cái SAI đã biết và điều kiện dừng. Chi tiết quy trình nằm ở guide — file này
> KHÔNG chép lại, chỉ trỏ và cảnh báo.

## 0. Bạn đang ở đâu (đọc 30 giây)

- **QUY TẮC BẮT BUỘC NÂNG VERSION (`MANDATORY VERSION BUMP RULE` — xem `.\AGENTS.md` §0):** Bất kỳ chỉnh sửa mã nguồn UI nào (`ui/src/**`, `ui/package.json`) **PHẢI** nâng `SemVer` đồng bộ ở `ui/package.json` + `app/__init__.py` + `pyproject.toml`, chạy **`npm run build`** (`ui/dist/` nhúng `__NH_UI_VERSION__` vào `.nh-version-badge`), cập nhật docs và pass `tests/test_design_spec.py::test_version_single_source_of_truth_synced`.
- Web UI là **BỀ MẶT PHỤ** của nh-router. Bề mặt chính là CLI `nhctl`. UI không chứa logic nghiệp vụ —
  nó gọi REST API `/api/*` cùng origin (dev: Vite proxy sang `http://127.0.0.1:8000`).
- **HIỆN TRẠNG PHÁT TRIỂN (chốt 2026-11-29, `v0.5.15`):** ĐÃ HOÀN TẤT `31/31` COMPONENTS `APPROVED` (`42/42` files · `189/189` Vitest PASS · rebuild `ui/dist/` nhúng `UI_VERSION = "0.5.15"`, bổ sung User Workspace switcher & gán `client_owners` + lưu state UI riêng theo `(trình duyệt, user)` trong `ui/src/lib/ui-state.ts` ở `v0.5.15`, chống giật cục khi tải trang & chuyển tab với SWR cache theo `<nh-app>`, `whenReady` latch trong `startViewTransition`, `scrollbar-gutter: stable`, cố định nav topbar trước badge, độ trễ skeleton 300ms chuẩn và loại bỏ double-render ở `v0.5.14`, loại bỏ nhảy giật khi mở collapse lần đầu ở `Theo Lượt prompt` & `Theo Session` bằng inline skeleton khớp chiều cao/số lượng ở `v0.5.13`, truyền filter khi mở rộng row turns + xóa cache khi đổi filter + đồng nhất chip đếm + `<div role="button">` không lồng `<button>` ở `v0.5.12`, mặc định tải `1h` cho 5 chế độ bảng Logs `v0.5.11` · `v0.5.2–0.5.8` thiết kế lại toàn bộ bảng Logs & Dashboard sang **1 dòng cô đọng `28.8–35.0px`/dòng** đo thực tế trên Playwright Chromium, cùng tiến độ giới hạn lượt 3 cấp `.nh-lim-pill`/`.nh-lim-card` qua `ui/src/lib/limit-usage.ts`, chip `session_id` gọn, Dashboard 2 tầng `SESSION MỚI NHẤT` cạnh `LƯỢT PROMPT MỚI NHẤT`, Logs 5 chế độ xem gồm tab `Theo Session` drill-down `Session → Turns → Requests`, tô dịu bước `skipped` trong Simulate với `--text-secondary`, và gom + giới hạn chiều cao Wire Trace timeline dài `.nh-wire-timeline` + `<details class="nh-wire-timeline-raw">` trên nền đại tu Filter Logs `0.5.0` & `0.4.8–0.4.16`). Toàn bộ scaffolding tạm đã được thay thế bằng component chuẩn (Light DOM, CSS tokens + `animation.css`, `adoptedStyleSheets`), kết nối REST + SSE (`/api/events`) và kiểm chứng trực quan bằng Playwright Chromium (Chrome DevTools MCP không khả dụng do `DevToolsActivePort ENOENT`).
- Toolchain hiện hành `0.7.10`: Node.js `^22.12.0 || ^24.0.0 || >=26.0.0` (khuyến nghị Node 24 LTS; không hỗ trợ Node 23/25), Vitest `^5.1.1`; jsdom dùng `isolate: false`, `pool: "threads"`, `maxWorkers: 1` trong `vite.config.ts`.
- Stack: **Lit 3 + TypeScript + Vite 7**, **Light DOM bắt buộc** (`createRenderRoot() { return this; }` —
  cấm Shadow DOM), tokens thuần CSS (`src/styles/tokens.css` + `src/styles/animation.css`, không Tailwind/framework).
- Backend FastAPI phục vụ sản phẩm build từ `ui/dist/`; `npm run build` = `tsc && vite build` (type-check
  là một phần của build — TS lỗi là build fail).

## 1. Thứ tự đọc tài liệu trước khi viết code (đừng nhảy cóc)

| # | Tài liệu | Khi nào bắt buộc |
|---|---|---|
| 1 | File này | Luôn |
| 2 | `docs/design/COMPONENT-DEV-GUIDE.md` (`1.2-nh-router`) | Sửa/tạo component — quy trình folder-mỗi-component, pipeline `DESIGNED→APPROVED`, kỷ luật CSS light-DOM |
| 3 | `docs/design/COMPONENTS.md` **§X** tương ứng | Hình thức component (số đo, biến thể, trạng thái đặc tả) |
| 4 | `spec.md` + `design-light/dark.svg` trong folder component | Chức năng đã triển khai (props/events/sai lệch đã biết) — chỉ component có folder |
| 5 | `docs/design/UI-SPEC.md` | Sửa bố cục/hành vi cấp màn hình |
| 6 | `ui/src/styles/tokens.css` + `ui/src/styles/animation.css` | Trước khi dùng màu/size/thời lượng/easing — cấm hardcode `--dur-*`/`--ease-*` |

Mâu thuẫn giữa SVG/mockup và spec → **dừng phần bị ảnh hưởng, hỏi lại** — không tự chọn một nguồn.

## 2. Lệnh copy-paste & Tối ưu thời gian test (đo thật 2026-11-22)

```powershell
cd .\ui
npm install                # chỉ lần đầu / khi đổi package.json
npm run dev                # dev server http://localhost:5173 (showcase tại /showcase.html; proxy /api, /health -> 127.0.0.1:8000)
npx vitest run src/__tests__/nh-<tên>.test.ts  # chạy nhanh 1 atom lúc dev (B2/B4)
npm test -- --testTimeout=20000 # Vitest 5: shared jsdom, 1 worker; số đo hiện hành xem CHANGELOG 0.7.10
npm run build              # đo 2026-11-29: PASS -> ui/dist/ (tsc + vite, UI_VERSION 0.5.14)
python -m pytest tests/test_design_spec.py     # CHẠY TỪ GỐC REPO — quét docs/tokens: 15/15 PASS
python -m pytest -v        # Toàn bộ backend + benchmark 300k — chỉ chạy khi sửa app/ hoặc lúc commit
```

- **Cụm verify nhanh bắt buộc trước khi báo xong mọi thay đổi UI:** `npx vitest run` + `npm run build` + `python -m pytest tests/test_design_spec.py` (không chạy thừa `test_backend_benchmark_300k.py` và CLI subprocess khi chỉ sửa UI).
- Sau build, UI mới nằm ở `ui/dist/` — FastAPI (`nhctl serve`) phục vụ thư mục này; đổi source không
  tự hiện lên server backend chạy sẵn cho tới khi build lại.

## 3. Quy tắc cứng & Chu trình phát triển từng Atom (MANDATORY ATOM-BY-ATOM RULE)

> **BẤT DI BẤT DỊCH CHO AGENT KHI PHÁT TRIỂN UI:**
>
> 1. **PHÁT TRIỂN THEO TỪNG ATOM:** Tuyệt đối KHÔNG làm một lượt nhiều atom khi chưa được phép rõ ràng. Mỗi phiên / lượt chỉ tập trung làm duy nhất 1 atom component.
> 2. **CHU TRÌNH 6 BƯỚC BẮT BUỘC CHO MỖI ATOM:**
>    - **Bước 1 — Document atom (chuẩn `modern-web-guidance`):** Khởi tạo folder `ui/src/components/<nhóm>/<tên>/`, copy snapshot `design.svg` từ `docs/design/components/<tên-mockup>/design.svg` (tra bảng ánh xạ tại `COMPONENT-DEV-GUIDE.md` §2.3). **Bắt buộc tra cứu skill `modern-web-guidance`** (`search` / `retrieve`) về semantic HTML, ARIA, contrast, states — và **luôn tra kèm `css-layout`** khi atom có phần tử phụ tùy chọn (badge, icon, hint) hoặc đứng cạnh anh em theo hàng ngang (khóa `min-block-size` vùng nhãn/tiêu đề, dùng `subgrid` ở lưới cha) — trước khi viết `spec.md` (props, events, states, a11y, trạng thái `SPECIFIED` kèm ngày).
>    - **Nguyên tắc tối thượng (`modern-web-guidance` + `UI-SPEC.md` > Mockup):** Tuyệt đối tuân thủ 2 bộ quy tắc tối thượng là **`modern-web-guidance`** và **`UI-SPEC.md`** (`tokens.css` WCAG AA, `rem`, `min-block-size`, touch target ≥ 44px ở `pointer: coarse`, ARIA/semantics, `<dialog>`/`popover` gốc). **Nếu làm theo mockup (`design.svg`) mà vi phạm `modern-web-guidance` hoặc `UI-SPEC.md` thì TUYỆT ĐỐI KHÔNG làm theo mockup**, phải làm theo 2 bộ quy tắc này và ghi rõ vào `spec.md` để theo dõi.
>    - **Bước 2 — Test đỏ:** Viết unit test tại `ui/src/__tests__/nh-<tên>.test.ts` theo đặc tả `spec.md` & `modern-web-guidance`; chạy `npx vitest run` và **xác nhận TEST ĐỎ (FAILED)** vì chưa có mã nguồn hoàn thiện.
>    - **Bước 3 — Code:** Viết mã nguồn component `nh-<tên>.ts` (Light DOM, tokens CSS thuần, ≤ 250 dòng) và tích hợp demo vào `ui/src/showcase/main.ts` (**xếp các cặp biến thể đối lập — có/không badge, có/không icon — đứng cùng 1 hàng trên desktop** để lộ ngay lỗi lệch hàng nếu có; đồng thời **tích hợp component vào bảng `TỔ HỢP TƯƠNG TÁC` tại tab `§E · Table`** — nếu là overlay/container độc lập như `dialog`/`toast` thì gắn nút/hành động kích hoạt từ hàng bảng).
>    - **Bước 4 — Test xanh & Kiểm thử trình duyệt theo `modern-web-guidance`:**
>      - Chạy `npx vitest run` (**100% PASS**) + `npm run build` (không lỗi TypeScript).
>      - **Agent tự mở trình duyệt** (qua `browser` subagent trên `http://localhost:5173/showcase.html`) để kiểm thử trực quan (Light/Dark, Desktop/Mobile 390px, tương tác, focus, console errors, **đo `getBoundingClientRect().top` giữa các phần tử cùng hàng xác nhận chênh lệch `<= 1px`**), **kiểm thử bắt buộc hoạt động tương tác của component khi đặt trong `<nh-table>` tại tab `§E · Table`** (không tràn/vỡ hàng, không bắn nhầm `nh-row-click`, không xung đột focus/keyboard) và **đối chiếu bắt buộc với `modern-web-guidance`** (chỉ đạt khi đúng chuẩn `modern-web-guidance` và đạt cả kiểm thử trên bảng).
>    - **Bước 5 — Document atom & Tự `APPROVED`:** Nếu 100% test tự động + nghiệm thu trình duyệt tiêu chuẩn + **kiểm thử tương tác trên `<nh-table>`** đều đạt chuẩn `modern-web-guidance`, agent **tự đánh trạng thái `APPROVED`** (kèm ngày & ghi chú đối chiếu) vào `spec.md` và cập nhật trạng thái trong Showcase. Nếu chưa đạt, giữ `TESTED` và báo cáo sai lệch.
>    - **Bước 6 — Document toàn dự án & Báo cáo:** Cập nhật đồng bộ toàn bộ tài liệu dự án (`COMPONENT-DEV-GUIDE.md`, `ui/AGENTS.md`, `CHANGELOG.md`, `SPEC.md`, `README.md`...) theo Global Rules mục 0, kèm mục `### Modern Web Guidance` và báo cáo nghiệm thu chi tiết.

### Các bất biến kỹ thuật bắt buộc:
1. **Light DOM**, không Shadow DOM; `element.shadowRoot` phải `null`.
2. **1 component = 1 folder** `ui/src/components/<nhóm>/<tên>/`: `spec.md` + `design.svg` + `nh-<tên>.ts` (+ `*.styles.ts`, `index.ts` khi tách). Ánh xạ mục `§A–AE` → folder ở guide §2.3.
3. **Tag = `nh-<tên>`**; tên file `.ts` = đúng tên tag (grep 1-hop). Không tạo file rỗng/vô dụng.
4. **Mọi màu/size qua token `tokens.css` và chuyển động qua `animation.css`** — dùng `--dur-fast`/`--dur-base`/`--dur-slow` + `--ease-out`/`--ease-in`/`--ease-standard`, chỉ animate `transform`/`opacity`, tách `transition-behavior: allow-discrete;` khỏi shorthand `transition`, cấm hardcode (component tạm cũ còn vi phạm — xem §4).
5. **Screens chỉ là orchestrator** — UI có đặc tả phải qua component; chỉ component `APPROVED` mới lắp vào screen chính.
6. **CẤM tự ý thêm polyfill/dependency**; CẤM tự ý đưa Shadow DOM vào — thấy cần thì dừng, hỏi.
7. **Viết test gọn, nhanh (< 10s toàn suite):** Chỉ assert đúng hợp đồng `spec.md` & `modern-web-guidance` (không test lan man/lặp thừa), dọn DOM ở `afterEach`, dùng fake timers thay `setTimeout` chờ thật, và chỉ chạy file test của atom đang làm ở Bước 2 & 4.

## 4. Cái SAI / bẫy đã biết (đừng lặp lại)

| Bẫy | Chi tiết | Đúng phải là |
|---|---|---|
| **Độ sâu import lệch nhau** | File trong `components/<nhóm>/<tên>/` import API bằng `../../../api/client` (3 nháy); screen dùng `../api/client` (1 nháy). Dời file mà quên sửa là vỡ build. | Đếm lại nháy sau MỌI lần di chuyển file |
| **Đã xử lý (2026-11-22): dialog div, styles chung, hardcode màu** | `nh-command-palette` và `nh-error-script-dialog` đã nâng cấp lên `<nh-dialog>` + `*.styles.ts` + CSS tokens; toàn bộ 37 CSS token thiếu đã chuẩn hóa (`0` missing). Chỉ `nh-form-field.ts` còn 284 dòng từ đợt trước. | Luôn tạo `nh-*.styles.ts` dùng token từ `tokens.css` / `animation.css`, không đặt rule component trong `app.css` |
| **Dynamic SVG bên trong `<svg>` bằng `html\`...\``** | Phần tử con (`<line>`, `<rect>`, `<text>`) tạo qua `html\`...\`` bên trong `<svg>` bị Chromium parse thành `HTMLUnknownElement` `0x0` | Luôn dùng tag `svg\`...\`` của `lit` cho helper dựng phần tử SVG |
| **Quên `attribute: "kebab-case"` cho prop camelCase** | `@property({ type: String }) legId` không tự map thuộc tính HTML `leg-id="..."` nếu thiếu `attribute: "leg-id"` | Mọi prop camelCase gán qua attribute HTML phải khai `attribute: "kebab-case"` |
| **`.sr-only` thoát khỏi `.nh-table__scroll` làm tràn mobile** | Phần tử `.sr-only` (`position: absolute` không `top`/`left`) trong cell cuộn ngang lấy initial containing block (`html`), đẩy `scrollWidth` của `Clients` 390px lên `853px` dù `body` chỉ `390px` | Đặt `position: relative;` trên `.nh-table__scroll` và wrapper component chứa `.sr-only` (`.nh-masked-secret`) |
| **Cảnh báo Lit / Playwright SSE** | `nh-app` mở `/api/events` SSE nên Playwright `wait_until="networkidle"` sẽ timeout | Dùng `wait_until="domcontentloaded"` + `.wait_for()` locator; khi Chrome DevTools MCP lỗi `DevToolsActivePort ENOENT` thì chạy Playwright Chromium headless |
| **Badge/phụ kiện trong label làm lệch hàng input** | Nhãn `15.6px` + `<nh-badge size="xs">` (`18px`) làm ô có badge cao hơn ô bên cạnh khi xếp ngang | Khóa `min-block-size: 1.25rem` cho hàng nhãn + `display: inline-flex` cho badge; dùng `subgrid` ở lưới cha khi nhãn có thể xuống 2 dòng |
| **`auto-fit` `minmax(360px, 1fr)` tự rớt 1 cột trên split-screen** | Trong Showcase, đặt ngưỡng rộng (`360px`) khiến cửa sổ chia đôi màn hình (`stage < 736px`) bị xếp dọc thay vì 2 cột ngang để soi lệch hàng | Dùng `.sc-grid-2` (`repeat(2, minmax(0, 1fr))`), chỉ thu về `1fr` ở `.sc-stage--mobile` hoặc `@media (max-width: 640px)` |
| **`.nh-segmented__group` đặt `flex-wrap: wrap` bị gãy 2 tầng trong `<table>`** | Trong `table-layout: auto`, `min-content` của flex container có `flex-wrap: wrap` chỉ bằng 1 nút (`Allow`), làm `Allow`/`Block` xếp chồng dọc ngay cả trên desktop | Đặt `flex-wrap: nowrap; overflow-x: auto;` cho `.nh-segmented__group`, chỉ chuyển `flex-direction: column` ở `@container nh-table (max-width: 480px)` cho mobile |
| **`<th scope="row">` thừa hưởng `text-align: center` từ User-Agent** | `.nh-table__td` thiếu `text-align: start;` khiến `<th scope="row">` căn giữa khi text xuống 2 dòng trong khi dòng đơn bám trái | Luôn đặt tường minh `text-align: start;` trên `.nh-table__td` |
| **Click `<label>`/custom element trong bảng bắn nhầm `nh-row-click`** | `handleRowClick` chỉ lọc `button, a, input, select, textarea` nên bấm vào `switch`/`checkbox` qua `<label>` vẫn kích hoạt click hàng | Lọc cả `label, nh-form-field, nh-segmented, nh-button` (mọi control tương tác đặt trong ô bảng) |
| **Hardcode chuyển động hoặc thiếu `prefers-reduced-motion: reduce`** | Tự gõ `120ms ease`/`0.2s`, gộp `allow-discrete` vào shorthand `transition`, hoặc quên `reduced-motion` trong `*.styles.ts` | Dùng token `--dur-*`/`--ease-*` từ `ui/src/styles/animation.css`; tách `transition-behavior: allow-discrete;` riêng dòng; luôn kèm `@media (prefers-reduced-motion: reduce)` |
| **Gate thuộc tính kích thước (`max-inline-size`/`max-block-size`) theo `[open]` trên `<dialog>`** | Khi tắt dialog, attribute `[open]` mất NGAY trong khi transition exit (`allow-discrete` display) vẫn chạy ~120ms → cap kích thước mất trước, khung giãn gần full màn hình (`inline-size: calc(100vw - 2rem)`) rồi mới ẩn — đo 2026-11-21: `nh-dialog` 549px → 1211px lúc tắt | Đặt `max-inline-size`/`max-block-size` tường minh trên selector KHÔNG gate `[open]` (chỉ gate `display`/layout flex theo `dialog[open]`); đo `getBoundingClientRect().width` ngay sau `close()` phải bằng lúc mở |

## 5. Điều kiện dừng — hỏi lại thay vì đoán

- SVG/mockup mâu thuẫn với `spec.md`/`COMPONENTS.md` (guide §5).
- Cần encapsulation kiểu Shadow DOM, hoặc cần thêm dependency/polyfill mới.
- Component đích ở trạng thái `APPROVED` mà yêu cầu đòi đổi public API/thiết kế.
- Thay đổi đụng tới **hành vi đã ghi "ĐÃ CHỐT"** trong `UI-SPEC.md`/`COMPONENTS.md`
  (các mốc như "chốt 2026-11-19") — đó là quyết định người dùng, không phải của agent.
- Backend thiếu dữ liệu/endpoint mà UI cần (ví dụ attempt-level log cho mục X) — không tự bịa API.

## 6. Tiến độ UI & Tự động tìm việc khi nhận lệnh `"dev ui tiếp"` (cập nhật 2026-11-21)

> **Quy tắc tự động tiếp nối:** Khi người dùng nhắn `"dev ui tiếp"` (không chỉ định tên component), Agent **KHÔNG được hỏi lại** mà phải tự xác định atom tiếp theo bằng lệnh 1-hop:
> ```powershell
> Get-ChildItem ui\src\components -Recurse -Filter spec.md | Select-String -Pattern '\*\*Trạng thái:\*\*'
> ```
> - **Thứ tự ưu tiên triển khai (`§A → §AF` theo `COMPONENT-DEV-GUIDE.md` §2.3):**
>   `button` (A) → `badge` (B) → `form-field` (C) → `segmented` (D) → `table` (E) → `toast` (F) → `empty-state` (G) → `dialog` (H) → `popover` (J) → `collapsible` (K) → `loading` (L) → `process-bar` (N) → `note-box` (AA) → `select` (AC) → `quick-filter` (AE) → `leg-card` (O) → `error-script-dialog` (P) → `external-link` (Q) → `masked-secret` (R) → `danger-zone` (S) → `quota-bar` (T) → `oauth-row` (U) → `path-cell` (V) → `turn-row` (W) → `attempt-list` (X) → `tag-chip` (Y) → `pagination` (AD) → `assign-cell` (Z) → `chart` (AF) → `command-palette` (AB).
> - **Logic chọn atom:**
>   1. Nếu có atom chính thức đang dở dang (`SPECIFIED` / `IMPLEMENTED` / `TESTED`, không tính 2 file tạm cũ `app/command-palette/` và `studio/error-script-dialog/` khi chưa tới lượt §P/§AB) → **làm tiếp atom đó lên `APPROVED`**.
>   2. Ngược lại → lấy **atom đầu tiên trong danh sách trên chưa `APPROVED`** và chạy ngay chu trình 6 bước (§3).

- **Đã xong (`31/31` `APPROVED` — `2026-11-27`):**
  - `common/` (`15`): `button` (§A), `badge` (§B), `form-field` (§C), `segmented` (§D), `table` (§E), `toast` (§F), `empty-state` (§G), `dialog` (§H), `popover` (§J), `collapsible` (§K), `loading` (§L), `process-bar` (§N), `note-box` (§AA), `select` (§AC), `quick-filter` (§AE).
  - `studio/` (`2`): `leg-card` (§O), `error-script-dialog` (§P).
  - `providers/` (`5`): `external-link` (§Q), `masked-secret` (§R), `danger-zone` (§S), `quota-bar` (§T), `oauth-row` (§U).
  - `logs/` (`6`): `path-cell` (§V), `turn-row` (§W), `attempt-list` (§X), `tag-chip` (§Y), `pagination` (§AD), `filter-bar` (`v0.5.0`).
  - `clients/` (`1`): `assign-cell` (§Z) · `dashboard/` (`1`): `chart` (§AF) · `app/` (`1`): `command-palette` (§AB).
- **Kế tiếp mặc định:** Không còn atom pending; mọi màn hình chính (`Dashboard`, `Studio`, `Providers`, `Clients`, `Logs`), `<nh-app>` shell và `ui/showcase.html` (`30/30` tabs + `filter-bar` trong `screen-logs`) đã hoàn chỉnh.
- **Chưa kiểm thử trên thiết bị thật:** `pointer: coarse` cảm ứng, screen reader thực tế và `forced-colors: active` High Contrast.

## 7. Báo cáo khi kết thúc phiên (theo guide §5.8)

Ghi rõ: file đã sửa · chức năng đã làm · lệnh verify đã chạy kèm số test PASS/FAIL ·
sai lệch còn tồn tại so với đặc tả. KHÔNG commit khi chưa được người dùng ra lệnh
(bộ docs/changelog phải đồng bộ trước theo mục 0 của global rules).
