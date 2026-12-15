<p align="center">
  <img src="assets/logo/nh-router-logo.svg" alt="NH Router Logo" width="84" height="84" />
</p>

# nh-router

**Phiên bản hiện tại `0.8.25` (2026-12-15).** Trang Logs áp dụng payload SSE `request_logged` trực tiếp, không tải lại API sau mỗi request; API chỉ dùng để resync và đối soát định kỳ. [Ghi chú phát hành](CHANGELOG.md#0825--2026-12-15).

**Bản trước `0.8.24` (2026-12-15).** SSE Responses trước commit có mã `session_turn_limit_exceeded` giữ đúng phạm vi lượt/phiên và chuyển sang leg dự phòng theo chính sách hiện có; không phạt key. [Ghi chú phát hành](CHANGELOG.md#0824--2026-12-15).

**Bản trước `0.8.23` (2026-12-15).** HTTP 403 với mã hết quota subscription rõ ràng chuyển provider dự phòng, lưu hạn reset và không phạt key. [Ghi chú phát hành](CHANGELOG.md#0823--2026-12-15).

**Bản trước `0.8.22` (2026-12-15).** Provider gói đăng ký hết hạn mức giữa request thì router bỏ qua các leg anh em của chính provider đó, không thử key kế tiếp và không phạt key. [Ghi chú phát hành](CHANGELOG.md#0822--2026-12-15).

**Bản trước `0.8.21` (2026-12-15).** Mở **Nhật ký → Chi tiết Request → Bỏ qua trước khi gửi** để xem leg và lý do bỏ qua. Khi có dữ liệu, tiêu đề cho biết tổng số lần router gửi request lên upstream. [Ghi chú phát hành](CHANGELOG.md#0821--2026-12-15).

**Bản trước `0.8.20` (2026-12-15).** Khi các tuyến dự phòng cùng thuộc một provider sẽ bị bỏ qua do key tạm nghỉ, router vẫn gửi ngay qua tuyến chính còn khả dụng. [Ghi chú phát hành](CHANGELOG.md#0820--2026-12-15).

**Bản trước `0.8.19` (2026-12-15).** Sau backoff và trước mỗi lần gửi lại, router kiểm tra lại hạn mức `turn`/`session` của provider và key đích. [Ghi chú phát hành](CHANGELOG.md#0819--2026-12-15).

**Bản trước `0.8.18` (2026-12-15).** Khi key đầu hoạt động trở lại, phiên Responses tiếp tục dùng [key đã tạo lịch sử mã hóa](CHANGELOG.md#0818--2026-12-15) nếu key đó còn đủ điều kiện. Router giữ nguyên `encrypted_content` và `prompt_cache_key`.

**Bản trước `0.8.17` (2026-12-15).** Bạn có thể xóa User-Agent và headers đã lưu trong form Provider. Chọn `override` và để trống UA sẽ giữ UA của client. Hook đặt UA được ưu tiên hơn Provider, kể cả trên Codex Responses.

**Bản trước `0.8.16` (2026-12-15).** Khi upstream báo [503 API_KEY_AUTH_OVERLOADED](docs/investigations/cases/INV-20261215-002-dsh-auth-overloaded.md) trước khi phát nội dung, router có thể thử lại và chuyển tuyến theo quy tắc 5xx của leg.

**Bản trước `0.8.15` (2026-12-14).** DSH có thể [tiếp tục lượt bị ngắt](docs/backend/SESSION-CONTINUITY.md) khi tóm tắt hợp lệ và lịch sử công cụ đầy đủ.

**Bản trước `0.8.14` (2026-12-14).** Khi tuyến đầu bị tắt, ZCode ưu tiên nguồn đã tạo lịch sử mã hóa. Nếu mất thông tin nguồn sau khi khởi động lại, Router có thể [khôi phục phiên từ lịch sử đầy đủ](docs/backend/SESSION-CONTINUITY.md).

Tra `NH_HISTORY_TURNS` trong log chẩn đoán để so sánh [số lượt model trong lịch sử Responses](docs/backend/HISTORY-TURN-POOL.md) trước và sau khi nén. Phép đo này chưa chặn request.

Khi upstream báo `openai_low_cache_paused`, router tạm ngừng dùng credential bị hạn chế. Với `cli-dsh`, router có thể chuyển sang tuyến Responses độc lập trước khi phát nội dung nếu bảo toàn được lịch sử và các lần gọi công cụ. Đặt `NH_RESPONSES_REPLAY_CLIENTS=off` để tắt chuyển đổi. [Cấu hình, giới hạn và cách kiểm tra](docs/backend/SESSION-CONTINUITY.md).

Mở **Clients → Bảo vệ phiên** để chọn **Trực tiếp** hoặc **Giữ đến khi hoàn tất** cho các Provider mong muốn. Có thể [xem trước, chuyển đổi và hoàn tác](docs/guides/USER-GUIDE.md) ngay trong hộp thoại. Cấu hình cũ vẫn được giữ khi nâng cấp.

[Nghiệm thu ngoại tuyến 0.8.11](docs/backend/UNIFIED-RECOVERY-RELEASE.md) đạt 2.401 ca Python và 251 ca Vitest. B10 còn chờ kiểm tra lại trên cây UI sạch. Chưa triển khai canary.

**Bản trước `0.8.10` (2026-12-14).** Chạy `nhctl client continuity get <client_id> --json` để xem cách trả stream, nguồn và giới hạn từng tuyến trong `effective_streams`. [REST quản trị](docs/backend/SESSION-CONTINUITY.md#rest-quản-trị) hỗ trợ xem trước, chuyển đổi và hoàn tác.

**Bản trước `0.8.9` (2026-12-14).** Dùng `nhctl client continuity validate <client_id> --migrate-stream --json` để xem tác động của việc chuyển cấu hình đệm sang Bảo vệ phiên. Lệnh xem trước chỉ đọc. [Cách lưu và hoàn tác](docs/backend/SESSION-CONTINUITY.md#chuyển-đổi-stream-qua-cli-p09).

**Bản trước `0.8.8` (2026-12-14).** Khi bật heartbeat, bạn nhận được tín hiệu giữ kết nối trong lúc chờ. Nếu có lỗi sau tín hiệu này, router báo lỗi ngay trên luồng SSE. Log của hồ sơ stream mới cho biết quá trình phục hồi dừng vì hết thời gian, chạm giới hạn byte, hết lượt gửi hay do Error Script yêu cầu dừng. [Kết quả 686 ca hồi quy và 15 ca thiết kế, phiên bản](CHANGELOG.md#088--2026-12-14).

**Bản trước `0.8.7` (2026-12-14).** Với hồ sơ Bảo vệ phiên mới, router giữ nguyên cách trả stream khi chuyển tuyến. Ở chế độ giữ đến khi hoàn tất, bạn chỉ nhận kết quả của lần thành công. P07 giữ nguyên cấu hình hiện có và giao diện Web. [Ghi chú phát hành](CHANGELOG.md#087--2026-12-14).

**Bản trước `0.8.6` (2026-12-14).** P06 thêm cách xử lý lỗi theo Error Script cho hồ sơ mới. Khi gặp lỗi `401` chưa rõ nguyên nhân, nhánh mới dừng xử lý. Bridge vẫn dùng cơ chế cũ đến khi tích hợp hồ sơ ở P07. [Ghi chú phát hành](CHANGELOG.md#086--2026-12-14).

Kiểm thử ngoại tuyến `0.8.6` đạt 335 ca hồi quy và 15 ca đặc tả, phiên bản. Build Web thành công. B10 báo thay đổi trong `ui/`.

**Bản trước `0.8.5` (2026-12-14).** Để tạm bỏ qua một leg khi tỷ lệ cache hit của client xuống thấp, dùng **Studio → + Hook** hoặc CLI để đặt `cache_hit_guard` trước leg đó. Hook chỉ áp dụng cho leg kế tiếp sau khi mở rộng dây con. Dây chưa thêm hook giữ nguyên cách định tuyến. [Cách dùng và ngưỡng tự mở lại](docs/backend/CACHE-HIT-GUARD.md), [ghi chú phát hành](CHANGELOG.md#085--2026-12-14).

Kiểm thử ngoại tuyến `0.8.5` đạt 11 ca riêng cho hook, 270 ca hồi quy backend và 249 ca giao diện.

**Bản trước `0.8.4` (2026-12-13).** Vào **Providers → Sửa → Phục hồi stream bằng bộ đệm** để chỉnh thời gian đệm tối đa. Mọi provider bật tính năng này mặc định dùng 240 giây nếu không có policy quản trị khớp. Wire hiển thị riêng lỗi hết thời gian đệm. [Hướng dẫn](docs/backend/STREAM-RECOVERY.md), [ghi chú phát hành](CHANGELOG.md#084--2026-12-13).

**Bản trước `0.8.3` (2026-12-13).** Bảo vệ phiên đếm từng lần gửi upstream. Khi có ba lượt và đủ thời gian, stream có thể thử lại cùng cặp rồi chuyển sang provider dự phòng hợp lệ. Cấu hình tại [Clients → Bảo vệ phiên](docs/guides/USER-GUIDE.md), CLI hoặc REST API. [Hợp đồng](docs/backend/SESSION-CONTINUITY.md), [ghi chú phát hành](CHANGELOG.md#083--2026-12-13).

**Bản trước `0.8.0` (2026-12-13).** Session continuity và adaptive failover dùng ngân sách monotonic xuyên suốt request, heartbeat và các lượt thử domain dự phòng. [Hợp đồng, kiểm chứng và rollout](docs/backend/SESSION-CONTINUITY.md), [ghi chú phát hành](CHANGELOG.md#080--2026-12-13).

**Bản vá trước `0.7.16` (2026-12-13).** Menu Tray **Mở NH Logs** chạy trực tiếp bản phát hành tại `%APPDATA%\nh-logs\nh-logs.exe`. NH Logs dùng cấu hình riêng. Lệnh `nhctl flying-logs` giữ nguyên.

**Bản vá trước `0.7.15` (2026-12-11).** Bổ sung toggle buffered stream recovery theo từng Provider (mặc định tắt), lưu chung qua UI/CLI/API và chỉ áp dụng cho stream khi provider được chọn; khi bật, nội dung chờ đến completion và có thể tăng latency/chi phí retry. [Cấu hình, precedence và giới hạn](docs/backend/STREAM-RECOVERY.md), [kiểm chứng](CHANGELOG.md#0715--2026-12-11).

**Bản vá trước `0.7.13` (2026-12-07).** Thêm hook **Khóa thời gian** (`time_lock`) với Allow/Block và nhiều khoảng giờ, ví dụ **09:00–11:00, 13:00–17:00** (UTC+7). Ngoài giờ đảo kết quả; leg bị khóa được bỏ qua để thử leg kế tiếp. Chỉnh tại Studio → **+ Hook → Khóa thời gian**. [Cách dùng và hợp đồng](docs/backend/TIME-LOCK-HOOK-SPEC.md), [kiểm chứng 0.7.13](CHANGELOG.md#0713--2026-12-07).

**Bản vá trước `0.7.12` (2026-12-07).** Inspector phân biệt cuối template với cuối chuỗi mở rộng: hook cuối dây con vẫn có thể áp dụng cho leg tiếp theo trong dây cha, nên không mặc định yêu cầu di chuyển hook. [Kết quả và giới hạn kiểm chứng 0.7.12](CHANGELOG.md#0712--2026-12-07).

**Bản vá trước `0.7.11` (2026-12-07).** Studio thêm `+ Hook` (`override_ua` / `set_headers`) vào cuối dây, chọn Inspector và cho di chuyển bằng kéo thả / trái-phải; Inspector giải thích tác dụng cộng dồn xuống các leg phía sau và cảnh báo hook cuối dây. [Cách dùng](docs/guides/USER-GUIDE.md#4-hiểu-nhanh-mô-hình-routing-studio-trong-2-phút); [kết quả và giới hạn kiểm chứng 0.7.11](CHANGELOG.md#0711--2026-12-07).

**Bản vá trước `0.7.10` (2026-12-07).** Hợp nhất stream recovery và các branch Dependabot vào `main`, nâng Vite `^7.3.7` và Vitest `^5.1.1`. [Kết quả kiểm chứng tích hợp](CHANGELOG.md#0710--2026-12-07).

**Bản vá trước `0.7.9`:** Sửa phân loại lỗi live SSE trước byte đầu: status theo field có cấu trúc, giữ `upstream_error` là 502 khi message nhúng JSON lỗi; auth/quota/policy tường minh vẫn giữ status tương ứng. [Kiểm chứng chốt commit](docs/backend/STREAM-RECOVERY.md#7-chốt-commit-079-2026-12-07); chưa rollout/live verify.

**Bản vá trước `0.7.8`:** Vá `INV-20261207-001`: nhận đúng terminal SSE `upstream_stream_read_error`; live đã commit phát một `server_error`/502 giữ cause/upstream_code, không retry. Buffered recovery opt-in đủ điều kiện được retry cùng key/leg trong giới hạn hiện có; giữ mặc định live, cache identity và cảnh báo upstream. [Hợp đồng/giới hạn](docs/backend/STREAM-RECOVERY.md); [kiểm chứng 0.7.8](CHANGELOG.md#078--2026-12-07). Chưa rollout hoặc verify live.

**Bản vá trước `0.7.7`:** Chuẩn hóa lỗi live SSE và thêm buffered recovery opt-in có giới hạn tại router; live streaming mặc định. Xem [cấu hình, đánh đổi latency/chi phí, kiểm chứng offline và cách vận hành](docs/backend/STREAM-RECOVERY.md). Không cần sửa Harness.

**Bản vá trước `0.7.6`:** Vá audit: JSON Chat chuẩn tương thích SDK chưa có `chat_response_envelope`; telemetry chỉ lưu loại event trong tập hữu hạn (giá trị lạ thành `unknown`) và luôn dùng context/collector sở hữu shield. **Bản vá trước 0.7.5:** Telemetry zero-content `NH_STREAM_PRECOMMIT_COMMITTED` cho lá chắn SSE trước byte đầu (`commit_reason`, số frame/byte, loại event, cả hai tap mode) và tách bộ kết thúc hậu-byte sang atom `L3/stream_post_byte_outcome`; payload/SSE/cache không đổi. Xem [taxonomy log](docs/backend/LOGGING-SPEC.md#33-taxonomy-mã-sự-kiện-nội-bộ-nh-router-nh_). **Bản vá 0.7.4:** Nhánh JSON gateway ngoài chuẩn tách riêng, mặc định tắt; xem [hợp đồng và kiểm chứng](docs/backend/CHAT-RESPONSE-ENVELOPE-COMPAT.md). **Baseline 0.7.3:** Native title/footer đồng bộ version Cargo; kết quả kiểm chứng cuối và giới hạn H-01..H-04 tại [audit §10](docs/BUG-AUDIT-0.7.1.md). Bản vá [FL-AUD-01..05](docs/BUG-AUDIT-0.7.1.md): identity/redaction, commit/publication, nhóm ID chứa dấu phẩy, đổi endpoint và geometry DPI. Log nổi Rust + Slint nhận bundle SSE sau commit, không đọc DB hoặc polling log. Build/cách dùng: [hướng dẫn native](desktop/flying-logs/README.md); [đặc tả live](docs/design/FLYING-LOGS-LIVE-RUST-SPEC.md). Web UI live consumer chưa chuyển sang upsert bundle trong milestone này.

**Baseline 0.7.0:** Cửa sổ log nổi Windows: neo trên taskbar, toggle Always on top, thu gọn 5 dòng / mở rộng 15 dòng, ba tab Req / Prompt / Session; mở từ menu tray **Mở cửa sổ Log nổi** hoặc `nhctl flying-logs`. Xem [đặc tả và cách dùng](docs/design/FLYING-LOGS-SPEC.md).

**Bản vá trước `0.6.2`:** Sửa thêm CloudCode encoding khi thiếu decoder tùy chọn, argument launcher Windows và Codex refresh không truyền DB. Bản vá 15 mục [audit 0.6.0](docs/BUG-AUDIT-0.6.0.md): Codex OAuth/refresh, CloudCode compression, sync cấu hình/Desktop, Local LLM và clone BYOM. Bổ sung tích hợp **Google Antigravity BYOM** (App 2.0, IDE, CLI qua `nhctl antigravity sync` và Web UI không patch binary), **ChatGPT Free/Plus/Pro (Codex OAuth PKCE & `~/.codex/auth.json`)**, và **Local LLM Auto-Detect** (`Ollama`, `LM Studio`, `vLLM`, `llama.cpp` với `auth_optional: true` khi bật `NH_ALLOW_LOOPBACK_UPSTREAM=1`). Baseline `0.5.22`: `INV-20261202-001` (`reasoning_details`/`provider_metadata`, `attempt.latency_ms`, `supports_chat_tools_with_reasoning`); `0.5.21`: UI tiêu thụ `@nh/ui` / `@nh/router-ui` `0.1.0`; `0.5.20`: `INV-20261129-002`.

**Bản vá trước `0.5.17`:** Sửa modal User giật/chớp khi mở và đóng bằng cách giữ ổn định nội dung xuyên suốt animation.

![Focused UI tests 0.8.17](https://img.shields.io/badge/Focused%20UI%200.8.17-47%2F47%20PASS-047857)
![UI Components](https://img.shields.io/badge/UI%20Components-32%2F32%20APPROVED-047857)
![Focused backend and version checks 0.8.17](https://img.shields.io/badge/Focused%20Backend%20%2B%20Version%200.8.17-91%2F91%20PASS-047857)

Kiểm chứng `0.7.15`, ngày `2026-12-11`: **229/229 UI** (full Vitest, 46 files, 29.93s), **322/322 focused backend/integration/design/architecture** (78.90s, loại B10 vì có sửa UI) và **15/15 design/version** PASS; Web build PASS. Backend không phải full suite, chưa kiểm upstream/client thật; [phạm vi và giới hạn](CHANGELOG.md#0715--2026-12-11).

Baseline kiểm chứng chốt commit `0.7.14`, ngày `2026-12-11`: **341/341 focused backend/integration/design** (80.54s) và **20/20 focused UI** (2 files, 68.89s) PASS. Đây không phải full suite; [phạm vi và giới hạn](CHANGELOG.md#0714--2026-12-11).

Baseline kiểm chứng `0.7.13`, ngày `2026-12-07`: **217/217 UI** (46 files), **213/213 focused backend/design/architecture** PASS; production Web/native Windows build PASS. Chromium với API giả lập xác nhận hai khoảng giờ, Allow/Block, lưu giờ phút, validation và viewport 390px; chưa rollout hoặc chạy full backend suite. [Lệnh, phạm vi và giới hạn](CHANGELOG.md#0713--2026-12-07).

Baseline `0.7.12`: **214/214 UI** (45 files), **37/37 design/version + backend hook** PASS; production Web build PASS. [Chi tiết](CHANGELOG.md#0712--2026-12-07).

Baseline kiểm chứng `0.7.11`, ngày `2026-12-07`: **42/42 focused UI** (4 files), **36/36 design/version + backend hook** PASS; Web/native Windows build PASS. Browser desktop xác nhận thêm/di chuyển/kéo Hook; mobile 390px không tràn trang. Bàn phím thật, thiết bị cảm ứng và browser khác chưa verify; [lệnh và giới hạn](CHANGELOG.md#0711--2026-12-07).

Baseline `0.7.10`, `2026-12-07`: focused recovery/callers/integration + design/version `358` test PASS; SDK cài đặt chạy riêng với môi trường đã ghi trong [CHANGELOG](CHANGELOG.md#0710--2026-12-07) `26` test PASS (hai tập không trùng nhau). UI `213/213` PASS trên Vitest 5; build Web/native `0.7.10` PASS. Đây là kiểm thử phạm vi thay đổi, không phải full backend suite.
![Micro Atoms](https://img.shields.io/badge/Micro--Atoms-164%2F164%20APPROVED-047857)

**Proxy định tuyến AI đa giao thức 4×4, Agent-First & kiểm soát chi phí minh bạch** cho các coding agents (Claude Code, Cursor, Cline, Roo Code, Codex, Gemini CLI, Hermes...).  
Nguyên tắc cốt lõi: **Router chỉ định tuyến, biên dịch giao thức chuẩn mực và ghi log siêu dữ liệu — không quản lý hay cắt xén context hội thoại của bạn.**

---

## Điểm nổi bật của `nh-router`

- **Biên dịch giao thức 4×4 chuẩn (`protocol-bridge 1.0.0`):** Gọi vào bằng OpenAI Chat (`/v1/chat/completions`), Anthropic Messages (`/v1/messages`), OpenAI Responses (`/v1/responses`) hoặc Gemini (`v1beta`), định tuyến sang bất kỳ nhà cung cấp nào phía sau mà không mất ngữ cảnh `thinking` / chữ ký / tool calls giữa các lượt.
- **Định tuyến khai báo theo dây (Chain Routing):** Phân loại request ngay đầu vào (`TEXT_TOOL`, `VISION`, `IMAGE`, `VIDEO`) và tra dây theo ma trận `Client × Loại request -> Template`.
- **Cổng thuộc tính AND Gate & Kịch bản lỗi 7 lớp:** Mỗi Leg (`Provider + Model`) có cổng `Allow/Block` (loại request, giới hạn context/output, khung giờ giá), Hook node (`override_ua` / `set_headers` / `time_lock` nhiều khoảng giờ) & Sub-chain lồng nhau chống chu trình, và kịch bản xử lý lỗi riêng 7 lớp (`5xx`, `429`, `4xx`, `timeout`, `stream_error`, `key_exhausted`, `turn_limit`: `retry` → `next_key` → `next_leg` → `stop`, kèm failover `403 client_not_allowed` không giết key).
- **Người & Agent dùng chung 1 state (`CLI nhctl` + Web UI + `⌘K`):** Agent điều khiển trực tiếp qua CLI `nhctl ... --json`; người dùng giám sát và chỉnh sửa trực quan qua Web UI. Mọi thay đổi định tuyến đi qua quy trình an toàn `draft → validate → simulate → diff → commit` / `undo`, đồng bộ tức thì qua SSE.

```mermaid
flowchart LR
  AGENTS["Coding Agents (Claude Code, Cursor, Cline, Codex, Gemini CLI)"] -->|"POST /v1/* or /v1beta/*"| PROXY["nh-router Proxy & Routing Engine"]
  USER["Human Operator (Web UI & ⌘K)"] -->|"REST & SSE (routing_committed)"| CTRL["Control Plane + SQLite WAL"]
  CLI["AI Agent / Admin (nhctl --json)"] -->|"Direct SQLite + Dual-Mode reload"| CTRL
  CTRL -->|"Live RAM Snapshot"| PROXY
  PROXY -->|"protocol-bridge 1.0.0 (4x4)"| UP["Upstream Providers (OpenAI, Anthropic, Gemini, Proxy)"]
```

---

## Trạng thái dự án (cập nhật `2026-11-29`)

| Thành phần | Trạng thái hiện tại | Chi tiết |
|---|---|---|
| **Web UI (`ui/`)** | **Đã hoàn thiện (`v0.5.15`, `ui/dist/` sẵn sàng)** | `31/31` components `APPROVED`, `189/189` Vitest (`42` files, `0` cảnh báo Lit): quản lý **User Workspace (`client_id -> user_id`) & lưu state UI riêng theo `(trình duyệt, user)`** (`v0.5.15`), chống giật cục khi tải trang & chuyển tab với SWR cache + `whenReady` + `scrollbar-gutter: stable` (`v0.5.14`), mặc định tải `1h` cho toàn bộ 5 chế độ bảng Logs & `/api/logs/facets` (`v0.5.11`), chuẩn hóa **1 dòng cô đọng (`28.8–35.0px`/dòng)** trên toàn bộ Dashboard & Logs, hiển thị tiến độ giới hạn lượt 3 cấp (`.nh-lim-pill` / `.nh-lim-card`), chip `session_id` gọn, Dashboard `SESSION MỚI NHẤT` cạnh `LƯỢT PROMPT MỚI NHẤT`, Logs 5 chế độ (`requests/turns/sessions/diagnostics/system`), & badge `v0.5.15` (`tsc && vite build` PASS). |
| **Backend (`v0.5.15`)** | **Hoàn tất `v0.5.15` (`130/130` Micro-Atoms `APPROVED`)** | Đã triển khai hoàn chỉnh theo `B1–B10` (`130` Micro-Atoms `APPROVED`, SQLite WAL `20` bảng + `30` indexes + `request_logs.prior_session_turns` + migration `0002_turn_loop_coalesce_v0512`, thêm `ui_users_store` #129 lưu `data/ui_users.json` + `http_ui_users` #130 + lọc CSV `client_id` trên `/api/dashboard/metrics` & `diagnostic_events` `v0.5.15` không đụng schema DB), `protocol-bridge 1.0.0`, System Tray + Tailscale Serve `--no-proxy-headers`, và CLI `nhctl` `22/22` parity. **M7 Rounds 3–5 để ngỏ (`DEFERRED / OPTIONAL`).** |

---

## Quickstart

```powershell
# 1. Tạo & kích hoạt môi trường Python >= 3.11, cài đặt protocol-bridge & nh-router
pip install -e D:\Code\protocol-bridge
pip install -e d:\Code\nh-router

# 2. Build Web UI lần đầu sau khi clone (vì ui/dist/ không track trong git)
# Node.js: ^22.12.0 || ^24.0.0 || >=26.0.0 (khuyến nghị Node 24 LTS; không dùng Node 23/25)
cd ui; npm install; npm run build; cd ..

# 3. Đặt khóa mã hóa AEAD dùng chung cho Daemon và CLI
$env:NH_ROUTER_SECRET_KEY = "<chuoi-fernet-base64-32-bytes>"

# 4. Khởi chạy Daemon Proxy + Web UI (mặc định http://127.0.0.1:8000)
nhctl serve

# 5. Kiểm tra trạng thái & thêm cấu hình qua CLI (Agent / Terminal)
nhctl doctor --json
nhctl state show --json
```

### Chạy qua Khay hệ thống (System Tray) & Logo

`nh-router` đi kèm ứng dụng System Tray chạy nền không cửa sổ console (logo vector & biểu tượng trạng thái tại [`assets/logo/`](assets/logo/)), tự giữ khóa Fernet bền vững tại `data/.secret_key` và ghi log ra `data/logs/nh-router.log`:

```powershell
# Cài thêm phụ thuộc đồ họa (nếu chưa có pystray / Pillow)
pip install -e ".[tray]"

# Chạy System Tray (chỉ cần 1 trong 3 cách):
nh-router-tray                              # Entrypoint GUI cài qua pip
nhctl tray --open-browser                   # Qua CLI nhctl và tự mở Web UI khi sẵn sàng
pythonw scripts/nh-router-tray.pyw          # Double-click trực tiếp trên Windows
```

Menu khay hệ thống hỗ trợ đầy đủ: **Mở Web UI** (click mặc định), **Khởi động / Dừng / Khởi động lại Server**, **Tải lại Snapshot (Reload)**, **Sao chép URL Proxy (`/v1`)**, **Kiểm tra sức khỏe (Doctor)**, hộp thoại **Cấu hình (`Host` / `Port` / `Bridge Log Level` / `Loopback` / `Auto-start`)**, **Mở `data/`**, **Xem file Log Server**, bật/tắt **Tự khởi động cùng Windows**, và **Thoát sạch** (tự dừng server nền).

---

### Cửa sổ log nổi trên Windows

```powershell
python -m app.cli flying-logs                # Chạy ngay từ checkout
pythonw scripts/nh-router-flying-logs.pyw    # Không hiện console
nhctl flying-logs --db "D:\logs\nh_router.db" # DB tùy chọn, chỉ đọc
```

Mặc định hiển thị 5 log mới nhất ở góc phải trên taskbar. Dùng **Expand · 15 / Collapse · 5** và **Always on top**; bấm **Req / Prompt / Session** để đổi loại. Tự cập nhật khoảng 2 giây; chọn dòng để xem metadata chi tiết. Tab Prompt không lưu/hiển thị nội dung prompt. Escape hoặc nút đóng đóng cửa sổ. Sau khi nâng cấp, khởi động lại tray để có menu mới.

Cần Python có Tkinter (bộ cài Python Windows chuẩn). `nh-router-flying-logs` có sau khi cài lại package entrypoint; launcher `.pyw` chạy trực tiếp từ checkout. Không tự mở cùng Windows và không tự restart server.

## Danh mục tài liệu

### 1. Dành cho Người dùng & Vận hành (Human Guides)

| Tài liệu | Nội dung |
|---|---|
| [Hướng dẫn sử dụng (`USER-GUIDE.md`)](docs/guides/USER-GUIDE.md) | Cài đặt nhanh, cấu hình URL cho Claude Code / Cursor / Cline / Codex / Gemini CLI, hiểu mô hình Routing Studio, 5 màn hình Web UI & `⌘K`. |
| [Sổ tay CLI `nhctl` (`CLI-GUIDE.md`)](docs/guides/CLI-GUIDE.md) | Hướng dẫn dùng `nhctl` theo từng tình huống (thêm provider/key/client, sửa route an toàn, xem logs/chi phí, xuất báo cáo & scripting `--json`). |
| [Hướng dẫn Vận hành & Bảo mật (`OPERATIONS.md`)](docs/guides/OPERATIONS.md) | Biến môi trường, khóa AEAD đa tiến trình, SSRF Guard, sao lưu SQLite WAL, đọc chi phí VND & xử lý sự cố thường gặp. |

### 2. Dành cho AI Agents & Kỹ sư phát triển (Agent & Spec Docs)

| Tài liệu | Nội dung |
|---|---|
| [AGENTS.md](AGENTS.md) | Quy chuẩn tổng hợp tự động nạp cho mọi AI Agent (`B1–B10`, đối chiếu `A1–A8`, định tuyến nhanh & rule test). |
| [app/AGENTS.md](app/AGENTS.md) | **Điểm vào phiên code Backend (`"dev be tiếp"`):** bảng tiến độ **`128/128` Micro-Atoms `APPROVED`**, lệnh quét 1-hop, bẫy `RC01–RC12` & FE. |
| [docs/BACKEND-REBUILD-PLAN.md](docs/BACKEND-REBUILD-PLAN.md) | Kế hoạch tái thiết Greenfield `v0.3.0`: lộ trình 7 Pha (`L0` → `L4a_cli` → `L3` → `L4b_http`), `22` tools & 9 điểm khóa `ui/dist/`. |
| [docs/backend/ATOM-DEV-GUIDE.md](docs/backend/ATOM-DEV-GUIDE.md) | Cẩm nang kỹ thuật từng atom: mẫu `ATOM.md`, header `[ATOM]`, DDL 16 bảng nền, SDK `protocol-bridge 1.0.0` & hợp đồng HTTP/SSE. |
| [docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md](docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md) | **Báo cáo tổng kết Build M0–M6 + Audit Rounds 1–2 & Kinh nghiệm thực chiến** (kèm phạm vi Rounds 3–5 để ngỏ). |
| [docs/backend/LOGGING-SPEC.md](docs/backend/LOGGING-SPEC.md) | Đặc tả kỹ thuật hệ thống ghi log khoa học & tích hợp `protocol-bridge` (`v0.4.0` + đại tu Filter `v0.5.0`, **`APPROVED / IMPLEMENTED`**). |
| [docs/backend/TURN-LIMIT-SPEC.md](docs/backend/TURN-LIMIT-SPEC.md) | Đặc tả Giới hạn lượt theo prompt 3 cấp (`Provider`/`Leg`/`Credential`) & Reactive failover (`v0.4.0`, **`APPROVED / IMPLEMENTED`**, mở rộng `v0.4.8`). |
| [docs/backend/LOGGING-IMPLEMENTATION-PLAN.md](docs/backend/LOGGING-IMPLEMENTATION-PLAN.md) | Kế hoạch triển khai Micro-Atom (`B1–B10`) & chiến lược kiểm thử TDD cho hệ thống ghi log (**`IMPLEMENTED`**). |
| [skills/routing-studio-agent/SKILL.md](skills/routing-studio-agent/SKILL.md) | Skill chính thức `v1.0.0` cho AI Agent thao tác cấu hình qua `nhctl ... --json`. |
| [docs/investigations/INDEX.md](docs/investigations/INDEX.md) · [INVESTIGATION-GUIDE.md](docs/investigations/INVESTIGATION-GUIDE.md) · [skills/request-investigation/SKILL.md](skills/request-investigation/SKILL.md) | Kho lưu trữ hồ sơ điều tra request (`INV-YYYYMMDD-NNN`), chỉ mục tra ngược, quy trình 7 bước, rules `IR-01..IR-05` & skill điều tra cho AI Agent. |
| [SPEC.md](SPEC.md) · [CHANGELOG.md](CHANGELOG.md) | Đặc tả tổng thể, Audit & Bug Fix Matrix và nhật ký thay đổi dự án. |
| [ui/AGENTS.md](ui/AGENTS.md) · [docs/design/](docs/design/UI-SPEC.md) | Tài liệu Frontend (`31/31 APPROVED`, giữ nguyên không sửa khi rebuild thuần Backend). |
| [Kế hoạch tách thư viện UI](docs/design/UI-LIBRARY-EXTRACTION-PLAN.md) | Nghiên cứu `2026-12-01`: repo riêng, 21 component dùng chung + 10 component Router, catalog, package API, migration và rollback. Baseline `43` file / `206` Vitest PASS; chưa di chuyển mã. |

---

## Kiểm thử thực tế (`2026-11-28`)

- **Phiên bản `0.5.11` — Mặc Định Bảng Logs `1h` & Hệ Thống Lưu Trữ Điều Tra Request (`INV-20261128-001`, `2026-11-28`):**
  - **Web UI (`ui/`):** Đặt mặc định `since="1h"` cho toàn bộ 5 chế độ bảng Logs (`requests`, `turns`, `sessions`, `diagnostics`, `system`) và `/api/logs/facets` (`nh-logs-filter-bar.test.ts` + `screens.test.ts` `18/18` PASS, `ui/dist/` rebuild nhúng `UI_VERSION = "0.5.11"`).
  - **Kho Điều Tra Request & Guards:** Thiết lập [`docs/investigations/`](docs/investigations/INDEX.md), quy tắc `IR-01..IR-05` trong `AGENTS.md`, skill `skills/request-investigation/SKILL.md` và hồ sơ `INV-20261128-001` (`req-ba4b60ca03434533bc6b72f8708fde03` `KEEP_WARNING` trên `response.relay_ready`); `tests/test_design_spec.py` **`15/15` PASS** + `tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` **`9/9` `B1–B9` PASS**.
- **Phiên bản `0.5.10` — Đồng Bộ Lượt Phiên Tiếp Tục Giữa Chừng (`SESSION-RESUME-TURN-SYNC-0510`, `2026-11-28`):**
  - **Backend (`L3_protocol_bridge` + `L1_persistence`):** **`128/128` Micro-Atoms `APPROVED`** (thêm Atom #128 `L3_protocol_bridge/inbound_history_turns` `141L` `15/15` tests + cột `request_logs.prior_session_turns` tương thích ngược): đếm lượt mô hình đã hoàn tất zero-copy trên cả 4 giao thức (`openai`, `anthropic`, `gemini_v1beta`, `openai_responses`), bù đơn điệu `ext_hwm` cho `turn_limit_scope="session"` không đếm trùng lượt `2xx` của router & an toàn failover, hỗ trợ restart hydration cả sau chặn `400` đầu tiên, và đồng bộ telemetry `limit_usage` trên Requests/Turns/Sessions/Dashboard (`test_design_spec.py` `14/14`, `ui/dist/` rebuild nhúng `UI_VERSION = "0.5.10"`, `0` thay đổi `ui/src/`).
- **Phiên bản `0.5.9` — Tự Động Chuẩn Hóa Đường Dẫn Proxy Đầu Vào (`AdaptiveProxyPathMiddleware`) & Chẩn Đoán `405` `_SpaStaticFiles` (`2026-11-28`):**
  - **Backend (`L4b_http` + `app/main.py`):** **`127/127` Micro-Atoms `APPROVED`** (thêm `L4b_http/http_proxy_path_adapter` #127 `114L`, `0` thay đổi DDL): pure ASGI `AdaptiveProxyPathMiddleware` chuẩn hóa tự động thiếu `/v1`/`/v1beta` (`POST /responses`, `GET /models`, ...), tiền tố lặp/vendor-compat (`/v1/v1/...`, `/openai/v1/...`, `/codex/responses`, ...), và dấu `/` thừa/hoa thường sang endpoint chuẩn mà không sửa body/cache key + gắn header `x-nh-adapted-path` khi thích ứng, đồng thời ghi `NH_HTTP_METHOD_NOT_ALLOWED` (`source="http_spa_static"`) trên nhánh 405 của `_SpaStaticFiles` (`test_L4b_http_proxy_path_adapter.py` `71/71` + `test_app_main.py` `10/10` + `B1–B9` `test_arch_guard.py` `9/9` + `test_design_spec.py` `14/14` PASS; `ui/dist/` rebuild nhúng `UI_VERSION = "0.5.9"`).
- **Phiên bản `0.5.3` — Pre-Commit SSE Shield, Phân Loại Lỗi Upstream Relay Pool & Adaptive Mid-Stream Cooldown (`2026-11-27`):**
  - **Backend (`L2`/`L3`):** **`126/126` Micro-Atoms `APPROVED`** (thêm `L2/stream_health_guard` #125 & `L3/stream_precommit_shield` #126, `0` thay đổi DDL): giữ tạm prelude SSE rỗng & delta JSON lỗi trước khi commit HTTP `200` để failover sạch (`XING-1 -> FAN-1`), phân loại lỗi relay pool sang retryable `5xx`, chạy post-byte error-script + adaptive burst cooldown (`3/180s -> 45s`, sự kiện `NH_STREAM_BURST_COOLDOWN`) và điền đủ `error_code`/`error_wire_shape` + `stage3` (`L2` `37` + `L3` `84` targeted pytest + `B1–B9` `test_arch_guard.py` PASS; companion fix `protocol-bridge` bảo toàn `"include"` `177/177` pytest + `46/46` `mock_lab` + `23/23` `client_sim` PASS; `ui/dist/` rebuild nhúng `UI_VERSION = "0.5.3"`).
- **Phiên bản `0.5.0` — Đại tu Toàn diện Hệ thống Filter Logs (`BE + CLI + UI`, Tier 1–3, `2026-11-27`):**
  - **Backend (`L0`/`L1`/`L3`/`L4a`/`L4b`):** **`119/119` Micro-Atoms `APPROVED`** (thêm `L1/logs_filter_spec`, `L1/repo_logs_export_facets`, `L4a/cli_logs_filters`, `L4b/http_logs_filter_params` + `5` selective/partial indexes → `30` indexes), hỗ trợ `GET /api/logs/facets`, `nhctl logs facets --json`, `nhctl logs turn-requests <sid> <tid> --json`, relative `--since`/`--until` (`15m|1h|24h|7d`), multi-select/exclusion/triage/range/sort, keyset streaming export (`requests|turns|diagnostics|system` × `jsonl|csv|json`), và SSE `request_logged` 20-key Zero-Content (`58/58` Core + `45/45` HTTP/CLI + `B1–B9` `test_arch_guard.py` PASS).
  - **Web UI (`2026-11-27`):** **`31/31` components `APPROVED`** (thêm `<nh-logs-filter-bar>`), **`40/40` files · `171/171` Vitest PASS** (`0` cảnh báo Lit) + `tsc && vite build` PASS (`ui/dist/` nhúng `UI_VERSION = "0.5.0"`).
- **Phiên bản `0.4.16` — Bật/Tắt Leg Riêng Theo Từng Dây (`template_items.config_json`, `2026-11-26`):**
  - **Backend & Web UI (`2026-11-26`):** **`115/115` Micro-Atoms `APPROVED`** + **`165/165` Vitest PASS** (`39` files, **`0` cảnh báo Lit**) + `tsc && vite build` PASS (`ui/dist/` nhúng `UI_VERSION = "0.4.16"`).

- **Phiên bản `0.4.14` — Kịch Bản Lỗi Tùy Chỉnh (`custom_rules`), Retry Backoff, `Retry-After`, Ngưỡng Khóa & Bảng UI Thu Gọn (`2026-11-26`):**
  - **Backend & Web UI (`2026-11-26`):** **`115/115` Micro-Atoms `APPROVED`** (thêm `L2_domain/error_script_custom_rules`, `5/5` unit tests PASS) + **`161/161` Vitest PASS** (`39` files, **`0` cảnh báo Lit**) + `tsc && vite build` PASS (`ui/dist/` nhúng `UI_VERSION = "0.4.14"`).
- **Phiên bản `0.4.13` — Xóa `last_error` Khi Key Hồi Phục & Ẩn Khung Lỗi Đỏ Khi Hết Khóa (`2026-11-26`):**
  - **Backend & Web UI (`2026-11-26`):** **`160/160` Vitest PASS** (`39` files, **`0` cảnh báo Lit**) + `tsc && vite build` PASS (`ui/dist/` nhúng `UI_VERSION = "0.4.13"`); `clean_expired_cooldowns`, `persist_credential_success`, `POST /api/keys/{id}/test` và `nhctl key test` tự xóa `last_error` tồn đọng khi key hồi phục/probe OK, đồng thời `screen-providers.ts` & `screen-studio.ts` ẩn khung lỗi đỏ khi key ở trạng thái `active` hoặc hết hạn `cooldown`.
  - **Backend Targeted & Guards (`2026-11-26`):** `tests/test_design_spec.py` **`14/14` PASS**, `tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` **`9/9` PASS**, `test_L1_repo_catalog_creds.py` + `test_L2_error_script_classifier.py` + `test_L4b_http_catalog_keys.py` + `test_L4a_cli_catalog.py` PASS.
- **Phiên bản `0.4.12` — Thẻ Provider Thu Gọn Giàu Thông Tin (Desktop & Mobile) (`2026-11-26`):**
  - **Web UI (`2026-11-26`):** **`159/159` Vitest PASS** (`39` files, **`0` cảnh báo Lit**) + `tsc && vite build` PASS (`ui/dist/` nhúng `UI_VERSION = "0.4.12"`); mọi thẻ Provider thu gọn/mở rộng ở cả Desktop & Mobile, hiển thị tóm tắt ping, UA policy, số leg/key, max context, capabilities & chip model khi đóng, kèm nút `Mở hết / Thu gọn`.
  - **Design Spec Guard (`2026-11-26`):** `tests/test_design_spec.py` **`14/14` PASS** (`test_version_single_source_of_truth_synced`).
- **Phiên bản `0.4.11` — Hiện Rõ & Bật Lại Key Bị Khóa Xuyên Trang (`2026-11-26`):**
  - **Web UI (`2026-11-26`):** **`158/158` Vitest PASS** (`39` files, **`0` cảnh báo Lit**) + `tsc && vite build` PASS (`ui/dist/` nhúng `UI_VERSION = "0.4.11"`); tự bung leg chứa key khóa + badge cảnh báo trên Providers, thêm công tắc trạng thái trong `#key-dlg`, và nút **"Kích hoạt lại"** ngay trong Studio Inspector.
  - **Design Spec Guard (`2026-11-26`):** `tests/test_design_spec.py` **`14/14` PASS** (`test_version_single_source_of_truth_synced`).
- **Phiên bản `0.4.10` — CSS Grid `<nh-collapsible>` & Khôi phục `summary-meta` (`2026-11-26`):**
  - **Web UI (`2026-11-26`):** **`156/156` Vitest PASS** (`39` files, **`0` cảnh báo Lit**) + `tsc && vite build` PASS (`ui/dist/` nhúng `UI_VERSION = "0.4.10"`); dùng CSS Grid ghim badge `Bật`/`Tắt` góc trên phải không rớt dòng, sửa binding thuộc tính `summary-meta`, và tách `model_id` khỏi tiêu đề leg ở Providers.
  - **Design Spec Guard (`2026-11-26`):** `tests/test_design_spec.py` **`14/14` PASS** (`test_version_single_source_of_truth_synced`).
- **Phiên bản `0.4.9` — Tối ưu UI Mobile Trang Providers (`2026-11-26`):**
  - **Web UI (`2026-11-26`):** **`156/156` Vitest PASS** (`39` files, **`0` cảnh báo Lit**) + `tsc && vite build` PASS (`ui/dist/` nhúng `UI_VERSION = "0.4.9"`); sửa `<nh-collapsible>`, `<nh-masked-secret>` và `screen-providers.ts` / `app.css` tránh co hẹp & đè nút trên viewport hẹp.
  - **Design Spec Guard (`2026-11-26`):** `tests/test_design_spec.py` **`14/14` PASS** (`test_version_single_source_of_truth_synced`).
- **Phiên bản `0.4.8` — UA Policy 3 Chế Độ, `403 client_not_allowed`, Hook/Sub-Chain & Turn Limit Scope (`2026-11-25`):**
  - **Live DB Recovery & Xingchi Probe (`d:\Code\nh-router\data\nh_router.db`):** Tạo online backup (`nh_router.db.bak-20261125`), chạy migration `init_database()` bảo toàn 100% số dòng (`template_items = 15 == template_legs`), cấu hình `prov-xingchi-api` (`ua_mode: "override"`, `user_agent: "codex_cli_rs/0.39.0"`), kích hoạt lại `cred-e04f23fcb6d7` & `cred-6e452901b1ec` về `active`, và probe trực tiếp `https://api.xingchiapi.com/v1/models` trả HTTP `200` (`models_count: 1`, `2705.31ms` & `4179.6ms`, zero `client_not_allowed`).
  - **Web UI (`2026-11-26`):** **`155/155` Vitest PASS** (`39` files, **`0` cảnh báo Lit**) + `tsc && vite build` PASS (`ui/dist/` nhúng `UI_VERSION = "0.4.8"`).
  - **Backend & Guards (`2026-11-26`):** `nhctl --json map` **`114/114` Micro-Atoms `APPROVED`** (`L0: 6, L1: 26, L2: 25, L3: 22, L4a: 17, L4b: 18`) · `nhctl --json schema`: **`22`** tools parity + cờ mới · `nhctl --json doctor`: exit `0` · `tests/test_design_spec.py` **`14/14` PASS** · `tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` **`9/9` PASS** · `tests/e2e/`: **`252/252` PASS** (`144` existing + `95` `v0.4.8` Tier 1–4 + `13` `v0.4.8` Tier 5 Adversarial `test_v048_tier5_adversarial.py`, vá `A1–A6`) · `tests/integration/`: **`22/22` PASS**.
- **Phiên bản `0.4.2` — Kiểm Toán Sâu & Vá 68 Bug (`BUG-21`..`BUG-88`, Đóng `D3`, `D4`, `EX-02`, `EX-03`, `2026-11-25`):**
  - Chi tiết đầy đủ 68 bug, đường dẫn file và lệnh verify tại [`docs/BUG-AUDIT-0.4.2.md`](docs/BUG-AUDIT-0.4.2.md).
  - **Web UI (`2026-11-25`):** **`137/137` Vitest PASS** (`37` files, **`0` cảnh báo Lit `scheduled an update`**) + `tsc --noEmit` PASS + `npm run build` PASS (`ui/dist/` nhúng `UI_VERSION = "0.4.2"`).
  - **Backend + Integration + E2E (`2026-11-25`):** Full suite (`atoms + integration + e2e`, `-k "not test_b10_ui_untouched"`) đạt `786/787` trước cú vá 3 dòng cuối ở `app/main.py::_db_space_metrics`; sau vá cuối đã chạy lại `tests/atoms/test_bugfix_0_4_2.py` + `tests/integration/test_logging_migration_and_retention.py` **`6/6` PASS** (`21.60s`), kèm `tests/test_design_spec.py` + `tests/atoms/test_arch_guard.py` (`-k "not test_b10_ui_untouched"`).
- **Phiên bản `0.4.0` — Giới hạn Lượt Theo Prompt 3 Cấp (`2026-11-25`):**
  - `nhctl --json map`: **`102/102` Micro-Atoms `APPROVED`** (`L0: 6, L1: 22, L2: 22, L3: 21, L4a: 15, L4b: 16`) · `nhctl --json schema`: **`22`** tools parity · `nhctl --json doctor`: PASS (`exports_count: 41`).
- **Phiên bản `0.3.9` — Xử lý trọn vẹn 25 Bug Backlog (`REM-01..REM-25`) + `EX-01, EX-04` (`2026-11-25`):**
  - Full pytest (`C:\Python314\python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/`): **`765/766` PASSED** (`765/765` ngoài `test_arch_guard.py::test_b10_ui_untouched`, vốn fail đúng thiết kế do `ui/` có chỉnh sửa `0.3.9` chưa commit).
  - `nhctl --json map`: **`100/100` Micro-Atoms `APPROVED`** (`L0: 6, L1: 21, L2: 21, L3: 21, L4a: 15, L4b: 16`) · `nhctl --json schema`: **`22`** tools parity · `nhctl --json doctor`: PASS (`version: "0.3.9"`, `exports_count: 41`).
  - **Web UI (`2026-11-25`):** **`129/129` Vitest PASS** (`35` files, `11.96s`) + `tsc --noEmit` PASS + `npm run build` PASS (`3.29s`, `ui/dist/` nhúng `UI_VERSION = "0.3.9"`).
- **Hệ thống Ghi Log Khoa học `v0.4.0` + `protocol-bridge` (`2026-11-24` baseline):**
  - `D:\Code\protocol-bridge`: `154` pytest PASS, `mypy` `0` lỗi (`17` files), `mock_lab verify` `46/46` (`295/295` assertions), `client_sim` `23/23` (`252/252` checks, `151` hops).
  - `nh-router`: `tests/integration/test_client_sim_external.py` (`3/3` PASS), `test_mock_lab_external.py` (`41/41` External Live HTTP `234/234` assertions).

```powershell
# Kiểm tra nhanh Guard Kiến trúc B1–B10 & Đặc tả UI/Docs (< 10s, chạy từ d:\Code\nh-router)
C:\Python314\python.exe -m pytest -v tests/test_design_spec.py tests/atoms/test_arch_guard.py

# Kiểm tra CLI Agent-First (128/128 atoms & 22/22 parity)
C:\Python314\python.exe -m app.cli --json map
C:\Python314\python.exe -m app.cli --json schema
C:\Python314\python.exe -m app.cli --json doctor
C:\Python314\python.exe -m app.cli --json logs facets --since 24h

# Kiểm tra toàn bộ Backend + Integration + E2E (bỏ B10 khi vừa sửa UI)
C:\Python314\python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/ -k "not test_b10_ui_untouched"

# Kiểm tra & build Web UI (chạy từ d:\Code\nh-router\ui)
npx vitest run
npm run build
```
