# `nh-toast-warning-manager` — Quản lý cảnh báo toast

**Tag:** `nh-toast-warning-manager` · **Nhóm:** `app` · **Trạng thái:** `TESTED` (2026-12-24)

## Mục đích

Cho phép từng user, trên trình duyệt hiện tại, xem lại các cảnh báo toast đã gặp và bật/tắt từng nhóm, từng dòng hoặc tất cả. Cảnh báo đã tắt không được phát ra toast; cảnh báo bình thường khác không bị ảnh hưởng.

## Public API

| Thành viên | Chữ ký | Mô tả |
|---|---|---|
| `openForUser` | `(userId?: string) => Promise<void>` | Nạp tuỳ chọn đã lưu theo user rồi mở dialog |
| `close` | `() => void` | Đóng dialog hiện tại |

## Hành vi

- Ghi nhận cảnh báo `variant="warning"` tại `filterWarningToast` (`ui/src/lib/toast-warning-prefs.ts`). Tiêu đề họ `Cảnh báo cấu hình (N)` / `Cảnh báo (N)` được tách dòng theo ` · `, chuẩn hoá tiền tố `Leg <ID>:` để gom các dòng cùng nội dung thành nhóm.
- Một nhóm hiện công tắc `role="switch"` (indeterminate khi chỉ tắt một phần), danh sách dòng con và nút mở rộng `aria-expanded` + `aria-controls`.
- Tắt nhóm khoá các dòng con; bật lại nhóm bật đủ các dòng. Tắt từng dòng cũng làm công tắc nhóm thành indeterminate.
- Footer có **Bật tất cả**, **Tắt tất cả**, **Đóng**; đóng bằng Escape hoặc lớp nền nhờ `nh-dialog` gốc.
- Tuỳ chọn lưu `localStorage` qua `getUserStorageKey`; phạm vi tối đa 200 cảnh báo đã gặp. Dữ liệu hỏng được bỏ qua.
- Trạng thái thao tác thông báo trong live region `role="status"`; `Tất cả` dùng key lưu riêng, không trộn với user đang chọn.

## Accessibility & layout

- Light DOM, dùng `<dialog>` gốc qua `nh-dialog`; label bọc input native; giữ label-in-name cho nút mở rộng.
- `@media (pointer: coarse)` nâng vùng chạm tới `var(--target-size)` (44px); tiêu đề dài wrap; danh sách cuộn theo body dialog.
- Chuyển động dùng token `--dur-*`/`--ease-*`, có `prefers-reduced-motion: reduce`.

## Kiểm chứng

- `ui/src/__tests__/toast-warning-prefs.test.ts`, `nh-toast-warning-manager.test.ts`, `app-toast-warning-manager.test.ts`.
- `npx vitest run`: 61 files / 339 tests PASS; `npm run build`: 236 modules; `tests/test_design_spec.py`: 15 passed.
- Chưa kiểm thủ công bằng trình duyệt/screen reader/thiết bị thật trong phiên này.
