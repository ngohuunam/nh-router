# DESIGN.md — nh-router / Routing Studio (đã chốt trong phiên thiết kế 2026-11-19)

## 1. Mô hình định tuyến

- **Phân loại ở đầu vào**: request được phân loại theo endpoint + payload TRƯỚC khi vào dây:
  - `TEXT_TOOL` — chat không ảnh (tool là phụ kiện của chat, gộp chung dây text)
  - `VISION` — chat có ảnh; request kép ảnh+tool vào dây này (loại hiếm thắng)
  - `IMAGE` — endpoint sinh ảnh; `VIDEO` — endpoint sinh video
- **Template dây**: một *template* = đúng **MỘT dây** (một danh sách leg có thứ tự), có tên
  (ví dụ: "Chuẩn", "Tiết kiệm", "Vision mạnh"). Template KHÔNG gom nhiều dây, KHÔNG gắn
  cứng với một loại request — template nào cũng gán được cho bất kỳ ô nào; cổng của leg
  vẫn lọc theo request thực tế khi chạy.
- **Gán template theo client × loại request**: mỗi client có tối đa 4 ô — một ô cho mỗi
  loại request — mỗi ô trỏ tới đúng 1 template. Request vào → phân loại → tra ô
  (client, loại) → chạy dây của template ở ô đó; hết dây → trả 5xx.
- **Dây TEXT_TOOL là bắt buộc** cho mọi client (validate chặn commit nếu thiếu). Ba loại
  còn lại (VISION / IMAGE / VIDEO) nối hay không tùy: request thuộc loại **chưa nối dây**
  → trả lỗi ngay vì không có dây để chạy.
- **Một template gắn được cho nhiều client** (và nhiều loại): sửa template một chỗ,
  mọi ô đang trỏ tới đều áp dụng sau commit — giống leg dùng chung, nhưng ở cấp dây.
- **Phân trang quản lý**: Routing Studio **chỉ quản lý template/dây** (tạo, sửa, nhân bản,
  xóa template; xếp leg; cổng; kịch bản lỗi). Trang **Clients** riêng quản lý client
  (tên, token, bật/tắt) và việc gán template theo ô client × loại. Việc gán vẫn đi qua
  cùng cơ chế bản nháp/commit/version như sửa dây.
- **Leg** = cặp Provider + Model (+ các key của nó). Một leg là một thực thể duy nhất,
  có thể nằm trong nhiều template; sửa một chỗ ăn mọi nơi.
- **Chi phí không tham gia sắp xếp thứ tự dây** — thứ tự do người/agent đặt.

## 2. Cổng (gate) theo thuộc tính

- Mỗi thuộc tính của leg khai kèm điều kiện **Allow/Block** của chính nó:
  - *Capability* (`TEXT`/`TOOL`/`VISION`/`IMAGE`/`VIDEO`): Có → Allow hoặc Block;
    Không có → tự Block request cần nó. (Ca điển hình: model có TEXT nhưng Block,
    để text thuần không vào leg chuyên vision.)
  - *Max context*: khai giá trị vật lý + mốc Allow (Allow ≤ N, Block > N; N mặc định = max,
    hạ xuống để tránh bậc giá context dài).
  - *Max output*: Allow khi output yêu cầu ≤ giá trị khai.
  - *Khung giờ giá*: mỗi khung = khoảng giờ + hệ số giá (×2 peak, −10% sale...) + Allow/Block.
    Block khung peak = leg bị bỏ qua trong giờ đó. Hệ số giá chỉ để tính chi phí log,
    KHÔNG đổi thứ tự dây.
- **Cổng = AND** của mọi điều kiện thuộc tính. Trượt một điều kiện → nhảy leg kế,
  êm, không tính là lỗi.
- Mặc định từ catalog model khi khai leg: Có → Allow, Không có → Block, ngưỡng → Allow tới max.
  Chỉ sửa dòng muốn lệch mặc định.

## 3. Kịch bản xử lý lỗi — riêng từng leg

- Chỉ chạy khi đã qua cổng và lần gọi thất bại. KHÔNG có luật lỗi toàn cục trong thiết kế baseline.
- **Ngoại lệ hiện hành (2026-12-07):** [buffered recovery opt-in](backend/STREAM-RECOVERY.md) thay error script của request được chọn bằng một same-pair retry cho transient rồi gated fallback trong budget chung; denial dừng, RC11 làm đổi payload bị tắt. Live mặc định và sau commit không retry mạng.
- Loại lỗi: `5xx`, `429`, `4xx`, `timeout`, `stream_error`, `key_exhausted` (key hết tiền/cooldown).
- Hành động: `retry(n)` tại leg → `next_key` trong leg → `next_leg` → `stop` (trả lỗi cho client).
- Có mẫu kịch bản sẵn (Chuẩn / Kiên trì / Dừng ngay) + sao chép từ leg khác, tránh cấu hình lại từ đầu.
- Lý do để riêng từng leg: chỉ leg đó biết tính nết của nó (hay chớp 5xx thì retry,
  leg đắt/cuối dây thì dừng luôn).

## 4. Bề mặt cho agent (agent-operable)

- UI và agent sửa **cùng một state khai báo** (JSON, lưu server-side).
- Tool nguyên tử có schema: đọc (`get_route_state`, `list_catalog`, `get_leg_stats`),
  sửa trên draft (`create_draft`, `create_template`, `clone_template`, `assign_template`, `add_leg`, `remove_leg`, `move_leg`,
  `set_attribute`, `set_error_script`), kiểm chứng & chốt (`validate`, `simulate`, `diff`,
  `commit` kèm khóa version chống ghi đè).
- Quy trình bắt buộc cho agent: đọc state → draft → validate → simulate → (trình diff nếu phá hủy)
  → commit → báo cáo. Chi tiết: `skills/routing-studio-agent/SKILL.md`.
- UI cập nhật trực tiếp (SSE) khi agent commit — người dùng giám sát trên canvas.
- WebMCP: lớp phủ tương lai cho agent trong trình duyệt (đang experimental), không làm nền.
- **Bề mặt thứ ba — hộp lệnh ngôn ngữ tự nhiên ngay trong UI** (chốt 2026-11-19): người dùng gõ thẳng câu lệnh tiếng Việt vào ô ⌘K ("thêm leg B-1 vào template Chuẩn sau A-2", "gắn Vision mạnh cho Cline loại IMAGE", "tắt Roo Code") và app tự xử. Không có logic riêng: câu lệnh được một model phân tích thành đúng các tool ở trên (model chạy qua chính router này — một client nội bộ "Assistant" dùng ô TEXT_TOOL của nó), kết quả luôn đi vào **bản nháp** kèm validate + simulate + diff trình người dùng; **người dùng bấm Commit mới có hiệu lực** — lệnh gõ tay không bao giờ tự commit. Lệnh thiếu thông tin → hỏi lại ngay trong hộp bằng chip chọn; câu hỏi tra cứu ("leg nào lỗi nhiều nhất hôm nay?") trả lời tại chỗ kèm link sang Logs. Chi tiết UI: UI-SPEC §16, component AB.

## 5. Quy tắc UI (xây mới 100%, theo modern-web-guidance)

- Bỏ toàn bộ UI + theme cũ của smart-ai-router. Một bộ **design tokens** (`tokens.css`),
  `<meta name="color-scheme" content="light dark">` + `color-scheme: light dark` + `light-dark()` + toggle Sáng/Tối/Auto chống FOUC, hỗ trợ `<meta name="text-scale" content="scale">` và đơn vị `rem` + `min-block-size`.
- Component gốc thay hàng thủ công: `<dialog>` (`showModal()`, khóa cuộn nền qua `overscroll-behavior: contain`, cấm `body { overflow: hidden }`), **Popover API** tách 3 chế độ (`auto` + `commandfor`/`focusgroup` cho menu, `hint` + `interestfor` cho tooltip, `manual` + `ariaNotify()` cho toast; bọc Anchor Positioning trong `@supports`), `<progress>` cho quota/tiến trình/spinner, `<input type="checkbox" switch>`, form dùng `accent-color` + `:user-invalid` đồng bộ với `aria-invalid`.
- **Canvas bằng phần tử DOM** (không vẽ vào `<canvas>`): mỗi leg là một element có
  vai trò/tên/trạng thái bằng chữ; mỗi dây là danh sách có thứ tự — DOM order = thứ tự chạy;
  dây nối SVG chỉ trang trí, ẩn khỏi accessibility tree. Mục tiêu: agent đọc hiểu và
  thao tác được giao diện (Machine Experience), đồng thời đạt WCAG.
- Kéo sắp xếp lại gọi `moveBefore()` một lần khi `pointerup` (kèm fallback `insertBefore()` + thao tác phím thay thế); animation tôn trọng
  `prefers-reduced-motion`; panel co giãn bằng container queries; bảng/lane cuộn ngang bọc `tabindex="0" role="region"`.
- Trạng thái không bao giờ chỉ bằng màu: luôn kèm ký hiệu + chữ; tương phản chữ ≥ 4,5:1, UI/scrollbar ≥ 3:1 (đã kiểm chứng bằng test tự động trên `tokens.css`);
  hỗ trợ `@media (prefers-contrast: more)` và Forced Colors Mode.
- Hướng thẩm mỹ tham chiếu trend 2026 cho dev tools: barely-there/calm (Linear, Raycast),
  dark-first bằng tokens, bento cho trang tổng quan, command palette, progressive disclosure.

- **Dashboard — cache là chỉ số chi phí hạng nhất** (chỉ đạo 2026-11-19): cache liên quan trực tiếp
  tới chi phí nên phải hiện diện trong các biểu đồ: KPI cache hit rate + tiền tiết kiệm nhờ cache;
  biểu đồ chi phí theo thời gian có 2 đường (thực trả vs giả định không có cache, vùng chênh là tiền
  tiết kiệm) + đường cache hit %; bảng top leg có cột cache hit theo leg; có cảnh báo khi cache hit tụt bất thường. Bổ sung tham khảo dashboard XingChi (2026-11-19): token tuyệt đối tách Input/Output/Cache read/Cache write, RPM/TPM trực tiếp, và ô Theo provider kèm số dư ví từng provider.
- **Dashboard — hàng KPI 4 thẻ, CACHE HIT đứng đầu; request + token là số nhỏ trong thẻ cache hit** (chốt 2026-11-20): **(1) Cache hit** — số lớn % hit; số nhỏ bên trong: cache đọc + tiền tiết kiệm · số request · tổng tokens · live TPM (không còn thẻ Request/Tokens riêng); **(2) Chi phí hôm nay** — thực trả + giá không-cache + ≈đ/1M tokens + ≈đ/req; **(3) Lỗi 24h** — tổng lỗi tách 5xx/4xx/timeout; **(4) Chi phí mỗi lượt prompt** — đ/lượt trung bình + số lượt + lượt đắt nhất (chỉ số lượt prompt anh yêu cầu ở Logs, đưa lên Dashboard). Bốn thẻ ngang hàng một hàng; mobile lưới 2×2.
- **Dashboard — hoạt động trực tiếp** (chỉ đạo 2026-11-19): ngay dưới hàng KPI có panel "Hoạt động trực tiếp" để nhìn 5 giây biết router còn chạy không: cột **Request mới nhất** (dòng chảy SSE, mỗi dòng: giờ HH:MM:SS · client · đường đi rút gọn · badge kết quả · độ trễ · chi phí; lỗi cuối chặng tô đỏ nhẹ như ở Logs, failover cứu được giữ nền trắng) và cột **Lượt prompt mới nhất** (mỗi dòng: giờ · client · số request · tokens · **chi phí lượt** · kết quả; lượt đang chạy cập nhật tại chỗ). Có nút Tạm dừng/Dõi tiếp dòng chảy; bấm một dòng nhảy sang Logs đúng request/lượt đó. Đặc tả chi tiết: UI-SPEC §17.

## 6. Các hướng đã loại (để khỏi bàn lại)

- Cây điều kiện kiểu n8n (điều kiện trên từng dây rẽ nhánh) — quá phức tạp.
- Gom 4 dây loại request vào một template, hoặc một template chứa nhiều dây — loại (chốt lại 2026-11-19): **một template = đúng một dây**; tách dây theo loại request là đúng và giữ nguyên, template chỉ là dây có tên dùng chung, được gán theo ô (client × loại request).
- Luật lỗi toàn cục bao cả dây — phải riêng từng leg.
- Theme cũ của smart-ai-router; theme anime "Sakura" (đã vẽ sample, không hợp gu người dùng).
- Canvas tự do kiểu n8n (khối đặt tọa độ tùy ý, nối dây tay) — vị trí 2D không mã hóa được thứ tự duyệt và agent không đọc được thứ tự từ tọa độ. Nguyên tắc chốt 19/11/2026: **giao diện phục vụ agent trước** — canvas là lane/danh sách DOM có thứ tự; kéo thả chỉ để sắp xếp lại thứ tự trong dây.
- Studio chỉ hiện **một dây duy nhất kèm dropdown chọn template**, và hai biến thể đã thử tối 19/11/2026 — **xếp chồng dọc các leg** trong một dây, **3 cột thêm danh sách template bên trái** — đều bị loại. Bố cục chốt: **mọi template hiện cùng lúc, mỗi template một lane NGANG (leg xếp ngang trong lane), các lane xếp chồng lên nhau** (dây 2 dưới dây 1), lane là collapsible, inspector phải giữ nguyên (UI-SPEC §10). Lý do giữ lane ngang: ẩn dụ request chảy trái→phải trong một dây; trang hết trống nhờ chồng nhiều lane.

## 7. Điểm còn mở

- ~~Chốt theme cuối~~ ĐÃ CHỐT 2026-11-19: theme hiện đại sạch, sáng/tối theo design tokens.
- Nơi đặt repo thật: máy người dùng (D:/Code/nh-router + profile muse-bridge mới) hay phát triển tại workspace này rồi chuyển qua?
- ~~Stack backend: kế thừa FastAPI + uvicorn của smart-ai-router hay chọn lại?~~ ĐÃ CHỐT 2026-11-19 (xem mục 8).

## 8. Stack kỹ thuật (ĐÃ CHỐT 2026-11-19)

- **Frontend: TypeScript + Lit (Web Components) + Vite.** Lý do: thiết kế là DOM thật có thứ tự (DOM order = thứ tự chạy dây, mỗi leg là element có tên + trạng thái chữ cho agent đọc) — Lit render DOM thật, giữ được `moveBefore()` và tính agent-readable; `<dialog>`/Popover/container queries/View Transitions dùng native, không framework nào cản. `tokens.css` là hệ styling duy nhất (cộng `animation.css` tách riêng cho chuyển động, quyết định 2026-11-21 khi dự án đã vào dev) — không Tailwind/framework CSS. Kiểm thử: Vitest + Playwright.
  - **Quy tắc Lit / Web Components bắt buộc** (theo `modern-web-guidance`):
    1. **Không để ID cắt ngang Shadow DOM**: `aria-labelledby`, `aria-describedby`, `commandfor`, `popovertarget`, `interestfor` chỉ tìm ID trong cùng một cây DOM/Shadow Root — các component bố cục/danh sách/form của Lit ưu tiên render Light DOM (`createRenderRoot() { return this; }`) để giữ DOM phẳng cho agent và liên kết ID liền mạch, hoặc giữ trọn trigger + target trong cùng một Shadow Root (`attachShadow({ mode: 'open' })`, cấm `mode: 'closed'`).
    2. **`connectedMoveCallback()` cho `moveBefore()`**: khi di chuyển phần tử Lit bằng `moveBefore()`, trình duyệt không gọi `connectedCallback`/`disconnectedCallback` mà gọi `connectedMoveCallback()`; các component kéo thả phải cài đặt hook này nếu có state phụ thuộc vị trí DOM.
    3. **Styling xuyên biên Shadow DOM**: form control (`<button>`, `<input>`, `<select>`) trong Shadow DOM phải khai báo `font: inherit` (và `color: inherit` khi cần); **cấm dùng `:host-context()`** (chỉ có trên Chromium), thay bằng inherited CSS custom properties từ `tokens.css`.
- **Backend: Python + FastAPI + SQLite** — kế thừa smart-ai-router (adapter provider, failover, ghi log, tính tiền bê sang). API cho UI và bề mặt tool cho agent dùng chung một lớp service (đọc state / draft / validate / simulate / commit, khóa version lạc quan); live update bằng SSE. Một tiến trình phục vụ cả proxy lẫn file tĩnh UI.
- **Đã loại**: React/Vue (virtual DOM ngược triết lý DOM-cho-agent, phá moveBefore và thứ tự DOM); bê nguyên UI cũ của smart-ai-router; framework CSS đè lên hệ token.
