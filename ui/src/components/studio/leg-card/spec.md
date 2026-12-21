# spec.md — nh-leg-card (Thẻ leg & chip năng lực) — mục O

**Tag:** `<nh-leg-card>` · **Class:** `NhLegCard`
**Trạng thái:** `APPROVED` — 2026-11-26 (Vitest + tsc/build + công tắc bật/tắt leg trực tiếp trên dây)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §O · `design.svg` (snapshot từ `docs/design/components/leg-card/design.svg`)

**Cập nhật 0.9.2 — 2026-12-20:** chip chữ năng lực (TEXT/TOOL/VISION/IMAGE/VIDEO) và các dòng notice (cooldown, tạm dừng/bị bỏ qua, cổng chặn, lỗi 15 phút) chuyển sang icon + tooltip theo yêu cầu người dùng; `design.svg` và mockup chữ là snapshot cũ, sai lệch chủ ý. Thực thi nằm ở `nh-ui` (`packages/router-ui/src/components/leg-card`), đây là compatibility entry.

## Mục đích & phạm vi

Hiển thị một leg (Provider + Model) trong dây ngang của Routing Studio (`variant="card"`, `158×64`) hoặc dạng hàng chọn trong ngăn catalog (`variant="catalog"`, cao `56px`). Thống nhất một component cho toàn bộ trạng thái (`active`, `selected`, `cooldown`, `paused`, `draftNew`, `error`, `gate-blocked`, `shared`, `loading`).

## Props & Public API

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `legId` | `string` | `''` | Mã định danh leg (`A-1`, `B-2`...) |
| `name` | `string` | `''` | Tên hiển thị chính của leg |
| `providerName` | `string` | `''` | Tên provider ngắn (`Prov A`) |
| `modelId` | `string` | `''` | Mã model (hiển thị trong `variant="catalog"`) |
| `keyCount` | `number` | `0` | Số lượng credentials gắn với leg |
| `capabilities` | `NhLegCapChip[]` | `[]` | `{ key: 'TEXT'\|'TOOL'\|'VISION'\|'IMAGE'\|'VIDEO', allowed: boolean }` |
| `status` | `'active' \| 'cooldown' \| 'paused' \| 'error' \| 'gate-blocked'` | `'active'` | Trạng thái vận hành của leg |
| `variant` | `'card' \| 'catalog'` | `'card'` | Thẻ ngang trên lane hay hàng danh sách trong catalog |
| `selected` | `boolean` | `false` | Viền accent 2px khi đang chọn trong Inspector |
| `draftNew` | `boolean` | `false` | Viền nét đứt accent + nhãn `+ NHÁP` |
| `shared` | `boolean` | `false` | Nhãn `dùng chung` khi xuất hiện ở > 1 dây |
| `highlighted` | `boolean` | `false` | Khoanh sáng khi khớp thanh lọc Studio |
| `loading` | `boolean` | `false` | Skeleton `158×64` giữ đúng kích thước |
| `alreadyInChain` | `boolean` | `false` | Mờ + khóa nút Thêm trong catalog |
| `cooldownSeconds` | `number` | `0` | Số giây cooldown key |
| `cooldownLabel` | `string` | `''` | Ghi chú cooldown (vd `cooldown key 1/2 · 15s`) |
| `errorRate15m` | `number` | `0` | Tỉ lệ lỗi 15 phút gần nhất (%) |
| `gateReason` | `string` | `''` | Lý do cổng chặn ở chế độ mô phỏng |
| `statsText` | `string` | `''` | Dòng số liệu 24h (`120 req · 0% lỗi · 42% cache`) |
| `draggable` | `boolean` | `false` | Hiện tay kéo `⋮⋮` |
| `canMovePrev` / `canMoveNext` | `boolean` | `false` | Bật/tắt nút dịch trái/phải trong menu `⋮` |
| `chainDisabled` | `boolean` | `false` | Leg đang tạm tắt trên dây này (`nh-leg-card--chain-disabled`, viền nét đứt, bỏ qua khi định tuyến) |
| `toggleDisabled` | `boolean` | `false` | Khóa công tắc trên thẻ (ví dụ khi leg đã tắt toàn hệ thống) |
| `toggleTitle` | `string` | `''` | Tooltip giải thích trạng thái công tắc trên thẻ |
| `pausedReason` | `string` | `''` | Thông điệp meta tùy biến khi thẻ ở trạng thái `paused` |
| `hideToggle` | `boolean` | `false` | Ẩn công tắc bật/tắt inline trên thẻ |

## Events phát (`bubbles: true`)

| Event | Detail | Khi nào |
|---|---|---|
| `nh-leg-select` | `{ legId: string }` | Bấm vào thẻ |
| `nh-leg-move` | `{ legId: string, direction: 'prev' \| 'next' }` | Chọn Di chuyển trái/phải |
| `nh-leg-toggle` | `{ legId: string, enabled: boolean }` | Bật/tắt công tắc inline trên thẻ hoặc chọn Tạm tắt / Bật lại trong menu `⋮` |
| `nh-leg-remove` | `{ legId: string }` | Chọn Gỡ khỏi dây |
| `nh-leg-add` | `{ legId: string }` | Bấm `+ Thêm` ở `variant="catalog"` |

## Hành vi & Accessibility (`modern-web-guidance`: `drag-and-drop`, `move-dom-element-without-losing-state`, §O)

- Light DOM, `shadowRoot === null`.
- Triển khai `connectedMoveCallback()` để giữ nguyên trạng thái khi đổi thứ tự bằng `moveBefore()`.
- `touch-action: none; user-select: none` **chỉ đặt trên tay kéo `.nh-leg-card__handle`** (`⋮⋮`), không khóa cuộn ngang của strip.
- Công tắc inline `<input type="checkbox" role="switch">` nằm trong `.nh-leg-card__row1`, chặn `click`/`pointerdown`/`change` lan ra thẻ hoặc pointer-drag, phóng vùng chạm `44×44` ở `@media (pointer: coarse)`, tuân thủ `prefers-reduced-motion` và `forced-colors`.
- Menu `⋮` dùng `<nh-popover mode="menu">` và chặn click lan ra thẻ để không bắn nhầm chọn thẻ hoặc `nh-row-click`.
- **Icon năng lực (0.9.2):** `capabilities` vẫn là public API (`key`, `allowed`). Mỗi năng lực hiện một icon 12px trong `nh-popover mode="tooltip"` (trigger icon-only `aria-label` = tooltip text): TEXT `type` "Văn bản", TOOL `wrench` "Công cụ", VISION `eye` "Thị giác", IMAGE `image` "Hình ảnh", VIDEO `video` "Video"; hậu tố " · hỗ trợ" / " · không hỗ trợ" theo `allowed`. Icon bị cổng chặn có gạch chéo đỏ; năng lực không có không hiện. Trigger không chứa chữ; vùng chạm 44px ở `pointer: coarse`.
- **Notice thành tooltip (0.9.2):** ở `variant="card"`, khi trạng thái hiệu lực khác `active`, thông báo cũ (cooldown, `pausedReason`/mặc định tạm dừng hoặc "đã tắt trên dây này — bị bỏ qua", `gateReason`/mặc định cổng chặn, "lỗi 15p: N% · stats") chỉ nằm trong `nh-popover mode="tooltip"` gắn ở cuối hàng icon (class `nh-leg-card__notice--warn|error|muted`). Không render `.nh-leg-card__meta` cho trạng thái không active; leg active giữ `statsText` (mặc định "0 req · 0% lỗi") dạng chữ. Bàn phím Tab tới trigger sẽ mở tooltip; `nh-leg-select` không bị chặn bởi trigger.
