# nh-router

![Tests](https://img.shields.io/badge/Tests-13%2F13%20Passing-047857)

Router proxy thế hệ mới cho coding agents (Claude Code, Cursor, Cline, Roo Code, Codex, Hermes...),
thay thế `smart-ai-router`. Nguyên tắc lõi giữ nguyên: **router chỉ route và log,
không quản lý hay cắt xén context**.

Điểm khác biệt của `nh-router`:

- **Định tuyến khai báo theo dây (chain)**: request được phân loại ngay ở đầu vào
  (`TEXT_TOOL` / `VISION` / `IMAGE` / `VIDEO`), gán qua ma trận `client × loại request` tới một template dây.
- **Cổng theo thuộc tính**: mỗi leg (`Provider + Model`) khai thuộc tính kèm Allow/Block;
  cổng vào leg là phép AND của mọi thuộc tính — không cần viết luật tay.
- **Kịch bản xử lý lỗi riêng từng leg**: lỗi nào → thử lại / đổi key / nhảy leg / dừng,
  do chính leg đó quyết.
- **Người và agent dùng chung một state**: UI (Routing Studio) và agent (qua tool + skill + hộp lệnh ⌘K)
  sửa cùng một cấu hình; agent thao tác bằng `draft → validate → simulate → commit`.
- **UI xây mới hoàn toàn** theo `modern-web-guidance`: design tokens,
  `color-scheme: light dark`, `<dialog>`/Popover gốc, canvas bằng phần tử DOM
  để agent đọc hiểu được (Machine Experience).

## Cấu trúc dự án & Tài liệu

- [SPEC.md](SPEC.md) — đặc tả kiến trúc tổng thể (v0.1.2) và Audit & Bug Fix Matrix.
- [AGENTS.md](AGENTS.md) — quy chuẩn làm việc nhanh cho AI Agents (Micro-Atom ≤ 250 dòng & CLI `nhctl`).
- [CHANGELOG.md](CHANGELOG.md) — nhật ký thay đổi dự án.
- [docs/ATOMIC-ARCHITECTURE-RULES.md](docs/ATOMIC-ARCHITECTURE-RULES.md) — bộ quy tắc kiến trúc Micro-Atom (`A1`–`A8`), cây thư mục 2 cấp, bảng tách module kế thừa và đặc tả CLI Agent-First `nhctl`.
- [docs/DESIGN.md](docs/DESIGN.md) — tài liệu thiết kế đã chốt (mô hình định tuyến, cổng, kịch bản lỗi, bề mặt tool cho agent, quy tắc UI & stack kỹ thuật).
- [docs/BACKEND-AUDIT-2026-11-20.md](docs/BACKEND-AUDIT-2026-11-20.md) — báo cáo audit backend `smart-ai-router` v2.7.77.
- [docs/BACKEND-PLAN.md](docs/BACKEND-PLAN.md) — kế hoạch & đặc tả kỹ thuật chi tiết phát triển Backend (`0.2.0-plan-rev3`).
- [docs/UI-AUDIT-2026-11-20.md](docs/UI-AUDIT-2026-11-20.md) — báo cáo audit bộ UI theo `modern-web-guidance` (kèm số đo WCAG 2.1 và kế hoạch vá `C1`–`C4`, `M1`–`M6`).
- [docs/design/UI-SPEC.md](docs/design/UI-SPEC.md) — thông số giao diện chuẩn cho mọi màn hình.
- [docs/design/COMPONENTS.md](docs/design/COMPONENTS.md) — đặc tả 31 nhóm component dùng chung (`A`–`AE`).
- [docs/design/tokens.css](docs/design/tokens.css) — bảng design tokens chuẩn Light/Dark.
- [docs/design/mockups/INDEX.md](docs/design/mockups/INDEX.md) — mục lục mockup thiết kế (59 bản `*-current.svg`).
- [skills/routing-studio-agent/SKILL.md](skills/routing-studio-agent/SKILL.md) — bản nháp skill cho agent thao tác cấu hình.

## Kiểm thử đặc tả

```powershell
python -m pytest -v
```

## Trạng thái

Đang ở giai đoạn thiết kế & chuẩn hóa đặc tả (chưa có mã nguồn runtime proxy/UI).
Các điểm còn mở nằm ở cuối [docs/DESIGN.md](docs/DESIGN.md) và mục 5 của [docs/UI-AUDIT-2026-11-20.md](docs/UI-AUDIT-2026-11-20.md).
