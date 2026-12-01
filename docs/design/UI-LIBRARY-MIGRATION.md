# UI library migration — NH Router 0.5.21

Ngày: **2026-12-01** · Library **0.1.0** · Trạng thái **pilot**.

Đã triển khai việc tách theo [kế hoạch](UI-LIBRARY-EXTRACTION-PLAN.md) sang **`D:/Code/nh-ui`**. Nguồn implementation mới nằm ở `packages/ui` (21 core) và `packages/router-ui` (10 presentation). Catalog độc lập có đủ **31 entries**; spec/SVG nguồn được giữ làm provenance.

## Consumer Router

- `ui/package.json` và lockfile cài `@nh/ui` / `@nh/router-ui` từ tarball trong `ui/vendor/`; không alias source sibling.
- Các module cũ dưới `ui/src/components/` là compatibility forwarding entries; không giữ hai bản implementation.
- `ui/src/lib/ui-library-host.ts` giữ HTTP ask/simulate/commit/discard và preset storage theo active user; truyền services/storage vào presentation package.
- `ui/src/lib/ui-library-collapsible.ts` quản lý persistence ở host bằng composition trên cùng constructor core, tránh đăng ký hai implementation cho một tag.
- `ui/src/styles/ui-library-bridge.css` ánh xạ namespace mới tới tokens Router hiện hữu. Source tokens, animation và app layout giữ tại consumer để tránh drift hình thức. Alias tạm cần được loại bỏ theo gate migration tiếp theo.
- Backend chỉ đổi version sang **0.5.21**; không thay đổi routing, database hay protocol bridge.

## Kiểm chứng

| Phạm vi | Kết quả |
| --- | --- |
| Router Vitest | **43 files / 206 tests PASS**, 34.16s |
| Router production build | `tsc && vite build` PASS, UI **0.5.21** |
| Design/version guard | **15/15 pytest PASS** |
| Workspace library | **34 files / 156 tests PASS**, typecheck và hai package build PASS |
| Packed consumers | HTML/JS và Lit build độc lập từ tarball; strict declarations, Lit dedupe, exports/boundaries PASS |
| Chromium | Catalog 31 entries; form/table/dialog, table control, iframe adoption/reconnect, nonce CSP; 5 màn hình Router trước/sau ở 1440 Light và 390 Dark không page errors/page overflow trong fixture |

Hai test Router được cập nhật theo hợp đồng mới: masked secret không đưa plaintext vào live region ẩn; style idempotence dùng Document cô lập và kiểm tra nonce. Không bỏ assertion hoặc skip để đạt suite.

Chi tiết tại `D:/Code/nh-ui/docs/VERIFICATION.md`, kiến trúc tại `D:/Code/nh-ui/SPEC.md`, CSS ownership và rollback tại `D:/Code/nh-ui/docs/`.

### Modern Web Guidance

Đã đối chiếu `custom-elements` và `web-components`: callback connect có thể chạy nhiều lần, cleanup khi disconnect, style theo ownerDocument, giữ native controls và Light DOM theo thiết kế hiện hành.

## Chưa nghiệm thu

**P5 còn mở**: chưa có sản phẩm thực thứ hai, fixture không được tính là adoption thực. Chưa chạy Firefox/WebKit, zoom 200%, toàn bộ keyboard/theme/width matrix, screen reader và cảm ứng thật; chưa nghiệm thu tất cả flow trên server live. Browser checks dùng API giả, không ghi database. Chưa diễn tập rollback toàn tree, chưa publish registry hoặc chọn license phát hành; package private/UNLICENSED.

Giữ compatibility entries và trạng thái library/catalog **TESTED / pilot** đến khi các gate liên quan đạt. Snapshot source/dist trước migration lưu local trong `D:/Code/nh-ui/artifacts/`; phục hồi có chọn lọc để giữ các thay đổi chưa commit có sẵn. Không commit trong phiên này.
