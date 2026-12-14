# Thiết kế bộ đếm chung theo lịch sử Responses

**0.8.13 · Đã triển khai bước chỉ đo, chờ B10.** Chưa bật `turn_limit_scope=history`, chặn theo nhóm hoặc cảnh báo nén. Các chế độ `turn` và `session` giữ hợp đồng trong [đặc tả hiện hành](TURN-LIMIT-SPEC.md). Mục tiêu là xử lý các leg dùng cùng quy tắc giới hạn lịch sử kể cả khi chúng thuộc các provider khác nhau.

## 1. Đơn vị đếm và phạm vi chia sẻ

Giả định làm việc là upstream xét số lượt model đã có trong `input[]` của request sắp gửi. [Bằng chứng chuyển tuyến](../investigations/cases/INV-20261214-005-keyruo-session-turns.md) phù hợp với giả định này. Cách upstream phân nhóm item và xử lý `compaction` vẫn cần đối chiếu thực tế.

- Đề xuất `turn_limit_scope=history` cho Provider hoặc Leg. Sau khi mở rộng dây con, các leg có cùng quy tắc hiệu lực tự dùng chung một kết quả đếm, kể cả khi không liền nhau. Key hoặc provider khác nhau không tách nhóm. Không gộp dựa riêng vào số `100` nếu cách đếm khác nhau.
- Trong một lần định tuyến, nhóm được xác định theo dây gốc, phiên bản quy tắc đếm, ngưỡng Max và Allow, cùng lịch sử model tương đương trên đường gửi. `history` dùng `allow` làm ngưỡng chặn. Ví dụ đặt rõ `max=100`, `allow=100` nếu muốn cho phép lượt thứ 100. Dùng ngưỡng cảnh báo riêng. Không tự áp dụng cấu hình `105/104` hiện tại cho quy tắc này.
- Giữ số đo `H` trong phạm vi request. Với cùng `input[]`, mọi leg trong nhóm đọc cùng `H`. Không cộng khi gửi, retry, nhận 2xx hoặc failover. Request mới luôn đo lại, kể cả request phụ, nhánh hội thoại hoặc lịch sử được phục hồi. Không cần khóa, trừ lượt, bù lịch sử hay lưu số lớn nhất vào SQLite.
- Giới hạn `turn` hoặc `session` độc lập ở cấp khác vẫn áp dụng theo AND. Khi chuyển một provider sang `history`, bỏ điều kiện `session` cũ tương ứng để nó không giữ chặn sau nén. Tránh thay đổi ngầm các giới hạn độc lập của key và leg.

## 2. Đo trước khi gửi

1. Dùng [hàm đếm lịch sử hiện có](../../app/atoms/L3_protocol_bridge/inbound_history_turns/atom.py#L128) cho dự báo ban đầu. Một cụm `reasoning` và nhiều `function_call` của cùng một lần sinh là một lượt. Kết quả tool, prompt user và bản tóm tắt do client chèn dưới role user không tự cộng lượt model.
2. Kiểm tra trên payload sau dịch và sau dựng lại lịch sử, trước khi gửi upstream và tiêu hao ngân sách gửi. Tái sử dụng số đo nếu lịch sử giữ nguyên. Nếu phép dịch hoặc replay đổi ranh giới lượt, đo lại cho biến thể đó. Không chặn sớm theo inbound khi payload cuối có thể khác.
3. Với lịch sử đầy đủ và quy tắc đã kiểm chứng, cho đi khi `H < allow`. Nếu `H >= allow`, bỏ qua cả nhóm theo chính sách dây. Ở `H=99` và `allow=100`, lượt kế tiếp là lượt thứ 100. Ở `H=100`, lượt kế tiếp vượt trần.
4. Khi có `previous_response_id`, `conversation` với trạng thái ngoài payload, item tham chiếu không giải được, hoặc ranh giới sinh mơ hồ, báo `unknown` hoặc `estimated`. Ban đầu chỉ ghi nhận và xử lý phản hồi thật cho các trường hợp này. Không coi thiếu lịch sử là còn đủ 100 lượt. Kiểm chứng riêng quy tắc cho item `compaction` và nhiều assistant message liền nhau.
5. Nếu upstream trả mã có cấu trúc `session_turn_limit_exceeded` trước khi trả nội dung, đánh dấu cả nhóm cùng lịch sử đã hết cho request này, kể cả khi ước tính thấp hơn ngưỡng. Không đánh dấu chết key, không cooldown và không ghi cờ hết lượt vĩnh viễn cho session. Tôn trọng `stop` hoặc `return_400`. Với `next_leg`, chỉ thử nhóm khác đủ điều kiện, giữ các ràng buộc issuer, retry và ngân sách. Không gửi lại sau khi đã trả nội dung. Không nhận diện lỗi chỉ bằng đoạn văn được trích dẫn trong prompt.

## 3. Nén và cảnh báo

Sau nén, chỉ lịch sử thực sự gửi đi quyết định số lượt. Khi 100 cụm giảm còn 20, cả hai leg dùng 20. Nếu chỉ rút ngắn nội dung trong từng cụm, cả hai vẫn dùng 100. Nếu agent gọi công cụ `compress`, chính lượt yêu cầu công cụ đó có thể còn trong lịch sử kế tiếp.

Đề xuất báo trước ở `H=90` và `H=95` với trần 100. Đây là ví dụ cấu hình. Dành dư lượt cho agent chọn phần có thể nén và cho thao tác tóm tắt có gọi model. Với stream đã gửi header sớm, dùng kênh sự kiện riêng của router cho client đã đăng ký thay vì dựa vào khả năng sửa header sau đó. Chỉ gửi mã nhóm, số đo, độ tin cậy, ngưỡng và định danh tương quan trong phạm vi client. Không gửi nội dung hội thoại.

Harness quyết định nén ở thời điểm an toàn. Thông báo từ router chỉ là dữ liệu, không chứa lệnh thực thi. Cần tích hợp riêng để Harness hiểu cảnh báo. Không chèn prompt vô hình vào lịch sử, không giả lỗi tràn token và không giả tool call. Giới hạn nhắc một lần cho mỗi mốc trong một đợt, cho phép nhắc lại khi số lượt đã giảm xuống dưới mốc rồi tăng trở lại. Nếu không có vùng nén an toàn, giữ cách xử lý hết lượt bình thường. [Thông báo HTTP 400 hiện có](../../app/atoms/L2_domain/turn_limit_policy/atom.py#L220-L240) chỉ hướng dẫn người đọc.

## 4. Tiêu chí kiểm chứng trước khi bật chặn

| Trường hợp | Kết quả mong đợi với `allow=100` |
|---|---|
| XING và KEYRUO có cùng quy tắc, cùng lịch sử 99 lượt | Cả hai thấy 99, không cộng đôi khi retry |
| Lịch sử đủ 100 lượt | Không gửi vào nhóm, leg có quy tắc khác vẫn được xét nếu dây cho phép |
| XING trả lỗi giới hạn sớm ở 98 | Không thử lại KEYRUO cùng nhóm với cùng lịch sử trong request này |
| Cùng session, compact còn 20 lượt | Cả nhóm thấy 20 và được xét lại |
| Chỉ giảm token của 100 lượt | Vẫn thấy 100 |
| Request phụ có 3 lượt chạy song song với nhánh chính 99 lượt | Hai số đo độc lập, nhánh chính vẫn thấy 99 |
| Không có toàn bộ lịch sử hoặc có assistant liền nhau không rõ nguồn | Hiển thị độ tin cậy, không chặn theo số ước tính chưa kiểm chứng |
| Lỗi sau khi trả nội dung | Ghi nhận kết quả và kết thúc stream, không phát lại |

Triển khai đầu tiên ở chế độ chỉ đo. Đối chiếu `H` trước và sau nén với kết quả thực tế trên cùng lịch sử, phân biệt lỗi do router tạo với lỗi do upstream trả. Không lưu `input[]`, prompt, ciphertext hoặc thông tin xác thực. Kiểm tra cả JSON, live SSE và buffered trước khi bật chặn cho từng nhóm.

## 5. Bàn giao bước chỉ đo · 2026-12-14

Tra `NH_HISTORY_TURNS` trong `diagnostic_events` theo `request_id`. `stage=inbound` ghi dự báo khi nhận Responses. `stage=upstream_req` đo payload đích Responses sau dịch hoặc dựng lại, ngay trước khi trừ lượt gửi. Đối chiếu `attempt_no` với `request_attempts` để xác nhận lần gửi và kết quả. Riêng sự kiện đo chưa chứng minh đã gửi. Dùng `NH_TURN_LIMIT_BLOCKED` cho chặn tại router và `NH_TURN_LIMIT_REACTIVE` cho lỗi mà bộ phân loại hiện hành nhận từ upstream.

Trong `context_json`, `rule_version=1` dùng hàm đếm cụm hiện hành. `history_model_turns` là H. `reused=true` khi chuỗi phân loại item khớp đầu vào nên có thể dùng lại H, kể cả khi nội dung đã đổi. Chuỗi này chỉ ở trong RAM của request. Độ tin cậy luôn được đánh giá lại trên payload đang đo.

| `confidence` | Diễn giải |
|---|---|
| `observed` | Đếm được trên lịch sử nhìn thấy. Chưa xác minh cách upstream tính lượt. |
| `estimated` | Có `compaction`, nhiều message trợ lý trong một cụm, khả năng prefill hoặc item lạ. Xem `reason`. |
| `unknown` | H là `null` khi thiếu input, có trạng thái ngoài, tham chiếu chưa giải được, item sai cấu trúc hoặc lỗi đo. RC06 vẫn từ chối các trường stateful đã cấm. |

**Kiểm chứng ngoại tuyến.** 239 ca Python đạt, gồm [14 ca atom](../../tests/atoms/test_L3_history_turn_diagnostics.py), [10 ca tích hợp](../../tests/integration/test_history_turn_diagnostics.py), RC11, hồi quy giới hạn cũ và 15 ca đặc tả. JSON, live SSE và buffered đều giữ 99 khi retry hoặc đổi provider. Trong cùng phiên, rút gọn chữ giữ 100, giảm số cụm còn 20 cho H=20, hai nhánh song song đo 99 và 3. Replay đổi issuer đo 2 → 1 và RC11 đo 1 → 0. Web build thành công, 251 ca Vitest đạt.

**Còn chờ.** B1–B9 đạt. B10 thất bại cả trước và sau khi đồng bộ phiên bản trên ba tệp `ui/AGENTS.md`, `ui/package.json`, `ui/package-lock.json`. Chạy lại `python -m pytest -q tests/atoms/test_arch_guard.py` khi cây UI sạch để chốt atom. Chưa kiểm chứng trên upstream thật hoặc thay đổi hệ thống live.

**Bước tiếp theo** là đối chiếu H với kết quả upstream trên cùng lịch sử trước và sau nén, tập trung vào `compaction` và các message trợ lý liền nhau. Giữ chế độ chỉ đo trong khi chưa xác nhận quy tắc từng nhóm.

## 6. Đối chiếu upstream · 2026-12-14 · Chờ cặp trước và sau nén

Hai lần nén DSH đã xác nhận đều có kết quả upstream 200 trước và sau nén. Đến diagnostic 134376 chưa có `NH_HISTORY_TURNS`. Lần khởi động gần nhất tại mốc đó ghi `0.8.12`. Wire cũ chỉ có tổng số item theo loại, thiếu thứ tự và role để tính lại H. [Hồ sơ kiểm chứng và truy vấn chỉ đọc](../investigations/cases/INV-20261214-009-history-turn-evidence.md) ghi rõ cả trường hợp retry và hai lịch sử có cùng thống kê nhưng khác H.

**Đã có số đo trên 0.8.13 và 0.8.14.** Trong [RL 45827–46079](../investigations/cases/INV-20261214-010-history-turn-coverage.md), cả 16 lần gửi Responses đều ghép được với `upstream_req` và trả 200 trên XING-8, H từ 0 đến 16. Ba lần dựng lại bỏ 9 mục `reasoning` mỗi lần. Router đếm lại và H vẫn bằng đầu vào của từng request. Không thể dùng riêng số mục giảm để xác nhận client đã nén. Bốn lỗi 400 ở router không có lần gửi upstream.

**Tiếp tục tại bước này.** Cần hai request cùng nhánh có mốc nén xác nhận từ client và có số đo ở cả hai phía. Ghép `upstream_req` với từng `upstream_call` theo request và `attempt_no`, kiểm tra `NH_ISSUER_REPLAY` để phân biệt dựng lại với nén phía client. Chưa có mẫu `compaction` hoặc `multiple_messages` trong 16 lần gửi. Kiểm tra riêng hai trường hợp này. Chưa xác nhận quy tắc của provider, giữ chế độ chỉ đo. B10 vẫn chờ cây UI sạch.
