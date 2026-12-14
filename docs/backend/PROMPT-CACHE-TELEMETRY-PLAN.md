# Kế hoạch triển khai Prompt Cache Telemetry theo session

Lập ngày 14/12/2026 tại `D:\Code\nh-router`. Trạng thái **đề xuất**, chưa triển khai. Đường dẫn tính từ repo root. Mỗi session mới chỉ cần phần đầu đến hết “Quy ước chung”, mục S tương ứng và dòng bàn giao gần nhất. Không cần sao chép hội thoại hoặc đọc lại log live.

## Điểm bắt đầu

**Khi chạy bằng DSH Autopilot**, chỉ làm mã Host giao. Đọc Quy ước chung, mục chi tiết đúng mã và Điều kiện dừng. Giữ tệp kế hoạch ở chế độ chỉ đọc, gửi bàn giao qua `autopilot_report` và theo dõi kết quả trên dashboard. Phần hướng dẫn dán prompt và sửa bảng dưới đây chỉ dành cho phiên thủ công. Không commit, push, sửa DB live hay gọi provider trong cả hai chế độ.

Ở chế độ `handoff`, Host không chạy lại test. Khi hoàn tất, gửi `ready_for_review` với `remaining: []` để mở phiên mới cho bước kế tiếp. Dùng `checkpoint` khi cần tiếp tục cùng mã hoặc `blocked` khi cần can thiệp. Chỉ chế độ `verified` yêu cầu marker `prompt_cache_sNN` trong tên hàm hoặc tệp test để Host chọn đúng bộ kiểm tra.

Dán cùng một prompt vào mỗi **session mới** trong dự án. Đọc bảng từ trên xuống, mỗi lần làm đúng một phần. Có thể thay “phần tiếp theo” bằng mã cụ thể để tiếp tục một phần dở dang.

```text
Triển khai phần tiếp theo trong D:\Code\nh-router\docs\backend\PROMPT-CACHE-TELEMETRY-PLAN.md. Đọc quy ước chung, dòng bàn giao và đúng mục S đầu tiên chưa xong. Kiểm tra điều kiện đầu vào trên working tree, làm đúng một phần, test và cập nhật bảng cùng dòng bàn giao trong file này rồi dừng. Không tự commit, push, sửa DB live hay gọi provider.
```

| Xong | Mã | Phạm vi phiên | Điều kiện hoàn thành |
|---|---|---|---|
| [ ] | S01 | Nguồn và trạng thái usage cuối, phân biệt thiếu với 0 | Đọc và đáp ứng mục S01 và Quy ước chung trong docs/backend/PROMPT-CACHE-TELEMETRY-PLAN.md. Kiểm chứng JSON, SSE, retry và disconnect. |
| [ ] | S02 | Sau S01, tạo fingerprint cache key, tools và system | Đọc và đáp ứng mục S02 và Quy ước chung trong docs/backend/PROMPT-CACHE-TELEMETRY-PLAN.md. Kiểm chứng phân tách client, epoch và không lộ nội dung. |
| [ ] | S03 | Sau S02, đo prefix chung, vị trí thay đổi và độ phủ lịch sử | Đọc và đáp ứng mục S03 và Quy ước chung trong docs/backend/PROMPT-CACHE-TELEMETRY-PLAN.md. Kiểm chứng giới hạn đo và độ phủ từng phía. |
| [ ] | S04 | Sau S03, gắn fingerprint, thời gian và mức đồng thời vào từng lần gửi | Đọc và đáp ứng mục S04 và Quy ước chung trong docs/backend/PROMPT-CACHE-TELEMETRY-PLAN.md. Kiểm chứng từng lần gửi, RC11 và giải phóng bộ đếm. |
| [ ] | S05 | Sau S01 và S04, thống kê đa chiều theo cửa sổ và so sánh trong session | Đọc và đáp ứng mục S05 và Quy ước chung trong docs/backend/PROMPT-CACHE-TELEMETRY-PLAN.md. Kiểm chứng thứ tự, tỷ lệ và độ phủ trên SQLite tạm. |
| [ ] | S06 | Sau S05, thêm CLI `nhctl logs cache` cho tổng hợp, phân nhóm và so sánh | Đọc và đáp ứng mục S06 và Quy ước chung trong docs/backend/PROMPT-CACHE-TELEMETRY-PLAN.md. Kiểm chứng text, JSON, filter và giới hạn. |
| [ ] | S07 | Sau S06, phân loại dấu hiệu cache thấp và ước lượng khả năng tái sử dụng | Đọc và đáp ứng mục S07 và Quy ước chung trong docs/backend/PROMPT-CACHE-TELEMETRY-PLAN.md. Kiểm chứng phân loại và xử lý thiếu bằng chứng. |
| [ ] | S08 | Sau S07, theo dõi chặn, reset và lần quay lại leg gốc | Đọc và đáp ứng mục S08 và Quy ước chung trong docs/backend/PROMPT-CACHE-TELEMETRY-PLAN.md. Kiểm chứng các chuyển trạng thái và bảo toàn routing. |
| [ ] | S09 | Sau S08, kiểm thử tích hợp, đo chi phí và nghiệm thu độc lập | Đọc và đáp ứng mục S09 và Quy ước chung trong docs/backend/PROMPT-CACHE-TELEMETRY-PLAN.md. Bàn giao benchmark, đối chứng và giới hạn kiểm chứng. |

**Bàn giao gần nhất** — Chưa có phần code nào hoàn tất. Bắt đầu S01. Cuối mỗi session thay dòng này bằng `mã | ngày | version | đường dẫn và symbol đã đổi | test/build thực chạy | còn vướng | mã kế`. Giữ kết quả chi tiết trong `ATOM.md` và changelog. Nếu chưa xong, để `[ ]` và ghi bước tiếp tục của chính mã đó.

## Quy ước chung

- Báo cáo cần cho biết provider có báo cached hay thiếu số liệu, đoạn payload nào thay đổi ở mỗi phía, tỷ lệ giảm từ lúc nào, các request có chạy chồng nhau không và leg gốc đạt tỷ lệ bao nhiêu khi quay lại. Dùng [INV-20261213-006 §3](../investigations/cases/INV-20261213-006-xing8-dsh-low-cache-paused.md) làm đối chứng lịch sử.
- Ưu tiên P0 cho dữ liệu gốc, độ phủ, phân loại và quan sát guard. Ước lượng hiệu quả tái sử dụng ở S07 là P1. Khi thiếu tokenizer hoặc bằng chứng, trả `null` kèm lý do và tiếp tục nghiệm thu phần đo được. Các mốc thời gian, ngưỡng và nhãn dưới đây chỉ mô tả phép đo cục bộ.
- Áp dụng chung cho mọi client, leg và protocol. Giữ nguyên payload, `encrypted_content`, key, retry, billing, SSE và [cache_hit_guard](CACHE-HIT-GUARD.md). Guard đã có cửa sổ 5/8 request trong RAM. Báo cáo mới dùng thời gian hoàn tất trong SQLite, chỉ đọc và không điều khiển guard. Không thêm migration, UI hay route HTTP trong đợt này. Không nhân cached lên 10.
- Dùng `diagnostic_events`, collector và khóa liên kết request/attempt hiện có. Phiên bản v1 gồm `NH_CACHE_USAGE` (S01), `NH_CACHE_PREFIX` (S04) và ba event chuyển trạng thái guard (S08). Chỉ ghi số, enum, cờ, ID liên kết ngẫu nhiên và fingerprint có khóa. Không log prompt, tên tool, schema thô, cache key, header hay exception chứa dữ liệu. Nếu đo lỗi, quá giới hạn hoặc collector đầy thì trả `unknown` cho phần đó, giữ nguyên phản hồi và cảnh báo chính.
- Mỗi phép đo ghi rõ đơn vị, phạm vi quan sát và lý do thiếu bằng chứng. Dữ liệu có thể mất khi chạm trần collector hoặc đổi tiến trình. Không coi event vắng mặt là cache miss, không chạy chồng hoặc guard chưa từng chặn. Không phát request bổ sung để đo.
- Khi bắt đầu, chạy `git status --short`, đọc `AGENTS.md`, `app/AGENTS.md` và đúng `ATOM.md` liên quan. Bản khảo sát 14/12 có `app.__version__=0.8.5` và thay đổi chưa commit. Kiểm tra lại phiên bản, callers và công việc đang diễn ra. Không ghi đè diff của phiên khác. Tránh chạy đồng thời các phần dùng chung source, version và `ui/dist`.
- Theo B1–B10 và TDD của repo. Mỗi phần có source tự hoàn thành bump SemVer từ bản đang có, đồng bộ docs/changelog, manifests, native và build UI theo `AGENTS.md`. Chạy test liên quan, guard và design spec. Ghi rõ giới hạn kiểm chứng. Chỉ đánh dấu `[x]` khi có test thực pass và hoàn tất yêu cầu của phần đó. Nếu một phần phát sinh quá rộng, ghi điểm dừng vào bàn giao, tiếp tục cùng mã ở session mới.

```powershell
Set-Location D:\Code\nh-router
git status --short
C:\Python314\python.exe -m pytest -q tests/atoms/test_arch_guard.py tests/test_design_spec.py
# Với phần sửa source, sau khi đồng bộ version
Push-Location D:\Code\nh-router\ui
npm run build
Pop-Location
```

## S01 — Phân biệt thiếu usage với cache 0%

**Đọc** `app/atoms/L3_protocol_bridge/stream_log_flusher`, `log_event_codec`, `stream_sse_consumer`, `app/atoms/L2_domain/cache_hit_guard` và [LOGGING-SPEC](LOGGING-SPEC.md) phần taxonomy. Tìm điểm nhận `CanonicalUsage` cuối trước khi giá trị thiếu bị quy về 0 và trước khi drain collector.

**Làm** Ghi `NH_CACHE_USAGE` v1 một lần cho mỗi request hoàn tất có kết quả cuối. Dùng `cached_tokens_present` và `state=valid|missing|invalid|unavailable`. `valid` cần success/recovered, input dương, cached nguyên trong `[0,input]`. Số 0 tường minh là valid. Thiếu chi tiết là missing. Lỗi/hủy là unavailable nếu có ghi event. Kiểm chứng trường hợp parser đã làm mất thông tin, không tự suy từ hàng RL. Tái dùng validation có sẵn nếu tương thích. Không thay số cũ hoặc điều kiện của guard.

Ghi `usage_source` theo nơi thực sự quan sát được (`json`, `sse`, `canonical_only`, `unknown`), mode `live|buffered|json`, số token hợp lệ và liên kết tới lần gửi thắng nếu có. `cached_tokens_present` nhận `true`, `false` hoặc `null` khi không xác định được. Nếu parser có thể đã mặc định thiếu thành 0 và không còn bằng chứng gốc, ghi `unavailable` với lý do `presence_unknown`. Chỉ ghi `missing` khi xác nhận thiếu trường. Ghi `invalid` cho sai kiểu, kể cả boolean, hoặc ngoài miền hợp lệ. Không lưu frame gốc.

**Đạt khi** JSON, live SSE, buffered, retry rồi success, thiếu field, 0, âm, cached > input và disconnect đều có test. Không lấy usage của attempt bị bỏ. Khi luồng không có event, S05 phải nhận biết thiếu bằng chứng. Chạy `test_L3_stream_log_flusher.py`, `test_L3_log_event_codec.py`, `test_L2_cache_hit_guard.py` trong `tests/atoms/` và test mới. Bàn giao vị trí đọc event, mã trạng thái và khóa liên kết.

## S02 — Fingerprint cache key, tools và system

**Đọc** `app/atoms/L3_protocol_bridge/inbound_session_freeze`, `vision_request_diagnostics` và [VISION-REQUEST-TELEMETRY §6](VISION-REQUEST-TELEMETRY.md). Dùng atom riêng nếu không có hàm tương đương. Giữ nguyên `prefix_hash` và cách resolve session.

**Làm** Hàm đo thuần trên payload read-only. Đề xuất HMAC-SHA256 với khóa ngẫu nhiên chỉ trong RAM, tách miền theo client và loại trường, `epoch` ngẫu nhiên công khai để nhận biết lần đổi khóa. Tạo `prompt_cache_key_hash`, `tools_schema_hash`, `system_prompt_hash`. Giữ thứ tự tools và thứ tự dữ liệu như quan sát được. Bao phủ instructions/system/developer theo từng protocol. Ghi rõ khác biệt về biểu diễn. Phân biệt thiếu, rỗng, không hỗ trợ và quá ngân sách. Không dùng API key của provider làm khóa HMAC.

**Đạt khi** fixture tổng hợp đổi một field chỉ làm đổi fingerprint liên quan. Đổi schema dù giữ tên tool vẫn phát hiện. Client khác hoặc khác epoch không so sánh trực tiếp. Test không mutation, không lộ chuỗi canary trong output/log, lỗi serialize không làm lỗi request. Bàn giao chữ ký và cách truyền epoch dùng chung cho S03–S04.

## S03 — Khoanh vùng đoạn lịch sử thay đổi

**Đọc** API và test S02, cấu trúc `input`, `messages`, `contents` theo protocol. Không cần đọc trace sự cố.

**Làm** Bổ sung `prefix_segment_hashes` dùng cùng khóa và epoch. Định nghĩa một cách tuần tự hóa UTF-8 có phiên bản, phân tách phần tử rõ ràng, giữ thứ tự và cho phép nối thêm message mà không sửa byte kết thúc của message cũ. Đo liên tục từ đầu, thử 4 đoạn × 4 KiB và phương án có thêm mốc 32/64 KiB trong benchmark S09. Công bố giới hạn số đoạn, byte, số phần tử duyệt, độ sâu và bộ nhớ của từng phương án. Dừng ngay tại giới hạn, không dump toàn payload rồi mới cắt. Không giải mã ảnh. Ghi độ dài từng đoạn, byte đã đo, cờ `partial` và lý do dừng.

S03 bàn giao hàm so sánh cho S05. Chỉ so đoạn cùng vị trí, độ dài, phiên bản, client, protocol và epoch. Đoạn cuối ngắn hơn chỉ so được nếu có fingerprint ở cùng mốc. Không nhảy qua khoảng chưa đo để cộng thêm byte chung.

| Trường kết quả | Cách diễn giải |
|---|---|
| `observed_common_prefix_bytes` | Tổng byte của các đoạn liên tiếp trùng nhau từ đầu. Đây là cận dưới, trả `null` nếu không có đoạn so được. |
| `first_changed_segment` | Chỉ số từ 0 của đoạn so được đầu tiên khác nhau, `null` nếu chưa thấy. Không suy ra chính xác byte đầu tiên khác nhau. |
| `history_append_only` | `true` khi đối chiếu được toàn bộ lịch sử cũ trong lịch sử mới và có phần nối thêm. `false` nếu chứng minh đã sửa, rút ngắn hoặc giữ nguyên toàn bộ. Còn lại trả `null`. |
| `prefix_coverage_pct` | Từng phía tính `100 × byte đã đo / tổng byte lịch sử` trên cùng biểu diễn. Trả `null` khi mẫu số bằng 0 hoặc chưa biết. Không duyệt thêm chỉ để lấy mẫu số. |
| `comparison_confidence` | `full` nếu so được toàn phạm vi cần thiết, `partial` nếu chỉ so được một phần, `unknown` nếu thiếu điều kiện so. Kèm kết quả `same_observed`, `changed` hoặc `unknown`. |

**Đạt khi** Test append-only, sửa đầu/giữa, đổi thứ tự, thêm dữ liệu sau vùng đo, Unicode, base64 lớn và lịch sử rỗng. Đoạn cuối tăng độ dài không báo nhầm phần cũ bị sửa. Hai lịch sử trùng 16 KiB đầu nhưng khác ở 24 KiB phải cho `partial` ở ngân sách 16 KiB và phát hiện khác biệt khi đo đủ 32 KiB. Chứng minh chi phí bị giới hạn trên đầu vào lớn.

## S04 — Gắn phép đo vào request thực

**Đọc** `app/atoms/L3_protocol_bridge/upstream_attempt_io`, `vision_request_diagnostics`, `wire_trace_recorder` và `log_event_codec`. Ngày 14/12 `upstream_attempt_io/atom.py` đã có 250 dòng, `stream_log_flusher/atom.py` 244 dòng. Đo lại trước khi sửa.

**Làm** Tận dụng hai điểm đang đo VISION tại `inbound.original_payload` và `tr.tx.payload`. Tách phần chẩn đoán liên quan nếu cần giữ trần dòng. Đo `client_req` một lần mỗi request nếu có nơi giữ phù hợp. Đo lại `upstream_req` trên payload cuối sau mọi thay đổi, gồm RC11. Ghi `NH_CACHE_PREFIX` v1 cho từng lần gửi thực tại `client.send`, gắn request, attempt, thứ tự gửi trong request, protocol và epoch. Nếu một attempt có nhiều lần gửi, mỗi lần phải phân biệt được khi dedupe. Đánh dấu rõ trường hợp chưa gửi. Không tái sử dụng fingerprint upstream giữa các lần dịch. Giữ nguyên `NH_WIRE_TRACE`, telemetry VISION và thứ tự dispatch.

Ghi mốc bắt đầu request, bắt đầu gửi và hoàn tất hoặc hủy. Dùng giờ UTC để đối chiếu SQLite và đồng hồ monotonic cùng epoch để tính khoảng thời gian. Tại lúc bắt đầu gửi, chụp `same_session_inflight`, `same_leg_inflight`, `same_credential_inflight` theo từng phạm vi trong tiến trình, loại chính lần gửi này. Session được tách theo client. Đếm đến lúc kết thúc đọc hoặc đóng luồng, kể cả sau khi nhận header. Giới hạn bảng theo dõi, giải phóng đúng một lần khi thành công, lỗi, timeout hay hủy. Thiếu định danh hoặc vượt giới hạn trả `null` cho chiều tương ứng.

S05 tính `previous_request_gap_ms` từ hai mốc bắt đầu request, `previous_completion_gap_ms` bằng thời điểm bắt đầu hiện tại trừ thời điểm hoàn tất trước đó. Giá trị âm cho biết có chồng lấn (`overlap_previous_request=true`). Nếu thiếu mốc, đồng hồ không so được hoặc thứ tự mơ hồ thì trả `null`. Phân biệt các request chạy đồng thời với các lần retry của cùng request.

**Đạt khi** `test_L3_upstream_attempt_io.py`, `test_L3_vision_request_diagnostics.py`, `test_L3_wire_trace_recorder.py` và test mới chứng minh không lẫn hai request hoàn tất ngược thứ tự, không gộp retry, thấy payload sau RC11, không rò bộ đếm khi disconnect và không tạo upstream giả khi lỗi trước translation. Kiểm tra cap, redaction và dedupe trong SQLite tạm. Bảo toàn cảnh báo quan trọng và payload gửi. Cập nhật taxonomy trong `docs/backend/LOGGING-SPEC.md`.

## S05 — Truy vấn cửa sổ và so sánh theo session

**Đọc** `app/atoms/L1_persistence/repo_logs_metrics`, `repo_logs_diagnostics`, `logs_filter_spec` cùng hợp đồng S01 và S04. Dùng kết nối chỉ đọc, tham số SQL có binding. Tránh join làm nhân số RL theo số attempt/event.

**Làm** Truy vấn theo client, leg và cutoff có múi giờ. Đề xuất cửa sổ 5/15/30/60/120 phút `[cutoff-window, cutoff)` dựa trên `request_logs.timestamp`. Mỗi request thành công chỉ đóng góp một lần. Báo `valid`, `missing`, `invalid`, `unavailable`, `legacy_unknown`, tổng input/cached, tỷ lệ weighted và số dưới ngưỡng so bằng số nguyên. Mẫu thiếu event xếp `legacy_unknown` hoặc `unavailable` theo bằng chứng. Tách tỷ lệ lịch sử tính từ cột RL có input dương khỏi tỷ lệ đã xác nhận `valid`. Mẫu số 0 trả null.

Tách hai thứ tự khi truy vấn. Cửa sổ thống kê dùng thời gian hoàn tất rồi `id`. Để tìm request liền trước trong cùng client và session, dùng thời gian bắt đầu từ S04, trước khi lọc theo leg, model hay credential. Giữ một mẫu trước biên nếu có để phân biệt đổi tuyến với lần đầu quan sát, loại mẫu đó khỏi tổng. Nếu thiếu mốc hoặc thứ tự không xác định, ghi rõ giới hạn. Không dùng thứ tự hoàn tất thay cho thứ tự bắt đầu khi có chồng lấn.

Chọn lần gửi thành công cuối của mỗi request để so sánh. So `client_req` với `client_req`, `upstream_req` với `upstream_req` của lượt trước khi cùng protocol, epoch và phiên bản phép đo. Ghi riêng thay đổi leg, model, credential. Khi đổi tuyến hoặc thiếu định danh, bỏ so sánh hiệu quả tái sử dụng trên tuyến cũ. Trả các mốc và cờ chồng lấn của S04 cho S07.

Hỗ trợ phân nhóm theo provider, leg, credential fingerprint, model, client, session, protocol, loại request và trạng thái phiên `first_observed|continuation|unknown`. Tách các chiều định danh theo quyền đọc hiện có. Không xuất fingerprint thô. Đặt giới hạn số nhóm và số dòng chi tiết, báo rõ nếu cắt kết quả. Với từng nhóm và cửa sổ, dùng các định nghĩa sau.

| Chỉ số | Cách tính |
|---|---|
| `weighted_cache_hit` | Tổng cached chia tổng input trên các mẫu `valid`. Tách khỏi tỷ lệ lịch sử từ RL. |
| `median_cache_hit`, `p10`, `p90` | Phân vị của tỷ lệ từng request `valid`, mỗi request có trọng số bằng nhau. Ghi rõ cách nội suy và số mẫu. |
| `uncached_input_tokens` | Tổng `input_tokens - cached_tokens` trên mẫu `valid`. Có thể gồm cache write. Không dùng để tính tiền. |
| `zero_cache_count`, `missing_cache_count` | Đếm riêng số 0 tường minh hợp lệ và số mẫu `missing`. |
| `valid_token_coverage` | Tổng input `valid` chia tổng input dương đã biết của mọi request thành công trong nhóm, kể cả log cũ. Báo riêng số request không biết input. |
| `longest_low_cache_streak` | Chuỗi `valid` dưới ngưỡng dài nhất theo thứ tự hoàn tất trong nhóm. Mẫu khác ngắt chuỗi. Đây là thống kê cục bộ độc lập với bộ đếm guard. |

Trong JSON, tỷ lệ là số từ 0 đến 1 trừ trường có hậu tố `_pct`. Mẫu số 0 hoặc phân vị không có mẫu trả `null`. So ngưỡng trước làm tròn.

**Đạt khi** SQLite tạm có session xen kẽ, hoàn tất ngược thứ tự, đổi tuyến, retry, sự kiện trùng, log cũ, cutoff sát mili giây và tỷ lệ sát 45%. Ví dụ 1/10 và 90/100 cho weighted 91/110, chỉ 1 mẫu dưới 45%. Thêm một request thành công có input 440 và thiếu cached thì weighted giữ nguyên, độ phủ còn 110/550 = 20%. Đúng 45% không tính thấp. Kiểm tra phân vị, chuỗi bị ngắt, tổng nhóm khớp tổng chung và query plan. Chạy `tests/atoms/test_L1_repo_logs_metrics.py` cùng test truy vấn mới. Bàn giao schema JSON dự kiến cho S06.

## S06 — CLI tra cứu cho agent

**Đọc** `app/atoms/L4a_cli/cli_logs_diagnostics`, `cli_logs_filters`, API S05 và [OPERATIONS](../guides/OPERATIONS.md). Tái dùng parser thời gian và quy ước exit code của repo.

**Làm** Thêm `nhctl logs cache` hỗ trợ text và JSON, filter client/leg, cutoff và threshold. Mặc định báo tổng hợp. Đề xuất `--group-by` theo một chiều của S05, `--session` để xem các cặp liền trước và `--limit` để giới hạn chi tiết. Hiện số mẫu, độ phủ, phạm vi đã quan sát và lý do `unknown`. Với credential, dùng bí danh cục bộ trong báo cáo. Không in HMAC hay payload thô. Dành hai phần JSON `diagnostics` và `guard` cho S07 và S08. Cập nhật CLI help, hướng dẫn vận hành và [cẩm nang điều tra](../investigations/INVESTIGATION-GUIDE.md). Các lệnh dưới đây là giao diện đề xuất sau S06, chỉ dùng ID sự cố làm ví dụ.

```powershell
Set-Location D:\Code\nh-router
C:\Python314\python.exe -m app.cli --json logs cache --client cli-dsh --leg XING-8 --until 2026-12-13T23:02:40+07:00 --threshold 45
nhctl logs cache --client cli-dsh --group-by leg --threshold 45
nhctl logs cache --client cli-dsh --session <session_id> --limit 20 --json
```

**Đạt khi** Test in-process với DB tạm cho text/JSON, không dữ liệu, filter sai, cutoff, thiếu event, khác epoch và 2 client độc lập. Kiểm tra từng chiều phân nhóm, bí danh credential và giới hạn chi tiết không làm thay đổi tổng. Chạy `test_L4a_cli_logs_diagnostics.py`, `test_L4a_cli_logs_filters.py` cùng test CLI mới. `logs trace` và `logs diagnostics` giữ hợp đồng cũ.

## S07 — Phân loại dấu hiệu cache thấp

**Đọc** Hợp đồng so sánh S03, dữ liệu thời gian S04, truy vấn S05 và schema CLI S06. Tách phép phân loại thuần khỏi truy vấn và hiển thị.

**Làm** Trả danh sách dấu hiệu, bằng chứng, độ tin cậy và lý do thiếu dữ liệu cho từng request. Một request có thể mang nhiều dấu hiệu. Báo riêng số request duy nhất và số lần xuất hiện từng dấu hiệu. Không cộng các nhãn để suy tổng request hay quy lỗi cho một bên.

| Dấu hiệu | Điều kiện quan sát |
|---|---|
| `cold_start` | Lần đầu thấy session trong lịch sử có thể tra cứu. Ghi rõ giới hạn lưu trữ. Trạng thái cache vật lý vẫn chưa biết. |
| `warm_continuation` | Có lượt trước cùng tuyến, cache key, tools, system và prefix đã quan sát ổn định. Kèm độ phủ. |
| `prefix_changed` | Có fingerprint so được bị thay đổi. Chỉ rõ trường, đoạn và stage phát hiện khác biệt. |
| `route_changed` | Cặp cùng session thay đổi leg, model hoặc credential đã xác định. |
| `cache_drop` | Hai mẫu hợp lệ trên cùng tuyến giảm ít nhất mức cấu hình theo điểm phần trăm. Đề xuất mặc định 30 điểm, báo cả mức giảm thực và ngưỡng. |
| `concurrent_overlap` | Có bằng chứng request cùng phiên chạy chồng nhau. Hiện khoảng thời gian và số request đồng thời. |
| `unexplained_low_cache` | Cache hợp lệ dưới ngưỡng báo cáo, cùng tuyến, các trường so được ổn định, không chồng lấn và đủ bằng chứng so sánh. Nêu rõ phạm vi prefix đã quan sát. |
| `insufficient_evidence` | Thiếu mốc, usage, định danh hoặc phần prefix cần so, khác epoch hay hết ngân sách. Chỉ rõ kết luận nào bị giới hạn. |

**Ước lượng P1**. Khi có tokenizer tương thích với model và cách đóng gói input, dùng prefix upstream đã xác nhận để ước lượng `estimated_reusable_prefix_tokens`. Ghi phương pháp, phiên bản và phạm vi tính. Chỉ xuất `cache_efficiency_estimate = reported_cached_tokens / estimated_reusable_prefix_tokens` khi mẫu `valid`, cặp so sánh phù hợp, phạm vi đủ và mẫu số dương. Không quy đổi byte sang token bằng hằng số. Khi thiếu điều kiện, trả `null` kèm lý do. Nếu kết quả vượt 1, giữ giá trị và cảnh báo sai khác phạm vi. Không diễn giải nó thành xác suất cache hit hay số đo KV-cache vật lý.

**Đạt khi** Có fixture lần đầu báo 0%, phiên dài giảm từ 98% về 0%, thay schema nhưng giữ tên tool, thay đổi chỉ ở upstream, đổi credential, đổi epoch, overlap và lịch sử chỉ trùng phần đầu. Kiểm tra `19000/190000 = 0,1`, thiếu tokenizer, mẫu số 0 và tỷ lệ vượt 1. CLI text và JSON phải cho cùng số liệu. Cập nhật hướng dẫn đọc báo cáo và bàn giao schema `diagnostics`.

## S08 — Đo hiệu quả của Cache Hit Guard

**Đọc** [Hợp đồng guard](CACHE-HIT-GUARD.md), `app/atoms/L2_domain/cache_hit_guard`, `chain_hook_policy`, `routing_candidate_picker`, `app/atoms/L3_protocol_bridge/continuity_route`, các điểm hoàn tất JSON và SSE cùng test tích hợp guard.

**Làm** Quan sát các chuyển trạng thái thật của guard hiện tại. Giữ nguyên cách tính 5/8 mẫu, cách reset sau 8/10 lượt trên 50%, thứ tự chọn leg và trạng thái key. Không điều khiển guard từ truy vấn. Tách dữ liệu quan sát khỏi bộ đếm quyết định, giới hạn dung lượng và không ghi log trong khóa cập nhật trạng thái.

| Event v1 | Thời điểm và dữ liệu tối thiểu |
|---|---|
| `NH_CACHE_GUARD_BLOCKED` | Ghi một lần khi từng quy tắc chuyển sang chặn. Kèm cửa sổ, ngưỡng, tổng input/cached kích hoạt và mã đợt chặn. Không ghi lặp cho mỗi lần bỏ qua. |
| `NH_CACHE_GUARD_RESET` | Ghi một lần khi từng quy tắc reset. Kèm số lượt phục hồi, thời gian từ khi chặn và quy tắc còn chặn. |
| `NH_CACHE_GUARD_REENTRY` | Lần gửi thực đầu tiên quay về leg gốc sau khi mọi quy tắc đã mở. Gắn đúng request và lần gửi để đối chiếu usage cuối ở S01. |

Một đợt bắt đầu khi quy tắc đầu tiên chặn và hết khi quy tắc cuối cùng reset. Liên kết các event bằng mã đợt ngẫu nhiên theo đúng phạm vi guard. Với hai quy tắc cùng chặn, đếm một đợt và hai lần kích hoạt. Chỉ một lần gửi được ghi là quay lại dù có nhiều request song song. Mô phỏng, chọn candidate chưa gửi, restart và loại khỏi RAM không tạo event reset hoặc quay lại giả.

Báo cáo `guard` tách cache trước chặn, thời gian chặn, số request thực sự bỏ qua leg vì guard và thành công qua fallback, cache hit của fallback, số lần quay lại, cache hit của leg gốc khi quay lại và số lần tái chặn trong cửa sổ báo cáo. Dùng `gate_blocked` có lý do `cache_hit_guard` và lần gửi thắng để nhận diện fallback, mỗi request chỉ tính một lần cho cùng đợt. Nếu lần quay lại thất bại rồi leg khác thành công, ghi kết quả leg gốc là `unavailable`. Tách các đợt chưa kết thúc hoặc mất event khỏi số đo thời lượng đầy đủ. Không dùng tỷ lệ fallback để kết luận leg gốc đã hồi phục.

**Đạt khi** Test hai ngưỡng riêng và đồng thời, reset một phần ở lượt 8, mở ở lượt 10, đúng 50% ngắt chuỗi, lượt về thất bại, hai request tranh lượt về, chỉ có một leg, đổi snapshot, restart, giới hạn RAM và collector đầy. Đối chiếu bật/tắt phép đo phải giữ nguyên kết quả gate, số lần gửi và thứ tự leg. Cập nhật taxonomy, CLI và hướng dẫn vận hành.

## S09 — Nghiệm thu độc lập

**Đọc** Bàn giao S08, test mới S01–S08, [STREAM-RECOVERY](STREAM-RECOVERY.md) phần tap/replay và bảng số liệu [INV-20261213-006](../investigations/cases/INV-20261213-006-xing8-dsh-low-cache-paused.md).

**Làm** Dùng `httpx.MockTransport` và SQLite tạm kiểm từ payload tổng hợp qua dịch, usage, log đến CLI. Kiểm JSON, SSE tap/replay có xác nhận mode, buffered bỏ attempt lỗi, retry, disconnect và hai session xen kẽ. So với đường không đo bằng fixture cùng dữ liệu. Đo thời gian p50/p95, peak memory và byte log/request trên payload nhỏ, nhiều tools, lịch sử lớn và VISION. Ghi cấu hình máy, số mẫu, mốc giờ và số đo thực. Chạy `tests/integration/test_stream_recovery_contract.py`, `tests/atoms/test_L3_stream_live_sse.py`, test tích hợp mới và guard liên quan.

So sánh ngân sách S03 ở 16/32/64 KiB với đường không đo trên cùng fixture và tải song song. Ghi thêm tỷ lệ `partial`, `unknown`, số event bị loại và mức tăng p95. Chọn ngân sách mặc định dựa trên kết quả thực đo và nêu giới hạn còn lại. Kiểm tra tình huống tổng hợp fallback đạt 95% nhưng lượt quay lại leg gốc chỉ đạt 10%. Báo cáo phải thể hiện riêng hai tỷ lệ, số mẫu và độ phủ tương ứng.

**Đạt khi** Không thay bytes payload, kết quả, usage, routing, guard hay số lần gửi. Không lộ canary trong DB, JSONL hoặc CLI. Mẫu lịch sử 24 RL có tổng `679013/6646111` tương ứng 10,22% trên cột log cũ, tỷ lệ xác nhận vẫn null nếu thiếu event v1. Dữ liệu tổng hợp có event v1 hợp lệ phải cho đúng tỷ lệ đã xác nhận. Ghi kết quả và giới hạn trong tài liệu backend. Không suy ngưỡng nội bộ hay chi phí provider từ phép đo.

## Điều kiện dừng và phần chưa verify

Dừng tích hợp nếu phát hiện lộ nội dung, làm thay đổi request/response, bỏ cảnh báo, sai số token hoặc phép đo không có giới hạn. Ghi nguyên nhân và test tái hiện vào dòng bàn giao. Không xóa test, hạ guard hoặc ghi DB live. Mọi phần S01–S09 đều chưa triển khai tại thời điểm lập kế hoạch. Kế hoạch không bao gồm rollout, canary trả phí, liên hệ provider hay sửa `protocol-bridge` ngoài repo.
