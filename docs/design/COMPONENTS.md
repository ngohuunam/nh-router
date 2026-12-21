# COMPONENTS — Component dùng chung NH Router

Đặc tả số đo cho các component dùng ở mọi trang. Màu/font lấy từ `UI-SPEC.md` + `tokens.css` —
file này chỉ quy định kích thước, trạng thái và hành vi của từng component.

## 0. Cấu trúc folder & quy trình phát triển (bổ sung 2026-11-21)

Bộ component phát triển theo quy trình **folder-mỗi-component**: mỗi component một folder độc lập
trong `ui/src/components/<nhóm>/<tên>/` gồm `spec.md` + `design.svg` + `nh-*.ts` (+ `*.styles.ts`/
`index.ts` khi tách), pipeline nghiệm thu `DESIGNED → SPECIFIED → IMPLEMENTED → TESTED → APPROVED`.
Quy tắc đầy đủ (cây folder, ánh xạ §A–AE → folder, light DOM bắt buộc, kỷ luật CSS) tại
`.\docs\design\COMPONENT-DEV-GUIDE.md`. Phân vai nguồn sự thật:

- **File này (§A–AE):** hình thức — số đo, biến thể, trạng thái, hành vi đặc tả.
- **`spec.md` trong folder:** hợp đồng chức năng (tag, props, events, a11y) + trạng thái nghiệm thu
  + sai lệch đã biết; trích dẫn §X, không chép lại số đo.
- **`design.svg` / `design-dark.svg` trong folder:** snapshot hình thức chốt (copy từ `docs/design/components/<tên>/`; xem quy tắc ưu tiên `modern-web-guidance` + `UI-SPEC.md` tại `COMPONENT-DEV-GUIDE.md`).
- Không có folder riêng: **M** (scrollbar — rule CSS trong `tokens.css`/`app.css`) và **I**
  (LIVE indicator ở shell `main.ts`; icon là quy ước Lucide).

## A. Nút bấm (Button)
- Chiều cao tối thiểu: **`min-block-size: 2rem`** (32px; bản nhỏ `1.75rem`/28px; trên `@media (pointer: coarse)` tối thiểu `2.75rem`/44px — tránh khóa `height` cố định để không cắt chữ khi zoom/scale), bo góc **8px**, padding ngang 14px, chữ **0.8125rem/600** (nhỏ: `0.75rem/600`), tối thiểu 24×24 CSS px trên desktop.
- Icon Lucide 16px (`aria-hidden="true"` khi đi kèm chữ) đi trước chữ, cách chữ 6px. **Không dùng emoji làm icon trong bản thật** (mockup chỉ là placeholder). Nút chỉ có icon bắt buộc có `aria-label`.
- Biến thể: Primary (nền `--accent-fill`, chữ trắng — tương phản ≥ 5,17:1 ở cả hai theme) · Secondary (nền `--surface`, viền `--border-strong` đạt ≥ 3:1) · Ghost (không nền, chữ `--accent`) · Danger (nền `--error-fill`, chữ trắng — ≥ 4,83:1) · Secondary-danger (viền `--border-strong`, chữ `--error-strong`) cho hành động như Hoàn tác.
- Hành vi & khai báo: luôn ghi rõ `type="button"` nếu không phải nút submit form; các nút mở/đóng dialog hoặc popover ưu tiên Invoker Commands (`commandfor` + `command`).
- Trạng thái: hover = `--accent-strong` / đậm hơn 1 nấc; `:focus-visible` = viền `--accent` + vòng 3px rõ nét; disabled = không nhận click nhưng giữ viền/nhãn đọc được.
- Mỗi màn hình chỉ có **một** nút Primary. Hành động phá hủy phải qua dialog xác nhận (mục H).

## B. Badge & trạng thái
- Pill **`min-block-size: 1.375rem`** (22px), bo 11px, chữ **0.6875rem/600** (11px), chấm trạng thái 6px (r=3) hoặc icon 11px (`aria-hidden="true"`) đi trước chữ.
- Họ màu theo ngữ nghĩa của UI-SPEC: success / error / warning / cache / info / neutral (nền tint nhạt, chữ đậm cùng họ đạt ≥ 4,5:1).
- Badge loại dây dùng bảng màu chain riêng (UI-SPEC §4).
- Trạng thái luôn là **chấm/icon + chữ**, không bao giờ chỉ màu.
- Badge đếm ngược (cooldown 42s) tự cập nhật theo giây, hết giờ tự chuyển về Active.
- **Pill "bắt buộc"**: biến thể nhỏ của badge (`min-block-size: 1.125rem`, họ error, chữ "bắt buộc") đặt cạnh nhãn trường/slot bắt buộc — ví dụ nhãn Template cho TEXT_TOOL trong dialog Thêm client và đầu cột TEXT_TOOL ở trang Clients. Luôn đi kèm hint giải thích vì sao bắt buộc.

## C. Form
- Nhãn (`<label for="...">`): **0.75rem/600** (12px), nằm trên ô trong DOM và hiển thị, cách ô 8px. Ô nhập: **`min-block-size: 2.25rem`** (36px; trên mobile và `@media (pointer: coarse)` nâng lên `2.75rem`/44px), bo **8px**, viền `--border-strong` (đạt ≥ 3:1), chữ `0.8125rem` (trên mobile đặt `font-size: max(1rem, 1em)` tức ≥ 16px để tránh iOS tự zoom khi focus).
- Các ô nhập mã định danh, slug, URL, Model ID, key/token: tắt tự sửa chữ với `autocorrect="off" autocapitalize="none" spellcheck="false"`.
- Gợi ý (hint): `0.6875rem` (11px) `--faint` (tương phản ≥ 4,5:1), dưới ô 6px, gắn vào ô qua `aria-describedby`.
- Lỗi: hiện **ngay dưới ô** (không dùng toast cho lỗi form), viền `--error` + chữ lỗi `0.6875rem` `--error-strong`. Dùng `:user-invalid` kết hợp đồng bộ ARIA (`accessible-error-announcement`): khởi tạo `aria-invalid="false"` trên mọi `input/select/textarea`, chỉ bật `aria-invalid="true"` và thêm ID khối lỗi vào `aria-describedby` khi `:user-invalid` khớp (qua listener `blur`, `input`, `change`, `invalid`, `reset`), thông báo qua **một** live region `aria-live="polite"` dùng chung toàn trang (và di chuyển focus tới ô lỗi đầu tiên khi submit lỗi).
- Focus: `:focus-visible` đổi viền `--accent` + vòng mờ 3px (độ tương phản ≥ 3:1).
- Select dùng cùng `min-block-size`/viền `--border-strong` với input, chevron ▾ bên phải màu `--muted`.
- Switch: dùng `<input type="checkbox" switch>` gốc kèm `accent-color: var(--accent)`, bọc trong `<label>` để vùng bấm ≥ `--target-size`; nạp có điều kiện `input-switch-polyfill` khi `!('switch' in HTMLInputElement.prototype)`.
- Checkbox/radio: `accent-color: var(--accent)`, vùng chạm `<label>` ≥ `--target-size` (44px trên touch).

## D. Điều khiển đặc thù của router
- **Segmented Allow/Block** (cổng thuộc tính): khung `min-block-size: 1.75rem` (28px; `pointer: coarse`: `2.75rem`/44px) nền `--surface-muted` bo 8; mỗi nửa tối thiểu ~63px bo 6. Mục đang chọn phải **nhìn phát biết ngay, không dựa vào màu đơn thuần**: Allow = nền `--success-fill` (`#047857`) đặc, chữ trắng **đậm**, thêm dấu **✓** trước chữ (5,48:1 ở cả hai theme); Block = nền `--error-fill` (`#dc2626`) đặc, chữ trắng đậm, thêm dấu **✕** trước chữ (4,83:1 ở cả hai theme). Mục không chọn = nền `--surface`, viền `--border-strong`, chữ `--muted`. Tuyệt đối không dùng nền tint nhạt cho trạng thái chọn (khó phân biệt — lỗi đã gặp ở bản demo). Kèm nhãn phụ bên phải: "đang chặn (khác mặc định)" / "mặc định từ catalog" để phân biệt giá trị kế thừa và giá trị ghi đè.
- **Tab pill**: dùng `<div focusgroup="tablist nomemory">` chứa `<button type="button" role="tab" aria-selected="...">` (đặt `focusgroupstart` lên tab đang chọn; cài fallback phím mũi tên khi `!('focusGroup' in HTMLElement.prototype)`), `min-block-size: 1.5rem` (24px; touch `2.75rem`/44px) bo 12; chọn = nền `--accent-fill` chữ trắng 600 kèm **gạch chân/viền dưới pseudo-element** (hiển thị rõ cả trong Forced Colors Mode); chưa chọn = nền `--surface-muted` chữ `--muted`. Panel tương ứng dùng `hidden="until-found"` (kèm `beforematch`) hoặc `hidden`.
- **Segmented khoảng thời gian** (1H/24H/7D/30D): khung `min-block-size: 1.875rem` (30px; touch `2.75rem`/44px) bo 8 viền `--border-strong`; mục chọn là ô con nền `--accent-fill` chữ trắng.
- Segmented luôn có đúng 1 mục được chọn.

## E. Bảng dữ liệu
- Header: `0.6875rem` (11px) viết hoa `--faint`, đường kẻ dưới `--border`. Hàng `min-block-size: 2.5rem` (40px; bản gọn `2.125rem`/34px; `pointer: coarse`: `3rem`/48px), kẻ dưới `--border`.
- Cột số căn phải; cột tên `0.75rem/600`; badge trong bảng dùng bản gọn `min-block-size: 1.25rem` (20px) chữ `0.625rem`.
- Hover hàng: nền `--surface-muted`. Hàng bấm được: cursor pointer, bấm mở chi tiết.

## F. Toast
- Dùng **`popover="manual"`** đặt cố định trong một container có ngữ nghĩa `<div role="region" aria-label="Thông báo">` ở góc phải dưới, rộng ~260–320px, bo 10, nền `--surface`, viền theo họ ngữ nghĩa (`--cache-border`, `--error-border`), đổ bóng `--shadow`.
- Tiêu đề `0.6875rem/600` + dòng phụ `0.625rem` `--muted`. **Mọi toast đều có nút ✕ đóng** keyboard-focusable (`popovertargetaction="hide"` hoặc handler đóng; vùng bấm tối thiểu 28px trên desktop / 44px trên touch) để người dùng tắt chủ động bất cứ lúc nào.
- **Khả năng tiếp cận & Ngữ cảnh modal**: thông báo nội dung bằng `ariaNotify()` (chỉ đọc phần chữ thông báo, thêm "Có hành động" nếu có nút phụ ngoài nút đóng; fallback qua live region `aria-live="polite"`). **Không bắn toast nền khi đang có modal `<dialog>` mở** (đưa vào hàng đợi chờ modal đóng vì nền lúc đó bị `inert`). Nếu người dùng đóng thủ công toast đang giữ focus, chuyển focus sang toast kế tiếp hoặc trả về phần tử focus trước đó.
- Thời gian hiện (chốt 2026-11-19): toast thành công/thông tin tự tắt sau **8 giây**, nhưng **tạm dừng đếm ngược chừng nào focus bàn phím đang nằm trong toast** (chỉ đếm tiếp khi focus rời khỏi toast). **Toast lỗi KHÔNG BAO GIỜ tự tắt** — chỉ mất khi người dùng bấm ✕ hoặc "Tắt hết", vì lỗi xảy ra lúc người dùng không nhìn trang mà tự ẩn thì coi như mất thông tin lỗi.
- Không giới hạn trần số toast chồng mặc định (`maxVisible = 0`), nhưng giới hạn chiều cao vùng chồng (`max-block-size: min(22rem, 45dvh)`, `overflow-y: auto; overscroll-behavior: contain`) để không kéo dài che hết chiều cao trang khi có nhiều toast; caller có thể đặt `maxVisible > 0` nếu cần giới hạn số lượng. Khi đang hiện **từ 2 toast trở lên**, phía trên chồng toast có nút nhỏ **"Tắt hết"** (`position: sticky; top: 0`) — một bấm dọn sạch cả chồng (kể cả toast lỗi), tránh cảnh toast che hết tầm nhìn mà tắt từng cái không kịp.

## G. Trạng thái rỗng (Empty state)
- Giữa ô: icon Lucide 32px viền `--faint` (hoặc vòng tròn minh họa), tiêu đề `0.8125rem/600`, mô tả `0.6875rem` `--muted`, nút hành động Primary bản nhỏ ở dưới. Văn án phải nói rõ "chưa có gì + cách tạo".

## H. Dialog
- Dùng thẻ `<dialog>` gốc mở bằng `showModal()` hoặc `command="show-modal" commandfor="..."`, Popover cho menu/tooltip — không tự chế modal div; **không** thêm `role="dialog"`, `aria-modal`, focus trap thủ công hay listener `Esc` tay.
- Gán tên cho dialog bằng `aria-labelledby` trỏ vào tiêu đề; đặt `autofocus` vào control/ô nhập đầu tiên (hoặc nút an toàn "Hủy" trong dialog xác nhận phá hủy). Dùng `closedby="any"` cho dialog thông tin/xem trước (kèm fallback `pointerdown`+`pointerup` ngoài `getBoundingClientRect()` khi `!('closedBy' in HTMLDialogElement.prototype)`), và `closedby="none"` + sự kiện `cancel` cho form có thay đổi chưa lưu. Luôn reset `dialog.returnValue = ''` trong sự kiện `close`.
- Rộng **560px** (form) / **720px** (nội dung rộng), bo **14px**, padding 20px, backdrop `rgba(15,23,42,.5)`. Đặt `display` cho dialog mở bằng selector `dialog[open]` (không đặt `display` trực tiếp lên `dialog`).
- Tiêu đề `0.875–1rem/700`; chân dialog: nút Hủy (Secondary, `type="button"` hoặc `command="close"`) bên trái cụm nút phải, nút xác nhận bên phải; xác nhận phá hủy dùng nút Danger và câu chữ nói đúng hậu quả ("Xóa khỏi bản nháp", không viết chung chung "OK").
- **Khóa cuộn nền thuần CSS (CẤM khóa `body`)**: giữ trang nền đứng yên khi modal mở bằng `dialog:modal { overscroll-behavior: contain; }` và `dialog::backdrop { overflow: hidden; overscroll-behavior: contain; }` (khai báo sẵn trong `tokens.css`). **Tuyệt đối KHÔNG** đặt `overflow: hidden` hoặc `position: fixed` lên `html`/`body` (gây giật thanh cuộn ngang và làm hỏng `position: sticky`). Nội dung dài bên trong dialog thì cuộn trong chính `<dialog>`, không cuộn trang.

## I. Khác
- **LIVE indicator**: chấm 10px `--success` + chữ "LIVE" 12px cùng màu, ở topbar.
- **Tooltip biểu đồ**: nền `#0f172a` chữ `#e2e8f0` (dark: nền `#1e293b` viền `#334155`), bo 8, chữ 10–11, luôn có nhãn chữ đi kèm màu.
- **Skeleton**: khối nền `--surface-muted` nhấp nháy nhẹ (tôn trọng prefers-reduced-motion thì đứng yên).
- **Icon**: bộ **Lucide**, lưới 24, stroke 2, kích thước 16px (trong nút/chữ) và 20px (độc lập), màu `currentColor`.

## J. Popover
- Dùng **Popover API** gốc cho mọi lớp nổi nhỏ — không tự chế div nổi, không dùng `<dialog>` cho việc này. Phân tách rõ 3 chế độ theo chức năng:
  - **Menu hành động** (`popover="auto"`): rộng 200–240px, bo 10, viền `--border`, đổ bóng `--shadow`. Mở bằng Invoker Commands (`commandfor` + `command="toggle-popover"`, đặt popover ngay sau trigger; **không** dùng `popovertarget` chung với `commandfor`). Bên trong bọc bằng `<div focusgroup="menu nomemory">` chứa `<button type="button">` (`min-block-size: 2rem`, trên touch `2.75rem`/44px, icon Lucide 16 + chữ `0.8125rem`); mục nguy hiểm chữ `--error-strong` và tách nhóm bằng `<hr>` nguyên bản (không dùng `<div>`); mục đang trỏ nền `--surface-muted`. Cài fallback gán `role="menu"`/`role="menuitem"` + `ArrowUp`/`ArrowDown`/`Home`/`End` khi `!('focusGroup' in HTMLElement.prototype)`.
  - **Tooltip** (`popover="hint"`): nền `#0f172a` chữ `#e2e8f0` (dark: nền `--surface-muted` viền `#334155`), bo 8, chữ `0.6875rem`, rộng tối đa 240px; kích hoạt bằng `interestfor` với `--interest-delay-start: 0.3s`, ẩn ngay khi rời (nạp có điều kiện polyfill `interestfor` khi `!('interestForElement' in HTMLButtonElement.prototype)` và chuyển `popover="auto"` trong `beforetoggle` cho toggletip trên trình duyệt chưa hỗ trợ `popover="hint"`). Dùng `popover="hint"` để khi hover tooltip không đóng menu `auto` đang mở; chỉ chứa giải thích — không chứa nút bấm; gắn `aria-describedby` (nếu trigger có hành động riêng) hoặc `aria-labelledby` (nếu trigger là nút chỉ có icon).
  - **Dropdown chọn nhanh** (`popover="auto"`): mục `min-block-size: 2.125rem`–`2.75rem` 2 dòng (tên `0.75rem/600` + mô tả `0.625rem` `--muted`); có ô tìm lọc `<search>` ở đầu khi danh sách > 8 mục; mục không chọn được xám (`aria-disabled="true"`) kèm lý do.
- **Định vị & Animation Top Layer**:
  - CSS Anchor Positioning (`inset: auto; margin: 0; position-area: block-end span-inline-end; position-try-fallbacks: flip-block, flip-inline, flip-block flip-inline;`) bắt buộc bọc trong `@supports (position-area: block-end)` (hoặc dùng polyfill có điều kiện `@oddbird/css-anchor-positioning` với `anchor-name` tường minh) để không làm popover tụt về `(0, 0)` trên trình duyệt chưa hỗ trợ `position-area`.
  - Animation vào/ra 150ms bằng `@starting-style` bắt buộc liệt kê `display, overlay` trong `transition-property` và đặt **`transition-behavior: allow-discrete;` ở dòng tách riêng sau `transition`** (không gộp vào shorthand `transition` kẻo trình duyệt cũ hủy cả rule). Tắt transform/chuyển động khi `prefers-reduced-motion: reduce`.
- Hành vi bàn phím: `↑` `↓` `Home` `End` di chuyển, `Enter`/`Space` chọn, `Esc` đóng và trả focus về phần tử mở; chỉ 1 popover `auto` mở tại một thời điểm.

## K. Collapsible (thu gọn / mở rộng)
- **Hai biến thể chuẩn (cấm dùng `grid-template-rows: 0fr` đơn thuần khiến phần tử ẩn vẫn nhận `Tab`):**
  - **Khối thu gọn chuẩn** (hàng chi tiết Logs, mục nâng cao trong form khai báo leg): dùng thẻ `<details>` + `<summary>` gốc (`min-block-size: 2.5rem`/40px, `list-style: none`, chevron `::before` xoay 200ms); nội dung trong `details::details-content` mở bằng `interpolate-size: allow-keywords` + `transition: block-size, content-visibility, display` + `transition-behavior: allow-discrete` (dưới `prefers-reduced-motion: no-preference`).
  - **Đầu lane Studio** (header có nút phụ như tay kéo `⋮⋮` và menu `⋮` độc lập): dùng `<button type="button" aria-expanded>` `min-block-size: 2.5rem` (40px), đặt thuộc tính `hidden="until-found"` lên phần thân khi đóng (giữ DOM sạch khỏi thứ tự `Tab` nhưng vẫn tìm được bằng `Ctrl+F`), kèm listener `beforematch` để tự mở lane và cập nhật `aria-expanded="true"`.
- Khi THU GỌN vẫn phải hiện **tóm tắt quan trọng** ở đầu mục: số lượng (3 leg), tỉ lệ thành công, và **badge lỗi nếu có** — cấm thu gọn mà giấu mất lỗi.
- Trạng thái thu/mở của từng mục được nhớ cho lần mở sau. Mặc định: mục có lỗi hoặc đang sửa thì MỞ; mục ổn định, ít dùng thì THU GỌN.
- Riêng lane Studio: đầu lane có thêm **tay kéo ⋮⋮** ở mép trái để kéo sắp xếp thứ tự lane trong chồng (kéo dọc; thay thế bằng mục "Đưa lên / Đưa xuống" trong menu ⋮ của lane) — thứ tự lane qua bản nháp, xem UI-SPEC §10.

## L. Loading state (trạng thái tải)
- Chỉ hiện loading khi chờ **quá 300ms** (tránh chớp). Ba trạng thái phải phân biệt rõ: ĐANG TẢI (skeleton) · RỖNG (mục G) · LỖI TẢI (khối lỗi + nút Thử lại).
- **Skeleton giữ đúng khung thật** (`min-block-size` ô KPI 96px, hàng bảng đúng chiều cao hàng) để layout không nhảy (CLS = 0). Biến thể: ô KPI, biểu đồ (khối + trục), hàng bảng, dòng chữ. Hiệu ứng nhấp nháy opacity chu kỳ 1.2s; `prefers-reduced-motion` thì đứng yên. (Mục I chỉ còn là ghi chú ngắn trỏ về mục này.)
- **Nút đang xử lý**: spinner 14px thay icon, chữ đổi sang dạng "Đang lưu… / Đang mô phỏng…", nút bị khóa nhưng **giữ nguyên chiều rộng** (`min-inline-size`).
- **Thanh tiến trình & Spinner dùng `<progress>` gốc**: thanh mảnh 2–3px màu `--accent` ở đỉnh trang (commit/tải trang) và loading spinner dùng `<progress>` không có `value` (không gán `tabindex`; tách riêng rule `::-webkit-progress-value` và `::-moz-progress-bar`, cấm gộp chung một selector). Dưới `prefers-reduced-motion: reduce`, **giảm tốc độ animation** (ví dụ `6s–10s`), tuyệt đối không đặt `animation: none` trên `:indeterminate` vì sẽ làm thanh tiến trình rộng `0px` trên Chromium.
- **Mất kết nối LIVE**: badge LIVE đổi thành badge warning "Đang kết nối lại… (lần n)"; dữ liệu cũ hiển thị mờ 60% kèm mốc giờ "dữ liệu lúc HH:MM". Số trực tiếp (RPM/TPM) giữ số cũ + mốc giờ, không nhảy về 0.
- Cấm spinner toàn màn hình che dữ liệu đã có: tải thêm vùng nào thì chỉ vùng đó loading.

## M. Scrollbar (thanh cuộn)
- Mọi vùng cuộn dùng thanh cuộn mảnh **10px** (dọc và ngang như nhau), con trượt bo tròn 5px, **rãnh trong suốt**.
- Màu có token riêng trong `tokens.css` đạt tương phản ≥ 3:1 so với nền khi rãnh trong suốt: `--scrollbar-thumb` / `--scrollbar-thumb-hover` — sáng: `#64748b` / `#475569`; tối: `#64748b` / `#94a3b8` (kèm `@media (prefers-contrast: more)` chuyển `#000000`/`#ffffff` và `@media (forced-colors: active)`). Đang kéo = màu hover.
- Cách cài chuẩn (bắt buộc để không vô hiệu hóa fallback): đặt `scrollbar-width: thin; scrollbar-color: var(--scrollbar-thumb) transparent;` trên `:root, .scroller` (**cấm** áp lên `*`), và bọc khối `::-webkit-scrollbar` trong `@supports not (scrollbar-color: auto)` kèm `scrollbar-width: auto;` (vì trên Chromium, bất kỳ `scrollbar-width`/`scrollbar-color` khác `auto` nào đều tắt hoàn toàn `::-webkit-scrollbar`). Không animate hoặc transition `scrollbar-color`.
- `scrollbar-gutter: stable` ở các vùng cuộn chính để nội dung không giật khi thanh cuộn xuất hiện/biến mất.
- Nơi áp dụng: canvas Studio (2 chiều), bảng Logs, danh sách trong dropdown/popover, ô xem log chi tiết, panel inspector.
- Cấm: ẩn hẳn thanh cuộn (người dùng phải nhận ra là cuộn được), và không style quá tay (không hình nền, không nút mũi tên riêng).

## N. Thanh trạng thái quy trình (Process bar)
- Thanh ngang cao **46px**, bo 10, nền/viền theo họ ngữ nghĩa, xuất hiện theo ngữ cảnh ở đầu hoặc cuối vùng làm việc. Hai biến thể đã dùng:
  - **Thanh bản nháp** (info): icon + "Bản nháp #n — k thay đổi chưa commit" + tóm tắt thay đổi dạng chữ + cụm hành động ở phải (Hủy / Xem diff / Mô phỏng / Commit). Luôn hiện khi có nháp.
  - **Thanh kết quả mô phỏng** (cache/success): "Mô phỏng lúc HH:MM:" + kết quả từng dây dạng chữ + trạng thái sẵn sàng commit ở phải.
- Nguyên tắc: thanh này là phần tử DOM dạng chữ đầy đủ (agent đọc được số thay đổi và kết quả), không phải banner trang trí.

## O. Thẻ leg & chip năng lực (trên canvas Studio) — component riêng của "node"
Trong mô hình này node = leg (Provider + Model); thẻ leg là component riêng, có hình đặc tả trực quan `mockups/05-components/components-leg-card-light-current.svg`.
- **Thẻ leg** 158×64, bo 10, viền `--border`. Cấu trúc: tay kéo ⋮⋮ ở mép trái (kéo đổi thứ tự, hoặc phím ↑ ↓) · hàng 1: chấm trạng thái + tên 12/700 + "Prov X · n keys" 10px mờ + menu ⋮ (mục J) ở phải · hàng 2: icon năng lực + icon notice trạng thái (nếu có) · hàng 3: số liệu 24h 10px (req · lỗi · cache) khi active. Bấm vào thẻ = chọn leg, inspector mở chi tiết.
- Thẻ leg chỉ có MỘT hình thức: thẻ 158×64 xếp NGANG trong lane của Studio (một biến thể "hàng dọc đầy cột" đã thử tối 19/11/2026 và bị loại cùng bố cục dây xếp dọc — không dùng).
- **Trạng thái của thẻ** (một component duy nhất, cấm fork theo trạng thái): Active (chấm xanh) · Đang chọn (viền accent 2px) · Cooldown key (nền `--warning-bg`, dòng "cooldown key i/n · Ns" đếm ngược) · Tạm dừng (mờ 75%, "đã tạm dừng — bị bỏ qua") · Mới trong nháp (viền accent nét đứt + nhãn "+ NHÁP") · Lỗi gần đây (nền `--error-bg`, dòng lỗi % theo cửa sổ 15 phút) · Bị cổng chặn — CHỈ hiện ở chế độ mô phỏng/xem trước (viền đứt xám + lý do), lúc chạy thật leg bị chặn chỉ đơn giản không được chọn · Dùng chung nhiều dây (nhãn "dùng chung") · Skeleton giữ đúng 158×64 (mục L).
- **Icon năng lực (0.9.2)** 20×20, bo 4, nền `--surface-muted`, icon 12px: năng lực CÓ và được Allow. Năng lực bị cổng chặn: nền `--error-bg`, chữ `--error-strong`, thêm gạch chéo đỏ. Năng lực không có: không hiện icon (phân biệt rõ với bị chặn). Mỗi icon là trigger của `nh-popover` tooltip nêu tên năng lực và trạng thái ("Công cụ · không hỗ trợ"); `aria-label` đầy đủ, bàn phím focus được. Không còn nhãn chữ TEXT/TOOL/VISION/IMAGE/VIDEO.
- **Notice trạng thái (0.9.2):** cooldown (icon đồng hồ, tông cảnh báo), tạm dừng/bị bỏ qua (icon pause, tông mờ), cổng chặn (icon khiên, tông lỗi), lỗi gần đây (icon cảnh báo, tông lỗi) đều là icon 12px + `nh-popover` tooltip chứa nguyên văn thông báo (thời gian cooldown, lý do tạm dừng/cổng chặn, tỷ lệ lỗi 15 phút kèm số liệu). Hover/focus mới hiện; touch target 44px ở `pointer: coarse`. Thẻ active chỉ còn dòng số liệu 24h dạng chữ.
- **Biến thể catalog**: dạng hàng cao 56px trong ngăn catalog (cùng dữ liệu, hiển thị dạng danh sách + nút "+ Thêm"); leg đã có trong dây thì hàng mờ + ghi lý do, không cho thêm trùng.
- Quy tắc: tên leg là định danh hiển thị chính và chỉ đổi ở trang Providers & Keys; thẻ không chứa nút hành động ngoài menu ⋮; agent và người dùng luôn nhìn cùng một thẻ (agent sửa qua API, thẻ tự cập nhật theo sự kiện).
- **Đầu lane** là biến thể của collapsible (mục K): nền tint theo loại dây, bên phải luôn có badge tóm tắt (số leg · tỉ lệ thành công/lỗi · cache).

## P. Trình sửa chuỗi bước (Step chain editor) — trong dialog kịch bản lỗi
- Một chuỗi = hàng chip `min-block-size: 1.75rem` (28px; touch `2.75rem`/44px) nối bằng mũi tên →, là **danh sách DOM có thứ tự** (kéo hoặc ↑ ↓ để xếp lại; agent đọc/sửa được từng bước).
- Chip bước: nền `--surface`, viền `--border-strong`, chữ `0.75rem/600`; tham số nằm trong chip và bấm vào sửa được (Thử lại ×**n**, Cooldown **Ns**). Bước kết thúc "Dừng" là chip nền `--text` chữ `--surface` (đảo màu rõ nét ở cả Light & Dark). Bước đặc biệt (Đánh dấu key chết) là chip thường nhưng không thể đứng cuối chuỗi.
- Nút **"+ bước"** ở cuối chuỗi: viền đứt, mở popover (mục J) liệt kê các bước có thể thêm. Mỗi chip có ✕ để gỡ bước.
- Dòng trạng thái hợp lệ ở chân dialog (✓ xanh / ⚠ chỉ rõ hàng chưa hợp lệ) thuộc về editor này: chuỗi hợp lệ khi kết thúc bằng Leg kế hoặc Dừng.

## Q. Nút liên kết ngoài (External link button)
- Biến thể của Secondary (mục A) dành cho hành động **rời app**: nhãn + icon ↗ (Lucide `external-link`), chữ màu accent. Ví dụ duy nhất hiện tại: "Nạp ví ↗" trên thẻ provider.
- Hành vi: mở URL ở **tab mới** (`target=_blank rel=noopener`); đích đến phải do người dùng cấu hình trước (URL nạp ví trong form provider) — không hardcode. Chưa cấu hình đích thì **không hiện nút**, không hiện nút mờ.
- Không bao giờ dùng cho hành động nội bộ; hành động rời app phải nhìn khác hẳn hành động trong app.

## R. Trường & hàng bí mật che (Masked secret)
- Dùng cho API key ở mọi nơi xuất hiện (hàng key ở Providers & Keys, ô nhập key trong form leg): giá trị luôn hiển thị dạng `sk-••••••••x7f2` — chỉ 4 ký tự cuối, phần giữa là • cố định, không lộ độ dài thật.
- Hành động **Hiện key**: bắt buộc xác nhận, hiện tối đa 30 giây rồi tự che lại, và **ghi vào lịch sử xem** (ai xem, khi nào). Sao chép key đi qua nút riêng, không cần hiện key.
- Nút **Sao chép** (dùng chung cho key, token client, mã request, JSON): khai báo Invoker Commands (`type="button" command="--copy" commandfor="<id>"`) dùng `navigator.clipboard.writeText()`, kèm bubble `<span role="status">` đứng ngay sau nút và ẩn bằng `opacity: 0` (cấm `display: none`/`visibility: hidden` để screen reader vẫn đọc được); khi thành công đổi icon sang ✓ trong 2 giây và **không disable nút** để giữ focus bàn phím.
- Ô nhập key mới: nhập xong là che ngay; không có trạng thái "hiện sẵn" trong form. Agent không bao giờ nhận được giá trị key đầy đủ qua bề mặt dữ liệu — chỉ nhận dạng che + 4 ký tự cuối.
- **Ngoại lệ — token client KHÔNG thuộc component này**: token client chỉ là định danh xác thực client gọi tới, không phải bí mật. Nó dùng cùng kiểu hiển thị rút gọn cho gọn bảng, nhưng "Hiện token" mở ngay không xác nhận, không tự che, không ghi lịch sử; sao chép tự do. Đừng áp kỷ luật của mục R lên token client.

## S. Vùng nguy hiểm trong form sửa (Danger zone)
- Khối ở cuối form Sửa (provider, leg), nền `--error-bg` bo 10, tiêu đề + mô tả hậu quả bằng chữ cụ thể (không viết chung chung "hành động này nguy hiểm").
- Nút xóa nằm trong vùng này theo kiểu Danger (mục A) và mở dialog xác nhận (mục H) ghi rõ hậu quả.
- Trạng thái **bị khóa kèm lý do** là một phần của component: khi chưa đủ điều kiện xóa (provider còn leg, leg còn nằm trong dây), nút bị disabled và dòng chữ ngay dưới ghi rõ đang vướng ở đâu — không để người dùng bấm rồi mới biết.

## T. Thanh quota (Quota bar)
- Dùng thẻ **`<progress value="..." max="...">`** gốc (`appearance: none`, `border: 0 solid`, `overflow: clip`) để screen reader có sẵn `role="progressbar"` và giá trị hiện tại, đi kèm `<label>`/`aria-labelledby`. Track `min-block-size: 8px` bo 4 nền `--surface-muted`; tách riêng 2 rule `::-webkit-progress-value` và `::-moz-progress-bar` (cấm gộp chung một selector), màu theo mức: < 85% `--success` · ≥ 85% `--warning` · 100% `--error`. **Luôn kèm chữ** ngay cạnh/dưới thanh: "17.600 / 20.000 req · còn 12 ngày tới reset" — không bao giờ chỉ nhìn màu.
- Dùng ở: đầu thẻ provider subscription (Providers & Keys), ô Theo provider ở Dashboard, và ô cần chú ý khi quota ≥ 85% hoặc cạn.
- Hết quota (100%): thanh đầy màu error + chữ "đã hết quota — leg bị bỏ qua tới ngày reset".
- **Biến thể không rõ số (mặc định với subscription)**: khi provider không báo mức dùng, KHÔNG vẽ thanh — hiện dòng chữ "quota do provider tự tính" và, nếu có, số router tự đếm ghi nhãn "tham khảo". Thanh chỉ xuất hiện khi có số do provider báo, luôn ghi nguồn + giờ lấy.

## U. Hàng tài khoản OAuth (OAuth account row)
- Hàng đăng nhập dạng tài khoản, dùng ở Providers & Keys và form leg — khác hàng key (mục R): hiện **định danh tài khoản** (email rút gọn) + badge trạng thái kết nối: "● Đã kết nối" (success) · "Cần đăng nhập lại" (warning, kèm nút Đăng nhập lại mở luồng OAuth) · "Đã ngắt kết nối" (muted).
- Không có giá trị bí mật nào để hiện/che ở hàng này: token OAuth không bao giờ hiển thị trong UI và agent không tiếp cận được token.
- Khi tài khoản mất kết nối, mọi leg dùng tài khoản đó hiện trạng thái suy giảm tương ứng ở Studio (bị bỏ qua, không tính lỗi).

## V. Ô đường đi (Path cell) — trong bảng Logs
- Ô bảng hiển thị hành trình của 1 request dạng chữ nén: các leg nối bằng "→", kết quả của từng leg nằm ngay sau tên leg — "A-1 ✕ 5xx → B-1" (failover kèm lớp lỗi), "A-2 ⛔ cổng: TEXT Block → B-1" (cổng chặn hiện chữ xám + ghi thuộc tính nào chặn, không tính lỗi), đi thẳng thì chỉ "A-1".
- Dài quá 3 leg thì rút gọn "… (+n leg)", toàn trình đầy đủ nằm ở hàng mở rộng. Mọi leg đều lỗi (hết dây) thì cả ô dùng họ màu error.
- Là chữ thuần có cấu trúc cố định để agent đọc được toàn bộ đường đi từ ô này.

## W. Hàng tổng hợp (Aggregate row) — lượt prompt trong Logs
- Hàng cha trong bảng Logs ở chế độ gom nhóm: hiển thị **tổng thật** của các request con (số request · tokens vào/cache/ra · chi phí · giá gốc · tiết kiệm %) — không phải số của một request lẻ.
- Kết quả của hàng cha suy từ con: chỉ lỗi khi MỌI request con đều lỗi; có failover/thử lại thì ghi chú kèm theo. Mở rộng hàng cha = danh sách request con (mục X áp dụng ở cấp request; ở cấp lượt, con là các request với ô đường đi của chúng).
- Khóa gom là `turn_id` trong một `session_id`; session chỉ là khóa lọc, không phải chế độ xem riêng (Logs chỉ có 2 chế độ: request và lượt). Xuất dữ liệu tôn trọng chế độ xem: đang ở chế độ lượt thì 1 dòng xuất = 1 hàng tổng hợp.
- **Lượt dài 20–30+ request**: danh sách con nạp theo đợt **10** — mở hàng cha chỉ dựng 10 con đầu, cuối danh sách có nút Secondary nhỏ **"Hiện thêm 10 (còn n)"**; đầu vùng mở rộng có dòng tổng của lượt để đối chiếu. Số thứ tự con dùng "#n" thường. Không dựng toàn bộ con một lúc (cùng nguyên tắc lazy với thanh phân trang mục AD). Vùng mở rộng **không** đặt max-height và **không** cuộn riêng (chốt 2026-11-19): cuộn bằng trang chính — tránh kẹt cuộn lồng và giữ DOM phẳng cho agent đọc; chính nút nạp theo đợt là cơ chế khống chế độ dài.

## X. Danh sách lần thử (Attempt list) — chi tiết 1 request trong Logs
- Trong hàng mở rộng của 1 request: mỗi lần thử là một dòng đánh số ①②③ — leg · key dạng che (mục R) · kết quả + thời gian chờ · **hành động mà kịch bản lỗi của leg đã thực hiện** ("timeout → Thử lại ×1", "→ chuyển Leg kế"). Dòng cuối là kết quả chung; quyết định cổng liên quan ghi thành dòng riêng ngay dưới danh sách.
- Đây là nơi kịch bản lỗi riêng từng leg (mục P) trở nên đối chiếu được với hành vi thật.
- Phụ thuộc dữ liệu attempt-level ở backend (xem UI-SPEC §14 — repo cũ chỉ ghi route cuối); khi chưa có dữ liệu lần thử, khu vực này hiển thị `route_reason` của route cuối thay thế.

## Y. Nhãn gắn (Tag) — cho request / lượt trong Logs
- Chip cao **20–22px** bo tròn: chấm màu (bảng 8 màu cố định) + chữ nhãn; màu chỉ để phân loại nhanh, nghĩa nằm ở chữ. Chip trong bảng (chế độ xem) không có ✕; chip trong khu vực sửa (chi tiết log) có ✕ để gỡ.
- Nút **"+ Tag"** viền đứt mở popover (mục J): ô tìm + danh sách tag sẵn có dạng tick chọn (gắn/gỡ có hiệu lực ngay) + dòng tạo tag mới từ chính chữ đang gõ.
- Tag tồn tại ở **hai cấp riêng**: tag của request và tag của lượt; bộ lọc Tag của Logs lọc được cả hai cấp. Agent đọc/gắn tag qua cùng bề mặt dữ liệu với người dùng.
- Backend phải lưu tag riêng theo request/lượt (dữ liệu mới — repo cũ chỉ có tag cho client, chưa có cho log).

## Z. Ô gán template (Assignment cell) — ma trận client × loại ở trang Clients
- Một `<select>` nằm trong ô bảng (`min-block-size: 1.875rem`/30px, trên `pointer: coarse` theo `--target-size` 44px, bo 8, nền `--surface-muted`, viền `--border-strong`, chữ `0.75rem`): giá trị là tên template (Chuẩn / Tiết kiệm / Vision mạnh…) hoặc trạng thái rỗng **"— chưa nối"** (chữ `--faint`, nghĩa là client không có dây cho loại đó).
- Ô thuộc cột bắt buộc (**TEXT_TOOL**): **không render `<option>` "— chưa nối"** trong `<select>` (chỉ liệt kê các template hiện có, nhất quán với dialog Thêm client ở UI-SPEC §15; không để người dùng chọn rồi giật ngược giá trị). Ba cột còn lại có `"— chưa nối"` để chọn tự do.
- Mọi thay đổi ở ô đi vào bản nháp chung (thanh nháp mục N) và chỉ có hiệu lực sau Commit — giống hệt sửa dây ở Studio.
- Là phần tử DOM có nhãn đầy đủ ("TEXT_TOOL của Claude Code: Chuẩn") để agent đọc và thao tác qua bề mặt dữ liệu, không phải ô vẽ.

## AA. Hộp ghi chú ngữ nghĩa (Note box) — trong form / dialog / trang
- Hộp tĩnh cao tối thiểu 30px, bo 8, nền tint + viền cùng họ ngữ nghĩa (info `--info-bg`/`--info-border`, warning `--warning-bg`/`--warning-border`), chữ 11–12, có icon/chữ dẫn ("Token tự sinh khi lưu — …").
- Dùng cho thông tin cố định người dùng cần thấy trước khi hành động (khác Toast mục F là thông báo sau hành động; khác thanh trạng thái mục N là theo tiến trình). Ví dụ: ghi chú token trong dialog Thêm client, ghi chú "request thuộc loại chưa nối trả lỗi ngay" dưới bảng Clients.
- Nội dung là chữ đầy đủ, không rút gọn, để agent đọc được nguyên văn.

## AB. Thẻ xác nhận lệnh AI (AI command card) — trong palette ⌘K
- Thẻ hiện kết quả phân tích một câu lệnh ngôn ngữ tự nhiên (UI-SPEC §16): tiêu đề "Đã hiểu thành N hành động", danh sách hành động **đánh số** viết bằng câu chữ đầy đủ (đối tượng + vị trí + giá trị), mỗi dòng có trạng thái riêng (sẵn sàng / bị validate chặn kèm lý do đỏ).
- Dòng kết quả mô phỏng nằm dưới danh sách (như thanh mô phỏng mục N, dạng thu gọn trong thẻ); chân thẻ: **Commit** (Primary; biến thể nguy hiểm khi có hành động phá hủy) / Xem diff / Hủy.
- Biến thể **hỏi lại**: thay danh sách bằng một câu hỏi + hàng chip chọn (chip 28px như mục P); chọn chip là tiếp tục phân tích, không phải commit.
- Biến thể **trả lời tra cứu**: thay danh sách bằng đoạn trả lời số liệu + nút mở trang liên quan; không có nút Commit.
- Mọi chữ trong thẻ là văn bản đầy đủ để người dùng đọc kỹ trước khi commit — không icon-only, không viết tắt tên đối tượng.

## AC. Dropdown chọn (Select) — ô chọn một giá trị và danh sách mở của nó
- Dùng thẻ `<select>` gốc. **Trạng thái đóng được style đầy đủ** theo hệ token (dưới đây); **danh sách mở giữ dạng native của hệ điều hành** — customizable select (`appearance: base-select`, `::picker(select)`) đã thử ở bản demo 2026-11-19 và **làm vỡ hiển thị option trên Chrome hiện hành** (option flex/::checkmark chưa ổn định) nên đã gỡ; chỉ áp dụng lại khi tính năng này ổn định và đã kiểm chứng trên bản dựng thật. Không tự chế listbox bằng div (mất ngữ nghĩa và thao tác bàn phím cho agent/người dùng).
- **Trạng thái đóng**: như ô nhập mục C — `min-block-size: 2.25rem` (36px; bản trong ô bảng của mục Z: `1.875rem`/30px; trên `pointer: coarse`: `2.75rem`/44px), viền `--border-strong`, bo 8, chữ `0.8125rem` (mobile `max(1rem, 1em)`), icon chevron 14px ở phải (vẽ bằng `::picker-icon` hoặc nền SVG), giá trị "— chưa nối" hiện chữ `--faint`.
- **Danh sách mở**: hiện tại là danh sách native (xem ghi chú trên). Thiết kế đích khi customizable select ổn định: nền `--surface`, viền `--border`, bo 10, đổ bóng `--shadow`, đệm 6px; mỗi option `min-block-size: 2rem` (32px) bo 6, chữ `0.8125rem`; hover = nền `--surface-muted`; **option đang chọn = nền `--accent-soft` + dấu ✓ trước nhãn + chữ `--accent-strong` 600**; option bị vô hiệu = chữ `--faint`.
- Danh sách dài hơn ~8 mục hoặc cần tìm kiếm: không dùng select — dùng dropdown chọn nhanh có ô tìm của mục J (ví dụ "Lấy từ API" ở form leg, chọn template khi danh sách template dài).
- Chiều cao picker tối đa ~280px, cuộn theo mục M; trên mobile picker giữ dạng native của hệ điều hành (đúng kỳ vọng người dùng cảm ứng).

## AD. Thanh phân trang (Pagination) — điều hướng trang cho bảng dài, nạp lazy
- Đặt **dưới bảng** (Logs cả hai chế độ xem; mọi bảng dài sau này dùng chung component này, không tự chế biến thể). Thành phần từ trái sang phải: nhãn **"Tổng n dòng"** (số theo bộ lọc hiện tại) · select **kích thước trang** 25 / 50 / 100 (mặc định 50; nhãn "dòng/trang" hoặc "lượt/trang" theo ngữ cảnh) · cụm nút trang: **‹** (trang trước) · số trang rút gọn · **›** (trang sau) · ô **"Đi tới"** (input số nhỏ, Enter để nhảy).
- Nút trang `min-block-size: 2rem` (32px; `pointer: coarse`: `2.75rem`/44px) bo 8; **trang hiện tại = nền `--accent-fill`, chữ trắng, đậm** và có `aria-current="page"`; số trang rút gọn tối đa ~7 mục, phần bị giấu thay bằng dấu **…** tĩnh (không bấm được); nút ‹ bị disabled ở trang 1, › bị disabled ở trang cuối (giữ nhãn đọc được, không nhận click).
- **Hành vi lazy là một phần của component**: chỉ dữ liệu của trang hiện tại được tải và dựng DOM; đổi bộ lọc, đổi kích thước trang hoặc đổi chế độ xem đều quay về trang 1. Khi LIVE đang chảy và người dùng không ở trang 1, thanh này kèm pill "Có n dòng mới — về trang 1" ở phía trên bảng (không tự đổi trang).
- Mọi nút có nhãn chữ/aria đầy đủ ("Trang trước", "Trang 2"…) để agent thao tác được; thanh tự xuống dòng ở khổ hẹp (<640px gom thành 2 hàng: tổng số + select ở hàng trên, cụm trang ở hàng dưới), không tràn ngang.

## AE. Thanh lọc nhanh (Quick filter) — lọc hiển thị tức thì cho danh sách/bảng vừa
- Bọc toàn bộ cụm lọc trong thẻ ngữ nghĩa **`<search>`**: một hàng gọn phía trên danh sách/bảng gồm **ô tìm kiếm** (`type="search"`, `min-block-size: 2.25rem`/36px, tắt `autocorrect="off" autocapitalize="none" spellcheck="false"`, icon ⌕ `aria-hidden="true"`, placeholder ghi rõ phạm vi tìm) + các **chip lọc** (`min-block-size: 1.75rem`/28px; touch `2.75rem`/44px; chọn = nền `--accent-fill` chữ trắng đậm + dấu ✓; bỏ chọn quay về nền `--surface` viền `--border-strong`) + dòng đếm **"Đang hiện n/m"** khi bộ lọc đang có tác dụng + nút **✕ xóa lọc** khi đang lọc.
- Áp dụng **ngay khi gõ/bấm** — không có nút "Áp dụng", không mở dialog. Đây là trạng thái HIỂN THỊ thuần túy: không thuộc bản nháp, không đổi dữ liệu, mất khi tải lại trang.
- Khác trang Logs (§14): Logs dùng bộ lọc đầy đủ hai hàng (cũng bọc `<search>`) + phân trang lazy vì dữ liệu lớn; thanh lọc nhanh chỉ dành cho danh sách đã có sẵn trong trang (Clients, chồng lane Studio). Không khớp kết quả nào → trạng thái rỗng (mục G) kèm nút xóa lọc.
- Nơi dùng: trang Clients (tìm tên + chip trạng thái) · Routing Studio (tìm template/leg/provider + chip Có lỗi / Chưa gán; lane khớp theo leg thì tự mở và khoanh sáng leg).

## AF. Biểu đồ (Chart) — nh-chart, trong ChartTile của Dashboard
- Khung: **ChartTile 700×330** (PAGE-DASHBOARD §5a) — TabBar [Tổng hợp | Chi phí & Cache | Request & Lỗi | Tokens] + thân 2 panel xếp dọc **chung trục thời gian**; tab Tổng hợp hiện cả hai panel, các tab còn lại phóng to phần tương ứng. Đổi khoảng thời gian (mục D) thì toàn bộ biểu đồ tải lại theo khoảng đó.
- Đường: tối đa **3 đường/panel**, mỗi đường phân biệt bằng **cả màu + kiểu nét** (không bao giờ chỉ bằng màu). Panel "REQUEST & LỖI": req/phút liền `--accent` 2px; lỗi % đứt `--error` (dash 5 4) theo trục % bên phải. Panel "CHI PHÍ & CACHE": chi phí thực trả liền `--accent`; chi phí không cache đứt xám `#94a3b8`; cache hit % chấm teal `#0d9488` (dot 1 4, đầu tròn) theo trục % bên phải.
- Trục & lưới: chỉ lưới ngang `--border` 3–4 vạch; nhãn trục chữ 10 `--faint`; trục thời gian nằm ở đáy panel dưới, mốc theo khoảng (24H: 00:00 · 12:00 · 24:00). Trục % bên phải luôn ghi nhãn "%" ở đầu trục. Hover một panel thì đường gióng đứng hiện ở **cả hai panel** (trục thời gian chung).
- Chú giải & tóm tắt chữ: đầu mỗi panel có chú giải (mẫu nét + tên đường) và dòng tóm tắt số bên phải — "5xx {n} · 4xx {n} · timeout {n} · cổng chặn {n} (không tính lỗi)" / "Tokens: In {n} · Out {n} · Cache read {n} · write {n}". Agent đọc số qua dòng tóm tắt này và dữ liệu DOM của biểu đồ, **không đọc pixel**.
- Tooltip: theo mục I (nền `#0f172a`, chữ `#e2e8f0`, bo 8, chữ 10–11), bám điểm gần nhất trên trục thời gian chung; mỗi dòng là chấm màu + nhãn + giá trị ("{giờ} · {n} req/phút" / "lỗi {x}% · trong đó 5xx {n} req") — luôn có nhãn chữ đi kèm màu.
- Trạng thái: đang tải = skeleton giữ đúng khung tile + trục (mục L), layout không nhảy; chưa có dữ liệu trong khoảng = dòng chữ mờ giữa panel "Chưa có dữ liệu trong khoảng này", giữ nguyên trục; LIVE chỉ thêm điểm ở đầu phải, không vẽ lại trục, không đổi mốc.
- Không làm: không biểu đồ tròn cho dữ liệu thời gian; không quá 3 đường/panel; không trục Y thứ hai mà không ghi nhãn; không hoạt ảnh làm dịch chuyển trục/mốc khi cập nhật.
