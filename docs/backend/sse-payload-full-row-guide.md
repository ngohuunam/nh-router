# Hướng dẫn: SSE `request_logged` mang đủ dữ liệu một dòng log

Dành cho agent chạy trên máy chạy NH Router. Mục tiêu: client
(nh-logs) nhận sự kiện SSE là chèn được dòng mới vào bảng ngay,
không phải gọi lại `GET /api/logs/requests` sau mỗi request —
hiện tại mỗi sự kiện kích hoạt một lần tải lại toàn trang, traffic
cao thành bão truy vấn làm treo daemon.

## Hiện trạng (đã kiểm chứng trong code)

`_sse_logged_payload` trong
`app/atoms/L1_persistence/sqlite_log_writer/atom.py` chỉ gửi:

```json
{"id":…, "request_id":…, "session_id":…, "turn_id":…,
 "client_id":…, "outcome_category":…, "status_code":…,
 "cost_vnd":…}
```

Thiếu mọi trường bảng log cần để vẽ một dòng: thời gian, loại
request, tên client hiển thị, model, giao thức, đường đi/nguồn
lỗi, tokens/cache, độ trễ, tags.

## Việc cần làm

1. Mở rộng `data` của sự kiện `request_logged` thành **đúng hình
   dạng một item của `GET /api/logs/requests`** (cùng tên trường,
   cùng kiểu), lấy từ chính `log_data`/attempts đã ghi DB trong
   cùng transaction — không truy vấn lại DB để dựng payload.
   Tối thiểu gồm: `id`, `request_id`, `session_id`, `turn_id`,
   `timestamp`, `client_id`, `client_label`, `request_type`,
   `model_id`, `protocol` (trường giao thức item đang dùng),
   `path_summary`, `leg_id`, `outcome_category`, `status_code`,
   `final_error_class`, `final_error_message`, `input_tokens`,
   `output_tokens`, `cached_tokens`, `latency_ms` (hoặc trường
   độ trễ item đang dùng), `cost_vnd`, `limit_usage`, `tags`
   (rỗng lúc mới ghi), `trace_id`, `warning_codes` nếu item có.
   Trường nào item list có mà payload thiếu, client phải tải lại
   — nên lấy item list làm chuẩn, đối chiếu từng trường.
2. Giữ nguyên envelope `{"event":"request_logged","data":{…}}`
   và wire format SSE hiện tại; chỉ thêm trường vào `data`
   (tương thích ngược: client cũ bỏ qua trường lạ).
3. **Zero-Content giữ nguyên**: không đưa nội dung prompt/response,
   không header xác thực, không token/key vào payload. Chỉ trường
   metadata mà endpoint list đã trả.
4. Không đổi thời điểm phát sự kiện (sau commit như hiện tại),
   không phát thêm sự kiện mới.

## Kiểm chứng bắt buộc

- Test: ghi một request bundle qua writer, bắt payload
  `on_request_logged`, khẳng định đủ trường của item list và giá
  trị khớp dòng vừa ghi (đặc biệt tokens, latency, path_summary,
  client_label).
- Test tương thích: payload cũ (8 trường) vẫn parse được phía
  client — phía daemon chỉ cần khẳng định không xoá/đổi tên
  trường cũ.
- Chạy test suite liên quan sqlite_log_writer + logs query.
- Cập nhật tài liệu API/SSE của NH Router nếu có mục mô tả payload.

## Không làm

- Không đổi endpoint list/facets, không thêm endpoint mới.
- Không gửi payload qua đường khác SSE hiện tại.
- Không commit/push nếu chưa có lệnh của chủ máy.
