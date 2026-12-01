# COMPONENT-DEV-GUIDE.md — Quy trình phát triển bộ component UI (Lit + Vite)

**Phiên bản:** `1.3-nh-router`
**Ngày lập:** `2026-11-21` · **Cập nhật:** `2026-12-01`

**Migration `0.5.21`:** implementation component hiện được phát triển tại `D:/Code/nh-ui/packages/ui` (21 core) và `D:/Code/nh-ui/packages/router-ui` (10 presentation); thư mục component tại Router là compatibility entries. Các mục cấu trúc/quy trình bên dưới mô tả baseline Router lịch sử; dùng `D:/Code/nh-ui/AGENTS.md` và `docs/DEVELOPMENT.md` ở repo mới khi sửa library. Router giữ screen/API/SSE/draft/user storage, tiêu thụ tarball local. Xem [hồ sơ migration](UI-LIBRARY-MIGRATION.md). Library/catalog mới là TESTED/pilot, không kế thừa tự động APPROVED lịch sử.

Kiểm chứng migration: Router **206/206 Vitest**, library **156/156 Vitest**, design guard **15/15 pytest**, typecheck/build/packed-consumer checks PASS. Chromium fixture: 31 catalog entries và 5 màn hình Router trước/sau desktop Light/mobile Dark; gate sản phẩm thực thứ hai, browser khác và thiết bị/screen reader thật còn mở.

Bản vá `0.5.17`: khi dùng `nh-dialog`, render body trước `show()` và giữ body trong animation thoát; không gate nội dung bằng trạng thái mở. Modal User được sửa tại shell, giữ nguyên API/CSS của component.

Bản vá `0.5.16`: persistence của `nh-collapsible` khôi phục giá trị `open` ban đầu cho user chưa có state, giữ public API/hình thức; test default-open/default-closed trong `ui-state-users.test.ts`. Toàn bộ UI `192/192` tests PASS.
**Nguồn:** điều chỉnh từ bản guide `1.1` do người dùng cung cấp cùng ngày. **Hai điều chỉnh đã chốt** so với bản 1.1:

1. **File nguồn đặt tên theo tag** (`nh-button.ts` thay vì `button.ts` trong mẫu gốc) — tên file = tên tag = grep 1-hop, khớp pattern `nh-command-palette.ts` sẵn có và triết lý đặt tên `1-Hop Glob` (`A4`) của backend.
2. **Phân vai nguồn sự thật với tài liệu tập trung** (§4): `COMPONENTS.md` §A–AE giữ vai trò đặc tả **hình thức** (số đo, biến thể, hành vi); `spec.md` trong từng folder chỉ chứa **hợp đồng chức năng** (props, events, a11y) — tránh hai bản trùng lặp rồi lệch nhau.

Tài liệu này quy định **CÁCH phát triển component** (folder, quy trình, pipeline nghiệm thu).
**HÌNH THỨC từng component** nằm ở `docs/design/COMPONENTS.md` §A–AE; thông số màn hình nằm ở `docs/design/UI-SPEC.md`.
**Điểm vào đầu mỗi phiên làm việc UI:** `d:\Code\nh-router\ui\AGENTS.md` (thứ tự đọc, lệnh verify, bẫy đã biết).

---

## 1. Mục tiêu

Mỗi component là một **folder độc lập**, chứa thiết kế, đặc tả, mã nguồn và kiểm thử.
Áp dụng cho **một website cụ thể** (NH Router), không xây dựng UI framework tổng quát.

Nguyên tắc xuyên suốt của NH Router: **UI phục vụ agent trước** — mọi cấu trúc phải nằm
trong DOM thật, đọc được thứ tự và trạng thái bằng text. Vì vậy **không dùng Shadow DOM** (xem §3).

## 2. Cấu trúc folder

### 2.1. Vị trí trong cây `ui/src/` — 2 cấp tối đa: `components/<nhóm>/<component>/`

```text
ui/src/
├── main.ts                          # shell app (topbar, sidebar, ⌘K) — KHÔNG phải component
├── api/client.ts                    # REST + SSE (dùng chung)
├── styles/
│   ├── tokens.css                   # design tokens — nguồn duy nhất của màu/size
│   └── app.css                      # shell/layout + rule dùng chung (mục M scrollbar)
├── components/
│   ├── common/                      # dùng chung mọi screen — 15 folder (§A–H, J–L, N, AA, AC, AE)
│   ├── studio/                      # riêng Routing Studio — leg-card (§O), error-script-dialog (§P)
│   ├── providers/                   # riêng trang Providers — external-link (§Q), masked-secret (§R),
│   │                                #   danger-zone (§S), quota-bar (§T), oauth-row (§U)
│   ├── logs/                        # riêng trang Logs — path-cell (§V), turn-row (§W), attempt-list (§X),
│   │                                #   tag-chip (§Y), pagination (§AD)
│   ├── clients/                     # riêng trang Clients — assign-cell (§Z)
│   ├── dashboard/                   # riêng trang Dashboard — chart (§AF)
│   └── app/                         # app-level singleton — command-palette (§AB, UI-SPEC §16)
├── screens/                         # 5 màn hình — chỉ orchestrator: lắp component, fetch, state màn hình
├── showcase/                        # trang nghiệm thu trực quan component (ui/showcase.html)
└── __tests__/                       # vitest — test component đặt tại đây (đặt tên theo tag)
```

**30 folder component** ứng 30 mục §A–AF có element. **2 mục không có folder riêng** (component thuần CSS/quy ước):

| Mục | Nơi sống |
|---|---|
| **M** — Scrollbar | Rule CSS trong `ui/src/styles/tokens.css` / `app.css`, đánh dấu comment `/* [COMP] M — scrollbar */` |
| **I** — LIVE indicator / icon / tooltip biểu đồ | LIVE indicator nằm ở shell `main.ts`; icon là quy ước dùng Lucide; tooltip biểu đồ thuộc screen dashboard |

### 2.2. Cấu trúc một folder component

```text
button/                      # tên folder KHÔNG tiền tố, khớp mục §A–AE
├── design.svg               # snapshot hình thức bản light (nguồn từ docs/design/components/<tên>/, xem §3)
├── design-dark.svg          # chỉ tạo khi component có biến thể tối riêng (vd: button/)
├── spec.md                  # hợp đồng chức năng + trạng thái nghiệm thu (xem §3, §4)
├── nh-button.ts             # LitElement implementation (tag: <nh-button>)
├── nh-button.styles.ts      # CSS của component — chỉ khi tách khỏi class toàn cục (xem §3)
├── nh-button.types.ts       # types/interfaces — chỉ khi cần
├── index.ts                 # public exports + đăng ký stylesheet — chỉ khi component có > 1 file
└── (nh-button.test.ts đặt tại ui/src/__tests__/nh-button.test.ts)
```

Không cần tạo file rỗng hoặc file không có tác dụng. Component đơn giản có thể ít file hơn:
component 1 file duy nhất (chưa tách styles) **bỏ `index.ts`** — import thẳng file `nh-*.ts`.

### 2.3. Bảng ánh xạ §A–AE → folder (tra cứu 1-hop)

> Nguồn mockup tương ứng nằm ở `docs/design/components/<tên-mockup>/design.svg` (các mục khác tên folder trong `ui/` được ghi chú trong ngoặc).

| Nhóm | Mục § → folder `components/<nhóm>/` (tên mockup nếu khác) |
|---|---|
| `common/` | `button/` (A) · `badge/` (B) · `form-field/` (C · mockup `form/`) · `segmented/` (D · mockup `router-controls/`) · `table/` (E · mockup `data-table/`) · `toast/` (F) · `empty-state/` (G) · `dialog/` (H) · `popover/` (J) · `collapsible/` (K) · `loading/` (L · mockup `loading-state/`) · `process-bar/` (N) · `note-box/` (AA) · `select/` (AC) · `quick-filter/` (AE) |
| `studio/` | `leg-card/` (O) · `error-script-dialog/` (P · mockup `step-chain-editor/`) |
| `providers/` | `external-link/` (Q · mockup `external-link-button/`) · `masked-secret/` (R) · `danger-zone/` (S) · `quota-bar/` (T) · `oauth-row/` (U · mockup `oauth-account-row/`) |
| `logs/` | `path-cell/` (V) · `turn-row/` (W · mockup `aggregate-row/`) · `attempt-list/` (X) · `tag-chip/` (Y · mockup `tag/`) · `pagination/` (AD) |
| `clients/` | `assign-cell/` (Z · mockup `assignment-cell/`) |
| `dashboard/` | `chart/` (AF) |
| `app/` | `command-palette/` (AB · mockup `ai-command-card/`) |

## 3. Nội dung các file

### `design.svg` / `design-dark.svg`

Nguồn tham chiếu bố cục và hình thức: kích thước, bố cục, spacing, bo góc và các trạng thái UI. Là **snapshot** copy từ `docs/design/components/<tên>/design.svg` (riêng `button/` có thêm `design-dark.svg`, `design-mobile.svg`, `design-mobile-dark.svg`; KHÔNG sửa tay nội dung SVG).
**Quy tắc ưu tiên tối thượng:** Mockup SVG chỉ là tham chiếu hình thức (một số màu hex trong SVG là mã cũ trước WCAG audit). Mọi triển khai **tuyệt đối phải tuân theo `modern-web-guidance` và `UI-SPEC.md`** (`tokens.css` WCAG AA, `rem`, `min-block-size`, touch target ≥ 44px ở `pointer: coarse`, ARIA/semantics, `<dialog>`/`popover` gốc). Nếu làm theo mockup mà vi phạm 2 bộ quy tắc này thì **KHÔNG được làm theo mockup** — phải làm theo `modern-web-guidance` & `UI-SPEC.md` và ghi chú lại vào `spec.md`.
Đổi thiết kế = copy lại SVG mới + reset trạng thái nghiệm thu về `DESIGNED` (§6).

### `spec.md`

Hợp đồng của component — **chỉ chứa chức năng, không chép lại số đo hình thức** (số đo đã nằm ở
`COMPONENTS.md` §X, trích dẫn là đủ). Tối thiểu gồm:

- Tên component, custom element tag, dòng **Trạng thái nghiệm thu** (§6) kèm ngày.
- Mục đích và phạm vi sử dụng.
- Props: kiểu dữ liệu, giá trị mặc định, mô tả.
- Events: tên event, payload, thời điểm phát, có `bubbles` hay không.
- States nội bộ (nếu có) và hành vi chính (keyboard, IME, validation...).
- Accessibility (role, aria, focus).
- **Sai lệch đã biết so với `COMPONENTS.md` §X / `UI-SPEC.md`** — ghi rõ từng điểm chưa đạt
  thay vì im lặng (nguyên tắc tài liệu: ghi cái SAI quan trọng hơn ghi cái đúng).
- Trỏ tới `design.svg` / `design-dark.svg` kèm đường dẫn mockup gốc.

### Source code (`nh-*.ts`)

- Dùng `LitElement` và TypeScript. Tag custom element dạng `nh-<tên>` (tiền tố `nh-` bắt buộc).
- **Không dùng Shadow DOM**: component render thẳng vào light DOM bằng
  `createRenderRoot() { return this; }`. Đây là mặc định bắt buộc — cấu trúc, thứ tự phần tử
  và trạng thái (chữ, class, thuộc tính) phải đọc được trực tiếp từ DOM. Chỉ khi có lý do thật
  đặc biệt mới được đề xuất ngoại lệ, và phải ghi rõ lý do vào `spec.md` chờ duyệt;
  agent không tự ý quyết định.
- CSS không còn encapsulation của Shadow DOM nên phải tự kỷ luật:
  - Khi component còn dùng class toàn cục của `app.css` (giai đoạn đầu) — được phép, nhưng ghi
    vào `spec.md`; khi tách styles riêng thì:
  - `nh-*.styles.ts` export CSS dạng text; mọi selector bắt đầu bằng class gốc của component
    (`.nh-button`, `.nh-button--primary`, `.nh-button .nh-button__icon`). **Cấm** selector toàn cục
    kiểu `button {}`, `* {}`, `:root {}` trong file styles của component.
  - `index.ts` đăng ký stylesheet đó **một lần duy nhất** vào `document.adoptedStyleSheets`
    khi component được import.
  - Ưu tiên dùng design tokens/CSS variables từ `tokens.css` (màu/size/radius) và `animation.css` (`--dur-fast`, `--dur-base`, `--dur-slow`, `--ease-out`, `--ease-in`, `--ease-standard`); không hardcode giá trị đã có token. Với top-layer (`<dialog>`, `[popover]`), đặt `transition-behavior: allow-discrete;` tách riêng sau `transition` và luôn kèm `@media (prefers-reduced-motion: reduce)`.
- Event: vì không có Shadow DOM, event nổi (bubble) tự nhiên trong DOM — đặt `bubbles: true`
  khi event cần đi lên phần tử cha; `composed: true` không còn cần thiết.
- `index.ts` (khi có) export component và types công khai.

### `nh-*.test.ts` (đặt tại `ui/src/__tests__/`)

Kiểm tra render, props, variants, states, events, keyboard và accessibility theo `spec.md`.
Thêm một kiểm tra riêng cho NH Router: component **không tạo shadow root**
(`element.shadowRoot` phải `null`) và nội dung đọc được từ light DOM.
Chạy: `cd d:\Code\nh-router\ui && npx vitest run`.

### `index.ts` (chỉ khi component có > 1 file)

Gom public exports + đăng ký stylesheet. Component 1 file: bỏ qua, import thẳng `nh-*.ts`.

## 4. Phân vai nguồn sự thật (chống trùng lặp — áp dụng §2.2 Điều cấm của global rules)

| Nguồn | Chứa | Không chứa |
|---|---|---|
| `docs/design/COMPONENTS.md` §A–AE | Hình thức: số đo, biến thể, trạng thái đặc tả, hành vi | props/events triển khai |
| `docs/design/UI-SPEC.md` | Thông số 5 màn hình, vị trí lắp component | chi tiết component |
| `docs/design/mockups/` | Mockup SVG lưu hồ sơ (bản `*-current`) | — |
| `components/<nhóm>/<tên>/design.svg` (+ `-dark`) | Snapshot hình thức chốt cho component | nội dung sửa tay |
| `components/<nhóm>/<tên>/spec.md` | Hợp đồng chức năng: props, events, states, a11y, sai lệch đã biết, trạng thái nghiệm thu | số đo hình thức (trích dẫn §X là đủ) |
| `ui/src/styles/tokens.css` | Tokens — nguồn duy nhất của màu/size | giá trị component riêng |

Nếu SVG và `spec.md` mâu thuẫn: dừng phần bị ảnh hưởng và yêu cầu xác nhận; không tự chọn một nguồn.

## 5. Quy tắc cứng cho AI Agent (MANDATORY RULES)

> **BẤT DI BẤT DỊCH:**
>
> 1. **PHÁT TRIỂN THEO TỪNG ATOM:** Tuyệt đối KHÔNG làm một lượt nhiều atom khi chưa được phép rõ ràng. Mỗi phiên / lượt chỉ tập trung làm duy nhất 1 atom component.
> 2. **CHU TRÌNH 6 BƯỚC BẮT BUỘC CHO MỖI ATOM:**
>    $$\text{Document atom (MWG)} \longrightarrow \text{Test đỏ} \longrightarrow \text{Code} \longrightarrow \text{Test xanh + Browser QA (MWG)} \longrightarrow \text{Document atom (tự APPROVED)} \longrightarrow \text{Document toàn dự án + Báo cáo}$$
>    - **B1. Document atom (chuẩn `modern-web-guidance`):** Khởi tạo folder `ui/src/components/<nhóm>/<tên>/`, snapshot `design.svg`. **Bắt buộc tra cứu skill `modern-web-guidance`** (`search` / `retrieve`) trước khi viết `spec.md` (props, events, states, a11y, chuyển trạng thái lên `SPECIFIED` kèm ngày).
>    - **B2. Test đỏ:** Viết unit test tại `ui/src/__tests__/nh-<tên>.test.ts` theo `spec.md` & `modern-web-guidance`; chạy `npx vitest run` và **bắt buộc xác nhận TEST ĐỎ (FAILED)** vì chưa có code hoàn chỉnh.
>    - **B3. Code:** Viết mã nguồn component `nh-<tên>.ts` (Light DOM, tokens thuần CSS, trần ≤ 250 dòng) và tích hợp demo vào `ui/src/showcase/main.ts` (gồm cả tích hợp vào bảng `TỔ HỢP TƯƠNG TÁC` ở tab `§E · Table`, hoặc kích hoạt từ hàng bảng nếu là overlay/container độc lập).
>    - **B4. Test xanh & Kiểm thử trình duyệt theo `modern-web-guidance`:**
>      - Chạy `npx vitest run` xác nhận **TEST XANH (100% PASS)** + `npm run build` không lỗi type.
>      - **Agent tự mở trình duyệt** (`browser` subagent trên `http://localhost:5173/showcase.html`) để kiểm thử trực quan (Light/Dark, Desktop/Mobile 390px, tương tác, focus, console errors), **kiểm thử bắt buộc hoạt động tương tác của component trên `<nh-table>` tại tab `§E · Table`** (không vỡ hàng, không bắn nhầm `nh-row-click`, không xung đột focus/keyboard) và **đối chiếu bắt buộc với `modern-web-guidance`**.
>    - **B5. Document atom & Tự `APPROVED`:** Chỉ khi 100% test tự động + nghiệm thu trình duyệt tiêu chuẩn + **kiểm thử tương tác trên `<nh-table>`** đều đạt chuẩn `modern-web-guidance`, agent mới **tự đánh `APPROVED`** (kèm ngày & ghi chú đối chiếu) vào `spec.md` và Showcase. Nếu chưa đạt, giữ `TESTED` và báo cáo sai lệch.
>    - **B6. Document toàn dự án & Báo cáo:** Cập nhật đồng bộ các tài liệu toàn dự án liên quan (`COMPONENT-DEV-GUIDE.md`, `ui/AGENTS.md`, `CHANGELOG.md`, `SPEC.md`, `README.md`...) theo đúng Global Rules mục 0, kèm mục `### Modern Web Guidance` và báo cáo kết thúc.

3. Đọc `spec.md` (folder component) + mục §X tương ứng trong `COMPONENTS.md` + `design.svg` trước khi code.
4. **Thứ tự ưu tiên tối thượng:** **`modern-web-guidance` & `UI-SPEC.md` là tối thượng** (bắt buộc tuân thủ tuyệt đối về WCAG AA/`tokens.css`, `rem`, `min-block-size`, touch target ≥ 44px, ARIA/semantics, `<dialog>`/`popover` gốc). `spec.md` là nguồn chuẩn chức năng; `COMPONENTS.md` §X + `design.svg` (`docs/design/components/<tên>/`) là nguồn tham chiếu hình thức. **Nếu làm theo mockup mà vi phạm `modern-web-guidance` hoặc `UI-SPEC.md` thì TUYỆT ĐỐI KHÔNG làm theo mockup**, phải làm theo 2 bộ nguyên tắc này và ghi rõ lý do vào `spec.md`.
5. Không tự suy diễn thông tin còn thiếu; ghi rõ điểm chưa xác định và hỏi lại.
6. Không tự ý thay đổi thiết kế, public API hoặc component đã được duyệt (`APPROVED`).
7. Tái sử dụng component hiện có; không tạo component trùng lặp (tra §2.3 trước khi tạo folder mới).
8. Chỉ sửa component được giao và các file liên quan cần thiết.
9. Sau khi code, chạy `npx vitest run` và kiểm tra hiển thị ở đúng viewport (showcase khi đã có).
10. Báo cáo file đã sửa, chức năng đã làm, test đã chạy và sai lệch còn tồn tại.
11. Không tự ý đưa Shadow DOM vào bất kỳ component nào; thấy cần encapsulation thì dừng và hỏi trước.

## 6. Quy trình triển khai & pipeline trạng thái

1. Phân tích SVG trang → lập danh sách component (đối chiếu §2.3, tránh tạo trùng).
2. Chuẩn hóa design tokens (`tokens.css`).
3. Hoàn thiện `design.svg` và `spec.md` cho từng component.
4. Implement từng component bằng Lit (light DOM, §3).
5. Test (`npx vitest run`) và kiểm tra trực quan trên trang showcase (chưa làm — §7).
6. Chỉ đưa component `APPROVED` vào screen chính.
7. Lắp ráp trang theo SVG tổng thể và chạy visual QA.

Trạng thái nghiệm thu (ghi 1 dòng trong `spec.md`, kèm ngày):

```text
DESIGNED → SPECIFIED → IMPLEMENTED → TESTED → APPROVED
```

Chỉ component `APPROVED` mới được xem là sẵn sàng để lắp ráp trang chính.
Đổi design/spec đã duyệt = reset trạng thái về đầu pipeline.

**Quyết định 2026-11-21 (người dùng):** KHÔNG xây guard vitest tự động quét cấu trúc folder
(kiểu `A8` của backend) — cấu trúc đảm bảo bằng quy trình §6 + review. Đừng đề xuất lại.

## 7. Hiện trạng triển khai (chốt 2026-11-22)

- **Hoàn thành đầy đủ Web UI `nh-router` (`30/30` components `APPROVED` · Showcase `30/30` · `<nh-app>` shell · `5` màn hình chính):**
  - Toàn bộ scaffolding tạm cũ đã được thay thế hoàn toàn. `app.css` chỉ giữ layout shell, màn hình và utility dùng chung; toàn bộ CSS component nằm trong từng `*.styles.ts` dùng token `tokens.css` + `animation.css` qua `adoptedStyleSheets` (**0 token thiếu**).
  - **8 component gốc (§A–§H):** `common/button/`, `badge/`, `form-field/`, `segmented/`, `table/`, `toast/`, `empty-state/`, `dialog/` (`APPROVED` — 2026-11-21).
  - **22 component hoàn thiện tiếp theo (`APPROVED` — 2026-11-22):**
    - `common/` (§J, §K, §L, §N, §AA, §AC, §AE): `popover/`, `collapsible/`, `loading/`, `process-bar/`, `note-box/`, `select/`, `quick-filter/`.
    - `studio/` (§O, §P): `leg-card/`, `error-script-dialog/` (nâng cấp lên `<nh-dialog>` + step chips).
    - `providers/` (§Q–§U): `external-link/`, `masked-secret/` (kèm reveal audit 30s), `danger-zone/`, `quota-bar/` (`<progress>`), `oauth-row/`.
    - `logs/` (§V–§Y, §AD): `path-cell/`, `turn-row/` (lazy batch 10), `attempt-list/`, `tag-chip/`, `pagination/`.
    - `clients/` (§Z): `assign-cell/`.
    - `dashboard/` (§AF): `chart/` (SVG 2 tầng).
    - `app/` (§AB): `command-palette/` (nâng cấp lên `<nh-dialog>` + `<search>` + AI ⌘K).
  - **Trang Showcase (`ui/showcase.html` + `ui/src/showcase/`):** module hóa (`showcase-data.ts`, `stages-common.ts`, `stages-studio-providers.ts`, `stages-logs-clients-dashboard.ts`, `main.ts`), `30/30` tabs `APPROVED`, Light/Dark, Desktop/Mobile `390px`, bảng `TỔ HỢP TƯƠNG TÁC` trên `<nh-table>`.
  - **Kiểm thử:** Vitest **33/33 files, 96/96 tests PASS**, `tsc && vite build` PASS; Playwright Chromium headless QA (`showcase.html` + live 5 màn hình kết nối FastAPI) **0 lỗi console, 0 HTTP error, 0 overflow 390px** (dùng thay thế khi Chrome DevTools MCP lỗi `DevToolsActivePort ENOENT`).
- **Hạn chế / chưa kiểm thử trên thiết bị vật lý:** `nh-form-field.ts` còn `284` dòng từ đợt trước (`29` component `.ts` còn lại đều `<= 250` dòng); chưa kiểm thử trên màn hình cảm ứng thật (`@media (pointer: coarse)`), screen reader thực tế hoặc chế độ High Contrast (`@media (forced-colors: active)`).
- **Ghi chú vận hành bảo mật:** Khi chạy nhiều tiến trình chia sẻ chung SQLite DB (vd: seed/CLI + `uvicorn` daemon), bắt buộc đặt cùng `NH_ROUTER_SECRET_KEY` để giải mã AEAD key nhất quán.
