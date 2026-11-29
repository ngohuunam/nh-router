# Turn squeeze / Bóp lượt agent

Plugin Host cho DeepSeek Harness 0.2.2-rc.5. Mục tiêu là giảm số chu kỳ gọi model trong mỗi session, vẫn hoàn thành và kiểm chứng công việc.

## Cách hoạt động

Chèn một policy cố định yêu cầu agent gom đọc/tìm kiếm độc lập, tái sử dụng kết quả đã biết, gom các chỉnh sửa không xung đột và kiểm tra liên quan. Có hiệu lực ở phạm vi profile; không ghi đè preset hoặc thay đổi model.

Công cụ turn_batch nhận calls gồm name và arguments, chỉ chấp nhận read, glob, grep và web_fetch; tối đa 16 mục. DSH quyết định mục nào an toàn chạy song song, tối đa 4. Công cụ truyền agent scope, step admission, token cha, hủy, approval, kết quả đã lọc và context bổ sung qua pipeline chuẩn. Không gọi trực tiếp thân tool. Không cho ghi/xóa/chạy shell hoặc lồng batch trong batch.

Ví dụ: calls = [{name: 'read', arguments: {file_path: 'package.json'}}, {name: 'glob', arguments: {pattern: 'tests/**/*.test.*'}}]. Các thao tác phải độc lập. Agent dùng batch/program tool sẵn có nếu phù hợp hơn.

## Ưu tiên từ bản 1.0.2

Thứ tự: hoàn thành đúng, đủ quyền và có kiểm chứng → ít vòng gọi model nhất có thể → ưu tiên tái sử dụng prompt cache khi số vòng tương đương. Không lấy số token, độ dài context hoặc tiền token làm mục tiêu tiết kiệm. Agent được dùng nhiều nội dung liên quan và suy luận hơn nếu giúp tránh vòng gọi tiếp theo; không cắt vụn bằng chứng chỉ để ngắn.

Giữ chỉ dẫn và prefix ổn định; không thêm lượt chỉ để nâng tỷ lệ cache. Đây là policy cho agent, không phải thay đổi bộ đếm chi phí hay cơ chế context của Harness. Giới hạn model, quyền truy cập và cơ chế compaction/spill bắt buộc vẫn giữ nguyên. Không đọc dữ liệu không liên quan chỉ để dùng thêm token. Cập nhật policy làm thay đổi prefix một lần; không bảo đảm cache hit từ nhà cung cấp.

## Trần lượt mềm có cấp độ cảnh báo (từ bản 1.3.0)

Trần chỉ để **ép model và báo người dùng**, không khóa gì. Plugin chèn message `notice` vào bước kế tiếp ở `agent/pre-step`: model đọc được lời nhắc theo từng cấp, người dùng thấy dòng notice trong transcript. Không turn nào bị từ chối, không tool nào bị chặn, không request nào bị hủy — router phía sau vẫn route tiếp sang model khác.

Cảnh báo tăng dần theo mốc tỉ lệ, nên agent luôn có không gian phản ứng trước khi tới trần (trần `150` → cảnh báo ở `75 / 105 / 128 / 143`, còn 7 lượt cuối để đóng việc):

| Mốc | Cấp | Nội dung nhắc |
|---|---|---|
| 50% | `headroom` | Mốc nửa đường, kế hoạch hiện tại vẫn vừa: tiếp tục gom đọc/kiểm tra, đừng mỗi mục một vòng |
| 70% | `converge` | Bắt đầu hội tụ: ưu tiên hoàn tất việc đang làm, bỏ kiểm tra phụ, không mở hướng mới |
| 85% | `plan` | Lên kế hoạch kết thúc: chốt phần còn kiểm được, phần bỏ lại, ngừng thêm phạm vi |
| 95% | `close` | Chặng cuối nhưng vẫn còn dư địa: hoàn tất kiểm chứng đang làm rồi trả lời đầy đủ; không đòi dừng đột ngột |
| > 100% | `over` | Đã vượt trần: chỉ là thông báo, không phải bức tường; kết thúc bằng kết quả đã kiểm chứng |

| Khóa | Mặc định | Ý nghĩa |
|---|---|---|
| `limit` | `150` | Ngưỡng lượt mỗi session agent (số nguyên ≥ 1) |
| `countUserTurns` | `false` | `false`: đếm vòng gọi model (roundtrip); `true`: đếm lượt người dùng (turn) |
| `warnRatios` | `[0.5, 0.7, 0.85, 0.95]` | Các mốc cảnh báo theo tỉ lệ của `limit` (tối đa 5 mốc, tăng dần, `0 < r ≤ 1`); `[]` = chỉ nhắc khi vượt trần |
| `remindEvery` | `1` | Sau khi vượt trần, nhắc lại mỗi N lượt (0–50; `0` = không nhắc lại) |

Ví dụ: `config: {limit: 150}` trong mục plugin ở profile. Đổi config sẽ đổi một lần prefix prompt. Mốc cảnh báo tự co theo `limit` (trần `7` → cảnh báo ở `4 / 5 / 6 / 7`) và gộp mốc trùng để không dội nhiều notice trong một bước.

Lần đầu vượt trần, plugin ghi thêm `logger.warn` để người vận hành thấy trong log Host.

## Giới hạn

Chỉ dẫn và notice không thể bảo đảm model luôn tuân thủ hoặc mọi tác vụ chỉ cần một lượt; trần là mềm nên agent vẫn có thể tiếp tục. Bộ đếm nằm trong bộ nhớ tiến trình: khởi động lại DSH thì đếm lại từ đầu; mỗi agent (kể cả subagent) có bộ đếm riêng. Plugin không tự kết thúc tiến trình, không cắt context, không nén lịch sử thay Harness, không sửa payload router, không gọi API model. Chưa đo tiết kiệm thực tế trên workload của người dùng; hiển thị dòng notice trên GUI chưa được kiểm tra trực quan.

## Cài và gỡ

Cài thư mục này bằng Plugins > Add plugin, hoặc plugin_manager install_bundle. Thay đổi áp dụng toàn profile. Khi cập nhật module đã cài cần làm theo kết quả application của DSH, có thể cần khởi động lại. Tắt mục Bóp lượt agent trong Plugins để gỡ policy, tool và trần lượt; không sửa dữ liệu session. Kiểm tra sự xuất hiện turn_batch trong session mới.

## Kiểm tra

Bản 1.0.1 sửa lỗi `ERR_MODULE_NOT_FOUND` khi cài bằng thư mục liên kết: SDK được phân giải từ entry của tiến trình Host, không hardcode đường dẫn cài đặt.

Chạy `npm test` tại thư mục plugin để chạy 13 unit test (ưu tiên lượt/cache, allowlist, chuẩn hóa và schema config, thang cảnh báo co theo trần, chuỗi 150 bước đầy đủ, giới hạn nhắc lại, nội dung notice tăng dần, gắn notice qua pre-step, giữ nguyên quyết định downstream, dọn state). File `test/integration.mjs` chạy bằng Electron của DSH với `ELECTRON_RUN_AS_NODE=1` và `DSH_INSTALL_DIR` do DSH cung cấp; 8 nhóm kiểm tra: phân giải SDK cho bundle liên kết, schema Config thật của Host, thang notice mềm với `createUserMessage` thật của Host, pipeline thực (song song có giới hạn, kết quả đã lọc, scope/context), guard từ chối, hủy trước khi chạy, tool độc quyền và hủy khi đang chạy. Icon SVG được tạo riêng cho plugin, giấy phép MIT.
