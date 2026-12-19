# INV-20261216-010 — KEYRUO-1 trả 403 `client_not_allowed`, request được CFLAI-1 cứu

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261216-010` |
| **Ngày xảy ra / điều tra** | Request bắt đầu `2026-12-16T15:58:19.133Z` (`22:58:19.133+07:00`), hoàn tất `15:58:50.402Z` (`22:58:50.402+07:00`); điều tra `2026-12-16` |
| **Request chính** | `req-f1026f5472a44ae79d55b55cb3dc023b` (`request_logs.id=75669`, attempts `115764–115771`, diagnostics `488459–488497`) |
| **Chuỗi liên quan** | Cùng session/leg: 6 request trước và 8 request sau đều có attempt KEYRUO-1 `403 client_not_allowed`; sau khi runtime lên `0.8.38`, hành động ghi nhận chuyển sang `retry` rồi `next_leg` theo script |
| **Session / Turn** | `session-308e8d38-1e67-4f24-b0ce-d93d716b9176` / `turn_4_5ddd9472` |
| **Client / Template / Leg / Provider** | `cli-dsh` / `tpl-dsh` / `KEYRUO-1` (`prov-keyruo-com`, model `gpt-6.1-sol`) → `CFLAI-1` (`prov-chatflowai`) |
| **Mã lỗi / Cảnh báo** | Attempt 7: HTTP `403`, `error_code=client_not_allowed`, `error_type=permission_error`; request cuối HTTP `200`, `recovered`, `drift_count=0` |
| **Phiên bản Router lúc xảy ra** | `0.8.37`, routing version `171`; startup kế tiếp `0.8.38` tại `2026-12-16T16:10:01.509Z` (`23:10:01.509+07:00`), routing version `173` |
| **Phán quyết** | `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` (`client_not_allowed` do upstream từ chối quyền/client); cách xử lý `next_leg` ở runtime `0.8.37` là lỗi router đã được sửa trong source `0.8.38` |

## 1. Tóm tắt kết luận (Đọc 30 giây)

`403 Forbidden` nghĩa là máy chủ upstream đã nhận được request nhưng từ chối cho phép thực hiện. Ở request này, bằng chứng cụ thể là upstream của `KEYRUO-1` trả `error_code=client_not_allowed` và `error_type=permission_error`. Đây là lỗi quyền/chính sách theo cách gọi của upstream; mã 403 một mình **không** chứng minh API key hết hạn, hết tiền, hết quota hay bị khóa. Message chi tiết đã được redaction, nên không thể xác định chính xác điều kiện từ chối (client identity/header, allowlist, tài khoản, model hay chính sách khác).

403 là kết quả của **attempt 7**, không phải kết quả cuối gửi về client. Sau sáu lần HTTP 503 trên XING-8, KEYRUO-1 bị upstream từ chối sau `1.892 s`; CFLAI-1 trả HTTP 200, và toàn request hoàn tất thành công sau `31.269 s`. Lần gửi thành công có `input_tokens=53471`, `cached_tokens=52983` (`99.09%`); attempt 403 không có usage nên cache của attempt đó là **N/A**, không phải 0%.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Các lệnh chỉ đọc, không gửi request inference mới:

```powershell
python .\.dsh\skills\nh-router-investigate\scripts\inv_query.py show --request-id req-f1026f5472a44ae79d55b55cb3dc023b
python -m app.cli --json logs show req-f1026f5472a44ae79d55b55cb3dc023b
python -m app.cli --json logs trace req-f1026f5472a44ae79d55b55cb3dc023b --compact
python -m app.cli --json logs diagnostics --request-id req-f1026f5472a44ae79d55b55cb3dc023b --min-severity WARNING --limit 200
python .\.dsh\skills\nh-router-investigate\scripts\inv_query.py chain --session session-308e8d38-1e67-4f24-b0ce-d93d716b9176 --limit 24
```

SQLite dùng để đối chiếu mở bằng URI read-only: `sqlite3.connect(Path(get_settings().db_path).resolve().as_uri() + '?mode=ro', uri=True)`. Truy vấn target join `request_logs.id=75669` với `request_attempts.request_log_id=75669`; field `error_code` được giữ trong `error_wire_shape_json` của attempt 115770. Snapshot `routing_versions.version=171` giữ `KEYRUO-1` ở preset `custom`, nhóm `4xx = retry(1, delay_ms=2000) → next_key → next_leg`.

Lệnh `python -m app.cli --json version` không hợp lệ trong runtime này (báo `Missing subcommand`); phiên bản được xác minh qua `NH_SYS_STARTUP` trong `system_events` và `/health`.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

| Attempt | Leg | Kết quả | Thời gian | Hành động đã log |
|---|---|---|---:|---|
| 1–6 | XING-8 | HTTP 503, lớp `5xx` | khoảng `1.90–2.25 s` mỗi lần | Hai lần retry cùng key, `next_key`, rồi hai lần retry; lần 6 chạm `max_attempts_per_leg` và `next_leg` |
| 7 | KEYRUO-1 | HTTP 403, `client_not_allowed` / `permission_error` | `1.892 s` | `next_leg` |
| 8 | CFLAI-1 | HTTP 200 | `16.289 s` attempt; khoảng `31.269 s` tổng request | Hoàn tất |

KEYRUO-1 dùng key fingerprint `d473976bfc1f94af` (chỉ ghi fingerprint, không giải mã hay lộ credential); provider request ID của lần 403 là `5ef286d907a0a6fcda88bee9a03e40f2`. Body lỗi có cấu trúc JSON, dài 122 byte; message bị redaction nhưng code và type còn nguyên. Diagnostic `sidecar_issuer_mismatch` cùng attempt chỉ nói bridge bỏ qua hydration sidecar do khác issuer; log không chứng minh warning này là nguyên nhân upstream trả 403.

Theo `IR-02`, đã đối chiếu các request có sẵn cùng session và leg: sáu request liền trước từ `22:54:58` đến `22:58:17+07` đều có `client_not_allowed`; tám request kế tiếp từ `23:12:34` đến `23:27:04+07` cũng lặp cùng mã. Phần lớn là VISION, cùng prefix hash `dacac459bf3b9ba687c21eb114ed2fee`; request liền trước đầu chuỗi là TEXT_TOOL. Đây là mẫu lặp theo leg/session, không phải bằng chứng cho thấy payload ảnh hoặc cache gây ra 403.

Sau restart `0.8.38`, các lần KEYRUO-1 kế tiếp ghi action `retry` ở attempt đầu rồi `next_leg` sau lần thử tiếp theo, phù hợp với nhóm `4xx` đã lưu. Với lần thành công của request chính, tỷ lệ cache được tính theo `cached_tokens / input_tokens`: `52983 / 53471 = 99.09%`. `drift_count=0`; không có lỗi SSE ở attempt 403.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

- `upstream_call` cùng status 403 xác nhận request đã được gửi tới upstream; đây không phải gate nội bộ. `error_wire_shape_json` của attempt 115770 giữ `http_status=403`, `error_code=client_not_allowed`, `error_type=permission_error`.
- Routing snapshot 171 cấu hình cho 4xx: retry cùng key một lần sau 2 giây, kế tiếp `next_key`, rồi `next_leg`. Tuy nhiên runtime lúc đó là `0.8.37`; classifier đặc biệt của `client_not_allowed` đặt `force_next_leg`, nên action thực tế đi thẳng `next_leg`, bỏ qua bảng script. Đây là lỗi hành động định tuyến riêng, **không** phải nguyên nhân upstream tạo ra status 403.
- Source `0.8.38` đã bỏ ép `next_leg` và để Error Script/custom rule quyết định. Startup log xác nhận runtime được khởi động ở `0.8.38` sau target; request KEYRUO kế tiếp thể hiện `retry` rồi mới `next_leg`. Xem tiền lệ và chi tiết sửa ở [INV-20261216-007](INV-20261216-007-xing8-client-not-allowed.md).
- Handler không tự đánh dấu credential chết hoặc tăng lỗi hệ thống cho `client_not_allowed`; không có bằng chứng để kết luận key hỏng. Request thành công cuối có cache cao, còn attempt 403 không báo usage; không quy giảm cache cho 403.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| “Request này bị 403.” | Chỉ attempt KEYRUO-1 bị 403; request cuối được CFLAI-1 cứu và trả 200. |
| “403 chắc là API key hết hạn/hết tiền.” | Body có `client_not_allowed` / `permission_error`; không có code quota hoặc bằng chứng key invalid. |
| “KEYRUO chuyển leg vì Error Script yêu cầu vậy.” | Snapshot yêu cầu retry trước; runtime `0.8.37` có ngoại lệ classifier ép `next_leg`, sau này đã sửa trong source `0.8.38`. |
| “Attempt ghi input/cache bằng 0 nên cache miss 100%.” | Attempt 403 không có usage; cache là N/A. Lượt hoàn tất CFLAI-1 ghi 99.09%. |
| “`sidecar_issuer_mismatch` đã gây 403.” | Đây là warning độc lập về dữ liệu hydration bị bỏ qua; chưa có bằng chứng liên hệ nhân quả với response của KEYRUO. |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Khuyến nghị làm ngay.** Nếu 403 còn xảy ra, cung cấp cho nhà cung cấp KEYRUO mã `client_not_allowed`, thời điểm, model, và provider request ID; hỏi họ kiểm tra quyền client, trạng thái tài khoản/allowlist, quyền model và các header nhận diện hiệu lực. Không gửi API key. Cấu hình cần rà soát nếu có thay đổi là Provider/Leg KEYRUO-1, đặc biệt UA/header và quyền model. Header không thay đổi tiền tố payload nhưng có thể đổi pool/cache phía vendor; xử lý HTTP này giống nhau ở `tap_mode=False/True` vì lỗi đến trước SSE. Chưa đủ bằng chứng để chỉ ra chính sách cụ thể đang chặn.

**Tùy chọn tối ưu.** Nếu muốn tránh chờ retry cho một lỗi chính sách lặp lại, cấu hình custom rule 4xx cụ thể cho `403` + `client_not_allowed` để chuyển leg ngay; giữ policy trong Error Script, không thêm classifier định tuyến ẩn. Điều này tránh retry cùng key nhưng sẽ bỏ một cơ hội transient; không đổi payload/prefix và giống nhau ở hai tap mode. Chỉ thay đổi sau khi xác nhận hành vi mong muốn của người vận hành.

**Giữ nguyên theo thiết kế.** Giữ phân biệt status của từng attempt với status cuối request; không tự phạt credential, không coi usage thiếu là cache 0, không quy lỗi cho translator/SSE. Không xoay key chỉ từ một mã 403. Các hành động này không làm đổi prompt prefix và không phụ thuộc tap mode.

Hành động trong điều tra: chỉ đọc CLI, diagnostics, startup events và SQLite read-only; đối chiếu request lân cận và routing snapshot. Không gửi inference mới, không đọc secret, không sửa cấu hình live hoặc source code. Chỉ bổ sung hồ sơ và chỉ mục.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Mở lại điều tra upstream nếu `client_not_allowed` biến mất nhưng 403 vẫn tiếp diễn, hoặc nhà cung cấp xác nhận quyền client đã hợp lệ mà response vẫn giữ nguyên.
- Mở bug router nếu runtime sau restart `0.8.38` vẫn bỏ qua nhóm `4xx`/custom rule và đi thẳng `next_leg` với response HTTP 403 trước SSE.
- Nếu client nhận status cuối 403, cần tra attempt cuối và xem có leg dự phòng nào bị gate/không còn ngân sách; request mẫu này kết thúc 200 nên không chứng minh trường hợp đó.

## 8. Chưa làm / Chưa verify

- Message đầy đủ và outbound headers lịch sử không được lưu; không thể chốt điều kiện cụ thể ở phía KEYRUO hoặc kết luận do UA, `originator`, IP, allowlist, account hay model entitlement.
- Chưa gửi câu hỏi cho nhà cung cấp, chưa gửi inference canary, chưa thay key/header/config.
- Chuỗi lân cận `since_prev_request_s` báo `-1`; không dùng trường này để suy luận khoảng cách thời gian/cache nguội. Không xác minh receipt bytes ở phía client, dù log cuối ghi 200 và wire không drift.
- `leg stats KEYRUO-1 --window 7d` trên runtime trả `requests=0` dù truy vấn request cho thấy các attempt; vì vậy không dùng số liệu summary đó để kết luận tỷ lệ thành công.

## 9. Kiểm chứng ngoại tuyến

`python.exe -m pytest -q tests/test_design_spec.py` → **15 passed in 2.42s**; `git diff --check` cũng hoàn tất thành công. Đây là guard đồng bộ tài liệu, không phải kiểm thử upstream hoặc kiểm chứng lại bản vá runtime.
