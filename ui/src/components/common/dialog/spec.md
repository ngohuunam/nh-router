# spec.md — nh-dialog (Dialog) — mục H

**Tag:** `<nh-dialog>` · **Class:** `NhDialog`
**Trạng thái:** `APPROVED` — 2026-11-21 (`nh-dialog.test.ts` 7/7 PASS, `tsc && vite build` PASS ~2.0s, Browser QA trên Chromium `showcase.html`: Light/Dark + Desktop/Mobile 390px thật (`setViewportSize`) + modal `:modal` đúng 4 kịch bản (show()/invoker command) + Esc đóng `closerequest` + click ngoài đóng `closedby="any"` + `closedby="none"` giữ dialog khi Esc + focus vào dialog và trả về invoker khi đóng + kích hoạt từ nút trong ô `<nh-table>` không bắn `nh-row-click` + `console` 0 lỗi + đối chiếu `modern-web-guidance` (`dialog`, `light-dismiss-a-dialog`, `prevent-page-scroll-under-modal-dialog`) PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §H · `design.svg` (snapshot từ `docs/design/components/dialog/design.svg`)

## Mục đích & phạm vi

Dialog hộp thoại dựa trên **thẻ `<dialog>` gốc** mở bằng `showModal()` (modal, Top Layer) cho xác nhận
(hủy phá hủy), form ngắn và nội dung xem trước — dùng chung mọi screen. Menu/tooltip dùng `popover` (§J),
toast dùng `nh-toast` (§F) — không dùng dialog cho những việc đó (`modern-web-guidance` guide `dialog`
Rule 1/2/3). Component chỉ là **shell** (tiêu đề + vùng body + chân footer): nội dung form và cụm nút
do caller lắp bằng `nh-form-field` / `nh-button` đã `APPROVED`.

## Props & Public API

| Prop / Method | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `heading` | `string` | `''` | Tiêu đề (1rem/700, màu `--text`); tự sinh `id` và gắn `aria-labelledby` |
| `headerActions` | `TemplateResult \| null` | `null` | Vùng nút/hành động tùy chọn đặt bên phải tiêu đề trong `.nh-dialog__header` |
| `body` | `TemplateResult \| null` | `null` | Nội dung vùng giữa (caller truyền template); `null` → không render vùng |
| `footer` | `TemplateResult \| null` | `null` | Cụm nút chân dialog (caller truyền template); container căn phải, `Hủy` (Secondary) đứng trước nút xác nhận |
| `size` | `'form' \| 'wide'` | `'form'` | `form`: rộng tối đa `560px`; `wide`: `720px` (nội dung xem trước); cả hai giới hạn `calc(100vw - 2rem)` cho mobile |
| `dialogId` | `string` | `''` | `id` đặt lên thẻ `<dialog>` bên trong — để nút ngoài mở bằng Invoker Commands (`command="show-modal" commandfor="<dialogId>"`); rỗng → không đặt `id` |
| `closedby` | `'closerequest' \| 'any' \| 'none'` | `'closerequest'` | Kiểu đóng theo guide `dialog`/§H: `closerequest` (mặc định modal — Esc/back gesture), `any` (+ click ngoài/light dismiss), `none` (chỉ caller đóng — form có thay đổi chưa lưu) |
| `show()` | `() => void` | — | Mở modal qua `showModal()` (bỏ qua nếu đang mở); môi trường không có API (jsdom) fallback `setAttribute('open')`; phát `nh-dialog-open` |
| `close(returnValue?)` | `(returnValue?: string) => void` | — | Đóng với `returnValue`; fallback thủ công khi thiếu native; phát `nh-dialog-close` qua listener `close` |
| `requestClose()` | `() => void` | — | Đóng "có xin phép": native `requestClose()` khi có, nếu không thì bắn `cancel` `cancelable: true` — nếu không bị `preventDefault()` mới `close()` (dùng cho nút Hủy của form chưa lưu) |

## States nội bộ

- `_titleId`: id duy nhất của tiêu đề (đếm tăng theo module) dùng cho `aria-labelledby`.
- `_dialogEl`: tham chiếu thẻ `<dialog>` bên trong (query sau render).
- `_pressedOutside`: cờ theo dõi `pointerdown` ngoài rect cho fallback light-dismiss (chỉ khi `closedby="any"` và trình duyệt không hỗ trợ `closedBy`).

## Events phát (bubbles: true)

| Event | Detail | Khi nào |
|---|---|---|
| `nh-dialog-open` | `{}` | Ngay sau khi `show()` mở thành công |
| `nh-dialog-close` | `{ returnValue: string }` | Khi dialog đóng (nút `method="dialog"`, `command="close"`, `close()` hoặc `requestClose()` được cho phép); `returnValue` đọc trước rồi **reset `dialog.returnValue = ''`** theo §H + guide `dialog` |
| `nh-dialog-cancel` | `{}` | Khi yêu cầu đóng bị chặn: `closedby="none"` bắt sự kiện `cancel` (`preventDefault()`), caller quyết định giữ dialog và tự gọi `close()` khi người dùng xác nhận |

## Hành vi & Accessibility (`modern-web-guidance`: `dialog`, `light-dismiss-a-dialog`, `prevent-page-scroll-under-modal-dialog`, §H)

- Render trực tiếp vào **Light DOM** (`createRenderRoot() { return this; }`), `element.shadowRoot === null`.
- **Semantics gốc:** KHÔNG thêm `role="dialog"`, `aria-modal`, focus trap, `inert` thủ công hay listener Esc tay — trình duyệt lo toàn bộ (inert nền, focus containment, Top Layer, `::backdrop`, Esc, trả focus về invoker). Tên dialog gán qua `aria-labelledby` trỏ `_titleId`.
- **Mở modal:** `show()` dùng `showModal()` (fallback `open` attribute chỉ cho môi trường test thiếu API); hỗ trợ mở khai báo bằng Invoker Commands — nh-button `command="show-modal" commandfor="<dialogId>"` (guard `show()` chống double-open vì trình duyệt không có Invoker Commands sẽ bắn thêm `@nh-click`); KHÔNG tự thêm polyfill (cấm theo quy tắc dự án — trình duyệt cũ dùng nút thường + `@nh-click` gọi `show()`).
- **`closedby` là progressive enhancement:** đặt attribute khi trình duyệt hỗ trợ (`'closedBy' in HTMLDialogElement.prototype`); guard "chưa lưu" nằm ở handler `cancel` của component (không chỉ dựa `closedby="none"` — nơi không hỗ trợ, Esc vẫn bắn `cancel` rồi đóng) theo guide `dialog` "Closing".
- **Light-dismiss fallback (`closedby="any"`):** khi không có `closedBy`, dùng cặp `pointerdown`/`pointerup` ngoài `getBoundingClientRect()` (bấm-và-nhả cùng ngoài mới đóng — chống kéo chọn text kết thúc trên backdrop); test tọa độ điểm, không test `event.target` (padding/gap của chính dialog cũng có target = dialog).
- **Khóa cuộn nền thuần CSS (đã có sẵn trong `tokens.css` mục §H):** `dialog:modal { overscroll-behavior: contain; }` + `dialog::backdrop { overflow: hidden; overscroll-behavior: contain; }` — CẤM `overflow: hidden`/`position: fixed` trên `html`/`body`. Nội dung dài cuộn trong `.nh-dialog__body` (`overflow-y: auto; min-block-size: 0` trong flex cột), footer luôn thấy.
- **`display` chỉ đặt qua `dialog[open]`** (flex cột) — không đặt display tĩnh lên `dialog` (guide: "DON'T set display on dialog unconditionally").
- **`autofocus`:** caller đặt lên control đầu tiên, hoặc **nút an toàn (Hủy)** trong dialog xác nhận phá hủy; trình duyệt tự focus khi `showModal()`.
- **Footer phá hủy:** nút xác nhận dùng `variant="danger"` + câu chữ nói đúng hậu quả ("Xóa khỏi bản nháp" — không "OK" chung chung, mockup mục KHÔNG LÀM).
- **Animation:** dùng rule toàn cục `dialog` trong `animation.css` (`@starting-style`, `transition-behavior: allow-discrete` tách dòng, `prefers-reduced-motion: reduce`) — component không tự thêm animation.
- **Backdrop:** `rgba(15, 23, 42, 0.5)` theo §H (giá trị scrim cố định Light/Dark, không có token — literal có chú thích trong styles).
- **Kích thước:** bo `var(--radius-card)` (14px), padding `1.25rem` (20px), bóng `var(--shadow)`, viền `var(--border)`; `max-block-size: calc(100dvh - 2rem)` chống tràn màn hình thấp.
- CSS đặt tại `nh-dialog.styles.ts`, đăng ký 1 lần qua `document.adoptedStyleSheets` trong `index.ts`; mọi selector bắt đầu bằng `.nh-dialog` hoặc `dialog.nh-dialog`.

## Hướng dẫn cho caller (ghi lại để screen lắp đúng)

- `nh-button` chưa có pass-through `autofocus` (đổi public API §A cần duyệt riêng) → đặt **nút an toàn (Hủy) ĐẦU footer** / control đầu vào body để trở thành focus đầu tiên của dialog (trình duyệt tự focus phần tử focusable đầu khi không có `autofocus`); QA xác nhận focus vào nút Hủy đúng.
- KHÔNG đặt component dùng Esc bên trong (menu/combobox phải tự giữ Esc) — guide `light-dismiss-a-dialog`.
- Khi `nh-dialog-cancel` bị chặn trên form chưa lưu: hiện thông báo thấy được (giữ chỗ bằng `min-block-size`/`visibility`, không `display` — chống nhảy nút dưới con trỏ) và trỏ `aria-describedby` từ nút Discard, để SR đọc lý do dialog còn mở.
- Với dialog xác nhận phá hủy: nút an toàn đứng trước; nút xác nhận `variant="danger"` + câu chữ nói đúng hậu quả.
- Lưu ý id: nếu đặt `dialog-id`, không dùng id đó cho phần tử khác trong vùng chứa — `_showDialog`/querySelector theo id host có thể đụng nhầm inner `<dialog>` (đã gặp trong showcase, fix bằng `instanceof NhDialog` + id host khác id inner).

## Sai lệch đã biết so với §H

- **Bug fix 2026-11-21 (báo cáo người dùng — "tắt dialog khung giãn full màn hình rồi mới tắt"):** bản đầu gate `max-inline-size`/`max-block-size` trong selector `dialog.nh-dialog[open]` → khi tắt, `[open]` mất ngay trong khi transition exit (`allow-discrete` display) còn chạy ~120ms → cap mất, khung giãn `calc(100vw - 2rem)` (đo: 549px → 1211px) rồi mới ẩn. Đã chuyển cap kích thước lên selector không gate `[open]` (chỉ `display`/flex/gate theo `[open]`); verify lại: form 549→549px, wide 706→706px tại thời điểm tắt.
- jsdom (môi trường test) chưa có `showModal()`/`close()`/`requestClose()` trên `HTMLDialogElement` — component có fallback `setAttribute('open')`/đóng thủ công để test được hợp đồng; hành vi Top Layer/focus thật đã verify trên Chromium (browser QA).
- Invoker Commands (`command`/`commandfor`) là Baseline Newly available (2025-12-12); không thêm polyfill theo quy tắc dự án — trình duyệt thiếu hỗ trợ dùng `@nh-click` + `show()` (guard chống double-open đã có; QA Chromium mở modal đúng qua cả 2 đường).
- **Nuance `closedby="none"` trên Chromium (có `closedBy`):** Esc KHÔNG sinh sự kiện `cancel` — dialog giữ mở nguyên bản (native), nên `nh-dialog-cancel` không phát; event này chỉ phát nơi có sự kiện `cancel` (Esc trên trình duyệt thiếu `closedBy` như Safari, hoặc qua `requestClose()`). Hợp đồng test jsdom bắn `cancel` thủ công vẫn khớp.
- Chưa verify screen reader đọc tiêu đề qua `aria-labelledby` trên SR thật; mới kiểm tra cấu trúc DOM + focus qua browser QA.
