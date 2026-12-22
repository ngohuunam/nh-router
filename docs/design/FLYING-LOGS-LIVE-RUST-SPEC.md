# Log nổi live — Rust + Slint và SSE đủ dữ liệu

Ngày chốt: 2026-12-03. Trạng thái: **IMPLEMENTED — đã triển khai trong `0.7.1`** (backend contract + executable Rust/Slint + CLI/tray + benchmark). Bằng chứng đo và phần chưa verify: [FLYING-LOGS-LIVE-RUST-VERIFICATION](FLYING-LOGS-LIVE-RUST-VERIFICATION.md).

> **ĐÃ RETIRED từ `0.9.10`.** Tài liệu này giữ thiết kế và bằng chứng lịch sử của flying-logs native đã bị gỡ khỏi repo. Không dùng các đường dẫn, launcher hoặc lệnh build trong tài liệu này cho cài đặt hiện hành; dùng NH Logs cài riêng qua `nhctl flying-logs` hoặc menu Tray.

Đây là đặc tả bàn giao cho session phát triển mới. Baseline đang có là NH Router 0.7.0 với cửa sổ Tkinter đọc SQLite định kỳ. Tài liệu này thay thế hướng đọc DB/Tkinter cho bản log nổi kế tiếp; không tuyên bố tính năng đã hoàn thành và không nâng version phần mềm trong phiên chỉ viết tài liệu.

> **Điều chỉnh sau khi thấy cửa sổ thật (`0.7.1`, yêu cầu người dùng):** chiều ngang rút còn **1/3 workarea** (kẹp `460–720` logical px), chế độ thu gọn còn **4 dòng** thay vì 5, mỗi record **một dòng `22` logical px**, chữ nhỏ hơn (`10–11px`). Mọi chỗ còn ghi “5/15” hoặc “dòng 30–34 px” bên dưới là thông số thiết kế ban đầu đã bị điều chỉnh bởi quyết định này; bản chạy thật dùng 4/15 và 22 px.

## 1. Mục tiêu và quyết định đã chốt

- Cửa sổ nổi Windows bằng **Rust + Slint**, giao diện tối giản, **không có thanh tiêu đề hệ điều hành**.
- Chỉ xem log request đã xử lý xong. Không thêm trạng thái request bắt đầu/đang chạy, tiến độ attempt hay token streaming.
- NH Router tính và chuẩn hóa dữ liệu, hoàn tất ghi DB, sau commit thành công mới phát SSE chứa đủ dữ liệu hiển thị. Subscriber nhận rồi vẽ ngay, không gọi API lấy lại bảng cho mỗi sự kiện.
- Cửa sổ Rust không đọc SQLite, không chạy Python để lấy log, không polling API log. Python vẫn là backend/router và có thể là launcher từ CLI/tray.
- Giữ ba tab **Req / Prompt / Session**, chế độ **5 / 15 dòng**, **Always on top** mặc định bật.
- Hiển thị token/cache/chi phí và **bộ đếm req/sess hoặc req/prompt theo cấu hình giới hạn đang áp dụng cho leg**. Router cung cấp số đếm và scope; Rust không suy ra bằng số sự kiện đã nhận.
- Tạm thời **ngoài phạm vi**: thiết kế mất kết nối, replay/bù sự kiện, nút Sync và cơ chế đồng bộ lịch sử. Không tự thêm các tính năng này trong session triển khai.
- Chỉ metadata, không prompt/body/response content/secret. Không thay đổi routing, payload upstream, cache prefix hay chính sách retry/key/leg.

## 2. Baseline đã kiểm tra và phần cần thay

| Điểm hiện có | Nguồn | Thay đổi cần làm |
|---|---|---|
| `request_logged` được nối từ proxy vào hub | `app/atoms/L4b_http/http_proxy/atom.py:96` | Giữ điểm tích hợp; mở rộng dữ liệu sau commit |
| Writer phát callback sau transaction commit | `app/atoms/L1_persistence/sqlite_log_writer/atom.py:141` | Chuẩn bị bundle hiển thị nhất quán trước broadcast |
| Payload whitelist 20 trường, thiếu timestamp/token/cache/limit_usage | `app/atoms/L1_persistence/logs_filter_spec/atom.py:29` | Bổ sung hợp đồng đầy đủ, không serialize tùy tiện toàn bộ object nội bộ |
| Fallback flusher có thể notify khi ghi best-effort thất bại | `app/atoms/L3_protocol_bridge/stream_log_flusher/atom.py:136` | Sự kiện bundle mới chỉ phát khi commit thành công; không gắn nhãn đã lưu cho bản ghi chưa commit |
| Hub in-memory, queue giới hạn, keepalive | `app/atoms/L3_protocol_bridge/sse_event_hub/atom.py:57` | Tái sử dụng transport hiện có; không mở rộng bài toán replay |
| Xin ticket và mở stream SSE | `app/atoms/L4b_http/http_health_sse/atom.py:54` | Tái sử dụng xác thực hiện có |
| Web Logs dùng event để gọi lại API | `ui/src/screens/screen-logs.ts:686` | Cung cấp bundle dùng trực tiếp; xem phạm vi Web UI tại mục 8 |
| Cửa sổ Tkinter đọc DB | `app/atoms/L4a_cli/cli_flying_logs/atom.py:91` | Launcher chuyển sang executable Rust; đường live không dùng adapter này |

Baseline chi tiết và bằng chứng nghiệm thu 0.7.0: [FLYING-LOGS-SPEC.md](FLYING-LOGS-SPEC.md). Không ghi đè hay diễn giải lại các kết quả kiểm thử cũ thành kết quả của bản Rust.

## 3. Luồng dữ liệu

```text
Request xử lý xong
    → chuẩn hóa request metadata và ghi request/attempt/diagnostic/session
    → COMMIT thành công
    → tạo read model đầy đủ của request + prompt + session liên quan
    → broadcast request_logged qua SSE
    → Rust/Web subscriber upsert bản ghi và render
```

- “Tương đương API” là tương đương **các bản ghi hiển thị** trên Requests/Turns/Sessions, gồm số tổng hợp và `limit_usage`; không phải toàn bộ response phân trang/facets/summary của mọi bộ lọc có thể có.
- Backend được phép dùng truy vấn DB nội bộ sau commit để dựng read model. Yêu cầu không truy vấn DB áp dụng cho cửa sổ/subscriber; không cấm backend đọc dữ liệu đã lưu để bảo đảm đúng như API.
- Dùng chung logic serializer/enricher/aggregation với API. Không viết bộ tính thứ hai khác nghĩa chỉ phục vụ SSE.
- Chỉ dựng một bundle cho request commit rồi fan-out; không thực hiện cùng một truy vấn riêng cho từng subscriber.
- Bundle phải là snapshot nhất quán của các bản ghi liên quan. Với group commit, cho phép aggregate bao gồm các request cùng batch đã commit; phải ghi rõ revision và kiểm thử không làm số tổng bị lùi khi nhiều request hoàn tất đồng thời.
- Broadcast không await thao tác mạng của subscriber. Không kéo render/network của cửa sổ vào đường xử lý request.
- Không đổi ngữ nghĩa API lịch sử hoặc phá consumer cũ chỉ đọc các field top-level.

## 4. Hợp đồng SSE dự kiến v1

Giữ tên event `request_logged`. Giữ các khóa top-level hiện có để tương thích, thêm `schema_version`, `published_at`, `request`, `prompt`, `session`. Tên chính xác của field mới phải được đóng băng bằng contract test trước implementation.

| Trường | Nội dung |
|---|---|
| `schema_version` | `1`, version của wire schema, độc lập version phần mềm |
| `published_at` | Thời điểm phát UTC; khác thời điểm request |
| Các khóa top-level cũ | Giữ nguyên ý nghĩa và kiểu của 20 trường cũ |
| `request` | Một request row đầy đủ theo read model API, đã redaction và whitelist |
| `prompt` | Snapshot lượt prompt bị tác động, khóa `(session_id, turn_id)`; `null` nếu không có nhóm hợp lệ |
| `session` | Snapshot session bị tác động, khóa `session_id`; `null` nếu không có nhóm hợp lệ |

Mỗi object mới có revision/số thứ tự snapshot do backend cấp để subscriber không ghi đè bản mới bằng bản cũ. Đây là thứ tự cập nhật trong kết nối live, không phải hợp đồng replay.

### 4.1. Request row

Tối thiểu gồm:

- Identity/correlation: `id`, `request_id`, `trace_id`, `session_id`, `turn_id`, nguồn session/turn và revision.
- Thời gian: timestamp request theo cùng nghĩa API; thời điểm hoàn tất nếu backend có trường riêng. Client chuyển sang giờ địa phương khi hiển thị.
- Client/provider/leg/model: ID và nhãn hiển thị cần thiết; request type, protocol nguồn/đích, path summary, config version.
- Kết quả: HTTP status, outcome, error class, thông báo lỗi ngắn đã redaction khi cần, warning/drift counts.
- Usage: input/output/cached/cache-write/reasoning/total tokens, cache percentage hoặc đủ số để định dạng, billing certainty.
- Tiền: cost và các giá trị đối chiếu đang hiển thị trên Web UI nếu có; giữ đơn vị VND như API.
- Latency và mảng `limit_usage` đầy đủ.
- Backend cấp thông tin counter chính phù hợp cấu hình leg, nếu thứ tự `limit_usage` chung không đủ xác định counter cần hiển thị. Không để Rust phải tải catalog leg/provider/key.

Không bắt buộc mang toàn bộ attempt trace, wire trace hoặc diagnostic detail vào từng event. “Đủ hiển thị” không có nghĩa đẩy nội dung không dùng hoặc dữ liệu nhạy cảm.

### 4.2. Prompt và Session row

- Có trường hiển thị tương đương row API tương ứng: identity, thời gian đầu/cuối, client, các model/leg/provider liên quan, request count, token/cache, chi phí, tổng warning/drift/kết quả và `limit_usage`.
- Session có thêm turn count; Prompt là lượt `turn`, không phải nội dung prompt.
- Là **snapshot tổng hợp từ backend**, không phải delta `+1` để client tự cộng.
- Tổng phản ánh dữ liệu đã có ở backend, kể cả request trước lúc mở cửa sổ. Cửa sổ chỉ bắt đầu biết một nhóm khi nhận sự kiện mới của nhóm đó; không tự tải danh sách lịch sử lúc mở.
- Request count tổng hợp và `limit_usage.used` là hai chỉ số khác nhau: tổng số request có thể gồm lỗi, còn limit counter theo chính sách hiện hành chỉ tính `2xx` và các quy tắc bù đã có.

## 5. Bộ đếm req/sess và req/prompt

Đây là **tiến độ giới hạn theo cấu hình**, không phải số request chia cho số session/prompt.

Nguồn sự thật: [TURN-LIMIT-SPEC.md §4.1](../backend/TURN-LIMIT-SPEC.md#41-hợp-đồng-telemetry-limit_usage-trên-logs--dashboard-v051), `repo_logs_limit_usage` và cấu hình `turn_limit_scope`, `max_requests_per_turn`, `allow_requests_per_turn` của các cấp đang áp dụng.

- `scope="session"` → nhãn `req/sess`, ví dụ **81/104 req/sess**.
- `scope="turn"` → nhãn `req/prompt`, ví dụ **7/18 req/prompt**. Trong wire schema vẫn dùng `turn` như backend hiện có.
- Mẫu số chính là `allow` (ngưỡng router), không tự đổi thành `max`. Nếu `max > allow`, tooltip/footer ghi rõ `ngưỡng 18 · tối đa 20`.
- Dòng Req ưu tiên entry cấp leg đúng `leg_id` đang hiển thị nếu có cấu hình; nếu không có ngưỡng leg, dùng entry giới hạn thực sự áp dụng theo thứ tự chính sách/API và ghi rõ cấp Provider/Leg/Key trong tooltip/footer. Không giả định cấu hình provider/key có cùng scope với leg.
- Nếu có nhiều cấp/scope, giữ toàn bộ `limit_usage`; pill chính kèm `+N` và chi tiết hiển thị các entry còn lại. Không gộp các counter khác cấp thành một số.
- Prompt/Session dùng entry và thứ tự backend cung cấp theo read model của nhóm; không tự chọn một leg tùy ý trong nhóm nhiều leg.
- Không có cấu hình giới hạn → hiển thị `—`; không bịa mẫu số hoặc tự coi tổng request là limit usage.
- Dùng nguyên số `used` từ backend: chỉ `2xx` làm tăng, xử lý nguồn fallback/reactive exhaustion/`prior_session_turns` theo chính sách hiện có. Không thay đổi logic giới hạn trong session làm UI.
- Màu trung tính dưới 70%; cảnh báo từ 70% đến dưới ngưỡng; lỗi khi `used >= allow` hoặc `exceeded=true`, tương thích Web UI hiện tại. Luôn có chữ/số, không chỉ phân biệt bằng màu.
- Counter phải cập nhật đúng ngay từ event đầu tiên của một session đang tồn tại; không bắt đầu đếm lại từ 0 khi mở cửa sổ.

## 6. Giao diện Rust + Slint

### 6.1. Cửa sổ không thanh tiêu đề

- Frameless: không title bar Windows, không dựng thêm một thanh tiêu đề lớn giả lập bên trong.
- Một hàng điều khiển gọn: `Req | Prompt | Session` bên trái; `5/15`, ghim topmost và đóng bên phải. Vùng trống trên hàng này cho phép kéo cửa sổ; vùng nút không kéo.
- Có nút đóng rõ ràng, tooltip, focus bàn phím; Escape và Alt+F4 đóng được. Không phụ thuộc vào nút đóng hệ điều hành đã bị bỏ.
- Always on top bật mặc định; tắt chỉ bỏ topmost, không đổi dữ liệu. Có native window name cho accessibility/danh sách cửa sổ dù không vẽ title bar.
- Mặc định góc phải trong workarea, chừa 12 logical px với cạnh màn hình/taskbar. Thu/mở giữ cạnh dưới, mở lên trên. Cho kéo và thay đổi chiều rộng trong giới hạn workarea.
- Kích thước theo logical pixels, xử lý DPI và nhiều màn hình; không chồng taskbar. Trên workarea thấp, danh sách cuộn, controls luôn truy cập được.

### 6.2. Nội dung và hình thức

- Nền phẳng; viền mảnh, không card cho từng dòng, không animation liên tục, không blur/acrylic bắt buộc.
- Segoe UI hoặc font hệ thống tương đương, số có độ rộng ổn định; chữ dễ đọc ở DPI 100/125/150/200%. Theme theo hệ thống, màu tương thích Web UI qua palette Slint tập trung.
- Dòng cao mục tiêu 30–34 logical px; header controls khoảng 32 px. Đây là thông số thiết kế ban đầu, không hy sinh khả năng đọc để đạt số px.
- Cột ưu tiên: **Giờ · Client/Leg/Model · In/Out · Cache · Chi phí · req/sess hoặc req/prompt**. Status dùng chấm/vạch nhỏ kèm text/tooltip, không tô nền đậm cả dòng.
- Ba tab dùng cùng ngôn ngữ hiển thị; Prompt/Session bổ sung request count/turn count phù hợp. Chi tiết ID đầy đủ, latency, max/allow và các limit cấp khác có ở footer khi chọn dòng hoặc tooltip.
- Model/client dài ellipsis, không làm xô cột số. Khi hẹp, đưa thông tin phụ xuống footer; counter, token/cache, chi phí vẫn có đường truy cập rõ ràng.
- 5 dòng khi thu gọn; 15 dòng khi mở rộng. Thiếu dữ liệu giữ khoảng trống, không đưa dữ liệu demo vào bản chạy thật.
- Tab và limit chỉ thay view RAM, không gọi API, không subscribe lại chỉ vì đổi tab.
- Mở cửa sổ chưa có event: `Đang chờ request mới`. Không dựng trạng thái request đang chạy.
- Hiển thị version executable và schema ở footer/chi tiết gọn để phân biệt bản build.

### 6.3. Giữ dữ liệu và render

- Request upsert theo `request_id`; Prompt theo `(session_id, turn_id)`; Session theo `session_id`.
- RAM model giới hạn mặc định 15 bản ghi mới nhất mỗi tab; bỏ bản cũ khi vượt giới hạn. Nhận lại aggregate cùng ID thì thay snapshot, không cộng dồn và không thêm dòng trùng.
- Sort theo thời gian của read model, tie-break bằng revision/ID ổn định. Chuyển tab không mất dữ liệu hai tab còn lại.
- Network chạy ngoài UI thread, chỉ chuyển dữ liệu đã parse sang Slint event loop. Có bounded queue/coalesce để burst không treo UI.
- Chỉ repaint khi dữ liệu hoặc tương tác thay đổi; không timer render liên tục. Không dùng WebView/Electron, không nhúng Python runtime vào executable Rust.
- Chọn phiên bản Slint/renderer sau khi kiểm tra toolchain, giấy phép phân phối và đo bản mẫu. Không tuyên bố Slint/Rust mặc nhiên nhẹ hơn khi chưa đo.

## 7. CLI/tray và đóng gói

- Giữ `nhctl flying-logs` và menu tray là đường mở chính, executable Rust chạy không bật console.
- Launcher xác định URL router đang quản lý và chuyển cấu hình kết nối cần thiết. Không truyền secret qua command-line công khai; dùng cơ chế truyền kín phù hợp khi có admin token.
- Tái sử dụng `POST /api/sse/ticket` → `GET /api/events?ticket=...`; không mở endpoint anonymous để né xác thực.
- Singleton theo instance router/endpoint. Tray đóng child do chính nó mở khi thoát; executable mở riêng có vòng đời riêng.
- Tham số `--db` cũ không được khiến bản Rust mở SQLite. Session triển khai phải chọn và ghi rõ cách tương thích/deprecation dựa trên launcher hiện có, không âm thầm coi DB path là URL.
- Đề xuất scope source Rust riêng `desktop/flying-logs/`; build release tạo executable và tài liệu build/copy artifact rõ ràng. Đây là layout triển khai đề xuất, chưa có source Rust tại thời điểm viết spec.

## 8. Phạm vi Web UI

Mục tiêu chung là cùng bundle đủ dữ liệu cho Web UI và Rust; session triển khai được phép sửa nhánh live của Web UI để dùng bundle khi đã đủ hợp đồng.

- Live ở trang mới nhất/sort thời gian mặc định: nhận bundle thì upsert Request/Prompt/Session tại chỗ, không gọi API tải lại bảng cho từng event.
- Tải lịch sử ban đầu, phân trang, tìm kiếm/lọc và các dashboard summary/facets không nằm trong payload row vẫn có thể dùng API. Không tuyên bố một row event thay thế mọi response truy vấn toàn bảng.
- Giữ hành vi pause/new-rows badge, user/client scope và nhóm mở rộng. Không tự chèn row sai bộ lọc hoặc rò dữ liệu giữa workspace người dùng.
- Với view/filter không thể cập nhật chính xác từ bundle, giữ hành vi hiện có và ghi rõ giới hạn; không tự bịa total/summary. Nếu muốn loại bỏ mọi reload cho mọi bộ lọc, đó là scope riêng cần thiết kế thêm, không phải điều kiện hoàn thành cửa sổ Rust.
- Nếu chưa sửa Web UI trong milestone đầu, phải ghi là chưa chuyển consumer Web UI; không báo đã hoàn tất phần đó chỉ vì backend phát bundle và Rust dùng được.

## 9. Kế hoạch triển khai cho session mới

1. Đọc hướng dẫn repo, baseline và spec này; kiểm tra HEAD/dirty files. Working tree tại lúc bàn giao có nhiều thay đổi 0.7.0 chưa commit, phải bảo toàn.
2. Chốt schema v1 bằng test contract trên DB tạm: request + prompt + session + counter parity với API. Không sửa UI/Rust trước khi data contract rõ ràng.
3. Thực hiện backend theo micro-atom/TDD và giới hạn kiến trúc hiện hành. Đảm bảo chỉ broadcast sau commit, dùng read model chung, kiểm thử nhiều request cùng group commit.
4. Tạo Rust/Slint executable với fixture SSE trước, sau đó nối server thật. Hoàn thiện frameless/drag/topmost/5–15 và counter.
5. Tích hợp CLI/tray và build artifact. Chuyển Web UI live consumer trong scope đã mô tả, hoặc báo rõ milestone chưa bao gồm nó.
6. Chạy kiểm thử phù hợp, đo tài nguyên, nghiệm thu cửa sổ thật. Khi sửa code phải bump version đồng bộ, rebuild Web artifact theo quy định repo; không tái sử dụng kết quả 0.7.0 làm bằng chứng mới.

## 10. Tiêu chí nghiệm thu

- DB tạm: bundle chỉ được phát sau commit thành công; lỗi persist không phát event bundle mang nghĩa đã lưu.
- Contract parity: request/prompt/session và limit_usage bằng read model API tương ứng trên cùng snapshot dữ liệu. Có test cost/token/cache, aggregate nhiều request và nhiều leg.
- Counter: `turn` và `session`, leg/provider/key khác scope, không giới hạn, allow khác max, reactive exceeded, fallback source, session có prior history; đúng ngay từ event đầu tiên.
- Subscriber dựng đủ 3 tab từ SSE, không gọi GET API log, không mở DB; chuyển tab/5–15 không phát truy vấn.
- Snapshot update không cộng trùng, không lùi revision khi group commit/burst; số liệu vẫn đúng khi một session đã tồn tại trước lúc mở cửa sổ.
- Cửa sổ thật không title bar; kéo được; nút đóng/Escape/Alt+F4, topmost và mở lại từ tray hoạt động.
- 5/15 dòng nằm trong workarea, giữ cạnh dưới khi mở rộng, kiểm tra DPI và ít nhất cấu hình màn hình đang có; trường hợp chưa có thiết bị phải ghi rõ chưa verify.
- Không leak prompt/body/response content/token xác thực/secret; nhãn và lỗi cũng phải qua redaction/whitelist.
- Đo release executable so với baseline Python/Tkinter trên cùng máy: thời gian mở đến render, private memory/working set, CPU idle 60 giây và burst mô phỏng. Ghi phiên bản renderer, số lượng dòng và dữ liệu đo; không áp con số tiết kiệm chưa có bằng chứng.
- Backend targeted tests + architecture guard + design spec; Rust unit/contract/build release; nếu sửa Web UI thì Vitest/build và kiểm tra consumer phù hợp. Dùng dữ liệu tạm, không ghi DB live để test.

## 11. Trạng thái bàn giao

- Đã chốt sản phẩm/kiến trúc như mục 1 và bổ sung frameless + counter tại mục 5–6.
- **`0.7.1` đã triển khai:** atom `L1_persistence/repo_logs_live` (bundle schema v1 sau commit, dùng read model chung của API), `L4a_cli/cli_flying_native` (launcher stdin kín), executable Rust/Slint `desktop/flying-logs` (release `nh-flying-logs.exe`), CLI/tray mở executable, benchmark so với Tk trên cùng máy. Xem [FLYING-LOGS-LIVE-RUST-VERIFICATION](FLYING-LOGS-LIVE-RUST-VERIFICATION.md).
- **Chưa chuyển consumer Web UI** sang bundle live trong milestone này (quyết định có chủ ý; Web UI vẫn dùng GET API như cũ).
- Chưa thiết kế mất kết nối/replay/Sync theo yêu cầu người dùng; cửa sổ dừng ở trạng thái “Luồng đã kết thúc” khi stream đóng.
- Ô nhập liệu/bàn phím và AT traversal, DPI 125/150/200%, nhiều màn hình có origin âm, và workarea thấp mới verify bằng unit test hình học — chưa đo trên thiết bị thật (xem mục “Chưa verify” của hồ sơ kiểm chứng).
