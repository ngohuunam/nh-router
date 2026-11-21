# spec.md — nh-command-palette (Hộp lệnh ⌘K) — mục AB

**Tag:** `<nh-command-palette>` · **Class:** `NhCommandPalette`
**Trạng thái:** `IMPLEMENTED` — 2026-11-21 (bản tối giản, **chưa APPROVED**: sai lệch §AB — xem "Sai lệch đã biết")
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §AB · `docs/design/UI-SPEC.md` §16 ·
`design-light.svg` / `design-dark.svg` (snapshot từ `docs/design/mockups/10-command-box/command-box-{light,dark}-current.svg`)

## Mục đích & phạm vi

Điểm vào lệnh tiếng Việt trên topbar (nút "Hộp lệnh (⌘K)" trong `main.ts`; phím tắt Ctrl/Meta+K
do shell `main.ts` xử lý). Gửi prompt tới `/api/assistant/ask`, hiển thị một trong 3 loại kết quả
(`query_answer` / `clarification` / `draft_proposal`) và commit bản nháp khi người dùng duyệt.
Không chứa logic phân tích lệnh — phân tích chạy phía backend qua client nội bộ (UI-SPEC §16).

## Props (công khai)

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `open` | Boolean | `false` | Hiện/ẩn palette; `false` render rỗng |

## States nội bộ

`prompt` (ô nhập) · `loading` · `result: AskResult` · `error` (chuỗi lỗi request).

## Events phát (bubbles)

| Event | Detail | Khi nào |
|---|---|---|
| `close` | — | Esc · nút "Đóng" · click backdrop (chỉ khi bấm đúng nền) |
| `committed` | — | Commit bản nháp thành công (`POST /api/routing/drafts/{id}/commit`) |

## Hành vi đã triển khai

- **Enter gửi prompt; bỏ qua khi `e.isComposing`** — guard IME tiếng Việt (UI-SPEC §16; có test
  `ui/src/__tests__/app.test.ts`). Esc đóng, `preventDefault`.
- `clarification`: `result.options` hiển thị thành hàng nút chip — bấm điền lại prompt và gửi lại.
- `draft_proposal`: nút "Xác nhận áp dụng nháp" → commit với `base_version` trả về; thành công thì
  reset `result`/`prompt`, bắn `committed`, tự đóng.
- Lỗi request hiển thị dòng chữ đỏ trong palette (`--error` hardcode `#dc2626` — chưa qua token).

## Sai lệch đã biết so với §AB / UI-SPEC §16 (chưa làm — chặn APPROVED)

- Chưa có **thẻ xác nhận lệnh AI đánh số hành động** + dòng kết quả mô phỏng + nút Xem diff (mục AB) —
  hiện chỉ badge `kind` + message.
- Chưa có **điều hướng nhanh khi gõ tên trang/lệnh** (phần ⌘K thường trước khi rơi vào AI).
- Chưa dùng `<dialog>` gốc + Invoker Commands theo mục H — hiện là div backdrop tự quản
  (`role="dialog"` + `aria-label`, khóa Esc tay).
- Chưa có skeleton "Đang phân tích lệnh…" theo mục L (nút chỉ đổi chữ "Đang xử lý...").
- Styles dùng class toàn cục `app.css` (`.nh-dialog*`, `.nh-btn`, `.nh-card`, `.nh-badge`) —
  chưa tách `nh-command-palette.styles.ts`.
