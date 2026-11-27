# spec.md — nh-leg-card (Thẻ leg & chip năng lực) — mục O

**Tag:** `<nh-leg-card>` · **Class:** `NhLegCard`
**Trạng thái:** `APPROVED` — 2026-11-26 (Vitest + tsc/build + công tắc bật/tắt leg trực tiếp trên dây)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §O · `design.svg` (snapshot từ `docs/design/components/leg-card/design.svg`)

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
