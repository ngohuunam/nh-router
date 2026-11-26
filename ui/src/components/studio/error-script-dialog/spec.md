# spec.md — nh-error-script-dialog (Kịch bản lỗi 7 lớp, Kịch bản tùy chỉnh & Step chain editor) — mục P

**Tag:** `<nh-error-script-dialog>` · **Class:** `NhErrorScriptDialog`
**Trạng thái:** `APPROVED` — 2026-11-26 (nâng cấp `0.4.14`: `custom_rules` theo mã HTTP & nội dung response, `delay_ms`/`backoff`, `respect_retry_after`, `after_failures`, `auto_lock_keys`, Rule Tester, Quick Templates & Áp dụng nhiều Leg; `0.4.15`: ReDoS/length/count guards, giữ `_statusDraftText` khi nhập mã sai, sync `_activeParamKey` khi dời bước, auto `delay_ms = 500` cho `exponential`, lọc leg không đủ ngưỡng `turn_limit`, `@media` mobile/forced-colors)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §P · `docs/design/UI-SPEC.md` §11 · `design.svg` (snapshot `step-chain-editor/design.svg`) + `design-light.svg` / `design-dark.svg`

## Mục đích & phạm vi

Dialog rộng `720–928px` mở từ Inspector của leg → nút Cấu hình kịch bản lỗi. Sửa danh sách kịch bản tùy chỉnh (`custom_rules`, ưu tiên khớp đầu tiên từ trên xuống theo mã HTTP và/hoặc chuỗi/regex nội dung response) cùng 7 lớp lỗi mặc định (`5xx`, `429`, `timeout`, `stream_error`, `key_exhausted`, `4xx`, `turn_limit`), thử nghiệm nhanh (Rule Tester) và lưu vào bản nháp Studio cho 1 hoặc nhiều Leg.

## Props & Public API

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `open` | `boolean` | `false` | Hiện/ẩn dialog qua `<nh-dialog>` |
| `legId` (`leg-id`) | `string` | `''` | Mã leg đang sửa |
| `providerId` (`provider-id`) | `string` | `''` | Mã provider của leg đang sửa (để lọc "Cùng Provider") |
| `providerLabel` (`provider-label`) | `string` | `''` | Tên provider hiển thị ở phụ đề |
| `modelId` (`model-id`) | `string` | `''` | Mã model hiển thị ở phụ đề |
| `preset` | `'standard' \| 'persistent' \| 'fail_fast' \| 'custom'` | `'standard'` | Preset hiện hành |
| `script` | `NhErrorScriptMap` | `{}` | Bản đồ 7 lớp lỗi + `custom_rules?: CustomErrorRule[]` + `auto_lock_keys?: boolean` |
| `otherLegs` | `NhErrorScriptDonor[]` | `[]` | Danh sách leg khác để "Sao chép từ leg khác" và "Áp dụng nhiều Leg" |
| `turnLimitEligible` (`turn-limit-eligible`) | `boolean` | `false` | Chỉ bật `Dừng (HTTP 400)` ở lớp `turn_limit` khi Leg, Provider hoặc ít nhất 1 Key có `max_requests_per_turn > 0` |
| `keyCount` (`key-count`) | `number` | `0` | Số lượng key của Leg (cảnh báo khi `keyCount === 1` mà bật khóa key) |

## Events phát (`bubbles: true`)

| Event | Detail | Khi nào |
|---|---|---|
| `save-script` / `nh-save-script` | `{ legId, preset, script, targetLegIds }` | Bấm "Lưu kịch bản" khi hợp lệ |
| `close` / `nh-close` | `{}` | Đóng/Hủy dialog |

## Hành vi & Accessibility (`modern-web-guidance`: `dialog`, §P)

- Light DOM, `shadowRoot === null`, `<nh-dialog size="wide" closedby="none">`.
- Bố cục thu gọn (compact density): mỗi kịch bản tùy chỉnh hiển thị dạng 1 dòng tóm tắt và chỉ bung form chi tiết khi bấm sửa; dòng `Hết lượt` chỉ giữ cụm nút `Leg kế (Failover)` / `Dừng (HTTP 400)` không lặp lại chip `+ bước`; thông số nâng cao (`delay_ms`, `backoff`, `respect_retry_after`, `after_failures`) mở qua nút cài đặt trên từng chip.
