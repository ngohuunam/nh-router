# Kiểm chứng và rà giao diện — 0.9.39

## Vòng 1 — tái hiện
- Ảnh người dùng: panel **Kiểm tra tất cả model…** mở ra nhưng không có cách đóng; border panel chạm sát nội dung Chẩn đoán; Credential/select cần giữ bố cục gọn trong Inspector 312px.
- Root cause: `batchSetupLegId` chỉ là state mở panel, không có dismiss action; nhánh result/preview cũng không có dismiss action. Native select kế thừa font-weight từ nhãn ở mobile nên khác dropdown Dây.

## Vòng 2 — sau sửa 0.9.38
- Setup và result có nút đóng riêng, câu hướng dẫn ở hàng riêng; đóng chỉ ẩn panel bằng `batchSetupLegId`, không xóa preview/job trong `batchChecksByScope`.
- Nút Inspector đổi thành **Mở tiến độ kiểm tra…** khi leg có preview/job đang chạy; mở lại không tạo POST mới, vẫn hiển thị progress và cho dừng job.
- Panel có `margin-block-start` và padding riêng để border không dính với nội dung trước đó; select/option đồng nhất family, weight 400, line-height và 13px desktop / 16px mobile; `inline-size:100%`, `min-inline-size:0`, `border-box` giữ nguyên.
- Chromium: `PASS: 12 cấu hình; bố cục, keyboard, preview và job không lỗi.` Các cấu hình 1440/390/320px × light/dark × live/draft; không tràn ngang, lỗi JS/console hoặc toast; API mock hoàn toàn, không gọi provider thật hay ghi catalog.
- Các ảnh và kết quả cuối: `final-0.9.38-inspector.png`, `final-0.9.38-390-light-live.png`, `final-0.9.38-results.json`.

## Kiểm thử toàn dự án UI
- `npm test`: 58 files / 328 tests PASS; có cảnh báo Lit dev-mode chuẩn của môi trường Vitest.
- `npx vitest run src/__tests__/studio-model-check.test.ts`: 14 tests PASS, gồm setup/preview/job close-reopen và cancel.
- `npm run build`: PASS, 233 modules; bundle 0.9.38.
- `python -m pytest tests/test_design_spec.py -q`: 15 PASS.
- `git diff --check`: PASS, chỉ cảnh báo line-ending LF/CRLF.
- Không restart backend; không gọi provider/model thật.
- Giới hạn: chưa screen reader, forced-colors hoặc thiết bị cảm ứng thật.

## Vòng 3 — tách hàng nút đóng 0.9.39
- Nút **Đóng thiết lập kiểm tra** nằm trực tiếp dưới câu hướng dẫn, không còn là phần tử con của hàng heading; CSS giữ setup một cột nên câu hướng dẫn dùng toàn bề ngang và nút vẫn đạt 44px.
- Verifier được cập nhật để đo nút đóng ở hàng trực tiếp của setup. Chromium production verifier: **PASS 12 cấu hình** (1440/390/320px × light/dark × live/draft), `after-results.json` có 12/12 `faults: []`; không lỗi JS/console, tràn ngang, request ghi ngoài dự kiến hoặc toast.
- `npx.cmd vitest run`: **58 files / 328 tests PASS**; `npm.cmd run build`: **PASS, 233 modules**, bundle `0.9.39`; `python -m pytest tests/test_design_spec.py -q`: **15 PASS**; `git diff --check`: PASS (chỉ cảnh báo line-ending LF/CRLF).
- `python -m pytest tests/atoms/test_arch_guard.py -q` không dùng làm gate toàn suite vì B10 cố ý yêu cầu `ui/` không có diff; khi sửa UI, chạy guard với `-k "not test_b10_ui_untouched"`.
