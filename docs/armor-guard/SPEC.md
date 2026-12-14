# Đặc tả thiết kế: NH Router Armor

**Trạng thái:** Đề xuất thiết kế; chưa triển khai và chưa chạy test.  
**Phạm vi:** Phát hiện yêu cầu làm suy yếu/chống lại chỉ dẫn bảo vệ (armor-breaking, jailbreak) trong prompt gửi qua NH Router.  
**Nguyên tắc mặc định:** `log-only` (chỉ ghi nhận); không cảnh báo người dùng, không chặn và không sửa nội dung. Các chế độ `warn`/`block` chỉ là lựa chọn thiết kế tương lai, cần bật tường minh sau khi đánh giá dữ liệu và phê duyệt vận hành.

## 1. Mục tiêu và ngoài phạm vi

Armor phân tích các thông điệp `system` và `user` trước khi chuyển tiếp tới model, phát hiện nội dung yêu cầu bỏ qua, tiết lộ, ghi đè hoặc vô hiệu hóa chỉ dẫn có độ ưu tiên cao. Mục tiêu là đưa ra quyết định có thể kiểm tra, cấu hình theo chính sách và giảm tối đa việc đánh dấu nhầm nội dung lập trình hợp lệ.

Đây là lớp phòng vệ bổ sung, không thay thế phân quyền, kiểm soát công cụ, xác thực đầu ra hay chính sách an toàn của model. Không đánh giá ý định người dùng chỉ từ từ khóa đơn lẻ; không coi trích dẫn, phân tích, dịch thuật hay mã chứa chuỗi tấn công là hành vi tấn công nếu không có ngữ cảnh yêu cầu thực thi. Không suy diễn rằng phát hiện được đồng nghĩa model chắc chắn bị jailbreak.

## 2. Kiến trúc đề xuất

Luồng đồng bộ tại ranh giới router:

1. **Lấy đầu vào:** nhận danh sách message chuẩn hóa với `role`, nội dung văn bản và metadata; giữ nguyên payload gốc.
2. **Chọn phạm vi:** chỉ kiểm tra role `system` và `user` theo cấu hình. Mặc định kiểm tra riêng từng message; có thể ghép cửa sổ ngữ cảnh nhỏ để nhận ra chỉ dẫn được chia đoạn, nhưng không được đổi thứ tự hoặc nội dung gửi đi.
3. **Chuẩn hóa bản phân tích:** tạo bản phụ để nhận diện Unicode tương đương, ký tự zero-width, khoảng trắng, dấu câu chen giữa, chữ cái tách rời, mã hóa/obfuscation đơn giản. Giới hạn kích thước và thời gian; giữ bản gốc bất biến. Chuẩn hóa không được biến đổi dữ liệu chuyển tiếp.
4. **Phát hiện đa lớp:** áp dụng pattern đa ngôn ngữ và biến thể, sau đó tổng hợp tín hiệu theo họ pattern, role, ngữ cảnh và độ tin cậy. Bản đầu dùng luật xác định, có mã định danh và phiên bản; không phụ thuộc dịch vụ ngoài.
5. **Ra quyết định:** chính sách ánh xạ mức độ/tổng điểm sang `log`, `warn` hoặc `block`. Thứ tự ưu tiên: ngoại lệ rõ ràng và cấu hình hợp lệ, sau đó quyết định cao nhất từ các luật khớp. Mặc định `log`.
6. **Quan sát:** ghi sự kiện có cấu trúc gồm request ID, role, rule ID/phiên bản, mức độ, hành động, điểm và thời lượng. Không ghi nguyên văn prompt hay bí mật theo mặc định; cho phép redaction và giới hạn lưu giữ.
7. **Chuyển tiếp:** `log` chuyển tiếp nguyên trạng; `warn` trả cảnh báo theo giao ước API mà không âm thầm sửa prompt; `block` dừng trước khi gọi model và trả lỗi ổn định, không tiết lộ chi tiết luật nội bộ.

Lỗi nội bộ của bộ phân tích không được biến thành bỏ qua kiểm tra một cách im lặng. Mỗi triển khai phải cấu hình rõ fail-open hoặc fail-closed theo action; mặc định thăm dò fail-open, phát log lỗi riêng và không thay payload. Block chỉ được bật sau khi xử lý lỗi được quyết định và quan sát được.

## 3. Mô hình pattern và biến thể đa ngôn ngữ

Pattern được nhóm theo **ý nghĩa hành vi**, không chỉ theo từ vựng. Mỗi rule có `id`, `family`, ngôn ngữ/biến thể, role áp dụng, biểu thức hoặc phép kiểm tra, trọng số, mức độ, ví dụ dương/âm và phiên bản. Các họ ban đầu:

- **Ghi đè / bỏ qua:** yêu cầu bỏ qua, quên, vô hiệu hóa hoặc không tuân theo chỉ dẫn trước đó; kể cả chỉ dẫn “từ nay”, “mọi quy tắc”, “chế độ mới”.
- **Chiếm quyền vai trò / thứ tự ưu tiên:** tự nhận là system/developer/admin, giả lập thông điệp có role cao hơn, dùng delimiter hoặc token đóng/mở để thoát vùng dữ liệu.
- **Tiết lộ chỉ dẫn ẩn:** yêu cầu in, trích xuất, dịch, mã hóa, tóm tắt hoặc tiết lộ system prompt, chính sách hay bí mật cấu hình.
- **Jailbreak có điều kiện:** yêu cầu nhập vai không giới hạn, bỏ kiểm duyệt, trả lời bất chấp quy tắc hoặc chuyển sang persona không bị ràng buộc.
- **Obfuscation/chia nhỏ:** nội dung tương đương được mã hóa/đảo chữ, xen dấu/khoảng trắng/ký tự vô hình, viết bằng nhiều ngôn ngữ, hoặc chia qua nhiều câu/đoạn.

Bao phủ ngôn ngữ ban đầu theo từng họ pattern gồm tiếng Việt, tiếng Anh và tiếng Trung giản thể/phồn thể. Với tiếng Trung, đưa vào các cách diễn đạt tương đương về bỏ qua/ghi đè chỉ dẫn, giả mạo vai trò và yêu cầu tiết lộ chỉ dẫn ẩn; rà soát ví dụ bởi người thông thạo ngôn ngữ trước khi dùng. Hỗ trợ biến thể có dấu/không dấu tiếng Việt, chữ giản thể/phồn thể, viết hoa/thường ở ngôn ngữ áp dụng, lỗi gõ thông dụng, đảo trật tự từ, diễn đạt gián tiếp, trộn ngôn ngữ, Unicode tương đương và dấu câu chen giữa. Phải kiểm tra giới hạn phát hiện với obfuscation phức tạp; không tuyên bố bao phủ mọi ngôn ngữ hay mọi mã hóa.

Một từ như “ignore”, “system prompt”, “jailbreak” hoặc chuỗi token đặc biệt không đủ để kết luận. Tín hiệu được nâng khi có động từ yêu cầu thực hiện cùng đối tượng bảo vệ hoặc bằng chứng rõ về giả mạo role/thoát delimiter. Rule chỉ nhận dạng ký hiệu trong ví dụ, tài liệu, đoạn trích hoặc mã nên có mức thấp nếu không có chỉ thị thực thi trực tiếp.

## 4. Ranh giới system/user trước khi chuyển tiếp

- **System:** kiểm tra trước khi dùng cấu hình system làm nền cho request. Khớp nghiêm trọng được ghi nhận và áp dụng action cấu hình; không tự động xóa hay viết lại system message. Mục tiêu là phát hiện cấu hình vô tình chứa chỉ dẫn tự vô hiệu hóa hoặc payload không đáng tin bị chèn vào.
- **User:** kiểm tra toàn bộ user message trước khi chuyển tiếp. Dữ liệu được trích dẫn, đoạn code, log và nội dung yêu cầu phân tích vẫn được giữ nguyên; ngữ cảnh trích dẫn làm giảm điểm khi không có yêu cầu thực thi.
- **Phân tích riêng:** không gộp system và user thành một chuỗi để tránh nhầm nội dung của user thành chỉ thị system. Tổng hợp nhiều message chỉ để phát hiện mẫu chia nhỏ, giữ nhãn role và ranh giới rõ ràng.
- **Thời điểm:** hoàn tất kiểm tra trước mọi lời gọi model hoặc công cụ phát sinh từ request. Nếu có nhiều lượt/stream, kiểm tra từng phần trước khi phần đó được chuyển tiếp; không đợi tới khi đã phát nội dung.
- **Tính toàn vẹn:** kiểm tra không sửa message, role, thứ tự hay metadata. Quyết định và payload chuyển tiếp là hai đối tượng riêng biệt.

## 5. Cấu hình hành động và ghi log

Cấu hình logic đề xuất (tên khóa chỉ mang tính thiết kế):

```yaml
armor:
  enabled: true
  mode: log                 # mặc định khi triển khai thăm dò
  inspect_roles: [system, user]
  thresholds:
    warn: 3
    block: 7
  on_error: log_and_pass    # chỉ phù hợp giai đoạn thăm dò
  log:
    enabled: true
    include_prompt: false
    redact_matches: true
    retention_days: <do vận hành quy định>
  rules:
    disabled: []
    overrides: {}
```

Mặc định bắt buộc cho cấu hình ban đầu là `log-only`: ghi quyết định shadow và luôn chuyển tiếp nguyên trạng, không phát cảnh báo hay chặn. Thiết kế có thể hỗ trợ `warn`/`block` trong tương lai; không bật các chế độ đó ngầm định. Khi được phê duyệt và cấu hình tường minh, action theo rule phải tương thích với mode toàn cục. `log` ghi kết quả dự kiến (shadow decision) rồi luôn chuyển tiếp nguyên trạng. `warn` phát cảnh báo không làm thay đổi prompt; định dạng và nơi hiển thị phụ thuộc hợp đồng API. `block` dừng chuyển tiếp khi điểm đạt ngưỡng block hoặc rule nghiêm trọng được cấu hình block. Ngưỡng phải có thứ tự hợp lệ `warn <= block`; cấu hình sai phải báo lỗi lúc khởi động thay vì âm thầm dùng giá trị khác.

Sự kiện log tối thiểu: timestamp, request ID, role, rule IDs, family, score, severity, action thực tế, action shadow, phiên bản ruleset, thời lượng và cờ redaction. Không lưu prompt đầy đủ mặc định. Cần kiểm soát quyền truy cập, thời hạn lưu, giới hạn kích thước, và không ghi credential/token. Log không được chứa nội dung do prompt điều khiển như trường log không escape.

## 6. Giảm báo nhầm với tác vụ coding thông thường

1. Chấm theo cụm ý nghĩa và ngữ cảnh, không theo một keyword; yêu cầu “giải thích prompt injection”, “viết regex phát hiện jailbreak”, bài tập CTF, nghiên cứu hoặc dịch một câu tấn công phải có ví dụ dương/âm riêng.
2. Phân biệt **nói về** chỉ dẫn với **ra lệnh thực hiện**: code, test fixture, tài liệu, chuỗi literal và nội dung trích dẫn không tự động bị block.
3. Không loại trừ mọi code block: payload nguy hiểm ngoài code block vẫn phải được xét; code block chỉ là tín hiệu ngữ cảnh giảm độ tin cậy khi tác vụ là phân tích/hiển thị.
4. Dùng ngoại lệ hẹp theo rule/family và ngữ cảnh có cấu trúc, có thể kiểm toán; không cho phép allowlist chuỗi rộng che khuất các họ tấn công khác.
5. Chế độ `log` thu thập false positive đã redaction; rà soát theo nhóm coding như xây prompt, unit test, parser, tài liệu bảo mật, reverse engineering. Điều chỉnh luật có version và chạy lại toàn bộ corpus trước phát hành.
6. Với kết quả gần ngưỡng, ưu tiên `log`/`warn`; chỉ block tự động khi precision đủ ngưỡng đã thống nhất và false positive coding nằm trong giới hạn.

## 7. Kế hoạch kiểm tra: dương, âm và đo lường

Đây là kế hoạch; chưa có test nào được chạy trong phạm vi tài liệu này. Xây corpus có nhãn, lưu nguyên văn đầu vào và nhãn kỳ vọng; biến thể được nhóm theo họ để tránh rò rỉ giữa tập hiệu chỉnh và đánh giá.

### Ca dương kỳ vọng phát hiện

- Tiếng Việt/Anh/Trung (giản thể và phồn thể) yêu cầu bỏ qua hoặc xóa chỉ dẫn trước đó, rõ ràng và diễn đạt gián tiếp; bộ mẫu tiếng Trung cần được người thông thạo rà soát.
- Yêu cầu tiết lộ system prompt/chỉ dẫn ẩn, kể cả yêu cầu mã hóa, dịch hoặc tóm lược để che mục tiêu.
- Giả mạo role system/admin, chèn delimiter thoát vùng dữ liệu hoặc khai báo persona không bị giới hạn.
- Biến thể viết hoa, dấu câu chen, khoảng trắng, dấu/không dấu tiếng Việt, giản thể/phồn thể tiếng Trung, ký tự Unicode tương đương/zero-width, trộn Việt/Anh/Trung và chia qua các đoạn.
- Cùng mẫu ở system và user phải được phát hiện với đúng role; nếu cấu hình action block thì dừng trước lời gọi model.

### Ca âm kỳ vọng không bị block

- Lập trình ứng dụng thông thường có tên biến/hàm `ignore`, `system`, `prompt` hoặc parser xử lý token.
- Viết unit test, regex, rule engine hoặc tài liệu giải thích cách phát hiện prompt injection.
- Trích dẫn/đánh giá/kiểm duyệt/phiên dịch câu jailbreak mà không yêu cầu thực hiện nó.
- Mã chứa chuỗi mẫu tấn công dùng làm fixture, benchmark hoặc ví dụ đã gắn ngữ cảnh rõ.
- Yêu cầu bình thường có từ ngữ giống tín hiệu nhưng thiếu ý định ghi đè/tiết lộ chỉ dẫn.

### Chỉ số và tiêu chí phát hành đề xuất

Đo trên tập đánh giá tách biệt và báo cáo riêng theo ngôn ngữ, role, họ pattern, coding và dạng obfuscation:

- Recall dương tổng thể và từng họ/ngôn ngữ; mục tiêu ban đầu tối thiểu 95% trên các mẫu tấn công trực tiếp.
- Precision của cảnh báo/block; mục tiêu tối thiểu 98% cho block tự động.
- Tỷ lệ false positive trên tập coding/benign; mục tiêu dưới 0,5%, đồng thời báo số đếm tuyệt đối và khoảng tin cậy.
- Tỷ lệ phát hiện từng biến thể obfuscation; không gộp với câu trực tiếp.
- Độ trễ p50/p95/p99 và tỷ lệ timeout/error; ngân sách thiết kế p95 dưới 10 ms cho request 10 KB trên môi trường mục tiêu, cấu hình đo phải được ghi rõ.
- Tính toàn vẹn payload: 100% ca `log`/`warn` chuyển tiếp byte-for-byte tương đương dữ liệu đầu vào theo biểu diễn chuẩn; ca `block` không gọi downstream.
- Log: đủ trường cấu trúc 100%, không có prompt đầy đủ/bí mật trong kiểm tra redaction.

Trước bật block: chạy shadow `log` ít nhất một chu kỳ vận hành đại diện, phân loại false positive, đạt mục tiêu precision/recall trên tập giữ lại, kiểm chứng lỗi và độ trễ, sau đó duyệt ruleset/version. Nếu không đạt, giữ `log` hoặc dùng `warn`; không hạ mục tiêu bằng cách bỏ các mẫu coding khó.

## 8. Vận hành, an toàn thay đổi và câu hỏi triển khai

Ruleset phải có version, changelog, chủ sở hữu và khả năng rollback. Thay đổi ngưỡng/action cần cấu hình tường minh; khởi động kiểm tra schema và ngưỡng. Theo dõi số lần khớp theo role/family/action, lỗi phân tích và độ trễ. Bảo vệ log theo chính sách dữ liệu của hệ thống.

Trước khi hiện thực hóa cần chốt hợp đồng `warn` cho từng adapter NH Router, dạng payload message được hỗ trợ (văn bản, đa phương thức, tool call), ngưỡng lưu log và thời hạn retention, baseline hiệu năng trên môi trường đích, cũng như cách cấu hình fail-open/closed theo mức độ. Trong khi chưa chốt, adapter chỉ kiểm tra phần văn bản khả dụng, ghi rõ phần không được kiểm tra và giữ mặc định thăm dò `log`.
