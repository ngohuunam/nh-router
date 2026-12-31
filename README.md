<p align="center">
  <img src="assets/logo/nh-router-logo.svg" alt="NH Router Logo" width="84" height="84" />
</p>

# nh-router

**Phiên bản `0.9.46` (2026-12-30).** Model discovery OpenAI/Gemini lấy catalog upstream theo Client đã xác thực, từ provider/key khả dụng trong các dây mặc định/policy (gồm dây con). Các nguồn chạy độc lập, đồng thời trong deadline tổng 30 giây; bỏ nguồn offline/network/HTTP/parse/decrypt lỗi hoặc chưa xong khi hết hạn, giữ kết quả khỏe đã hoàn thành theo thứ tự nguồn, khử trùng ID rồi nối routing aliases của Client. Tất cả nguồn lỗi vẫn HTTP 200 với aliases hoặc danh sách rỗng; lỗi nội bộ bất ngờ vẫn safe `502 upstream_model_listing_failed`, không phát 502/504 do lỗi nguồn. GET listing độc lập với slot POST inference/probe. Không fallback model leg toàn cục; ID upstream không tự tạo routing leg. Auth, inference/cache/config/runtime giữ nguyên. Native CloudCode giữ virtual catalog riêng chưa Client-scoped; chưa kiểm live/OAuth/thiết bị thật. [Hợp đồng](docs/backend/CLIENT-ROUTE-POLICY.md#model-discovery-theo-client-0946).

**Bản trước `0.9.44` (2026-12-26).** Thêm `deduplicate: true` tùy chọn theo rule trong Providers → Thay câu prompt (JSON): giữ một câu đích trong phạm vi đã chọn và xóa câu cũ/bản trùng; mặc định tắt để giữ hành vi thay thế cũ. Việc đổi system prompt có thể làm miss prompt cache; chưa kiểm upstream thật. Kế thừa sắp xếp/bật tắt credential 0.9.43, Clients waiver, quản lý cảnh báo toast và P12 portable backup.

**Proxy định tuyến AI đa giao thức 4×4, Agent-First, minh bạch chi phí** cho các coding agents (Claude Code, Cursor, Cline, Roo Code, Codex, Gemini CLI, Hermes...).

Nguyên tắc cốt lõi: **router chỉ định tuyến, dịch giao thức và ghi log siêu dữ liệu — không quản lý hay cắt xén context hội thoại.**

```mermaid
flowchart LR
  AGENTS["Coding Agents"] -->|"POST /v1/*, /v1beta/*"| PROXY["nh-router Proxy & Routing Engine"]
  USER["Web UI & ⌘K"] -->|"REST & SSE"| CTRL["Control Plane + SQLite WAL"]
  CLI["nhctl --json"] -->|"ghi DB + reload"| CTRL
  CTRL -->|"RAM Snapshot"| PROXY
  PROXY -->|"protocol-bridge 1.0.0"| UP["Upstream: OpenAI, Anthropic, Gemini, proxy..."]
```

Trong trình sửa Error Script: thanh **Chọn kịch bản** chuyển giữa kịch bản có sẵn và bản của bạn; nhập tên rồi **Lưu tên** để dùng lại, **Mặc định** lấy bản đang sửa cho leg mới tạo từ Web UI, và **Xóa kịch bản** gỡ bản đã lưu sau khi xác nhận (bản nháp đang sửa vẫn giữ). Thư viện lưu theo user/trình duyệt, không đổi leg có sẵn hoặc leg nhân bản.

## Tính năng nổi bật

- **Dịch giao thức 4×4 (`protocol-bridge 1.0.0`):** nhận OpenAI Chat, Anthropic Messages, OpenAI Responses hoặc Gemini (`v1beta`), chuyển tới bất kỳ upstream nào mà không mất `thinking`, chữ ký hay tool calls giữa các lượt.
- **Định tuyến theo dây (Chain Routing):** phân loại request ngay đầu vào (`TEXT_TOOL`, `VISION`, `IMAGE`, `VIDEO`), tra dây theo ma trận `Client × loại request → Template`.
- **Điều phối Client:** vào **Clients → Điều phối** để chọn dây theo khung giờ hằng ngày hoặc cấp model alias cho từng dây. Client giữ nguyên endpoint/token và chọn alias trong ô model để đổi dây. Ưu tiên alias → lịch → dây mặc định; thay đổi qua bản nháp và Áp dụng. [Hướng dẫn và hợp đồng](docs/backend/CLIENT-ROUTE-POLICY.md).
- **AND Gate + Error Script 7 lớp:** mỗi Leg (`Provider + Model`) có cổng `Allow/Block` (loại request, giới hạn context/output, khung giờ giá), hook (`override_ua`, `set_headers`, `time_lock`, `cache_hit_guard`) và sub-chain lồng nhau; lỗi (`5xx`, `429`, `4xx`, `timeout`, `stream_error`, `key_exhausted`, `turn_limit`) xử lý theo kịch bản `retry → next_key → next_leg → stop`.
- **Bảo vệ phiên & phục hồi stream:** ngân sách thời gian/lượt gửi dùng chung cho toàn request, heartbeat, chế độ trực tiếp hoặc giữ-đến-khi-hoàn-tất cấu hình theo từng client (**Clients → Bảo vệ phiên**); retry cùng cặp `(leg, key)` được ưu tiên để giữ prompt cache. Bộ đệm mặc định 256 MiB, cộng cả byte upstream và đầu ra qua các lần thử; giới hạn tường minh vẫn được tôn trọng. Xem [SESSION-CONTINUITY](docs/backend/SESSION-CONTINUITY.md) và [STREAM-RECOVERY](docs/backend/STREAM-RECOVERY.md).
- **Một state chung:** CLI `nhctl ... --json` (bề mặt chính cho agent) + Web UI + `⌘K`; mọi thay đổi đi qua `draft → validate → simulate → diff → commit` / `undo`, đồng bộ tức thì qua SSE.
- **Tích hợp mở rộng:** Google Antigravity BYOM, ChatGPT Codex OAuth (`nhctl oauth chatgpt ...`) và Local LLM auto-detect (`Ollama`, `LM Studio`, `vLLM`, `llama.cpp`).

## Cài đặt & khởi chạy nhanh

Yêu cầu: Python `>= 3.11`, gói `protocol-bridge 1.0.0` tại `<protocol-bridge>`, Node `^22.12.0 || ^24.0.0 || >=26.0.0` (khuyến nghị 24 LTS) để build Web UI từ source.

```powershell
# 1. Cài đặt (protocol-bridge là thư viện nội bộ, cài editable)
pip install -e <protocol-bridge>
pip install -e .

# 2. Build Web UI lần đầu (ui/dist/ không track trong git)
cd ui; npm install; npm run build; cd ..

# 3. Sinh và đặt khóa mã hóa AEAD dùng chung cho daemon + CLI
$env:NH_ROUTER_SECRET_KEY = (python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")

# 4. Khởi chạy proxy + Web UI (mặc định http://127.0.0.1:8000)
nhctl serve

# 5. Kiểm tra trạng thái
nhctl doctor --json
nhctl state show --json
```

## Kết nối coding agents

Tạo Client và token (`sk-client-...`) ở tab **Clients** (hoặc `nhctl client add ...`), rồi trỏ agent về router:

| Công cụ | Endpoint | Cấu hình |
|---|---|---|
| Claude Code | `POST /v1/messages` | `ANTHROPIC_BASE_URL=http://127.0.0.1:8000`, `ANTHROPIC_AUTH_TOKEN=sk-client-...` |
| Cursor / Cline / Roo Code / Chat SDK | `POST /v1/chat/completions` | Base URL `http://127.0.0.1:8000/v1`, API key `sk-client-...` |
| Codex CLI / Responses SDK | `POST /v1/responses` | Base URL `http://127.0.0.1:8000/v1`, API key `sk-client-...` |
| Gemini CLI / GenAI | `POST /v1beta/models/{model}:generateContent` | Base URL `http://127.0.0.1:8000`, key qua `x-goog-api-key` hoặc `Authorization: Bearer ...` |

Chi tiết xem [Hướng dẫn sử dụng](docs/guides/USER-GUIDE.md).

## Chạy nền trên Windows

```powershell
pip install -e ".[tray]"   # phụ thuộc System Tray (pystray + Pillow)
nh-router-tray             # hoặc: nhctl tray --open-browser
```

Tray tự giữ khóa tại `data/.secret_key`, ghi log ra `data/logs/nh-router.log`, và có menu mở Web UI, start/stop/restart server, reload snapshot, Doctor, cấu hình host/port, tự khởi động cùng Windows.

NH Logs được cài riêng. Chọn **Mở NH Logs** trong menu Tray hoặc chạy `nhctl flying-logs`; cả hai mở `%APPDATA%\nh-logs\nh-logs.exe`. NH Logs tự quản lý cấu hình và vòng đời, tiếp tục chạy khi thoát Router. Router không còn đóng gói cửa sổ flying-logs Rust/Slint riêng.

## Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [USER-GUIDE](docs/guides/USER-GUIDE.md) | Cài đặt, kết nối coding agents, Routing Studio, 5 màn hình Web UI |
| [CLI-GUIDE](docs/guides/CLI-GUIDE.md) | Sổ tay `nhctl` theo tình huống: thêm provider/key/client, sửa route an toàn, xem logs/chi phí |
| [OPERATIONS](docs/guides/OPERATIONS.md) | Biến môi trường, khóa AEAD, SSRF guard, sao lưu SQLite, xử lý sự cố |
| [SPEC.md](SPEC.md) · [CHANGELOG.md](CHANGELOG.md) | Đặc tả tổng thể và nhật ký thay đổi |
| [AGENTS.md](AGENTS.md) · [app/AGENTS.md](app/AGENTS.md) · [ui/AGENTS.md](ui/AGENTS.md) | Quy chuẩn làm việc cho AI agents (kiến trúc Micro-Atom `B1–B10`) |
| [docs/backend/](docs/backend/ATOM-DEV-GUIDE.md) | Đặc tả backend: logging, turn limit, stream recovery, session continuity... |
| [docs/investigations/](docs/investigations/INDEX.md) · [skills/request-investigation](skills/request-investigation/SKILL.md) | Kho hồ sơ điều tra request (`INV-*`) và quy trình `IR-01..IR-05` |

## Phát triển & kiểm thử

```powershell
# Guard kiến trúc + đặc tả (< 10s)
python.exe -m pytest -v tests/test_design_spec.py tests/atoms/test_arch_guard.py

# CLI parity: bản đồ atom, schema lệnh, chẩn đoán
python.exe -m app.cli --json map
python.exe -m app.cli --json schema
python.exe -m app.cli --json doctor

# Web UI
cd ui; npx vitest run; npm run build; cd ..

# Toàn bộ backend + integration + E2E (bỏ B10 khi vừa sửa ui/)
python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/ -k "not test_b10_ui_untouched"
```
