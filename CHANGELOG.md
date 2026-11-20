# Changelog

Tất cả thay đổi đáng chú ý của dự án `nh-router` được ghi nhận tại đây theo chuẩn [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0] - 2026-11-20

### Added
- Khởi tạo git repository và `.gitignore` chuẩn hóa cho môi trường Python/Node/Vite.
- Tạo báo cáo audit UI `docs/UI-AUDIT-2026-11-20.md` đối chiếu `docs/design/tokens.css`, `docs/design/COMPONENTS.md`, `docs/design/UI-SPEC.md` và `docs/DESIGN.md` với bộ quy chuẩn `modern-web-guidance` (phiên bản `2026_11_10-47b4c80e`), kèm phép đo tương phản WCAG 2.1 cho toàn bộ bảng màu và danh mục 10 hạng mục cần cập nhật (`C1`–`C4`, `M1`–`M6`).
- Tạo `SPEC.md` (v0.1.0) tổng hợp kiến trúc hệ thống, stack kỹ thuật đã chốt, danh mục tài liệu và Audit & Bug Fix Matrix.
- Tạo `CHANGELOG.md` làm nhật ký thay đổi chuẩn của dự án.
- Tạo bộ test kiểm chứng baseline `tests/test_design_spec.py` (4 test kiểm tra bộ tài liệu cốt lõi, mục lục mockup và các token nền tảng trong `docs/design/tokens.css`).
- Kế thừa nguyên trạng bộ tài liệu thiết kế ban đầu: `docs/DESIGN.md`, `docs/BACKEND-AUDIT-2026-11-20.md`, `docs/design/UI-SPEC.md`, `docs/design/COMPONENTS.md`, `docs/design/tokens.css`, 74 file trong `docs/design/mockups/` (59 bản `*-current.svg`), và `skills/routing-studio-agent/SKILL.md`.

### Changed
- Cập nhật `README.md` bổ sung badge trạng thái test (`4/4 Passing`) và mục lục đầy đủ tới các tài liệu đặc tả, báo cáo audit và lệnh chạy test.
