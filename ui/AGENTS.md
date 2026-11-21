# AGENTS.md — `ui/` — Chỉ dẫn bắt đầu mỗi phiên làm việc UI (AI Agent)

> **Đọc file này ĐẦU TIÊN khi chạm vào `d:\Code\nh-router\ui\`.** Nó là điểm vào: thứ tự đọc tài liệu,
> lệnh copy-paste, cái SAI đã biết và điều kiện dừng. Chi tiết quy trình nằm ở guide — file này
> KHÔNG chép lại, chỉ trỏ và cảnh báo.

## 0. Bạn đang ở đâu (đọc 30 giây)

- Web UI là **BỀ MẶT PHỤ** của nh-router. Bề mặt chính là CLI `nhctl`. UI không chứa logic nghiệp vụ —
  nó gọi REST API `/api/*` cùng origin (dev: Vite proxy sang `http://127.0.0.1:8000`).
- **HIỆN TRẠNG PHÁT TRIỂN: HOÀN TOÀN CHƯA TRIỂN KHAI DEV UI CHÍNH THỨC.** Mọi code UI hiện có trong
  `screens/`, `main.ts`, hay 2 dialog trong `components/` chỉ là **scaffolding / wireframe tạm thời**
  nhằm kết nối API và kiểm thử backend. Khi bắt đầu triển khai UI chính thức tới đâu, sẽ thay thế/đập bỏ
  phần code tạm này bằng các component chuẩn chỉ theo đúng quy trình folder (§3, §6).
- Stack: **Lit 3 + TypeScript + Vite 6**, **Light DOM bắt buộc** (`createRenderRoot() { return this; }` —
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

## 2. Lệnh copy-paste & Tối ưu thời gian test (đo thật 2026-11-21)

```powershell
cd d:\Code\nh-router\ui
npm install                # chỉ lần đầu / khi đổi package.json
npm run dev                # dev server http://localhost:5173 (showcase tại /showcase.html; proxy /api, /health -> 127.0.0.1:8000)
npx vitest run src/__tests__/nh-<tên>.test.ts  # chạy nhanh 1 atom lúc dev (B2/B4)
npx vitest run             # đo 2026-11-21 (singleThread jsdom): 43/43 PASS
npm run build              # đo 2026-11-21: PASS ~1.2s -> ui/dist/ (tsc + vite)
python -m pytest tests/test_design_spec.py     # CHẠY TỪ GỐC REPO — quét docs/tokens: 13/13 PASS, ~1.5s
python -m pytest -v        # Toàn bộ backend + benchmark 300k (~17.3s) — chỉ chạy khi sửa app/ hoặc lúc commit
```

- **Cụm verify nhanh bắt buộc trước khi báo xong mọi thay đổi UI (~7.5s):** `npx vitest run` + `npm run build` + `python -m pytest tests/test_design_spec.py` (không chạy thừa `test_backend_benchmark_300k.py` và CLI subprocess khi chỉ sửa UI).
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

## 4. Cái SAI / bẫy đã biết trong code hiện tại (đừng lặp lại, đừng "sửa hộ" khi chưa được giao)

| Bẫy | Chi tiết | Đúng phải là |
|---|---|---|
| **Độ sâu import lệch nhau** | File trong `components/<nhóm>/<tên>/` import API bằng `../../../api/client` (3 nháy); screen dùng `../api/client` (1 nháy). Dời file mà quên sửa là vỡ build. | Đếm lại nháy sau MỌI lần di chuyển file |
| **2 component còn là "dialog div"** | `nh-command-palette`, `nh-error-script-dialog` dùng backdrop div tự quản + Esc tay, KHÔNG phải `<dialog>` gốc theo mục H | Khi được giao nâng cấp: `<dialog>` + `showModal()`/`commandfor` |
| **Styles nằm class toàn cục** | Cả 2 component dùng `.nh-dialog*`, `.nh-btn`, `.nh-table`, `.nh-select` từ `app.css` — chưa tách `*.styles.ts` | Tách dần theo guide §3; `app.css` chỉ còn shell + mục M |
| **Hardcode màu** | `nh-command-palette.ts` render lỗi bằng `color:#dc2626` thay vì `var(--error)` | Dùng token |
| **Cảnh báo Lit trong vitest (không phải fail)** | stderr: "Lit is in dev mode" và "change-in-update" từ `nh-error-script-dialog` (clone sâu trong `updated()` tự bắn update nữa). Suite vẫn PASS 2/2 ngày 2026-11-21. | Ghi nhận, không "tắt cảnh báo"; xử lý khi được giao sửa component đó |
| **Chưa verify trên trình duyệt thật** | `@starting-style`, `moveBefore`, `interestfor`, `focusgroup`... chỉ mới nằm trong đặc tả — xem `docs/UI-AUDIT-2026-11-20.md` | Khi dùng pattern mới: test thật trên Chromium trước khi báo xong |
| **Badge/phụ kiện trong label làm lệch hàng input** | Nhãn `15.6px` + `<nh-badge size="xs">` (`18px`) làm ô có badge cao hơn ô bên cạnh khi xếp ngang | Khóa `min-block-size: 1.25rem` cho hàng nhãn + `display: inline-flex` cho badge; dùng `subgrid` ở lưới cha khi nhãn có thể xuống 2 dòng |
| **`auto-fit` `minmax(360px, 1fr)` tự rớt 1 cột trên split-screen** | Trong Showcase, đặt ngưỡng rộng (`360px`) khiến cửa sổ chia đôi màn hình (`stage < 736px`) bị xếp dọc thay vì 2 cột ngang để soi lệch hàng | Dùng `.sc-grid-2` (`repeat(2, minmax(0, 1fr))`), chỉ thu về `1fr` ở `.sc-stage--mobile` hoặc `@media (max-width: 640px)` |
| **`.nh-segmented__group` đặt `flex-wrap: wrap` bị gãy 2 tầng trong `<table>`** | Trong `table-layout: auto`, `min-content` của flex container có `flex-wrap: wrap` chỉ bằng 1 nút (`Allow`), làm `Allow`/`Block` xếp chồng dọc ngay cả trên desktop | Đặt `flex-wrap: nowrap; overflow-x: auto;` cho `.nh-segmented__group`, chỉ chuyển `flex-direction: column` ở `@container nh-table (max-width: 480px)` cho mobile |
| **`<th scope="row">` thừa hưởng `text-align: center` từ User-Agent** | `.nh-table__td` thiếu `text-align: start;` khiến `<th scope="row">` căn giữa khi text xuống 2 dòng trong khi dòng đơn bám trái | Luôn đặt tường minh `text-align: start;` trên `.nh-table__td` |
| **Click `<label>`/custom element trong bảng bắn nhầm `nh-row-click`** | `handleRowClick` chỉ lọc `button, a, input, select, textarea` nên bấm vào `switch`/`checkbox` qua `<label>` vẫn kích hoạt click hàng | Lọc cả `label, nh-form-field, nh-segmented, nh-button` (mọi control tương tác đặt trong ô bảng) |
| **Hardcode chuyển động hoặc thiếu `prefers-reduced-motion: reduce`** | Tự gõ `120ms ease`/`0.2s`, gộp `allow-discrete` vào shorthand `transition`, hoặc quên `reduced-motion` trong `*.styles.ts` | Dùng token `--dur-*`/`--ease-*` từ `ui/src/styles/animation.css`; tách `transition-behavior: allow-discrete;` riêng dòng; luôn kèm `@media (prefers-reduced-motion: reduce)` |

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

- **Đã xong (`APPROVED`):** `common/button/` (§A), `common/badge/` (§B), `common/form-field/` (§C), `common/segmented/` (§D), `common/table/` (§E), `common/toast/` (§F), `common/empty-state/` (§G).
- **Kế tiếp mặc định:** `common/dialog/` (§H).
- **Tạm thời có sẵn (chỉ thay khi tới lượt §P / §AB):** `studio/error-script-dialog/` (`IMPLEMENTED` tạm), `app/command-palette/` (`IMPLEMENTED` tạm).
- **Trang showcase** (`ui/showcase.html` + `ui/src/showcase/`) đã sẵn sàng; mỗi atom mới phải thêm tab/section preview vào `ui/src/showcase/main.ts`.
- Chưa tách `*.styles.ts` cho 2 component có sẵn; `app.css` vẫn giữ styles của chúng.
- Cả 2 component ở trạng thái `IMPLEMENTED` bản tối giản, **sai lệch đặc tả chưa xử lý** —
  danh sách đầy đủ trong `spec.md` của từng folder.

## 7. Báo cáo khi kết thúc phiên (theo guide §5.8)

Ghi rõ: file đã sửa · chức năng đã làm · lệnh verify đã chạy kèm số test PASS/FAIL ·
sai lệch còn tồn tại so với đặc tả. KHÔNG commit khi chưa được người dùng ra lệnh
(bộ docs/changelog phải đồng bộ trước theo mục 0 của global rules).
