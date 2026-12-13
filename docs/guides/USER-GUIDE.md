# Hướng Dẫn Sử Dụng `nh-router` (User Guide)

## Bảo vệ phiên cho từng Client từ 0.8.1

1. Mở **Clients** và bấm trạng thái trong cột **Bảo vệ phiên** bên cạnh đúng ứng dụng. Kiểm tra tên và nguồn cấu hình. Mọi người dùng giao diện cùng quản lý một Client sẽ dùng chung thiết lập này.
2. Chọn **Bật riêng** để đặt ngân sách thời gian. Router có thể chuyển sang nhà cung cấp khác khi tuyến chính phản hồi chậm. Nếu chưa biết thời gian chờ của ứng dụng, để trống ô đầu tiên. Nếu ứng dụng chờ 300 giây, có thể chọn mẫu **300 giây** rồi điều chỉnh.
3. Đọc phần dự kiến. Với mẫu 300 giây, tuyến chính có 210 giây, nhà cung cấp dự phòng có 75 giây và 15 giây dành cho truyền tải. Các mốc chỉ mang tính dự kiến. Nếu không có tuyến độc lập đủ điều kiện, Router không thể dùng phần dự phòng như hình.
4. Mở **Nâng cao** khi cần giới hạn thời gian nhận tiêu đề HTTP, thời gian im lặng sau nội dung, tổng thời gian và số lần gửi. Chỉ bật **Heartbeat SSE** nếu ứng dụng chấp nhận dòng chú thích `: keepalive`. Heartbeat mặc định tắt, không kéo dài thời hạn và không bật chế độ lưu đệm luồng.
5. Chọn **Lưu**, kiểm tra trạng thái trên bảng rồi mở lại để đối chiếu. Nếu có xung đột, ghi lại thay đổi muốn giữ trước khi bấm **Tải lại**. Nếu chưa đồng bộ, lưu lại sau khi khắc phục lỗi. **Hủy** đóng biểu mẫu mà không ghi.
6. Trong **Logs**, mở chi tiết request để xem kết quả phục hồi, thời gian, số lần thử lại và heartbeat khi có dữ liệu. Dấu `—` nghĩa là chưa có số liệu.
7. Để tắt ngay cho request mới, chọn **Tắt riêng → Lưu**. Thao tác này bỏ các thông số riêng. Để quay lại cấu hình môi trường, chọn **Khôi phục kế thừa → Lưu**. Kế thừa có thể bật hoặc tắt. Nếu muốn quay lại một bộ thông số riêng cũ, nhập lại các giá trị đã ghi trước khi thay đổi.

> Từ 0.7.16, nhấp chuột phải vào biểu tượng NH Router ở khay hệ thống và chọn **Mở NH Logs**. Windows chạy bản phát hành tại `%APPDATA%\nh-logs\nh-logs.exe`. NH Logs dùng cấu hình riêng và vẫn chạy khi bạn thoát NH Router.

> **Cập nhật:** `2026-12-11` · **Đối tượng:** Người dùng cuối, kỹ sư dùng coding agents & quản trị viên Web UI.
>
> **Hướng dẫn phiên bản 0.7.15:** Provider-level buffered recovery opt-in có trong Providers UI, `nhctl provider` và API; mặc định tắt. Kiểm tra [STREAM-RECOVERY](../backend/STREAM-RECOVERY.md) để biết precedence, budget, không hỗ trợ và rollout/drain.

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
   - Gói nội bộ `protocol-bridge` (`1.0.0` tại `D:\Code\protocol-bridge`)
   - Node.js `^22.12.0 || ^24.0.0 || >=26.0.0` (khuyến nghị Node 24 LTS; không hỗ trợ Node 23/25) để build Web UI từ source hoặc chạy unit test UI với Vite 7 / Vitest 5. `ui/dist/` không track trong Git: sau khi clone, chạy `npm --prefix D:/Code/nh-router/ui install` và `npm --prefix D:/Code/nh-router/ui run build`. Máy chỉ phục vụ artifact đã build không cần Node.js.
2. **Cài đặt phụ thuộc:**
   ```powershell
   pip install -e D:\Code\protocol-bridge
   pip install -e d:\Code\nh-router
   # Hoặc kèm giao diện khay hệ thống (pystray + Pillow):
   pip install -e "d:\Code\nh-router[tray]"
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
   cd d:\Code\nh-router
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
4. **Kịch bản lỗi 6 lớp (Error Script):** Khi đã gọi tới Leg mà gặp sự cố (`5xx`, `429`, `4xx`, `timeout`, `stream_error`, `key_exhausted`), thông thường Leg chạy kịch bản bạn đặt: `retry(n)` → `next_key` → `next_leg` → hoặc `stop`. **Ngoại lệ buffered recovery opt-in:** router có thể giữ nội dung mỗi attempt đến completion rồi thử lại lỗi transient đủ điều kiện trước khi phát output. Bật từ `Providers → Chỉnh sửa provider → Phục hồi stream bằng bộ đệm` (mặc định tắt), hoặc policy quản trị `NH_STREAM_RECOVERY_POLICIES`. Theo provider dùng 8 MiB, deadline 120 giây và tối đa một dispatch thêm nếu không có policy khớp. Auth/quota/policy/invalid-request dừng; live đã phát nội dung không retry/nối response. Bật có thể làm tăng rõ thời gian chờ nội dung đầu tiên và chi phí retry; các trường hợp Codex OAuth và upstream non-stream chưa hỗ trợ. Xem [cấu hình, giới hạn và precedence](../backend/STREAM-RECOVERY.md).
5. **Template dây & Ma trận gán `(Client × Loại Request)`:** Mỗi Template là dây có thứ tự Leg / Hook / Sub-chain, duyệt từ trái sang phải trong Studio. Mỗi Client có 4 ô gán Template (ô `TEXT_TOOL` là bắt buộc).
6. **Quy trình sửa an toàn (`Nháp → Kiểm chứng → Mô phỏng → Lưu → Hoàn tác`):** Mọi thay đổi trên Routing Studio hoặc qua hộp lệnh `⌘K` / Agent CLI đều chạy trên **bản nháp** trước. Chỉ khi bạn bấm **Lưu (Commit)** thì dây chạy thật mới cập nhật, kèm lịch sử **Hoàn tác (Undo)** tức thì nếu cần quay lại phiên bản cũ.

**Thêm và đặt vị trí Hook (0.7.13, cập nhật 2026-12-07):** Trong lane cần sửa, bấm **+ Hook**, chọn `override_ua` (đổi User-Agent), `set_headers` (đặt header) hoặc **Khóa thời gian** (`time_lock`). Hook luôn được thêm **cuối dây như Leg**, bất kể bạn đang chọn node nào; Inspector tự chọn hook mới để chỉnh giá trị. Kéo thả hoặc dùng nút **trái/phải** để đưa hook qua Leg / Hook / Sub-chain đến vị trí cần áp dụng. Bàn phím: focus nút di chuyển/xóa rồi Enter/Space để kích hoạt nút; Enter/Space khi focus chính thẻ chọn thẻ đó.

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
