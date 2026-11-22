# spec.md — nh-error-script-dialog (Kịch bản lỗi 6 lớp & Step chain editor) — mục P

**Tag:** `<nh-error-script-dialog>` · **Class:** `NhErrorScriptDialog`
**Trạng thái:** `APPROVED` — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §P · `docs/design/UI-SPEC.md` §11 · `design.svg` (snapshot `step-chain-editor/design.svg`) + `design-light.svg` / `design-dark.svg`

## Mục đích & phạm vi

Dialog rộng `720–900px` mở từ Inspector của leg → tab Kịch bản lỗi → Sửa, hoặc từ form Leg (§13.2). Sửa chuỗi xử lý cho 6 lớp lỗi (`5xx`, `429`, `timeout`, `stream_error`, `key_exhausted`, `4xx`) trên **một leg**, lưu vào bản nháp Studio.

## Props & Public API

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `open` | `boolean` | `false` | Hiện/ẩn dialog qua `<nh-dialog>` |
| `legId` | `string` | `''` | Mã leg đang sửa |
| `providerLabel` | `string` | `''` | Tên provider hiển thị ở phụ đề |
| `modelId` | `string` | `''` | Mã model hiển thị ở phụ đề |
| `preset` | `'standard' \| 'persistent' \| 'fail_fast' \| 'custom'` | `'standard'` | Preset hiện hành |
| `script` | `NhErrorScriptMap` | `{}` | Bản đồ 6 lớp lỗi → danh sách bước `{ action, times?, seconds? }` |
| `otherLegs` | `NhErrorScriptDonor[]` | `[]` | Danh sách leg khác để "Sao chép từ leg khác" |

## Events phát (`bubbles: true`)

| Event | Detail | Khi nào |
|---|---|---|
| `save-script` / `nh-save-script` | `{ legId, preset, script }` | Bấm "Lưu vào bản nháp" khi hợp lệ |
| `close` / `nh-close` | `{}` | Đóng/Hủy dialog |

## Hành vi & Accessibility (`modern-web-guidance`: `dialog`, §P)

- Light DOM, `shadowRoot === null`.
- Dùng `<nh-dialog size="wide" closedby="none">` gốc (`showModal()`), KHÔNG dùng backdrop div tự chế.
- Dùng `willUpdate()` để clone sâu `script` khi mở/đổi prop — tránh cảnh báo Lit `change-in-update`.
- Preset segmented (`standard` / `persistent` / `fail_fast`): nếu đã sửa tay, hiện thanh xác nhận inline ngay trong dialog trước khi ghi đè (không dùng `window.confirm`).
- Mỗi lớp lỗi là một hàng chứa chuỗi `<ol>` các chip bước: tham số `times` (Thử lại) / `seconds` (Cooldown) bấm sửa trực tiếp; chip kết thúc `Dừng` đảo màu `--text`/`--surface`; nút `←` `→` đổi thứ tự; nút `✕` gỡ bước; nút `+ bước` `<nh-popover>` thêm bước mới.
- Kiểm chứng hợp lệ thời gian thực khớp backend (`validate_error_script`): mọi lớp kết thúc bằng `next_leg` hoặc `stop`; `mark_key_dead` không đứng cuối; cảnh báo nếu `stream_error` có `retry`. Khóa nút Lưu khi chưa hợp lệ.
