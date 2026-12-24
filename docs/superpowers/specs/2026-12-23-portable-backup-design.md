# Bản sao lưu di động không mật khẩu

## Mục tiêu và quyết định đã chốt

Người dùng xác nhận bản ZIP không đặt mật khẩu, chứa API key đầy đủ và khôi phục được trên máy mới; đã được cảnh báo ai có ZIP đều đọc được API key. Thiết kế ngắn này ghi lại lựa chọn đó. Không xuất master key, không thay thuật toán mã hóa hoặc giảm bảo vệ DB đang chạy.

## Hiện trạng và nguyên nhân

GET /api/backup/export trên backend 0.9.36 trả 400 `Missing managed sidecar: ui_users.json`. File này chưa được tạo khi chưa có user; API người dùng vẫn trả cấu hình mặc định rỗng. Exporter lại bắt buộc file tồn tại. Bản lưu hiện giữ ciphertext nên cần master key nguồn; chỉ thêm API key mà bỏ các ciphertext khác sẽ chưa cho phép chuyển toàn bộ bản lưu sang máy mới.

## Các phương án

- Chỉ giữ ciphertext: ít thay đổi nhưng không đáp ứng khôi phục trên máy mới độc lập khóa cũ.
- ZIP được bảo vệ bằng mật khẩu riêng: bảo vệ tệp nhưng người dùng không chọn.
- ZIP không mật khẩu chứa giá trị secret đầy đủ: phương án người dùng chọn; cần cảnh báo rõ và quyền xuất secret nghiêm ngặt.

## Thiết kế

1. Sidecar chưa tồn tại dùng mặc định tương đương runtime, chỉ trong RAM, không tạo/sửa file nguồn. Sidecar đã tồn tại nhưng hỏng vẫn bị từ chối; phát hiện file xuất hiện/thay đổi trong lúc chụp.
2. Giữ nguyên các bảng/ciphertext trong logical snapshot. Bản xuất di động thêm entry allowlist `secrets/credentials.json`, version 1, ánh xạ chính xác `(table, id, column)` sang plaintext cho `leg_credentials.secret_ciphertext`, `leg_credentials.oauth_refresh_ciphertext` nếu có, và `clients.token_ciphertext`. Bao gồm cả token để bản lưu chuyển máy thực sự hoạt động. Master key không nằm trong ZIP.
3. Manifest ghi `requires_same_key=false` chỉ khi entry portable hợp lệ hiện diện. Bản ciphertext cũ giữ `requires_same_key=true`, vẫn đọc được.
4. Staging xác thực cấu trúc và ánh xạ secret đầy đủ, không trùng/thiếu/thừa; mã hóa lại bằng khóa máy đích trước khi ghi SQLite tạm. Dữ liệu plaintext không được đưa vào DB tạm, preflight DTO, log hay journal. Bản recovery nội bộ tiếp tục chỉ ciphertext.
5. Xuất di động HTTP dùng POST cùng origin và `Permission.KEY_REVEAL`; GET cũ chỉ xuất ciphertext. CLI xuất di động cũng yêu cầu KEY_REVEAL. Giữ no-store, giới hạn ZIP, kiểm tra schema/FK, digest/revision/owner/TTL và xác nhận khôi phục hiện hữu.
6. UI cảnh báo ZIP không mật khẩu chứa API key/token đầy đủ, cần giữ kín. Hiển thị chính xác khi bản cũ cần khóa nguồn; không đưa nội dung secret vào thông báo lỗi.

## Ngoài phạm vi

Không sửa DB/catalog live, không giải mã secret live trong phiên điều tra, không restart backend có stream đang chạy, không commit khi chưa được yêu cầu. Không thay routing/cache/failover hoặc bổ sung dependency. Thực hiện trong cây hiện tại nhưng bảo toàn thay đổi có sẵn; đọc lại trước sửa vì version đang được cập nhật ở phiên khác.

## Nghiệm thu

- Không có ui_users.json vẫn xuất được, nguồn không thay đổi; file hỏng vẫn bị chặn.
- Test với API key/OAuth/client token giả: xuất bằng khóa A, staging/khôi phục bằng khóa B và đọc lại đúng giá trị; khóa A không mở được ciphertext đích.
- Bản ciphertext cũ vẫn dùng được; sai khóa, entry portable thiếu/trùng/thừa/sai kiểu hoặc cờ manifest mâu thuẫn phải bị chặn.
- GET không xuất plaintext; POST thiếu CSRF, principal không đủ quyền bị chặn; CLI/UI/log/preflight không lộ secret.
- Chạy hồi quy backup, guard kiến trúc/thiết kế/version, Vitest và production build. Tăng patch từ version thực tế ngay khi tích hợp, đồng bộ docs/artifact. Báo rõ chưa rollout live nếu chưa restart.
