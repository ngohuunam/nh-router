# Đăng ký kế hoạch Markdown cho DSH Autopilot

Hướng dẫn dùng với DSH Desktop `0.3.0-rc.2`, `@local/dsh-autopilot` `0.2.1` và Node.js 24. Skill `autopilot-register` nằm trong thư mục kỹ năng người dùng của máy đã cài. Việc đăng ký lưu cấu hình vào profile đang dùng. Chỉ lệnh `start` mới tạo lần chạy và có thể phát sinh phí model.

**Dùng nhanh.** Gửi từng dòng trong chat, thay `docs/PLAN.md` bằng đường dẫn của bạn. Nếu đã đăng ký, bỏ qua dòng thứ hai. Chọn chế độ kiểm chứng và quyền trước khi lưu. Chỉ gửi lệnh khởi chạy ở mục 5 khi muốn bắt đầu.

```text
/autopilot-register preview "docs/PLAN.md"
/autopilot-register "docs/PLAN.md"
/autopilot-register check "docs/PLAN.md"
```

## 1. Chọn workspace và xem trước

Mở đúng thư mục gốc dự án trong DSH. Từ phiên sẽ điều khiển, gửi lệnh sau trong chat. Thay đường dẫn nếu đăng ký kế hoạch khác.

```text
/autopilot-register preview "docs/backend/ROUTING-FIX-PLAN-0.8.15.md"
```

Đối chiếu thư mục thật, `workspaceId`, `planPath`, mã đầu, mã cuối và số bước. `projectId` bằng `null` nghĩa là chưa thấy đăng ký riêng trong cấu hình profile mà skill đọc được. Xem lần chạy đang hoạt động trong **Autopilot → Chi tiết** trước khi thay đổi cấu hình. Host sẽ nạp lại plugin. Để các phiên khác trong workspace kết thúc lượt trước khi lưu. Gói đăng ký dừng nếu phát hiện phiên khác đang làm việc trong workspace.

## 2. Chuẩn hóa bảng và tách nhật ký

Dùng đúng một bảng bốn cột. Mã là văn bản thuần duy nhất, tối đa 64 ký tự, bắt đầu bằng chữ hoặc số, có thể thêm dấu `-`, `.` và `_`. Đặt liên kết ở cột phạm vi. Mỗi hàng có một mục tiêu và điều kiện có thể kiểm tra. Hàng sau phụ thuộc hàng ngay trước. Viết `\|` khi cần dấu gạch đứng trong ô.

```markdown
| Xong | Mã | Phạm vi phiên | Điều kiện hoàn thành |
|---|---|---|---|
| [ ] | P01 | Bổ sung ca kiểm thử và sửa lỗi | Ghi kết quả trước và sau sửa vào sổ tiến độ. |
| [ ] | VERIFY | Kiểm tra tích hợp | Chạy bộ hồi quy và ghi số ca đạt, lỗi và phần chưa kiểm. |
```

Host giữ mã băm của toàn bộ kế hoạch. Đặt bảng tiến độ và bằng chứng ở tệp khác. Xem [bảng 11 bước](ROUTING-FIX-PLAN-0.8.15.md#thứ-tự-đề-xuất) và [sổ tiến độ](ROUTING-FIX-STATUS-0.8.15.md). Các ô `[x]` chỉ là gợi ý. Trước khi chạy lại, đối chiếu lịch sử với kết quả đã xác minh để tránh thực hiện lại các bước cũ.

## 3. Chọn chế độ kiểm chứng và phạm vi từng bước

- `verified` yêu cầu Host có verifier với sandbox `enforcement: full`. Cung cấp `registry` gồm lệnh cố định, hash của executable và tệp tin cậy, parser, thời hạn và `checks` tương ứng với từng `criteria`. Kiểm tra trên Host trước khi chạy.
- `handoff` dùng cho kế hoạch routing này. Mỗi phiên tự kiểm thử, ghi bằng chứng và gửi `autopilot_report` sau khi dừng ghi. Host kiểm tra báo cáo và phạm vi thay đổi. `handed_off` xác nhận bàn giao. Xem kết quả kiểm thử thực tế trong sổ tiến độ.

Mỗi mã cần một mục `mappings` cùng tên. `read` liệt kê tài liệu và mã cần tham khảo. `write` liệt kê tệp được sửa, thư mục có dấu `/` ở cuối. `write: []` dành cho bước chỉ đọc. Không đưa tệp kế hoạch hoặc thư mục cha của nó vào `write`. Tính cả tệp sinh ra khi build và cache của công cụ. Host đối chiếu cả tệp chưa theo dõi và tệp Git bỏ qua.

| Bước | Phạm vi nghiệp vụ chính | Kiểm chứng trọng tâm |
|---|---|---|
| BUG-02 | `replay_route`, `continuity_route`, `issuer_fence` | Chọn đúng issuer khi key đầu mở lại |
| BUG-01 | `upstream_http_executor`, `upstream_attempt_io` | Hạn mức giữa hai lần gửi |
| BUG-03 | `continuity_route`, `replay_route` | Tuyến dự phòng khả dụng |
| BUG-04 | `continuity_route`, `error_script_engine` | Loại các leg cùng provider hết quota |
| BUG-05 | `error_script_engine`, `error_script_classifier` | Phân biệt 403 quota với từ chối |
| BUG-06 | `error_script_classifier`, `turn_limit_policy`, `upstream_stream_outcome` | Hạn mức SSE và HTTP |
| BUG-07 | `upstream_http_executor`, `error_script_engine` | Thời điểm bắt đầu cooldown |
| BUG-08 | `upstream_stream_outcome`, `error_script_custom_rules` | Biên độ dài khớp luật và log |
| BUG-09 | `routing_candidate_picker`, `chain_expander` | Ưu tiên alias và model |
| BUG-10 | `upstream_http_executor`, `continuity_route` | Timeout của lần gửi thực cuối |
| VERIFY | Chỉ ghi sổ tiến độ | Đối chiếu 10 ca với bộ hồi quy và bản build |

Các bước sửa có thêm phạm vi cho test liên quan, tài liệu, đồng bộ phiên bản và bản build UI. Giữ nguyên guard và mã nguồn UI. Chạy ngoại tuyến, dùng SQLite tạm và mock. Báo riêng B10 nếu đồng bộ phiên bản làm cây UI có thay đổi.

## 4. Đăng ký một lần

Với kế hoạch mới, gửi lệnh đăng ký cùng chế độ và phạm vi đã chọn. Có thể viết chi tiết ngay sau lệnh.

```text
/autopilot-register "docs/backend/ROUTING-FIX-PLAN-0.8.15.md" dùng handoff, đăng ký đúng 11 bước, cho phép chạy từ phiên này, chưa khởi chạy
```

Skill kiểm tra chính sách bằng `previewPlan` rồi chuẩn bị một gói cấu hình tạm trong workspace. Sau khi kiểm tra mã và quyền, DSH cài gói qua `plugin_manager`. Gói kiểm tra phiên, workspace, mã băm cấu hình cũ và kế hoạch, sau đó gọi `configEditor.edit` để thêm đúng một dự án vào `dsh-autopilot.config.projects`. Đọc biên nhận `saved`, đối chiếu hash dự án và các mục cũ, gỡ gói tạm và dọn thư mục vừa tạo. Việc gỡ gói tạm giữ lại đăng ký. Nếu đã có cùng đường dẫn, dùng `check` để xem cấu hình hiện hành.

Thiết lập routing dùng `projectId` là `nh-routing-fix-0815`, preset `cordis`, giới hạn 3 lần sửa mỗi bước, 36 phiên cho cả lần chạy, 90 phút mỗi bước và 720 phút tổng. Tắt lịch dự phòng và tự tiếp tục sau restart. `controllerSessionId` gắn với phiên đăng ký. Mở lại phiên đó để điều khiển đúng lần chạy. Không sao chép ID giữa các dự án.

## 5. Kiểm tra đăng ký và khởi chạy

Kiểm tra cả tệp Git bỏ qua trước khi bắt đầu. Autopilot 0.2.1 so sánh toàn bộ workspace khi giao việc. Máy chủ đang ghi SQLite, trình biên dịch chạy nền hoặc tiến trình ghi log trong repo có thể làm thay đổi kết quả giữa hai lần quét. Lệnh sau chỉ xem kích thước và thời điểm ghi ở `nh-router`. So sánh kết quả ở hai thời điểm. Không mở nội dung cơ sở dữ liệu.

```powershell
Get-Item -LiteralPath 'data\nh_router.db', 'data\nh_router.db-wal', 'data\nh_router.db-shm' -ErrorAction SilentlyContinue |
  Select-Object Name, Length, LastWriteTimeUtc
```

Nếu dữ liệu vẫn thay đổi, ưu tiên workspace tách biệt với dịch vụ thật. Khi người dùng chọn phương án này, tạo worktree từ đúng commit và mang theo các tài liệu cần thiết chưa commit, gồm kế hoạch, sổ tiến độ, báo cáo audit và phụ lục tái hiện. Kiểm tra môi trường test và build. Không mang theo DB, log hay bí mật. Mở workspace mới trong DSH và đăng ký ở phiên điều khiển thuộc workspace đó. Chỉ thêm `data/` vào `.gitignore` hoặc `write` sẽ không ổn định được hai lần quét trước khi gửi việc.

```text
/autopilot-register check "docs/backend/ROUTING-FIX-PLAN-0.8.15.md"
```

Kiểm tra `importedAs` là `table`, thứ tự `BUG-02 → BUG-01 → BUG-03 … BUG-10 → VERIFY`, 11 ánh xạ, `reviews` và `missingDependencies` rỗng. Xác nhận `controllerMatches` và `permitted` đều đúng. Đây là kiểm tra tĩnh. Với `handoff`, chọn **Xem trước bàn giao không chạy test trên Host** nếu dùng bảng điều khiển. `autopilot_control preview` mặc định kiểm tra chế độ `verified` và có thể báo `VERIFIER_UNAVAILABLE` ngay cả khi đã đăng ký `handoff`. Khi sẵn sàng, gửi riêng lệnh sau để dùng chế độ đã lưu cho đúng tệp.

```text
/autopilot start "docs/backend/ROUTING-FIX-PLAN-0.8.15.md"
```

Ghi lại `runId`, `status`, `steps` và `completionMode` từ biên nhận Host. Xem tiến độ tại **Autopilot → Chi tiết**. `ready` là Host đã tiếp nhận. Chờ kết quả từng bước trước khi kết luận đã sửa xong. Trong lúc chạy, tránh thay đổi workspace từ phiên khác.

## 6. Xử lý vướng mắc

| Dấu hiệu | Cách xử lý |
|---|---|
| `PLAN_NOT_REGISTERED` | Kiểm tra profile, workspace và đường dẫn tương đối. Đăng ký riêng đường dẫn cần dùng. |
| `waiting`, `failed`, `EXPIRED` | `waiting` là gói đang chờ sự kiện từ phiên điều khiển. Nếu `failed`, xem `reason`. Sau 15 phút, gói chưa áp dụng sẽ hết hạn. Kiểm tra lại đăng ký trước khi dọn gói và chuẩn bị lượt mới. |
| `WORKSPACE_BUSY` | Để phiên khác trong workspace kết thúc lượt rồi kiểm tra lại trạng thái đăng ký. |
| `BINDING_CONFLICT`, `ALREADY_REGISTERED` | Kiểm tra dự án trùng đường dẫn, mã hoặc phiên điều khiển. Không ghi đè dự án cũ. |
| `REVIEW_COMPLETED_PHASES` | Công cụ tạo đăng ký mới dừng nếu bảng có `[x]`. Đối chiếu bằng chứng, giữ lịch sử và xác định riêng các bước còn lại. |
| `sections`, thừa bước | Đối chiếu tiêu đề bốn cột, mã thuần và ô nghiệm thu. Sửa trước khi chạy. |
| `SOURCE_WRITABLE` | Thu hẹp quyền ghi, chuyển tiến độ sang sổ riêng. |
| `CONTROLLER_REQUIRED` | Mở đúng phiên đã đăng ký. |
| `REVIEW_REQUIRED`, `PERMISSION_REQUIRED`, `VERIFIER_UNAVAILABLE` | Kiểm tra ánh xạ, quyền và khả năng kiểm thử đã chọn. Không tự đổi chế độ. |
| `LOCK_CONFLICT`, mất biên nhận, phiên bị gián đoạn | Xem `runId` và **Chi tiết → Đối soát** trước khi cân nhắc tiếp tục. Tránh gửi lại `start` khi chưa rõ kết quả. |
| `SCOPE_CHANGED` | Xem `phaseId`, `attempts`, `turn`, `canResume` và nguồn ghi nền. Mã này cũng có thể xuất hiện khi Host không đọc xong ảnh chụp. Việc tạo phiên chưa xác nhận đã giao việc. |
| `PLAN_CHANGED`, `CONFIG_CHANGED` | Đối chiếu kế hoạch và cấu hình với bản đã duyệt. Giữ lại bằng chứng, không tự xóa khóa hoặc hoàn tác thay đổi người dùng. |

Với `SCOPE_CHANGED` và `canResume: false`, bản 0.2.1 không hỗ trợ tiếp tục trực tiếp. `retry` chỉ dùng cho `retry_wait`. Đối soát lần chạy cũ trước khi quyết định dừng. **Dừng** kết thúc vĩnh viễn lần chạy đó. Chỉ khi người dùng yêu cầu dừng, xác nhận trạng thái `stopped` trước khi chạy lại ở cùng workspace.

Để bỏ đăng ký, xác nhận không còn lần chạy dở, dùng `configEditor` loại đúng mục theo `workspaceId`, `projectId` và `planPath`, rồi đối chiếu lại các dự án còn lại. Không ghi đè toàn bộ profile. Việc bỏ đăng ký không hoàn tác mã đã sửa.
