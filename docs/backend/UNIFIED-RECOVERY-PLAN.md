# Hợp nhất phục hồi stream vào Bảo vệ phiên

**nh-router 0.8.11 (`3ffdad4` + thay đổi chưa commit) · 14/12/2026 · P01–P11 đã xong, P12 chờ B10.**

## Bàn giao cho phiên tiếp theo

- **11/12** trên `0.8.11`, HEAD `3ffdad4` và thay đổi chưa commit. P12 đã lập [hồ sơ nghiệm thu, canary và hoàn tác](UNIFIED-RECOVERY-RELEASE.md).
- Đạt 2.401 ca Python gồm B1–B9, thiết kế, phiên bản và E2E. Nhóm phục hồi 374/374 nằm trong suite này. Chạy thêm trong RAM đạt 48/48 ca hồ sơ mới và 96/96 ca ASGI.
- Đạt 251/251 ca Vitest, build Web thành công, bundle nhúng `0.8.11`. Chưa build native, chuyển cấu hình thật hoặc kiểm chứng live.
- **P12 còn mở** vì `test_b10_ui_untouched` thất bại hai lần trên cùng 16 tệp UI đã sửa trước phiên. Mã băm diff UI không đổi.
- Tiếp tục P12 trên cây sạch chứa đúng bản đã tích hợp bằng `C:\Python314\python.exe -m pytest -q tests/atoms/test_arch_guard.py::test_b10_ui_untouched --tb=short`. Cập nhật hồ sơ và đánh dấu hoàn tất khi đạt. Không tự rollout.

## Quy ước giao nhận

- Mỗi phiên làm một giai đoạn. Đọc mục này, nguyên tắc bên dưới và đúng hàng đang làm. Mở thêm hợp đồng và mã liên quan khi cần. Không cần nạp lịch sử chat.
- Cuối phiên cập nhật mục này tại chỗ, đánh dấu hàng đã đạt `[x]`. Giữ bản bàn giao dưới 8 dòng, gồm phiên bản/commit, thay đổi, test và kết quả, điểm chưa đạt, bước kế tiếp. Không chép log dài.
- Nếu còn test lỗi, ghi tên test và cách chạy lại, giữ nguyên giai đoạn. Có thể tách thành Pxx.a/Pxx.b nếu cần thêm phạm vi. Phiên mới tiếp tục từ điểm dừng.

## Một tính năng người dùng nhìn thấy

**Clients → Bảo vệ phiên** là nơi cấu hình duy nhất. Giữ `Kế thừa / Tắt / Bật`. Khi bật, chọn cách trả kết quả stream trong cùng hồ sơ. Mặc định hồ sơ mới là `Trực tiếp`. Tùy chọn `Giữ đến khi hoàn tất` có thể giới hạn theo danh sách provider. Bỏ công tắc riêng ở Providers sau khi chuyển đổi an toàn. Heartbeat mặc định tắt, chỉ bật theo client.

| Cách trả kết quả | Khi upstream đang chạy | Khi lỗi |
|---|---|---|
| Trực tiếp | Phát dần sau lá chắn SSE | Trước khi phát được thử lại theo chính sách. Sau khi phát frame upstream, kết thúc bằng một lỗi đúng giao thức. |
| Giữ đến khi hoàn tất | Giữ cả text, reasoning và tool call. Chỉ công bố lần thành công | Hủy dữ liệu tạm của lần lỗi. Có thể thử lại trong ngân sách chung. |

## Nguyên tắc dùng xuyên suốt

1. Chốt hồ sơ và chế độ một lần theo client và provider đầu tiên đủ điều kiện. Giữ chế độ suốt request, kể cả khi chuyển tuyến. JSON giữ đường xử lý hiện có.
2. `RequestBudget` tính từ ingress bằng đồng hồ monotonic. `RouteGuard` giữ thời gian cho dự phòng hợp lệ. Một vòng thực thi dùng classifier và Error Script để quyết định hành động. Buffer chỉ giữ dữ liệu, tính byte và quản lý trạng thái tạm.
3. Với hồ sơ mới, bỏ trần ngầm 120 giây và 2 lần gọi của công tắc cũ. Mọi giới hạn quản trị tường minh vẫn có hiệu lực. Tính dự phòng từ hạn hiệu lực ngắn nhất. Giữ trần byte mặc định 8 MiB cộng dồn upstream và output, kể cả lần lỗi. Hết byte thì báo lỗi, không tự chuyển sang phát trực tiếp.
4. Mỗi lần gửi thật tiêu một lượt tổng. Retry cùng `(leg_id, cred_id)` có bộ đếm riêng. Khi còn tuyến dự phòng đủ điều kiện và ngân sách cho phép, bảo toàn lượt cho tuyến đó. Nếu chỉ còn một lượt sau lỗi, ưu tiên retry cùng cặp cho lỗi tạm thời theo quy tắc cache của repo và báo rõ thiếu lượt dự phòng. Không tự tăng trần.
5. Không thay payload, prefix, `prompt_cache_key` hay issuer để cứu request. Tôn trọng gate, `turn_limit`, `time_lock`, `encrypted_content` và giới hạn key. Giữ RC11 tắt trong chế độ giữ kết quả. Heartbeat chỉ mở HTTP, không gia hạn hạn nội dung hay tổng thời gian.
6. Với buffered, thời điểm có nội dung phía client là lúc kết quả hoàn chỉnh sẵn sàng phát. Dữ liệu upstream còn trong bộ đệm không gia hạn đồng hồ chờ của client. Một lần ghi kết quả cuối, một lần tính usage thành công. Upstream vẫn có thể tính phí các lần đã gửi.

## Lộ trình theo thứ tự

Mỗi hàng là một phiên độc lập về ngữ cảnh. Thực hiện theo thứ tự để phiên sau dùng kết quả đã kiểm chứng của phiên trước. Tên atom trong bảng được tra dưới `app/atoms/`.

| Xong | Mã | Phạm vi phiên | Điều kiện hoàn thành |
|---|---|---|---|
| [x] | P01 | Đóng băng hành vi 0.8.1 bằng `OfflineExchange` và `test_continuity_incident`. Dùng đúng cờ provider, không truyền policy thay thế. | Tái hiện cả tap/replay cho lỗi relay hai lần, 401, loop và đứt stream. So sánh live, cờ mặc định và policy 300 giây/2 retry. Chỉ dùng mock và SQLite tạm. |
| [x] | P02 | Chốt hợp đồng schema hồ sơ trong `continuity_policy` và selector thuần trong `stream_recovery_policy`. | Bảng test bao phủ precedence `client > env_client > env_default > system`, bật/tắt/kế thừa, selector exact client/provider/leg với AND, scoped trước global, JSON/cấu hình sai và cap quản trị provider/leg. Profile source được trả riêng; cap hiệu lực là `min(provider cap, leg cap)` và nguồn giới hạn còn thể hiện ở map cấu hình tương ứng. Không đổi mặc định runtime. |
| [x] | P03 | Mô phỏng chuyển đổi cấu hình cũ trong bộ nhớ. Kiểm tra `client_continuity` và `resolve_stream_recovery`. | Báo cáo trước/sau cho từng client và provider. Cờ XING cũ vẫn có hiệu lực khi chưa chuyển đổi. Không bật buffering cho provider khác. Không tự bật bảo vệ phiên cho client đang tắt. |
| [x] | P04 | Gộp hạn thời gian vào `session_continuity` và `continuity_route`. Dùng đồng hồ giả cho cả đường buffer. | Với idle 300, biên 15, dự phòng 75, mốc chính là 210 và hạn đầu là 285 giây. Trần quản trị 120 nếu có đưa mốc chính về 45. Thiếu dự phòng hợp lệ thì không giữ 75 giây. Thử cả trường hợp trần quá ngắn. |
| [x] | P05 | Gộp bộ đếm tại `upstream_http_executor` và `upstream_http_probe`. Tách retry cùng cặp khỏi chuyển tuyến. | Với tổng ≥3 và đủ thời gian, hai lỗi relay trên XING rồi dự phòng thành công. Kiểm tra trần 1, 2, 3, lần bị gate chặn, RC11 live và từng lần gửi thật. Không phát sinh vòng retry thứ hai. |
| [x] | P06 | Hợp nhất quyết định lỗi tại `upstream_stream_outcome` và `error_script_engine`. Bỏ quyền ghi đè script của buffer trong hồ sơ mới. | `USER_INACTIVE` có bằng chứng upstream đi theo script và các gate. Kiểm riêng 401 mơ hồ, 429, quota, payload sai, policy, loop và 5xx. Không mở retry đại trà cho 4xx hoặc phạt nhầm key. |
| [x] | P07 | Nối hồ sơ mới vào `stream_and_response_bridge`. Thu gọn `stream_recovery_budget` và `stream_buffered_recovery` về giữ byte và sidecar. | Tái chạy P01 cho cả hồ sơ cũ và mới. Stream 145 giây hoàn thành nếu còn hạn. Không phát text/tool/sidecar của lần lỗi. Đúng 8 MiB và vượt 1 byte có kết quả riêng. Kiểm SSE không hỗ trợ và Codex OAuth. |
| [x] | P08 | Kiểm tra `http_proxy_heartbeat`, `http_proxy_wait` và telemetry khi phát, hủy hoặc hết hạn. | Một HTTP start. Heartbeat không tạo nội dung giả. Sau heartbeat lỗi đi qua SSE. Ngắt kết nối dừng mọi retry, trả slot, ghi một kết quả. Log phân biệt hết giờ, byte, lượt và script dừng, không ghi nội dung. |
| [x] | P09 | Triển khai lưu và xem trước qua `repo_client_continuity`, `client_continuity` và `nhctl client continuity`. | Preview không ghi. Ghi có revision, kiểm xung đột, đồng bộ snapshot. Chạy chuyển đổi hai lần trên DB tạm cho cùng kết quả. Khôi phục được trạng thái cũ. |
| [x] | P10 | Đồng bộ REST Client, xử lý API/CLI Provider cũ và cập nhật tài liệu vận hành. | CLI và REST trả cùng chế độ, nguồn và trần hiệu lực. Client cũ không làm mất trường mới khi lưu. Báo rõ xung đột thay vì âm thầm bỏ giới hạn quản trị. |
| [x] | P11 | Gom giao diện về Clients → Bảo vệ phiên. Thay switch Provider bằng chỉ dẫn đến cấu hình tương ứng. | Xem trước chế độ, hạn chờ, dự phòng, lượt tối đa, cảnh báo thiếu lượt và chi phí. Kiểm lưu, tải lại, kế thừa, tắt riêng, rollback và thông báo cấu hình cũ bằng Vitest và build. |
| [ ] | P12 | Nghiệm thu toàn tuyến và lập hồ sơ phát hành. | Chạy ma trận dưới đây, suite backend, UI, guard và kiểm tra version. Báo rõ kết quả offline, phần chưa xác minh live, kế hoạch canary và cách hoàn tác. Không tự áp dụng lên hệ thống đang phục vụ. |

## Chuyển đổi và hoàn tác

- Dữ liệu cũ có thể bật buffer riêng cho provider trong khi client tắt hoặc kế thừa. Trước chuyển đổi, lớp đọc tương thích ánh xạ cấu hình này thành hành vi cũ, giữ nguyên trần cũ. Không đổi ý nghĩa dữ liệu đã lưu khi nâng cấp.
- Khi xem trước, hiển thị riêng thay đổi về thời gian, lượt, phạm vi provider và lỗi credential. Hồ sơ mới đã lưu được ưu tiên hơn cờ provider cũ. Chế độ tắt tường minh của hồ sơ mới tắt cả hai. Giới hạn bắt buộc của quản trị vẫn được áp dụng và hiển thị.
- Nếu quy tắc cũ theo leg, client hoặc toàn cục chưa ánh xạ được, giữ lớp tương thích và báo rõ nguồn. Không xóa trường cũ trước khi đối chiếu đầy đủ. Khi rollback, khôi phục bản cấu hình trước chuyển đổi và kiểm tra snapshot trên request mới.
- Sau nghiệm thu, thử trên một client có tuyến dự phòng hợp lệ nếu được phép rollout. Theo dõi 499/502/504, thời gian tới nội dung đầu, số lần gọi, cache và lỗi sau commit. Hoàn tác ngay nếu phát lặp tool, sai issuer, vượt trần hoặc bỏ qua gate.

## Kiểm chứng và điểm đọc theo nhu cầu

Chạy lại P03 từ thư mục gốc. Lệnh đầu chạy nhóm hồi quy, lệnh sau in báo cáo JSON trước/sau trên dữ liệu giả lập trong RAM.

```powershell
C:\Python314\python.exe -m pytest -q tests/integration/test_unified_recovery_migration.py tests/integration/test_continuity_incident.py tests/integration/test_stream_recovery_contract.py tests/atoms/test_L2_client_continuity.py tests/atoms/test_L2_continuity_policy.py tests/atoms/test_L2_stream_recovery_policy.py tests/atoms/test_L3_stream_recovery_budget.py tests/atoms/test_arch_guard.py --tb=short
C:\Python314\python.exe -m pytest -q -s tests/integration/test_unified_recovery_migration.py -k test_migration_report
```

- Mỗi phiên code tuân thủ quy trình atom, test hồi quy RED → GREEN, guard, nâng version, đồng bộ tài liệu và build theo [quy tắc repo](../../AGENTS.md). Dùng test đúng phạm vi phiên. Giữ riêng kết quả B10 nếu có thay đổi UI bắt buộc.
- Ma trận cuối gồm 4 giao thức × JSON/live/buffered trên đường hỗ trợ, tap/replay khi áp dụng, có/không heartbeat, có/không dự phòng, lỗi trước/sau commit và hủy kết nối. Dùng thêm bài test riêng cho các đường không hỗ trợ.
- [Hợp đồng phiên](SESSION-CONTINUITY.md) và [hợp đồng stream](STREAM-RECOVERY.md) mô tả baseline. [Fixture sự cố](../../tests/integration/test_continuity_incident.py) dùng policy mở rộng ở dòng 39. [Fixture công tắc](../../tests/integration/test_stream_recovery_contract.py) có đường kích hoạt qua `provider_extra`.
- [Hồ sơ 401](../investigations/cases/INV-20261213-003-xing8-buffered-user-inactive.md) và [mô phỏng chuyển tuyến](CONTINUITY-INCIDENT.md) dùng để đối chiếu khi làm P01, P05 và P06.
