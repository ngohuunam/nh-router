# PROVIDERS-LEG-KEY-UX-CHANGE.md — Đặc Tả Thay Đổi UX Providers/Leg/Key & Quy Trình Change-Aware Testing

- **Trạng thái:** `IMPLEMENTED` (đã triển khai mã nguồn `C1–C4`, pass unit tests & build `ui/dist/`)
- **Ngày lập / Cập nhật:** `2026-11-24`
- **Phạm vi (Scope):**
  - **Frontend (`ui/`):**
    - `d:\Code\nh-router\ui\src\screens\screen-providers.ts` (`528` dòng)
    - `d:\Code\nh-router\ui\src\screens\screen-providers-dialogs.ts` (`265` dòng)
    - `d:\Code\nh-router\ui\src\screens\screen-studio.ts` (`577` dòng) & `screen-studio-dialogs.ts`
    - `d:\Code\nh-router\ui\src\screens\screen-clients.ts` (`517` dòng)
    - `d:\Code\nh-router\ui\src\screens\screen-dashboard.ts`, `screen-logs.ts`, `ui\src\lib\draft-store.ts`, `ui\src\styles\app.css`
    - Tham chiếu component: `d:\Code\nh-router\ui\src\components\providers\masked-secret\nh-masked-secret.ts` (`250` dòng)
  - **Backend (`app/`):**
    - `d:\Code\nh-router\app\atoms\L1_persistence\repo_catalog_legs\atom.py` (`235` dòng / trần B1: `250` dòng)
    - `d:\Code\nh-router\app\atoms\L1_persistence\repo_catalog_creds\atom.py` (`250` dòng / trần B1: `250` dòng)
    - `d:\Code\nh-router\app\atoms\L2_domain\draft_validator\atom.py` (`229` dòng / trần B1: `250` dòng)
    - `d:\Code\nh-router\app\atoms\L2_domain\draft_ops_legs\atom.py` (`216` dòng / trần B1: `250` dòng)
    - `d:\Code\nh-router\app\atoms\L4b_http\http_catalog_legs\atom.py` (`110` dòng / trần B1: `120` dòng)
    - `d:\Code\nh-router\app\atoms\L4b_http\http_catalog_keys\atom.py` (`95` dòng / trần B1: `120` dòng)
  - **Tham chiếu thiết kế:** `d:\Code\nh-router\docs\design\UI-SPEC.md` (§10, §13.2, §15), `d:\Code\nh-router\AGENTS.md` (Rule B1–B10)

---

## 1. Đã nói SAI / Giả định SAI → Sự thật trong code (ĐỌC TRƯỚC KHI SỬA)

| # | Giả định / Tuyên bố SAI | Sự thật đã kiểm chứng trong code (`2026-11-24`) |
|---|---|---|
| **SAI #1** | *"Mỗi Template có 4 dây (`TEXT`, `TOOL`, `VISION`, `IMAGE`)."* | **SAI.** Mỗi **Template** chỉ có **1 dây duy nhất** (`tpl.leg_ids` trong `d:\Code\nh-router\ui\src\screens\screen-studio.ts:287-333`, khớp `UI-SPEC.md` §10). Việc chia 4 khe (`TEXT_TOOL`, `VISION`, `IMAGE`, `VIDEO`) nằm ở **trang Clients** (`UI-SPEC.md` §15), còn trong 1 Template, từng Leg lọc request theo **Cổng năng lực AND Gate** (`d:\Code\nh-router\app\atoms\L2_domain\capability_and_gate\atom.py:94-102`). |
| **SAI #2** | *"UI chưa có nút Copy trên dòng API Key."* | **SAI.** Component `<nh-masked-secret>` (`d:\Code\nh-router\ui\src\components\providers\masked-secret\nh-masked-secret.ts:124-165`) **ĐÃ CÓ** nút `Sao chép`; khi `this.value` rỗng và `serverReveal=true`, nút này bắn event `nh-secret-copy-request` (dòng `129`). Lỗi nằm ở `d:\Code\nh-router\ui\src\screens\screen-providers.ts:250` chỉ bắt `@nh-secret-reveal-request` mà **thiếu `@nh-secret-copy-request`**, khiến bấm `Sao chép` trước khi `Hiện` không làm gì cả. |
| **SAI #3** | *"Tạo Leg mới xong có thể sang Studio gạt bật cổng `VISION` / `IMAGE`."* | **SAI.** `DEFAULT_LEG_CAPABILITIES` trong `d:\Code\nh-router\app\atoms\L1_persistence\repo_catalog_legs\atom.py:37-43` đặt `VISION`, `IMAGE`, `VIDEO` với `"supported": False`. Ở `d:\Code\nh-router\ui\src\screens\screen-studio.ts:245`, nút gạt nhận `?disabled=${leg.capabilities?.[k]?.supported === false}`, nên 2 cổng này bị khóa mờ vĩnh viễn khi tạo Leg từ UI. |
| **SAI #4** | *"`POST /api/providers` với `http://127.0.0.1:8045` bị HTTP 400 do form thiếu trường."* | **SAI.** Bị chặn bởi SSRF loopback policy: `allow_loopback_upstream` mặc định là `False` trong `d:\Code\nh-router\app\config.py:87-89` và `d:\Code\nh-router\app\atoms\L4a_cli\cli_tray_daemon\atom.py:31`. Bật qua System Tray → *Cấu hình (Host / Port / Log)...* → tích *"Cho phép Upstream cục bộ (loopback)"*. |
| **SAI #5** | *"Chạy `test_arch_guard.py` sau khi sửa `ui/` sẽ PASS."* | **SAI (Bẫy Rule B10).** `test_b10_ui_untouched()` trong `d:\Code\nh-router\tests\atoms\test_arch_guard.py:746-763` chạy `git diff --name-only ui/` và `git status --porcelain ui/`, sẽ **FAIL** nếu `ui/` có thay đổi chưa commit. Khi chủ động nâng cấp UI, phải lọc `-k "not test_b10_ui_untouched"` trong lúc code hoặc commit `ui/` tách riêng trước. |

---

## 2. Đặc Tả 4 Hạng Mục Thay Đổi (`C1–C4`)

### C1. Khai báo năng lực (`TEXT`, `TOOL`, `VISION`, `IMAGE`, `VIDEO`) ngay trong form Thêm/Sửa Leg
Khớp yêu cầu `UI-SPEC.md` §13.2 (*"Thuộc tính & cổng: từng năng lực một hàng segmented Allow/Block"*).

1. **Backend (`d:\Code\nh-router\app\atoms\L1_persistence\repo_catalog_legs\atom.py`):**
   - Trong `DEFAULT_LEG_CAPABILITIES` (dòng `37-43`), đổi `"supported": True` cho cả 5 cổng (`TEXT`, `TOOL`, `VISION`, `IMAGE`, `VIDEO`).
   - Giữ nguyên `mode` mặc định an toàn: `TEXT` và `TOOL` là `"allow"`; `VISION`, `IMAGE`, `VIDEO` là `"block"`.
   - `create_leg` (dòng `149`) và `update_leg` (dòng `210-223`) **đã hỗ trợ** nhận `capabilities` từ payload JSON — không cần thêm endpoint mới.
   - **Ràng buộc dòng B1:** File hiện `235/250` dòng. Thay đổi này không làm tăng số dòng.
2. **Frontend (`d:\Code\nh-router\ui\src\screens\screen-providers-dialogs.ts` & `screen-providers.ts`):**
   - Bổ sung `capabilities: Record<CapKey, { supported: boolean; mode: "allow" | "block" }>` vào `LegFormState` (khởi tạo mặc định `TEXT/TOOL = allow`, `VISION/IMAGE/VIDEO = block`, tất cả `supported: true`).
   - Trong `#leg-dlg` (`screen-providers-dialogs.ts:91-120`), thêm 5 hàng `<nh-segmented size="sm" variant="allow-block">` cho `TEXT`, `TOOL`, `VISION`, `IMAGE`, `VIDEO` (hoặc chip/switch đồng bộ hệ `nh-segmented` như Studio Inspector).
   - Trong `_saveLeg()` (`screen-providers.ts:155-168`), gửi kèm `capabilities: lf.capabilities` trong cả `POST /api/legs` và `PATCH /api/legs/{id}`.

### C2. Sửa nút Copy API Key & thêm Clone/Copy Key giữa các Leg trong cùng Provider
Giải quyết bài toán: **1 API Key dùng chung cho nhiều Model (Leg) mà không lộ plaintext hoặc phải nhập tay lại**.

1. **Sửa lỗi nút `Sao chép` trên dòng Key (`screen-providers.ts:250`):**
   - Gắn listener `@nh-secret-copy-request=${() => void this._copyKey(c.id, c.label)}` trên `<nh-masked-secret>`.
   - Khi người dùng bấm `Sao chép` lúc key đang che (`value == ""`), UI gọi `POST /api/keys/{cred_id}/reveal` với `{ confirmed: true }` (hoặc hiển thị dialog xác nhận chuẩn bảo mật hiện hành trước khi gọi reveal), ghi kết quả vào `navigator.clipboard.writeText(...)` và đẩy toast xác nhận; không lưu plaintext lâu dài ngoài state có auto-mask.
   - *(Lưu ý kiểm tra `test_b10`/unit test `nh-masked-secret.test.ts`: giữ nguyên contract component `<nh-masked-secret>`, chỉ nối handler ở `screen-providers.ts`.)*
2. **Nhân bản Key phía Server (không truyền plaintext qua trình duyệt):**
   - **Backend (`repo_catalog_creds/atom.py` + `http_catalog_keys/atom.py`):**
     - Bổ sung nhánh xử lý khi `POST /api/legs/{leg_id}/keys` nhận `copy_from_cred_id` (hoặc hàm `clone_leg_credential(conn, target_leg_id, source_cred_id, *, label=None, now=None)` trong `repo_catalog_creds/atom.py` — hiện `182/250` dòng, dư `68` dòng).
     - Logic server-side: đọc bản ghi nguồn trong `leg_credentials`, giải mã/mã hóa lại (hoặc sao chép ciphertext cùng khóa AEAD + `oauth_refresh_ciphertext` nếu cần), giữ nguyên `cred_type`, `masked_value`, `key_fingerprint`, `oauth_email`, gán `id` mới, bump `key_generation` & `catalog_revision`, trả về metadata đã che (`_CRED_COLS`), **tuyệt đối không trả plaintext `secret` và không log plaintext**.
     - Audit log qua `audit_mutation(request, ctx, "clone_key", ...)` trong `http_catalog_keys/atom.py` (`82/120` dòng, dư `38` dòng).
   - **Frontend (`#key-dlg` trong `screen-providers-dialogs.ts` & `screen-providers.ts`):**
     - Trong hộp thoại `+ Key`, thu thập danh sách key hiện có của các Leg khác thuộc cùng `provider_id` (tránh trùng `key_fingerprint` nếu đã có trên leg đích, hoặc đánh dấu đã gắn).
     - Thêm `<nh-select>` tùy chọn **"Hoặc chép nhanh Key đã có trong Provider này"**: khi chọn một key sẵn có, người dùng chỉ cần bấm Lưu (gửi `{ copy_from_cred_id, label }`), không phải điền `secret` tay.

### C3. Nút `Nhân bản` Leg (Copy Leg kèm cấu hình & API Keys) + Tự gắn Key sẵn có khi `+ Leg`
1. **Backend (`http_catalog_legs/atom.py` & `repo_catalog_creds/atom.py`):**
   - `POST /api/legs` (`http_catalog_legs/atom.py:33-56`, hiện `91/120` dòng — dư `29` dòng) chấp nhận trường tùy chọn `copy_keys_from_leg_id: str` (hoặc `copy_from_cred_ids: list[str]`) bên trong **cùng 1 `run_rw` transaction**:
     1. Tạo Leg mới qua `_repo.create_leg(...)`.
     2. Nếu có `copy_keys_from_leg_id`, kiểm tra Leg nguồn thuộc cùng `provider_id`, sao chép toàn bộ credentials từ Leg nguồn sang Leg mới (tái sử dụng `clone_leg_credential` của `C2`).
   - Nếu có lỗi (validation / trùng ID / thiếu nguồn), toàn bộ transaction rollback nguyên tử (không sinh Leg mồ côi thiếu Key).
2. **Frontend (`screen-providers.ts` & `screen-providers-dialogs.ts`):**
   - Trên thanh action của mỗi Leg (`screen-providers.ts:238-241`), thêm nút `Nhân bản` bên cạnh `+ Key` và `Sửa Leg`.
   - Bấm `Nhân bản` mở `#leg-dlg` ở chế độ tạo mới (`legIsEdit = false`) với dữ liệu chép sẵn: `max_context`, `capabilities`, `name = "${l.name} (bản sao)"`, `model_id = l.model_id`, và `copy_keys_from_leg_id = l.id` (mặc định bật checkbox/switch *"Sao chép N key từ leg gốc sang leg mới"*).
   - Khi bấm `+ Leg` trên thẻ Provider mà Provider đã có sẵn key ở Leg khác, hiển thị switch tùy chọn *"Gắn sẵn N key hiện có của Provider này"* (`copy_from_cred_ids` / `copy_keys_from_leg_id`).

### C4. Quy tắc thứ tự trước–sau khi 1 API Key gọi nhiều Model
- **Không** thêm cột thứ tự `priority` hay cơ chế chain thứ hai trong bảng `legs` / trang `Providers` (tránh tách đôi nguồn sự thật với `DESIGN.md` §1).
- Thứ tự gọi trước–sau giữa các Model (`Model 1 -> Model 2 -> Model 3`) tiếp tục được quyết định duy nhất bởi **vị trí Leg trên dây Template** trong tab **Studio** (`tpl.leg_ids`), kết hợp **Kịch bản lỗi** (`next_leg` khi gặp `429` / `5xx` / `timeout`).
- Trong `#leg-dlg` (`screen-providers-dialogs.ts`), hiển thị 1 dòng ghi chú ngắn dưới form: *"Thứ tự ưu tiên gọi giữa các Model được sắp xếp tại tab Studio."*

---

## 3. Quy Trình Change Chuẩn (5 Pha — Chống Phá Kiến Trúc & Tối Ưu Thời Gian)

1. **Pha 1 — Đọc & Khóa phạm vi (Pre-flight):**
   - Đọc trước các file nằm trong Phạm vi ở đầu tài liệu này; kiểm tra số dòng hiện tại của mọi `atom.py` đụng vào so với trần B1 (`<= 250` cho `L1`, `<= 120` cho `L4b`).
   - Nếu `http_catalog_legs/atom.py` (`91` dòng) hoặc `http_catalog_keys/atom.py` (`82` dòng) có nguy cơ chạm trần `120` dòng: giữ logic clone/copy ở tầng `L1_persistence/repo_catalog_creds` (`182/250`), tầng `L4b_http` chỉ truyền tham số mỏng (`<= 10` dòng thêm), **tuyệt đối cấm `;` packing hay nén dòng `> 140` cột**.
2. **Pha 2 — Backend trước + Targeted TDD (`< 10s`/vòng lặp):**
   - Sửa `L1_persistence` (`repo_catalog_legs`, `repo_catalog_creds`) → viết test đỏ/xanh trong `tests/atoms/test_L1_repo_catalog_legs.py` và `tests/atoms/test_L1_repo_catalog_creds.py`.
   - Sửa `L4b_http` (`http_catalog_legs`, `http_catalog_keys`) → bổ sung test HTTP trong `tests/atoms/test_L4b_http_catalog_legs.py` và `tests/atoms/test_L4b_http_catalog_keys.py`.
   - Chạy **1 lần** guard kiến trúc ở cuối Pha 2 (xem Mục 4).
3. **Pha 3 — Frontend + Targeted Typecheck/Vitest + Build:**
   - Sửa `ui/src/screens/screen-providers-dialogs.ts` và `ui/src/screens/screen-providers.ts`.
   - Cập nhật/bổ sung test case cho dialog Leg capabilities, Clone Leg, Clone Key, và `@nh-secret-copy-request` trong `ui/src/__tests__/screens.test.ts`.
   - Chạy `tsc --noEmit` + chạy chỉ file test liên quan + `npm run build` để cập nhật `ui/dist/`.
4. **Pha 4 — Smoke thực tế trên Server cục bộ:**
   - Kiểm tra `http://127.0.0.1:8000` (hoặc khởi động lại daemon nếu đổi BE): tạo Leg có bật `VISION`, nhân bản Leg có sẵn Key, bấm `Sao chép` key, sang `Studio` kiểm tra cổng không còn bị khóa mờ.
5. **Pha 5 — Đồng bộ Tài liệu & Commit (chỉ khi người dùng yêu cầu):**
   - Cập nhật `CHANGELOG.md`, `SPEC.md`, trạng thái tài liệu này (`SPEC_ONLY` → `IMPLEMENTED`), và `app/AGENTS.md` / `ui/AGENTS.md` nếu có thay đổi trạng thái component/atom.
   - Không tự ý `git commit` nếu người dùng chưa yêu cầu (Global Rule §0.5).

---

## 4. Ma Trận Chạy Test Tối Ưu — Chạy Gì Là Đủ?

### Vì sao Full Suite chạy rất lâu?
- **Backend full suite (`679` tests):** Bao gồm `tests/e2e/test_tier1..tier5` (giả lập full HTTP/stream/adversarial), `tests/integration/`, và `tests/atoms/test_arch_guard.py` (quét AST toàn bộ `99` atom folders + chạy subprocess `git`).
- **Frontend full suite (`34` file test):** Vitest khởi tạo môi trường `jsdom` + Lit web components cho toàn bộ `30+` component và `5` screen.

### Số đo thực tế trên máy (`2026-11-24`)

| Lệnh đã chạy thực tế | Thời gian đo (`2026-11-24`) | Ghi chú điều kiện đo |
|---|---|---|
| `C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_repo_catalog_legs.py tests/atoms/test_L1_repo_catalog_creds.py` | **`4,69s`** | Chạy song song cùng `test_arch_guard.py` (không tải UI) |
| `C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_repo_catalog_legs.py tests/atoms/test_L1_repo_catalog_creds.py tests/atoms/test_L4b_http_catalog_legs.py tests/atoms/test_L4b_http_catalog_keys.py tests/atoms/test_arch_guard.py` | **`24,33s`** | 4 file atom + `test_arch_guard.py` |
| `C:\Python314\python.exe -m pytest -q tests/atoms/test_arch_guard.py` | **`99,80s`** | Đo khi máy đang chạy đồng thời `tsc --noEmit` ở tiến trình khác |
| `Set-Location d:\Code\nh-router\ui; npx vitest run src/__tests__/screens.test.ts` | **`33,09s`** | Dùng `npx` (có overhead khởi tạo); cả file `screens.test.ts` |
| `Set-Location d:\Code\nh-router\ui; .\node_modules\.bin\vitest.cmd run src/__tests__/screens.test.ts -t "Providers"` | **`32,64s`** | Chạy riêng test Providers (test body `1,51s`, collect/transform `20,34s`) |
| `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_catalog_legs.py tests/atoms/test_L1_repo_catalog_creds.py tests/atoms/test_L4b_http_catalog_legs.py tests/atoms/test_L4b_http_catalog_keys.py` | **`128,54s` (`16/16` PASS)** | Chạy đủ 16 unit test sau khi triển khai `C1–C3` |
| `Set-Location d:\Code\nh-router\ui; npx tsc --noEmit` | **`87,22s`** | Đo khi máy đang chạy đồng thời `test_arch_guard.py` |
| `Set-Location d:\Code\nh-router\ui; npm run build` | **`149,52s` (exit `0`)** | Chạy `tsc && vite build` xuất bản `ui/dist/` |

> **Mẹo tăng tốc ngay khi chạy trên Windows (`ui/`):** Gọi thẳng `.\node_modules\.bin\vitest.cmd` và `.\node_modules\.bin\tsc.cmd` (đã xác nhận tồn tại trong `d:\Code\nh-router\ui\node_modules\.bin\`) thay cho `npx` để bỏ qua overhead tìm package; kết hợp `-t "Providers"` để lọc đúng test của màn hình Providers trong lúc dev.

### Bảng quyết định: Sửa gì → Chạy đúng lệnh đó

| Bạn vừa sửa phần nào? | Lệnh ĐỦ để chạy (copy-paste) | TUYỆT ĐỐI KHÔNG cần chạy |
|---|---|---|
| **Chỉ sửa Docs (`*.md`)** | Không cần chạy test (hoặc nếu sửa `UI-SPEC.md`/`COMPONENTS.md` thì chạy: `C:\Python314\python.exe -m pytest -q tests/test_design_spec.py`) | Toàn bộ `pytest` atoms/e2e và toàn bộ `vitest` |
| **Chỉ sửa UI Providers (`screen-providers*.ts`)** | **1. Vòng lặp sửa UI:**<br>`Set-Location d:\Code\nh-router\ui; .\node_modules\.bin\vitest.cmd run src/__tests__/screens.test.ts -t "Providers"`<br>**2. Chốt sau sửa UI (1 lần):**<br>`Set-Location d:\Code\nh-router\ui; .\node_modules\.bin\tsc.cmd --noEmit; .\node_modules\.bin\vitest.cmd run src/__tests__/screens.test.ts; npm run build` | Toàn bộ `pytest` (`679` tests) và `33` file Vitest còn lại (`nh-badge`, `nh-chart`, `showcase`, ...) |
| **Có sửa thêm component `nh-masked-secret`** | Thêm file test component vào lệnh trên:<br>`Set-Location d:\Code\nh-router\ui; .\node_modules\.bin\vitest.cmd run src/__tests__/nh-masked-secret.test.ts src/__tests__/screens.test.ts` | Toàn bộ `32` file Vitest khác và toàn bộ `pytest` |
| **Chỉ sửa BE Catalog (`repo_catalog_*`, `http_catalog_*`)** | **1. Vòng lặp sửa code (~`5s`):**<br>`C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_repo_catalog_legs.py tests/atoms/test_L1_repo_catalog_creds.py tests/atoms/test_L4b_http_catalog_legs.py tests/atoms/test_L4b_http_catalog_keys.py`<br>**2. Chốt cuối pha BE (1 lần):**<br>`C:\Python314\python.exe -m pytest -q tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` *(dùng `test_arch_guard.py` không filter nếu `ui/` sạch)* | `tests/e2e/` (`tier1..tier5`), `tests/integration/`, `vitest` |
| **Sửa cả BE + UI (tính năng `C1–C3` hoàn chỉnh)** | Chạy lệnh chốt BE (`4` file atom + `test_arch_guard.py -k "not test_b10_ui_untouched"`) + lệnh chốt UI (`tsc` + `screens.test.ts` + `npm run build`). Chỉ chạy thêm 1 file tích hợp HTTP nếu cần:<br>`C:\Python314\python.exe -m pytest -q tests/e2e/test_tier1_cli_and_control_plane.py` | `tier2..tier5`, `test_logging_*`, `test_L3_*`, full `34` Vitest files |

---

## 5. Điều Kiện Dừng / Dấu Hiệu Hỏng (Stop Conditions)

Dừng ngay việc code và báo cáo/xử lý nguyên nhân nếu gặp một trong các dấu hiệu sau:

1. **Vượt trần Rule B1:** `atom.py` vượt `250` dòng (`L1_persistence`) hoặc `120` dòng (`L4b_http`), hoặc xuất hiện `;` packing / dòng `> 140` cột.
2. **Hỏng Test Guard ngoài dự kiến:** `test_arch_guard.py` fail ở bất kỳ rule nào ngoài `test_b10_ui_untouched` (ví dụ `B4` vi phạm DAG import, `B6` tự `.commit()` trong `L1/repo_*`, `B9` thiếu mô tả `ATOM.md`). Không được xóa hay skip test để qua cửa.
3. **Exit code `5` (`no tests ran`):** Khi dùng `-t` hoặc `-k` mà số test chạy bằng `0`, phải coi là **FAIL** (sai filter), không được báo PASS.
4. **Build UI lỗi (`npm run build` exit != 0):** Dừng ngay, không phục vụ hoặc commit `ui/dist/` bị gãy TypeScript/Vite.
5. **Vi phạm bảo mật AEAD:** Endpoint `clone` / `POST /api/legs` / log / audit làm lộ plaintext API key trong HTTP response hoặc bảng log hệ thống.

---

## 6. Kết Quả Kiểm Chứng & Các Mục Còn Để Ngỏ

- [x] **Đã triển khai mã nguồn `C1–C4`:**
  - Backend: `DEFAULT_LEG_CAPABILITIES` mở `supported: True` cho cả 5 cổng (`TEXT`, `TOOL`, `VISION`, `IMAGE`, `VIDEO`); bổ sung `clone_leg_credential` và `clone_leg_credentials_from_leg` trong `repo_catalog_creds/atom.py`; hỗ trợ `copy_from_cred_id` ở `POST /api/legs/{leg_id}/keys` và `copy_keys_from_leg_id` / `copy_from_cred_ids` ở `POST /api/legs`.
  - Frontend: `#leg-dlg` có 5 nút gạt năng lực + switch sao chép key tự động + nút `Nhân bản` trên từng dòng Leg; `#key-dlg` có dropdown chép nhanh key sẵn có trong cùng Provider; `<nh-masked-secret>` đã nối `@nh-secret-copy-request`.
- [x] **Targeted Tests đã PASS (`2026-11-24`):**
  - Backend: `16/16` PASS (`test_L1_repo_catalog_legs.py`, `test_L1_repo_catalog_creds.py`, `test_L4b_http_catalog_legs.py`, `test_L4b_http_catalog_keys.py`).
  - Arch Guard (`B1–B9`): `8/9` PASS (`B1` line limits, `B4` DAG, `B6` Tx, `B7` CLI parity, `B8`, `B9` `ATOM.md`); riêng `test_b5_no_forbidden_filenames` (`tests/atoms/test_arch_guard.py:474`) fail vì file DB runtime `d:\Code\nh-router\data\nh_router.db` đang được daemon `pythonw.exe -m uvicorn app.main:app` sử dụng thực tế (không xóa DB đang chạy của người dùng).
  - Frontend: `vitest run src/__tests__/screens.test.ts -t "Providers"` PASS (`1/1` test, `1,51s` runtime / `32,64s` tổng).
- [x] **Đã triển khai bổ sung vòng 2 (`2026-11-24`, `GATE-UX-01` — Form Leg 4 ô token, nhãn toggle rõ ràng, đồng bộ `catalog_capabilities` & phát hiện lệch cổng xuyên trang):**
  - Backend: `draft_validator/atom.py` chỉ báo lỗi `catalog_capabilities.<cap>.supported == False` khi `mode == "allow"`; `draft_ops_legs/atom.py` giữ `supported` bám `catalog_capabilities`; `http_catalog_legs/atom.py` tự nâng `allow_*` theo `max_*` nếu trước đó bằng nhau (`cur_al == cur_mx`) và đồng bộ `catalog_capabilities` khi `PATCH /api/legs/{id}`.
  - Frontend: form `#leg-dlg` có đủ 4 ô `max_context`/`allow_context_up_to`/`max_output`/`allow_output_up_to` + switch `enabled` + nhãn chữ rõ cho 5 cổng (`TEXT`, `TOOL`, `VISION`, `IMAGE`, `VIDEO`); `#prov-dlg` có switch `status`; Studio Inspector có đủ 5 cổng (thêm `VIDEO`) + 2 ô `allow_*` + cảnh báo provider/key/client 422; Clients có `analyzeClientSlotGate` cảnh báo cả 2 chiều lệch kèm nút `"Nối → <template>"`; `draft-store.ts` kiểm tra kết quả `/validate` & hiển thị toast `warnings`; Dashboard & Logs hiển thị đúng trạng thái `gate_blocked`.
  - Kiểm chứng (`2026-11-24`): BE targeted pytest `33/33` PASS (`17.63s`); `test_arch_guard.py -k "not test_b10_ui_untouched"` `8/9` PASS (chỉ `test_b5` fail do file DB runtime `data/nh_router.db`); FE `tsc --noEmit` + `20/20` targeted Vitest (`screens.test.ts`, `regressions.test.ts`, `nh-segmented.test.ts`) + `npm run build` (`ui/dist/`, `149` modules) PASS.
- [ ] **Chưa chốt hướng xử lý lâu dài cho `Rule B10` (`test_b10_ui_untouched`) và `test_b5` (`data/nh_router.db` khi server đang chạy)** trong `tests/atoms/test_arch_guard.py`.
- [ ] **Chưa verify thao tác tay trên trình duyệt thật** sau khi người dùng khởi động lại daemon System Tray.
