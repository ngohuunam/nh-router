# Hướng thiết kế đã chọn

Ngày: 2026-12-22. Phạm vi: lập kế hoạch, chưa triển khai tính năng.

## Lựa chọn

Lựa chọn nhận từ bước hỏi đáp: **Hướng 1 — Inspector (Đề xuất)**.

- Giữ Routing Studio hiện tại, không thêm trang Test Lab.
- Kiểm tra mọi model theo một leg nằm trong Leg Inspector → Chẩn đoán.
- Kiểm tra dây nằm tại vùng dây, chỉ kiểm tra model hiệu lực của từng leg.
- Đây là hai thao tác độc lập, không tự kích hoạt lẫn nhau.

## Các phương án đã trình bày

1. [Inspector](design-demos/dir-1-inspector.html) — [desktop](design-demos/dir-1.png), [mobile](design-demos/dir-1-mobile.png).
2. [Báo cáo tuần tự](design-demos/dir-2-sequence.html) — [desktop](design-demos/dir-2.png), [mobile](design-demos/dir-2-mobile.png).
3. [Test Lab](design-demos/dir-3-lab.html) — [desktop](design-demos/dir-3.png), [mobile](design-demos/dir-3-mobile.png).

Các prototype dùng dữ liệu giả và chỉ mô phỏng tương tác. Chúng xác định vị trí/luồng thông tin, không thay thế đặc tả trong [kế hoạch](IMPLEMENTATION-PLAN.md). Khi khác nhau, dùng kế hoạch cho hành vi; không coi số liệu minh họa là kết quả live.

## Giới hạn

Đã kiểm tra tương tác và tràn ngang bằng Playwright; chưa hoàn tất polish thị giác và audit accessibility. Chi tiết trong [nhật ký kiểm chứng](polish-log.md). Không khẳng định prototype đã đạt nghiệm thu production.
