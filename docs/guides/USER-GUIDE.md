# Hướng Dẫn Sử Dụng `nh-router` (User Guide)

## Điều phối dây cho Client từ 0.9.0

1. Tạo các dây trong **Studio**, rồi mở **Clients** và gán dây mặc định cho từng loại request cần dùng. Ví dụ `TEXT_TOOL` dùng dây **Chuẩn**.
2. Bấm **Điều phối** tại hàng client, chọn loại request rồi **Thêm quy tắc**. Chọn dây **Đêm**, thêm khung giờ `22:00` đến `06:00`, độ lệch UTC `7`. Lịch lặp hằng ngày và hỗ trợ qua nửa đêm.
3. Để chủ động đổi dây ngay trong ứng dụng, thêm quy tắc trỏ tới dây **Cao cấp**, nhập model alias `route-premium`. Giữ nguyên provider, base URL và API key trong ứng dụng; chọn hoặc nhập `route-premium` vào ô model để request dùng dây Cao cấp. `/v1/models`, `/v1beta/models` (cùng trailing slash Gemini) xác thực Client rồi lấy catalog upstream từ provider/key khả dụng trong các dây mặc định và policy hợp lệ của Client, gồm dây con; khử trùng nguồn/ID và giữ aliases đang bật. Không fallback model leg toàn cục. Các nguồn chạy độc lập đồng thời trong deadline tổng 30 giây; bỏ nguồn offline/network/HTTP/parse/decrypt lỗi hoặc chưa hoàn thành khi hết hạn, giữ kết quả khỏe đã xong theo thứ tự nguồn rồi nối aliases. Tất cả nguồn lỗi vẫn HTTP 200 aliases/empty; chỉ lỗi nội bộ bất ngờ giữ safe 502, không source 502/504. GET listing độc lập với slot POST inference/probe; auth, inference/cache/config/runtime giữ nguyên. ID upstream không tự tạo routing leg; model inference vẫn theo leg đã cấu hình. Native CloudCode giữ virtual catalog riêng chưa Client-scoped (chỉ audit code, chưa live/OAuth/devices). Xem [hợp đồng discovery](../backend/CLIENT-ROUTE-POLICY.md#model-discovery-theo-client-0946).
4. Bấm **Lưu vào bản nháp**, xem thay đổi và mô phỏng trong Studio, sau đó bấm **Áp dụng** ở Clients. Chưa áp dụng thì Router vẫn dùng cấu hình hiện hành. **Hủy** bỏ phần đang sửa trong hộp thoại.

Router xét alias trước, rồi lịch, cuối cùng dây mặc định. Với ví dụ trên, `route-premium` chọn dây Cao cấp vào mọi giờ; model khác dùng dây Đêm trong `22:00–06:00`, còn lại dùng Chuẩn. Alias và giờ trong cùng một quy tắc là hai cách chọn độc lập. Khi nhiều lịch khớp, số **Độ ưu tiên** lớn được xét trước; cùng số giữ thứ tự quy tắc.

Thay đổi chỉ áp dụng khi nhận request mới. Chuyển dây có thể đổi provider/model và giảm prompt cache; việc tiếp tục lịch sử Responses vẫn phải qua các kiểm tra issuer hiện hữu. Xem [hợp đồng Điều phối Client](../backend/CLIENT-ROUTE-POLICY.md) để biết giới hạn giờ, xóa quy tắc và hoàn tác.

## Bảo vệ phiên cho từng Client từ 0.8.11

1. Mở **Clients** và bấm trạng thái trong cột **Bảo vệ phiên** bên cạnh đúng ứng dụng. Kiểm tra tên và nguồn cấu hình. Mọi người dùng giao diện cùng quản lý một Client sẽ dùng chung thiết lập này.
2. Chọn **Bật riêng** để đặt ngân sách thời gian. Router có thể chuyển sang nhà cung cấp khác khi tuyến chính phản hồi chậm. Nếu chưa biết thời gian chờ của ứng dụng, để trống ô đầu tiên. Nếu ứng dụng chờ 300 giây, có thể chọn mẫu **300 giây** rồi điều chỉnh.
3. Đọc phần dự kiến. Với mẫu 300 giây, tuyến chính có 210 giây, nhà cung cấp dự phòng có 75 giây và 15 giây dành cho truyền tải. Các mốc chỉ mang tính dự kiến. Nếu không có tuyến độc lập đủ điều kiện, Router không thể dùng phần dự phòng như hình.
4. Mở **Nâng cao** khi cần giới hạn thời gian nhận tiêu đề HTTP, thời gian im lặng sau nội dung, tổng thời gian và số lần gửi. Chỉ bật **Heartbeat SSE** nếu ứng dụng chấp nhận dòng chú thích `: keepalive`. Heartbeat mặc định tắt, không kéo dài thời hạn và không bật chế độ lưu đệm luồng.
5. Chọn **Lưu**, kiểm tra trạng thái trên bảng rồi mở lại để đối chiếu. Nếu có xung đột, ghi lại thay đổi muốn giữ trước khi bấm **Tải lại**. Nếu chưa đồng bộ, lưu lại sau khi khắc phục lỗi. **Hủy** đóng biểu mẫu mà không ghi.
6. Trong **Logs**, mở chi tiết request để xem kết quả phục hồi, thời gian, số lần thử lại và heartbeat khi có dữ liệu. Dấu `—` nghĩa là chưa có số liệu.
7. Chọn **Tắt riêng → Lưu** để bỏ thông số riêng và ngừng dùng cờ đệm Provider cho client này. Nếu hồ sơ cũ đã tắt, chọn **Tắt đệm cũ cho client này → Lưu**. **Khôi phục kế thừa → Lưu** xóa cấu hình riêng và có thể bật lại bảo vệ phiên hoặc đệm theo môi trường và Provider. Quy tắc quản trị khớp vẫn được ưu tiên trong cả hai trường hợp.

### Chọn cách trả kết quả stream

- Trong **Bật riêng**, hồ sơ mới mặc định **Trực tiếp**. Chọn **Giữ đến khi hoàn tất** để chỉ nhận kết quả hoàn chỉnh. Chọn **Tất cả Provider** hoặc **Chọn Provider** rồi đánh dấu ít nhất một mã. Router chốt cách trả theo tuyến đầu tiên đủ điều kiện và giữ nguyên khi chuyển tuyến. Mỗi lần gửi có thể phát sinh phí.
- Hồ sơ đang dùng **Cấu hình cũ** vẫn giữ cờ đệm khi bạn chỉ sửa thời gian. Nếu có nút **Xem trước chuyển đổi**, bấm để xem đề xuất giữ kết quả cho đúng các Provider đã bật cờ. Mở **Giới hạn từng tuyến** để so sánh thời hạn, lượt gửi, trần từng lần thử và cách xử lý `USER_INACTIVE`. Khi giới hạn chỉ có 2 lượt, thử lại cùng cặp có thể dùng hết lượt dự phòng. Chỉ bấm **Lưu** sau khi đối chiếu.
- Để hoàn tác, mở lại đúng client trong cùng thẻ trình duyệt, chọn **Hoàn tác lần lưu trước**, kiểm tra dự kiến rồi bấm **Lưu**. Biên nhận chỉ dùng được khi phiên bản cấu hình còn khớp. Nếu trình duyệt chặn lưu trữ, biên nhận mất khi tải lại trang. Hoàn tác khôi phục hồ sơ client theo danh mục hiện tại.

> Mở **Mở NH Logs** từ menu Tray hoặc chạy `nhctl flying-logs`. Cả hai mở bản NH Logs cài riêng tại `%APPDATA%\nh-logs\nh-logs.exe`. NH Logs dùng cấu hình riêng và vẫn chạy khi bạn thoát NH Router.

> **Cập nhật:** `2026-12-17` · **Đối tượng:** Người dùng cuối, kỹ sư dùng coding agents & quản trị viên Web UI.
>
> Từ 0.8.11, trang Providers chỉ hiển thị thông tin đệm cũ và liên kết đến Clients. Xem [hợp đồng stream](../backend/STREAM-RECOVERY.md) để biết thứ tự ưu tiên và giới hạn.

---

## 1. `nh-router` giúp ích gì cho bạn?

Thay vì phải chỉnh tay URL/API key trong từng ứng dụng AI mỗi khi một nhà cung cấp bị quá tải (`429`), lỗi mạng (`5xx`), hoặc tăng giá giờ cao điểm:
- Bạn trỏ **tất cả** coding agent của mình về một địa chỉ duy nhất của `nh-router` (ví dụ `http://127.0.0.1:8000`).
- `nh-router` tự động **biên dịch giao thức 4×4** (OpenAI Chat ↔ OpenAI Responses ↔ Anthropic Messages ↔ Gemini `v1beta`) qua thư viện `protocol-bridge`, chọn nhà cung cấp tốt nhất theo dây bạn cấu hình, xoay key/chuyển provider khi lỗi, và thống kê tiền thực trả + số tiền tiết kiệm được nhờ Prompt Cache theo đơn vị VNĐ.
- **Không cắt xén ngữ cảnh:** `nh-router` không can thiệp hay tóm tắt lén lịch sử hội thoại của agent.

---

## 2. Yêu cầu hệ thống & Khởi chạy nhanh

1. **Yêu cầu phần mềm:**
   - **Python `>= 3.11`**
   - Gói nội bộ `protocol-bridge` (`1.0.0` tại `<protocol-bridge>`)
   - Node.js `^22.12.0 || ^24.0.0 || >=26.0.0` (khuyến nghị Node 24 LTS; không hỗ trợ Node 23/25) để build Web UI từ source hoặc chạy unit test UI với Vite 7 / Vitest 5. `ui/dist/` không track trong Git: sau khi clone, chạy `npm --prefix ./ui install` và `npm --prefix ./ui run build`. Máy chỉ phục vụ artifact đã build không cần Node.js.
2. **Cài đặt phụ thuộc:**
   ```powershell
   pip install -e <protocol-bridge>
   pip install -e .
   # Hoặc kèm giao diện khay hệ thống (pystray + Pillow):
   pip install -e ".[tray]"
   ```
3. **Đặt khóa bảo mật AEAD** (dùng để mã hóa API keys và đồng bộ giải mã giữa CLI và Web UI):
   ```powershell
   # Sinh 1 khóa hợp lệ 1 lần duy nhất (lưu lại ở nơi an toàn, không commit lên Git):
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

   # Đặt biến môi trường trước khi chạy nhctl hoặc nhctl serve:
   $env:NH_ROUTER_SECRET_KEY = "<khoa-vua-sinh>"
   ```
4. **Khởi chạy máy chủ:**
   ```powershell
   cd .
   nhctl serve
   ```
   Hoặc khởi chạy qua **System Tray** (không cần giữ cửa sổ terminal, tự giữ khóa tại `data/.secret_key`):
   ```powershell
   nh-router-tray                  # hoặc: nhctl tray --open-browser
   # Hoặc double-click trực tiếp scripts/nh-router-tray.pyw trên Windows
   ```
   Mở trình duyệt tại **`http://127.0.0.1:8000`** để truy cập Web UI **Routing Studio**.

---

## 3. Kết nối Coding Agents vào `nh-router`

Trước tiên, hãy tạo (hoặc xem) Client và Token cho từng công cụ ở tab **Clients** trên Web UI (hoặc bằng lệnh `nhctl client add ...`). Mỗi Client có một token dạng `sk-client-...`.

| Công cụ / SDK | Endpoint `nh-router` sử dụng | Cấu hình trỏ về Local Router (`Port 8000`) |
|---|---|---|
| **Claude Code** | `POST /v1/messages` | `ANTHROPIC_BASE_URL=http://127.0.0.1:8000`<br>`ANTHROPIC_AUTH_TOKEN=sk-client-...` *(hoặc `ANTHROPIC_API_KEY`)* |
| **Cursor / Cline / Roo Code / OpenAI Chat SDK** | `POST /v1/chat/completions` | **Base URL:** `http://127.0.0.1:8000/v1`<br>**API Key:** `sk-client-...` |
| **Codex CLI / OpenAI Responses SDK** | `POST /v1/responses` | **Base URL:** `http://127.0.0.1:8000/v1`<br>**API Key:** `sk-client-...` |
| **Gemini CLI / Google GenAI (`v1beta`)** | `POST /v1beta/models/{model}:generateContent`<br>`POST /v1beta/models/{model}:streamGenerateContent` | **Base URL:** `http://127.0.0.1:8000`<br>**API Key:** `sk-client-...` *(gửi qua `x-goog-api-key` hoặc `Authorization: Bearer ...`)* |

> **Mẹo hay:** Bạn vẫn giữ nguyên dây định tuyến bất kể client gửi request chuẩn nào; `nh-router` tự dịch payload + SSE stream (kể cả suy luận `thinking` và gọi `tools`) sang định dạng upstream mà Leg đó hỗ trợ.

---

## 4. Hiểu nhanh mô hình Routing Studio (trong 2 phút)

1. **Request Type (4 loại đầu vào):** Mọi request vào được tự động phân loại thành `TEXT_TOOL` (chat + tool), `VISION` (chat có ảnh), `IMAGE` (tạo ảnh), hoặc `VIDEO` (tạo video).
2. **Leg (`Provider + Model`):** Một "chặng" xử lý thực tế (ví dụ `A-1` là OpenAI `gpt-5`, `B-1` là Anthropic `claude-opus`). Mỗi Leg chứa nhiều API key hoặc tài khoản OAuth. Một Leg có thể dùng chung trong nhiều Template.
3. **AND Gate (Cổng kiểm soát vào Leg):** Mỗi Leg khai báo điều kiện `Allow` / `Block` cho từng loại request, giới hạn `max_context` / `max_output`, và khung giờ giá (ví dụ `Block` khung giờ cao điểm). Request trượt bất kỳ điều kiện nào sẽ **nhảy êm sang Leg tiếp theo** mà không tính là lỗi.
4. **Kịch bản lỗi 6 lớp (Error Script)**. Khi gọi Leg gặp sự cố (`5xx`, `429`, `4xx`, `timeout`, `stream_error`, `key_exhausted`), thông thường Leg chạy kịch bản bạn đặt gồm `retry(n)`, `next_key`, `next_leg` hoặc `stop`. Để giữ nội dung đến khi hoàn tất, vào **Clients → Bảo vệ phiên → Bật riêng**. Luồng trực tiếp đã phát nội dung không thể thử lại. Codex OAuth và upstream non-stream chưa hỗ trợ đệm. Xem [hợp đồng](../backend/STREAM-RECOVERY.md).
5. **Template dây & Ma trận gán `(Client × Loại Request)`:** Mỗi Template là dây có thứ tự Leg / Hook / Sub-chain, duyệt từ trái sang phải trong Studio. Mỗi Client có 4 ô gán Template (ô `TEXT_TOOL` là bắt buộc).
6. **Quy trình sửa an toàn (`Nháp → Kiểm chứng → Mô phỏng → Lưu → Hoàn tác`):** Mọi thay đổi trên Routing Studio hoặc qua hộp lệnh `⌘K` / Agent CLI đều chạy trên **bản nháp** trước. Chỉ khi bạn bấm **Lưu (Commit)** thì dây chạy thật mới cập nhật, kèm lịch sử **Hoàn tác (Undo)** tức thì nếu cần quay lại phiên bản cũ.

Trong lane cần sửa, bấm **+ Hook**, chọn `override_ua` (đổi User-Agent), `set_headers` (đặt header), **Khóa thời gian** hoặc **Chặn khi cache hit thấp**. Hook luôn được thêm **cuối dây như Leg** và được chọn trong Inspector. Kéo thả hoặc dùng nút **trái/phải** để đổi vị trí. Nhấn Enter/Space khi focus ở nút di chuyển hoặc xóa để kích hoạt nút. Nếu focus ở thẻ, Enter/Space sẽ chọn thẻ.

Đặt **Chặn khi cache hit thấp** (`cache_hit_guard`) ngay trước leg cần theo dõi và để một leg dự phòng phía sau. Router bỏ qua leg nếu tỷ lệ theo tổng token dưới 30% trên 5 request hoặc dưới 40% trên 8 request. Các quy tắc tự đặt lại sau lần lượt 8 hoặc 10 request hợp lệ liên tiếp trên 50% từ cùng client trên dây này, kể cả qua leg dự phòng. [Ví dụ và trường hợp không có dự phòng](../backend/CACHE-HIT-GUARD.md).

Hook UA/header tác động **cộng dồn lên các leg phía sau**; hook sau ghi đè UA hoặc header cùng khóa, các header khác khóa vẫn được giữ. Ví dụ `Hook UA=A → Leg1 → Hook UA=B → Leg2`: Leg1 nhận UA=A, Leg2 nhận UA=B. Nếu hook đầu đặt `X-A: 1` và hook sau đặt `X-B: 2`, Leg2 nhận cả hai; không có bước reset tự động sau Leg1. Inspector nhắc rõ phạm vi này. Ghi chú **"Hook ở cuối template này"** chỉ nói về vị trí trong template đang sửa: khi chạy riêng template thì hook chưa có leg phía sau, nhưng khi dùng làm dây con, hook vẫn có thể tác động lên leg tiếp theo trong dây cha. Ví dụ `Con: Leg A → Hook X`, `Cha: [Con] → Leg B` thì Hook X áp dụng cho Leg B, không áp dụng cho Leg A. Chỉ di chuyển Hook X sang trái nếu muốn áp dụng thêm cho Leg A; không cần di chuyển chỉ vì nó ở cuối template con. Sau khi sắp xếp, kiểm chứng / mô phỏng / xem diff rồi Commit như các thay đổi dây khác.

---

**Khóa thời gian:** chọn Allow để leg kế tiếp được thử trong các khoảng giờ, ngoài giờ thì bỏ qua; chọn Block để đảo kết quả. Một hook chứa nhiều khoảng, mặc định **09:00–11:00 và 13:00–17:00, UTC+7**. Chỉnh từng mốc, UTC offset, thêm/xóa khoảng trong Inspector. Chỉ leg kế tiếp sau mở rộng dây con chịu khóa; leg fallback sau đó vẫn được xét bình thường. Đúng giờ kết thúc (11:00/17:00) đã tính là ngoài khoảng. Có thể đặt giờ qua nửa đêm, ví dụ 22:00–02:00. [Hợp đồng và ví dụ CLI](../backend/TIME-LOCK-HOOK-SPEC.md).

## 5. Khám phá 5 màn hình Web UI & Hộp lệnh `⌘K`

- **Dashboard:** Theo dõi tỷ lệ Cache Hit (`%`, số VNĐ tiết kiệm), chi phí thực trả so với giá không cache, biểu đồ lưu lượng/lỗi theo cửa sổ thời gian (`1H`, `24H`, `7D`, `30D`), thống kê theo Client/Provider/Top Legs và nút **Hoàn tác** phiên bản định tuyến gần nhất.
- **Routing Studio:** Thiết kế Template dây (thêm/gỡ/kéo-thả hoặc trái/phải để đổi thứ tự Leg / Hook / Sub-chain; `+ Hook` thêm cuối dây và mở Inspector), bật/tắt nhanh Leg, chỉnh AND Gate (`Allow`/`Block`) và Kịch bản lỗi 6 lớp ở Inspector, chạy **Mô phỏng** đường đi cho từng loại request, xem Diff và Lưu phiên bản mới.
- **Providers & Keys:** Khai báo nhà cung cấp (`OpenAI`, `Anthropic`, `Gemini`, `Other`), chạy **Probe** kiểm tra danh sách model & số dư ví, thêm nhiều API Key / tài khoản OAuth cho mỗi Leg, test kết nối từng key và mở xem key đầy đủ (mọi lần mở xem đều được ghi audit).
- **Clients:** Tạo/tắt/bật ứng dụng gọi router, copy nhanh Client Token, xoay token khi bị lộ, và gán nhanh Template cho 4 ô `TEXT_TOOL`, `VISION`, `IMAGE`, `VIDEO`. *(Không thể xóa Client đang bật hoặc Client nội bộ hệ thống.)*
- **Nhật ký (Logs):** Xem theo **Từng request** hoặc gộp theo **Lượt prompt (Turns)**, xem chuỗi đường đi từng chặng (`A-1 -> B-1`), chi tiết từng attempt (bị cổng chặn hay gọi upstream lỗi gì, tốn bao nhiêu VNĐ), gắn nhãn Tag và xuất CSV/JSONL/JSON.
- **Hộp lệnh `⌘K` (Command Palette):** Nhấn `Ctrl+K` (Windows/Linux) hoặc `⌘K` (macOS) ở bất kỳ trang nào để nhảy tab nhanh hoặc gõ yêu cầu bằng **tiếng Việt tự nhiên** (ví dụ: *"bỏ C-1 khỏi template Chuẩn"*, *"A-2 chặn text"*). AI chỉ dựng bản nháp + Diff + Mô phỏng để bạn tự kiểm tra và bấm **Commit**.

---

## 6. Tài liệu tiếp theo

- Cần điều khiển toàn bộ hệ thống bằng terminal / script / AI Agent? Xem [`CLI-GUIDE.md`](CLI-GUIDE.md).
- Cần cấu hình biến môi trường, khóa bảo mật và xử lý lỗi? Xem [`OPERATIONS.md`](OPERATIONS.md).
