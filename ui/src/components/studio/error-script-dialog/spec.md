# spec.md — nh-error-script-dialog (Kịch bản lỗi 6 lớp) — mục P

**Tag:** `<nh-error-script-dialog>` · **Class:** `NhErrorScriptDialog`
**Trạng thái:** `IMPLEMENTED` — 2026-11-21 (bản tối giản, **chưa APPROVED**: sai lệch §P — xem "Sai lệch đã biết")
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §P · `docs/design/UI-SPEC.md` §11 ·
`design-light.svg` / `design-dark.svg` (snapshot từ `docs/design/mockups/03-leg-editor/error-script-editor-dialog-{light,dark}-current.svg`)

## Mục đích & phạm vi

Mở từ Inspector của leg → tab "Kịch bản lỗi" → Sửa (UI-SPEC §11). Sửa kịch bản xử lý lỗi của
**một leg**, lưu vào **bản nháp Studio** (hiệu lực sau commit). Dialog đích 720–900px (§11).

## Props (công khai)

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `open` | Boolean | `false` | Hiện/ẩn dialog; `false` render rỗng |
| `legId` | String | `""` | Định danh leg đang sửa (hiện trong tiêu đề, trả về trong `save-script`) |
| `script` | `Record<string, Array<{action: string; times?: number}>>` | `{}` | Kịch bản hiện tại của leg (khóa = lớp lỗi) |

## Miền dữ liệu

- **6 lớp lỗi cố định** (`ERROR_CLASSES`): `5xx` · `429` · `timeout` · `stream_error` · `key_exhausted` · `4xx`.
- **4 hành động** (`ACTIONS`): `retry` · `switch_key` · `next_leg` · `stop`.

## Events phát (bubbles)

| Event | Detail | Khi nào |
|---|---|---|
| `save-script` | `{legId, script}` | Bấm "Lưu kịch bản vào nháp" |
| `close` | — | Nút Đóng · click backdrop (chỉ khi bấm đúng nền) |

## Hành vi đã triển khai

- `updated()`: khi `script` hoặc `open` đổi → clone sâu `script` vào `draftScript` — sửa trong
  dialog không ảnh hưởng prop gốc cho tới khi Lưu.
- Chọn `retry` đặt chuỗi mặc định `[{action: "retry", times: 1}, {action: "next_leg"}]`;
  các hành động khác đặt chuỗi 1 bước `[{action}]`.
- Có test: render đúng 6 hàng lớp lỗi (`ui/src/__tests__/app.test.ts`).

## Sai lệch đã biết so với §P / UI-SPEC §11 (chưa làm — chặn APPROVED)

- Chưa có **Preset segmented** (Chuẩn / Kiên trì / Dừng ngay) + "Sao chép từ leg khác".
- Chưa có **chuỗi bước dạng chip nối →** — hiện mỗi lớp chỉ 1 `<select>` chọn 1 hành động;
  `times` của `retry` chưa sửa được; không sắp lại thứ tự bước.
- Chưa có **dòng trạng thái hợp lệ** ở chân dialog ("kết thúc bằng Leg kế hoặc Dừng").
- Chưa dùng `<dialog>` gốc theo mục H — div backdrop tự quản (`role="dialog"` + `aria-label`).
- Styles dùng class toàn cục `app.css` (`.nh-dialog*`, `.nh-btn`, `.nh-table`, `.nh-select`,
  `.nh-mono`) — chưa tách `nh-error-script-dialog.styles.ts`.
