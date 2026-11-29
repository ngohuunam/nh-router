# spec.md — nh-collapsible (Thu gọn / Mở rộng) — mục K

**Tag:** `<nh-collapsible>` · **Class:** `NhCollapsible`
**Trạng thái:** `APPROVED` — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §K · `design.svg` (snapshot từ `docs/design/components/collapsible/design.svg`)

## Mục đích & phạm vi

Khối thu gọn/mở rộng hai biến thể chuẩn:
- `details`: `<details>` + `<summary>` gốc cho hàng chi tiết Logs, cấu hình nâng cao trong form leg/provider.
- `lane`: đầu lane Studio có tay kéo `⋮⋮` độc lập, nút `<button type="button" aria-expanded>`, tóm tắt/badge luôn lộ khi thu gọn, menu `⋮` tách rời nút thu mở, thân dùng `hidden="until-found"` + `beforematch`.

## Props & Public API

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `variant` | `'details' \| 'lane'` | `'details'` | Kiểu hiển thị |
| `open` | `boolean` | `false` | Trạng thái mở/đóng |
| `heading` | `string` | `''` | Tiêu đề mục (không lồng thẻ heading vào `<summary>`) |
| `summaryMeta` | `TemplateResult \| string` | `''` | Tóm tắt số liệu luôn hiện cả khi thu gọn |
| `badgeText` | `string` | `''` | Badge trạng thái/lỗi luôn hiện ở đầu mục |
| `badgeVariant` | `NhBadgeVariant` | `'neutral'` | Màu ngữ nghĩa badge |
| `draggable` | `boolean` | `false` | Hiện tay kéo `⋮⋮` ở biến thể `lane` |
| `actions` | `TemplateResult \| null` | `null` | Cụm nút phụ (như `⋮`) đứng ngoài nút toggle |
| `body` | `TemplateResult \| null` | `null` | Nội dung khi mở |
| `storageKey` | `string` | `''` | Khóa nhớ trạng thái thu/mở trong `localStorage` |
| `tone` | `'neutral' \| 'chain-text' \| 'chain-vision' \| 'chain-image' \| 'chain-video'` | `'neutral'` | Màu tint đầu lane |

## Persistence (`0.5.16`)

- Trạng thái thu/mở được lưu riêng theo user; khi đổi sang user chưa lưu, khôi phục giá trị `open` được truyền lúc component kết nối lần đầu (mặc định `false`).
- Đổi lại user cũ khôi phục giá trị đã lưu; component không có `storageKey` giữ cơ chế điều khiển bằng prop.
- Hồi quy default-open/default-closed được kiểm chứng bằng Vitest; không thay đổi hình thức hay public API.

## Events phát (`bubbles: true`)

| Event | Detail | Khi nào |
|---|---|---|
| `nh-toggle` | `{ open: boolean }` | Khi người dùng mở/đóng hoặc trình duyệt kích hoạt `beforematch` |

## Hành vi & Accessibility (`modern-web-guidance`: `accordion`, `search-hidden-content`, §K)

- Light DOM, `shadowRoot === null`.
- `details`: `list-style: none`, chevron `::before` xoay `--dur-base`, `details::details-content` dùng `interpolate-size: allow-keywords`, `contain: layout`, `transition: block-size, content-visibility, display` + `transition-behavior: allow-discrete;` tách dòng dưới `prefers-reduced-motion: no-preference`.
- `lane`: cấm đặt `touch-action: none` lên cả lane — chỉ đặt lên `.nh-collapsible__handle` (`⋮⋮`); nút `aria-expanded` không bọc nút con; phần thân khi đóng mang `hidden="until-found"` (nền/viền/đệm đặt ở lớp bọc con `.nh-collapsible__lane-inner`, không đặt trực tiếp lên phần tử mang `hidden="until-found"`).
