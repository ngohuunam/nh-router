# spec.md — nh-badge (Badge & Trạng thái) — mục B

**Tag:** `<nh-badge>` · **Class:** `NhBadge`
**Trạng thái:** `APPROVED` — 2026-11-21 (`nh-badge.test.ts` 6/6 PASS, `tsc && vite build` PASS, Visual QA trên `showcase.html` Light/Dark + Desktop/Mobile 390px + đếm ngược cooldown + đối chiếu `modern-web-guidance` PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §B · `design.svg` / `design-dark.svg` (snapshot từ `docs/design/mockups/05-components/components-sheet-{light,dark}-current.svg`)

## Mục đích & phạm vi

Pill hiển thị trạng thái, nhãn ngữ nghĩa, loại dây (chain) và đếm ngược cooldown dùng chung trên toàn bộ màn hình của NH Router (Dashboard, Routing Studio, Providers & Keys, Logs, Clients).

## Props (công khai)

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `variant` | `'success' \| 'error' \| 'warning' \| 'cache' \| 'info' \| 'neutral' \| 'chain-text' \| 'chain-vision' \| 'chain-image' \| 'chain-video'` | `'neutral'` | Họ màu ngữ nghĩa hoặc loại dây theo `COMPONENTS.md` §B và `UI-SPEC.md` §4 |
| `size` | `'md' \| 'sm' \| 'xs'` | `'md'` | `md`: pill chuẩn 22px (`1.375rem`); `sm`: bản gọn trong bảng 20px (`1.25rem`); `xs`: pill `"bắt buộc"` 18px (`1.125rem`) |
| `label` | `string` | `''` | Văn bản hiển thị (nếu rỗng sẽ lấy `textContent` ban đầu trong Light DOM) |
| `dot` | `boolean` | `false` | Hiện chấm tròn 6px (`aria-hidden="true"`) trước chữ |
| `icon` | `TemplateResult \| null` | `null` | Icon SVG 11px (`aria-hidden="true"`) đi trước chữ (ưu tiên hiển thị trước `dot` nếu cả hai cùng đặt) |
| `cooldownSeconds` | `number` | `0` | Số giây đếm ngược cooldown (> 0 sẽ bật chế độ đếm ngược 1s/lần; hết giờ tự chuyển sang Active) |
| `activeLabel` | `string` | `'Active'` | Nhãn hiển thị khi đếm ngược kết thúc (`cooldownSeconds` về `0`) |

## States nội bộ

- `_fallbackLabel`: chuỗi văn bản trích từ `this.textContent` trước lần render đầu tiên (dùng khi caller viết `<nh-badge>Active</nh-badge>`).
- `_remainingSeconds`: số giây còn lại khi `cooldownSeconds > 0`.
- `_cooldownCompleted`: cờ đánh dấu vừa kết thúc đếm ngược để chuyển hiển thị sang `variant = 'success'`, `dot = true`, nhãn `activeLabel`.

## Events phát (bubbles)

| Event | Detail | Khi nào |
|---|---|---|
| `nh-cooldown-end` | `{ previousSeconds: number }` | Khi bộ đếm ngược chạy từ `> 0` về `0` (`bubbles: true`) |

## Hành vi & Accessibility

- Render trực tiếp vào **Light DOM** (`createRenderRoot() { return this; }`), `element.shadowRoot === null`.
- Chứa 1 thẻ `<span class="nh-badge ...">` gốc cùng các modifier `.nh-badge--<variant>`, `.nh-badge--<size>`.
- **Không dựa vào màu đơn thuần (`modern-web-guidance` `color` / WCAG 1.4.1):** Trạng thái luôn có chấm/icon (`aria-hidden="true"`) + chữ rõ ràng.
- **Độ tương phản (`modern-web-guidance` `color` / WCAG 1.4.3):** Mọi cặp nền/chữ dùng token từ `tokens.css` (Light & Dark đều ≥ 4,5:1).
- **Forced Colors Mode (`@media (forced-colors: active)`):** Bổ sung `border: 1px solid CanvasText` cho `.nh-badge` và `background-color: CanvasText` cho `.nh-badge__dot` để không mất ranh giới pill khi hệ điều hành bỏ màu nền.
- **Chế độ đếm ngược:** Khi `cooldownSeconds > 0`, hiển thị họ `warning` kèm chấm tròn, văn bản `<label || 'Cooldown'> <N>s` với `font-variant-numeric: tabular-nums` tránh giật chiều rộng; dọn timer trong `disconnectedCallback()`. Khi về `0`, tự chuyển sang `success` + `dot` + `activeLabel` và phát `nh-cooldown-end`.
- CSS đặt tại `nh-badge.styles.ts`, đăng ký 1 lần qua `document.adoptedStyleSheets` trong `index.ts`; mọi selector bắt đầu bằng `.nh-badge`.

## Sai lệch đã biết so với §B

- Chưa kiểm thử thực tế trên screen reader và Windows High Contrast (Forced Colors Mode); mới kiểm tra cấu trúc DOM và CSS rules.
