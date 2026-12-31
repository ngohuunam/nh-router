# Changelog

Tất cả thay đổi đáng chú ý của dự án `nh-router` được ghi nhận tại đây theo chuẩn [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.9.46] — 2026-12-30

> Agent: **Codex** · Session Ref: `01a2ca85-a7b2-7193-b3d5-2b21f3d8d560` · Agent-Ref: `codex/01a2ca85-a7b2-7193-b3d5-2b21f3d8d560`

> Agent: **Codex** · Session Ref: `01a2c517-524e-7723-a7b3-fe7cfad9fb1e`

### Fixed
- `app/atoms/L3_protocol_bridge/client_model_catalog/atom.py`: OpenAI `GET /v1/models` và Gemini `GET /v1beta/models` cùng trailing slash chuyển từ all-or-error sang best-effort theo Client. Các nguồn chạy độc lập đồng thời trong deadline tổng 30 giây; bỏ nguồn offline/network/HTTP/parse/decrypt lỗi hoặc chưa hoàn thành khi hết hạn, giữ kết quả khỏe đã xong theo thứ tự nguồn ban đầu, dedup ID rồi nối aliases enabled/valid của Client. Không có nguồn hoặc mọi nguồn đều lỗi vẫn HTTP 200 aliases/empty; không source 502/504. Lỗi nội bộ bất ngờ vẫn safe `502 upstream_model_listing_failed`, không công khai URL/payload/secret. External cancellation đóng toàn bộ task con trước khi truyền ra ngoài.
- `app/atoms/L3_protocol_bridge/upstream_model_catalog/atom.py`: GET listing tách khỏi `_probe_slot` (global semaphore/lock từng provider của POST inference model-check), để nguồn treo không chặn nguồn khỏe cùng provider hoặc provider khác. Giữ validation, SSRF pinning, auth, deadline/body/model bounds, cancellation và interface; POST inference/probe giữ nguyên. Auth/scoping, inference/cache/retry, credential availability/config/runtime và Native CloudCode virtual catalog riêng không đổi.

### Docs
- Đồng bộ `app/__init__.py`, `pyproject.toml`, `ui/package.json` và hai root versions trong `ui/package-lock.json` lên `0.9.46`, giữ dependency tree; rebuild `ui/dist/` để bundle hiển thị version mới.
- Cập nhật phần hiện hành trong `README.md`, `SPEC.md` §2.1/Bug Fix Matrix, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, `docs/backend/CLIENT-ROUTE-POLICY.md`, `docs/guides/USER-GUIDE.md` và ATOM của `http_proxy`/`http_cloudcode_proxy` theo contract best-effort. Giữ historical receipts; README không có badge test để đổi, không relabel số full-suite lịch sử thành 128/128.
- `docs/backend/CLIENT-UPSTREAM-MODELS-PLAN.md` vẫn DONE ở `0.9.45`, đánh dấu riêng all-or-error đã được `CLIENT-MODELS-BEST-EFFORT-PLAN.md` thay thế. Append correction §9 vào hồ sơ `INV-20261230-001-client-model-discovery-muse-offline.md` và entry correction trong `docs/investigations/INDEX.md`, giữ nguyên số đo A6/Muse và kết luận tại mốc điều tra 0.9.45.
- Nhận định SAI → ĐÚNG: nguồn Muse offline không còn làm mất catalog A6 khỏe; slot POST không còn làm GET listing tuần tự hoặc giữ chỗ chặn nguồn khỏe. `OPERATIONS.md`, CLI-GUIDE, UI-SPEC, schema/deploy docs không đổi ở B vì không đổi CLI/UI source, schema, cấu hình hay vòng đời server. A/R1 ATOM, tests, EVIDENCE, ledger và workers do vai khác sở hữu, B không sửa.

### Verified
- Kiểm tra trước commit ngày 2026-12-31 cho các bản 0.9.41–0.9.46 trên Windows. Pytest đạt 436 test trong 228,06 giây, tách B10 để chạy sau commit khi cây UI sạch. Vitest đạt 141/141 test thuộc 17 file trong 41,79 giây. Build UI đạt 236 module, đã xác nhận bundle `0.9.46`. [Lệnh và phạm vi](docs/EVIDENCE.md).
- Gate #2 ngày 2026-12-30 đạt `195 passed, 1 deselected in 77.95s`, exit 0. B1–B9 và design/version đạt. B10 kiểm tra cây UI sạch được tách riêng vì có chỉnh sửa UI. Đã đồng bộ trạng thái trong SPEC, CLIENT-ROUTE-POLICY, plan 0.9.45, hồ sơ INV-20261230-001 và ATOM liên quan theo [bằng chứng](docs/EVIDENCE.md).
- Receipt final A Verify do Coordinator bàn giao ngày 2026-12-30: `python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L4b_client_model_discovery.py` → `128 passed in 16.44s`, exit 0 (Client 38 / helper 6 / HTTP 84).
- Receipt R1 Verify cùng command/phạm vi do Coordinator bàn giao: `128 passed in 17.21s`, exit 0. Không cộng hai run hoặc suy thành full suite; B không chạy pytest.
- B / Impl, 2026-12-30: `npm --prefix ui run build` → `nh-router-ui@0.9.46`, `tsc && vite build`, Vite `7.3.8`, `236 modules transformed`, `built in 2.88s`, exit 0. Bundle `main-BHIsgAzW.js`; thời gian 2.88s là Vite, không phải tổng wall/type-check. Standard-library AST/TOML/JSON parsers xác nhận app/project/UI và cả hai lock roots đều `0.9.46`; HTMLParser xác nhận asset references của `index.html`/`showcase.html` tồn tại và main bundle chứa `0.9.46`.

### NOT_VERIFIED
- Bước B không chạy full suite hoặc Vitest.
- Chưa kiểm upstream/Harness live, real OAuth/native CloudCode/devices, rollout/refetch sau deploy. Phiên triển khai ngày 2026-12-30 không commit/push, sửa live DB/config, khôi phục Muse hoặc restart/reload server. GET listing không còn semaphore 2 của POST; số nguồn phụ thuộc Client snapshot và vẫn chịu deadline/body/model bounds, chưa đo concurrency live.

## [0.9.45] — 2026-12-30

> Agent: **Codex** · Session Ref: `01a2c4c0-b670-7e92-8875-677fdad400a6`

### Fixed
- `L3_protocol_bridge/client_model_catalog` và hai HTTP atom `http_proxy` / `http_cloudcode_proxy`: OpenAI `GET /v1/models`, Gemini `GET /v1beta/models` cùng trailing slash xác thực Client enabled trước khi listing. Trả ordered union upstream từ provider/key usable của dây mặc định và policy enabled/valid của Client (gồm subchains), khử trùng source/ID, giữ routing aliases của Client; không fallback model ID của leg toàn repo. Không chuyển Client token upstream; tái dùng SSRF pinning, auth và bounded reads hiện hữu.
- Tổng deadline 30 giây, all-or-error: một source lỗi trả generic `502 upstream_model_listing_failed`; deadline tổng trả `504 upstream_model_listing_timeout`. Cancellation đóng pending request; không trả success thiếu nguồn. Discovery không tạo routing leg hoặc đổi inference model/cache/retry/config/runtime.

### Docs
- Correction C / Wave 1 / Test-Unblocker: sửa `app/atoms/L4b_http/http_proxy/ATOM.md` §5 theo receipt B/E2E đã hoàn thành, giữ historical receipts và Gate/live NOT_VERIFIED; đồng bộ nhãn phụ `SPEC.md` thành `v0.9.45-greenfield` để trạng thái release nhất quán. Agent: **Codex** · Session Ref: `codex/20261230-041112`.
- `docs/investigations/cases/INV-20261230-001-client-model-discovery-muse-offline.md`, `INDEX.md` và `docs/EVIDENCE.md`: ghi điều tra live Fetch 502 của `cli-uncen`; A6 trả 197 models nhưng IMAGE source Muse ở `127.0.0.1:18610` từ chối kết nối (10061), làm discovery all-or-error thất bại. Không sửa code, contract, live assignment hoặc restart; README/SPEC/AGENTS giữ nguyên vì behavior vẫn đúng hợp đồng `0.9.45`. Agent: **Codex** · Session Ref: `01a2c517-524e-7723-a7b3-fe7cfad9fb1e`.
- Đồng bộ `app/__init__.py`, `pyproject.toml`, `ui/package.json` và hai root version trong `ui/package-lock.json` lên `0.9.45`; giữ dependency tree. Đồng bộ README/SPEC và ba AGENTS, `CLIENT-ROUTE-POLICY.md`, `USER-GUIDE.md` cùng ba ATOM receipts A/B để agent phân biệt catalog upstream với model leg.
- Nhận định SAI → ĐÚNG: OpenAI từng lấy mọi model leg enabled toàn repo, Gemini từng chỉ lấy Antigravity legs; hai GET nay dùng chung catalog theo Client đã auth. Native CloudCode vẫn giữ virtual catalog purpose-specific, hiện chưa Client-scoped; đã audit code ở B, chưa live.
- `OPERATIONS.md` không đổi: chưa mô tả discovery, không thay vận hành/cấu hình. CLI-GUIDE, UI-SPEC và tài liệu schema/deploy không đổi vì CLI, UI source, schema và vòng đời server không đổi ở C. Giữ mọi historical version/receipt.

### Verified
- Receipt A độc lập được Coordinator bàn giao: `python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py` → `30 passed in 3.20s`, exit 0 (27 mới + 3 hiện hữu).
- Receipt B độc lập được Coordinator bàn giao: `python -m pytest -q tests/atoms/test_L4b_client_model_discovery.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_L4b_http_cloudcode_proxy.py tests/integration/test_client_routing_policy.py tests/integration/test_studio_model_change.py tests/integration/test_app_main.py` → `76 passed in 32.93s`, exit 0 (33 HTTP cases mới + regression). Targeted E2E B: `6 passed in 17.23s`, exit 0. Không cộng các run lặp, không claim full suite.
- C / W1 / Impl, 2026-12-30: `npm --prefix ui run build` → `nh-router-ui@0.9.45`, `236 modules transformed`, `built in 2.95s`; exit 0, wall `17.258s`. Sinh lại `ui/dist/`, bundle `main-BqMWoMHj.js`. `python -m pytest -q tests/test_design_spec.py` → `15 passed in 3.12s`; exit 0, wall `5.444s`. Gate độc lập chưa chạy tại bước C.

### NOT_VERIFIED
- Upstream/Harness live, real OAuth, native CloudCode live và Client scoping native, thiết bị/browser variants, reload/deployment; không chạm live DB/secrets hoặc restart server. Không chạy full suite/Vitest vì C không đổi UI source. Dừng khi writer khác đổi version, verify lỗi hoặc cần sửa ngoài ownership C.

## [0.9.44] — 2026-12-26

### Added
- Providers → **Thay câu prompt (JSON)** hỗ trợ boolean tùy chọn `deduplicate` cho từng rule. Khi bật, giữ câu đích đầu tiên đã có trên toàn phạm vi; nếu chưa có đích thì thay lần `find` đầu tiên, sau đó xóa các bản `find`/đích còn lại. `replace` rỗng chỉ xóa mọi lần `find`; mặc định hoặc `false` giữ hành vi thay thế cũ.
- Hỗ trợ OpenAI Chat/Responses, Anthropic và Gemini sau dịch giao thức. Chỉ xét text system/developer theo mặc định, user khi `scope=all`; không sửa assistant/model, tool, reasoning/ciphertext, Gemini thought hoặc media. Telemetry chỉ ghi protocol, rule ID và số lần thay/xóa.

### Changed
- Gợi ý trong form Provider nêu rõ cách chống trùng và mặc định tắt; giữ JSON đã lưu khi đọc/sửa Provider.
- Thay system prompt có thể làm miss prompt cache. Chưa kiểm upstream live.

### Verified
- Backend prompt replacement/catalog/provider CRUD/translator: **127 passed**; UI Vitest **63 files / 350 tests PASS**; `npm run build` **236 modules**.
- Version/design/architecture gates: **24 passed, 1 deselected** (B10 bỏ qua vì phiên này sửa UI). `git diff --check` không phát hiện lỗi whitespace.

## [0.9.43] — 2026-12-26

### Added
- Providers: mỗi thẻ credential có tay nắm kéo dọc và hai nút lên/xuống để đổi thứ tự gọi key trong leg; thứ tự mới được lưu bền qua `POST /api/legs/{leg_id}/keys/reorder`. Hỗ trợ cả API key lẫn tài khoản OAuth, giữ thứ tự khi tải lại trang, vô hiệu hóa nút ở biên và có phương án bàn phím không cần kéo thả.
- Providers: công tắc native `role="switch"` bật/tắt từng API key (PATCH credential hiện có), giữ nút **Kích hoạt lại** cho luồng cũ. Thông báo thành công/lỗi bằng toast và khóa thao tác khi đang lưu.
- Backend: `repo_catalog_policy.reorder_leg_credentials` kiểm tra quyền ghi, yêu cầu gửi đủ mọi credential hiện có của leg, không rỗng/không trùng/không lạ, rồi cập nhật `sort_order` tuần tự trong một transaction. Không thêm bảng hay migration.

### Changed
- UI cập nhật lạc quan thứ tự/trạng thái để phản hồi ngay; API trả danh sách chuẩn hóa thì dùng kết quả đó, lỗi thì hoàn tác, báo toast và tải lại catalog. Kéo thả dùng pointer capture, marker trước/sau và dọn trạng thái khi thả/hủy/rời màn hình.
- Không thay đổi định tuyến, Error Script, gate hay cache identity: đổi thứ tự chỉ đổi ưu tiên gọi key theo thứ tự đã lưu; bật/tắt chỉ đổi trạng thái sẵn có của credential.

### Verified
- Vitest **63 files / 350 tests PASS**; `npm run build` **236 modules**, bundle `0.9.43`; pytest các module catalog/reorder/HTTP/arch guard cùng design/version **85 passed, 1 deselected** (B10 loại có chủ ý vì có sửa UI).
- Chromium production **4/4** cấu hình (1440px sáng/tối, 1024px sáng, 390px sáng): toggle bật/tắt qua PATCH, nút lên/xuống, kéo thả, marker/cleanup, rollback khi API reorder lỗi 500, không tràn ngang, vùng chạm coarse 44px, không lỗi console ngoài 500 cố ý của mock. Chưa kiểm screen reader/thiết bị cảm ứng thật, forced-colors thủ công; không restart backend live. Ảnh/kết quả: `artifacts/provider-key-order-qa/`.

## [0.9.42] — 2026-12-25

### Added
- Clients: thêm lựa chọn **Không dùng** cho từng loại tùy chọn `VISION` / `IMAGE` / `VIDEO`, lưu bền theo client qua `unused_capabilities` (cột `unused_capabilities_json`, REST PATCH, `/api/routing/state`). Clients và Studio không còn banner, dòng đếm hay cảnh báo “chưa nối” cho loại đã miễn; loại đã gán template không hiện lựa chọn này. `TEXT_TOOL` không được miễn.
- Hợp đồng an toàn: miễn chỉ là ý định phía UI/catalog. Không xóa assignment, không tạo dây và runtime vẫn từ chối HTTP 422 nếu request thực sự gửi tới loại chưa nối.

### Changed
- Bảng Clients gọn hơn cho màn hình desktop: bỏ cột token và số liệu 24h khỏi hàng; token vẫn xem/sao chép/xoay vòng trong hộp thoại **Sửa**, còn Logs và Dashboard giữ số liệu. Bảng cuộn dọc trong vùng riêng, giữ tiêu đề cột và cột **Client** dính khi cuộn ngang để luôn nhận ra dòng.
- Commit/undo gán template tự gỡ waiver tương ứng của client; các thay đổi waiver liên tiếp trên cùng client được tuần tự hóa, và gán template lại sẽ gỡ waiver trước khi ghi draft.

### Verified
- Vitest **62 files / 345 tests PASS**; `npm run build` **236 modules**, bundle `0.9.42`; backend CRUD/draft/HTTP/arch guard và design spec **66 passed, 1 deselected** (B10 loại có chủ ý vì có sửa UI).
- Chromium production kiểm 4 cấu hình (1440px sáng/tối, 1024px sáng, 390px sáng): miễn cảnh báo, giữ assignment, vẫn cuộn tới đủ cột, sticky góc header và cột Client, không lỗi console. Chưa kiểm screen reader/thiết bị cảm ứng thật; backend live không được restart trong phiên này.

## [0.9.41] — 2026-12-24

### Added
- Quản lý cảnh báo toast theo user trên trình duyệt hiện tại: nút cảnh báo cạnh bộ chọn user mở hộp thoại **Quản lý cảnh báo**. Hộp thoại ghi nhận các cảnh báo đã gặp, cho bật/tắt từng nhóm, từng dòng hoặc tất cả; tuỳ chọn lưu trong `localStorage` theo user.
- Cảnh báo cấu hình nhiều dòng được tách theo dấu `·`, gom các dòng cùng nội dung (khác Leg ID) thành một nhóm và giữ nguyên các thông báo không phải cảnh báo. Toast bị tắt hoàn toàn không được đẩy vào hàng đợi hiển thị.

## [0.9.40] — 2026-12-23

### Added
- P12 portable backup: Web UI export dùng `POST /api/backup/export`, ZIP không mật khẩu có API key/token đầy đủ để chuyển máy không phụ thuộc master key; UI cảnh báo rõ plaintext credentials và không chứa mật khẩu đăng nhập. GET/legacy ciphertext vẫn giữ yêu cầu cùng key.

## [0.9.39] — 2026-12-23

### Fixed
- Leg Inspector → **Kiểm tra tất cả model…** tách nút đóng thiết lập khỏi hàng câu hướng dẫn; chữ không còn bị ép cạnh nút ở panel hẹp, còn Credential/select giữ luồng dọc và preview/job không đổi.

## [0.9.38] — 2026-12-23

### Fixed
- Leg Inspector → **Kiểm tra tất cả model…** có nút đóng riêng, câu hướng dẫn không bị ép xuống nhiều dòng, khoảng cách viền rõ với phần Chẩn đoán; native select/option đồng bộ cỡ chữ dropdown Dây. Đóng phần thiết lập không làm mất trạng thái/kết quả job đã tạo.

## [0.9.37] — 2026-12-23

### Fixed
- Leg Inspector → **Kiểm tra tất cả model…**: xếp dọc Credential/nguồn cấu hình/nút xem trước và giới hạn kích thước native select theo ô chứa; ID dài không còn đè lên hướng dẫn trong cột 312px. Giữ native keyboard/focus, theme và luồng preview/start.

## [Unreleased]

### Changed
- Routing Studio đặt một nút **Kiểm tra dây** trong header; nút tự preview/start cho toàn bộ dây gồm leg tắt, không cần chọn nguồn hay phạm vi. Hiển thị trạng thái tổng hợp và indicator trên từng leg.
- Indicator kiểm tra trên từng leg dùng lại chấm trạng thái sẵn có của thẻ leg, bỏ badge chữ lặp lại; vẫn giữ tooltip và nhãn ẩn cho trạng thái đang chạy/đạt/lỗi/bỏ qua.

### Tests
- Backend coordinator phủ chạy song song, deadline và hủy job; UI Studio phủ chain check tự chạy preview/start, indicator inline và phục hồi job.

### Docs
- Điều tra `req-c4b2699f761541ef8d0d2653f083882b` (`INV-20261222-003`): xác nhận `400 replay_blocked` do `responses_replay._content_error()` từ chối assistant `output_text` chỉ có whitespace ở `input[250]`; không có upstream dispatch. Ghi đề xuất giữ nguyên item/payload nhưng cho qua replay validation và thêm regression. **Chưa sửa source hoặc xác minh runtime live**; không coi là bug đã vá.

## [0.9.32] — 2026-12-23

### Added
- P10 thêm tab **Sao lưu**: export archive, chọn ZIP để preflight và xem diff/coverage/warnings, xác nhận modal riêng trước apply; trạng thái giải thích persist/runtime/browser riêng và giữ nguyên logs đích.
- Nêu phạm vi archive, yêu cầu cùng master key, không gồm logs/secret/session/token; UI chỉ gọi endpoint hiện có bằng auth same-origin.

### Tests
- Vitest `58 files / 323 tests PASS`; production build `233 modules PASS`. Sáu tab di động cùng hàng; hiển thị riêng phạm vi Tray và người dùng UI. Chặn khôi phục khi bản xem trước hết hạn, thiếu thông tin về yêu cầu khóa, sai số liệu thay đổi hoặc máy chủ không xác nhận giữ nhật ký đích.
- Chromium production `6/6` desktop 1440px/mobile 390px + 320px × sáng/tối PASS; mock API toàn bộ, không gọi live server. Kiểm download, file hỏng/key sai, coverage/diff, confirm, keyboard/focus, restore partial/browser-only retry và chặn apply lặp khi mất xác nhận. Bằng chứng: `artifacts/backup-qa/`.
- Modern Web Guidance: dùng native dialog/progress, focus mặc định ở Hủy, để browser quản lý focus/Escape, bố cục intrinsic có thể xuống dòng và không khóa cuộn body. Chưa kiểm screen reader/forced-colors/thiết bị thật.

## [0.9.31] — 2026-12-23

### Added
- P09 browser-storage codec allowlist cho saved scripts/default, Logs presets, theme, collapse, active user và per-user UI preferences. Archive Web chứa `browser/state.json` cùng manifest checksum/coverage; loại sessionStorage, auth/token và unknown keys.
- Restore browser chỉ chạy sau khi server báo persisted; validate payload trước khi ghi và rollback các allowlisted keys đã chạm nếu storage lỗi.

### Tests
- UI Vitest: `57 files / 314 tests PASS`.
- UI build: TypeScript + Vite PASS, `227 modules`, version `0.9.31`.
- Browser live/Chromium không được kiểm trong P09.

## [0.9.30] — 2026-12-23

### Added
- P08 thêm REST quản trị `GET /api/backup/export`, `POST /api/backup/preflight` và `POST /api/backup/apply` trên core backup chung. Chỉ UI admin; mutation dùng guard CSRF/origin; upload ZIP tối đa 256 MiB, không nhận server path.
- Preflight giữ một archive bounded trong RAM tối đa 900 giây, gắn principal/actor/token/digest/target revision; apply xác nhận lại dưới coordinator, chỉ phát audit/SSE metadata sau persist. Download tên file cố định và no-store; logs giữ nguyên, browser coverage `absent`.

### Tests
- P08 REST atom/integration + e2e tier1: `38 passed`; architecture/design/version guard `24 passed, 1 deselected` (B10 loại có chủ đích vì version metadata `ui/` phải đồng bộ).
- UI production build `227 modules`, TypeScript + Vite PASS, version `0.9.30`.

## [0.9.29] — 2026-12-23

### Added
- P07 thêm `nhctl backup export|inspect|import --dry-run|--apply` dùng chung archive/snapshot/preflight/restore core. Export ghi temp sibling rồi atomic replace, mặc định chặn overwrite.
- Apply yêu cầu xác nhận `archive_sha256` và `target_revision` từ dry-run; core revalidate dưới OS process lock và dùng journal/recovery đã có. CLI giữ log đích, báo browser coverage `absent`, không in key/archive.

### Tests
- Backup CLI atom/integration + architecture/design/version: `27 passed, 1 deselected`.
- UI production build `227 modules`, version `0.9.29`.

## [0.9.28] — 2026-12-23

### Added
- P06 restore thay đúng 13 bảng managed và `ui_users.json`/`tray_config.json`; journal cùng recovery archive rollback khi lỗi DB/sidecar/commit, startup tự phục hồi trước khởi tạo DB.
- Receipt phân biệt `persisted`, `runtime_synced`, `recovery_required`; lỗi refresh không phủ nhận commit. Log/audit đích được giữ nguyên.

### Tests
- P06 atom/integration/Tray/architecture/design/version check: `41 passed, 1 deselected`; UI production build `227 modules` (`0.9.28`). Không kiểm rollout/live writers.

## [0.9.27] — 2026-12-23

### Added
- P05 `backup_journal` lưu metadata bounded qua temp cùng volume, fsync và atomic replace; malformed hoặc interrupted journal giữ traffic đóng.
- `backup_coordination` dùng OS file lock cho process ownership, admission/drain request HTTP và timeout fail closed; startup giữ lock DB và từ chối journal `prepared`/`applying`/`recovery_required`.
- Writer CLI/Tray/OAuth legacy chưa được tích hợp đầy đủ; P06 phải chặn hoặc route mọi writer trước restore apply.

### Tests
- P05 atom/integration: `13 passed`; architecture/design/version guard: `37 passed, 1 deselected`; UI build: `227 modules`. Bao phủ cạnh tranh process thật, request đang chạy, giải phóng lock, offline ownership, timeout/cancel cleanup, journal duplicate/non-finite/corrupt/recovery và admission 409.

## [0.9.26] — 2026-12-23

### Added
- P04 `backup_staging` + `backup_preflight`: validate typed managed rows trong SQLite tạm từ DDL tin cậy, FK/PK/CHECK, ciphertext key, schema/producer compatibility, target revision và UI ownership references.
- Preflight trả diff entity theo PK (`added`, `removed`, `replaced`, `unchanged`), digest/revision/principal/TTL và staged rows; temp tự cleanup, không mutate target hoặc gọi upstream.

### Tests
- Backup staging/preflight atom + integration: `14 passed`; architecture/design/version guard: `23 passed, 1 deselected` + `15 passed`; UI `55 files / 306 tests PASS`; build `227 modules`.

## [0.9.25] — 2026-12-23

### Added
- P03 `L1_persistence/backup_snapshot`: export logical SQLite read snapshot của 13 bảng managed và strict sidecar `ui_users.json`/`tray_config.json`; ciphertext được giữ nguyên, log bị loại.
- Thêm test snapshot/WAL concurrency, source không mutate, sidecar hỏng/thiếu và cột schema chưa phân loại.

### Tests
- Backup exporter atom + integration: `5 passed`; architecture/design/version guard: `24 passed, 1 deselected` (B10 loại vì version metadata UI đổi theo quy tắc bắt buộc); UI production build: `227 modules`.

## [0.9.24] — 2026-12-23

### Added
- P02 `L0_foundation/backup_archive`: bounded ZIP JSON v1 codec với manifest/checksum, allowlist entry, duplicate/path/symlink/future-format guards và giới hạn compressed/uncompressed/ratio/nesting.
- Fixture giả và 10 test codec; không truy cập DB, không thực thi SQL, không export raw DB/log.

### Tests
- `tests/atoms/test_L0_backup_archive.py` + architecture/design/version checks: `35 passed`.

## [0.9.23] — 2026-12-22

### Added
- Hoàn thiện kiểm tra model theo leg/dây: preview nguồn/revision, listing model có giới hạn, job RAM sở hữu/idempotent, giới hạn quota, cancellation, deadline và kết quả an toàn.
- Thêm HTTP và CLI preview/start/list/status/cancel; Routing Studio hiển thị inline, resume active jobs, chi tiết item và stale revision.
- Shared limiter giới hạn 2 upstream checks đồng thời và 1/provider cho listing/probe.

### Tests
- Backend model-check focused suite: `55 passed`; architecture + design/version: `24 passed, 1 deselected` (B10 UI-untouched được loại vì phiên này chủ động sửa UI).
- Studio model-check focused tests: `9 passed`; UI build: `227 modules`.

## [0.9.22] — 2026-12-22

### Added
- Routing Studio thêm các luồng inline preview → start → poll/cancel cho kiểm tra tất cả model theo leg và model hiệu lực từng occurrence trong dây. Hiển thị credential, source/revision, số lượt gọi, tiến độ và kết quả; không phát toast trùng. Giữ nguyên kiểm tra một model hiện tại.
- Bump đồng bộ version UI/backend metadata và build artifact lên `0.9.22`.

## [0.9.21] — 2026-12-22

- Implemented model health check preview, owned RAM jobs, safe coordinator, upstream model catalog and authenticated HTTP/CLI surfaces.

## [0.9.20] — 2026-12-22

### Fixed
- Model Inspector probe retry đúng một lần với `stream:true` sau HTTP 400 có mã `stream_required` hoặc message rõ ràng yêu cầu streaming, chỉ với OpenAI Chat/Responses. Probe bình thường vẫn giữ request non-streaming.
- Đọc `choices[0].delta.content` từ OpenAI Chat SSE để trả kết quả kiểm tra thay vì báo rỗng.

### Tests
- Thêm regression với MockTransport: lần đầu 400 `stream_required`, lần hai SSE `stream:true` trả `OK`.

## [0.9.19] — 2026-12-22

### Added
- Thêm `L1_persistence/model_check_job_store`: RAM-only preview/job storage với owner check, expiry, immutable copies, monotonically increasing revision, quota, atomic/idempotent start và cancellation/terminal transitions.
- Secret-bearing fields bị từ chối; active jobs và terminal records còn TTL không bị evict. Restart vẫn làm mất state RAM.

### Tests
- `tests/atoms/test_L1_model_check_job_store.py`: fake clock, concurrent duplicate start, stale/expired/cross-owner, quota/TTL, immutable copy và secret guard.
- Store + architecture guard trong phạm vi: `15 passed, 2 deselected`; guard B9 có lỗi sẵn ở P02 và B10 bị chặn bởi dirty UI bên ngoài phase scope.

## [0.9.18] — 2026-12-22

### Added
- Thêm pure planner `L2_domain/model_check_plan` cho model-check live/draft và từng occurrence dây; snapshot target giữ model hiệu lực, revision, credential eligibility và hook context bất biến.
- Chain lỗi cycle, missing template/leg, hoặc item malformed chặn toàn bộ plan; không listing/generation, network, DB hoặc mutation.

### Tests
- `tests/atoms/test_L2_model_check_plan.py`: unit planner; `tests/integration/test_studio_model_change.py`: draft model được đóng băng đúng mà live state không đổi.
- Chưa gọi upstream thật; probe/listing/generation thuộc pha sau.

## [0.9.17] — 2026-12-22

> Agent: **ZCode** · Session Ref: `sess_2158c457-9ffa-595a-8e52-15997e8f2aa4`

### Added
- `providers.extra.prompt_replacements`: Provider-level literal find/replace on translated upstream prompt payloads. Default scope targets system/developer text; `scope=all` also targets user text. Supports OpenAI Chat, Responses, Anthropic, and Gemini. Maximum 32 rules; regex is not supported.
- Added `L0_foundation/prompt_text_replace`, applied rules in `L3/outbound_translator`, and emitted zero-content `NH_PROMPT_REPLACED` telemetry with per-rule hit counts only.
- Added Provider form JSON editor. CLI/REST accept the same rules through `extra.prompt_replacements` / `extra_json` and share catalog validation.

### Tests
- Related backend tests: **154 passed**. Provider UI tests: **50 passed**. Production UI build: **227 modules**, PASS, bundle version `0.9.17`.
- No live upstream verification. Rewriting system text can cause a prompt-cache miss. Empty system text acceptance by upstreams is unverified.

### Docs
- Updated Provider form and CLI/configuration guidance, atom contracts, and version references to `0.9.17`.

## [0.9.16] — 2026-12-22

> Agent: **ZCode** · Session Ref: `sess_2158c457-9ffa-595a-8e52-15997e8f2aa4`

### Fixed
- `app/atoms/L3_protocol_bridge/upstream_model_probe/atom.py`: nút **Kiểm tra model** trong Leg Inspector gửi system prompt `MODEL_CHECK_INSTRUCTIONS = "You are ZCode, an interactive agent."` (Responses `instructions`, Chat `system`, Anthropic `system`, Gemini `systemInstruction`). Trước đó probe không có system prompt nên `XING-9` (`claude-opus-5-5`, Xingchi) trả `403 client_not_allowed` dù request ZCode thật vẫn 200.
- Không đổi header, routing, Error Script hay payload request proxy.

### Tests
- `tests/atoms/test_L3_upstream_model_probe.py`: assert system prompt ZCode ở cả bốn protocol. cùng arch guard và design/version: **30 passed, 1 deselected** (B10 loại vì có đồng bộ version UI). `npm run build` PASS, `ui/dist` nhúng `0.9.16`.
- Probe thật (2026-12-22 12:01–12:05 +07): `XING-9` key `zcode-0` trả `OK`; `TKROUTER-1`, `THB-1`, `UNO-1` (`openai`) trả `OK`. Gemini (`GEM-2`) hết quota nên chưa kiểm được; không có leg `anthropic` đang bật.

### Docs
- Hồ sơ [INV-20261222-001](docs/investigations/cases/INV-20261222-001-xing9-zcode-fingerprint.md), `docs/investigations/INDEX.md`, `ATOM.md` của atom, SPEC/README/AGENTS (3 file) đồng bộ `0.9.16`. `docs/design/UI-SPEC.md` không đổi vì UI không đổi hành vi.

## [0.9.15] — 2026-12-22

- Sửa đường đi của `model_id` trong Routing Studio: model được chọn là draft override, hiện trong diff và mô phỏng, được commit vào routing snapshot và dùng cho request upstream; undo phục hồi model trước đó.
- Giữ hành vi chọn model trong draft, chỉ áp dụng sau khi người dùng bấm **Áp dụng**; không đổi API định tuyến.
- Bổ sung integration test cho diff/preview, request fake-upstream qua bốn giao thức inbound ở non-stream/stream và undo.
- Modern Web Guidance: giữ lựa chọn trong draft, không tự commit routing live khi chọn.
- Kiểm chứng: **76 passed, 1 deselected** cho integration, draft ops/diff/overlay/validator/commit, guard B1–B9 và design/version; **55 files / 302 tests PASS** Vitest; production build **227 modules PASS**, version **0.9.15**. B10 loại vì phiên này có đồng bộ UI/version; ba atom backend giữ `IMPLEMENTED`. Không gọi provider thật, không sửa catalog/DB live, không restart backend; chưa kiểm luồng đổi model trên process live.

## [0.9.14] — 2026-12-22

- Kiểm tra model trong Leg Inspector chỉ hiển thị trạng thái đang chạy, thành công hoặc lỗi ngay trong panel; bỏ toast trùng lặp cho tính năng này.
- Giữ nguyên các toast của thao tác Studio khác và không đổi API định tuyến.
- Bổ sung regression xác nhận kiểm tra model không phát `nh-toast-push` khi đang chạy, thành công, model báo lỗi hoặc gặp lỗi HTTP/mạng.
- Kiểm chứng: Vitest **55 files / 302 tests PASS**, build **227 modules PASS**, design/version **15 passed**; Chromium production **4/4 cấu hình** desktop 1440px/mobile 390px × sáng/tối, **16/16 kết quả inline**, **0 toast**, không lỗi JavaScript/tràn ngang hoặc request ghi ngoài dự kiến. Model check được mock, không gọi upstream thật; script/ảnh/biên nhận tại `artifacts/model-check-inline-qa/`. Không restart backend; chưa kiểm screen reader/thiết bị cảm ứng thật.

## [0.9.13] — 2026-12-22

- Routing Studio trên mobile (≤639px) thay Inspector cuối trang bằng thanh dock nổi luôn hiện tên leg/dây và nút **Mở**; panel mở thành drawer nổi phía trên thanh điều hướng, có backdrop, vùng cuộn riêng, đóng bằng nút ×/Escape/chạm nền và trả focus về dock.
- Drawer có bộ chọn nhanh **Dây** và **Leg** ngay đầu panel; đổi leg hoặc dây không đóng drawer và không cần cuộn lên đầu trang. Panel desktop 312px giữ vai trò cột phải, không phải dialog và không khóa cuộn nền.
- Sửa chọn **Dây** trong Inspector giãn hết bề ngang còn lại; nút **Kịch bản lỗi 7 lớp…** rút gọn nhãn, cho xuống dòng vừa ô, nút **Xem Logs leg này →** chiếm trọn hàng trên mobile.
- Thêm regression Vitest cho dock/drawer, focus, Escape, chuyển leg/dây và nhãn nút chẩn đoán; rebuild `ui/dist/` và đồng bộ version `0.9.13`.
- Kiểm chứng: UI **55 files / 300 tests PASS**, production build **227 modules**, design/version **15 passed**; Chromium production **6/6 cấu hình** (mobile 320/360/390px, desktop 1440px, sáng/tối) không tràn ngang/lỗi JavaScript/request ghi API. Bằng chứng: `artifacts/inspector-mobile-dock-qa/`. Backend live `0.9.11` vẫn giữ nguyên, badge cảnh báo UI `0.9.13`; chưa kiểm thiết bị thật/screen reader/forced-colors.

## [0.9.12] — 2026-12-21

- Routing Studio Inspector gọi API probe của provider khi mở danh sách model, hiển thị model provider trả về và có trạng thái tải/lỗi/rỗng.
- Cập nhật regression test để xác nhận Inspector không dùng model local làm nguồn danh sách.

## [0.9.11] — 2026-12-21

- Form Leg gọi API probe của provider mỗi lần mở **Lấy từ API**, thay vì dựa vào danh sách local/cache; xóa model cũ khi bắt đầu probe hoặc probe trả lỗi.
- Bổ sung regression test xác nhận model trả về từ provider xuất hiện trong picker.

## [0.9.10] — 2026-12-21

- Gỡ ứng dụng flying-logs Rust/Slint nhúng trong repo cùng launcher, benchmark và entrypoint GUI riêng.
- `nhctl flying-logs` mở ứng dụng NH Logs đã cài tại `%APPDATA%\nh-logs\nh-logs.exe`, cùng đích với menu System Tray; báo lỗi gọn nếu thiếu file hoặc Windows không mở được.
- Giữ các tài liệu kiểm chứng 0.7.x làm hồ sơ lịch sử; bỏ ràng buộc build Cargo khỏi kiểm tra version hiện hành.

## [0.9.9] — 2026-12-21

- Bỏ hai dòng gợi ý dưới switch **Trên dây này** và **Toàn hệ thống** trong Routing Studio Inspector để gọn giao diện; giữ nguyên nhãn và hành vi.
- Không đổi API định tuyến hoặc hành vi draft/backend.

## [0.9.8] — 2026-12-21

- Thu gọn Routing Studio Inspector theo hướng B: hai switch phạm vi cạnh nhau, nhóm key lỗi dùng disclosure và nội dung chia tab Cổng / Giới hạn / Chẩn đoán.
- Giữ thao tác hiện có trong tab Chẩn đoán; bố cục tab và nút điều khiển đáp ứng màn hình hẹp, vùng chạm touch đạt 44px.
- Không đổi API định tuyến hoặc hành vi draft/backend.
- Kiểm chứng: Router UI `54 files / 291 tests` PASS; `npm run build` PASS (`227 modules`); `tests/test_design_spec.py` `15 passed`. Chưa kiểm tra trực quan bằng Chromium trên bundle production.

## [0.9.7] — 2026-12-21

- Routing Studio Inspector cho phép đổi model của leg từ danh sách model đã khai báo ở các leg cùng provider; tìm kiếm trong danh sách và có tối đa ba model dùng gần đây theo từng user.
- Việc chọn model chỉ cập nhật bản nháp; cấu hình định tuyến chỉ thay đổi sau khi bấm Áp dụng. Không gọi upstream để dò model và không thêm endpoint/API.
- Thêm hồi quy UI cho danh sách, lọc và model gần đây; backend kiểm chứng `model_id` được xác thực, giữ trong draft và ghi catalog khi commit.

## [0.9.6] — 2026-12-20

- Bỏ cap ngầm 6 lần thử/leg và 24 dispatch/request. Error Script quyết định retry/failover/stop; mặc định tiếp tục tới khi script dừng hoặc cạn leg/credential khả dụng. `max_dispatches` tường minh, deadline, disconnect và commit guards vẫn có hiệu lực.
- Đồng bộ lưu/đọc override continuity để chấp nhận `max_dispatches` lớn hơn 24; kiểm thử mô phỏng và MockTransport vượt 24 lượt.
- Routing Studio Inspector chuyển sang bố cục tab **Cổng / Giới hạn / Chẩn đoán**. Phần nhận diện leg, trạng thái và hai công tắc phạm vi luôn hiển thị; các thao tác hiện có vẫn giữ nguyên.
- Tab dùng nút native, `role="tablist"` / `role="tab"` / `role="tabpanel"`, `aria-selected`, điều hướng mũi tên trái/phải và bố cục mobile xếp dọc.
- Thiết kế lại panel **Kịch bản xử lý lỗi** theo phương án `dir-3`: thanh thư viện gom chọn kịch bản có sẵn/của tôi, đặt tên, mặc định và xóa; desktop chia hai cột danh sách 7 lớp lỗi + **Thử nhanh** luôn hiển thị, mobile xếp dọc, chân dialog dính hiển thị trạng thái hợp lệ và nút lưu. Đổi kịch bản khi đang sửa dở hỏi xác nhận; thông báo lỗi cũ được xóa khi đổi hoặc sửa tiếp, không dính sang bản mới.
- Thêm **Xóa kịch bản** trong thư viện local: nút chỉ bật khi đang dùng một kịch bản đã lưu và host cung cấp `remove`; xác nhận ngay trong panel, `Giữ lại` không đổi gì, `Xóa khỏi thư viện` gỡ tên khỏi danh sách nhưng giữ bản nháp/script đang sửa và không đóng dialog. Mặc định cho leg mới là bản chụp độc lập, không bị xóa theo tên; không xóa kịch bản có sẵn, không ghi catalog hay draft Studio.
- Cập nhật vendor `@nh/router-ui`, compatibility test theo control native thay segmented và cây thử nhanh luôn hiển thị. Không đổi API định tuyến, catalog, schema hay mặc định backend/CLI.
- Kiểm chứng: `nh-ui` `35 files / 160 tests` PASS; Router UI `54 files / 289 tests` PASS (lượt full đầu lỗi một ca timing có sẵn ở `client-route-policy.test.ts:65`, chạy riêng `6/6` PASS; chạy lại toàn bộ PASS `54 files / 289 tests`; test hồi quy dialog mới `7/7` PASS); `npm run build` PASS (`227 modules`), `tests/test_design_spec.py` `15 passed`. Playwright Chromium trên bundle production kiểm 4/4 cấu hình `1440×1100`/`390×844` × sáng/tối: chọn/lưu/mặc định/trùng tên, sửa dở rồi Giữ lại/Mở kịch bản, xóa khi Giữ lại/Xóa khỏi thư viện; không lỗi JavaScript, không tràn ngang, không ghi API, mobile control tương tác cao `44px`. Ảnh, log và script: `artifacts/error-script-panel-dir3-qa/`. Giữ `TESTED` cho nhà cung cấp editor vì nợ trần dòng kế thừa; chưa kiểm screen reader thật/forced-colors.
- Không đổi API định tuyến, draft, hành vi Error Script hoặc kiểm tra model.

## [0.9.5] — 2026-12-20

- Editor Error Script tại Studio và form Leg có **Lưu thành tên riêng**, danh sách nạp kịch bản đã lưu và **Đặt làm mặc định** cho leg mới.
- Thư viện và mặc định lưu theo user trong trình duyệt. Không thay đổi leg hiện có, script của leg nhân bản hoặc mặc định backend/CLI; không đóng editor hay tự lưu draft leg khi lưu thư viện.
- Chặn script sai, tên trống/trùng và báo lỗi storage. Modern Web Guidance: native controls có label/status, flex-wrap và mục tiêu chạm 44px trên pointer coarse.
- Kiểm chứng: thư viện `35 files / 159 tests`, typecheck/build/catalog/fixtures/pack và artifact/boundary/index guards PASS; Router `54 files / 288 tests`, build `227 modules`, đặc tả/version `15 passed`. Playwright Chromium trên bundle production đạt 4/4 cấu hình `1440px`/`390px` × sáng/tối: lưu/nạp tên, trùng tên, đặt mặc định, đóng editor không lưu leg, mở `+ Leg` mới nhận kịch bản và giữ sau reload; không lỗi JavaScript/tràn ngang, control mobile `44px`. Ghi nhận và chặn request ghi catalog/draft. Chưa kiểm screen reader thật/forced-colors; live backend vẫn `0.9.4` cho tới restart, refresh Web nhận bundle `0.9.5`.

## [0.9.4] — 2026-12-20

- Form tạo/sửa leg hiển thị bảng tóm tắt Error Script theo 7 lớp lỗi và chuỗi hành động của preset đang chọn. Có thể đổi preset, mở trình sửa dùng chung để tùy chỉnh từng lớp, rồi lưu cả `error_script_preset` và `error_script` vào catalog; leg sao chép giữ lại script nguồn.
- Cập nhật UI-SPEC; không đổi API định tuyến hay mặc định của backend.
- Kiểm chứng: Vitest `53 files / 287 tests` PASS; `npm run build` PASS (`225 modules`, bundle `0.9.4`); `python -m pytest -q tests/test_design_spec.py` `15 passed`. Chưa kiểm tra trực quan trên browser live.

## [0.9.3] — 2026-12-20

- Inspector của leg trong Routing Studio có nút **Kiểm tra model**: gửi một lượt gọi thật tối thiểu tới model của leg đang chọn và hiển thị phản hồi, thời gian, protocol, key đã dùng hoặc lỗi đã khử secret. Hỗ trợ OpenAI Chat, OpenAI Responses, Anthropic, Gemini v1beta và Codex OAuth SSE; nút khoá khi đang chạy, kết quả xoá khi chọn leg khác, vùng kết quả `role="status" aria-live="polite"`. Có thể tốn token; không ghi DB, không đổi trạng thái/cooldown/last_ping của credential hay thứ hạng định tuyến.
- Thêm `POST /api/legs/{leg_id}/check-model` (body `{cred_id?, timeout?}`, quyền `CATALOG_MUTATE`): chọn credential `cred_id` chỉ định hoặc key active hạng cao nhất; timeout mặc định 30 giây, tối đa 300 giây; phản hồi giới hạn 5 MiB, không follow redirect, lỗi upstream trả HTTP 200 với `ok:false`.
- Atom mới: `L3_protocol_bridge/upstream_model_probe` (`197` dòng, `Tx: none`) và `L4b_http/http_catalog_model_check` (`89` dòng, `Tx: none`); `http_catalog` include router mới. Không đổi DDL, không đổi API định tuyến.
- Kiểm chứng: `python -m pytest -q tests/atoms/test_L3_upstream_model_probe.py tests/atoms/test_L4b_http_catalog_model_check.py` `9 passed`; `tests/test_design_spec.py` + 2 test atom `24 passed`; `tests/atoms/test_arch_guard.py` B1–B9 PASS, `test_b10_ui_untouched` FAIL vì cây `ui/` đã dirty (có sửa UI trong phiên); Vitest `53 files / 286 tests` PASS; `npm run build` PASS (`225 modules`, bundle `0.9.3`). Chưa gọi upstream thật và chưa kiểm trình duyệt thật; backend đang chạy cần restart để nhận endpoint mới.

## [0.9.2] — 2026-12-20

- Thẻ leg trong Routing Studio: chip năng lực TEXT/TOOL/VISION/IMAGE/VIDEO đổi từ nhãn chữ sang icon 12px (lucide `type`, `wrench`, `eye`, `image`, `video`); năng lực bị cổng chặn thêm gạch chéo đỏ thay cho chữ "✕ TOOL". Di chuột hoặc focus trigger mở `nh-popover` tooltip nêu tên năng lực và trạng thái hỗ trợ; `aria-label` giữ đầy đủ cho trình đọc màn hình.
- Các notice cooldown, tạm dừng/bị bỏ qua, cổng chặn và lỗi 15 phút chuyển thành icon + tooltip thay cho dòng chữ dưới thẻ; chỉ còn số liệu 24h dạng chữ ở thẻ active. Thay đổi nằm trong `nh-ui` (`@nh/router-ui`), router chỉ cập nhật vendor tgz, compatibility entry, test và tài liệu. Không đổi backend, CLI hay API định tuyến.
- Kiểm chứng: `npx vitest run` `52 files / 282 tests` PASS (lần chạy đầu có 1 flake thời gian ở `client-route-policy.test.ts:65`, chạy lại file đó 6/6 PASS và full suite lần 2 xanh); `npm run build` PASS (`225 modules`, bundle nhúng `0.9.2`); `python -m pytest -q tests/test_design_spec.py` `15 passed`; Playwright Chromium trên `ui/dist` production: Studio thật có `111` thẻ leg, hover/focus trigger mở tooltip, `aria-label` đủ 5 năng lực, mobile `390px` vùng chạm `44×44`, `scrollWidth = 390`, không lỗi console. Ảnh và log: `artifacts/leg-card-icon-qa/`. Backend live vẫn `0.9.1` (badge `BE v0.9.1 ≠ UI v0.9.2`) cho tới khi restart; chưa kiểm screen reader thật/forced-colors.

## [0.9.1] — 2026-12-19

- Thiết kế lại Routing Studio theo hướng A: chỉ mở một lane để giảm chiều cao, tìm nhanh tên/ID leg, provider, model hoặc dây, ghim lane thường dùng và sắp xếp lane trong nhóm ghim/chưa ghim.
- Thu gọn thẻ fallback thành lưới tự xuống dòng, đánh số thứ tự rõ ràng; kéo từ tay nắm trên desktop, có nút lên/xuống cho bàn phím và màn hình cảm ứng. Mọi thay đổi thứ tự đi qua draft hiện hữu; cần Áp dụng để có hiệu lực.
- Lưu lane ghim và lane đang mở theo user trong UI state cục bộ. API định tuyến không đổi.
- Kiểm chứng: Vitest `52 files / 281 tests` PASS; `npm run build` PASS (`224 modules`, bundle `0.9.1`); `tests/test_design_spec.py` `15 passed`; `git diff --check` sạch. Chromium headless kiểm tra Studio live ở desktop `1440px` và mobile `390px`: tìm kiếm, mở/chọn đúng lane/leg; ghim lane và kéo leg cập nhật đúng thứ tự trong draft; đổi vị trí lane ghim tạo draft rồi Hủy để khôi phục cấu hình; mobile không tràn ngang, ẩn tay nắm kéo cảm ứng; không có lỗi JavaScript. Backend live `/health` vẫn `0.9.0`, còn bundle Web đang phục vụ `0.9.1`.

- Điều tra [INV-20261216-009](docs/investigations/cases/INV-20261216-009-tray-health-flapping.md): đúng triệu chứng chấm System Tray xanh sang cam. Một health miss400ms làm child còn sống thành `starting`/ngoại tuyến; client mới mỗi poll nạp CA dù HTTP loopback. 1/20 snapshot cam nhưng20/20 đối chứng200;12mẫu tách pha client702,7–1502,7ms, HTTP3,6–126,9ms. Chỉ tài liệu, chưa sửa source/live.
- Đính chính [khảo sát UI SSE bổ sung](docs/investigations/cases/INV-20261216-008-frontend-sse-disconnections.md): xuất phát từ hiểu nhầm đối tượng, không dùng làm nguyên nhân Tray. Các probe pending120s là phát hiện FE riêng; số đo health/ticket cũ gồm cả tạo client, chưa chứng minh server chậm.

- Điều tra [INV-20261216-007](docs/investigations/cases/INV-20261216-007-xing8-client-not-allowed.md): RL72882 có upstream403 `client_not_allowed/permission_error` ở XING-8 và KEYRUO-1, CFLAI-1 cứu200. Quan sát cùng key XING-8 thành công sau cập nhật Provider; chưa đủ header lịch sử để chốt tiêu chí nhận diện bị chặn. Ngoại lệ router ép next_leg đã được sửa riêng tại0.8.38 bên dưới.

## [0.9.0] — 2026-12-17

- Thêm **Clients → Điều phối** để chọn dây theo model alias hoặc lịch hằng ngày, hỗ trợ nhiều khung giờ, qua nửa đêm, UTC offset, độ ưu tiên và bật/tắt từng quy tắc. Thứ tự chọn là alias → lịch → assignment mặc định; giữ endpoint/token của client. Alias xuất hiện trong `/v1/models` theo client đã xác thực và upstream dùng model thật của leg. [Hợp đồng và cách dùng](docs/backend/CLIENT-ROUTE-POLICY.md).
- Dùng chung luồng bản nháp, validate, diff, mô phỏng, commit và undo. Bổ sung `nhctl draft route-policy` và tham số thời gian giả lập `--at-utc`/`at_utc`; mô phỏng và runtime dùng chung resolver. Snapshot bất biến, lưu cùng transaction; identity của client chặn policy lịch sử tái sinh sau khi xóa rồi tạo lại cùng ID.
- Alias giữ thứ tự dây sau mở rộng hook/dây con; lịch và assignment giữ quy tắc ưu tiên model hiện có. Giữ kiểm tra capability/key/giới hạn, Error Script và bảo vệ lịch sử Responses. Đồng bộ backend, Web và metadata native `0.9.0`.
- Kiểm chứng: cụm persistence/draft/commit/undo/HTTP/tích hợp/design/B1–B9 đạt `184 passed, 1 deselected` (B10 loại vì phiên này sửa UI); cụm resolver/selector/CLI/HTTP đạt `107 passed`, gồm hồi quy model request có khoảng trắng. Web đạt `50 files / 267 tests`, build `223 modules` và nhúng `0.9.0`. Chromium headless với dữ liệu cô lập đạt 4/4 cấu hình desktop `1440px` / mobile `390px`, sáng/tối: mở từ bảng, nhập alias và giờ, đổi slot, lưu/mở lại, Tab/Esc; không lỗi JavaScript hoặc tràn ngang biểu mẫu.
- Lúc kiểm tra ngày 2026-12-17, HTTP Router đã phục vụ bundle `0.9.0` có `set_route_policy`, nhưng `/health` vẫn báo backend `0.8.38`. Cần khởi động lại backend để dùng API/selector mới; chưa ghi policy vào DB live, restart tiến trình live, thử upstream thật hoặc build executable native.

## [0.8.38] — 2026-12-16

- Đưa HTTP `403 client_not_allowed` về bảng `4xx` hoặc custom rule đã lưu ([INV-20261216-007](docs/investigations/cases/INV-20261216-007-xing8-client-not-allowed.md)). Bỏ classifier ép `next_leg`, guard stream và adapter buffered cũ giữ nguyên quyền quyết định của bảng trước SSE. Preset `standard` dừng với403; chỉ retry/đổi key/leg khi kịch bản chọn.
- Giữ loại lỗi chính sách để không tự tăng streak hoặc phạt credential. Mutation chỉ áp dụng khi người dùng cấu hình tường minh; giữ cache identity, gate, giới hạn và chốt sau commit. Đồng bộ backend/Web/native `0.8.38`; chưa restart backend live.
- Kiểm chứng: cụm chính200PASS/1B10deselected,35ca tích hợp mới,409ca caller/stream/quota và96ca executor/E2E cũPASS; root kiểm lại tích hợp/B1–B9/design59PASS. Web build222modules,49files/261testsPASS. Bundle đang phục vụ có0.8.38; backend health lúc19:55vẫn0.8.37. Chưa build executable native hoặc kiểm upstream thật sau vá.

## [0.8.37] — 2026-12-16

- Nhận chính xác `code=gateway_concurrency_limit` là relay `502/server_error` trong shared classifier ([INV-20261216-006](docs/investigations/cases/INV-20261216-006-dudu-concurrency-script-stop.md)). Terminal SSE thiếu type/status nay đi tới nhóm `5xx` hoặc custom rule đã lưu trước commit. Không thêm retry/đổi key/leg ngoài bảng; script `stop` vẫn dừng.
- Giữ ưu tiên auth/quota/policy/invalid, guard unknown, cache identity, giới hạn thời gian/lượt gửi/byte và chốt sau commit. Bổ sung hồi quy nhận diện chính xác, đầy đủ retry2/next_key/next_leg, custom rule và direct/buffered × tap/replay. Đồng bộ backend/Web/native `0.8.37`; chưa restart tiến trình live.
- Kiểm chứng: cụm chính `341 passed, 1 deselected` (B10 loại vì đồng bộ version UI bắt buộc); caller/recovery/telemetry/shield/cache-pause `172 passed`. Web build `222` modules, Vitest `49 files / 261 tests` PASS; artifact nhúng `0.8.37`. Backend live kiểm lúc 19:02 +07:00 vẫn `0.8.36`; cần restart để nhận bản vá, chưa kiểm upstream thật sau vá hoặc build executable native.

## [0.8.36] — 2026-12-16

- Tăng trần byte bộ đệm mặc định từ 8 MiB lên 256 MiB (`268435456` byte, gấp 32 lần), dùng chung `DEFAULT_BUFFER_MAX_BYTES` trong `L2_domain/stream_recovery_policy` cho hồ sơ stream, nhánh legacy và xem trước ([INV-20261216-004](docs/investigations/cases/INV-20261216-004-cflai-buffer-byte-limit.md)). Giới hạn tường minh vẫn thắng mặc định.
- 256 MiB là trần vận hành để cân bằng khả năng giữ stream lớn và tài nguyên; bộ đếm cộng byte SSE từ upstream và byte đầu ra qua mọi lần thử, không đo RAM và không phải giới hạn do giao thức quy định. Giữ guard dừng khi chạm trần, Error Script, routing, cache identity, thời hạn/lượt gửi và ranh giới commit.
- Đồng bộ metadata backend/Web/native `0.8.36`. Cụm chính/caller đạt `151` ca chức năng và `23` ca guard PASS, vướng một lỗi định dạng B9 trong hai ATOM replay có sẵn. Chuẩn hóa biên nhận sau khi chạy lại replay `82 passed`; guard B1–B9/design-version kiểm lại đạt `24 passed, 1 deselected` (B10 loại vì đồng bộ version UI bắt buộc). Web build đạt `222` modules; bundle nhúng `0.8.36`, không còn `0.8.35`. Vitest đạt `49 files / 261 tests`.
- Chưa có raw stream để chứng minh 256 MiB bảo đảm phục hồi request thực tế trong hồ sơ điều tra. Chưa rollout, kiểm upstream/browser live hoặc build executable native.

## [0.8.35] — 2026-12-16

- Nhận chính xác `code=upstream_http2_stream_error` là lỗi relay `502/server_error` trong bộ phân loại chung ([INV-20261216-002](docs/investigations/cases/INV-20261216-002-cflai-http2-script-stop.md)). Trước commit, guard cho phép Error Script đã lưu thực thi retry cùng key, đổi key/leg hoặc stop. Giữ ưu tiên auth/quota/policy/invalid, chặn mã unknown, ranh giới commit và ngân sách hiện hữu.
- Bổ sung regression direct/buffered × tap/replay × class/custom rule, retry(2) trên mỗi key rồi đổi leg, bảo toàn URL/header/payload của same-pair retry và loại bỏ nội dung/sidecar của attempt buffered lỗi. Đồng bộ backend/Web/native `0.8.35`; không đổi catalog hoặc tiến trình live.
- Kiểm chứng: cụm chính/B1–B9/design-version `302 passed, 1 deselected` (B10 loại vì đồng bộ version UI bắt buộc), caller/recovery/commit/telemetry `245 passed`. Web build `222` modules, Vitest `49 files / 261 tests` PASS. Chưa rollout, kiểm upstream/browser live hoặc build executable native.

## [0.8.34] — 2026-12-16

- Xóa nhánh `404/405 → force_next_leg` nằm ngoài bảng Error Script ([INV-20261216-001](docs/investigations/cases/INV-20261216-001-cflai-404-next-leg.md)). HTTP `404/405` nay thuộc `4xx` thông thường; nhóm `4xx` hoặc custom rule đã khớp quyết định retry, đổi key, đổi leg hay dừng. Preset `standard` giữ `4xx → stop`. Nếu cấu hình `retry(1) → next_key → next_leg`, mỗi key được retry một lần trước khi đi bước kế tiếp.
- Sửa cả `guard_stream_failure` và adapter `StreamRecoveryBudget.failure_policy` để HTTP `404/405` trước SSE đi tới script đã lưu; tránh xóa cờ đổi leg rồi bị guard ép dừng thay thế. Giữ giới hạn thời gian/lượt gửi/byte, ranh giới commit, các guard auth/quota/policy và turn limit hiện hữu.
- Regression ngoại tuyến bao gồm class/custom rules, delay 2000 ms, các lần gửi thật qua MockTransport trên hai key rồi chuyển leg, cả tap/replay và bốn đường direct/buffered mới/cũ. Đồng bộ version backend/Web/native `0.8.34`; không thay catalog hoặc tiến trình live.
- Kiểm chứng: cụm atom/tích hợp ban đầu `120 passed`; caller/recovery/custom-rules/wire/B1–B9 `175 passed, 1 deselected` (B10 loại vì đồng bộ version UI bắt buộc); kiểm lại hồ sơ stream thật cùng đặc tả/version `31 passed`. Web build đạt `222` modules, bundle nhúng `0.8.34`; Vitest `49 files / 261 tests` PASS. Chưa kiểm upstream/live hoặc build executable native.

## [0.8.33] — 2026-12-16

- Hoàn thiện bước 4 của [kế hoạch replay fallback](docs/backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md): `ReplayRoute.context()` giữ lý do từ lần kiểm tra với `drop_ciphertext=True` kể cả khi hạ cấp vẫn bị từ chối. Ca history vừa thiếu ciphertext vừa thiếu kết quả công cụ nay trả `400 replay_blocked` với `invalid_tool_history` thay vì giữ nhầm `invalid_history`; vẫn 0 lần gửi và không có `NH_REPLAY_DEGRADED`. Không đổi điều kiện hạ cấp, mặc định, gate, issuer hay ngân sách.
- Bổ sung test riêng cho `replay_store`: re-export tương thích, digest, staging/commit, TTL, scope client/session, bỏ ghi chưa commit và SDK invalidation. Đồng bộ version backend/Web/native `0.8.33`; không sửa `ui/src/`, không thay cấu hình hoặc tiến trình live.
- Nghiệm thu tích hợp sau bản sửa (bước 5–7, ngày 2026-12-16): cụm hồi quy đạt `382 passed, 1 deselected`; probe xác nhận gate chặn bản hạ cấp và dry-run không dispatch/không phát sự kiện. Full suite bước 7 trên `d07b114` (`0.8.34`) đạt `2840 passed, 1 deselected`, B10 chạy riêng `1 passed`. [Bàn giao](docs/backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md#bàn-giao-bước-7--2026-12-16) giữ lệnh, thời gian và phạm vi; các số liệu phát hành `0.8.32` bên dưới là lịch sử. Bước 8 đối chiếu tài liệu trên `171d8d9` (`0.8.35`), code/test replay không đổi từ `d07b114`; chưa chạy lại full suite trên mốc này hoặc kiểm chứng live.

## [0.8.32] — 2026-12-16

- Triển khai kế hoạch [Replay thất bại thì hạ cấp cold-resume](docs/backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md): khi bản replay độc lập bị từ chối vì reasoning item thiếu `encrypted_content` (`invalid_history`), client nằm đồng thời trong `NH_RESPONSES_REPLAY_CLIENTS` và `NH_RESPONSES_REPLAY_FALLBACK_CLIENTS` được kiểm tra lại để dựng bản cold-resume thay vì chết `400 replay_blocked`. Cả replay thường lẫn bản hạ cấp đều bỏ reasoning khỏi bản sao; tham số mới `drop_ciphertext` chỉ nới cửa thiếu ciphertext, mọi cửa còn lại (`status`, khóa lạ, summary sai hình dạng, cặp công cụ thiếu) giữ nguyên. Mặc định `fallback=()` nên hành vi cũ không đổi cho tới khi vận hành bật tường minh.
- Cấu hình ba danh sách: biến tường minh `NH_RESPONSES_COLD_RESUME_CLIENTS` nay thắng tiền lệ cũ, kể cả khi replay là `off` (trước đây cold bị ép `()` khi replay được đặt tường minh); khi biến cold vắng mặt vẫn giữ tiền lệ (cold `('cli-zcode',)` chỉ khi replay không được đặt). Thêm biến `NH_RESPONSES_REPLAY_FALLBACK_CLIENTS` (mặc định rỗng) dùng cùng parser với replay (`off`/`*` bị lọc). Fallback không tự bật replay và không cần opt-in danh sách cold-resume.
- Telemetry: mỗi lần hạ cấp thật phát đúng một sự kiện `NH_REPLAY_DEGRADED` severity `WARNING` với `replay_blocked_reason` (ví dụ `invalid_history`) và `degraded_to='cold_resume'` tại `prepare()`; lần dò `can_backup()` không phát. `session_continuity.event()` nhận thêm tham số `severity` mặc định `INFO`.
- Tách `AttemptStore` (+ `digest_id`) sang atom mới `L3_protocol_bridge/replay_store` để giữ trần B1 cho `replay_route`; `replay_route` re-export `AttemptStore` nên caller cũ không đổi import.
- Kiểm chứng ngoại tuyến: RED trước khi sửa code (`15 failed, 15 passed` đúng dự kiến), GREEN cụm §7 + `session_continuity` đạt `185 passed`; full suite theo §10-P7 đạt `2796 passed, 1 deselected` (B10 bị loại khỏi lệnh như kế hoạch, chạy riêng FAIL đúng thiết kế vì đồng bộ phiên bản chạm `ui/AGENTS.md` + `ui/package.json`, không chạm `ui/src/`), kiểm đồng bộ phiên bản `1 passed`. Chưa kiểm live; biến môi trường chưa bật trên tiến trình đang chạy.

## [0.8.31] — 2026-12-16

**Chuẩn bị public repo — hardening bảo mật/PII:** quét toàn bộ cây nguồn và lịch sử git; thay đường dẫn tuyệt đối trên máy cá nhân, hostname Tailscale, IP upstream và domain relay cá nhân bằng placeholder trung tính; thu gọn masked-secret suffix và fingerprint đầy đủ trong hồ sơ điều tra;
eports/ chuyển sang .gitignore (untrack, giữ nguyên file trên đĩa); test tích hợp protocol-bridge đọc NH_PROTOCOL_BRIDGE_DIR thay đường dẫn cứng. Không đụng dữ liệu runtime trong data/ (đã gitignore từ đầu) và không viết lại lịch sử git.

## [0.8.30] — 2026-12-16

- Sửa bổ sung [BUG-06](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-06) phát hiện ở bước VERIFY: lỗi SSE giữa stream chứa mã cấu trúc `session_turn_limit_exceeded` giờ ghi đúng lượt reactive. Trước bản vá, `classify_and_record_turn_failure` trong `upstream_attempt_io` nhận `terminal_error` nhưng không truyền xuống `classify_upstream_failure`, và `stream_sse_consumer` không truyền terminal khi chốt trạng thái live SSE; hậu quả là request sau trong cùng turn vẫn gửi upstream thay vì bị chặn chủ động `400`. Nhánh post-byte vẫn giữ nguyên (đã truyền đúng từ trước). Không đổi hợp đồng mã nhất quán, phạm vi lượt hay xử lý Error Script của `0.8.24`.
- Regression ngoại tuyến: `tests/e2e/test_v048_tier5_adversarial.py::test_t5_v048_b7_sse_reactive_turn_limit_pre_byte_400_vs_mid_stream_200_then_400` nay dùng chunk SSE mang `error.code` có cấu trúc và đạt xanh; `tests/atoms/test_bugfix_0_4_2.py::test_bug38_to_bug51_l2_domain` khóa cả hai phía (có terminal nhất quán → nhận diện, thiếu terminal → không nhận diện). Cụm BUG-06 liên quan đạt `55 passed`. [Sổ bàn giao](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-06) ghi bằng chứng VERIFY. Chưa kiểm live hoặc triển khai.

## [0.8.29] — 2026-12-15

- Sửa [BUG-10](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-10): khi lần gửi upstream thật cuối chạm ngân sách (`504`/timeout, gồm dispatch limit/attempt cap) và phía sau chỉ còn leg bị `gate_blocked`, executor nay giữ kết quả `504 final_error`/timeout thay vì rơi xuống `503 gate_blocked_all`. Trước bản vá, quyết định cuối đối chiếu `attempts[-1].error_message` nên `gate_blocked` ở đuôi che timeout. Nay executor nhớ đúng đối tượng trace timeout do chính handler ghi và đối chiếu bằng `last_dispatched_attempt` (bỏ qua `gate_blocked` ở đuôi); nếu có lần gửi mới sau đó thì kết quả mới thắng, giữ `200` thành công và lỗi upstream mới. Chưa từng gửi lần nào vẫn trả `503 gate_blocked_all`. Không đổi `turn_limit → stop`, `Retry-After` của 429, hay `wire_trace_recorder` `0.8.16` (giữ nguyên upstream `503`/client `502` khi không có timeout ở đuôi).
- Regression ngoại tuyến tại `tests/integration/test_continuity_incident.py`: `test_blocked_tail_preserves_last_sent_timeout` (timeout rồi `gate_blocked` → `504 final_error`), `test_timeout_then_successful_send_uses_new_result` (gửi mới thành công → `200`), `test_blocked_tail_without_send_still_gate_blocked_all` (chưa gửi → `503`). Cụm executor/continuity/wire/deadline/incident đạt `119 passed`; ca phụ lục 10 đạt. [Sổ bàn giao](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-10) ghi RED/GREEN và guard. Chưa kiểm live hoặc triển khai.

## [0.8.28] — 2026-12-15

- Sửa [BUG-09](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-09): khi `requested_model` khớp alias Antigravity trên một leg, `routing_candidate_picker` nay sắp lại phần còn lại theo `model_id` khớp trước khi ghép sau nhóm alias. Trước bản vá, alias tắt trên dây khiến thứ tự khả dụng thành `[A, C]` (fallback trước leg khớp model) thay vì `[C, A]`; nay thứ tự đúng là alias → model khớp → fallback (`[B, C, A]` khi alias bật, `[C, A, B]` khi alias tắt). Mỗi lần xuất hiện trong dây mở rộng chỉ thuộc đúng một nhóm, thứ tự tương đối trong nhóm giữ nguyên; nhánh `gemini-pro-orchestrator` và simulate (dùng chung đường chọn ứng viên) giữ nguyên.
- Regression ngoại tuyến tại `tests/atoms/test_L2_routing_candidate_picker.py`: `test_alias_group_then_exact_model_then_fallback` và `test_alias_reorder_keeps_duplicate_occurrences_and_single_grouping`. [Sổ bàn giao](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-09) ghi RED/GREEN và guard. Chưa kiểm live hoặc triển khai.

## [0.8.27] — 2026-12-15

- Sửa [BUG-08](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-08): luật tùy chỉnh trong Error Script nay khớp trên cửa sổ 4096 ký tự đã khử bí mật thay vì chuỗi lỗi đã cắt còn 2000 ký tự để ghi log. Trước bản vá, pattern như `queue is full` nằm ở vị trí 2200/4000 khiến runtime thử lại cùng leg A thay vì chuyển sang B như mô phỏng; nay cả hai đường khớp nhau (`next_leg`), pattern vượt quá 4096 vẫn không khớp. Chuỗi ghi log, trace và mutation giữ nguyên giới hạn 2000 ký tự; không đổi thứ tự khớp first-match, substring/regex, rule tắt hay redaction.
- Regression ngoại tuyến tại `tests/atoms/test_L3_upstream_stream_outcome.py`: `test_custom_rule_matches_beyond_log_limit_within_4096_window` (offset 1900/2200/4000, biên vắt qua 2000, vượt 4096, regex, rule tắt, bí mật đã che) và `test_live_stream_custom_rule_skips_streak_beyond_log_limit` (đường live không tăng streak). [Sổ bàn giao](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-08) ghi RED/GREEN và guard. Chưa kiểm live hoặc triển khai.

## [0.8.26] — 2026-12-15

- Sửa [BUG-07](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-07): cooldown tôn trọng `Retry-After` cộng từ lúc nhận `429`, không từ đầu request. Trước bản vá, upstream chậm 50 giây rồi trả `Retry-After: 45` ghi `cooldown_until` ở quá khứ (−5 giây); nay `upstream_http_executor` truyền mốc nhận lỗi `failure_ts` và `upstream_stream_outcome` dùng mốc này cho Error Script, cache-pause và lưu mutation. Mốc đầu request vẫn giữ cho attempt trace, cổng lượt và quota.
- Regression ngoại tuyến `test_cooldown_starts_when_429_arrives_after_delay` kiểm upstream chậm 50 giây: `cooldown_until - clock == 45`. [Sổ bàn giao](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-07) ghi RED/GREEN và guard. Chưa kiểm live hoặc triển khai.

## [0.8.25] — 2026-12-15

- Logs render trực tiếp từ payload SSE `request_logged` đầy đủ: trang chèn/cập nhật hàng request, lượt và phiên từ chính payload (kèm `tags`, `limit_usage`, đếm lỗi chẩn đoán), chống trùng theo `revision`, mà không gọi lại API sau mỗi sự kiện. API chỉ còn dùng để resync khi SSE kết nối lại và đối soát định kỳ 60 giây; payload phẳng cũ vẫn có nhánh fallback tải lại qua API.
- Backend `repo_logs_live` bổ sung `tags` cho row `request` và `session` trong bundle SSE (row `prompt` đã có từ trước; session luôn `[]` vì API phiên không gắn tags). Schema v1 (`docs/design/flying-logs-schema-v1.json`) và fixture `request-logged-v1.json` được khóa thêm trường `tags` bắt buộc.

## [0.8.24] — 2026-12-15

- Sửa [BUG-06](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-06): SSE Responses trước commit có `error.code = session_turn_limit_exceeded` đi theo reactive failover đúng `turn_limit_scope` (Provider/Leg/Credential, turn/session) và Error Script của provider, không bị nhầm thành lỗi client hay phạt key. Giữ nhánh commit và các mã không khớp.
- Regression ngoại tuyến cho direct/buffered, tap bật/tắt và phạm vi dừng. [Sổ bàn giao](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-06) ghi bằng chứng, guard và build. Chưa kiểm live hoặc triển khai.

## [0.8.23] — 2026-12-15

- Sửa [BUG-05](docs/BUG-AUDIT-0.8.15.md#bug-05): hồ sơ direct và buffered giữ `provider_quota_exhausted`, hạn reset và `force_next_leg` khi HTTP 403 có mã quota có cấu trúc nhất quán. Trước bản vá, guard ghi đè thành `upstream_denial` rồi trả 403; nay A1 chuyển sang B, bỏ A2 cùng provider nhờ BUG-04 và trả 200.
- Chỉ xác nhận mã quota chính xác ở gốc, `error` hoặc `response.error`. Văn bản trích dẫn, JSON trong message, mã gần giống, JSON trùng khóa và trường denial mâu thuẫn không cho phép ngoại lệ. Giữ `force_stop`, trần gửi, 401 mơ hồ, 403 thường và `client_not_allowed`.
- Regression ngoại tuyến dùng MockTransport và SQLite tạm kiểm hạn reset được lưu, key giữ active và streak không tăng. [Sổ bàn giao](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-05) ghi RED/GREEN, guard và build. Chưa kiểm live hoặc triển khai.

## [0.8.22] — 2026-12-15

- Sửa [BUG-04](docs/BUG-AUDIT-0.8.15.md#bug-04). Khi provider gói đăng ký báo hết hạn mức giữa request (`402`, hoặc `429` với `insufficient_quota`), router ghi nhận **provider** đó đã cạn hạn mức và bỏ qua các leg anh em còn lại của cùng provider. Trước bản vá, router thử tiếp leg kế tiếp cùng provider và gọi lại upstream hai lần cho một lỗi hạn mức.
- Key không bị phạt và không bị đánh dấu hỏng: `leg_credentials.status` giữ `active`, không tạo cooldown. `quota_exhausted_until` vẫn được ghi như trước để cổng hạn mức chặn ở request kế tiếp; router vẫn bám cặp `(leg, key)` đang giữ cache khi provider còn hạn mức.
- Ca `A1` (provider `P`, `subscription`) trả `402` → `A2` (cùng `P`) → `B` (provider `Q`): router gửi `A1` rồi `B` và trả `200`, `A2` không được gửi. Khi `P` là provider duy nhất, router dừng sau `A1` với lỗi và không gửi thêm.
- Mười ca ngoại tuyến mới: bốn tham số ở `tests/atoms/test_L3_continuity_route.py` và sáu ca ở `tests/integration/test_provider_quota_in_request.py`, dựng catalog thật trong SQLite tạm. Ca 04 của bộ tái hiện đổi từ `['A1', 'A2']` sang `['A1', 'B']`. Không đổi payload, prompt cache, thứ tự leg hay dự phòng cuối request.

## [0.8.21] — 2026-12-15

- [Nhật ký → Chi tiết Request](docs/design/UI-SPEC.md#14-trang-logs) hiển thị **Bỏ qua trước khi gửi** trên danh sách lần thử. Mỗi nhóm có lý do tiếng Việt và mã chẩn đoán. Có thể thu gọn nhóm và xem từng lượt trong **Duy trì phiên**.
- [RL 48088](docs/investigations/cases/INV-20261215-008-dsh-missing-legs.md) hiện 16 lượt bỏ qua, gồm `XING-8` và `KEYRUO-1` với `invalid_history`. Danh sách lần thử vẫn có 7 chặng bị cổng chặn. Tổng số lần gửi upstream là 0. Giữ nguyên cơ chế replay.
- Kiểm chứng ngoại tuyến đạt 256/256 ca Vitest, 15/15 ca đặc tả và build Web. Chromium mở chi tiết từ bảng Nhật ký với metadata của RL 48088 ở 1366 px sáng và 390 px tối. Phần mới dùng `details` và `summary` theo Modern Web Guidance, không tràn ngang và giữ focus khi thu gọn bằng Enter rồi mở lại bằng Space.

## [0.8.20] — 2026-12-15

- Sửa [BUG-03](docs/BUG-AUDIT-0.8.15.md#bug-03). `has_backup` dò theo thứ tự dây. Trong ca `td-2 → XING-8 → XING-1`, khi mọi key qua gate của `XING-8` đều tạm nghỉ, router bỏ qua `XING-1` vì cùng provider `relay`. Router gửi `td-2` một lần ở giây 0 và trả `200`.
- Không đổi `replay.paused`, thời hạn pause, lượt gửi hay quyền probe khi chỉ dò dự phòng. Giữ quy tắc issuer, `turn_limit → stop` và domain có loop.
- Ca 03 của bộ tái hiện đạt; thêm bảy ca ngoại tuyến gồm một ca atom và sáu tham số tích hợp. [Sổ bàn giao](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#nhật-ký-bàn-giao) ghi kết quả và giới hạn.

## [0.8.19] — 2026-12-15

- Sửa [BUG-01](docs/BUG-AUDIT-0.8.15.md#bug-01). Sau backoff và trước mỗi lần gửi lại, router kiểm tra lại hạn mức `turn`/`session` của provider và key đích. Hết lượt thì ghi `gate_blocked`, chuyển leg và không trừ lượt gửi. Leg bật `stop` hoặc `return_400` cho `turn_limit` trả `400` ngay, không gửi thêm.
- Không tự quay lại key đầu tiên khi key đích vừa hết lượt, nên cặp `(leg, key)` đang giữ cache vẫn được ưu tiên khi còn hạn mức.
- Năm ca ngoại tuyến mới tại `tests/integration/test_turn_limit_recheck.py` (`RED` bốn lỗi, sau sửa `5/5`). [Ca 01](docs/backend/ROUTING-REPRO-0.8.15.md#L128-L147) của bộ tái hiện từ lỗi thành đạt.

## [0.8.18] — 2026-12-15

- Sửa [BUG-02](docs/BUG-AUDIT-0.8.15.md#bug-02). Khi key đầu mở lại, router ưu tiên key khả dụng khớp issuer đã xác minh trong cùng leg. Bước dò dự phòng dùng cùng quy tắc. Các key cùng chia sẻ issuer của provider giữ nguyên thứ tự.
- Đạt 85 ca về replay, issuer và dự phòng cùng 198 ca hồi quy liên quan. [Sổ bàn giao](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#nhật-ký-bàn-giao) ghi kết quả kiểm tra B10 và phạm vi kiểm chứng ngoại tuyến.

## [0.8.17] — 2026-12-15
> Agent: **ZCode** · Session Ref: `20261215-1247` · Agent-Ref: `zcode/20261215-124704`

### Fixed
- `ui/src/screens/screen-providers.ts` gửi `user_agent: null` và `extra_headers: {}` khi xóa dữ liệu đã lưu. Bỏ qua trường trong PATCH từng làm giá trị cũ xuất hiện lại. `screen-providers-dialogs.ts` giải thích rằng `override` trống giữ UA client.
- `app/atoms/L3_protocol_bridge/outbound_translator/atom.py` giữ một UA cho Codex Responses kể cả RC11. Hook đặt UA thắng Provider. UA mặc định Codex chỉ áp dụng khi chưa có giá trị sau khi xét chính sách UA.

### Tests
- `test_L3_outbound_translator.py`, `test_v048_tier2_ua_keys_and_403_boundaries.py` và `m5-features.test.ts` kiểm tra tên header khác kiểu chữ, thứ tự ưu tiên, PATCH xóa UA và cả hai dạng header. Kiểm thử theo phạm vi đạt 91/91 ca backend, E2E và đặc tả, 47/47 ca UI. Web và Windows build thành công. Chưa thử trên upstream thật hoặc triển khai router.

## [0.8.16] — 2026-12-15

- Sửa [INV-20261215-002](docs/investigations/cases/INV-20261215-002-dsh-auth-overloaded.md). Router xử lý HTTP 503 `API_KEY_AUTH_OVERLOADED` theo quy tắc 5xx khi các trường lỗi nhất quán. Wire giữ mã upstream khi router trả 502 cho client.
- Đạt 277 kiểm thử ngoại tuyến gồm phân loại, retry cùng cặp, chuyển leg và guard B1–B10 trước bước đồng bộ phiên bản Web. Chưa triển khai lên tiến trình phục vụ.

## [0.8.15] — 2026-12-14

Sửa `unsupported_summary` khi DSH tiếp tục sau lượt gián đoạn. Kiểm thử ngoại tuyến đạt 120 ca replay và issuer, gồm 12 ca mới, cùng 251 ca UI. [Bằng chứng và giới hạn](docs/investigations/cases/INV-20261214-011-dsh-summary.md).

## [0.8.14] — 2026-12-14

- Sửa [INV-20261214-008](docs/investigations/cases/INV-20261214-008-zcode-issuer.md). Tuyến tắt không còn quyết định issuer. Router lưu dấu nguồn của phản hồi đã hoàn tất theo client và phiên.
- ZCode có thể tiếp tục từ lịch sử độc lập khi tuyến đầu tắt và thiếu thông tin nguồn. Giữ nguyên deadline, cooldown và giới hạn gửi. Đạt 320 kiểm thử Python và 251 kiểm thử Web. [Phạm vi cấu hình](docs/backend/SESSION-CONTINUITY.md).

## [0.8.13] — 2026-12-14

- Thêm `NH_HISTORY_TURNS` để đối chiếu số lượt model trong lịch sử Responses ở đầu vào và sau dịch, kể cả replay và RC11. Sự kiện chỉ chứa siêu dữ liệu. [Quy tắc đo và kiểm chứng](docs/backend/HISTORY-TURN-POOL.md).
- Giữ nguyên giới hạn `turn` và `session`, chính sách retry và nội dung gửi upstream.

## [0.8.12] — 2026-12-14

- Nhận `openai_low_cache_paused` trong HTTP 429, lỗi gateway 502 và SSE. Giữ mã gốc trong chẩn đoán, trả 429 kèm `Retry-After` trước khi mở HTTP hoặc lỗi SSE sau đó. Tạm dừng hữu hạn theo credential và generation, chỉ cho một lần thử phục hồi trong mỗi 60 giây khi cần.
- Với `cli-dsh`, cho phép chuyển tuyến Responses khi có lịch sử độc lập và quan hệ tool đầy đủ. Kiểm tra issuer trước và sau dịch. Giữ hạn tổng 600 giây khi bật Bảo vệ phiên và dành tối đa 60 giây mặc định cho provider độc lập. Không tự bật bộ đệm.
- SSE giữ metadata rỗng trước commit, phát tool thật ngay và chặn lỗi thứ hai sau terminal Responses. Tách mốc nhận headers, byte, nội dung và thời điểm công bố. [Bằng chứng, kiểm thử và hoàn tác](docs/investigations/cases/INV-20261214-004-dsh-replay.md).

## [0.8.11] — 2026-12-14

### P12 — Nghiệm thu ngoại tuyến

- Đạt 2.401 ca Python, 251 ca Vitest và build Web. B10 chạy riêng còn báo 16 tệp UI đã thay đổi trước P12. [Hồ sơ phát hành](docs/backend/UNIFIED-RECOVERY-RELEASE.md) ghi kết quả bốn giao thức, giới hạn kiểm chứng và cách hoàn tác theo revision. Chưa triển khai live.

### P11 — Cấu hình stream trong Bảo vệ phiên

- [Clients](docs/guides/USER-GUIDE.md) cho chọn trả trực tiếp hoặc giữ đến khi hoàn tất theo Provider. Xem trước từng tuyến, cảnh báo chi phí, thiếu lượt và quy tắc quản trị. Chuyển đổi dùng revision của client và danh mục. Có thể hoàn tác lần lưu gần nhất trong cùng thẻ.
- Providers hiển thị liên kết sang Clients và thông tin cấu hình cũ. Lưu Provider không gửi lại cờ đệm hay thời lượng. Giữ nguyên logic backend.
- Đạt 251/251 ca Vitest trên 48 tệp, 63 ca Python về REST, Provider, Tray và B1–B9, 15 ca thiết kế và phiên bản. `npm run build` thành công với 222 module. B10 chạy riêng báo 16 tệp UI khác HEAD, gồm 11 tệp đã thay đổi trước P11. Chưa kiểm chứng live hoặc build native.

### Modern Web Guidance

Dùng nhóm chọn có nhãn và hộp kiểm theo Provider. Không cho lưu phạm vi rỗng. Đã thử bản build trên Chromium với API giả lập ở 1366 px sáng và 390 px tối. Chọn bằng bàn phím, lưu, tải lại, hoàn tác và hiển thị `v0.8.11` đều đạt. Hộp thoại không tràn ngang, không có lỗi console.

## [0.8.10] — 2026-12-14

### P10 — Cấu hình stream qua REST và CLI

- [REST Client](docs/backend/SESSION-CONTINUITY.md#rest-quản-trị) hỗ trợ xem trước, chuyển đổi theo revision của client và danh mục, hoàn tác và bỏ qua lần chuyển lặp. Giao diện cũ vẫn giữ `stream` khi chỉnh thông số của hồ sơ đang bật.
- `effective_streams` cho biết chế độ, nguồn, trần thời gian, byte và số lần gửi từng tuyến. Router nêu tên quy tắc quản trị được ưu tiên. CLI và REST giữ cờ Provider cũ, kèm `legacy_stream_warning` trong phản hồi ghi. [Hướng dẫn vận hành](docs/guides/OPERATIONS.md).
- Đạt 368 ca hồi quy ngoại tuyến gồm B1–B9, Tray, [đối chiếu REST và CLI](tests/integration/test_unified_recovery_rest.py) và kiểm tra từ chối quy tắc sai trước khi ghi DB. Đạt thêm 15 ca design/version và 249 ca Vitest trên 48 tệp. Web build 222 module, bundle nhúng `0.8.10`. B10 báo cùng 11 tệp trước và sau phiên, mã băm diff `ui/src` giữ nguyên. Chưa chạy toàn bộ backend, build native hay kiểm chứng live.

## [0.8.9] — 2026-12-14

### P09 — Xem trước, lưu và hoàn tác hồ sơ stream theo client

- `nhctl client continuity validate` so sánh từng tuyến. `set --migrate-stream` kiểm tra revision của client và danh mục trước khi chuyển các cờ đệm đang bật thành danh sách provider. Lần chạy lại với revision hiện tại giữ nguyên cấu hình và không gửi reload. [Cú pháp và hoàn tác](docs/backend/SESSION-CONTINUITY.md#chuyển-đổi-stream-qua-cli-p09).
- Hồ sơ kế thừa, tắt hoặc có quy tắc quản trị liên quan không tự chuyển. Tắt riêng khi đang kế thừa hồ sơ stream mới giữ dấu `direct` để tránh vô tình bật lại bộ đệm cũ. Không sửa cờ provider hay schema SQLite.
- Đạt 320 ca ngoại tuyến gồm B1–B9, Tray và [chuyển đổi hai lần rồi hoàn tác qua ASGI](tests/integration/test_unified_recovery_cli.py). Vitest đạt 249/249 trên 48 tệp. Web build 222 module, bundle nhúng `0.8.9`. B10 báo cùng 11 tệp UI trước và sau phiên, gồm 8 tệp nguồn có sẵn thay đổi và 3 tệp đồng bộ phiên bản. Chưa chạy toàn bộ backend, build native hay triển khai live.

## [0.8.8] — 2026-12-14

### P08 — Heartbeat và kết quả phục hồi stream

- Bỏ heartbeat thừa khi bridge hoàn tất trong lúc mở HTTP. Sau khi mở HTTP, router gửi lỗi bằng một terminal SSE đúng giao thức. Khi hết hạn ghi HTTP, tác vụ bị hủy ghi 504. Khi client ngắt kết nối, router dừng thử lại, trả slot và ghi một kết quả 499.
- Với hồ sơ stream hợp nhất, log phân biệt [lý do dừng](docs/backend/SESSION-CONTINUITY.md#kết-quả-cuối-của-hồ-sơ-stream-hợp-nhất-p08-088) và bỏ thông báo lỗi tự do của request cùng từng lần thử, kể cả khi phục hồi thành công. Giữ nguyên Error Script, payload, giới hạn và cấu hình đã lưu.
- Kiểm chứng ngoại tuyến đạt 686 ca gồm B1–B9, [8 ca ASGI](tests/integration/test_unified_recovery_http.py) và [12 ca SQLite](tests/integration/test_unified_recovery_telemetry.py). Đạt thêm 15 ca design/version. Build Web thành công với 222 module. B10 trước và sau phiên báo cùng 11 tệp UI, gồm 8 tệp nguồn đã thay đổi từ trước và 3 tệp đồng bộ phiên bản. Chưa chạy toàn bộ suite, Vitest, build native hay kiểm chứng live.

## [0.8.7] — 2026-12-14

### P07 — Chọn chế độ stream trong Bảo vệ phiên

- Bridge chốt chế độ theo hồ sơ `stream` và provider đầu tiên đủ điều kiện. Cả trả trực tiếp trước commit và giữ đến khi hoàn tất đều dùng Error Script của leg khi bật hồ sơ mới. JSON và cấu hình cũ giữ hành vi trước đây.
- Bộ đệm mới dùng chung hạn và số lần gửi của request. Tổng byte upstream và đầu ra qua mọi lần thử tối đa 8 MiB. Chỉ công bố kết quả và sidecar khi stream hoàn tất và đóng thành công trong hạn. [Kế hoạch hợp nhất](docs/backend/UNIFIED-RECOVERY-PLAN.md).
- Kiểm chứng ngoại tuyến từ 37 ca RED đến 399 ca đạt, gồm 46 ca mô phỏng sự cố, 9 ca [giới hạn tại bridge](tests/integration/test_unified_recovery_bridge.py) và B1–B9. Đạt thêm 15 ca design/version. Build Web thành công với 222 module. B10 riêng báo 8 tệp nguồn UI có sẵn thay đổi và 3 tệp đồng bộ phiên bản. Chưa chạy toàn bộ suite, Vitest, build native hay kiểm chứng live.

## [0.8.6] — 2026-12-14

### P06 — Quyết định lỗi stream theo Error Script

- Hồ sơ mới dùng script của leg cho cả stream trực tiếp trước commit và stream giữ đến khi hoàn tất. `USER_INACTIVE` có bằng chứng upstream được xử lý theo script và các gate. 401 mơ hồ dừng mà không tăng chuỗi lỗi của key.
- [Kế hoạch hợp nhất](docs/backend/UNIFIED-RECOVERY-PLAN.md) dành việc nối hồ sơ vào bridge cho P07. Cấu hình đang dùng vẫn đi đường cũ.
- Phân biệt quota subscription với 429 giới hạn tốc độ ngay cả khi SSE chỉ nêu `insufficient_quota` trong `code`. Xem [hợp đồng stream](docs/backend/STREAM-RECOVERY.md#10-quyết-định-lỗi-stream-của-hồ-sơ-mới-p06-086).
- Kiểm thử ban đầu có 32 ca lỗi do thiếu nhánh mới. Ca bổ sung về quota SSE tái hiện `next_key` sai trước khi sửa. Sau sửa đạt 335 ca ngoại tuyến gồm 14 ca tích hợp P06 và 9 guard B1–B9, thêm 15 ca design/version. Build Web thành công với 222 module. B10 chạy riêng báo 8 tệp nguồn UI đã sửa trước phiên và 3 tệp phiên bản, tài liệu UI. Chưa chạy toàn bộ suite, Vitest hay triển khai live.

## [0.8.5] — 2026-12-14

### Added — Tạm bỏ qua leg khi tỷ lệ cache hit thấp

- Dùng Studio hoặc CLI để đặt [`cache_hit_guard`](docs/backend/CACHE-HIT-GUARD.md) trước leg cần theo dõi. Hook chỉ áp dụng cho leg kế tiếp sau khi mở rộng dây con. Tính năng mặc định tắt.
- Với mỗi cặp client–leg, router tính `tổng cached_tokens / tổng input_tokens` trên các request thành công gần nhất. Router tạm bỏ qua leg cho client đó nếu tỷ lệ dưới **30% trong 5 request** hoặc dưới **40% trong 8 request**.
- Mỗi quy tắc tự đặt lại khi từng request hợp lệ liên tiếp của cùng client trên cùng dây đều có tỷ lệ **trên 50%**, kể cả khi đi qua leg dự phòng. Quy tắc 5 request cần **8** lượt liên tiếp, quy tắc 8 request cần **10** lượt liên tiếp.

- Kiểm chứng ngoại tuyến đạt 11/11 ca bộ đếm và tích hợp, 270 ca hồi quy backend gồm thiết kế và kiến trúc B1–B9 (loại B10 do sửa UI), 249/249 Vitest và build Web 0.8.5. Chưa triển khai hoặc gọi upstream thật.

## [0.8.4] — 2026-12-13

### Thời gian đệm và Wire Trace

- Form Providers cho chỉnh `extra.buffered_stream_max_duration_s` từ 1 đến 3600 giây. Khi bật bộ đệm, provider chưa có giá trị riêng dùng 240 giây thay cho 120. Giữ nguyên trạng thái bật/tắt, policy quản trị, hạn request, 8 MiB và tối đa một lần gọi thêm.
- [INV-20261213-004](docs/investigations/cases/INV-20261213-004-xing8-buffer-time-limit.md) ghi nhận Wire báo chờ byte đầu ở 27 ca `buffer_time_limit` trên XING-8, trong đó 25 ca đã nhận frame SSE. Các bản ghi mới có mã 504 này hiển thị **Hết thời gian chờ của bộ đệm** với nguồn `router_buffer`.
- Kiểm chứng ngoại tuyến đạt 199 ca backend và tích hợp, 9 guard B1–B9 sau khi cập nhật số ca HTTP, 15 kiểm thử đặc tả và 247 Vitest. Loại B10 vì có sửa UI. Build 222 module. Phân loại lại trong bộ nhớ khớp 27/27 mẫu, giữ nguyên log cũ. Chưa triển khai backend.

### Modern Web Guidance

Ô số có nhãn và hướng dẫn, báo lỗi tại chỗ khi lưu và đưa focus về ô sai. Chromium với catalog giả lập đã kiểm tra mặc định, nhập sai, lưu và mở lại trên desktop sáng 1366 px và màn hình hẹp tối 390 px.

## [0.8.3] — 2026-12-13

### Fixed — Ngân sách gửi upstream

- P05 dùng chung `RequestBudget` ngay trước `client.send`. Gate, chờ slot và chuẩn bị DNS không tiêu lượt. Mỗi lần gửi RC11 live tiêu một lượt. Công tắc buffered cũ vẫn giới hạn hai lần gửi.
- Khi Bảo vệ phiên bật, stream ưu tiên retry cùng cặp cho lỗi tạm thời. Nếu còn lượt sau retry, router giữ lượt cuối cho provider độc lập đủ điều kiện. Log tách `dispatch_count`, `same_pair_retry_count` và `route_change_count`, giữ `retry_count` tương thích.
- Kiểm chứng ngoại tuyến đạt 282 ca gồm năm atom, integration (incident, deadline, stream recovery, bốn giao thức, relay, migration) và design/version. B1–B9 đạt 9/9. Chạy riêng `python.exe -m pytest -q tests/atoms/test_arch_guard.py::test_b10_ui_untouched` báo lỗi do đồng bộ `ui/AGENTS.md`, `ui/package.json`, `ui/package-lock.json`. Không thay đổi `ui/src/`.
- `npm run build` đạt 222 module, bundle nhúng `0.8.3`. Ca hủy preview tại `clients-continuity.test.ts:151` ghi nhận hai lần gọi API lần đầu. Chạy lại riêng `npm test -- --testTimeout=20000 --reporter=dot` trong `ui/` đạt 245/245. Chưa xác minh live hoặc rollout.

## [0.8.2] — 2026-12-13

### Fixed — Session Continuity deadline bounds

- Tính mốc chính từ hạn first-content và cap quản trị hiệu lực trước khi trừ reserve; chỉ trừ khi có backup provider hợp lệ. Với client idle 300s, margin 15s, reserve 75s: first-content còn 285s và mốc chính 210s; cap quản trị 120s cho mốc chính 45s. Cap nhỏ hơn reserve chặn dispatch; không có backup giữ nguyên cửa sổ.
- Buffered recovery nhận cùng monotonic clock với `RequestBudget`, tránh deadline chạy trên hai timeline.
- Xác minh offline: `91 passed, 1 deselected` ở nhóm P04 + architecture/design/version guard; B10 được loại vì metadata version UI phải đồng bộ, UI source không đổi. UI build PASS; chưa rollout hoặc xác minh live. Chi tiết tại [UNIFIED-RECOVERY-PLAN](docs/backend/UNIFIED-RECOVERY-PLAN.md).

> Agent: **ZCode** · Session Ref: `f9a32c9f-0674-44bf-8fe4-d7401dd50e76` (điều tra `INV-20261207-001`, 2026-12-07)

### Documentation

Các ghi nhận dưới đây là baseline điều tra trước sửa; bản vá source và kiểm chứng mới được ghi riêng tại 0.7.8/0.7.7, không thay kết luận lịch sử thành bằng chứng rollout.

- Điều tra `req-7cff07436cc64a4792582ecd8eee3655` (`RL35353`, XING-9, 2026-12-11): upstream trả `response.failed/upstream_error` sau27.154s, shield tap đã commit text trước9.451s; không sequence drift, target usage/cacheN/A. Đối chiếu10trước/2sau cùng session/leg/key/prefix, session38success/2lỗi; hai success sau thuộc turn3 nên không suy recovery của turn2. 1PNG377×374/38958B giữ3stage; exact message có cả3TEXT_TOOL request ở session khác, chưa quy nguyên nhânVision. Lưu [INV-20261211-004](docs/investigations/cases/INV-20261211-004-xing9-transient-failure-harness-interruption.md), cập nhật INDEX/SPEC; khuyến nghị buffered recovery tại lớp dùng chung, giữ cùng key/leg ở retry trước content boundary, nghiệm thu budget và receipt client trước rollout. Receipt ZCode4.2.0 xác nhận direct8000,SDK attempt1/canRetry=false,turn.failed; không outer recovery được ghi nhận, không nói đã hết10retry. Đính chính theo phản hồi người dùng: scope AND `cli-zcode`/`XING-9` là khuyến nghị quá hẹp; recovery phải ở lớp shared cho các client/leg được hỗ trợ, scope nhỏ chỉ canary/override. Validator hiện bắt ít nhất1scope và chặn wildcard nên chưa có global policy hợp lệ; cần mở rộng source, chưa triển khai. Budget240s/8MiB/1retry chỉ là ứng viên cho mẫu27s, không phải sizing chung (240s không chứa nổi failure330s). Đồng bộ giải thích tại STREAM-RECOVERY. Offline144focused+20bridge+6acceptancePASS,4exact probesPASS;design15PASS1.62s. Chỉ sửa hồ sơ, không đổi source/version/CLI/API/cài đặt; README/AGENTS/operation contracts giữ nguyên vì không thay hành vi triển khai. Không sửa DB/catalog live, endpoint, Harness hoặc restart/reload process.
  > Agent: **ZCode (new-provider-4/default)** · Session Ref: `4a8e500f-601e-4e68-9eac-928b753f1890`

- Điều tra `req-d709f600fc3045a4826f9b266a18eb90` (`RL 32625`, ZCode): `XING-9`/`XING-8` bị provider session turn-limit gate, `CLI-1` bị provider `paused`, `td-1` là leg thực gọi nhưng upstream trả `400` và preset `standard` áp dụng `4xx=stop`, nên không tới `FAN-6`. Kiểm tra tiếp theo yêu cầu người dùng xác nhận `td-1` hiện `VISION=block`, còn `td-2` cùng provider TD đã nhận `image_url` và trả 200; request VISION tự nhiên mới bị gate ở `td-1` rồi fallback qua `FAN-6` thành công. Vì vậy không kết luận provider TD toàn cục thiếu Vision; chưa biết nguyên nhân 400 của request gốc, không có image part trong upstream wire trace. Lưu bằng chứng bổ sung tại [INV-20261211-001](docs/investigations/cases/INV-20261211-001-zcode-400-no-next-leg.md). Chỉ đọc trace/diagnostics/SQLite `mode=ro`, không gửi canary mới, không sửa source, DB live, Harness hay runtime.
- Điều tra `req-49968ebd951f47719ce22133b686e0e0` (`RL 26718`, XING-2): upstream gửi terminal SSE `upstream_stream_read_error`, sequence lùi `0 <= 2`; shield live tap mở `byte_limit` từ chunk `response.created` 86089 B trước lỗi 5.421s. Đối chiếu 10 trước + 8 sau: cache sát lỗi `99.338% → 99.994%`, lỗi thiếu usage là N/A; prelude lớn và sidecar warning còn có trên success. Lưu [INV-20261207-001](docs/investigations/cases/INV-20261207-001-xing2-oversized-prelude-stream-read-error.md), cập nhật INDEX/SPEC để phân biệt với ca non_holdable 2026-12-06; probe synthetic hai tap mode xác nhận replay compact giữ được trước byte đầu nhưng tap commit; phát hiện exact code/message chưa được classifier 0.7.7 nhận là server transient, buffered force_stop không retry; SDK pi-ai/Harness nguyên trạng trả PI_AI_ERROR (chưa có receipt ZCode). Ghi giới hạn vào STREAM-RECOVERY. Khuyến nghị sửa/kiểm chứng classifier tại router và buffered opt-in có giới hạn sau nghiệm thu ZCode, không sửa/bật runtime. `/health` hiện báo 0.7.7, không chứng minh exact revision/policy lúc lỗi. README/AGENTS/API/operation contract không đổi vì phiên chỉ điều tra, không thay CLI/API/cài đặt/version hoặc cơ chế recovery.
- Điều tra `req-3b5a20681a2940be9b77ad79573cec1e` (`RL 24334`, XING-5): telemetry live chốt shield mở vì reasoning `non_holdable`; upstream phát 120 text deltas rồi `response.failed / upstream_error`, sequence lùi. Cache lân cận cùng identity `66.71% → 67.67%`; lỗi thiếu usage là N/A. Lưu [INV-20261206-001](docs/investigations/cases/INV-20261206-001-xing5-postcommit-upstream-failure-harness-recovery.md), đối chiếu hai tap mode và source DSH `0.2.2-rc.5`, đã đính chính phạm vi theo người dùng: đề xuất chuẩn hóa terminal lỗi tại nh-router, tùy chọn buffered recovery có giới hạn trước khi phát nội dung; không sửa Harness. Đây là baseline trước triển khai; bản vá source 0.7.7 ở dưới. Không thay runtime/routing live.

## [0.8.1] — 2026-12-13

### Added — Cấu hình Session Continuity theo client

- Trang **Clients** cho phép xem trước cấu hình, chỉnh các trường nâng cao và bật heartbeat riêng cho từng client. Heartbeat mặc định tắt.
- `nhctl client continuity` và REST API dùng chung cấu hình lưu trong SQLite. Router từ chối ghi đè nếu cấu hình đã thay đổi từ lúc đọc. Sau khi lưu, router nạp lại snapshot client cho request mới. Request đang xử lý giữ nguyên cấu hình ban đầu.
- Trang **Logs** hiển thị metadata phục hồi của request mà không ghi nội dung hội thoại.

### Fixed

- Cấu hình môi trường rỗng `NH_SESSION_CONTINUITY={}` không còn tự bật Session Continuity. Xem [hợp đồng](docs/backend/SESSION-CONTINUITY.md) và [hướng dẫn vận hành](docs/guides/OPERATIONS.md).

### Kiểm chứng 0.8.1 và ba vòng rà soát

- Backend, integration, E2E và design đạt 2.194 ca trong 1.630,96 giây. B10 chạy riêng, đạt trên HEAD `150daa4` và báo 1 lỗi đúng phạm vi thay đổi `ui/` của bản full-stack. Không sửa guard. Nhóm trọng tâm chạy lại sau khi bổ sung kiểm thử CLI trên schema cũ và đồng bộ CLI ↔ REST đạt 220/220, gồm 9 guard kiến trúc và 15 ca design/version. Hai lần chạy có các ca trùng nhau.
- Một lượt kiểm tra đồng thời ghi nhận 218 đạt và 1 lỗi ở `test_absolute_timeout_stops_attempt[connect]` trước dispatch trong cửa sổ 350 ms. Chạy riêng cả tệp trên HEAD và bản mới đều đạt 6/6. Giữ nguyên deadline và assertion. Fixture `INV-20261213-002` đạt 16/16.
- Vòng 1 kiểm tra ghi đồng thời, khôi phục sau khi nạp lỗi và snapshot của request đang chạy. Đã tách xác nhận daemon khỏi kết quả tính cục bộ của CLI, bổ sung thông báo migration cho DB cũ và sửa hướng dẫn rollback.
- Vòng 2 kiểm tra REST, quyền quản trị và giao diện. Đã giữ `null` khi sửa trường khác, xử lý xung đột bằng tiếng Việt và tách CSS của Logs khỏi hộp thoại Clients. Vitest đạt 245/245 trong 48 tệp. TypeScript và Vite build thành công với 222 module.
- Vòng 3 đối chiếu migration, phiên bản, đường proxy và cache. Ca cập nhật giữa stream giữ heartbeat ở request cũ, tắt ở request mới, mỗi request gửi đúng một lần với cùng URL, payload và thông tin xác thực. Các kiểm thử dùng dữ liệu tạm, không triển khai live.

### Modern Web Guidance

Playwright Chromium 145 đạt 4/4 cấu hình sáng và tối ở 1440×960 và 390×844 giả lập cảm ứng. Đã kiểm tra focus bằng bàn phím, hủy, xem trước, lưu và mở lại, tắt, khôi phục kế thừa và xử lý 409. Không có lỗi trang hoặc tràn ngang hộp thoại. Chưa thử thiết bị cảm ứng thật hay trình đọc màn hình.

## [0.8.0] — 2026-12-13

Session Continuity và Adaptive Failover: router giữ phiên làm việc của AI Coding Harness khi upstream gặp sự cố, thay vì để agent gãy lượt giữa chừng. Nguồn: [INV-20261213-002](docs/investigations/cases/INV-20261213-002-xing-preheader-timeout-loop.md). Hợp đồng, cấu hình và rollout: [SESSION-CONTINUITY](docs/backend/SESSION-CONTINUITY.md); bằng chứng trước/sau trên incident fixture: [CONTINUITY-INCIDENT](docs/backend/CONTINUITY-INCIDENT.md); ba vòng audit và baseline B10: [CONTINUITY-AUDIT](docs/backend/CONTINUITY-AUDIT.md).

### Added

- **Ngân sách request monotonic** (`L2_domain/continuity_policy`, `L2_domain/session_continuity`): deadline tính từ ingress, không reset khi retry/đổi leg/đổi key/buffer. Theo dõi riêng thời gian tới headers, tới nội dung đầu, khoảng im lặng sau semantic event và trần toàn request. Cấu hình `NH_SESSION_CONTINUITY` (JSON) với `default`/`clients`/`providers`/`legs`, validate lúc khởi động.
- **Provider-aware adaptive failover** (`L3_protocol_bridge/continuity_route`): giữ chỗ thời gian cho provider độc lập khi còn ứng viên hợp lệ; sau hai lỗi chậm của một domain, so chi phí quan sát với thời gian còn lại tới mốc dự phòng; bỏ qua candidate cùng failure domain trong phạm vi request. Không mutate routing template, catalog, credential health.
- **Shared classifier** (`L2_domain/error_script_evidence`): một nguồn phân loại cho live, buffered, JSON và recovery. Nhận diện `error.code == request_loop_detected` từ field cấu trúc (không phụ thuộc hostname/message), phân biệt loop định tuyến upstream với invalid payload thật.
- **Disconnect monitor toàn cục** (`L4b_http/http_proxy_wait`, `http_proxy_response`): bắt `http.disconnect` trước headers cho cả live, buffered, JSON và heartbeat; hủy attempt, dừng dispatch, đóng generator, trả semaphore.
- **SSE heartbeat** (`L4b_http/http_proxy_heartbeat`): comment `: keepalive` giữ kết nối downstream trong lúc retry/buffer, chỉ phát khi client opt-in `heartbeat_s`, không tạo text/reasoning/tool call/completion giả, không đổi `sequence_number`.
- **Idempotency và single-flight** (`L4b_http/http_flight_policy`, `http_singleflight`): gộp retry chồng request khi client cung cấp `x-nh-singleflight: 1` + idempotency key; digest phủ principal, snapshot, method, path, query, body và header; replay chỉ cho body JSON text-only đã hoàn thành.
- **Issuer fence** (`L3_protocol_bridge/issuer_fence`): ghim issuer hiệu lực đầu tiên khi payload có `encrypted_content`, loại candidate khác issuer trước dispatch.
- **Stream progress** (`L3_protocol_bridge/stream_progress`): quan sát byte đã dịch trước khi yield để phát hiện semantic thật, buffer frame SSE bị chia giữa hai chunk.
- **Telemetry zero-content** (`NH_REQUEST_DEADLINE_STARTED`, `NH_REQUEST_DEADLINE_PRESSURE`, `NH_REQUEST_DEADLINE_EXHAUSTED`, `NH_PROVIDER_BUDGET_RESERVED`, `NH_PROVIDER_FAILOVER_SELECTED`, `NH_UPSTREAM_ROUTE_LOOP`, `NH_CLIENT_DISCONNECTED_PREHEADER`, `NH_REQUEST_RECOVERY_SUCCEEDED`, `NH_REQUEST_RECOVERY_EXHAUSTED`, `NH_REQUEST_COMPLETED`) kèm `recovery_outcome`, `cancellation_source`, `first_*_ms`, `heartbeat_count`, `semantic_committed`.
- **Global policy cho buffered recovery**: đúng một policy `"global": true` làm fallback sau khi xét policy khớp scope; `provider_ids` trở thành scope hợp lệ.

### Changed

- `stream_recovery_budget.failure_policy` quyết định theo semantic evidence thay vì HTTP status thô: buffered và live nay cùng nhận một lỗi `400 upstream_error` là transient, cùng dừng trên loop. Auth/quota/policy/invalid thật giữ nguyên precedence.
- Route loop chuyển sang `next_leg` không phạt key, không áp RC11, không bị custom error rules ghi đè; hết tuyến trả `502 request_loop_detected` trước commit, terminal đúng giao thức sau commit.
- `upstream_http_probe` gửi request với `stream=True` rồi `aread()` body để không mất HTTP status khi đọc body lỗi thất bại; giữ headers của response lỗi.
- `stream_live_sse` rút còn 244 dòng, chuyển quan sát tiến trình sang `stream_progress`; `stream_post_byte_outcome` không tính streak/burst cho `router_deadline` và route loop đã biết.
- `upstream_http_executor` và `stream_and_response_bridge` thu gọn import, `__init__.py` re-export từ module nguồn thật.

### Fixed

- HTTP 400 `request_loop_detected` bị phân loại là `client_4xx` và STOP dù lỗi thuộc định tuyến relay; nay là lỗi hạ tầng có phạm vi provider.
- Một 5xx chứa chuỗi kiểu `client_not_allowed` bị nâng thành auth denial 401 và phạt key; nay 5xx chỉ đọc field cấu trúc.
- Mất HTTP status của body lỗi JSON khi `aread()` ném (400/401/403/429 hiện thành status 0).
- Timer header deadline cũ vẫn hủy request sau khi heartbeat đã mở HTTP.
- Idle timeout của ingress có thể tiêu hết cửa sổ chính, không còn chỗ cho provider dự phòng.
- Route loop không để lại bằng chứng SQLite; nay phát `NH_UPSTREAM_ROUTE_LOOP` kèm `recovery_outcome`.
- Frame SSE bị chia giữa hai chunk bị bỏ qua khi phát hiện semantic; frame chỉ có khoảng trắng bị tính nhầm là nội dung.

### Tests

Baseline trước phiên: 169 focused backend/integration, 15 design spec, 8 OfflineExchange probe. Sau khi hoàn tất: 11 atom mới (165–175), 6 file integration `test_continuity_*`, tổng backend + integration + design spec + e2e chạy lại đầy đủ; xem bảng PASS/FAIL trong [SESSION-CONTINUITY §15](docs/backend/SESSION-CONTINUITY.md#15-kiểm-chứng). Toàn bộ là offline: fake clock, `httpx.MockTransport`, ASGI fixture, SQLite `tmp_path`.

### Limits

Chưa rollout, chưa live verify, chưa có client receipt trực tiếp cho `RL 39990`. Không cứu được lượt khi client đã nhận semantic output rồi đứt hoặc đã đóng kết nối; không cam kết thành công khi mọi provider đều hỏng. Single-flight chỉ hiệu lực khi client gửi idempotency key tường minh. Reserve dùng latency quan sát trong cùng request, chưa dùng latency history. `NH_SESSION_CONTINUITY` chưa có bề mặt CLI/UI. Xem [giới hạn còn tồn tại](docs/backend/SESSION-CONTINUITY.md#14-giới-hạn-còn-tồn-tại).


## [0.7.16] — 2026-12-13

- Thay **Mở cửa sổ Log nổi** trong Tray bằng **Mở NH Logs**. Windows mở trực tiếp `%APPDATA%\nh-logs\nh-logs.exe`. Tray báo lỗi nếu thiếu file hoặc Windows từ chối mở. NH Logs dùng cấu hình riêng và tiếp tục chạy khi thoát Router.
- Giữ nguyên `nhctl flying-logs` và bản phát hành NH Logs. Đồng bộ phiên bản và build Web thành công. Kiểm thử callback với hàm mở tệp giả lập, chưa bấm menu trên desktop thật.

## [0.7.15] — 2026-12-11

> Agent: **ZCode** · Session Ref: `17a6827b-03a0-4dac-bcc7-77f251f973b7`

Nguồn: khuyến nghị ở [INV-20261211-004 §6](docs/investigations/cases/INV-20261211-004-xing9-transient-failure-harness-interruption.md) — upstream trả `response.failed / upstream_error` sau khi đã phát text (27.154s), Harness dừng turn. `0.7.15` bổ sung cách bật cơ chế buffered recovery có từ `0.7.7` theo từng provider, không cần biến môi trường. Đây là **opt-in theo provider**, không phải global policy mà hồ sơ đề xuất: validator vẫn bắt policy có ít nhất một scope.

### Added
- **`providers.extra.buffered_stream_recovery`** (boolean, mặc định tắt, không đổi DDL): `L1/repo_catalog_policy.merge_provider_extra` chỉ nhận `bool` cho cả `extra` lẫn `extra_json`; `null`, chuỗi, số, list/object bị `CatalogValidationError`; thiếu khóa giữ absent, update partial giữ giá trị hiện tại và các khóa khác, `false` được lưu tường minh.
- **CLI:** `nhctl provider add|create|update --buffered-stream-recovery` / `--no-buffered-stream-recovery` (`L4a_cli/cli_catalog` đăng ký cặp cờ loại trừ nhau, `cli_catalog_providers._collect` gộp vào `extra`). Không truyền cờ thì giữ nguyên; cờ tường minh thắng khóa cùng tên trong `--extra-json`.
- **Web UI:** switch **"Phục hồi stream bằng bộ đệm"** trong form Thêm/Sửa Provider (`screen-providers-dialogs.ts`, `screen-providers.ts`), hydrate strict `=== true`, hint nêu budget mặc định, precedence, mất streaming và chi phí retry.
- HTTP `POST/PATCH /api/providers` nhận cùng trường qua shared L1, trả `400` cho giá trị không phải boolean.

### Changed
- `L3/stream_recovery_budget.resolve_stream_recovery`: khi không có policy nào khớp và `ExecutionOptions.stream_recovery_policies is None`, provider của candidate đầu tiên đủ static/turn gate + usable credential có strict `true` sẽ dùng `StreamRecoveryPolicy('provider-buffered-recovery', leg_ids=(leg_id,))` với budget mặc định **8 MiB / 120 giây / 1 lượt gọi thêm**. Thứ tự ưu tiên: tuple `ExecutionOptions` tường minh (rỗng = tắt) → policy `NH_STREAM_RECOVERY_POLICIES` khớp (budget riêng) → toggle provider → live. Chỉ áp dụng cho request streaming; classifier, shield, cache identity, payload và failure policy không đổi.
- `L4b_http/http_proxy`: bật theo dõi `http.disconnect` trước headers khi có policy môi trường **hoặc** bất kỳ provider nào bật toggle và request là streaming (`stream: true` hoặc route `:streamGenerateContent`), để hủy upstream khi client ngắt kết nối ở chế độ chỉ bật qua provider. `atom.py` giữ 120 dòng.
- Đồng bộ Python/Web/npm-lock/native/Cargo-lock và docs lên `0.7.15`.

### Fixed
- Regression do chính phiên này tạo ra: form Provider luôn chèn `buffered_stream_recovery: false` vào `extra` khi lưu, kể cả khi provider chưa từng bật và người dùng không chạm switch → full UI `1 failed / 226 passed` tại `m5-features.test.ts` "Item 1: Provider UA 3-mode…". Sửa source: chỉ gửi khóa khi tạo với switch bật hoặc khi đổi switch so với giá trị đã hydrate; không sửa test cũ. Sau sửa full UI `229/229`.

### Modern Web Guidance
- Tra `switch`, `forms`, `accessibility`: dùng switch house `<nh-form-field kind="switch">` (`.checked`, `nh-change.detail.checked`) với nhãn hiển thị và hint gắn qua `aria-describedby`; không dùng thuộc tính `switch` gốc (Chrome/Edge/Firefox chưa hỗ trợ), không thêm dependency, không sửa shared control.

### Verification
Mọi HTTP là `httpx.MockTransport`, DB dùng `tmp_path`; không gọi upstream trả phí.

```powershell
Set-Location .
python.exe -B -m pytest -q tests/atoms/test_L1_repo_catalog_policy.py tests/atoms/test_L1_repo_catalog_providers.py tests/atoms/test_L4a_cli_catalog.py tests/atoms/test_L4a_cli_catalog_providers.py tests/atoms/test_L4b_http_catalog.py tests/atoms/test_L3_stream_recovery_budget.py tests/atoms/test_L2_stream_recovery_policy.py tests/atoms/test_L3_stream_terminal_error.py tests/atoms/test_L3_stream_buffered_recovery.py tests/atoms/test_L3_stream_and_response_bridge.py tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_L4b_http_proxy_wait.py tests/integration/test_stream_recovery_contract.py tests/test_design_spec.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"
node "C:/Program Files/nodejs/node_modules/npm/bin/npm-cli.js" --prefix ./ui test -- --testTimeout=20000
node "C:/Program Files/nodejs/node_modules/npm/bin/npm-cli.js" --prefix ./ui run build
```

- **Backend focused: `322 passed, 1 deselected, 78.90s`, exit 0** (B10 loại vì phiên này có sửa `ui/`). Số từng file đã đếm: catalog policy `8`, provider persistence `26`, CLI catalog `10`, CLI provider `9`, HTTP catalog `8`, recovery budget `29`, stream bridge `22`, HTTP proxy `16`, proxy wait `6`, integration recovery `58`, architecture `9`; phần còn lại là stream policy/terminal/buffered, upstream executor và `15` design/version. Đây là tập trực tiếp liên quan, không phải full backend suite.
- **RED → GREEN runtime:** trước khi sửa resolver/monitor: `10 failed, 9 passed` — 2 case toggle strict `true` bị bỏ qua, 1 case precedence, 1 case disconnect chỉ bật qua provider không hủy, 6 case integration tap/replay không retry. Sau sửa `19 passed` cho cùng `-k`. Một kỳ vọng test precedence ban đầu sai (tôi đặt provider `false` chặn policy môi trường khớp); đã sửa theo hợp đồng đã chọn là policy môi trường thắng, không đổi source cho vế đó.
- **Persistence/CLI/API:** RED trước sửa (non-bool được chấp nhận, cờ CLI chưa đăng ký) → GREEN `61` test trong bốn file (`8 + 26 + 9 + 8`) và `10` test CLI catalog.
- **UI:** full Vitest lần đầu `1 failed / 226 passed (227)`, `34.24s` do regression ở mục Fixed; sau sửa `229/229 PASS`, `46` files, `29.93s`, Node `24.13.1`.
- **Web build:** PASS, typecheck + Vite, `216` modules, `3.03s`, bundle `main-LRnoNS7L.js` nhúng `0.7.15`.
- **Native Windows:** `cargo build --manifest-path ./desktop/flying-logs/Cargo.toml --release --locked --offline` → PASS, `nh-flying-logs v0.7.15`, `3m01s`; không mở native GUI.
- **Guard sau khi cập nhật `ATOM.md`:** `test_arch_guard.py -k "not test_b10_ui_untouched"` + `test_design_spec.py` → `24 passed, 1 deselected, 13.29s` (`9` architecture B1–B9 + `15` design/version). `git diff --check` sạch.

### Docs
- Cập nhật: `README`, `SPEC`, `AGENTS.md` / `app/AGENTS.md` / `ui/AGENTS.md`, [STREAM-RECOVERY §2.1 và §8](docs/backend/STREAM-RECOVERY.md), [UI-SPEC §13.1](docs/design/UI-SPEC.md), `USER-GUIDE`, `CLI-GUIDE`, `OPERATIONS`, `skills/routing-studio-agent/SKILL.md`, `ATOM.md` của 8 atom chạm (`repo_catalog_policy`, `repo_catalog_providers`, `cli_catalog`, `cli_catalog_providers`, `http_catalog`, `stream_recovery_budget`, `stream_and_response_bridge`, `http_proxy`), và hậu kỳ `§10` của `INV-20261211-004` cùng `INDEX`.
- Không đổi và lý do: `LOGGING-SPEC` / `VISION-REQUEST-TELEMETRY` / `TURN-LIMIT-SPEC` (không thêm event, cột hay rule mới); schema/DDL/migration docs (dùng `extra_json` sẵn có); `COMPONENTS.md` và component contracts (dùng switch house, không đổi API component); `desktop/flying-logs` docs (native chỉ đổi version); `ATOM-DEV-GUIDE`, `BACKEND-REBUILD-PLAN`, audit/backlog/reports (giữ baseline lịch sử); các hồ sơ điều tra khác (không phải đối tượng của thay đổi).

### Chưa làm / Chưa verify
- Chưa nghiệm thu upstream/ZCode thật, rollout/drain hay restart/reload; không bật toggle trên catalog/DB live; không commit/push.
- Chưa chạy full backend/E2E và `tests/sdk` (cần biến môi trường SDK). Chưa mở native GUI, chưa kiểm browser/thiết bị thật; form chỉ test trên jsdom.
- Client tự retry thêm trên lỗi HTTP trả về trước headers (hai tầng retry) chưa đo.
- **Nhận định SAI → Sự thật ĐÚNG:** "toggle mặc định đủ cho XING-9" là sai: deadline 120 giây là tổng mọi attempt, trong khi `RL35349` thành công sau `145.542s` (bảng §3.2 của `INV-20261211-004`) sẽ bị dừng với `buffer_time_limit`; ca ~330s cũng nằm ngoài budget. Budget lớn hơn phải dùng policy môi trường.

## [0.7.14] — 2026-12-11

> Agent: **ZCode (new-provider-4/default)** · Session Ref: `20261211-203640`

### Added
- Telemetry VISION zero-content: 3 atom mới `L0_foundation/vision_image_probe` (#162), `L0_foundation/vision_payload_metrics` (#163), `L3_protocol_bridge/vision_request_diagnostics` (#164), tổng `164` atom. Sự kiện `NH_VISION_REQUEST_METADATA` (INFO, category `vision_request`) ghi số ảnh theo source/location/detail, byte estimate/decoded inline, kích thước header, `max_image_pixels`, `image_tiles_512`, cờ `scan_truncated` và ngân sách catalog (`max_context`, `allow_context_up_to`, `allow_output_up_to`, requested output, routing estimate).
- Gắn 3 stage: `inbound` tại `L3/inbound_adapter.adapt_inbound_request` (vẫn ghi khi request bị gate/unassigned), `client_req` trước và `upstream_req` sau `translate_for_attempt` tại `L3/upstream_attempt_io.prepare_attempt_wire` — cho phép thấy ảnh mất qua translation mà không đọc payload.
- Sự kiện `NH_VISION_METADATA_UNAVAILABLE` (WARNING, thông điệp cố định) khi bước đo lỗi; request không bị ảnh hưởng.
- [Hợp đồng, cách tra log và giới hạn](docs/backend/VISION-REQUEST-TELEMETRY.md). Không đổi DDL SQLite.

### Changed
- `L3/log_event_codec`: allowlist tường minh các key đếm số mới (`routing_estimated_context_tokens`, `routing_image_tokens_each`, `image_tokens_reference_low/high/unknown`) để redaction không thay bằng `[REDACTED]`; các key `*_token` khác vẫn bị che.
- Đồng bộ Python/Web/npm-lock/native/Cargo-lock và docs lên `0.7.14`; `ui/src/` không đổi.

### Modern Web Guidance
- Không áp dụng: phiên này không sửa component/screen; chỉ rebuild artifact theo Rule §0.

### Verification
- L0 probe: RED `ImportError` (exit 2) → GREEN **58 passed, 1.33s**; `git diff --check` exit 0.
- L0 metrics: RED **10 failed, 24 passed** → GREEN cùng `test_arch_guard.py -k "not test_b10_ui_untouched"` **43 passed, 1 deselected, 10.77s**; atom 203 dòng, rộng tối đa 132 cột; stress 128 ảnh PNG cực đại cho JSON compact **1.370 bytes** (dưới cận 2.800).
- L3 telemetry + caller atom: `test_L3_vision_request_diagnostics.py`, `test_L0_vision_image_probe.py`, `test_L0_vision_payload_metrics.py`, `test_L3_upstream_attempt_io.py`, `test_L3_inbound_adapter.py`, `test_L3_log_event_codec.py` → lần đầu **121 passed, 4.98s**, đo lại cuối phiên **132 passed, 2.67s**, exit 0 (atom L0 nhận thêm case sau lần đo đầu; `test_L3_vision_request_diagnostics.py` riêng `12/12`).
- `test_design_spec.py` + `test_arch_guard.py -k "not test_b10_ui_untouched"` sau khi cập nhật hồ sơ/ATOM.md → **24 passed, 1 deselected, 20.56s**, exit 0.
- Integration `tests/integration/test_vision_metadata_contract.py` (+3 file atom VISION) → **109 passed, 4.58s**, exit 0: tap/replay × live/buffered, retry 2 attempt giữ identity, `1 + 2*attempts` sự kiện, stage `inbound`/`client_req`/`upstream_req`, gate `503` vẫn ghi `inbound`, SQLite roundtrip, không lộ `image_url`/`call_id`, mỗi `context_json` <= 4.096 bytes. Lượt đầu **2 failed** vì assert `usage` sai cho nhánh live (`response.usage` là `None`); sửa assertion theo đúng hợp đồng streaming, không nới guard production.
- Caller + architecture: **127 passed, 1 deselected, 66.87s** exit 0; `test_design_spec.py` **15 passed**. `B10` loại riêng vì `ui/` dirty có sẵn và phiên buộc đồng bộ `ui/package.json`/rebuild; không sửa hoặc làm yếu guard.
- UI `npx vitest run --testTimeout=20000`: **217/217 PASS**, 46 files, Node **24.13.1**. `npm run build`: PASS, typecheck + Vite **7.3.8**, **216 modules**, bundle nhúng `0.7.14`. Native `cargo build --release --locked --offline`: PASS, `nh-flying-logs v0.7.14`.
- Chưa chạy lại full backend/E2E suite, không rollout/restart runtime, không gọi upstream trả phí, không chạm catalog/DB live, không commit. Token reference 85/170 chỉ là scenario legacy tham chiếu, không phải token thật của vendor.

### Chốt commit và push — 2026-12-11
- Kiểm thử trong phiên chốt: **341/341 PASS, 80.54s** gồm `test_L0_time_lock_policy`, `test_L1_repo_template_chains`, `test_L2_draft_hook_config`, `test_L2_draft_ops_chains`, `test_L2_chain_hook_policy`, `test_L2_chain_expander`, `test_L2_routing_selector`, `test_L2_routing_candidate_picker`, `test_L2_routing_overlay_view`, `test_L4a_cli_routing_draft_chains`, `test_L4b_http_routing`, `test_L3_time_lock_routing`, `test_L3_upstream_http_executor`, ba atom VISION, `test_L3_upstream_attempt_io`, `test_L3_inbound_adapter`, `test_L3_log_event_codec`, integration `test_vision_metadata_contract` và `test_design_spec`.
- Guard kiến trúc: **9 PASS, 1 deselected, 76.25s** với `python.exe -m pytest -q tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`. B10 chỉ áp dụng khi dev thuần backend; commit này gồm thay đổi UI `time_lock` có sẵn và đồng bộ version bắt buộc, không sửa guard.
- UI tập trung: `npm --prefix ./ui test -- --testTimeout=20000 src/__tests__/m5-features.test.ts src/__tests__/studio-time-lock.test.ts` → **20/20 PASS, 2 files, 68.89s**, Node **24.13.1**. Badge README ghi phạm vi này; **217/217** phía trên là baseline lần chạy trước, không phải full UI suite vừa chạy.
- Web `npm --prefix ./ui run build`: PASS, typecheck + Vite **7.3.8**, **216 modules, 28.45s**, bundle `main-DBJ7kLce.js` xác nhận version `0.7.14`. Native Windows `cargo build --manifest-path ./desktop/flying-logs/Cargo.toml --release --locked --offline`: PASS, **1m08s**. Artifact build bị ignore theo quy ước repo.
- Probe SDK cài đặt: `DSH_NODE_EXECUTABLE='C:/Program Files/nodejs/node.exe' NH_ZCODE_BUNDLE='<user-home>/AppData/Local/Programs/ZCode/resources/glm/zcode.cjs' python.exe -m pytest -q ./tests/sdk/test_installed_zcode.py` → **9/9 PASS, 5.47s**; đọc/trích hàm trong VM, không chạy entrypoint bundle hoặc xác nhận session ZCode end-to-end. Hướng dẫn tái lập và giới hạn tại `INV-20261210-001` §9.
- Rà soát **291** tài liệu text tracked và **452** ứng viên theo tên/đường dẫn của inventory rộng: cập nhật `LOGGING-SPEC` (taxonomy/allowlist), ba `ATOM.md` caller VISION, `VISION-REQUEST-TELEMETRY` (envelope `.data`, `.context`, trace mặc định full, budget/schema), `skills/routing-studio-agent/SKILL.md` (time_lock/scope/CLI), `INV-20261211-001` (đủ chín mục) và công thức SDK trong `INV-20261210-001`. Các docs chính README/SPEC/root/app/ui AGENTS, UI-SPEC, CLI-GUIDE, USER-GUIDE, INDEX và hợp đồng time-lock đã đồng bộ.
- `OPERATIONS`, đặc tả/schema DB/API không đổi ngoài phần hướng dẫn tham số đã cập nhật: không có DDL/endpoint/deploy mới; native README/spec log nổi giữ nguyên vì không đổi UX/protocol/schema native. `COMPONENTS`, component contracts/mockups, UI library/dev guides không đổi vì không đổi API component/thư viện/quy trình build. Kế hoạch rebuild, audit/legacy và reports giữ baseline lịch sử; không dùng số liệu cũ làm bằng chứng hiện hành. Không sửa quy tắc AGENTS ngoài header/tiến độ phiên bản.
- Phạm vi commit gộp source `time_lock` của 0.7.13, VISION của 0.7.14 và hồ sơ điều tra đi kèm. Dòng “`ui/src/` không đổi” ở mục 0.7.14 mô tả riêng bước VISION, không mô tả toàn bộ diff từ 0.7.12.
- Chưa chạy full backend/UI/E2E hoặc live GUI trong phiên chốt; không rollout/restart, không sửa catalog/DB live. Build native chỉ xác nhận target Windows cục bộ.

## [0.7.13] — 2026-12-07

> Agent: **ZCode (new-provider-4/default)** · Session Ref: `20261211-203640` (chốt commit cùng 0.7.14)

### Added
- Hook `time_lock`: Allow cho qua trong các khoảng giờ, Block chặn trong khoảng; ngoài giờ đảo kết quả. Một hook có nhiều khoảng (OR), mặc định UTC+7, hỗ trợ qua nửa đêm, bắt đầu inclusive/kết thúc exclusive.
- Chỉ gắn khóa với leg kế tiếp sau mở rộng dây con; tiêu thụ kể cả leg disabled, giữ binding khi ưu tiên requested model. Nhiều khóa liên tiếp kết hợp AND. Leg bị khóa được bỏ qua trước gọi upstream, không phạt/đổi key; UA/header giữ phạm vi cộng dồn.
- Studio có `+ Hook → Khóa thời gian`, hai khoảng mẫu 09–11/13–17, chỉnh mode và giờ/UTC offset, thêm/xóa khoảng. CLI hook add/update nhận `--mode` và `--time-windows-json`; JSON draft lưu `mode`/`time_windows`.
- [Hợp đồng thời gian và cách dùng](docs/backend/TIME-LOCK-HOOK-SPEC.md). Không đổi DDL SQLite.

### Changed
- Đồng bộ Python/Web/npm-lock/native/Cargo-lock và docs lên `0.7.13`.

### Modern Web Guidance
- Tra `forms`, `validate-input-after-interaction`, `accessibility`: nhãn rõ cho các ô giờ/mode/offset, dùng control gốc hoặc adapter hiện có; lỗi sau tương tác/lưu, không thêm dependency.

### Verification
- RED trước sửa: các surface lưu/CLI chưa nhận `time_lock`; HTTP allow/block **2 failed, 4 passed**, trả `Invalid hook_type: 'time_lock'`; hai regression executor chứng minh leg bị khóa vẫn bị gọi. Regression snapshot bất biến tái hiện `TypeError: cannot pickle 'mappingproxy' object` trước khi thay deepcopy bằng sao chép JSON đệ quy.
- GREEN cấu hình/CLI + design/version: `python.exe -m pytest -q tests/atoms/test_L0_time_lock_policy.py tests/atoms/test_L1_repo_template_chains.py tests/atoms/test_L2_draft_hook_config.py tests/atoms/test_L2_draft_ops_chains.py tests/atoms/test_L4a_cli_routing_draft_chains.py tests/test_design_spec.py` → **74 PASS, 16.16s** (59 cấu hình/CLI + 15 design/version).
- GREEN runtime/callers/HTTP: **130/130 PASS** gồm policy 4, expander 11, selector 53, picker 10, overlay 5, executor 28, MockTransport time-lock 2 và HTTP routing 17. Phủ allow/block, hai khoảng, biên giờ, qua đêm, UTC offset, requested-model, dây con, leg disabled, khóa AND, malformed fail-closed, draft → validate → simulate → commit → snapshot. Leg bị khóa có **0 HTTP calls**, fallback 200 hoặc all-blocked 503, payload và key/cooldown giữ nguyên.
- Lượt runtime + architecture `138 passed, 1 failed, 1 deselected` trong **93.97s** chỉ lỗi B9 đọc metadata `3/3` cũ khi test thứ tư vừa được thêm. Sau sửa metadata, `test_arch_guard.py -k test_b9_atom_md_approved_contract` → **1 PASS, 9 deselected, 6.88s**; tổng **9/9 guard B1–B9** đã PASS. B10 loại riêng vì phiên được yêu cầu sửa UI; không làm yếu guard. Tổng không trùng lặp của các tập cuối: **213 test backend/design/architecture PASS**; không phải full backend suite.
- UI RED → GREEN: ba regression mới ban đầu FAIL khi thiếu menu/form/scope, sau triển khai **3/3 PASS**. Lượt cuối `npx.cmd vitest run --testTimeout=20000`: **217/217 PASS, 46 files, 57.73s**, Node **24.13.1**, Vitest **5.1.1**. Fixture dùng cùng cách tìm `trigger-label` như test hiện hữu để tránh lỗi CSS attribute selector của jsdom; không đổi source sau build/Chromium.
- Production Web `npm run build`: **PASS**, typecheck + Vite **7.3.8**, **216 modules, 11.56s**, bundle version **0.7.13**. Native Windows `cargo build --release --locked --offline`: **PASS**, `nh-flying-logs v0.7.13`, **5m58s**, không mở native GUI.
- Chromium chạy production bundle với API giả lập, không dùng server/DB live: **PASS** title `NH Router v0.7.13`, hai khoảng mặc định, 09:30 lưu thành `9.5`, lưu Block, thêm/xóa khoảng, chặn lưu giờ bằng nhau kèm `aria-invalid`, viewport 390px không tràn ngang và không có page error.
- Chưa chạy lại full backend/E2E suite, bàn phím/thiết bị cảm ứng thật hoặc browser khác; không rollout/restart runtime, commit hay chạm catalog/DB live.

## [0.7.12] — 2026-12-07

### Fixed
- Audit P2: Inspector đổi cảnh báo cuối dây thành ghi chú thông tin "Hook ở cuối template này". Phân biệt chạy riêng template (không có leg phía sau) với dùng làm dây con (hook vẫn có thể tác động lên leg tiếp theo trong dây cha); chỉ gợi ý di chuyển sang trái khi muốn áp dụng cho leg trước đó. Không suy ra hook vô tác dụng từ vị trí cuối template.
- Regression UI kiểm nội dung/ngữ cảnh ghi chú và việc ẩn ghi chú khi hook được đưa trước leg. Regression backend khóa ví dụ `Con: Leg A → Hook X`, `Cha: [Con] → Leg B`: B nhận header của X, A không nhận. Không sửa logic backend/schema/API.

### Changed
- Đồng bộ Python/Web/npm-lock/native/Cargo-lock và docs hiện hành lên `0.7.12`; giữ nguyên dependency versions và lịch sử 0.7.11.

### Modern Web Guidance
- Dùng lại component note-box và biến thể info hiện có; hướng dẫn theo ngữ cảnh, không thêm tương tác, CSS, dependency hoặc thay đổi focus/keyboard.

### Verification
- RED trước sửa source: regression Inspector mới **1 failed, 16 deselected** vì chưa có ghi chú phân biệt cuối template; các test khác không được chọn trong lượt RED.
- GREEN sau sửa: `npm test -- --testTimeout=20000` **214/214 PASS, 45 files, 52.57s** (Node 24.13.1, Vitest 5.1.1); `npm run build` **PASS**, typecheck + **215 modules, 8.86s**, bundle `ui/dist/assets/main-17bjPWuP.js`.
- `python.exe -m pytest -q tests/test_design_spec.py tests/atoms/test_L2_chain_expander.py tests/atoms/test_L2_draft_ops_chains.py tests/atoms/test_L2_routing_candidate_picker.py`: **37 PASS, 6.17s**, gồm regression cuối dây con và guard đồng bộ version.
- Native Windows `cargo build --release --locked --offline`: **PASS, 2m57s**, `nh-flying-logs v0.7.12`; không mở GUI. Kiểm trực tiếp bundle Web có version **0.7.12**, heading và hướng dẫn dây cha mới; design/version kiểm lại sau chốt docs **15 PASS, 3.23s** (tập con, không cộng dồn). `git diff --check` sạch.
- Chưa kiểm browser/thiết bị thật cho bản vá 0.7.12 hoặc chạy lại toàn bộ backend suite. Không rollout/restart runtime, commit hoặc chạm catalog/DB live.

## [0.7.11] — 2026-12-07

> Agent: **ZCode (new-provider-4/default)** · Session Ref: `7fdbdabe-375c-4899-bb8d-7a43347bce65`

### Changed
- Studio: menu `+ Hook` chỉ có `override_ua` / `set_headers`; thêm vào **cuối dây như Leg** bất kể node đang chọn, chọn hook mới trong Inspector. Dùng kéo thả / nút trái-phải hiện có để di chuyển trong dây hỗn hợp Leg / Hook / Sub-chain.
- Inspector giải thích tác dụng cộng dồn xuống các leg phía sau: hook sau ghi đè UA/header trùng khóa, header khác khóa được giữ, không reset sau một leg. Ví dụ `Hook UA=A → Leg1 → Hook UA=B → Leg2`: Leg1 nhận A, Leg2 nhận B. Hook cuối dây chưa có leg phía sau hiện cảnh báo di chuyển trước leg đích hoặc thêm leg.
- Đồng bộ `app/__init__.py`, `pyproject.toml`, `ui/package.json`, hai version root của `ui/package-lock.json`, `desktop/flying-logs/Cargo.toml` và riêng package `nh-flying-logs` trong `Cargo.lock` lên `0.7.11`; giữ nguyên dependency versions. Không thêm scope backend hoặc thay schema/API.

### Fixed
- Thẻ Hook / Sub-chain: handler `keydown` của thẻ từng chặn Enter/Space từ nút con di chuyển/xóa, làm nút không kích hoạt bằng bàn phím. Cả hai renderer chỉ xử lý khi `event.target === event.currentTarget`; regression kiểm `defaultPrevented === false` trên nút con.

### Documentation
- Cập nhật header hiện hành README/SPEC/root/app/ui AGENTS, giữ lịch sử; bổ sung UI-SPEC §10 và USER-GUIDE §4/§5 về thêm, di chuyển, phạm vi cộng dồn và cảnh báo Hook.
- CLI-GUIDE/OPERATIONS, backend specs/ATOM docs, LOGGING-SPEC/TURN-LIMIT-SPEC, native README và đặc tả log nổi không đổi vì CLI/vận hành/backend/schema/API/telemetry/native UX giữ nguyên. UI library/component guides, rebuild plans, investigation records và audit/legacy giữ baseline vì không đổi thư viện/quy trình hoặc kết luận lịch sử. README dùng badge focused UI 42/42 và hooks/version 36/36 đo ở 0.7.11; số liệu 0.7.10 giữ nhãn baseline, không coi là full-suite hiện hành.

### Verification
- Đo ngày **2026-12-07**, Node **24.13.1**, Vitest **5.1.1**: lượt cuối sau sửa bàn phím **42/42 UI PASS, 4 files, 12.03s**; gồm thêm cả hai loại hook ở cuối dây, trái/phải qua Leg/Sub-chain, biên di chuyển, selection/error/discard/undo, mixed drag và Enter/Space không bị thẻ cha chặn. Lượt trước sửa bàn phím: **42/42 PASS, 17.03s**, chưa phủ lỗi phím vừa tìm ra; không dùng làm bằng chứng bàn phím.
- Design/version + chain expander/draft ops/picker: **36 PASS, 2.50s**; design/version kiểm lại sau chốt docs **15 PASS, 1.40s** (tập con, không cộng dồn). Bảy khai báo version và bundle được kiểm trực tiếp cùng **0.7.11**; `git diff --check` sạch. Web typecheck/build cuối: **215 modules, 2.29s**, bundle `ui/dist/assets/main-B93D__zh.js` nhúng **0.7.11**. Native Windows release build `--locked --offline`: **PASS, 1m27s**; chỉ đồng bộ version, không mở GUI.
- Browser với fixture bộ nhớ cô lập, không chạm routing/DB live: desktop **1280×720** xác nhận menu hai loại, thêm cuối dây, Inspector/cảnh báo, nút trái đưa hook giữa hai leg; kéo hook index **1 → 0** được xác nhận qua snapshot dù công cụ `cuaDrag` timeout **30s**. Mobile **390×844**: `innerWidth=390px`, `documentElement.scrollWidth=380px`, không tràn trang; DOM Enter giữ `defaultPrevented=false` và click native kế tiếp đổi hook bước **#1 → #2**. Bundle mới được xác nhận qua resource URL và badge **v0.7.11 · r1**.
- **Nhận định SAI → bằng chứng đúng:** thao tác `.press('Enter')`/CUA không đổi vị trí chưa chứng minh source vẫn lỗi: listener kiểm tra không nhận key event từ automation. Vì vậy bàn phím thật sau sửa vẫn **chưa verify live**; unit tests và DOM event chỉ chứng minh không còn cancel Enter/Space. Screenshot đầu timeout **30s**; ảnh crop desktop/mobile tối đã xem nhưng có các dải lặp compositor, giới hạn bằng chứng trực quan. Đối chiếu Modern Web Guidance: dùng lại drag/move chung, thứ tự mixed items và nút native; không dùng CSS order để giả đổi dây.
- Lệnh tái kiểm đúng phạm vi (PowerShell; dừng nếu test fail hoặc không có test):

```powershell
Set-Location ./ui
npm test -- src/__tests__/m5-features.test.ts src/__tests__/studio-selection.test.ts src/__tests__/ui-bugfixes.test.ts src/__tests__/ui-bugfixes-042.test.ts --testTimeout=20000
npm run build
Set-Location .
python.exe -m pytest -q tests/test_design_spec.py tests/atoms/test_L2_chain_expander.py tests/atoms/test_L2_draft_ops_chains.py tests/atoms/test_L2_routing_candidate_picker.py
cargo build --manifest-path ./desktop/flying-logs/Cargo.toml --release --locked --offline
```

- **Chưa làm / chưa verify:** bàn phím/cảm ứng và screen reader trên thiết bị thật, Firefox/Safari, Linux/macOS, native GUI và toàn bộ ma trận sáng/tối. Giữ nguyên các khác biệt drag/spec có trước phiên (Lit sở hữu DOM, chưa nâng cấp drop marker/autoscroll/cancel); không mở rộng lần sửa menu này thành viết lại drag engine. Không chạy full backend/UI suite trong phạm vi này; không rollout/restart/reload, commit hoặc thay catalog/DB live.

## [0.7.10] — 2026-12-07

> Agent: **ZCode (new-provider-4/default)** · Session Ref: `2d774fb6-6d23-43ea-b93c-159e105cea13`

### Changed
- Hợp nhất `fix/stream-recovery-0.7.9` và ba branch Dependabot `ui/multi-29fc28c206`, `ui/multi-5cd834bfe7`, `ui/vite-7.3.7` vào nhánh chính thực tế `main` (repo không có `master`); giữ ancestry của tất cả branch. Hai branch `feat/antigravity-byom` và `ngohuunam/aa` đã nằm trong lịch sử main.
- `ui/package.json` và `ui/package-lock.json`: kết hợp Vite `^7.3.7` (resolve `7.3.8`) với Vitest `^5.1.1` / `@vitest/mocker` `5.1.1`; Vitest mới không còn dùng tinypool nên lockfile bỏ dependency cũ thay vì ép giữ package không còn được dùng. Tái tạo lockfile để giải xung đột giữa ba nhánh dependency.
- `ui/vite.config.ts`: dùng `defineConfig` từ `vitest/config`, thay `poolOptions.threads.singleThread` đã bỏ bằng `maxWorkers: 1`; giữ shared jsdom (`isolate: false`, pool threads), không sửa test hoặc UI component.
- Toolchain build/test Web yêu cầu Node.js `^22.12.0 || ^24.0.0 || >=26.0.0` theo Vitest 5, khuyến nghị Node 24 LTS; Node 23/25 không thuộc range hỗ trợ. Đồng bộ version backend/Python/Web/npm-lock/native/Cargo-lock và docs hiện hành lên `0.7.10`.

### Documentation
- Khảo sát tài liệu tracked bằng hai lệnh `git ls-files` theo global rules; giữ toàn bộ hợp đồng recovery, atom docs và hồ sơ điều tra từ branch 0.7.9. Cập nhật README, SPEC, ba AGENTS, USER-GUIDE và hướng dẫn chuẩn bị release trong STREAM-RECOVERY theo phiên bản/toolchain mới.
- `docs/DESIGN.md`, `docs/backend/ATOM-DEV-GUIDE.md`, `docs/guides/OPERATIONS.md`, investigation guide/index/cases và repo skills nhận nguyên bản cập nhật recovery của branch 0.7.9; không cần thay hợp đồng thêm vì dependency build/test không đổi giao thức runtime. `CLI-GUIDE.md`, `LOGGING-SPEC.md`, `TURN-LIMIT-SPEC.md`, native README, UI component/spec docs, rebuild plans, audits và legacy giữ nguyên baseline vì lệnh CLI/API/schema/GUI/native build không đổi; các số đo/version lịch sử không được thay bằng kết quả tích hợp.

### Verification
- Đo ngày 2026-12-07, Node `24.13.1`, npm `11.21.0`: focused recovery/callers/integration + design/version **358 passed, 35.77s**; cùng lượt có **26 SDK setup errors** do thiếu `DSH_NODE_EXECUTABLE`. Chạy lại nguyên nhóm SDK với hai biến môi trường đã ghi tại STREAM-RECOVERY §7: **26 passed, 5.93s**, không sửa installed SDK hoặc assertion.
- Architecture đầy đủ trước commit: **9 passed, 1 failed, 25.42s**; B10 yêu cầu UI worktree sạch nên báo đúng các file package/docs/config đang merge. B10 chỉ khóa UI khi dev thuần backend; phiên này hợp nhất trực tiếp các branch UI theo yêu cầu người dùng. Giữ nguyên guard và kiểm tra lại sau commit khi worktree sạch, không thêm skip/xfail hoặc bỏ hook.
- Lượt UI đầu dừng ở npm JSON parse do thiếu dấu phẩy khi thêm engines; đã sửa manifest. Lượt cuối `npm --prefix ./ui test -- --testTimeout=20000`: **213/213 passed, 45 files, 28.97s**, Vitest `5.1.1`; có thông báo Lit dev mode. `npm --prefix ./ui run build`: **PASS, 215 modules, 3.38s**, Vite `7.3.8`; bundle `ui/dist/assets/main-CgcZcCLJ.js` nhúng `0.7.10`.
- Native Windows `0.7.10`: `cargo test --manifest-path ./desktop/flying-logs/Cargo.toml --offline` → **18 tests thật PASS** (5 geometry +9 contract +4 transport), test compile **1m02s**; library/doctest target 0 test không tính vào kết quả. `cargo build --manifest-path ./desktop/flying-logs/Cargo.toml --release --locked --offline` → **PASS, 2m22s**; không mở GUI. Kiểm trực tiếp bảy khai báo version backend/Python/Web/locks/native cùng `0.7.10`; npm engines khớp root lock.
- Chưa chạy full backend/E2E, chưa kiểm browser/desktop GUI hoặc Linux/macOS/thiết bị thật; không rollout/restart/reload router/Harness, không đổi runtime/catalog/DB hoặc gọi upstream trả phí.

## [0.7.9] — 2026-12-07

> Agent: **ZCode (new-provider-4/default)** · Session Ref: `8ad81c2e-88e3-4150-8702-717d9b59038e` (chốt commit/push); triển khai và kiểm chứng trước: `dd489d02-6797-44c5-aa25-c935b0d6e131`

### Fixed
- `app/atoms/L3_protocol_bridge/stream_live_sse/atom.py`: pre-byte status chỉ phân loại field có cấu trúc `code/type/status_code/status/http_status`, giữ extractor fallback. Sửa regression pending 0.7.7: outer `upstream_error` có JSON `invalid_request_error` trong message phải giữ 502; explicit auth/quota/policy/invalid vẫn giữ status tương ứng. Shared post-commit classifier và denial precedence không đổi; giữ nguyên assertion regression.
- `error_script_classifier/atom.py`, `stream_buffered_recovery/atom.py`, `upstream_stream_outcome/atom.py`: status HTTP 4xx không bị timeout đọc body đến sau che mất; buffered terminal được phân loại trước numeric fallback, giữ error code/terminal evidence thay vì chuyển sớm thành TimeoutError và giữ 4xx downstream. 10 integration regression RED trước vá (13.73s) rồi PASS trong cụm 375 tests; denial auth/quota/invalid với numeric 504 chỉ một dispatch, không content/sidecar/turn success. Giữ timeout contract cũ cho non-recovery callers. `_SseTerminalError.terminal_error` giữ structured status cho budget, phân biệt explicit numeric 504 (transient) với extractor-defaulted 502 của unknown (stop); 4 integration controls hai mode, RED 2 failed/2 passed trước sửa evidence.

### Changed
- Đồng bộ backend/Python/Web/npm-lock/native/Cargo-lock và docs hiện hành lên `0.7.9`, rebuild Web/native; giữ lịch sử 0.7.7/0.7.8.

### Documentation
- Khảo sát toàn bộ tài liệu tracked bằng hai lệnh `git ls-files` theo global rules. Bổ sung cấu hình recovery ở Operations; cập nhật ngoại lệ error-script/RC11, atom contracts, typed I/O, lệnh kiểm chứng và giới hạn chưa verify; cross-reference ranh giới translator/router trong investigation guide/skills và thiết kế.
- `CLI-GUIDE.md` không đổi vì lệnh/tham số/exit code giữ nguyên; `LOGGING-SPEC.md` và `TURN-LIMIT-SPEC.md` không đổi vì taxonomy/schema và success/turn accounting không đổi. README native, design/UI component docs, rebuild plans, audit và legacy giữ baseline vì không thay GUI/CLI/build command/dependency/schema hoặc các thiết kế lịch sử; docs hiện hành trỏ hợp đồng recovery mới.

### Verification
- Chạy lại trước commit ngày 2026-12-07, Session Ref `8ad81c2e-88e3-4150-8702-717d9b59038e`: focused recovery/callers/SDK/integration + design/version **394 passed, 31.94s**; UI **213/213 passed, 45 files, 36.36s**; Web build **215 modules, 3.24s**, bundle `main-mZB4V8Qs.js` nhúng `0.7.9`; native Windows **18 tests PASS**, test profile **33.33s**, release build **13.07s**. Architecture nguyên trạng **9 passed, 1 failed (B10), 66.49s**; B10 chỉ báo ba file UI package/lock/docs đã stage, không phải functional regression. Không sửa guard/test hoặc bỏ hook. Người dùng đã cho phép ngoại lệ riêng B10 để commit/push bộ thay đổi này ngày 2026-12-07.
- Sửa hướng dẫn chuẩn bị release tại `docs/backend/STREAM-RECOVERY.md` từ 0.7.8 thành 0.7.9; badge Micro-Atoms trong README khớp registry **158/158 APPROVED**. Không thay các version lịch sử.
- Chi tiết lệnh, kết quả và lỗi ban đầu tại [STREAM-RECOVERY §7](docs/backend/STREAM-RECOVERY.md#7-chốt-commit-079-2026-12-07). Lượt chốt **394 passed, 39.15s** gồm 379 recovery/callers/classifier/routing/integration/SDK +15 design/version; source architecture riêng **9 passed, 1 deselected (B10), 23.93s**. Lượt trước khi thêm numeric controls: **375 passed, 39.52s**. Shield/live/terminal/budget riêng sau sửa: **128 passed, 5.84s**; SDK với môi trường cài đặt đúng + executor: **54 passed, 18.23s**; các tập chồng lấn không cộng dồn.
- UI: **213/213 tests, 45 files PASS, 79.07s** với CLI `--testTimeout=20000` như baseline 0.7.7, không sửa config/test; có thông báo Lit dev-mode. Web build **215 modules, 9.41s**, bundle `main-mZB4V8Qs.js` nhúng 0.7.9. Native 0.7.9: **18 tests thật PASS**, test compile 1m16s, release build **3m58s**.
- Design/version **15 passed, 1.80s**; outcome +source architecture **12 passed, 1 deselected (B10), 14.62s** sau khi đưa outcome từ 251L về trần 250L. B10 đầy đủ vẫn FAIL do đúng ba file version/docs UI; giữ guard, chưa coi toàn bộ architecture GREEN. `git diff --check` sạch.
- Chưa rollout/restart/reload router/Harness, chưa gọi upstream trả phí hoặc kiểm browser/thiết bị live; không thay runtime/catalog/DB.

## [0.7.8] — 2026-12-07

> Agent: **ZCode (new-provider-4/default)** · Session Ref: `9da52091-dc2e-4f10-a351-7346c89801ba`

### Fixed
- `app/atoms/L3_protocol_bridge/stream_terminal_error/atom.py`: thêm điều kiện exact `error.code == upstream_stream_read_error` vào shared classifier sau guard auth/quota/policy/invalid để không gộp lỗi đọc upstream thành `force_stop` (`INV-20261207-001`). Live tap/replay đã commit phát một terminal `server_error`/502 giữ redacted cause/upstream_code, không retry/nối stream. Buffered opt-in đủ điều kiện retry cùng key/leg trong budget hiện có; không đổi mặc định live, request/history/tools/cache identity hoặc warning upstream/sequence.

### Changed
- Đồng bộ `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `ui/package-lock.json`, `desktop/flying-logs/Cargo.toml` và `Cargo.lock` lên `0.7.8`; Web artifact đã rebuild để hiển thị version mới, native title/footer tiếp tục lấy Cargo version. Không sửa `ui/src/`.

### Verification
- RED do agent chính chạy: `python.exe -m pytest -q tests/atoms/test_L3_stream_terminal_error.py tests/atoms/test_L3_stream_recovery_budget.py tests/atoms/test_L3_stream_live_sse.py` → `13 failed, 96 passed` (`10.81s`); GREEN cùng lệnh → `109 passed` (`6.57s`). Các cụm bổ sung dưới đây được ghi riêng, không cộng dồn badge từ các tập test chồng lấn.
- Integration được sửa để dùng reserved tool `web_search` và ghi actual tap/replay mode: GREEN nguyên file `38 passed` (`39.80s`), review độc lập `18 passed, 20 deselected` (`30.74s`); lệnh/tập test tại STREAM-RECOVERY. Kết quả GREEN ban đầu `38 passed` (`12.28s`) đã rút khỏi bằng chứng replay đầy đủ vì alias của ordinary tool rỗng nên chưa thực sự ép replay; RED ban đầu `13 failed, 25 deselected` (`11.03s`) chỉ là lịch sử fixture cũ. Corrected prepatch emulation RED `13 failed, 25 deselected` (`7.98s`): process riêng chỉ thay exact-code condition bằng inspect/source trong RAM, rebind export trước `pytest.main`, không sửa production file. Caller suite do agent chính chạy: `116 passed, 1 failed` (`31.02s`). Failure kế thừa `test_L3_stream_precommit_shield.py::test_id479_xingchi_prelude_json_error_delta_held_prebyte_no_leak` đòi 502 cho embedded `invalid_request_error`, classifier 0.7.7 trả 400; agent chính đã gỡ riêng điều kiện exact-code trong RAM và vẫn nhận `1 failed` (`2.28s`). Giữ nguyên assertion, không coi caller suite toàn GREEN và không sửa code ngoài phạm vi để đổi 400 thành 502.
- `npm --prefix ./ui run build` → PASS (`tsc`, Vite `215` modules, `5.01s`, không warning); bundle `ui/dist/assets/main-B-K2eoBy.js` chứa `0.7.8`. `python.exe -m pytest -q ./tests/test_design_spec.py` → `15 passed` (`3.37s`). Kiểm trực tiếp backend/Python/Web/npm-lock/native/Cargo-lock cùng `0.7.8`; `git diff --check` phạm vi sở hữu sạch (Git chỉ cảnh báo Cargo.lock sẽ chuyển LF→CRLF).
- Bằng chứng agent chính tại STREAM-RECOVERY §6: routing policy/error script/health guard `38 passed` (`3.08s`); architecture nguyên trạng `9 passed, 1 failed` (`30.41s`), B10 chỉ báo ba file UI version/docs được phép sửa, giữ guard. SDK installed pi-ai1.3.0/Harness mapper0.2.2-rc.5: RED `-k read_error` `4 failed, 10 passed, 12 deselected` (`9.39s`) → GREEN nguyên file `26 passed` (`19.32s`); receipt riêng `tests/fixtures/stream-recovery/INV-20261207-001-installed-sdk-receipt.json`, hash installed files trước=sau. Đây chưa phải receipt ZCode SDK/session thật.
- Native: `cargo test --manifest-path ./desktop/flying-logs/Cargo.toml --locked --offline` → `18` test thực PASS (`5` geometry + `9` contract + `4` transport; library/doctest target không có test), test profile compile `2m06s`. `cargo build --manifest-path ./desktop/flying-logs/Cargo.toml --release --locked --offline` → PASS `0.7.8` (`5m01s`), artifact `desktop/flying-logs/target/release/nh-flying-logs.exe`; không warning compiler/build, không gặp executable lock. Không thấy native process đang chạy trước build; không khởi động executable. Không chạy lại Vitest vì không đổi UI source; badge UI được gắn baseline 0.7.7, số liệu cũ không dùng làm nghiệm thu 0.7.8.
- Chưa rollout/restart/reload router hoặc Harness, chưa gọi upstream trả phí hoặc kiểm chứng live/browser/thiết bị. Không đổi catalog/DB/runtime policy.

### Documentation
- Cập nhật `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, `README.md`, `SPEC.md` và Bug Fix Matrix; giữ lịch sử 0.7.7. Hợp đồng recovery, hồ sơ INV/INDEX và ATOM docs được cập nhật tại phạm vi agent chính.
- Rà tài liệu tracked bằng `git ls-files` trong phạm vi riêng 0.7.8 so với 0.7.7 (các hợp đồng mới của diff gộp được đồng bộ tại 0.7.9): `docs/guides/USER-GUIDE.md`, `CLI-GUIDE.md`, `OPERATIONS.md` không đổi vì CLI/route/schema API/cài đặt/biến môi trường/policy không thay; `LOGGING-SPEC.md`/`TURN-LIMIT-SPEC.md` không đổi vì taxonomy/usage/cooldown giữ nguyên. `BACKEND-REBUILD-PLAN.md`, `ATOM-DEV-GUIDE.md`, tài liệu design/UI/native, README native và audit/legacy giữ baseline vì DAG/schema/UI/protocol/dependency/build command không đổi; native build instructions đã đọc. Hành vi lỗi terminal được đặc tả tại `STREAM-RECOVERY.md`, không thêm tài liệu trùng lặp.

## [0.7.7] — 2026-12-06

### Fixed
- Terminal lỗi SSE live được chuẩn hóa tại router cho cả tap/replay, một error duy nhất, giữ redacted cause và warning upstream/sequence; tap chỉ rewrite terminal lỗi, giữ bytes thành công. Không fake completion, không retry nối stream đã phát nội dung. SDK/mapper Harness cài đặt được nghiệm thu offline, không chỉnh code/config/binary Harness.

### Added
- Policy `NH_STREAM_RECOVERY_POLICIES` opt-in, mặc định `[]` (live). Scope exact client/leg, buffer RAM tới completion hợp lệ, bỏ nội dung/tool/sidecar của attempt lỗi; retry cùng key/leg một lần trước fallback qua gate bình thường khi còn budget. Giới hạn chung bytes/time/dispatch, cancellation và cleanup trước headers. Không sửa request/history/tools/prompt_cache_key/encrypted_content.
- [STREAM-RECOVERY](docs/backend/STREAM-RECOVERY.md) ghi cấu hình, latency/chi phí, budget, tap rewrite exception, các giới hạn và quy trình rollout sau drain. Giữ nguyên cooldown >=3 lỗi/900s và backoff 45→90→180s; không thay catalog/DB live hoặc provider/output cap.

### Verification
- Web build PASS (215 modules), native release offline PASS (11m37s), version backend/Web/native 0.7.7. UI default 5s: 212 PASS/1 Studio timeout; rerun nguyên suite `--testTimeout=20000`: 213/213 PASS, 45 files, không sửa UI source/test/config.
- Cụm buffer/executor/consumer/probe/bridge 106/106 PASS; terminal/live 62/62 PASS, cùng architecture 71 passed/1 deselected (36.29s). Installed SDK + integration 35/35 PASS (lần cuối 34.58s), nguyên trạng parser/mapper và hash file cài đặt không đổi. Design/version cuối 15/15 PASS (5.24s).
- Architecture cuối 9 PASS/1 deselected B10; B9 sau APPROVED PASS. B10 riêng FAIL đúng ba file đồng bộ version/tài liệu UI, không sửa guard hoặc UI sản phẩm. [Bằng chứng và kết quả regression rộng](docs/backend/STREAM-RECOVERY.md#5-bằng-chứng-kiểm-chứng); baseline điều tra 52 PASS vẫn là lịch sử.
- Review đã sửa cả trường hợp denial SSE/HTTP bị lỗi đọc/close socket đến sau che mất, giữ phân loại auth/quota/policy/invalid và không retry sai. Buffered Codex OAuth đồng bộ và leg ép upstream JSON bị từ chối 400 trước HTTP, có test; giới hạn được ghi rõ trong hợp đồng.
- Chưa deploy/restart/reload router/Harness, chưa gọi upstream trả phí hoặc verify live traffic/browser/drain.

## [0.7.6] — 2026-12-03

### Fixed
- JSON Chat chuẩn đọc capability `chat_response_envelope` với mặc định `none` khi SDK cũ chưa có field; bật envelope vẫn cần SDK hỗ trợ và được kiểm tra qua capability validation.
- `NH_STREAM_PRECOMMIT_COMMITTED` chỉ lưu tên event trong tập hữu hạn; object/list/number/chuỗi lạ được thay bằng `unknown`, không ghi nội dung upstream.
- Telemetry của shield luôn về context/collector đã capture, kể cả EOF flush dưới request khác; byte SSE giữ nguyên.

### Verification
- Sáu regression mới đã RED trên implementation trước sửa (SDK legacy, foreign-context EOF, bốn dạng `type` bất thường qua live tap), sau sửa đều GREEN.
- Cụm stream/envelope + architecture + design/version: `81 passed, 1 deselected` trong `33.02s`; loại riêng `test_b10_ui_untouched` vì bump package/build UI bắt buộc. Shield `19/19`; consumer + envelope `20/20`.
- UI: `45` files / `213` tests PASS; `npm run build` PASS (`215` modules), bundle xác nhận nhúng `0.7.6`.
- Native: `cargo build --release` PASS (`nh-flying-logs v0.7.6`, `4m12s`); lockfile đồng bộ. Design spec cuối `15/15` PASS; `git diff --check` sạch.
- Chưa chạy lại full-suite backend hoặc kiểm browser/live traffic; chưa restart daemon hoặc thay catalog live.

## [0.7.5] — 2026-12-03

### Added
- Telemetry zero-content `NH_STREAM_PRECOMMIT_COMMITTED` (`INFO`, `category=stream_lifecycle`, `source=stream_precommit_shield`): mỗi request phát tối đa 1 sự kiện khi `PreCommitSseShield` xả bộ đệm trước byte đầu, gồm `commit_reason` (`non_holdable` / `frame_limit` / `byte_limit` / `frame_and_byte_limit` / `eof_flush`), `tap_mode`, `buffered_frames`/`buffered_bytes`, `released_frames`/`released_bytes` và danh sách **loại** event (`held_event_types`, `trigger_event_types`). Không có prompt/delta/token/id/header.
- Atom `L3_protocol_bridge/stream_post_byte_outcome` (`91` dòng) tách `finalize_post_byte_stream_outcome` khỏi lá chắn để giữ trần `B1` `250` dòng; hai sự kiện hậu-byte (`NH_ES_CUSTOM_RULE_MATCHED`, `NH_STREAM_BURST_COOLDOWN`) nay ghi `source="stream_post_byte_outcome"`.

### Changed
- `PreCommitSseShield(*, max_frames, max_bytes, tap_mode=None)` theo dõi thêm `buffered_bytes`, tự capture `(log_context, collector)` lúc khởi tạo để event `eof_flush` phát muộn ngoài context gốc vẫn gắn đúng `request_id`/`trace_id`; `stream_live_sse` truyền cờ tap suy ra từ `rb.up_proto == inbound.src_proto and not tx.tool_alias_map`.
- `tests/atoms/test_L3_stream_live_sse.py::test_live_sse_aclose_under_foreign_contextvars_does_not_hijack_or_steal_collector` cập nhật kỳ vọng: bundle của request A nay gồm telemetry commit (`commit_reason=non_holdable`) trước `NH_WIRE_TRACE`, vẫn đúng `request_id`/`trace_id` của A và collector nước ngoài không bị đánh cắp.

### Verification
- Router: `tests/atoms/test_L3_stream_post_byte_outcome.py` + `test_L3_stream_precommit_shield.py` → `20 passed` (`2.64s`); cụm stream `live_sse` + `sse_consumer` + `shield` + `post_byte` → `40 passed`; `tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` → `9 passed, 1 deselected` (B10 chỉ đỏ vì `ui/` dirty do chính bản bump version).
- UI: `npm run build` PASS (`215` modules) và `npm test -- --run` → `45` files / `213` tests PASS. Native: `cargo build --release` PASS (`nh-flying-logs v0.7.5`, `2m23s`).
- Full regression Backend: `tests/atoms/` + `tests/integration/` + `tests/test_design_spec.py` → `1178 passed, 1 deselected` (`test_b10_ui_untouched`, chỉ đỏ vì `ui/` dirty do chính bản bump version) trong `167.74s`.
- Chưa kiểm chứng trên lưu lượng live: chưa restart daemon, chưa quan sát sự kiện commit thật trong DB.

### Documentation
- `docs/backend/LOGGING-SPEC.md` §3.3: thêm dòng taxonomy `NH_STREAM_PRECOMMIT_COMMITTED` kèm hợp đồng zero-content bắt buộc; `docs/investigations/INVESTIGATION-GUIDE.md` §P4 trỏ atom mới.

## [0.7.4] — 2026-12-03

### Fixed
- Nhánh tương thích JSON gateway `success/data` bật riêng bằng `chat_response_envelope=data`; giữ mặc định và parser chuẩn, không đổi SSE.
- Router lấy usage từ `data` sau SDK xác thực, tránh ghi sai token/cache bằng 0.
- Hợp đồng, kiểm chứng và trạng thái triển khai tại [ghi chú bản vá](docs/backend/CHAT-RESPONSE-ENVELOPE-COMPAT.md).

### Verification
- Router targeted + architecture/design: `101 passed, 1 deselected` (B10 do version/UI artifact); bridge full `204 passed`, Mock Lab `46/46`, Client Simulator `23/23`. UI `213/213`, Web/native build `0.7.4` thành công. Chưa bật capability live hoặc restart daemon.

### Documentation
- Điều tra `req-fae9f505023b4a06a28a9c9796839aee`: CLI-1 lỗi JSON envelope hai attempt, FAN-3 recovered với cache `96.18%`; cùng session có 12 request SSE CLI-1 thành công và 4 request JSON lỗi wrapper. Lưu [INV-20261203-002](docs/investigations/cases/INV-20261203-002-cli1-json-envelope-missing-choices.md); chưa thay runtime/provider config.
- Điều tra `req-04b0b509e5c644a68fc6f73c1302dc66` (`RL 9374`): upstream `XING-2` phát lỗi giữa luồng, sequence lùi, chuỗi 5 lỗi dài `189.5–199.5s`; xác nhận cooldown sau lỗi thứ ba và cache thấp từ trước. Lưu bằng chứng, probe tap/replay, giới hạn kiểm chứng và đề xuất tại [INV-20261203-001](docs/investigations/cases/INV-20261203-001-xing2-midstream-failed-sequence-regression.md); cập nhật chỉ mục/SPEC. Không thay runtime, routing hoặc version.

## [0.7.3] — 2026-12-03

### Fixed
- Native Flying Logs title/footer lấy `CARGO_PKG_VERSION` thay literal `0.7.1`; guard version kiểm thêm manifest và binding native.
- Giữ nguyên bản vá FL-AUD-01..05 của 0.7.2 và các hợp đồng routing/cache, CSV, SSE v1, after-commit, metadata redaction.

### Verification
- Regression version RED/GREEN, full suite trên source cuối, build và GUI smoke: [audit §10](docs/BUG-AUDIT-0.7.1.md).

## [0.7.2] — 2026-12-03

### Fixed
- FL-AUD-01: Giữ nguyên các ID liên kết request/session/turn khi redaction metadata, tránh gộp session và mất hydration usage.
- FL-AUD-02: Xác nhận persistence ngay sau SQL commit; publication FIFO có giới hạn, dựng snapshot theo batch và drain khi đóng writer.
- FL-AUD-03: Lookup nội bộ session/turn theo ID chính xác, kể cả dấu phẩy; giữ nguyên hợp đồng CSV public API.
- FL-AUD-04: Launcher log nổi theo dõi endpoint của child, dừng child cũ và mở lại khi endpoint tray thay đổi.
- FL-AUD-05: Tính kích thước và inset theo logical pixels rồi chuyển sang physical pixels, giữ neo taskbar khi DPI thay đổi.

### Verification
- Bằng chứng RED/GREEN từng mục, benchmark publication và giới hạn kiểm chứng: [BUG-AUDIT-0.7.1](docs/BUG-AUDIT-0.7.1.md).
- Đồng bộ version backend/native/UI `0.7.2`; rebuild UI artifact theo AGENTS.md.

## [0.7.1] - 2026-12-03

### Added
- Contract `request_logged` schema v1: giữ metadata legacy, bổ sung snapshot Request / Prompt / Session, revision, token/cache/chi phí và toàn bộ `limit_usage`; chỉ dựng và phát sau commit thành công.
- Cửa sổ Rust + Slint, renderer software, ba tab Req / Prompt / Session, RAM tối đa 15 dòng mỗi tab, chế độ 4 / 15 dòng, mỗi record đúng một dòng 22px, bề ngang mặc định bằng 1/3 workarea, Always on top và singleton theo endpoint.
- Schema/fixture cố định cho kiểm thử liên ngôn ngữ và công cụ đo cùng máy với cửa sổ Tk 0.7.0 trên dữ liệu tạm.

### Changed
- CLI/tray chuyển đường chạy chính sang executable native; URL được xác định tại lúc mở, cấu hình quản trị truyền qua stdin riêng tư. `--db` được từ chối tường minh vì subscriber live không đọc SQLite.
- Đồng bộ version và Web UI artifact `0.7.1`. Không thay đổi `ui/src/`; Web UI consumer vẫn dùng luồng refresh hiện có, chưa chuyển sang upsert bundle live trong milestone này.
- Giữ lại các atoms Tk/adapter 0.7.0 để đối chiếu benchmark và giữ nguyên hồ sơ kiểm chứng baseline bên dưới.

### Verification
- Kết quả kiểm chứng của phiên Rust được ghi trong [báo cáo triển khai](docs/design/FLYING-LOGS-LIVE-RUST-VERIFICATION.md), tách khỏi baseline 0.7.0.

## [0.7.0] - 2026-12-03

> Agent: Codex · Session Ref: flying-logs-20261203

### Added
- Cửa sổ desktop native Windows neo trên workarea ngay trên taskbar; toggle Always on top, thu gọn 5 / mở rộng 15 dòng và tabs Req / Prompt / Session.
- Adapter metadata SQLite chỉ đọc, tải nền một worker, coalesce chuyển tab, chống kết quả cũ, trạng thái loading/empty/lỗi và cleanup khi đóng.
- `nhctl flying-logs [--db PATH]`, GUI entrypoint `nh-router-flying-logs`, `pythonw -m app.cli.flying_logs`, launcher `.pyw`, và menu **Mở cửa sổ Log nổi** trên Tray; singleton theo DB và dọn tiến trình con khi thoát tray.
- Đặc tả [FLYING-LOGS-SPEC](docs/design/FLYING-LOGS-SPEC.md); bốn Micro-Atoms L4a_cli.

### Changed
- Đồng bộ backend/package/docs/UI artifact `0.7.0`; không đổi Web UI source hoặc logic routing/cache.

### Verification
- Final targeted integration: `89 passed, 1 deselected` (`B10` vì đồng bộ version/UI artifact), exit `0`; gồm bốn atoms mới, Tray/CLI runtime, kiến trúc và design spec.
- Web UI: `213/213` Vitest PASS (`45` files), `npm run build` PASS; artifact đã kiểm marker `0.7.0`.
- Cửa sổ Windows thật: đủ `5/15` dòng, giữ cạnh dưới cách taskbar `12px`; đo native topmost `on/off/on`. Test DB tạm kiểm thứ tự mới nhất, read-only, redaction, deadline và cancellation/mixed-error.
- Native test dùng một session Tcl/Tk interpreter + withdrawn Toplevels; loại bỏ lỗi tái khởi tạo Tcl trong lượt targeted cuối. Không skip hoặc cài cơ chế retry tự động để che lỗi.
- Full regression khởi chạy khi implementation còn đang hoàn thiện: `1347 passed, 3 failed, 1 deselected` (1190.25s). Ba lỗi là test deadline đang RED, khởi tạo lại Tcl và CLI help subprocess timeout 20s. Sau khi chốt source/fixture, chạy lại đúng ba test trên mã cuối đạt `3 passed` (5.39s), gồm smoke CLI với nguyên timeout 20s; không nới assertion hoặc timeout. Không tuyên bố full suite lần hai trên mã cuối.
- Chưa nghiệm thu phần cứng nhiều màn hình/DPI hỗn hợp và tương tác menu pystray thật; không tự khởi động lại tray/server, không sửa DB live.


## [0.6.2] - 2026-12-02

### Fixed
- **CloudCode:** Giữ header/body compression tương thích khi môi trường HTTPX thiếu decoder tùy chọn.
- **Windows Desktop launcher:** Giữ argument chứa khoảng trắng qua cmd/PowerShell và tiến trình ứng dụng.
- **Codex OAuth:** Khôi phục refresh token hết hạn cho snapshot-only caller không truyền DB; giữ nhánh refresh/persist/publish khi có DB.

### Verification
- Kết quả regression, kiểm tra tích hợp và build hiện hành được ghi tại [audit §10](docs/BUG-AUDIT-0.6.0.md#10-kết-quả-vá-bổ-sung-062).

## [0.6.1] - 2026-12-02

### Fixed
- **Codex OAuth (AGY-AUD-01/02/06/07/08/14/15):** Sửa metadata snapshot, refresh authoritative DB dưới per-credential lock, lưu token rotation và publish snapshot; giữ credential/cache identity. Initial/recovery dùng đúng `/backend-api/codex/responses`; access expiry độc lập ID token; CLI chờ callback mặc định và cleanup timeout/bind failure.
- **CloudCode (AGY-AUD-03/04):** Dùng decoded body HTTPX nhất quán, bỏ giải nén gzip lần hai và content-encoding cũ; kiểm metadata, errors, passthrough và cleanup.
- **Antigravity sync (AGY-AUD-05/09/12):** Chỉ sửa model thuộc đúng endpoint, auto-create reserved client trước validation; Desktop env chỉ bật trong resolver context có health 200, scrub inherited overrides, giữ nguyên nội dung rc của user.
- **Local LLM (AGY-AUD-10/13):** Simulation dùng synthetic no-auth credential nhất quán; provisioning phân biệt model có slug/prefix trùng bằng stable hash và giữ ID đã tồn tại.
- **UI (AGY-AUD-11):** Clone mặc định tắt BYOM/xóa alias nguồn; giữ edit và lựa chọn copy keys.

### Verification
- Backend + integration + E2E + design spec: `1,299 passed`, `1 deselected` (B10, `ui/` được phép sửa), exit `0`.
- UI: `213/213` Vitest PASS (`45` files); `npm run build` PASS, artifact `0.6.1`.
- Test hồi quy dùng temporary DB/home, token giả, MockTransport và shell cô lập; xem [hồ sơ audit](docs/BUG-AUDIT-0.6.0.md) cho lệnh, kết quả và giới hạn kiểm chứng.

## [0.6.0] - 2026-12-02

> Agent: **Antigravity** · Session Ref: `1a86d628-0219-460a-8b47-735869a3c2e9`

### Added
- **L1 Persistence (`schema_chain_ddl`, `schema_statements`, `schema_ddl`, `repo_antigravity_settings`, `snapshot_records`, `snapshot_ram_cache`, `repo_catalog_legs`, `repo_catalog_creds`):** Bổ sung bảng `antigravity_settings`, cột `legs.antigravity_config_json` và `leg_credentials.oauth_meta_json`, seed mặc định, và `RoutingSnapshot.resolve_antigravity_legs()`.
- **CloudCode & Gemini BYOM Proxy (`L3/gemini_replay_cache`, `L3/cloudcode_catalog_injector`, `L3/cloudcode_proxy_upstream`, `L4b_http/http_cloudcode_proxy`, `app/main.py`):** Hỗ trợ `/v1internal:*`, `/v1alpha:*`, `/v1main:*`, `/v1beta/models`, `:countTokens`, tiêm model BYOM và `gemini-pro-orchestrator` (`--unlock-orchestrator`), tách `@<effort>` reasoning suffix (`inbound_adapter`, `outbound_translator`, `upstream_attempt_io`, `routing_candidate_picker`).
- **Surface Sync & JSONC Merge (`L2/antigravity_jsonc_merge`, `L2/antigravity_surface_sync`, `L4a/cli_antigravity`, `L4b_http/http_antigravity`):** Đồng bộ an toàn không ghi đè khóa thật cho Antigravity IDE (`settings.json`), CLI (`customModelsConfig`), Desktop (`env.sh`, `launch-antigravity.cmd`, shell RC), và flag `nhctl leg add|update --antigravity-json`.
- **ChatGPT Codex OAuth (`L3/codex_oauth_flow`, `L3/codex_token_refresh`, `L3/codex_quota_client`, `L4a/cli_oauth_chatgpt`, `L4b_http/http_oauth_chatgpt`):** PKCE S256 (`127.0.0.1:1455/auth/callback`), nhập `~/.codex/auth.json` (chặn symlink & `>1 MiB`), singleflight refresh, adapt wire `/backend-api/codex`, và `/backend-api/wham/usage` + `/models`.
- **Local LLM Auto-Detect (`L3/local_llm_detector`, `L4b_http/http_local_llm`, `L4a/cli_catalog`, `L4a/cli_catalog_providers`):** Dò song song Ollama (`:11434`), LM Studio (`:1234`), vLLM (`:8000`, bỏ qua `nh-router`), llama.cpp (`:8080`) và hỗ trợ runtime không cần API key (`auth_optional: true`) qua `capability_and_gate`, `routing_overlay_view`, `outbound_translator` (tuân thủ SSRF guard `NH_ALLOW_LOOPBACK_UPSTREAM=1`).
- **Web UI (`ui/` `0.6.0`):** Thêm Light DOM component `<nh-antigravity-sync-card>` trong `screen-clients.ts`, nút `Quét Local LLM`, section `Google Antigravity (BYOM)` trong form Leg, và nút kết nối/nhập/xem quota ChatGPT Codex trong `screen-providers.ts`; rebuild `ui/dist/`.

### Changed
- Đồng bộ phiên bản `0.6.0` trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`.
- `L4b_http/http_proxy_path_adapter`: Giữ nguyên `/v1beta/models` và chuẩn hóa `:countTokens`.

### Tests & Docs
- Thêm đặc tả `docs/backend/ANTIGRAVITY-BYOM-SPEC.md` và kế hoạch `docs/backend/ANTIGRAVITY-BYOM-IMPLEMENTATION-PLAN.md`.
- Viết mới unit tests cho toàn bộ 16 Micro-Atoms `P0–P4` và `<nh-antigravity-sync-card>`; Vitest `208/208` PASS (`44` files).

## [0.5.22] - 2026-12-02

> Agent: **Antigravity** · Session Ref: `inv-20261202-001-fixes`

### Added
- **Web UI (`ui/src/screens/screen-providers-dialogs.ts`, `ui/src/screens/screen-providers.ts`):** Bổ sung select cấu hình `Reasoning kèm Tools (Chat API)` (`protocol_capabilities.supports_chat_tools_with_reasoning`: Mặc định / `true` / `false`) cho cả form Provider lẫn Leg, giữ nguyên các key `protocol_capabilities` khác khi lưu.
- **OpenAI Chat Spoke (`<protocol-bridge>\src\protocol_bridge\openai_chat.py`, `stream_openai.py`):** Hỗ trợ `reasoning_details` (trích `thinking_delta` dự phòng khi vắng `reasoning`/`reasoning_content`, không nhân đôi) và `provider_metadata` trong `_KNOWN_CHAT_MSG_KEYS`, loại bỏ nhiễu `sse_unknown_delta_keys` trên gateway Cline/OpenRouter (`INV-20261202-001`).

### Fixed
- **Live SSE Attempt Latency (`app/atoms/L3_protocol_bridge/stream_live_sse/atom.py`):** Đo mốc `stream_t0` riêng cho stream live để tách `attempt.latency_ms` (`base_ms + stream_elapsed_ms`) và `duration_s` của attempt cuối khỏi tổng `request_logs.latency_ms` qua các attempt failover trước đó (`INV-20261202-001`).

### Docs & Investigations
- Lưu hồ sơ [`INV-20261202-001`](docs/investigations/cases/INV-20261202-001-cli1-unknown-delta-keys-and-xing5-cyber-policy-failover.md) & cập nhật [`INDEX.md`](docs/investigations/INDEX.md); nâng cấp [`INVESTIGATION-GUIDE.md`](docs/investigations/INVESTIGATION-GUIDE.md) và [`skills/request-investigation/SKILL.md`](skills/request-investigation/SKILL.md) bắt buộc đề xuất hướng xử lý sau phân tích.
- Đồng bộ phiên bản `0.5.22` (`app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`) và rebuild `ui/dist/`.

### Docs — Kế hoạch tách thư viện UI (`2026-12-01`)

> Agent: **DeepSeek Harness** · Session Ref: `ui-library-plan-20261201`

- Thêm [kế hoạch tách UI](docs/design/UI-LIBRARY-EXTRACTION-PLAN.md): kiểm kê đủ 31 component, phân lớp 21 core / 10 Router trong một repo mới, xử lý phụ thuộc CSS/theme/storage/API, hợp đồng package, catalog, migration từng atom, rollback và gate consumer thứ hai.
- Đồng bộ mục lục tại [README.md](README.md) và [SPEC.md](SPEC.md). Chỉ sửa Markdown, giữ nguyên version `0.5.20`; chưa tạo repo/package, chưa migration hoặc publish.
- Kiểm chứng: `43` file / `206` Vitest PASS (`34.86s`), TypeScript `--noEmit` PASS, `tests/test_design_spec.py` `15/15` PASS (`2.86s`), `git diff --check` và liên kết nội bộ PASS. Chưa nghiệm thu browser/package hoặc consumer thứ hai.

### Modern Web Guidance

- Đối chiếu guide `web-components` và `custom-elements` cho native controls, lifecycle cleanup và registration; áp dụng vào tiêu chí nghiệm thu của kế hoạch, chưa thay đổi component runtime.

## [0.5.21] - 2026-12-01

> Agent: **DeepSeek Harness / Codex** · Session Ref: `ui-library-extraction-20261201`

### Changed — UI library extraction pilot

- Tách implementation 31 component sang workspace `<nh-ui>`: 21 core trong `@nh/ui`, 10 presentation trong `@nh/router-ui`, version library `0.1.0`.
- Router cài tarball local tại `ui/vendor/`; các đường dẫn component cũ là compatibility entries. HTTP/SSE, draft, navigation, active user và storage vẫn do Router quản lý qua host adapters.
- Tách registration khỏi class/type imports, styles theo Document với fallback/nonce, namespace token và CSS ownership; giữ Light DOM và props/events hiện hữu. Masked secret không đưa plaintext vào live region ẩn.
- Đồng bộ version sản phẩm `0.5.21`, rebuild UI. Xem [hồ sơ migration](docs/design/UI-LIBRARY-MIGRATION.md).

### Verified

- Router **43 files / 206 tests PASS**; build PASS; design/version guard **15/15 PASS**.
- Workspace library **34 files / 156 tests PASS**; typecheck/build, declarations và HTML/Lit consumer cài tarball độc lập PASS.
- Chromium kiểm tra catalog 31 entries, table controls, iframe adoption/reconnect, nonce CSP và 5 màn hình Router trước/sau ở desktop Light/mobile Dark trong fixture.
- Package **pilot**, chưa publish; P5 cần sản phẩm thực thứ hai. Firefox/WebKit, screen reader/cảm ứng thật và toàn bộ flow server live chưa nghiệm thu.

### Modern Web Guidance

- Đối chiếu `custom-elements` và `web-components` về lifecycle connect/disconnect, cleanup, ownerDocument và native controls. Không chuyển trạng thái APPROVED lịch sử thành nghiệm thu library mới.

## [0.5.20] - 2026-11-29

> Agent: **Antigravity** · Session Ref: `654ce87b-0f31-4982-9c3f-d55582a7b2fc`

### Fixed — `404`/`405` Tự Động `next_leg` & Sửa Nhãn Nhầm `upstream_turn_limit` Trong `NH_WIRE_TRACE` (`INV-20261129-002`)

- **`app/atoms/L2_domain/error_script_classifier/atom.py`:** Trong `classify_upstream_failure()`, tách `HTTP 404` và `HTTP 405` (lỗi endpoint/method/model cấu hình sai ở cấp leg/provider) thành `FailureClassification("4xx", f"upstream_http_{code}", code, is_client_4xx=False, force_next_leg=True)` tương tự `403 client_not_allowed`: tự động chuyển sang leg dự phòng (`next_leg`) mà không phạt/cooldown key, đồng thời giữ `400`/`422` (lỗi payload) ở `is_client_4xx=True` (`stop`). Custom rule theo `status_codes` trên leg (nếu có) vẫn được ưu tiên.
- **`app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py`:** Trong `classify_error_stage()`, sửa nhánh `outcome_category == "client_4xx"` để không quét `gate_reason` của các attempt `gate_blocked` trước đó khi `last_a` là `upstream_call` non-turn-limit `4xx` — chấm dứt lỗi gán nhầm `upstream_turn_limit` ("Hết lượt prompt (upstream → 400)") cho `404 Not Found` sau khi leg trước vừa xoay gate (`INV-20261129-002`).
- **Hồ sơ & Tests:** Thêm hồ sơ [`INV-20261129-002`](file:///d:/Code/nh-router/docs/investigations/cases/INV-20261129-002-xing5-turn-limit-failover-to-cli1-404-misclassified.md), cập nhật [`docs/investigations/INDEX.md`](file:///d:/Code/nh-router/docs/investigations/INDEX.md), bổ sung unit test hồi quy ở `tests/atoms/test_L2_error_script_classifier.py` (`7/7` PASS) và `tests/atoms/test_l3_wire_trace_recorder.py`, đồng bộ phiên bản `0.5.20` và rebuild `ui/dist/`.

## [0.5.19] - 2026-11-29

### Fixed — Studio Inspector khôi phục lựa chọn thay vì tự chọn ANT-1

- Bỏ lựa chọn leg/template đầu tiên và fallback template ngầm trong Inspector. Chưa có lựa chọn hợp lệ thì hiển thị trạng thái trống.
- Lưu leg, lane và hook/sub-chain đã chọn vào UI state riêng theo từng user trong trình duyệt; khôi phục khi mở lại Studio, reload hoặc chuyển user, kể cả chuyển user từ tab khác.
- Kiểm tra kiểu dữ liệu và sự tồn tại của lựa chọn đã lưu; không ghi đè state trước khi tải dữ liệu. Leg được chỉ định qua điều hướng được ưu tiên hơn lựa chọn đã lưu.
- Thêm 12 test hồi quy về default/cache, khôi phục lựa chọn, chuyển user, điều hướng và state sai/hết hiệu lực. Các test tính năng Inspector hiện có chọn leg tường minh trước khi kiểm tra.
- Kiểm chứng: `43` files / `206` Vitest PASS (`12` test mới), không có unhandled errors; `npm run build` (`tsc && vite build`) PASS; `tests/test_design_spec.py` `15/15` PASS. Đồng bộ phiên bản `0.5.19` và rebuild UI. Chưa nghiệm thu lại trên trình duyệt live.

### Modern Web Guidance

- Đã tra cứu `restore UI state selection` và `restore inspector selection`; không có hướng dẫn phù hợp cho persistence này. Tái sử dụng cơ chế UI state hiện có; không thay đổi layout/CSS hay public API component.

## [0.5.18] - 2026-11-29

> Agent: **Antigravity** · Session Ref: `0f3a949d-8f86-4d48-a9eb-1f934e676a9e`

### Fixed — Vá 3 lỗi phân loại DNS, blocking event loop & mất `attempt.latency_ms` (`INV-20261129-001`)

- **`app/atoms/L3_protocol_bridge/upstream_attempt_io/atom.py`:** Trong `classify_and_record_turn_failure()`, tách `SsrfBlockedError(code="dns_resolution_failed")` khỏi `ssrf_blocked`: vẫn chặn fail-closed không mở kết nối upstream, nhưng phân loại là lỗi mạng tạm thời (`error_class="5xx"`, `failure_kind="dns_resolution_failed"`, `status_code=502`, `force_next_leg=False`) để giữ bám dính Cache-Safe Priority #1 (`retry(1)` trên cùng leg trước khi nhảy dây). Vi phạm chính sách SSRF thật (`blocked_ip`, `loopback_disabled`, `blocked_scheme`, `blocked_host`, `userinfo_forbidden`, `invalid_url`) giữ nguyên `ssrf_blocked` + `force_next_leg=True`.
- **`app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py`:** Thêm `"dns_resolution_failed"` vào `skip_streak` ở `handle_attempt_failure()` để sự cố DNS mạng không tăng `consecutive_failures` làm phạt oan API key.
- **`app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py`:** Trong `classify_error_stage()`, nhận diện `error_code == "dns_resolution_failed"` (áp dụng cho cả log mới và log lịch sử) để trả `{"code": "upstream_dns", "label": "Lỗi phân giải DNS", "source": "upstream_network"}` thay vì gắn nhầm `"SSRF guard chặn"`.
- **`app/atoms/L3_protocol_bridge/upstream_http_probe/atom.py`:** Bọc `prepare_pinned_target()` trong `anyio.to_thread.run_sync(partial(...), abandon_on_cancel=True)` ở cả `probe_http_get_json()` và `send_upstream_attempt()` để `socket.getaddrinfo` không block asyncio event loop, đồng thời khởi tạo `t0 = time.perf_counter()` **trước** bước phân giải DNS để ghi đầy đủ `attempt.latency_ms`.
- **Tests & Build:** Thêm 2 regression tests ở `tests/atoms/test_L3_upstream_http_executor.py` và mở rộng `tests/atoms/test_L3_wire_trace_recorder.py`; đồng bộ version `0.5.18` và rebuild `ui/dist/` (`npm run build` `5.61s`). Kiểm chứng `57/57` atom tests L0/L2/L3 PASS (`4.01s`); `tests/test_design_spec.py` (`15/15`) + `tests/atoms/test_arch_guard.py` `B1–B9` (`9/9`, bỏ `test_b10_ui_untouched` do bump UI version): `24 passed, 1 deselected` (`9.58s`).

## [0.5.17] - 2026-11-29

### Fixed — Modal User giật/chớp khi mở và đóng

- Render form trước khi `show()` để dialog không mở ở chiều cao chỉ có header/footer rồi nhảy lên chiều cao đầy đủ.
- Giữ nguyên body và trạng thái rename trong animation đóng; reset form ở lần mở tiếp theo. Hủy pending open nếu đã đóng trước khi render hoàn tất.
- Thêm 2 test hồi quy trong `app.test.ts`, xác nhận test đỏ trước sửa và xanh sau sửa. Nâng đồng bộ phiên bản và rebuild UI `0.5.17`.
- Kiểm chứng: `42` files / `194` Vitest PASS; `npm run build` PASS; `tests/test_design_spec.py` `15/15` PASS. Chromium desktop/mobile `390px`, sáng/tối và reduced-motion đều giữ kích thước ổn định trong animation: desktop `560 × 276px`, mobile `358 × 296px` với danh sách user rỗng. Escape, focus, đóng khi đang rename và mở lại reset form đều PASS; `0` page errors. Fixture rename chỉ mock GET trong trình duyệt, không ghi dữ liệu live.
- UI live đã nhận bundle `0.5.17`; backend đang chạy `0.5.16` nên badge cảnh báo đúng. Chưa restart backend/tray đang hoạt động.

### Modern Web Guidance

- `animate-to-from-top-layer`: “This ensures the element stays in the top layer for the duration of the animation”. Giữ nội dung ổn định trong suốt vòng đời animation của native dialog; tái sử dụng `display`/`overlay` allow-discrete và reduced-motion hiện có.

## [0.5.16] - 2026-11-29

### Fixed — Bốn lỗi User Workspace sau audit `0dc6206`

- Đồng bộ active user giữa các tab bằng sự kiện `storage`, kể cả khi xóa toàn bộ localStorage; giao diện, theme và scope truy vấn cùng đổi user.
- Đồng bộ URL Logs sau khi khôi phục bộ lọc của user mới, tránh hash của user cũ ghi đè trạng thái khi reload.
- Khôi phục giá trị `open` mặc định ban đầu của collapse khi user mới chưa có giá trị lưu, hỗ trợ cả default-open và default-closed.
- Dọn ownership khi xóa client bằng CLI để client tạo lại cùng ID không kế thừa workspace cũ.
- Kiểm chứng: UI `42` files / `192` tests PASS; CLI client `5/5` PASS; đặc tả `15/15` và kiến trúc B1–B9 `9/9` PASS (B10 không áp dụng cho phiên sửa UI). Nâng đồng bộ phiên bản và rebuild UI `0.5.16`.

### Modern Web Guidance

- `dark-mode-toggle`: áp dụng quy tắc “The override can change from another tab: handle window's storage event to stay in sync.” cho active-user key, tái sử dụng luồng đổi user hiện có mà không ghi ngược storage.

## [0.5.15] - 2026-11-29

> Agent: **Antigravity** · Session Ref: `b09fdb88-e4e9-4dba-bcc8-7095986def8d`

### Added — Quản Lý User Workspace (`client_id -> user_id`) & Lưu Trạng Thái UI Riêng Theo Trình Duyệt & User (Không Sửa Schema DB)
- **Mục tiêu:** Cho phép khai báo nhiều user dùng chung trên server và gán từng `client_id` vào `user_id`, đồng thời giữ toàn bộ trạng thái UI (`tab`, `theme`, `collapsible`, `Logs saved presets`, `Logs viewMode/filter`, `Dashboard window/chartMode`, `Providers expand/billingFilter`) lưu cục bộ theo cặp `(trình duyệt, user)` trong `localStorage` để mở nhiều máy cùng 1 user không làm loạn view của nhau.
- **Backend (`0` thay đổi schema SQLite `nh_router.db`, `130/130` Micro-Atoms `APPROVED`):**
  - [app/config.py](file:///d:/Code/nh-router/app/config.py): bổ sung `Settings.ui_users_path` (`NH_ROUTER_UI_USERS_FILE`, mặc định `data/ui_users.json`).
  - Atom #129 [app/atoms/L1_persistence/ui_users_store/atom.py](file:///d:/Code\nh-router\app\atoms\L1_persistence\ui_users_store\atom.py) (`224L`): lưu/cập nhật nguyên tử (`tempfile` + `os.replace` + per-path lock) danh sách `users` và `client_owners`, hỗ trợ slug tiếng Việt (`đ -> d`, bỏ dấu), cấm ID `"all"`, tự gỡ `client_owners` khi xóa user.
  - Atom #130 [app/atoms/L4b_http/http_ui_users/atom.py](file:///d:/Code\nh-router\app\atoms\L4b_http\http_ui_users\atom.py) (`90L`) + [app/main.py](file:///d:/Code/nh-router/app/main.py): mở 5 endpoint `GET/POST/PATCH/DELETE /api/ui/users` & `PATCH /api/ui/client-owners/{client_id}` dưới lớp bảo mật `ui_admin` + CSRF, và tự cô lập `ui_users.json` cạnh `db_path` khi chạy test.
  - [app/atoms/L4b_http/http_clients/atom.py](file:///d:/Code/nh-router/app/atoms/L4b_http/http_clients/atom.py) (`110L`): tự dọn `client_owners` khi xóa client (`DELETE /api/clients/{client_id}`).
  - [app/atoms/L1_persistence/repo_logs_metrics/atom.py](file:///d:/Code/nh-router/app/atoms/L1_persistence/repo_logs_metrics/atom.py) (`228L`), [app/atoms/L4b_http/http_logs_dashboard/atom.py](file:///d:/Code/nh-router/app/atoms/L4b_http/http_logs_dashboard/atom.py) (`120L`), và [app/atoms/L1_persistence/repo_logs_diagnostics/atom.py](file:///d:/Code/nh-router/app/atoms/L1_persistence/repo_logs_diagnostics/atom.py) (`250L`): hỗ trợ lọc `client_id` dạng CSV trên `/api/dashboard/metrics` và `diagnostic_events` (đồng bộ với `/api/logs/*`).
- **Frontend (`ui/`, `UI_VERSION = "0.5.15"`):**
  - Tạo [ui/src/lib/ui-state.ts](file:///d:/Code/nh-router/ui/src/lib/ui-state.ts): đồng bộ danh sách user & `client_owners` qua `/api/ui/users`, lưu `activeUserId` + state UI theo từng `(trình duyệt, user)` trong `localStorage`, giữ nguyên key cũ (`color-scheme`, `nh_col_*`, `nh_logs_saved_presets_v1`) cho hồ sơ mặc định `"all"` để tương thích ngược 100%.
  - Cập nhật [ui/src/lib/theme.ts](file:///d:/Code/nh-router/ui/src/lib/theme.ts), [nh-collapsible.ts](file:///d:/Code/nh-router/ui/src/components/common/collapsible/nh-collapsible.ts), [nh-logs-filter-bar.types.ts](file:///d:/Code/nh-router/ui/src/components/logs/filter-bar/nh-logs-filter-bar.types.ts), [nh-logs-filter-bar.ts](file:///d:/Code/nh-router/ui/src/components/logs/filter-bar/nh-logs-filter-bar.ts), [screen-logs-state.ts](file:///d:/Code/nh-router/ui/src/screens/screen-logs-state.ts): lưu và nạp tức thì theo `nh-user-changed`.
  - Cập nhật [ui/src/main.ts](file:///d:/Code/nh-router/ui/src/main.ts) & [ui/src/styles/app.css](file:///d:/Code/nh-router/ui/src/styles/app.css): thêm bộ chọn User trên topbar (Desktop + Mobile) và hộp thoại `Quản lý người dùng (Workspace)` (tạo, đổi tên, xóa, chọn nhanh).
  - Cập nhật [screen-clients.ts](file:///d:/Code/nh-router/ui/src/screens/screen-clients.ts), [screen-clients-dialogs.ts](file:///d:/Code/nh-router/ui/src/screens/screen-clients-dialogs.ts), [screen-dashboard.ts](file:///d:/Code/nh-router/ui/src/screens/screen-dashboard.ts), [screen-providers.ts](file:///d:/Code/nh-router/ui/src/screens/screen-providers.ts), [screen-logs.ts](file:///d:/Code/nh-router/ui/src/screens/screen-logs.ts): gán/lọc Client theo User, lọc KPI/biểu đồ/live rows Dashboard & toàn bộ tab Logs (short-circuit khi user chưa có client), và lưu tùy chọn riêng của từng user trên trình duyệt hiện tại.

### Tests & Docs
- Thêm `tests/atoms/test_L1_ui_users_store.py` (`6/6`), `tests/atoms/test_L4b_http_ui_users.py` (`4/4`), mở rộng `test_L1_repo_logs_metrics.py` (`6/6`), `test_L1_repo_logs_diagnostics.py` (`test_diagnostics_client_id_csv_filter`), `test_L4b_http_logs_dashboard.py` (`5/5`), và thêm [ui/src/__tests__/ui-state-users.test.ts](file:///d:/Code/nh-router/ui/src/__tests__/ui-state-users.test.ts) (`42/42` files · `189/189` Vitest PASS, `npm run build` PASS ra `ui/dist/` với `UI_VERSION = "0.5.15"`).
- Nâng SemVer `0.5.14 -> 0.5.15` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, `CHANGELOG.md`.

## [0.5.14] - 2026-11-29

> Agent: **Antigravity** · Session Ref: `7388274b-0e42-44f7-a970-2b2ff9665c36`

### Fixed — Chống Giật Cục Khi Tải Trang & Chuyển Tab Trên Toàn Bộ 5 Màn Hình (`SWR Cache` + `ViewTransition` Latch + `scrollbar-gutter`)
- **Root Cause (Mỗi lần tải trang hoặc chuyển tab đều xuất hiện khung trắng/skeleton chớp rồi bung chiều cao gây giật cục):**
  1. `startViewTransition` trong `<nh-app>` chỉ chờ `this.updateComplete` (khi screen con vừa mount còn rỗng, chưa tải dữ liệu) nên snapshot chuyển cảnh chụp trạng thái trống rồi mới bung toàn bộ trang; đồng thời `<nh-loading delay-ms="0">` ở cả 5 màn hình ép skeleton bật lập tức kể cả khi API phản hồi trong vài chục ms.
  2. Không có cache dữ liệu theo phiên `<nh-app>`, nên mỗi lần chuyển qua lại giữa `Tổng quan`, `Studio`, `Providers`, `Clients`, `Nhật ký` (và các sub-tab Logs) đều xóa trắng DOM cũ và dựng skeleton lại từ đầu.
  3. `Clients` (`screen-clients.ts`) và `Logs Chẩn đoán/Hệ thống` (`screen-logs-views.ts`, `screen-logs.ts`) render song song `<nh-loading>` và bảng `<nh-table>` rỗng; `Studio` (`screen-studio.ts`) đặt `<nh-loading>` phía trên `.nh-grid-main-side` đẩy `Inspector` nhảy dọc khi tải xong; `.nh-logs-busy-bar` chiếm 3px trong flow dọc; `.nh-topbar__left` đặt nav tabs phía sau badge version/SSE khiến tab dịch ngang khi `/health` & SSE kết nối; và `html` thiếu `scrollbar-gutter: stable`.
- **Thay đổi Frontend:**
  - Tạo [ui/src/lib/screen-cache.ts](file:///d:/Code/nh-router/ui/src/lib/screen-cache.ts): cache SWR theo scope `<nh-app>` (`WeakMap<Element, Map<string, unknown>>`) và `createReadyLatch()` cho tín hiệu `whenReady`.
  - [ui/src/styles/app.css](file:///d:/Code/nh-router/ui/src/styles/app.css): thêm `html { scrollbar-gutter: stable; }`, bọc khu vực dữ liệu Logs bằng `.nh-logs-stage` (`min-block-size: 20rem`) và neo `.nh-logs-busy-bar` `position: absolute` (không đẩy layout).
  - [ui/src/main.ts](file:///d:/Code/nh-router/ui/src/main.ts): bỏ qua chuyển tab thừa nếu đang ở cùng tab không payload; chờ `screen.whenReady` (capped `160ms`) + `screen.updateComplete` trong `startViewTransition`; đưa `<nav class="nh-nav-desktop">` lên trước `.nh-version-badge` và SSE badge để cố định vị trí các nút điều hướng.
  - [screen-dashboard.ts](file:///d:/Code/nh-router/ui/src/screens/screen-dashboard.ts), [screen-studio.ts](file:///d:/Code/nh-router/ui/src/screens/screen-studio.ts), [screen-providers.ts](file:///d:/Code/nh-router/ui/src/screens/screen-providers.ts), [screen-clients.ts](file:///d:/Code/nh-router/ui/src/screens/screen-clients.ts), [screen-logs.ts](file:///d:/Code/nh-router/ui/src/screens/screen-logs.ts), [screen-logs-views.ts](file:///d:/Code/nh-router/ui/src/screens/screen-logs-views.ts): đồng bộ nạp ngay từ SWR cache khi quay lại tab/sub-tab kèm silent refresh, bỏ `delay-ms="0"` (dùng độ trễ chuẩn `300ms`), loại bỏ double-render skeleton + bảng rỗng ở `Clients` và `Diagnostics`/`System`, đặt skeleton `Studio` vào cột trái của `.nh-grid-main-side` để cố định `Inspector`, và giữ lưới 4 cột KPI khi Dashboard tải lạnh chậm.

### Tests & Docs
- Thêm test hồi quy trong `ui/src/__tests__/app.test.ts` và `ui/src/__tests__/screens.test.ts`: `41/41` files · `185/185` Vitest PASS, `npm run build` (`tsc && vite build`) thành công ra `ui/dist/` với `UI_VERSION = "0.5.14"`.
- Nâng SemVer `0.5.13 -> 0.5.14` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, `CHANGELOG.md`. Backend `app/` và hợp đồng API giữ nguyên.

## [0.5.13] - 2026-11-29

> Agent: **Antigravity** · Session Ref: `7388274b-0e42-44f7-a970-2b2ff9665c36`

### Fixed — Loại Bỏ Nhảy Giật Layout Khi Mở Collapse Lần Đầu Trên Trang Logs (`Theo Lượt prompt` & `Theo Session`)
- **Root Cause (Mở collapse lần đầu bị nhảy giật chiều cao trước khi dữ liệu con tải xong, trong khi lần mở sau mượt do đã có cache):**
  1. `<nh-turn-row>` đặt `this.expanded = next` trước khi bắn `nh-turn-toggle` nên khung mở đầu tiên render khi parent chưa kịp đặt `loading = true`; hơn nữa `<nh-loading preset="table-row" rows="3">` luôn dựng cứng 3 khung `40px` kèm khoảng trống khác với chiều cao thực của từng dòng con (`30px` cho request con, `36px` cho nested turn), làm chiều cao co/giãn đột ngột ngay khi dữ liệu thật trả về.
  2. Trong cả `<nh-turn-row>` (`ui/src/components/logs/turn-row/nh-turn-row.ts`) và danh sách Session (`ui/src/screens/screen-logs-sessions.ts`), footer `"Hiện thêm 10 (còn n)"` tính từ `totalExpected - 0` nên xuất hiện thừa trong lúc danh sách con còn rỗng đang tải rồi biến mất khi nhận batch đầu tiên.
- **Thay đổi Frontend (`ui/src/components/logs/turn-row/nh-turn-row.ts`, `nh-turn-row.styles.ts`, `ui/src/screens/screen-logs-sessions.ts`, `ui/src/screens/screen-logs.ts`):**
  - Đảo thứ tự trong `NhTurnRow._toggle()` để phát `nh-turn-toggle` trước khi cập nhật `this.expanded`, đồng thời tính `loading` fallback từ `expandedTurns[key] && !ch` tại `screen-logs.ts` và `screen-logs-sessions.ts` để khung đầu tiên luôn nhận trạng thái đang tải.
  - Thay `<nh-loading rows="3">` bằng các dòng skeleton inline khớp số lượng dự kiến (`min(10, max(1, totalExpected))`) và khớp chiều cao thực tế: `.nh-turn-row__child-skeleton` (`1.875rem` = `30px` khớp `.nh-turn-row__child-btn`) và `.nh-turn-row__child-skeleton--turn` (`2.25rem` = `36px` khớp `.nh-turn-row__summary` `min-block-size: 2.125rem` + border `2px`, cùng breakpoint `pointer: coarse` và `forced-colors: active`).
  - Ẩn footer `"Hiện thêm 10"` thật trong lúc `isInitialLoading`, chỉ hiển thị placeholder `.nh-turn-row__more-skeleton` (`1.75rem`) khi `totalExpected > 10`.

### Tests & Docs
- Thêm test hồi quy trong `ui/src/__tests__/nh-turn-row.test.ts` và `ui/src/__tests__/limit-usage-sessions.test.ts`: `41/41` files · `183/183` Vitest PASS, `npm run build` (`tsc && vite build`) thành công ra `ui/dist/` với `UI_VERSION = "0.5.13"`.
- Nâng SemVer `0.5.12 -> 0.5.13` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, `ui/src/components/logs/turn-row/spec.md`, `CHANGELOG.md`. Backend `app/` và hợp đồng API giữ nguyên.

## [0.5.12] - 2026-11-29

> Agent: **Antigravity** · Session Ref: `e0c9f85c-0d19-43a1-a705-9e664278c463`

### Fixed — Gom Lượt Prompt Cho Agent Loop Chèn Synthetic User Message & Sửa Lọc Khi Mở Rộng Row Logs (`TURN-LOOP-COALESCE-0512`)
- **Root Cause (Trang Logs tab `Theo Lượt prompt` hiện `1r` từng row cho `cli-dsh` & mở rộng row không mang theo bộ lọc):**
  1. `cli-dsh` (`openai_responses`) chèn các message `role: "user"` tổng hợp từ harness (`<system-reminder>`, `Time sampled while preparing turn ...`, `Current runtime context...`, `Background subagent ...`, `Agent ... sent a message:`, `background job ...`, `[model changed: ...]`, `The user changed the approval policy ...`, `This is an automatically generated checkpoint ...`, `<goal_complete>`) trên mỗi bước tool-call, khiến `L3/inbound_session_freeze` tạo mới `turn_<N>_<hash>` ở mọi request thay vì gom chung một lượt prompt.
  2. Trên Frontend Logs (`ui/src/screens/screen-logs.ts`), `_loadTurnChildren` không truyền bộ lọc đang bật khi mở rộng row (kể cả khi `turnScope === "requests"`), `_onFilterChange`/`_onFilterReset`/`_applyQuickFilter` không xóa cache `turnChildren`/`sessionTurns`, `_outcomeCount` ở `nh-logs-filter-bar.ts` hiện số đếm request thay vì số lượt/session, và `nh-turn-row.ts` bọc `<nh-path-cell>` bên trong `<button>` (gây lồng `<button>` không hợp lệ).
- **Backend (`L3_protocol_bridge/inbound_session_freeze`, `L1_persistence/schema_logging_ddl`, `L1_persistence/schema_ddl`):**
  - `L3/inbound_session_freeze` (`atom.py` `<= 250` dòng): thêm `_SYNTHETIC_USER_PREFIXES` và `_is_synthetic_user_norm` để lọc các `role: "user"` tổng hợp của harness trong `_norm_turn_content` và `_extract_user_turns` (fallback về `turns` chỉ khi toàn bộ payload là synthetic).
  - `L1/schema_logging_ddl` & `L1/schema_ddl`: thêm `TURN_COALESCE_MIGRATION_VERSION = "0002_turn_loop_coalesce_v0512"` và `coalesce_historical_turn_ids(conn)` gom các vòng tool-call `openai_responses` lịch sử dựa trên `NH_WIRE_TRACE` (`function_call_output` tăng dần), giữ nguyên request phụ 2-message tạo tiêu đề và cập nhật `log_tags` (`target_type='turn'`).
- **Frontend (`ui/src/screens/screen-logs.ts`, `ui/src/components/logs/filter-bar/nh-logs-filter-bar.ts`, `ui/src/components/logs/turn-row/nh-turn-row.ts`):**
  - Truyền query filter vào `/api/logs/turns/{sid}/{tid}/requests` khi `turnScope !== "turns"`, thêm `_clearExpandedCaches()` khi đổi/reset/quick filter.
  - Chỉ hiển thị live facet counts theo request trên outcome chips khi `viewMode === "requests"`; ở `turns`/`sessions` chỉ hiện tổng khớp trên chip `Tất cả`.
  - Đổi `.nh-turn-row__child-btn` từ `<button>` sang `<div role="button" tabindex="0">` hỗ trợ `Enter`/`Space` để loại bỏ `<button>` lồng nhau.

### Tests & Docs
- `tests/atoms/test_L3_inbound_session_freeze.py` (`4/4` PASS), `tests/atoms/test_L1_schema_ddl.py` (`11/11` PASS), `tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` (`9/9` `B1–B9` PASS).
- `ui/`: `41/41` files · `181/181` Vitest PASS, rebuild `ui/dist/` (`UI_VERSION = "0.5.12"`).
- Nâng SemVer `0.5.11 -> 0.5.12` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, `CHANGELOG.md`. Các tài liệu thiết kế kiến trúc/CLI không đổi vì giữ nguyên cấu trúc bảng và hợp đồng API.

## [0.5.11] - 2026-11-28

> Agent: **Antigravity** · Session Ref: `a6ad468a-bcb0-420d-a589-a29425983ce0` (cùng `471782bb-5c51-4b51-a60a-9b4da0e76a2b`)

### Changed — Mặc Định Khoảng Thời Gian `1h` Cho Các Bảng Logs Để Tải Đầu Nhanh Nhất
- **UI Filter Bar & Logs Screens (`ui/src/components/logs/filter-bar/nh-logs-filter-bar.types.ts`, `ui/src/screens/screen-logs-state.ts`, `ui/src/screens/screen-logs.ts`, `ui/src/screens/screen-logs-views.ts`):**
  - Đặt `DEFAULT_LOGS_FILTER.since = "1h"`, `EMPTY_DIAG_FILTER.since = "1h"`, `EMPTY_SYS_FILTER.since = "1h"` để toàn bộ 5 chế độ bảng Logs (`requests`, `turns`, `sessions`, `diagnostics`, `system`) và `/api/logs/facets` mặc định chỉ truy vấn trong `1h` gần nhất khi mở trang lần đầu hoặc bấm đặt lại bộ lọc.
  - Cập nhật `queryRecordToFilter`, `_mapToDiag`, `_mapToSys` để giữ nguyên mặc định `"1h"` khi URL/deep-link không truyền `since`/`since_ts` (vẫn tôn trọng khi truyền tường minh `since=""` hoặc `since="all"`).
  - Cập nhật `buildActiveFilterPills` và điều kiện hiển thị nút đặt lại ở `renderDiagnosticsView`/`renderSystemView` để không coi giá trị mặc định `"1h"` là filter pill thừa.
- **Tests & Build:**
  - Cập nhật `ui/src/__tests__/nh-logs-filter-bar.test.ts` kiểm chứng `since=1h` mặc định trên `/api/logs/requests` và `/api/logs/facets` (`41/41` files · `179/179` Vitest PASS), rebuild `ui/dist/` (`UI_VERSION = "0.5.11"`).
  - Nâng SemVer `0.5.10 -> 0.5.11` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, `CHANGELOG.md`. Các tài liệu backend `docs/backend/*` không đổi vì không thay đổi API/schema backend.

### Docs — Hệ Thống Lưu Trữ, Chỉ Mục Tra Ngược, Quy Trình, Rules & Skill Điều Tra Request (`INV-20261128-001`)
- **Điều tra live `req-ba4b60ca03434533bc6b72f8708fde03` (`RL 836`, `XING-5`, `prov-example-relay`):**
  - Xác minh `WARNING sse_unknown_event_type` (`response.relay_ready`) là dấu hiệu chuyển kênh relay phụ của upstream trùng khớp với 4 lượt liên tiếp (`RL 833..836`) bị sụt KV-Cache từ `97.59%` xuống `42.06%–49.07%` (phục hồi `99.51%` ở `RL 838` khi về pool chính). Phán quyết: **`UPSTREAM_PROXY_RELAY_DRIFT` (`KEEP_WARNING`)** — không ignore để bảo toàn chỉ báo chẩn đoán và giữ nguyên hành vi mã nguồn runtime.
- **Kho Lưu Trữ, Quy Trình, Rules & Skill mới (`0` thay đổi mã nguồn `app/` / `ui/`):**
  - Tạo [`docs/investigations/INVESTIGATION-GUIDE.md`](docs/investigations/INVESTIGATION-GUIDE.md) (5 quy tắc bất biến `IR-01..IR-05`, quy trình 7 bước `P1..P7` kèm lệnh PowerShell/SQLite `?mode=ro` copy-paste, bản đồ liên-repo `nh-router` + `protocol-bridge`, ma trận phán quyết 5 nhánh, khuôn mẫu hồ sơ 9 mục).
  - Tạo chỉ mục tra cứu ngược [`docs/investigations/INDEX.md`](docs/investigations/INDEX.md) và hồ sơ mẫu đầu tiên [`docs/investigations/cases/INV-20261128-001-xingchi-relay-ready-warning.md`](docs/investigations/cases/INV-20261128-001-xingchi-relay-ready-warning.md).
  - Tạo skill tác chiến [`skills/request-investigation/SKILL.md`](skills/request-investigation/SKILL.md) và cập nhật rules bắt buộc tại [`AGENTS.md`](AGENTS.md) (§0.2 + §1), [`app/AGENTS.md`](app/AGENTS.md) (§1), [`SPEC.md`](SPEC.md) (§3.1 + §4 `INV-RELAY-READY-0511`), [`README.md`](README.md).
  - Bổ sung kiểm chứng tự động tại [`tests/test_design_spec.py`](tests/test_design_spec.py) (`test_core_docs_exist_and_non_empty` & `test_request_investigation_system_and_cases_synced`).

## [0.5.10] - 2026-11-28

> Agent: **Antigravity** · Session Ref: `59d9ac73-eac2-44bc-bc3e-328739fddff4`

### Added & Fixed — Đồng Bộ Số Lượt Trước Khi Vào Router Cho Phiên Tiếp Tục Giữa Chừng (`SESSION-RESUME-TURN-SYNC-0510`)
- **Root Cause (Phiên tiếp tục giữa chừng vượt ngưỡng `turn_limit_scope="session"`, xác minh trên `RL 191`/`ATT 203` và `RL 322`/`ATT 535` tại `prov-example-relay` `105` lượt/phiên):**
  - Khi người dùng tiếp tục một phiên hội thoại bắt đầu bên ngoài `nh-router` (nên router chưa có bản ghi `2xx` nào trong `request_logs`), bộ đếm `TurnSessionStore` khởi đầu từ `0`, trong khi upstream stateless (như Xingchi) đếm trực tiếp số lượt mô hình trong lịch sử payload (`118` lượt ở `RL 191`, `105–130` lượt ở `RL 322`) và từ chối ngay HTTP `400 session_turn_limit_exceeded`.
- **Backend `L3_protocol_bridge` & `L1_persistence` (`1` Micro-Atom mới `#128` → `128/128` `APPROVED`, thêm `1` cột tương thích ngược `request_logs.prior_session_turns`, giữ nguyên Cache-Safe Priority #1 `AGENTS.md` §0.1 & `RC03`):**
  - `L3_protocol_bridge/inbound_history_turns` *(Atom #128, `141L <= 250`, `Tx: none`, stdlib-only)*:
    - Xuất khẩu `count_history_model_turns(src_proto, payload) -> int`: quét một lượt chỉ đọc (`O(N)`, zero-copy, không gọi `deepcopy`, tương thích `_ReadOnlyDict`/`_ReadOnlyList`) trên cả 4 giao thức (`openai` đếm `role == "assistant"`, `anthropic` đếm `role == "assistant"`, `gemini_v1beta` đếm `role == "model"`, `openai_responses` gom cụm liên tiếp các mục phía trợ lý `assistant` / `reasoning` / `function_call` / `*_call` / `mcp_approval_request` giữa các ranh giới `user`/`developer`/`system`/`*_output`/`*_response`/`compaction`), tự loại trừ bare prefill ở cuối và trả `0` cho payload rỗng/chỉ có system/media.
  - `L3_protocol_bridge/inbound_adapter` (`193L`), `stream_and_response_bridge` (`248L`), `stream_live_sse` (`245L`), `stream_log_flusher` (`241L`):
    - Thêm `InboundContext.history_model_turns: int = 0`, truyền `session_source` & `history_turns` vào `get_turn_usage(...)`, và lưu `prior_session_turns=tu.session_prior_turns` vào `log_data` trên mọi nhánh (thành công JSON, live SSE, lỗi/chặn Gate).
  - `L1_persistence/schema_statements` (`237L`) & `repo_logs_write` (`248L`):
    - Thêm cột `prior_session_turns INTEGER NOT NULL DEFAULT 0` vào `request_logs` DDL và `_GREENFIELD_COLUMN_MIGRATIONS` (`33` migrations, không đổi `20` bảng / `30` indexes / `TURN_LIMIT_SCOPE_MIGRATIONS`); đăng ký vào `_ZERO_INT_COLS`.
  - `L1_persistence/turn_session_tracker` (`248L`) & `turn_usage_tracker` (`249L`):
    - Theo dõi tổng `2xx` phiên (`tot`) và độ lệch ngoại biên đơn điệu `ext_hwm = max(prev_po, max(0, history_turns - tot))` trong RAM bucket; cộng `session_prior_turns` vào `TurnUsageSnapshot._u(..., scope="session")` (không ảnh hưởng `scope="turn"`, không đếm trùng lượt `2xx` của router, giữ `ext_hwm == 0` khi phiên sinh ra từ router failover sang Provider B).
    - Nâng cấp lazy hydration (`hydrate_usage_bucket(..., with_prior=True)`) đọc cả các dòng `prior_session_turns > 0` (kể cả sau khi chặn `400` ở request đầu tiên hoặc sau `/compact`) mà chỉ tăng `tot` và đếm thực thể trên mã `200..299`.
  - `L1_persistence/repo_logs_limit_index` (`203L`) & `repo_logs_limit_usage` (`162L`):
    - Bổ sung chuỗi prefix-max `idx["po"][sid]` + helper `prior_at(idx, sid, cutoff)` và cộng vào `used` khi `scope == "session"` (`scope == "turn"` giữ nguyên), giúp telemetry `limit_usage` trên Requests / Turns / Sessions / Dashboard hiển thị đúng `used/max` (vd `81/105`, hoặc `105/105` `exceeded=True` khi bị chặn ngay request đầu) mà không làm sai lệch `request_count`/`cost_vnd`.

### Tests & Docs
- **Unit, Integration, Guard & Design Spec Tests:** `tests/atoms/test_L3_inbound_history_turns.py` (`15/15`), `tests/atoms/test_L3_inbound_adapter.py` (`17/17`), `tests/atoms/test_L3_{stream_and_response_bridge,stream_live_sse,stream_log_flusher}.py` (`37/37`), `tests/atoms/test_L1_{schema_ddl,schema_statements,turn_session_tracker,turn_usage_tracker,repo_logs_limit_index,repo_logs_limit_usage,repo_logs_write}.py` (`35/35`), `tests/integration/test_turn_limit_e2e.py` (`9/9`), `tests/test_design_spec.py` (`14/14`) — tổng cụm targeted **`127/127` PASSED** + `tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` **`9/9` `B1–B9` PASSED** (`nhctl --json map`: `128/128` atoms `ok: true`).
- **Docs & Version Sync:** Nâng SemVer `0.5.9 -> 0.5.10` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, rebuild `ui/dist/` (`UI_VERSION = "0.5.10"`, `0` thay đổi `ui/src/`), tạo `app/atoms/L3_protocol_bridge/inbound_history_turns/ATOM.md` (`APPROVED`), cập nhật `inbound_adapter/ATOM.md`, `docs/backend/TURN-LIMIT-SPEC.md` (§2.1), `SPEC.md` (`SESSION-RESUME-TURN-SYNC-0510`), `README.md`, `AGENTS.md`, `app/AGENTS.md` (`128/128` `APPROVED`), và `ui/AGENTS.md`. Các tài liệu khác trong `docs/` (CLI/UI/Logging spec/Architecture) không cần sửa vì không thay đổi hợp đồng REST/SSE hiện hữu, CLI `nhctl`, hay mã nguồn `ui/src/`.

## [0.5.9] - 2026-11-28

> Agent: **Antigravity** · Session Ref: `20261128-1552`

### Added & Fixed — Tự Động Chuẩn Hóa Đường Dẫn Proxy Đầu Vào (`AdaptiveProxyPathMiddleware`) & Ghi Chẩn Đoán `405` Trong `_SpaStaticFiles` (`ADAPTIVE-PROXY-PATH-059`)
- **Root Cause (`dsh` / `pi-ai` báo lỗi `405 {"detail":"Method Not Allowed"}` khi gọi proxy):**
  - Khi coding client cấu hình `baseUrl` không kèm `/v1` hoặc `/v1beta` (vd `http://127.0.0.1:8000` gửi `POST /responses`, `GET /models`), hoặc gửi đường dẫn có tiền tố lặp/vendor-compat/trailing slash (`/v1/v1/...`, `/openai/v1/...`, `/codex/responses`, `/v1/responses/`), yêu cầu rơi vào `_SpaStaticFiles` gắn ở `/` (khi `ui/dist/` tồn tại) và bị Starlette `StaticFiles` trả `405 {"detail":"Method Not Allowed"}` mà không ghi nhật ký chẩn đoán.
- **Backend `L4b_http` & `app/main.py` (`1` Micro-Atom mới `#127` → `127/127` `APPROVED`, `0` thay đổi DDL/Schema, giữ nguyên Cache-Safe Priority #1 `AGENTS.md` §0.1):**
  - `L4b_http/http_proxy_path_adapter` *(Atom #127, `114L <= 120`, `Tx: none`)*:
    - `normalize_proxy_path(path: str) -> tuple[str, str | None]`: hàm chuẩn hóa đường dẫn thuần túy (không chạm body, header đầu vào hay khóa Prompt Cache), chuyển đổi an toàn về các endpoint chuẩn (`/v1/responses`, `/v1/chat/completions`, `/v1/messages`, `/v1/models`, `/v1/images/generations`, `/v1/videos/generations`, `/v1beta/models/{model}:generateContent`, `/v1beta/models/{model}:streamGenerateContent`) cho 5 nhóm sai lệch:
      - Thiếu tiền tố `/v1` (`missing_v1_prefix`): `/responses`, `/chat/completions`, `/messages`, `/models`, `/images/generations`, `/videos/generations` (kèm biến thể có `/` cuối).
      - Thiếu hoặc sai tiền tố Gemini (`missing_v1beta_prefix`): `/models/{model}:generateContent|streamGenerateContent`, `/v1/models/{model}:generateContent|streamGenerateContent` (bảo toàn chữ hoa/thường và segment `{model}`).
      - Tiền tố phiên bản lặp/chồng (`duplicate_version_prefix`): `/v1/v1/...`, `/v1beta/v1beta/models/...`, `/v1/v1beta/models/...`.
      - Tiền tố tương thích vendor (`vendor_compat_prefix`): `/openai/v1/...`, `/openai/...`, `/v1beta/openai/...`, `/anthropic/v1/messages`, `/anthropic/messages`, `/codex/responses`, `/codex/v1/responses`, `/backend-api/codex/responses`.
      - Dấu gạch chéo thừa/lặp & hoa thường (`trailing_slash`, `normalized_slashes_or_case`): `/v1/models/`, `/v1/responses/`, `/V1/responses/`, `/v1//chat/completions/`, `/V1BETA/models/{model}:generateContent/`.
    - Giữ nguyên tuyệt đối ranh giới an toàn (`/`, `/health`, `/api`, `/api/*`, `/assets/*`, `/favicon*`, `.` / `..`, và các đường dẫn không hợp lệ/không rõ như `/v1/unknown`, `/admin`, `/foo/bar`, `/v1/responses/extra`, `/models/:generateContent`).
    - `AdaptiveProxyPathMiddleware`: pure ASGI HTTP middleware (không đệm stream, an toàn SSE), tạo bản sao nông `scope` với `path` đã chuẩn hóa + `raw_path` giữ nguyên percent-encoding, ghi log `LOGGER.info("Adaptive proxy path rewrite: ...")`, và chỉ gắn header phản hồi `x-nh-adapted-path: <orig> -> <canonical>` (đã khử ký tự ngoài ASCII) khi đường dẫn thực sự được thích ứng.
  - `app/main.py`: Gắn `AdaptiveProxyPathMiddleware` cùng `_SecurityHeadersMiddleware`; cập nhật `_SpaStaticFiles` trả `JSONResponse({"detail": "Method Not Allowed"}, status_code=405)` cho request non-GET/HEAD không khớp route và ghi nhận sự kiện chẩn đoán `NH_HTTP_METHOD_NOT_ALLOWED` (`source="http_spa_static"`) qua `record_http_rejection` trên cả hai nhánh 405 (unmapped & `Match.PARTIAL`) khi có `db_path`.

### Tests & Docs
- **Regression & Architecture Tests:** `tests/atoms/test_L4b_http_proxy_path_adapter.py` (`71/71` PASSED across `9` test functions), `tests/integration/test_app_main.py` (`10/10` PASSED gồm `test_adaptive_proxy_path_normalization_and_spa_405_diagnostics`), `tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` (`9/9` `B1–B9` PASSED) — tổng cụm backend `90 passed, 1 deselected`; và `tests/test_design_spec.py` (`14/14` PASSED gồm `test_version_single_source_of_truth_synced`).
- **Docs & Version Sync:** Nâng SemVer `0.5.8 -> 0.5.9` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, rebuild `ui/dist/` (`UI_VERSION = "0.5.9"`, `0` thay đổi `ui/src/`), thêm `app/atoms/L4b_http/http_proxy_path_adapter/ATOM.md`, cập nhật `SPEC.md` (`ADAPTIVE-PROXY-PATH-059`), `README.md`, `AGENTS.md`, `app/AGENTS.md` (`127/127` `APPROVED`), và `ui/AGENTS.md`. Các tài liệu khác trong `docs/` (CLI/UI/DDL/Turn Limit/Logging spec/Architecture) không cần sửa vì không thay đổi schema DB, hợp đồng REST/SSE hiện hữu, CLI `nhctl`, hay mã nguồn `ui/src/`.

## [0.5.8] - 2026-11-27

> Agent: **Antigravity** · Session Ref: `antigravity/20261127-2240`

### Fixed — Loại Bỏ Cảnh Báo Giả Telemetry Codex/WebSocket & Sửa Cross-Dedupe 4-Tuple (`req-20e23b1259904607976311dc6efaaa9a`)
- **Root Cause (`SSE-TELEMETRY-DEDUPE-058`, điều tra trên `req-20e23b1259904607976311dc6efaaa9a` `id=789` và `60` request trên `prov-example-relay`):**
  1. Khi `prov-example-relay` gửi `User-Agent: codex_cli_rs/0.39.0` (`ua_mode="override"`), upstream thỉnh thoảng định tuyến sang kênh Codex/WebSocket trả kèm 3 frame telemetry lành tính ngoài 59 sự kiện chuẩn OpenAI (`codex.rate_limits`, `codex.response.metadata`, `responsesapi.websocket_timing`), khiến `protocol-bridge` (`ResponsesStreamParser._process_event`) phát cảnh báo giả `sse_unknown_event_type` (`WARNING` / `stream_drift` → badge vàng `⚠ Wire (1)` trên UI dù `HTTP 200` + `NH_WIRE_TRACE` `ok=true` + `83.27%` cache hit).
  2. Trong `nh-router`, cả `BridgeRecordCaptureHandler.emit` (`L3/log_event_pipeline`) và `emit_bridge_warnings` (`L3/bridge_diagnostics`) đều truyền bộ 3 `(code, field, attempt_no)` vào `dedupe_key`, làm mất phân biệt giữa nhiều loại `sse_unknown_event_type` khác nhau trong cùng một attempt (`request_attempts.warnings_count=3` trong khi `diagnostic_events` chỉ giữ 1 dòng → `warning_count=1`, `drift_count=1`).
- **Companion Fix (`<protocol-bridge>` `v1.0.0`):**
  - `src/protocol_bridge/stream_responses.py` (`625` LOC `<= 625`): khớp chính xác và bỏ qua im lặng (`return []`) `"codex.rate_limits"`, `"codex.response.metadata"`, `"responsesapi.websocket_timing"` cùng `"response.metadata"`, `"keepalive"`, `"heartbeat"`; giữ nguyên `59` events chuẩn và vẫn cảnh báo mọi sự kiện lạ khác; `pytest tests/ -q` `182/182` PASS, `mypy` `0` errors / `17` files, `mock_lab` `46/46` (`295/295`), `client_sim` `23/23` (`252/252`), `sync_official_docs.py` `43/43`, `check_repo_integrity.py` `12/12` PASS.
- **Backend `L3_protocol_bridge` (`0` thay đổi DDL/Schema, giữ nguyên Cache-Safe Priority #1 `AGENTS.md` §0.1):**
  - `L3_protocol_bridge/stream_precommit_shield` (`248L`): Bổ sung `"responsesapi.websocket_timing"` vào `_LIFECYCLE_EVENTS` để lá chắn tiền-byte giữ khung telemetry này an toàn cùng `codex.rate_limits` / `codex.response.metadata`.
  - `L3_protocol_bridge/log_event_codec` (`234L`): Thêm và xuất khẩu helper thuần `bridge_warning_dedupe_key(code, field, wire_shape, attempt_no) -> tuple[str, str, str, int | None]` trích bộ phân biệt chuẩn hóa từ `wire_shape` (`event_type` / `event` / `content_type` / `anomaly` / `unknown_keys`) thay vì so khớp thông điệp thô.
  - `L3_protocol_bridge/log_event_pipeline` (`239L`) & `L3_protocol_bridge/bridge_diagnostics` (`247L`): Dùng chung `bridge_warning_dedupe_key(...)` cho cả hai đường capture (`BridgeRecordCaptureHandler.emit` và `emit_bridge_warnings`) để bảo toàn các `sse_unknown_event_type` khác loại trên cùng attempt mà vẫn chống ghi trùng chéo.

### Tests & Docs
- **Regression Tests:** Bổ sung test tại `tests/atoms/test_L3_stream_precommit_shield.py` (`8/8`), `tests/atoms/test_L3_log_event_pipeline.py` (`6/6`), và `tests/atoms/test_L3_bridge_diagnostics.py` (`5/5`); toàn bộ cụm L3 liên quan (`32/32` gồm `test_L3_log_event_codec.py` `2/2` và `test_L3_stream_live_sse.py` `11/11`) PASS.
- **Docs & Version Sync:** Nâng SemVer `0.5.7 -> 0.5.8` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, rebuild `ui/dist/` (`UI_VERSION = "0.5.8"`, `0` thay đổi `ui/src/`), cập nhật `SPEC.md` (`SSE-TELEMETRY-DEDUPE-058`), `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, và `ATOM.md` của 4 atoms bị chạm (`stream_precommit_shield`, `log_event_codec`, `log_event_pipeline`, `bridge_diagnostics`). Các tài liệu khác trong `docs/` (CLI/UI/DDL/Turn Limit/Logging spec/Architecture) không cần sửa vì không thay đổi schema DB, hợp đồng REST/SSE, CLI `nhctl`, hay mã nguồn `ui/src/`.

## [0.5.7] - 2026-11-27

> Agent: **Antigravity** · Session Ref: `antigravity/20261127-1601`

### Fixed — Đóng Tất Định Streaming Iterator Khi Client Ngắt Kết Nối & Chống Nhiễm `ContextVar` (`req-084a8e10185e46e7b55304a3077f4586`)
- **Root Cause (`STREAM-CLOSE-057`, xác minh trên `req-084a8e10185e46e7b55304a3077f4586` `id=776` và 2 ca trước `id=365`, `id=564`):**
  - Khi client ngắt kết nối trong lúc Starlette `StreamingResponse.stream_response` đang treo tại `await send(...)` (càng dễ xảy ra do `@fastapi_app.middleware("http")` dùng `BaseHTTPMiddleware` với memory object stream không đệm `max_buffer_size=0`), Starlette hủy tác vụ mà **không gọi `body_iterator.aclose()`**. Cả `iter_proxy_sse` lẫn `iter_live_sse_stream` cùng socket upstream và slot semaphore bị treo tới tận lần Gen-2 GC (gây độ trễ ảo tới `628.95s` ở `id=776`), rồi GC chạy đồng thời hai finalizer gây `RuntimeError: aclose(): asynchronous generator is already running` trong `nh-router.log` và làm `iter_live_sse_stream` chạy `finally:` dưới `ContextVar` của tác vụ kích GC (rỗng `trace_id=""` + mất `NH_WIRE_TRACE` ở `id=776`, hoặc ghi đè sang `trace_id`/`RequestEventCollector` của request đồng thời ở `id=365`/`id=564`).
- **Backend `L3_protocol_bridge` (`0` thay đổi DDL/Schema, giữ nguyên Cache-Safe Priority #1 `AGENTS.md` §0.1):**
  - `L3_protocol_bridge/stream_live_sse` (`244L`): Chụp `(own_ctx, own_col, own_secs)` ngay khi vào `iter_live_sse_stream` (có fallback `LogCorrelationContext` + `RequestEventCollector` riêng nếu không có outer context), re-bind toàn bộ khối `finally:` (`if not pre_byte:`) bằng `bind_log_context(own_ctx, collector=own_col, active_secrets=own_secs)` và truyền tường minh `trace_id=own_ctx.trace_id` vào `_build_log_bundle` để không bao giờ rỗng `trace_id` hay nhiễm collector request khác.
  - `L3_protocol_bridge/stream_sse_consumer` (`239L`): Bảo vệ `_PrimedStreamIter.aclose()` kiểm tra `ag_running` và chỉ chặn `RuntimeError` chứa `"already running"` (các `RuntimeError` khác vẫn lan truyền; lặp lại `aclose()` luôn idempotent).
- **Backend `L4b_http` & `app/main.py`:**
  - `L4b_http/http_proxy_auth` (`120L`): Thêm và xuất khẩu `ClosingStreamingResponse(StreamingResponse)` bọc `stream_response` trong `try ... finally` với `anyio.CancelScope(shield=True)` để gọi tất định `await aclose()` / `close()` trên `body_iterator` (và `.close()` trên sync iterator gốc bị Starlette bọc bởi `iterate_in_threadpool`); giữ `iter_proxy_sse` tương thích ngược.
  - `L4b_http/http_proxy` (`118L`): Chuyển nhánh stream sang `ClosingStreamingResponse` truyền trực tiếp `res.stream_iter` (loại bỏ tầng async generator lồng `iter_proxy_sse`) hoặc `res.chunks` khi `None`.
  - `L4b_http/http_health_sse` (`113L`) & `L4b_http/http_logs_tags_export` (`119L`): Áp dụng `ClosingStreamingResponse` cho `GET /api/events` và `GET /api/logs/export` (DAG 1 chiều `B4` sạch).
  - `app/main.py` (`357L`): Thay `@fastapi_app.middleware("http")` (`BaseHTTPMiddleware`) bằng pure ASGI `_SecurityHeadersMiddleware` chèn `(b"x-content-type-options", b"nosniff")` trên `http.response.start` khi chưa có (case-insensitive) và cho scope phi-HTTP đi thẳng.

### Tests & Docs
- **Regression Tests:** Bổ sung test tại `tests/atoms/test_L3_stream_live_sse.py` (`11/11`), `tests/atoms/test_L3_stream_sse_consumer.py` (`8/8`), `tests/atoms/test_L4b_http_proxy_auth.py` (`5/5`), và `tests/integration/test_app_main.py` (`9/9`); toàn bộ L3 (`48/48`), L4b (`31/31`), `test_app_main.py` (`9/9`), `test_arch_guard.py` `B1–B9` (`9/9`), và `tests/test_design_spec.py` PASS.
- **Docs & Version Sync:** Nâng SemVer `0.5.6 -> 0.5.7` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, rebuild `ui/dist/` (`UI_VERSION = "0.5.7"`), cập nhật `SPEC.md` (`STREAM-CLOSE-057`), `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, và `ATOM.md` của 6 atoms bị chạm (`stream_live_sse`, `stream_sse_consumer`, `http_proxy_auth`, `http_proxy`, `http_health_sse`, `http_logs_tags_export`). Các tài liệu khác trong `docs/` (CLI/UI/DDL/Turn Limit/Logging spec/Architecture) không cần sửa vì không thay đổi schema DB, hợp đồng REST/SSE, CLI `nhctl`, hay giao diện `ui/src/`.

## [0.5.6] - 2026-11-27

> Agent: **Antigravity** · Session Ref: `fedc138d-b547-461e-891f-048a4263b436`

### Changed & Fixed — Bỏ Qua Lặng Lẽ Leg Tạm Dừng Khi Chạy Thật & Đánh Dấu `skipped` Trong Simulate
- **Backend `L2_domain` (`0` thay đổi DDL/Schema):**
  - `L2_domain/capability_and_gate` (`160L`): Bổ sung `PAUSED_GATE_REASONS` (`"Leg đang tắt trên dây này"`, `"Leg/Provider đang tạm dừng"`) và `is_paused_gate_reason(reason)` (giữ nguyên hợp đồng `GateResult` & `evaluate_leg_gate`).
  - `L2_domain/routing_candidate_picker` (`233L`): Phân biệt toàn chuỗi tạm dừng (`"Mọi leg trong chuỗi đều đang tạm dừng"`, gắn `all_paused: True` trên `NH_GATE_BLOCKED_ALL`) khỏi `"Mọi leg trong chuỗi đều hết lượt prompt"` và `"Mọi leg trong chuỗi đều bị cổng chặn"`.
  - `L2_domain/routing_selector` (`250L`): Trong `simulate()`, các leg tạm dừng/tắt trên dây (`is_paused_gate_reason(gate.reason)`) được ghi nhận `{"leg_id": lid, "result": "skipped", "reason": gate.reason}`, không gắn hook step thừa và không đưa vào `path_summary` / `path_full` để khớp thực tế.
- **Backend `L3_protocol_bridge`:**
  - `L3_protocol_bridge/upstream_http_executor` (`248L`): Trong `_run_route()`, bỏ qua lặng lẽ leg có `not cand.gate.allowed and is_paused_gate_reason(cand.gate.reason)` (không tạo `AttemptTrace(attempt_kind="gate_blocked")`, không ghi bảng `request_attempts`, không làm nhiễu `path_summary` và không kích hoạt oan bộ lọc `Có Failover`); vẫn trả `503 gate_blocked_all` với thông báo `"Mọi leg trong chuỗi đều đang tạm dừng"` nếu cả dây tạm dừng.
- **Frontend `ui/`:**
  - `ui/src/screens/screen-studio-dialogs.ts`: Tô dịu chữ các bước có `s.result === "skipped"` bằng token `--text-secondary` trong modal Mô phỏng định tuyến (`#studio-sim-dlg`).

### Tests & Docs
- **Backend & UI Tests:** Thêm/cập nhật test tại `tests/atoms/test_L2_capability_and_gate.py`, `test_L2_routing_candidate_picker.py`, `test_L2_routing_selector.py`, `test_L3_upstream_http_executor.py`, và `ui/src/__tests__/screens.test.ts` (`41/41` files · `179/179` Vitest PASS, `npm run build` PASS, `tests/test_design_spec.py` & `tests/atoms/test_arch_guard.py` PASS).
- Nâng SemVer `0.5.5 -> 0.5.6` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, rebuild `ui/dist/` (`UI_VERSION = "0.5.6"`), cập nhật `SPEC.md` (`SKIP-PAUSED-056`), `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, và `ATOM.md` của `capability_and_gate` & `routing_selector`.

## [0.5.5] - 2026-11-27

> Agent: **Antigravity** · Session Ref: `fedc138d-b547-461e-891f-048a4263b436`

### Fixed — Gom & Giới Hạn Chiều Cao Wire Trace Timeline Trong Modal Chi Tiết Request
- **`ui/src/screens/screen-logs-views.ts`:**
  - Thêm `WIRE_TIMELINE_COMPACT_THRESHOLD = 12` và helper thuần `aggregateWireTimeline()` để gom các chu kỳ sự kiện SSE lặp lại (như `response.reasoning_summary_part.added`, `response.reasoning_summary_text.delta`, `keepalive`) thành tổng số lần (`×N`) theo đúng thứ tự xuất hiện đầu tiên khi `timeline.length > 12`.
  - Khi danh sách được gom gọn (`primaryTimeline.length < rawTimeline.length`), giữ giao diện mặc định gọn nhẹ kèm khối `<details class="nh-wire-timeline-raw">` (`Gộp X loại · Xem chuỗi gốc (Y bước)`) để người dùng mở xem nguyên chuỗi thô khi cần.
- **`ui/src/styles/app.css`:**
  - Cập nhật `.nh-wire-stages` (`align-items: start`) để card dài không kéo giãn cột bên cạnh thành khoảng trống; giới hạn chiều cao `.nh-wire-timeline` (`max-height: 7.5rem; overflow-y: auto; overscroll-behavior: contain`) và `.nh-wire-timeline--raw` (`max-height: 10rem`); thêm `max-width: 100%; overflow-wrap: anywhere` cho `.nh-wire-chip` chống tràn ngang trên mobile (`390px`), chỉ sử dụng design tokens hiện hữu (`tokens.css`).

### Tests & Docs
- **`ui/src/__tests__/screens.test.ts`:** Thêm unit test cho `renderWireTracePanel` xác minh timeline ngắn (`<= 12`) giữ nguyên hiển thị không sinh `.nh-wire-timeline-raw` và timeline lặp dài (`24` bước) gom đúng tổng số lần + render chuỗi gốc trong `.nh-wire-timeline--raw` (`41/41` files · `178/178` Vitest PASS, `npm run build` PASS).
- Nâng SemVer `0.5.4 -> 0.5.5` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, rebuild `ui/dist/` (`UI_VERSION = "0.5.5"`), cập nhật `SPEC.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md` (không sửa `app/` ngoại trừ bump version nên `126/126` Micro-Atoms & `docs/backend/*` giữ nguyên).

## [0.5.4] - 2026-11-27

> Agent: **Antigravity** · Session Ref: `antigravity/20261127-1222`

### Added & Fixed — Cache-Safe Stream Resilience, Pre-Commit Heartbeat Drop & Telemetry Tap-Mode (`req-b4e7619ab38642dbb80f0534645cb835`)
- **Nguyên tắc Bất biến (`AGENTS.md` §0.1 & `skills/routing-studio-agent/SKILL.md` §1, §5) — Cache-Safe Là Ưu Tiên Số 1:**
  - Khóa quy chuẩn bám dính `(leg_id, cred_id)` để bảo toàn Prompt Cache (`78–99%` hit rate) và tính toàn vẹn `encrypted_content` của OpenAI Responses: **cấm** xoay hay hạ ưu tiên key sau `1–2` lỗi đơn lẻ, luôn ưu tiên `retry(1)` cùng key trước `next_key`/`next_leg`, và chỉ cô lập key khi lỗi hệ thống lặp lại (`>= 3` lần trong `900s`).
- **Backend `L2_domain` (Cache-Safe Adaptive Long-Stream Guard, `0` thay đổi DDL):**
  - `L2_domain/stream_health_guard` (`153L`): Giữ nguyên `DEFAULT_STREAM_BURST_THRESHOLD = 3` (Cache-Safe, không xoay key trên lỗi đơn lẻ), nới cửa sổ trượt `DEFAULT_STREAM_BURST_WINDOW_S = 180.0 -> 900.0` (15 phút, đủ hứng 3 luồng reasoning dài ~`288s` nối tiếp), thêm backoff lũy tiến `45s -> 90s -> 180s` (`DEFAULT_STREAM_BURST_MAX_COOLDOWN_S = 180.0`), và nâng cấp `record_mid_stream_success(..., duration_s=..., min_recovery_duration_s=60.0, recovery_successes=3)` để tool-call ngắn đơn lẻ không xóa trắng lịch sử rớt long-stream nhưng `3` `200 OK` liên tiếp (khi chưa cooldown) hoặc `1` luồng `>= 60s` vẫn phục hồi sạch bảo toàn Prompt Cache.
  - `L2_domain/routing_candidate_picker` (`225L`): Đồng bộ `_eligible_ignore_turn` với `get_mid_stream_cooldown_until` trong RAM để telemetry `NH_TURN_LIMIT_CRED_SKIPPED` nhất quán với `capability_and_gate`.
- **Backend `L3_protocol_bridge` & Companion `protocol-bridge`:**
  - `L3_protocol_bridge/stream_precommit_shield` (`248L`): Bổ sung `_HEARTBEAT_EVENTS` (`keepalive`, `heartbeat`) vào `_LIFECYCLE_EVENTS` và bỏ qua các frame nhịp tim / comment `:...` thuần túy khi `not self.committed` (không lưu `_buf`, không tiêu tốn trần `max_frames=16`/`max_bytes=4096`) để stream nhiều `keepalive` không xả sớm (trong khi vẫn giữ `event: ping` Anthropic trong `_buf` bảo toàn byte-exact Tap Mode `RC09`); nhận `duration_s` trong `finalize_post_byte_stream_outcome`.
  - `L3_protocol_bridge/stream_live_sse` (`246L`): Truyền thời lượng thực `duration_s = (ms / 1000.0)` khi `start_mono > 0` vào `finalize_post_byte_stream_outcome`.
  - `L3_protocol_bridge/wire_trace_recorder` (`246L`): Phân biệt rõ `stage4["kind"] = "stream_tap_passthrough"` (kèm `stream_started=True`, `frame_count`) trên luồng `tap_mode=True` đã bắt đầu gửi byte trước khi đứt thay vì gán nhãn `error_response`.
  - `<protocol-bridge>/src/protocol_bridge/stream_responses.py` (`648L`): Bỏ qua `keepalive` và `heartbeat` cùng nhánh `response.metadata` để triệt tiêu cảnh báo `sse_unknown_event_type` / `drift_count` giả.

### Tests & Docs
- **Backend `nh-router` & `protocol-bridge`:** Cập nhật/bổ sung regression tests tại `tests/atoms/test_L2_stream_health_guard.py` (`6/6`), `test_L2_routing_candidate_picker.py` (`8/8`), `test_L3_stream_precommit_shield.py` (`7/7`), `test_L3_wire_trace_recorder.py` (`5/5`), cùng `<protocol-bridge>\tests\test_openai_responses_sse_and_state.py` (`test_responses_stream_parser_ignores_keepalive_and_heartbeat_without_warning`).
- Nâng SemVer `0.5.3 -> 0.5.4` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, rebuild `ui/dist/` (`UI_VERSION = "0.5.4"`), cập nhật `SPEC.md` (`STREAM-054`), `README.md`, `AGENTS.md` (§0.1), `app/AGENTS.md`, `ui/AGENTS.md`, `skills/routing-studio-agent/SKILL.md`, và 5 file `ATOM.md` liên quan (`docs/backend/TURN-LIMIT-SPEC.md`, `LOGGING-SPEC.md`, `docs/design/*`, `docs/guides/*` giữ nguyên vì không đổi DDL, `22` routing tools hay design tokens).

## [0.5.3] - 2026-11-27

> Agent: **Antigravity** · Session Ref: `antigravity/20261127-1116`

### Added & Fixed — Pre-Commit SSE Shield, Phân Loại Lỗi Upstream Relay Pool & Bảo Vệ Thích Ứng Giữa Luồng (`req-f5463ebf87284c3eb281e0cd195c5406`)
- **Backend `L2_domain` (`1` Micro-Atom mới `#125` + cập nhật `3` atoms hiện hữu, `0` thay đổi DDL/Schema):**
  - `L2_domain/stream_health_guard` *(Atom #125, `123L`, `Tx: none`)*: Bổ sung `is_upstream_relay_pool_error(body_text)` nhận diện lỗi pool/relay upstream (như `"this account only supports Chat Completions"`, `"unable to forward upstream stream"`, `"our servers are currently overloaded"`, `"upstream request failed"`, `"encrypted content ... could not be verified"`) và bộ theo dõi cửa sổ trượt trong RAM an toàn đa luồng (`4096` mục, `DEFAULT_STREAM_BURST_WINDOW_S = 180.0`, `DEFAULT_STREAM_BURST_THRESHOLD = 3`, `DEFAULT_STREAM_BURST_COOLDOWN_S = 45.0`: `record_mid_stream_failure`, `record_mid_stream_success`, `get_mid_stream_cooldown_until`, `clear_stream_health_state`).
  - `L2_domain/error_script_classifier` (`235L`): Trong `classify_upstream_failure(...)`, kiểm tra `is_upstream_relay_pool_error(body_text)` sau nhánh auth/429/turn_limit và trước nhánh client `400..499` để ánh xạ sang **`5xx`** (`upstream_relay_error`, `is_client_4xx=False`, cho phép `retry -> next_leg` theo preset `standard`) mà không phân loại nhầm lỗi `4xx` thật từ client.
  - `L2_domain/capability_and_gate` (`152L`) & `L2_domain/routing_overlay_view` (`244L`): Hợp nhất `eff_cd = max(db_cd, get_mid_stream_cooldown_until(...))` trong `has_usable_credential` và `iter_usable_credentials` để bỏ qua key đang gặp chuỗi đứt luồng (45s adaptive cooldown) sang key dự phòng / leg kế tiếp, vẫn giữ nguyên sắp xếp short-cooldown `<= 15s`.
- **Backend `L3_protocol_bridge` (`1` Micro-Atom mới `#126` + cập nhật `4` atoms hiện hữu → `126/126` `APPROVED`):**
  - `L3_protocol_bridge/stream_precommit_shield` *(Atom #126, `247L`, `Tx: owner`)*:
    - `PreCommitSseShield(max_frames=16, max_bytes=4096)` & `is_holdable_sse_chunk`: Giữ tạm các frame lifecycle chưa có nội dung thực trên cả 4 giao thức (`openai_responses`, `openai`, `anthropic`, `gemini_v1beta`, cả `tap_mode=True/False` gồm `codex.rate_limits`/`codex.response.metadata`), delta rỗng/khoảng trắng, và delta văn bản mở đầu bằng JSON lỗi (`{"error"` / `{"code"`) trước khi commit HTTP `200` ra client; xả ngay khi thấy nội dung/reasoning/tool call thực đầu tiên hoặc chạm ngưỡng, xả nguyên vẹn khi EOF sạch, và hủy sạch khi gặp `response.failed`/`error`/ngắt kết nối pre-byte để kích hoạt `StreamPreByteFailure` failover (vd `XING-1 -> FAN-1`) mà không làm rò JSON lỗi sang client.
    - `finalize_post_byte_stream_outcome(...)`: Trên stream `stream_ok=True` gọi `persist_credential_success`, `note_turn_success` và `record_mid_stream_success`; trên `aborted=True` trả `499` không phạt key; trên đứt giữa luồng sau khi đã commit chạy reactive turn-limit, `record_cred_failure` + `step_error_script` (`custom_rules`/`stream_error`, `force_stop=False`) + `persist_script_mutations` (không retry luồng đã commit), ghi `record_mid_stream_failure` (phát sự kiện chẩn đoán `NH_STREAM_BURST_COOLDOWN` `WARNING` / `category="stream_health"` khi vượt ngưỡng), và trả về `(script_action, error_code, error_wire_shape, final_status)`.
  - `L3_protocol_bridge/stream_live_sse` (`246L`), `L3_protocol_bridge/stream_sse_consumer` (`234L`), `L3_protocol_bridge/wire_trace_recorder` (`244L`), `L3_protocol_bridge/upstream_stream_outcome` (`247L`): Đấu nối `PreCommitSseShield` + `finalize_post_byte_stream_outcome`, truyền `script_action`, `error_code`, `error_wire_shape` vào `merge_live_attempt_traces`, gắn `stage3["error_wire_shape"]` trong `NH_WIRE_TRACE`, và điền `_SseTerminalError.code` từ `terminal_error["code"|"type"]`.
- **Companion fix trong `protocol-bridge` (`<protocol-bridge>`, `v1.0.0`):**
  - `src/protocol_bridge/openai_responses.py` (`649L`) & `src/protocol_bridge/types.py`: Bảo toàn trường `"include"` của OpenAI Responses (như `["reasoning.encrypted_content"]`) xuyên suốt `request_to_ir -> ir_to_request` khi chạy đường non-zero-copy (vd aliasing reserved tools), khử trùng lặp giữ thứ tự, không đột biến input và không rò sang giao thức khác (`177/177` pytest + `46/46` `mock_lab` + `23/23` `client_sim` PASS).

### Tests & Docs
- **Backend `L2` (`37 passed, 1 deselected`):** `tests/atoms/test_L2_stream_health_guard.py` (`5/5`), `test_L2_error_script_classifier.py` (`6/6`), `test_L2_capability_and_gate.py` (`12/12`), `test_L2_routing_overlay_view.py` (`5/5`), `test_arch_guard.py -k "not test_b10_ui_untouched"` (`9/9`).
- **Backend `L3` (`84 passed, 1 deselected`):** Thêm `tests/atoms/test_L3_stream_precommit_shield.py` (`5/5`, phủ `id=479`/`id=376` pre-byte shield `tap_mode=True/False`, healthy stream flush + empty EOF, post-byte `custom_rules` + `stage3.error_wire_shape` + `NH_STREAM_BURST_COOLDOWN`, và full `bridge_proxy_request` E2E failover `XING-1 -> FAN-1`) cùng `test_L3_stream_live_sse`, `test_L3_stream_sse_consumer`, `test_L3_wire_trace_recorder`, `test_L3_upstream_stream_outcome`, `test_L3_stream_and_response_bridge`, `test_L3_upstream_http_executor`, `test_arch_guard.py`.
- Nâng SemVer `0.5.2 → 0.5.3` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, build lại `ui/dist/` (`UI_VERSION = "0.5.3"`), cập nhật `SPEC.md` (`STREAM-053`), `README.md`, `AGENTS.md`, `app/AGENTS.md` (`126/126` atoms `APPROVED`), `ui/AGENTS.md`. Các tài liệu `docs/backend/TURN-LIMIT-SPEC.md`, `docs/backend/LOGGING-SPEC.md`, `docs/design/*`, `docs/guides/*`, `skills/routing-studio-agent/SKILL.md` giữ nguyên vì không đổi DDL, `22` routing studio tools hay design tokens.

## [0.5.2] - 2026-11-27

> Agent: **Antigravity (Gemini 4 Neon High · Swarm)** · Session Ref: `fedc138d-b547-461e-891f-048a4263b436`

### Changed — Thiết Kế Lại Toàn Bộ Bảng Logs & Dashboard Sang Chuẩn 1 Dòng Cô Đọng (Single-Line Dense Rows)
- **Web UI (`ui/src/` & `ui/dist/` — `41/41` files · `177/177` Vitest PASS, đo thực tế trên Playwright Chromium `1440×900` & `1280×800`):**
  - `ui/src/lib/format-vi.ts`: Bổ sung bộ định dạng gọn `formatCompactDateTime`, `formatCompactShortDateTime`, và `formatDurationCompact` (rút gọn thời gian chờ lớn dạng `1h04m` / `45.2s` / `320ms`, đầy đủ chi tiết trong `title` tooltip).
  - `ui/src/screens/screen-dashboard.ts` & `ui/src/styles/app.css`: Chuẩn hóa toàn bộ 3 danh sách Hoạt động trực tiếp (`REQUEST MỚI NHẤT`, `LƯỢT PROMPT MỚI NHẤT`, `SESSION MỚI NHẤT`) sang đúng **1 dòng duy nhất (`30.0px`/dòng)** với `white-space: nowrap`, ghép gọn `Client + #sess` (col 3) và `Đường đi + .nh-lim-pill--micro` (col 4), hiển thị chỉ báo failover nhỏ `▲N` mà không làm tràn ngang (`0px` page overflow).
  - `ui/src/screens/screen-logs.ts`, `ui/src/screens/screen-logs-sessions.ts`, `ui/src/components/logs/turn-row/nh-turn-row.ts` (`210L`, Light DOM) & `ui/src/styles/app.css`: Chuyển toàn bộ bảng **`Theo Request`** (`34.5–35.0px`/dòng), **`Theo Lượt prompt`** (`34.0px`/dòng, request con mở rộng `28.8px`/dòng), và **`Theo Session`** (`34.0px`/dòng, lượt con mở rộng `34.0px`/dòng) sang bố cục **1 dòng đồng nhất** trong khung danh sách cô đọng, thay nút văn bản `"Lọc request →"` bằng nút biểu tượng lọc gọn, và khóa tràn ngang trên desktop lẫn mobile `390px`.

### Tests & Docs
- **Frontend & Browser QA:** `npx vitest run` (**`41/41` files · `177/177` tests PASS**, `0` Lit warnings), `tsc && vite build` → `ui/dist/` nhúng `UI_VERSION = "0.5.2"`, kiểm chứng trực tiếp bằng Headless Playwright Chromium (`1440×900`, `1280×800`, `390×844`: `0` console/page errors, chiều cao từng hàng `28.8–35.0px <= 42px`).
- Nâng SemVer `0.5.1 → 0.5.2` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`. Các tài liệu backend (`TURN-LIMIT-SPEC.md`, `LOGGING-SPEC.md`, `skills/routing-studio-agent/SKILL.md`, `docs/guides/*`) và `124/124` backend atoms giữ nguyên vì phiên bản này thuần tối ưu hiển thị UI 1 dòng (không đổi API/CLI/schema).

## [0.5.1] - 2026-11-27

> Agent: **Antigravity (Gemini 4 Neon High · Swarm)** · Session Ref: `fedc138d-b547-461e-891f-048a4263b436`

### Added — Hiển Thị Tiến Độ Giới Hạn Lượt 3 Cấp (`limit_usage`), Định Danh `session_id` & Bảng Theo Dõi Phiên (`Sessions`)
- **Backend Core (`5` Micro-Atoms mới → `124/124` `APPROVED`, `0` thay đổi DDL/Schema):**
  - `L1_persistence/repo_logs_limit_index` *(Atom #120, `181L`, `Tx: participant`)* & `L1_persistence/repo_logs_limit_usage` *(Atom #121, `162L`, `Tx: participant`)*: Nạp quy tắc giới hạn 3 cấp (`providers`, `legs`, `leg_credentials`) và tính toán theo lô không N+1 (`idx_logs_turn` + `bisect_right` O(log M)) trường `limit_usage: [{level, scope, target_id, target_label, used, allow, max, exceeded}]` cho cả dữ liệu mới lẫn lịch sử SQLite `request_logs`. Fast-path `0` truy vấn `request_logs` khi không có ngưỡng nào được cấu hình; đếm lũy kế đúng chuẩn `TURN-LIMIT-SPEC.md` (chỉ `2xx` tăng `used`, tôn trọng `turn_source != "fallback"` cho `turn` scope và `session_source != "fallback"` cho `session` scope kể cả khi `turn_source == "fallback"`, đánh dấu `exceeded` chính xác cấp reactive `provider → leg → credential` khi chạm trần sớm mà chưa đạt `allow`, sắp xếp chặt nhất trước).
  - `L1_persistence/repo_logs_sessions` *(Atom #122, `235L`, `Tx: participant`)*: Tổng hợp nhật ký theo phiên (`query_session_logs` lọc `r.session_id != ''`, hỗ trợ đủ bộ lọc hợp nhất, `session_scope=requests|sessions`, `HAVING`, `sort_by=turn_count|...`, `summary` gồm `total_sessions`/`total_turns`/`total_requests`/`total_cost_vnd`/`avg_cache_pct`/`avg_cost_per_session_vnd` và `limit_usage`), truy vấn drill-down lượt prompt theo phiên (`query_session_turns`), và xuất luồng `iter_export_session_batches`.
  - `L4a_cli/cli_logs_sessions` *(Atom #123, `100L`, `Tx: owner`)*: Bổ sung lệnh CLI `nhctl logs sessions --json` và `nhctl logs session-turns <session_id> --json`.
  - `L4b_http/http_logs_sessions` *(Atom #124, `79L`, `Tx: none`)*: Bổ sung endpoint `GET /api/logs/sessions` và `GET /api/logs/sessions/{session_id}/turns` (lọc bỏ trùng `session_id` query param).
- **Backend Wiring (`6` atoms hiện hữu):**
  - `L1_persistence/repo_logs_query` (`145L`), `L1_persistence/repo_logs_export_facets` (`248L`), `L1_persistence/repo_logs_metrics` (`243L`), `L4a_cli/cli_logs_ask` (`248L`), `L4b_http/http_logs_dashboard` (`116L`), `L4b_http/http_logs_tags_export` (`119L`): Gắn `limit_usage` lên `/api/logs/requests`, `/api/logs/requests/{id}`, `/api/logs/turns`, `/api/logs/turns/{sid}/{tid}/requests`, `/api/dashboard/metrics` (`live_activity.requests[]` kèm thêm `session_id`/`turn_id`/`provider_id`/`leg_id`, `live_activity.turns[]`, và mảng mới `live_activity.sessions[]` top 5), hỗ trợ xuất luồng `GET /api/logs/export?view=sessions` và `nhctl logs export --view sessions`.
- **Frontend Web UI (`ui/src/` & `ui/dist/` — `41/41` files · `177/177` Vitest PASS):**
  - `ui/src/lib/limit-usage.ts`: Helper gọn nhẹ hiển thị `.nh-lim-pill` (nén thông minh `sess 5/105` khi `allow === max`, `turn 5/18 (20)` khi `allow < max`, hậu tố `+N` khi nhiều cấp cùng hiệu lực, thanh tiến độ inset `2px` đổi màu theo ngưỡng `<70%` / `70–99%` / `>=100%` hoặc `exceeded`, tooltip chi tiết mọi cấp, `shortSessionId`, thẻ `.nh-lim-card` cho hộp thoại chi tiết).
  - `ui/src/screens/screen-dashboard.ts` & `ui/src/styles/app.css`: Bố cục Hoạt động trực tiếp 2 tầng (trên: bảng `REQUEST MỚI NHẤT` full-width 12 cột không thêm cột mới — ghép `.nh-sess-micro` ở cột Client & `.nh-lim-pill--micro` ở cột Đường đi; dưới: lưới 2 cột `LƯỢT PROMPT MỚI NHẤT` | `SESSION MỚI NHẤT` xếp chồng ở `<= 960px`, bấm dòng Session nhảy thẳng sang Logs `Theo Session`).
  - `ui/src/screens/screen-logs-sessions.ts`, `screen-logs.ts`, `screen-logs-state.ts`, `screen-logs-views.ts`, `nh-turn-row.ts` (`244L` Light DOM), `nh-logs-filter-bar*`, `toast-bus.ts`, `main.ts`: Bổ sung tab **`Theo Session`** cạnh `Theo Lượt prompt` (đồng bộ URL hash `#logs?view=sessions`, `sessionStorage`, `LIVE/Tạm dừng` SSE, Export `view=sessions`, tự động chuẩn hóa `sortBy` khi chuyển chế độ xem, mở rộng lồng cấp `Session → Turns → Requests`), hiển thị chip `session_id` bấm lọc nhanh và `.nh-lim-pill` trên cả Request/Turn/Child-Request, kèm thẻ phân rã Giới hạn lượt trong Request Detail.

### Tests & Docs
- **Backend:** Bổ sung 5 bộ test mới [`tests/atoms/test_L1_repo_logs_limit_index.py`](tests/atoms/test_L1_repo_logs_limit_index.py) (`1/1`), [`tests/atoms/test_L1_repo_logs_limit_usage.py`](tests/atoms/test_L1_repo_logs_limit_usage.py) (`5/5`), [`tests/atoms/test_L1_repo_logs_sessions.py`](tests/atoms/test_L1_repo_logs_sessions.py) (`3/3`), [`tests/atoms/test_L4a_cli_logs_sessions.py`](tests/atoms/test_L4a_cli_logs_sessions.py) (`2/2`), [`tests/atoms/test_L4b_http_logs_sessions.py`](tests/atoms/test_L4b_http_logs_sessions.py) (`2/2`) → **`63/63` targeted pytest PASS** (gồm `test_arch_guard.py` `B1–B9` & `test_turn_limit_e2e.py`, `0` skipped), `nhctl --json map` **`124/124` `APPROVED`**.
- **Frontend:** Bổ sung [`ui/src/__tests__/limit-usage-sessions.test.ts`](ui/src/__tests__/limit-usage-sessions.test.ts) và cập nhật `nh-logs-filter-bar.test.ts` → **`41/41` files · `177/177` Vitest PASS** (`0` Lit warnings, `tsc && vite build` → `ui/dist/` nhúng `UI_VERSION = "0.5.1"`).
- Nâng SemVer `0.5.0 → 0.5.1` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, `docs/backend/TURN-LIMIT-SPEC.md`, `docs/backend/LOGGING-SPEC.md`. Các tài liệu `docs/design/UI-SPEC.md`, `docs/design/COMPONENTS.md`, `docs/guides/*`, `skills/routing-studio-agent/SKILL.md` giữ nguyên vì không đổi `22` routing studio tools hay bảng design tokens WCAG.

## [0.5.0] - 2026-11-27

> Agent: **Antigravity** · Session Ref: `20261127-0735`

### Added — Đại tu Hệ thống Lọc Logs Xuyên Suốt Backend, CLI (`nhctl`) & Web UI (Tier 1 + Tier 2 + Tier 3)
- **Backend Core (`L0`, `L1`, `L3` — thêm 2 Micro-Atoms mới → `119/119` `APPROVED`, 0 `ALTER TABLE`):**
  - `L0_foundation/log_correlation`: Bổ sung `parse_time_bound()` và nâng cấp `parse_utc_timestamp()` hỗ trợ thống nhất epoch, ISO-8601 UTC và relative duration `^\d+(s|m|h|d|w)$` (`15m`, `1h`, `6h`, `24h`, `7d`, `30d`, `60d`).
  - `L1_persistence/logs_filter_spec` *(Atom #116, `Tx: none`)*: Định nghĩa bộ phân tích & sinh SQL parameterized `WHERE`/`ORDER BY`/`HAVING` dùng chung — hỗ trợ multi-select CSV, loại trừ (`exclude_*`), lọc thực thể/giao thức/phiên bản (`provider_id`, `model_id`, `template_id`, `session_id`, `turn_id`, `key_fingerprint`, `src_proto`, `dst_proto`/`protocol`, `config_version`, `status_code` gồm dải `2xx`/`4xx`/`5xx`), 7 cờ triage đặc thù (`has_failover`, `has_drift`, `has_warnings`, `has_turn_limit`, `has_rc11_recovery`, `protocol_bridged`, `exclude_disconnected`), lọc attempt (`attempt_kind`, `gate_reason`, `script_action`, `error_code`), ngưỡng số (`min/max_latency_ms`, `min/max_cost_vnd`, `min/max_tokens`), sắp xếp whitelist (`sort_by`, `sort_dir`), và bỏ cột chết `user_prompt` khỏi `q` để thay bằng `16` cột metadata thực tế.
  - `L1_persistence/repo_logs_export_facets` *(Atom #117, `Tx: participant`)*: Triển khai `query_log_facets()` (tính số đếm đa chiều & `counters`, tính `outcomes` bỏ qua chính filter `outcome`), `iter_export_logs()` (keyset streaming O(N) thay thế phân trang O(N²) cũ cho cả 4 view `requests|turns|diagnostics|system` & 3 định dạng `jsonl|csv|json`), và `query_turn_requests()` có lọc nội bộ.
  - `L1_persistence/repo_logs_query` & `L1_persistence/repo_logs_diagnostics`: Tích hợp `logs_filter_spec`, thêm cờ `include_summary=false` bỏ qua truy vấn `p95` khi lật trang, hỗ trợ `turn_scope=turns|requests` + `HAVING` (`min_turn_requests`, `min_turn_cost_vnd`), mở rộng `q` + `provider_id`/`client_id`/`session_id`/`turn_id` cho `diagnostic_events` và `q` cho `system_events`.
  - `L1_persistence/schema_logging_ddl`: Bổ sung `5` chỉ mục chọn lọc / partial indexes (`idx_logs_drift_ts`, `idx_logs_warn_ts`, `idx_attempts_leg_log`, `idx_diag_code_ts`, `idx_tags_type_tag` → tổng `30` indexes idempotent, giảm write overhead SQLite WAL).
  - `L3_protocol_bridge/stream_log_flusher` & `L1_persistence/sqlite_log_writer`: Làm giàu payload SSE `request_logged` với đủ `20` trường metadata Zero-Content để FE lọc sự kiện trực tiếp phía client.
- **Backend HTTP & CLI (`L4a_cli`, `L4b_http` — thêm 2 Micro-Atoms mới):**
  - `L4b_http/http_logs_filter_params` *(Atom #118, `Tx: none`)* & `L4a_cli/cli_logs_filters` *(Atom #119, `Tx: none`)*: Gom parser & cờ lọc dùng chung (hỗ trợ `since`/`until` cùng alias tương thích ngược `since_ts`/`until_ts`).
  - `L4b_http/http_logs_dashboard`, `http_logs_tags_export`, `http_logs_diagnostics`: Thêm `GET /api/logs/facets`, nâng cấp `GET /api/logs/export` sang `StreamingResponse` (4 view × 3 định dạng), nối đầy đủ tham số cho `/api/logs/requests`, `/api/logs/turns`, `/api/logs/turns/{sid}/{tid}/requests`, đóng kín parity cho `/api/logs/diagnostics`, `/api/logs/system`, `/api/logs/requests/{id}/diagnostics` (`limit`).
  - `L4a_cli/cli_logs_ask` & `cli_logs_diagnostics`: Thêm `nhctl logs facets --json` và `nhctl logs turn-requests <session_id> <turn_id> --json`; chuẩn hóa `--event-code` (giữ `--code` làm alias), `--severity`, `--source`, `--leg-id`, `--provider-id`, `--client-id`, `--session-id`, `--turn-id`, `--q`, `--since`/`--until` (nhận relative duration), và `--limit`/`--compact`/`--full` trên `nhctl logs trace`.
- **Frontend Web UI (`ui/src/` & `ui/dist/` — `31/31` components `APPROVED`, `40/40` files · `171/171` Vitest PASS):**
  - Component Light DOM mới `ui/src/components/logs/filter-bar/` (`<nh-logs-filter-bar>`, tách biệt khỏi `<nh-quick-filter>`): thanh mốc thời gian `1H · 24H · 7N · 30N · 60N · Tất cả` + date-range 2 đầu `since`/`until`, 6 Triage presets tích hợp (+ lưu/xóa preset `localStorage`), tìm kiếm `q` debounce `250ms` + phím tắt `/`, outcome multi-select kèm live facet counts từ `/api/logs/facets`, 7 nút gạt triage, dải **Active Filter Pills** kèm nút `Đặt lại tất cả` cố định (vá triệt để *Silent Filter Trap*), và khối `"Bộ lọc nâng cao"` có badge số bộ lọc đang bật.
  - `ui/src/screens/screen-logs.ts` (tách thêm `screen-logs-state.ts`, `screen-logs-views.ts`), `ui/src/api/client.ts` (`AbortSignal`), `ui/src/components/logs/{tag-chip,path-cell}` & `ui/src/components/common/table`: mở rộng 4 chế độ xem (`Theo Request`, `Theo Lượt prompt`, `Chẩn đoán`, `Hệ thống`), giữ bảng cũ kèm `.nh-logs-busy-bar` (không nháy skeleton), `include_summary=false` khi lật trang, đồng bộ URL hash (`#logs?...`) + `sessionStorage`, nút `LIVE / Tạm dừng` + throttle SSE `1.5s` + khớp SSE phía client, Export popover `JSONL` / `CSV` / `JSON` cho cả 4 chế độ, sắp xếp phía server, `.rowKey="request_id"`, highlight hàng `final_error`, sticky header + cột đầu trên mobile, click-to-filter tức thì kèm toast `Hoàn tác`, và phím tắt `/` · `Esc` · `↑/↓`.
  - Cross-screen Deep-Links: cập nhật `ui/src/main.ts` (`hashchange` + full filter forwarding), bổ sung nút `"Xem Logs"` trên `screen-clients.ts`, `screen-providers.ts`, `screen-studio.ts`, và 5 lệnh lọc nhanh Logs trong `⌘K` (`nh-command-palette`).

### Tests & Docs
- **Backend:** Bổ sung unit tests mới [`tests/atoms/test_L1_logs_filter_spec.py`](tests/atoms/test_L1_logs_filter_spec.py) (`5/5`), [`tests/atoms/test_L1_repo_logs_export_facets.py`](tests/atoms/test_L1_repo_logs_export_facets.py) (`5/5`), [`tests/atoms/test_L4a_cli_logs_filters.py`](tests/atoms/test_L4a_cli_logs_filters.py) (`4/4`), [`tests/atoms/test_L4b_http_logs_filter_params.py`](tests/atoms/test_L4b_http_logs_filter_params.py) (`5/5`) và mở rộng các test `L0`/`L1`/`L3`/`L4a`/`L4b` hiện hữu (`58/58` Core + `45/45` HTTP/CLI + `B1–B9` `test_arch_guard.py` PASS, `nhctl --json map` `119/119` `APPROVED`).
- **Frontend:** Bổ sung [`ui/src/__tests__/nh-logs-filter-bar.test.ts`](ui/src/__tests__/nh-logs-filter-bar.test.ts) (`4/4`) và cập nhật `nh-tag-chip.test.ts`, `nh-path-cell.test.ts` (**`40/40` files · `171/171` Vitest PASS**, `0` Lit warnings, `tsc && vite build` → `ui/dist/` nhúng `UI_VERSION = "0.5.0"`).
- Nâng SemVer `0.4.16 → 0.5.0` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, `docs/backend/LOGGING-SPEC.md` và `ATOM.md` các atom liên quan. Các tài liệu `docs/design/UI-SPEC.md`, `docs/design/COMPONENTS.md`, `docs/guides/*`, `skills/routing-studio-agent/SKILL.md` giữ nguyên (không đổi `22` routing studio tools hay design tokens WCAG).

## [0.4.16] - 2026-11-26

> Agent: **Antigravity** · Session Ref: `antigravity/68e6112c-a19d`

### Added
- **Bật / Tắt Leg Riêng Theo Từng Dây (Per-Chain Leg Enable/Disable Toggle — không cần gỡ leg ra khỏi dây):**
  - **Backend (`12` atoms across `L1_persistence`, `L2_domain`, `L4a_cli`):**
    - `L1_persistence/repo_template_chains` & `L1_persistence/snapshot_records`: Lưu/đọc cờ `enabled: false` trên từng node `"leg"` trong `template_items.config_json` (`{"enabled": false}` khi tắt; lược bỏ khi bật mặc định để tương thích ngược 100%).
    - `L2_domain/chain_expander`, `L2_domain/capability_and_gate`, `L2_domain/routing_overlay_view`, `L2_domain/routing_candidate_picker`, `L2_domain/routing_selector`: Truyền `ExpandedChainStep.enabled` → `CandidateLegDecision.chain_enabled` → `evaluate_leg_gate(..., chain_enabled=...)`; bỏ qua leg tắt trên dây với lý do `"Leg đang tắt trên dây này"` ở cả live proxy lẫn `simulate()` (trước kiểm tra toàn cục/turn limit, không làm ảnh hưởng dây khác dùng chung leg).
    - `L2_domain/draft_ops_chains`, `L2_domain/draft_ops_legs`, `L2_domain/draft_diff_engine`, `L2_domain/draft_validator`: Hỗ trợ `set_attribute(..., template_id=..., leg_id=..., attr="enabled", value=bool)`, giữ nguyên `enabled: false` khi `move_leg`, hiển thị `(tắt)` + cảnh báo destructive trong diff, cảnh báo khi toàn bộ leg trên dây đang tắt (vẫn cho phép lưu/commit & undo khôi phục `templates[].items`).
    - `L4a_cli/cli_routing_draft`: Bổ sung cờ tùy chọn `--template` / `--template-id` cho `nhctl draft leg attr`.
  - **Frontend (`ui/src/` & `ui/dist/`):**
    - `ui/src/components/studio/leg-card/` (`nh-leg-card.ts`, `nh-leg-card.styles.ts`, `spec.md`): Thêm công tắc `<input type="checkbox" role="switch">` ngay trên thẻ leg (chặn lan click/drag, vùng chạm 44×44 trên `pointer: coarse`, hỗ trợ `prefers-reduced-motion` và `forced-colors`), trạng thái `chain-disabled` (viền nét đứt, nhãn `"đã tắt trên dây này — bị bỏ qua"`), khóa công tắc (`toggle-disabled`) khi leg đã tắt toàn hệ thống, và cập nhật menu `⋮` (`"Tạm tắt trên dây này"` / `"Bật lại trên dây này"`).
    - `ui/src/screens/screen-studio.ts`, `ui/src/screens/screen-studio-chain.ts`, `ui/src/screens/screen-clients.ts`, `ui/src/lib/draft-store.ts`, `ui/src/showcase/stages-studio-providers.ts`: Đấu nối công tắc thẻ & Inspector 2 tầng (`"Bật leg trên dây \"<name>\""` + `"Cho phép tham gia định tuyến"` toàn hệ thống), hiển thị `(N tắt)` trên đầu lane, giữ nguyên `enabled: false` khi kéo thả/di chuyển leg, gắn badge `Đã tắt` trong Sub-chain Inspector, và cập nhật `expandTemplateLegIds(..., { onlyEnabled: true })` cho `analyzeClientSlotGate`.

### Tests & Docs
- Bổ sung unit tests hồi quy backend tại `tests/atoms/test_L1_repo_template_chains.py`, `test_L1_snapshot_records.py`, `test_L2_chain_expander.py`, `test_L2_capability_and_gate.py`, `test_L2_draft_ops_legs.py`, `test_L2_draft_diff_engine.py`, `test_L2_draft_validator.py`, `test_L2_routing_candidate_picker.py`, `test_L2_routing_selector.py`, `test_L4a_cli_routing_draft.py` và UI Vitest tại `ui/src/__tests__/nh-leg-card.test.ts`, `ui/src/__tests__/m5-features.test.ts` (`39/39` files · `165/165` Vitest PASS, `npm run build` → `ui/dist/` nhúng `UI_VERSION = "0.4.16"`).
- Nâng SemVer `0.4.15 → 0.4.16` đồng bộ trên toàn bộ nguồn sự thật (`app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, `skills/routing-studio-agent/SKILL.md`, `ui/src/components/studio/leg-card/spec.md`, và 12 `ATOM.md`). Các tài liệu `docs/guides/*`, `docs/design/COMPONENTS.md` giữ nguyên vì không đổi cấu trúc bảng SQLite hay hợp đồng endpoint REST.

## [0.4.15] - 2026-11-26

> Agent: **Antigravity** · Session Ref: `antigravity/534ee9e4-a79c`

### Fixed
- **Backend — Hardening Kịch bản lỗi tùy chỉnh (`custom_rules`), Meta Persistence, Streak & CLI/HTTP Parity (`11` atoms):**
  - `L2_domain/error_script_custom_rules` (`249L`), `L2_domain/error_script_rules` (`248L`): Chống ReDoS nested quantifier (`re:...`), sửa `merge_error_script_meta` không hồi sinh `custom_rules` / `auto_lock_keys: False` đã xóa khi thay thế đủ `6/7` lớp lõi, đồng thời bảo toàn meta khi gọi `normalize_error_script(None|list, base_script=...)`.
  - `L2_domain/error_script_engine` (`207L`): Bỏ qua `custom_rules` khi `ssrf_blocked`, `turn_limit` hoặc Subscription `provider_quota_exhausted` (giữ `provider_quota_until`), và ánh xạ `mark_key_dead` trên OAuth sang `reauth_required`.
  - `L2_domain/error_script_classifier` (`226L`): Thêm `refresh: bool = True` cho `persist_credential_success` để tự gọi `refresh_snapshot_from_db(db_path, force=True)` khi mở khóa cooldown hết hạn.
  - `L1_persistence/snapshot_records` (`207L`): Đổi kiểu `SnapshotLeg.error_script` sang `Mapping[str, Any]` cho phép lưu meta `auto_lock_keys`/`custom_rules`.
  - `L4a_cli/cli_catalog_validation` (`66L`) & `L4b_http/http_catalog_validation` (`97L`): Chuẩn hóa mapping `6/7` lớp (kể cả `custom_rules` chuỗi/YAML) ngay cả khi không truyền `error_script_preset`.
  - `L3_protocol_bridge/upstream_stream_outcome` (`242L`): Bỏ qua `record_cred_failure` với `ssrf_blocked`, `turn_limit`, `client_not_allowed`, `provider_quota_exhausted` và client `4xx` không khớp `custom_rules`; phát sự kiện `NH_ES_CUSTOM_RULE_MATCHED` khi khớp rule tùy chỉnh.
  - `L4b_http/http_catalog_keys` (`116L`) & `L4a_cli/cli_catalog_legs_keys` (`241L`): Reset failure streak (`reset_cred_failures`) khi kích hoạt lại hoặc probe OK; đạt parity `_try_cli_reactivate_after_probe` (chống race `disabled`, xóa `last_error` không tăng `entity_revision`, gọi `notify_daemon_reload()`).
  - `L2_domain/routing_selector` (`249L`): Simulator theo dõi `consecutive_failures` theo credential và truyền `response_headers` cho `Retry-After`.
- **Frontend — Hardening `<nh-error-script-dialog>`, `screen-studio.ts` & `screen-providers.ts` (`8` files):**
  - `ui/src/components/studio/error-script-dialog/` (`index.ts`, `nh-error-script-dialog.types.ts`, `nh-error-script-dialog.custom.ts`, `nh-error-script-dialog.ts`, `nh-error-script-dialog.styles.ts`): Guard `registerErrorScriptDialogStyles()`, thêm kiểm tra ReDoS + giới hạn `MAX_CUSTOM_RULES = 30` / `MAX_BODY_PATTERN_LEN = 256`, giữ `_statusDraftText` khi nhập mã HTTP sai và dọn `_statusErrors`/`_activeParamKey` khi xóa/di chuyển/copy donor, tự đặt `delay_ms = 500` khi bật `exponential` backoff, lọc bỏ leg `!turnLimitEligible` khỏi `targetLegIds` khi chọn `turn_limit -> stop`, khôi phục `@media (max-width: 640px)` `1rem` & `@media (forced-colors: active)`.
  - `ui/src/screens/screen-studio.ts`: Dùng kết quả chuẩn hóa `res.error_script` / `res.error_script_preset` từ backend thay vì ghi thô payload nháp.
  - `ui/src/screens/screen-providers.ts` & `ui/src/styles/app.css`: Ghim mở thẻ Provider (`expandedProviders`) và leg (`expandedLegs`) sau `Kích hoạt lại`, `Test` hoặc `@nh-cooldown-end`; ẩn border/padding trên `.nh-provider-card__body[hidden="until-found"]`.

### Tests & Docs
- Bổ sung tests hồi quy backend tại [`tests/atoms/test_L2_error_script_custom_rules.py`](tests/atoms/test_L2_error_script_custom_rules.py) (`7/7`), [`tests/atoms/test_L4b_http_catalog_validation.py`](tests/atoms/test_L4b_http_catalog_validation.py) (`4/4`), [`tests/atoms/test_L4a_cli_catalog_validation.py`](tests/atoms/test_L4a_cli_catalog_validation.py) (`3/3`), [`tests/atoms/test_L4a_cli_catalog_legs_keys.py`](tests/atoms/test_L4a_cli_catalog_legs_keys.py) (`7/7`), [`tests/atoms/test_L4b_http_catalog_keys.py`](tests/atoms/test_L4b_http_catalog_keys.py) (`9/9`), [`tests/atoms/test_L2_routing_selector.py`](tests/atoms/test_L2_routing_selector.py) (`19/19`), [`tests/atoms/test_L3_upstream_http_executor.py`](tests/atoms/test_L3_upstream_http_executor.py) (`25/25`) và UI tại [`ui/src/__tests__/nh-error-script-dialog.test.ts`](ui/src/__tests__/nh-error-script-dialog.test.ts) (`7/7`) & [`ui/src/__tests__/m5-features.test.ts`](ui/src/__tests__/m5-features.test.ts) (`15/15`, toàn suite `39/39` files · `163/163` Vitest PASS, `npm run build` → `ui/dist/` nhúng `UI_VERSION = "0.4.15"`).
- Nâng SemVer `0.4.14 → 0.4.15` đồng bộ trên toàn bộ nguồn sự thật (`115/115` Micro-Atoms `APPROVED`), cập nhật [`spec.md`](ui/src/components/studio/error-script-dialog/spec.md), [`SPEC.md`](SPEC.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`app/AGENTS.md`](app/AGENTS.md), [`ui/AGENTS.md`](ui/AGENTS.md), và 12 `ATOM.md` liên quan. Các tài liệu [`docs/guides/*`](docs/guides/), [`docs/design/COMPONENTS.md`](docs/design/COMPONENTS.md) và [`skills/routing-studio-agent/SKILL.md`](skills/routing-studio-agent/SKILL.md) giữ nguyên vì không đổi cờ CLI, route HTTP hay hợp đồng public ngoài cấu trúc nội bộ `error_script`.

## [0.4.14] - 2026-11-26

> Agent: **Antigravity** · Session Ref: `antigravity/7e20c3b0-4ee3`

### Added
- **Kịch bản xử lý lỗi tùy chỉnh (`custom_rules`), Tham số bước nâng cao & Nâng cấp toàn diện `<nh-error-script-dialog>`:**
  - **Atom mới `L2_domain/error_script_custom_rules` (#115) & Mở rộng `error_script_rules` / `error_script_engine` / `upstream_stream_outcome` / `upstream_http_executor`:**
    - Hỗ trợ danh sách `custom_rules` lưu trực tiếp trong `legs.error_script_json` (khớp ưu tiên từ trên xuống `first-match wins` trước 7 lớp mặc định theo `status_codes` cụ thể hoặc dải `4xx`/`5xx` kết hợp `body_pattern` chuỗi chứa hoặc regex `re:...`).
    - Mở rộng tham số bước: `retry` hỗ trợ `delay_ms` (`0..30000ms`) và `backoff` (`"fixed" | "exponential"`); `cooldown_key` hỗ trợ `respect_retry_after: true` (đọc header `Retry-After` dạng giây hoặc HTTP-date); `cooldown_key` và `mark_key_dead` hỗ trợ ngưỡng lỗi liên tiếp `after_failures` (`1..20`) kèm bộ đếm chuỗi lỗi đa luồng tự reset khi request `2xx` thành công hoặc sau khi khóa/mở khóa key.
    - Thêm cờ cấp leg `auto_lock_keys: false` cho phép tắt toàn bộ tự động khóa key (`cooldown_key`/`mark_key_dead`) bằng 1 công tắc mà vẫn giữ nguyên chuỗi failover.
  - **Thiết kế lại UI `<nh-error-script-dialog>` gọn gàng & Bổ sung 5 cải tiến ([`nh-error-script-dialog.ts`](ui/src/components/studio/error-script-dialog/nh-error-script-dialog.ts), [`nh-error-script-dialog.custom.ts`](ui/src/components/studio/error-script-dialog/nh-error-script-dialog.custom.ts), [`nh-error-script-dialog.matcher.ts`](ui/src/components/studio/error-script-dialog/nh-error-script-dialog.matcher.ts), [`nh-error-script-dialog.views.ts`](ui/src/components/studio/error-script-dialog/nh-error-script-dialog.views.ts), [`screen-studio.ts`](ui/src/screens/screen-studio.ts)):**
    - Bố cục compact: các kịch bản tùy chỉnh hiển thị dạng 1 dòng tóm tắt gọn (chỉ bung form khi bấm sửa), các tham số bước nâng cao mở qua nút cài đặt trên từng chip, loại bỏ cụm chip trùng lặp ở dòng `Hết lượt`, và sửa rõ mô tả `4xx` vs `Key hết hạn mức (401/402/403)`.
    - Bổ sung `+ Mẫu nhanh` (6 mẫu rule thực chiến), khay **Thử nhanh (Rule Tester)** tô sáng trực tiếp dòng rule khớp, bảng **Áp dụng nhiều Leg** (`Cùng Provider` / `Chọn tất cả`), và cảnh báo khi Leg chỉ có 1 key.

### Tests & Docs
- Thêm [`tests/atoms/test_L2_error_script_custom_rules.py`](tests/atoms/test_L2_error_script_custom_rules.py) (`5/5` PASS) và test Vitest mới trong [`ui/src/__tests__/nh-error-script-dialog.test.ts`](ui/src/__tests__/nh-error-script-dialog.test.ts) (`39/39` files / `161/161` Vitest PASS, `0` Lit warnings, `tsc && vite build` → `ui/dist/` nhúng `UI_VERSION = "0.4.14"`).
- Nâng SemVer `0.4.13 → 0.4.14` đồng bộ trên toàn bộ nguồn sự thật (`115/115` Micro-Atoms `APPROVED`, `tests/test_design_spec.py` `14/14` PASS).

## [0.4.13] - 2026-11-26

> Agent: **Antigravity** · Session Ref: `antigravity/7e20c3b0-4ee3`

### Fixed
- **Tự xóa `last_error` khi API key hồi phục & Ẩn khung lỗi đỏ khi key đã mở khóa / hết `cooldown`:**
  - **Backend (`L1/repo_catalog_creds`, `L2/error_script_classifier`, `L4b/http_catalog_keys`, `L4a/cli_catalog_legs_keys`):**
    - `clean_expired_cooldowns` xóa thêm `last_error = ''` khi giải phóng credential hết `cooldown`.
    - `persist_credential_success` kiểm tra trạng thái hiện tại để xóa `last_error = ''` khi key đang `active` hoặc tự mở `cooldown` đã hết hạn (`cooldown_until <= ts`), vẫn bảo toàn key `cooldown` còn hạn (`cooldown_until > ts`) tránh race condition.
    - `POST /api/keys/{cred_id}/test` và `nhctl key test` khi probe thành công tự xóa `last_error` tồn đọng ngay cả khi key đã ở trạng thái `active`.
  - **Frontend ([`screen-providers.ts`](ui/src/screens/screen-providers.ts), [`screen-studio.ts`](ui/src/screens/screen-studio.ts)):**
    - `screen-providers.ts` dùng `_effectiveCredStatus` tính cả `cooldown` đã quá hạn (`cooldown_until > 0 && cooldown_until <= now`) và lắng nghe sự kiện `nh-cooldown-end` từ `<nh-badge>`: chỉ hiện khung lỗi đỏ `.nh-key-item__error` và nút `Kích hoạt lại` khi trạng thái hiệu lực khác `active`.
    - `screen-studio.ts` bỏ qua key `cooldown` đã hết hạn trong danh sách "Key đang bị khóa / tạm ngưng" ở Inspector.

### Tests & Docs
- Bổ sung unit tests hồi quy trong [`tests/atoms/test_L1_repo_catalog_creds.py`](tests/atoms/test_L1_repo_catalog_creds.py), [`tests/atoms/test_L2_error_script_classifier.py`](tests/atoms/test_L2_error_script_classifier.py), [`tests/atoms/test_L4b_http_catalog_keys.py`](tests/atoms/test_L4b_http_catalog_keys.py) và [`ui/src/__tests__/m5-features.test.ts`](ui/src/__tests__/m5-features.test.ts) (`39/39` files / `160/160` Vitest PASS, `0` Lit warnings, `tsc && vite build` → `ui/dist/` nhúng `UI_VERSION = "0.4.13"`).
- Nâng SemVer `0.4.12 → 0.4.13` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `CHANGELOG.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md` (`tests/test_design_spec.py` `14/14` PASS).

## [0.4.12] - 2026-11-26

> Agent: **Antigravity** · Session Ref: `antigravity/e8c34aef-110b`

### Added
- **Thẻ Provider Thu Gọn / Mở Rộng (Desktop & Mobile) Kèm Tóm Tắt Nhanh & Nút `Mở hết / Thu gọn` ([`screen-providers.ts`](ui/src/screens/screen-providers.ts), [`app.css`](ui/src/styles/app.css)):**
  - Mọi `.nh-provider-card` đều đóng/mở được qua nút `.nh-provider-card__toggle` (`aria-expanded`), giữ bảng danh sách leg bên trong `.nh-provider-card__body` với `hidden="until-found"` + `@beforematch` (tự mở khi tìm kiếm `Ctrl+F` hoặc khi Provider có key bị khóa / đang gõ tìm kiếm).
  - Bổ sung ngay trên phần header tóm tắt khi đang thu gọn: độ trễ `Ping X ms` (`last_ping_ms`), chính sách `UA` + số `extra_headers`, tỷ lệ `active/total leg`, tỷ lệ `active/total key` (tô đỏ khi có key khóa), `ctx ≤...`, hợp năng lực (`TEXT+TOOL+VISION`), và tối đa 4 chip model + `+N`.
  - Thêm nút **`Mở hết` / `Thu gọn`** ngay cạnh nút `+ Thêm Provider` để bung/thu toàn bộ các thẻ Provider bằng 1 chạm.

### Tests & Docs
- Bổ sung regression test trong [`ui/src/__tests__/m5-features.test.ts`](ui/src/__tests__/m5-features.test.ts) (`39/39` files / `159/159` Vitest PASS, `0` Lit warnings, `tsc && vite build` → `ui/dist/` nhúng `UI_VERSION = "0.4.12"`).
- Nâng SemVer `0.4.11 → 0.4.12` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `CHANGELOG.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md` (`tests/test_design_spec.py` `14/14` PASS).

## [0.4.11] - 2026-11-26

> Agent: **Antigravity** · Session Ref: `antigravity/e8c34aef-110b`

### Added
- **Hiện rõ & kích hoạt lại Key bị khóa xuyên suốt Providers, hộp thoại Sửa Key và Studio Inspector ([`screen-providers.ts`](ui/src/screens/screen-providers.ts), [`screen-providers-dialogs.ts`](ui/src/screens/screen-providers-dialogs.ts), [`screen-studio.ts`](ui/src/screens/screen-studio.ts)):**
  - **Trang Providers:** Thẻ Provider hiện badge cảnh báo đỏ `N key bị khóa` ngay trên header; từng Leg chứa key không ở trạng thái `active` (`dead`/`cooldown`/`disabled`/`reauth_required`) tự động mở rộng (`?open=${blockedCreds.length > 0}`), đổi badge thành `"Key bị khóa"` / `"N key khóa"`, và hiển thị `active/total key hoạt động` trong `summary-meta` để nút **"Kích hoạt lại"** luôn lộ sẵn.
  - **Hộp thoại Sửa API Key (`#key-dlg`):** Bổ sung công tắc trạng thái (`Key đang hoạt động`) kèm gợi ý trạng thái hiện tại, gửi `status: "active" | "disabled"` qua `PATCH /api/keys/{id}` khi thay đổi.
  - **Routing Studio Inspector (`screen-studio.ts`):** Khi chọn Leg có key bị khóa, hiển thị trực tiếp danh sách key khóa (`Dead`/`Cooldown`/`Đã tắt`, `last_error`) và nút **"Kích hoạt lại"** ngay trong Inspector (tải lại state/catalog tức thì).

### Tests & Docs
- Bổ sung `2` test Vitest trong [`ui/src/__tests__/m5-features.test.ts`](ui/src/__tests__/m5-features.test.ts) (`39/39` files / `158/158` Vitest PASS, `0` Lit warnings, `tsc && vite build` → `ui/dist/` nhúng `UI_VERSION = "0.4.11"`).
- Nâng SemVer `0.4.10 → 0.4.11` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `CHANGELOG.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md` (`tests/test_design_spec.py` `14/14` PASS).

## [0.4.10] - 2026-11-26

> Agent: **Antigravity** · Session Ref: `antigravity/e8c34aef-110b`

### Fixed
- **Tái thiết kế CSS Grid `<nh-collapsible>` ghim Badge cố định & Khôi phục `summary-meta` ([`nh-collapsible.ts`](ui/src/components/common/collapsible/nh-collapsible.ts), [`nh-collapsible.styles.ts`](ui/src/components/common/collapsible/nh-collapsible.styles.ts), [`screen-providers.ts`](ui/src/screens/screen-providers.ts)):**
  - Chuyển `.nh-collapsible__summary` và `.nh-collapsible__trigger` sang CSS Grid (`auto minmax(0, max-content) auto minmax(0, 1fr)` trên desktop; `auto minmax(0, 1fr) auto` trên `@media (max-width: 639px)`): giữ cố định badge `Bật`/`Tắt` ở cột 3 trên dòng đầu (ghim góc trên phải trên mobile) bất kể độ dài label của leg hoặc lane.
  - Sửa bug `@property({ attribute: false }) summaryMeta` thành `@property({ attribute: "summary-meta" })` để thuộc tính HTML `summary-meta="..."` ở `screen-providers.ts`, `screen-studio.ts`, và showcase hiển thị đúng vào Hàng 2 (`grid-column: 2 / -1; grid-row: 2`).
  - Rút gọn tiêu đề leg trên trang Providers thành `Tên (ID)` và chuyển `model_id` lên đầu dòng `summary-meta` để tiêu đề luôn gọn kể cả khi đặt tên dài.

### Tests & Docs
- Cập nhật regression test trong [`ui/src/__tests__/nh-collapsible.test.ts`](ui/src/__tests__/nh-collapsible.test.ts) (`39/39` files / `156/156` Vitest PASS, `0` Lit warnings, `tsc && vite build` → `ui/dist/` nhúng `UI_VERSION = "0.4.10"`).
- Nâng SemVer `0.4.9 → 0.4.10` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `CHANGELOG.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md` (`tests/test_design_spec.py` `14/14` PASS).

## [0.4.9] - 2026-11-26

> Agent: **Antigravity** · Session Ref: `antigravity/e8c34aef-110b`

### Fixed
- **Tối ưu bố cục Mobile trang Providers & Component dùng chung ([`nh-collapsible.styles.ts`](ui/src/components/common/collapsible/nh-collapsible.styles.ts), [`nh-masked-secret.styles.ts`](ui/src/components/providers/masked-secret/nh-masked-secret.styles.ts), [`screen-providers.ts`](ui/src/screens/screen-providers.ts), [`app.css`](ui/src/styles/app.css)):**
  - `.nh-collapsible__trigger` chuyển từ `flex: 1` (gây bóp tiêu đề thành cột dọc trên viewport `~390px` và làm `<nh-badge>` đè lên nút `+ Key`) sang `flex: 1 1 16rem; flex-wrap: wrap;` (cùng `flex-wrap: wrap` trên `.nh-collapsible__summary` và `min-inline-size: 0; overflow-wrap: anywhere` trên `.nh-collapsible__title`).
  - Bổ sung `@media (max-width: 639px)` xếp chồng `.nh-collapsible__meta` và `.nh-collapsible__actions` xuống dòng full-width có viền phân cách gọn gàng, đồng thời cho phép `<nh-masked-secret>` tự xuống dòng trên mobile.
  - Cập nhật thẻ Provider (`.nh-provider-card__sep`, `.nh-provider-card__url`, `.nh-provider-card__actions`) và dòng API key (`.nh-key-item__row`, `.nh-key-item__actions`) để nhóm thông tin và nhóm nút tách tầng rõ ràng khi mở trên điện thoại.

### Tests & Docs
- Thêm regression test trong [`ui/src/__tests__/nh-collapsible.test.ts`](ui/src/__tests__/nh-collapsible.test.ts) (`39/39` files / `156/156` Vitest PASS, `0` Lit warnings, `tsc && vite build` → `ui/dist/` nhúng `UI_VERSION = "0.4.9"`).
- Nâng SemVer `0.4.8 → 0.4.9` đồng bộ trên `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `CHANGELOG.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md` (`tests/test_design_spec.py` `14/14` PASS).

## [0.4.8] - 2026-11-25

> Agent: **Antigravity** · Session Ref: `antigravity/e8c34aef-110b`

### Added
- **Chính sách `User-Agent` 3 chế độ & Custom Headers cho Provider:**
  - `L3_protocol_bridge/outbound_ua_policy` (`atom.py`, `230L`): hỗ trợ `ua_mode` (`"passthrough"` | `"fallback"` nhận diện 10 raw SDK client như `python-httpx`, `openai/python`, `openai-python`, `python-requests`, `curl`, `axios`, `node-fetch`, `go-http-client`, `undici`, `aiohttp` | `"override"`), `user_agent`, và `extra_headers`/`headers` lưu trong `providers.extra_json` (bảo toàn khóa hiện có như `issuer_scope`), bóc tách header auth/hop-by-hop và nối gộp `anthropic-beta` không phân biệt hoa/thường.
  - `L1_persistence/repo_catalog_policy` (`248L`): `merge_provider_extra` hợp nhất từng phần và chống trùng header.
  - Tích hợp xuyên suốt `outbound_wire_headers`, `outbound_translator` (giữ UA/header qua retry `RC11`), `outbound_probe_and_pin` (`build_probe_request`), `POST/PATCH /api/providers`, `nhctl provider add|create|update --ua-mode --user-agent --headers-json/--extra-headers-json`, và form `#prov-dlg` (`ui/src/screens/screen-providers-dialogs.ts`).
- **Kích hoạt lại Key (`dead`/`cooldown`/`disabled` → `active`) & Trạng thái `disabled`:**
  - Migration idempotent tái dựng `leg_credentials` cho phép `status = 'disabled'` mà không mất dữ liệu.
  - `PATCH /api/keys/{id}` và `nhctl key update <id> --status active|disabled` xóa sạch `last_error` & `cooldown_until`, nạp lại RAM snapshot; `POST /api/keys/{id}/test` và `nhctl key test <id>` (cùng enforce `Permission.CATALOG_MUTATE`) tự động chuyển key không-active về `active` khi probe HTTP `200`.
  - Web UI `ui/src/screens/screen-providers.ts`: hiển thị badge trạng thái (`active` / đếm ngược `cooldown` / `dead` / `disabled` / `reauth_required`), `.nh-key-item__error` (`last_error`), và nút **"Kích hoạt lại"**.
- **Chain Hook Nodes (`override_ua` / `set_headers`) & Composable Sub-Chains ("1 dây có thể là 1 leg"):**
  - `L1_persistence/schema_chain_ddl` (`71L`) & `repo_template_chains` (`211L`): bảng `template_items` + 2 index (`idx_tpl_items_leg`, `idx_tpl_items_sub`), backfill tự động từ `template_legs`.
  - `L2_domain/chain_expander` (`249L`) & `draft_ops_chains` (`249L`): duyệt `template_items` theo `sort_order`, Hook cập nhật ngữ cảnh `ua_mode`/`user_agent`/`headers` cho các leg đứng sau (hook sau ghi đè hook trước), mở rộng đệ quy sub-template hỗ trợ Diamond DAG đồng thời chặn chu trình tại `draft_validator` và runtime (`active_path`).
  - `L4a_cli/cli_routing_draft_chains` (`207L`): thêm `nhctl draft hook add|update|move|remove` và `nhctl draft subchain add|move|remove` (giữ nguyên `22/22` tool parity `Rule B7` và hỗ trợ `set_attribute(attr="items")` cho UI).
  - Web UI (`ui/src/lib/draft-store.ts`, `ui/src/screens/screen-studio-chain.ts`, `screen-studio.ts`, `screen-studio-dialogs.ts`, `screen-studio-drag.ts`, `screen-clients.ts`): thêm `+ Hook`, `+ Dây con` (lọc vòng lặp), Inspector hook/sub-chain, kéo thả/sắp xếp lại và kiểm tra `ClientGateTemplate` đệ quy.
- **2 Phạm vi Giới hạn Lượt (`turn_limit_scope`: `turn` vs `session`):**
  - `L1_persistence/turn_session_tracker` (`233L`) & `turn_usage_tracker` (`246L`): hỗ trợ `turn_limit_scope` (`"turn"` theo `(session_id, turn_id)` | `"session"` theo `session_id`), migration thêm cột `turn_limit_scope` trên `providers`, `legs`, `leg_credentials`, hoạt động cả khi `turn_source="fallback"`.
  - CLI (`--turn-limit-scope` trên `provider`, `leg`, `key update`, `draft simulate`), HTTP (`POST/PATCH`, `POST /api/routing/simulate`), và UI `<nh-segmented>` chuyển đổi **"Theo lượt prompt"** / **"Theo phiên"** cạnh ngưỡng trong modal Provider/Leg/Key và Studio Simulator (`#studio-sim-dlg`).

### Changed
- **Chuyển `stop_on_turn_limit` từ Template-level sang Per-Leg `error_script["turn_limit"]`:**
  - Bổ sung lớp thứ 7 `"turn_limit"` vào `ERROR_CLASSES` và các preset (`error_script_rules`, `<nh-error-script-dialog>`), mặc định `next_leg`, tùy chọn `stop` (`return_400` trả HTTP `400`).
  - Thêm `L2_domain/turn_limit_validator` (`92L`), `L4a_cli/cli_catalog_validation` (`53L`), `L4b_http/http_catalog_validation` (`80L`), `L4b_http/http_routing_sim` (`107L`): chỉ cho phép cấu hình `turn_limit -> stop` (HTTP `400`) khi leg có ít nhất một ngưỡng `max_requests_per_turn > 0` ở bản thân leg, provider hoặc credential; khóa/giải thích rõ trên UI khi không đủ điều kiện.
  - Gỡ switch `stop_on_turn_limit` khỏi Studio Inspector (giữ nguyên cột `templates.stop_on_turn_limit` trong SQLite để tương thích ngược) và thực thi `is_leg_stop_on_turn_limit(cand.leg)` trong `upstream_http_executor`, `routing_candidate_picker`, `routing_selector`.

### Fixed
- **Ngăn giết nhầm Key khỏe khi upstream trả `403 client_not_allowed`:**
  - `L2_domain/error_script_classifier/atom.py`: phân loại HTTP `403` chứa `client_not_allowed` **trước** nhánh chung `401/403 -> key_exhausted`, trả về lỗi policy non-credential với `force_next_leg=True` và không ghi mutation lên key, giữ nguyên key #1/`#2` ở trạng thái `active` và chuyển thẳng sang leg tiếp theo.
- **M7 Phase 2 Tier 5 Remediation (`A1–A6`):**
  - `A1` (`L2_domain/chain_expander/atom.py`): `apply_hook_to_context` xóa header `User-Agent` cũ (không phân biệt hoa/thường) từ `set_headers` trước đó khi áp hook `override_ua` (hoặc hook có `ua_mode`/`user_agent` tường minh), bảo đảm thứ tự ưu tiên theo vị trí node trên dây.
  - `A2` (`L3_protocol_bridge/upstream_http_executor/atom.py`): loại trừ các credential đã chuyển sang `dead`/`cooldown`/`reauth_required`/`disabled` hoặc cạn turn limit cấp credential trên nhánh trước khỏi các nhánh sau trong cùng một request Diamond DAG, đồng thời vẫn cho phép key khỏe bị `403 client_not_allowed` thử lại qua nhánh có hook UA khác (`B2`); bảo toàn ngữ cảnh hook truyền tuyến tính qua sub-chain theo hợp đồng hiện hữu.
  - `A3` (`L2_domain/routing_selector/atom.py`): `simulate()` đặt `uniform_session_count=0` khi `turn_limit_scope="turn"` để tách biệt mô phỏng `"turn"` vs `"session"` (giữ tương thích leg mixed-scope khi `"session"`/`None`).
  - `A4` (`L4b_http/http_catalog_keys/atom.py`): `POST /api/keys/{cred_id}/test` đọc lại trạng thái credential mới nhất trong `run_rw(...)` sau khi `await probe_target_http(...)` xong; hủy tự động kích hoạt lại nếu key bị `PATCH` sang `"disabled"` đồng thời trong lúc probe đang chạy (vẫn cho phép kích hoạt lại khi key vốn `"disabled"` từ trước `B5`).
  - `A5` (`L1_persistence/repo_catalog_policy/atom.py`): `_error_script_wants_stop` chuẩn hóa `.strip().lower() in {"stop", "return_400"}` đồng bộ với `turn_limit_validator` & `draft_validator`.
  - `A6` (`ui/src/screens/screen-studio.ts`): làm mới `hookDraft` (hoặc xóa nếu là node `template`) khi `_load` / SSE `routing_committed` cập nhật nội dung node đang chọn, tránh giữ nháp hook cũ.

### Live Recovery & Probe Verification (`.\data\nh_router.db`)
- Tạo online SQLite backup `.\data\nh_router.db.bak-20261125` (`1,232,896` bytes) qua `sqlite3.Connection.backup()` trước mọi thao tác ghi.
- Chạy `init_database(r".\data\nh_router.db")` (`tables_count=20`, bảo toàn 100% số dòng ở mọi bảng cũ, backfill `template_items = 15 == template_legs`, áp `leg_credentials.status_disabled_check` và `*.turn_limit_scope`).
- Cấu hình `prov-example-relay` (`extra_json`: `{"ua_mode": "override", "user_agent": "codex_cli_rs/0.39.0"}`), kích hoạt lại `cred-e04f23fcb6d7` (`sk-••••`) và `cred-6e452901b1ec` (`sk-••••••••4df0`) về `status = "active"`, `last_error = ""`, `cooldown_until = 0.0`.
- Probe trực tiếp `https://api.example-relay.invalid/v1/models` qua `python -m app.cli key test <id> --timeout 15 --json` (nạp `NH_ROUTER_SECRET_KEY` chỉ trong RAM từ `data\.secret_key` và xóa ngay trong `finally`, không ghi/in secret):
  - `cred-e04f23fcb6d7`: `"ok": true`, `"models": ["gpt-6.1-sol"]`, `"models_count": 1`, `"latency_ms": 2705.31`, zero `client_not_allowed`.
  - `cred-6e452901b1ec`: `"ok": true`, `"models": ["gpt-6.1-sol"]`, `"models_count": 1`, `"latency_ms": 4179.6`, zero `client_not_allowed`.

### Tests & Docs
- Nâng SemVer `0.4.7 → 0.4.8` tại `app/__init__.py`, `pyproject.toml`, `ui/package.json` và build lại `ui/dist/` (`UI_VERSION = "0.4.8"`).
- **Frontend (`ui/`):** `npx vitest run` (`39` files / `155/155` tests PASS, `0` Lit warnings, thêm regression `A6`) + `npm run build` (`tsc && vite build` PASS).
- **Backend, E2E & Integration (`M7 Phase 1 + Phase 2 Tier 5 PASS`):** `python.exe -m app.cli --json map` (`114/114 APPROVED`: `L0: 6, L1: 26, L2: 25, L3: 22, L4a: 17, L4b: 18`), `app.cli --json schema` (`22/22` parity + các tùy chọn mới), `app.cli --json doctor` (`exit 0`), `tests/test_design_spec.py` (`14/14` PASS), `tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` (`9/9` PASS), `tests/e2e/` (**`252/252` PASS**: `93/93` Tier 1 + `96/96` Tier 2 + `15/15` Tier 3 + `11/11` Tier 4 + `24/24` Tier 5 + `13/13` `test_v048_tier5_adversarial.py`, `144` existing + `108` `v0.4.8`), `tests/integration/` (**`22/22` PASS**).
- **M7 Phase 2 Tier 5 Adversarial Suite:** Tạo `tests/e2e/test_v048_tier5_adversarial.py` (`13` kịch bản hộp đen cho `A1–A5` & `B1–B8`), bổ sung unit tests cho `chain_expander`, `upstream_http_executor`, `routing_selector`, `http_catalog_keys`, `repo_catalog_policy` và cập nhật `Passed: M/N` trong các `ATOM.md` liên quan.
- **M7 Phase 1 Test & Isolation Fixes (không sửa `app/`/`ui/`):** Cập nhật 7 test setup/assertion lỗi thời/mock queue trong `tests/e2e/test_v048_tier{1_chains_and_turn_limits,2_chains_and_turn_limits_boundaries,3_pairwise}.py`, `tests/integration/{test_logging_migration_and_retention,test_turn_limit_e2e}.py`, `tests/atoms/test_L1_sqlite_log_writer.py`, và cô lập `NH_ROUTER_PORT` động trong `tests/e2e/conftest.py` (`isolated_env`) tránh đụng daemon live trên `:8000`.
- **Docs đã cập nhật:** [`SPEC.md`](SPEC.md), [`CHANGELOG.md`](CHANGELOG.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`app/AGENTS.md`](app/AGENTS.md), [`ui/AGENTS.md`](ui/AGENTS.md), [`skills/routing-studio-agent/SKILL.md`](skills/routing-studio-agent/SKILL.md), [`docs/backend/TURN-LIMIT-SPEC.md`](docs/backend/TURN-LIMIT-SPEC.md), [`docs/guides/CLI-GUIDE.md`](docs/guides/CLI-GUIDE.md).
- **Docs giữ nguyên (không bị ảnh hưởng trong phạm vi M6):** `docs/ATOMIC-ARCHITECTURE-RULES.md`, `docs/BACKEND-PLAN.md`, `docs/BACKEND-SPEC.md`, `docs/BACKEND-AUDIT-2026-11-20.md`, `docs/UI-AUDIT-2026-11-20.md`, `docs/design/COMPONENTS.md`, `docs/design/UI-SPEC.md`, `docs/guides/{USER-GUIDE,OPERATIONS}.md`, `docs/backend/{ATOM-DEV-GUIDE,LOGGING-SPEC,LOGGING-IMPLEMENTATION-PLAN,BUILD-AND-5-ROUND-AUDIT-REPORT}.md`.

## [0.4.7] - 2026-11-25

> Agent: **Antigravity** · Session Ref: `antigravity/e8c34aef-110b`

### Added — Toggle Theo Dây "Trả HTTP 400 Khi Hết Lượt" (`templates.stop_on_turn_limit`)
- **L1 Persistence ([`schema_statements`](app/atoms/L1_persistence/schema_statements/atom.py), [`repo_routing_records`](app/atoms/L1_persistence/repo_routing_records/atom.py), [`repo_routing_snapshot`](app/atoms/L1_persistence/repo_routing_snapshot/atom.py), [`snapshot_records`](app/atoms/L1_persistence/snapshot_records/atom.py), [`snapshot_ram_cache`](app/atoms/L1_persistence/snapshot_ram_cache/atom.py)):**
  - Thêm cột `templates.stop_on_turn_limit INTEGER NOT NULL DEFAULT 0` + migration idempotent (`_GREENFIELD_COLUMN_MIGRATIONS`), đồng bộ qua `TemplateRecord`, `SnapshotTemplate`, và live/snapshot SQLite (`DEFAULT 0` bảo toàn ngược).
- **L2 Domain & L3 Bridge ([`turn_limit_policy`](app/atoms/L2_domain/turn_limit_policy/atom.py), [`draft_ops_legs`](app/atoms/L2_domain/draft_ops_legs/atom.py), [`draft_ops_templates`](app/atoms/L2_domain/draft_ops_templates/atom.py), [`draft_diff_engine`](app/atoms/L2_domain/draft_diff_engine/atom.py), [`routing_candidate_picker`](app/atoms/L2_domain/routing_candidate_picker/atom.py), [`routing_selector`](app/atoms/L2_domain/routing_selector/atom.py), [`upstream_http_executor`](app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py), [`wire_trace_recorder`](app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py)):**
  - Mở rộng tool `set_attribute` (giữ nguyên `22/22` parity `Rule B7`) hỗ trợ `template_id` + `attr="stop_on_turn_limit"`, `clone_template` kế thừa thuộc tính, và `diff_draft` hiển thị rõ chế độ `trả 400 (dừng dây)` vs `failover sang leg tiếp theo`.
  - Khi dây bật `stop_on_turn_limit=True`: chạm giới hạn lượt (proactive AND-gate hoặc reactive upstream `turn_limit_reached` sau khi hết sibling key) sẽ **dừng ngay và trả HTTP `400`** (`outcome_category="client_4xx"`, `error_class="turn_limit"`, `code="session_turn_limit_exceeded"`) hướng dẫn `/compress` hoặc `/new`, đồng thời vẫn đánh dấu RAM để request kế trong cùng turn trả `400` ở `0 ms`. Khi tắt (`False`): giữ hành vi nhảy sang leg tiếp theo và đánh dấu bỏ qua tới khi bộ đếm reset.
  - Cập nhật `classify_error_stage` trong `wire_trace_recorder` phân loại `HTTP 400` hết lượt sang `upstream_turn_limit` / `routing_turn_limit` (không nhầm với `client_inbound`).
- **L4a CLI ([`cli_routing_draft`](app/atoms/L4a_cli/cli_routing_draft/atom.py), [`cli_routing_draft_handlers`](app/atoms/L4a_cli/cli_routing_draft_handlers/atom.py)):**
  - Thêm lệnh `nhctl draft template attr <draft_id> --id <tid> --attr stop_on_turn_limit --value true|false --json`.
- **Web UI Routing Studio & Logs ([`draft-store.ts`](ui/src/lib/draft-store.ts), [`format-vi.ts`](ui/src/lib/format-vi.ts), [`screen-studio.ts`](ui/src/screens/screen-studio.ts)):**
  - Thêm khối chọn dây & switch **"Trả HTTP 400 khi hết lượt (dừng dây)"** ngay trong bảng Inspector của Routing Studio (gắn theo từng template `tpl.id`), badge tóm tắt `Hết lượt → 400` trên lane template, và cập nhật `formatErrorStageBadge` để request `400` hết lượt hiển thị badge `"Hết lượt prompt"`.

### Tests & Docs
- Thêm unit & integration tests tại [`tests/atoms/test_L1_schema_ddl.py`](tests/atoms/test_L1_schema_ddl.py), [`test_L2_turn_limit_policy.py`](tests/atoms/test_L2_turn_limit_policy.py), [`test_L2_draft_ops_legs.py`](tests/atoms/test_L2_draft_ops_legs.py), [`test_L2_draft_diff_engine.py`](tests/atoms/test_L2_draft_diff_engine.py), [`test_L2_routing_candidate_picker.py`](tests/atoms/test_L2_routing_candidate_picker.py), [`test_L2_routing_selector.py`](tests/atoms/test_L2_routing_selector.py), [`test_L3_wire_trace_recorder.py`](tests/atoms/test_L3_wire_trace_recorder.py), [`test_L4a_cli_routing_draft.py`](tests/atoms/test_L4a_cli_routing_draft.py), [`tests/integration/test_turn_limit_e2e.py`](tests/integration/test_turn_limit_e2e.py), và [`ui/src/__tests__/turn-limit.test.ts`](ui/src/__tests__/turn-limit.test.ts).
- Nâng SemVer `0.4.6 → 0.4.7` tại `app/__init__.py`, `pyproject.toml`, `ui/package.json` và build lại `ui/dist/`.
- **Docs đã cập nhật:** [`SPEC.md`](SPEC.md), [`CHANGELOG.md`](CHANGELOG.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`app/AGENTS.md`](app/AGENTS.md), [`ui/AGENTS.md`](ui/AGENTS.md), [`docs/backend/TURN-LIMIT-SPEC.md`](docs/backend/TURN-LIMIT-SPEC.md), [`docs/guides/CLI-GUIDE.md`](docs/guides/CLI-GUIDE.md), [`skills/routing-studio-agent/SKILL.md`](skills/routing-studio-agent/SKILL.md), và các `ATOM.md` có test mới (`Rule B9`).
- **Docs giữ nguyên (không bị ảnh hưởng):** `docs/design/COMPONENTS.md`, `docs/design/UI-SPEC.md`, `docs/guides/USER-GUIDE.md`, `docs/guides/OPERATIONS.md`, `docs/backend/LOGGING-SPEC.md`.

## [0.4.6] - 2026-11-25

> Agent: **Antigravity** · Session Ref: `antigravity/e8c34aef-110b`

### Added — Nút Sao Chép Nhanh Turn ID & Request ID Trong Logs UI
- **`<nh-turn-row>` (`ui/src/components/logs/turn-row/nh-turn-row.ts`, `nh-turn-row.styles.ts`, `spec.md`):**
  - Thêm nút `.nh-turn-row__copy-btn` đặt cạnh nút mở rộng `.nh-turn-row__toggle` trong `.nh-turn-row__id-group` (chỉ render khi `turnId` khác rỗng) để sao chép chính xác `turnId` (không gồm ngày giờ của `turnLabel`) và không làm bung/đóng hàng turn (`e.stopPropagation()`), phát sự kiện `nh-turn-id-copy`, hỗ trợ trạng thái đã copy (`.nh-turn-row__copy-btn--copied`), target 44×44 trên `pointer: coarse` và `prefers-reduced-motion: reduce`.
- **`<nh-dialog>` & Màn hình Logs (`ui/src/components/common/dialog/nh-dialog.ts`, `nh-dialog.styles.ts`, `dialog/spec.md`, `ui/src/screens/screen-logs.ts`, `ui/src/styles/app.css`):**
  - Bổ sung prop tùy chọn `headerActions: TemplateResult | null` cho `<nh-dialog>` (render `.nh-dialog__header` + `.nh-dialog__header-actions`, giữ nguyên DOM khi không truyền).
  - Gắn nút `.nh-copy-id-btn` (`Copy ID` / `Đã copy`) ngay trên thanh tiêu đề modal `#logs-detail-dlg` để sao chép nhanh `request_id` kèm toast phản hồi; đồng thời lắng nghe `nh-turn-id-copy` trên `<nh-turn-row>` để báo toast.

### Tests & Docs
- Thêm test tại [`ui/src/__tests__/nh-turn-row.test.ts`](ui/src/__tests__/nh-turn-row.test.ts), [`ui/src/__tests__/nh-dialog.test.ts`](ui/src/__tests__/nh-dialog.test.ts), và mở rộng [`ui/src/__tests__/screens.test.ts`](ui/src/__tests__/screens.test.ts) (**`38/38` files · `143/143` Vitest PASS**, `tsc && vite build` PASS nhúng `UI_VERSION = "0.4.6"`).
- Nâng SemVer `0.4.5 → 0.4.6` tại `app/__init__.py`, `pyproject.toml`, `ui/package.json`.
- **Docs đã cập nhật:** [`SPEC.md`](SPEC.md), [`CHANGELOG.md`](CHANGELOG.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`app/AGENTS.md`](app/AGENTS.md), [`ui/AGENTS.md`](ui/AGENTS.md), [`ui/src/components/logs/turn-row/spec.md`](ui/src/components/logs/turn-row/spec.md), [`ui/src/components/common/dialog/spec.md`](ui/src/components/common/dialog/spec.md).
- **Docs giữ nguyên (không bị ảnh hưởng):** `docs/design/COMPONENTS.md`, `docs/design/UI-SPEC.md`, `docs/guides/*`, `docs/backend/*`, `skills/routing-studio-agent/SKILL.md`.

## [0.4.5] - 2026-11-25

> Agent: **Antigravity** · Session Ref: `antigravity/2bb77d1f-dd0e`

### Changed — Ngày/Tháng/Năm Trên Log Dashboard & Logs + Màu Chữ In / Out / Cache
- **Thời gian đầy đủ (`DD/MM/YYYY HH:mm:ss`):**
  - Thêm helper `formatDateTime()` tại [`ui/src/lib/format-vi.ts`](ui/src/lib/format-vi.ts).
  - Bảng trực tiếp `REQUEST MỚI NHẤT` (đổi cột `Giờ` → `Thời gian`) và `LƯỢT PROMPT MỚI NHẤT` tại [`ui/src/screens/screen-dashboard.ts`](ui/src/screens/screen-dashboard.ts) hiển thị stacked `.nh-ts-stack` gồm giờ (`HH:mm:ss`) và ngày (`DD/MM/YYYY`) kèm tooltip đầy đủ.
  - Bảng request, chế độ lượt prompt (`turn-label` + các request con mở rộng), và hộp thoại chi tiết `#logs-detail-dlg` tại [`ui/src/screens/screen-logs.ts`](ui/src/screens/screen-logs.ts) hiển thị đầy đủ ngày/tháng/năm.
- **Phân biệt màu chữ `In` / `Out` / `Cache`:**
  - Dùng token chuẩn Light/Dark trong `tokens.css` tại [`ui/src/styles/app.css`](ui/src/styles/app.css): `.nh-tok-in` (`--accent`), `.nh-tok-out` (`--chain-vision-fg`), `.nh-tok-cache` (`--cache`, thêm `.nh-tok-cache--hit` khi có cache hit).
  - Áp dụng đồng bộ cho bảng Logs, hộp thoại chi tiết request, `<nh-turn-row>` ([`nh-turn-row.ts`](ui/src/components/logs/turn-row/nh-turn-row.ts)), các cột `Vào` / `Cache` / `Ra` / `Cache %` và tóm tắt token biểu đồ ở Dashboard.

### Tests & Docs
- Cập nhật assertion ngày `DD/MM/YYYY` và màu `.nh-tok-in` / `.nh-tok-out` / `.nh-tok-cache` trong [`ui/src/__tests__/screens.test.ts`](ui/src/__tests__/screens.test.ts) và [`ui/src/__tests__/nh-turn-row.test.ts`](ui/src/__tests__/nh-turn-row.test.ts) (**`38/38` files · `141/141` Vitest PASS**, `npm run build` PASS nhúng `UI_VERSION = "0.4.5"`).
- Nâng SemVer `0.4.4 → 0.4.5` tại `app/__init__.py`, `pyproject.toml`, `ui/package.json`.
- **Docs đã cập nhật:** [`SPEC.md`](SPEC.md), [`CHANGELOG.md`](CHANGELOG.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`app/AGENTS.md`](app/AGENTS.md), [`ui/AGENTS.md`](ui/AGENTS.md).
- **Docs giữ nguyên (không bị ảnh hưởng):** `docs/design/COMPONENTS.md`, `docs/design/UI-SPEC.md`, `docs/guides/*`, `docs/backend/*`, `skills/routing-studio-agent/SKILL.md`.

## [0.4.4] - 2026-11-25

> Agent: **Antigravity** · Session Ref: `antigravity/2bb77d1f-dd0e`

### Fixed & Changed — Kiểm Toán URL Protocol & Minh Bạch Giao Thức/URL Trên UI
- **Backend Probe URL (`app/atoms/L3_protocol_bridge/outbound_probe_and_pin/atom.py`):**
  - Sửa `build_probe_request()` để tách đúng các hậu tố endpoint đầy đủ (`/chat/completions`, `/messages`, `/responses`, `/models/{model}:generateContent`) về `/models` tương ứng thay vì nối thừa `/v1/models` hoặc `/v1beta/models` (tránh lỗi 404 khi user nhập full endpoint vào `base_url`).
- **Frontend Protocol & URL Preview (`ui/src/lib/provider-protocol.ts`, `ui/src/screens/screen-providers-dialogs.ts`, `ui/src/screens/screen-providers.ts`, `ui/src/styles/app.css`):**
  - Hợp nhất dropdown chọn giao thức về đúng **4 giao thức chuẩn** tương ứng với `protocol-bridge 1.0.0` kèm đường dẫn endpoint rõ ràng (`OpenAI Chat — /v1/chat/completions`, `OpenAI Responses — /v1/responses`, `Anthropic Messages — /v1/messages`, `Google Gemini — /v1beta/models/{model}:generateContent`), loại bỏ trùng lặp `Google Gemini` vs `Google Gemini (v1beta)` và `Khác (Other)` mơ hồ trên bản ghi mới, đồng thời vẫn giữ option fallback cho dữ liệu legacy (`gemini`, `other`, `anthropic_messages`).
  - Thêm khung xem trước trực tiếp `.nh-url-preview` trong form Provider hiển thị đầy đủ URL `POST` (gọi model), `SSE` (với Gemini), `GET` (Probe API), header `Auth` thực tế (`Authorization: Bearer`, `x-api-key`, `x-goog-api-key`), và cảnh báo nối sai tiền tố version (`/v1/v1beta/...`, `/vN/v1/...`) hoặc alias cũ.
  - Trên thẻ Provider (`.nh-provider-card__meta`), hiển thị tên giao thức dễ đọc (như `OpenAI Responses`, `Anthropic Messages`, `Google Gemini v1beta`, `OpenAI Chat`) kèm URL endpoint đầy đủ đã phân giải và tooltip chi tiết.

### Tests & Docs
- Thêm [`ui/src/__tests__/provider-protocol.test.ts`](ui/src/__tests__/provider-protocol.test.ts) (`3` tests) và cập nhật [`ui/src/__tests__/screens.test.ts`](ui/src/__tests__/screens.test.ts) (**`38/38` files · `141/141` Vitest PASS**, `npm run build` PASS nhúng `UI_VERSION = "0.4.4"`).
- Bổ sung `test_build_probe_request_strips_full_endpoint_paths` tại [`tests/atoms/test_L3_outbound_probe_and_pin.py`](tests/atoms/test_L3_outbound_probe_and_pin.py) (`5/5` PASS) và cập nhật [`app/atoms/L3_protocol_bridge/outbound_probe_and_pin/ATOM.md`](app/atoms/L3_protocol_bridge/outbound_probe_and_pin/ATOM.md).
- Nâng SemVer `0.4.3 → 0.4.4` tại `app/__init__.py`, `pyproject.toml`, `ui/package.json`.
- **Docs đã cập nhật:** [`SPEC.md`](SPEC.md), [`CHANGELOG.md`](CHANGELOG.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`app/AGENTS.md`](app/AGENTS.md), [`ui/AGENTS.md`](ui/AGENTS.md), [`app/atoms/L3_protocol_bridge/outbound_probe_and_pin/ATOM.md`](app/atoms/L3_protocol_bridge/outbound_probe_and_pin/ATOM.md).
- **Docs giữ nguyên (không bị ảnh hưởng):** `docs/design/COMPONENTS.md`, `docs/design/UI-SPEC.md`, `docs/guides/*`, `docs/backend/{ATOM-DEV-GUIDE,LOGGING-SPEC,TURN-LIMIT-SPEC,BUILD-AND-5-ROUND-AUDIT-REPORT}.md`, `skills/routing-studio-agent/SKILL.md`.

## [0.4.3] - 2026-11-25

> Agent: **Antigravity** · Session Ref: `antigravity/2bb77d1f-dd0e`

### Changed — Tinh gọn giao diện thẻ Provider & `<nh-quota-bar>`
- **Provider Card (`ui/src/screens/screen-providers.ts`, `ui/src/styles/app.css`):**
  - Gộp dòng `base_url · protocol` (và `Số dư` nếu `topup`) vào `.nh-provider-card__identity` / `.nh-provider-card__meta` ngay dưới tên Provider với khoảng cách gọn (`.nh-provider-card`), gộp `plan_name` vào badge `Sub · <plan_name>` khi có.
  - Ẩn hoàn toàn `<nh-quota-bar>` trên thẻ subscription khi chưa cấu hình hạn mức (`quota_limit <= 0`), loại bỏ các dòng chữ thừa mặc định (`"Hạn mức gói"`, `"Không có API kiểm tra hạn mức"`, `"Làm mới ngày 1 hàng tháng"`). Khi có `quota_limit > 0`, giữ thanh quota gọn với `reset-text` dạng `Reset ngày <n>`.
- **Quota Bar (`ui/src/components/providers/quota-bar/{nh-quota-bar.ts,nh-quota-bar.styles.ts,spec.md}`):**
  - Biến thể `unknown=true` hiển thị gọn trên một hàng inline (`.nh-quota-bar--unknown`) thay vì xếp dọc 3 dòng kèm padding thừa.
  - Biến thể có hạn mức gộp `reset-text` inline vào `.nh-quota-bar__head` cạnh nhãn, giữ nguyên thẻ `<progress>` chuẩn §T (`height: 0.5rem`, tách selector WebKit/Moz).

### Tests & Docs
- Cập nhật [`ui/src/__tests__/nh-quota-bar.test.ts`](ui/src/__tests__/nh-quota-bar.test.ts), bổ sung regression test thẻ Provider subscription có/không `quota_limit` tại [`ui/src/__tests__/screens.test.ts`](ui/src/__tests__/screens.test.ts) (**`37/37` files · `138/138` Vitest PASS**, `npm run build` PASS nhúng `UI_VERSION = "0.4.3"`).
- Nới kiểm tra SemVer tại [`tests/atoms/test_bugfix_0_4_2.py`](tests/atoms/test_bugfix_0_4_2.py) (`>= (0, 4, 2)`) và nâng SemVer `0.4.2 → 0.4.3` tại `app/__init__.py`, `pyproject.toml`, `ui/package.json`.
- **Docs đã cập nhật:** [`SPEC.md`](SPEC.md), [`CHANGELOG.md`](CHANGELOG.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`app/AGENTS.md`](app/AGENTS.md), [`ui/AGENTS.md`](ui/AGENTS.md), [`ui/src/components/providers/quota-bar/spec.md`](ui/src/components/providers/quota-bar/spec.md).
- **Docs giữ nguyên (không bị ảnh hưởng):** `docs/design/COMPONENTS.md` §T (vẫn dùng thẻ `<progress>` gốc, tách selector WebKit/Moz và giữ biến thể `unknown` trong component), `docs/design/UI-SPEC.md`, `docs/guides/*`, `docs/backend/*`, `skills/routing-studio-agent/SKILL.md`.

## [0.4.2] - 2026-11-25

> Agent: **Antigravity** · Session Ref: `antigravity/bb3ac8c1-194f`

### Fixed & Security — Kiểm Toán Sâu 68 Bug (`BUG-21`..`BUG-88`, Đóng `D3`, `D4`, `EX-02`, `EX-03`)

- **L0 Foundation & Config (`BUG-21`..`BUG-24`):**
  - `app/atoms/L0_foundation/crypto_aead/atom.py`: Mở rộng redaction cho JSON chuỗi escape `\"api_key\": \"...\"`, header `cookie`/`set-cookie`/`x-admin-token`/`x-agent-token`/`x-daemon-token`, và dict key `auth_token`/`bearer_token`/`oauth_refresh_token`.
  - `app/atoms/L0_foundation/log_correlation/{atom.py,__init__.py}`: Thay `datetime.fromtimestamp` dễ ném `OSError` trên Windows bằng `_EPOCH + timedelta`, xuất `parse_utc_timestamp(..., allow_negative=False)` dùng chung xuyên suốt `L1`/`L4a`/`L4b`, và tính `merged` trước khi `.set()` để `bind_log_context()` nguyên tử.
  - `app/atoms/L0_foundation/principal_auth/atom.py` & `app/config.py`: Từ chối header xác thực xung đột `Authorization: Bearer` vs `X-Admin-Token`, siết `_rx_match` bằng `re.fullmatch`, và chặn giá trị `bool` lọt vào cấu hình float trong `Settings`.
- **L1 Persistence (`BUG-25`..`BUG-37`):**
  - `repo_row_codec` & `repo_routing_records`: Chặn JSON `NaN`/`Infinity` và siết biên int 64-bit SQLite `[-(1<<63), (1<<63)-1]`.
  - `sqlite_lock_registry`, `sqlite_tx`, `turn_usage_tracker`, `sqlite_log_writer`: Di chuyển `PRAGMA database_list` ra ngoài global lock, chặn lồng write transaction trong `read_transaction`, không che exception gốc khi rollback savepoint, dùng chung `canonical_db_key` + `weakref.finalize`, hydrate turn usage ngoài lock và không cache `0` khi DB lỗi, thêm `SAVEPOINT` từng phần tử trong batch writer và đợi `_inflight` khi đóng.
  - `repo_catalog_{clients,creds,providers,legs}`, `repo_logs_{diagnostics,write,tags_wallet,query}`, `repo_routing_snapshot`: Đổi `IntegrityError` trùng token client sang `CatalogConflictError`, validate strict OAuth strings & `NaN` cooldown, chặn `PATCH` chỉ toàn khóa lạ, redact & chuẩn hóa JSON/float `NOT NULL` cho logs, cộng revision ví, tie-breaker `query_turn_logs`, đồng bộ `warning_code` & bundle qua `trace_id`, chặn CSV formula kèm khoảng trắng đầu, và kiểm soát biên `allow_* <= max_*` ở `_apply_leg_overrides`.
- **L2 Domain (`BUG-38`..`BUG-51`):**
  - `turn_limit_policy`, `error_script_classifier`, `routing_selector`: Hỗ trợ `sse_terminal=True` khi status `502`, truyền `eff_tu`Reactive giữa các leg trong simulator (`parse_sim_failure`, `with_reactive_exhaust`), giữ `sel.reason` khi `gate_blocked_all`.
  - `draft_ops_read`, `draft_validator`, `draft_ops_templates`, `routing_overlay_view`, `draft_diff_engine`, `draft_verify_commit`, `draft_ops_engine`: Hiển thị turn-limit keys trong draft ops, validate xóa/đổi tên client trong draft, lọc client đã xóa/stale khi xóa template hoặc overlay, bắt đủ đổi thứ tự template khi xóa kèm sắp xếp, tránh ghi đè leg không đổi khi `undo_version`, bỏ `args.pop("now")`.
  - `error_script_{rules,engine}`, `request_classifier`, `assistant_nl_{ops_parser,matchers}`, `billing_{and_cost,pricing_resolver}`, `time_window_schedule`: Chặn `retry(0)`/`0.5`/overflow, không đặt `key_dead=True` lúc `cooldown_key` (mở khóa `retry(1)`), không quét `tool_use.input` làm bật nhầm `VISION` và bỏ qua `base64` khi ước lượng token, ưu tiên từ phủ định & bảo toàn khung giờ thấp điểm trong NL parser, gắn `unbilled` cho lỗi token-billed `usage=None`, thêm dung sai `1e-9` cho time window kề nhau.
- **L3 Protocol Bridge & `app/main.py` (`BUG-52`..`BUG-71` — Đóng `D3`, `D4`, `EX-02`, `EX-03`):**
  - Đóng **`D3` (`BUG-52`)**: Thêm `split_sse_segments` xử lý đúng `\r\n`, `\n`, `\r` khi tách chunk TCP ở `stream_live_sse`.
  - Đóng **`D4` (`BUG-57`)**: Thêm `read_bounded_bytes`, streaming `probe_http_get_json` và `CancelScope(shield=True)` khi đóng response.
  - Đóng **`EX-02` (`BUG-65`)** & **`EX-03` (`BUG-66`)**: Xử lý `reset_day=None` an toàn ở `upstream_attempt_io` và thêm `default=str`, giữ `_lock` kiểm tra `_closed`, dọn loop đã đóng & bảo toàn sentinel `None` ở `SseHub`.
  - Vá `BUG-53..55`, `58..64`, `67..71`: Hoãn `persist_credential_success`/`note_turn_success` cho đến khi live SSE hoàn tất (`finalize_live_sse_turn_state`), giữ `stream_ok=True` nếu client ngắt sau frame terminal hợp lệ, đo logical live bytes + `VACUUM` có điều kiện ở `app/main.py::_run_retention_pass`, redact & tránh nhiễu chéo DB ở `log_event_pipeline` + format redacted `exception`, `last_dispatched_attempt` tránh bị trailing `gate_blocked` ghi đè trace, thay regex exemption bằng `_TOKEN_COUNT_KEYS`, guard `_MAX_DEPTH=128`, Turn Gate cho Candidate #1 + lọc credential (`filter_cand_turn_creds`), `WeakKeyDictionary` cho semaphore, truyền đúng `cur.attempt_key_generation`.
- **L4a CLI, L4b HTTP & System Tray (`BUG-72`..`BUG-77`):**
  - Đồng bộ `catalog_capabilities.<cap>.supported` cho cả `False` ở CLI & HTTP; cập nhật `last_ping_ms` và reload daemon khi CLI probe fail; sửa POSIX flock release không unlink race; giữ nguyên URI `file:` và bắt `OverflowError` ở `http_control_support`; bọc `[::1]` IPv6 & chặn `port: bool` ở `cli_runtime_core`; ghi audit `NH_HTTP_SSE_REJECTED`/`NH_HTTP_DAEMON_REJECTED`; quy chuẩn hóa `--since` về `parse_utc_timestamp`.
- **Frontend `ui/src/` (`BUG-78`..`BUG-88`):**
  - Bảo toàn `supported: false` ở Leg/Capabilities trong Providers/Studio/Clients; khóa thao tác trùng `this.busy` + fallback label `"Key"` + SSE refresh catalog; kiểm hợp lệ input Simulator & tự phục hồi draft `404`; deep-merge `capabilities` trong `_effectiveLeg`; `.catch(() => {})` ở `ViewTransition`; `_loadSeq`/`_detailSeq` đơn điệu cho Dashboard & Logs và dứt điểm 0 cảnh báo Lit `scheduled an update` tại `screen-logs.ts`; `encodeURIComponent` + `draft_revision` ở `nh-command-palette`; clamp `activeIdx` ở `nh-chart` + cleanup listener & hit-test 2D kéo thẻ Studio; sửa `nh-turn-row`, `nh-pagination`, `nh-toast`, `nh-attempt-list`, `nh-form-field`, `nh-popover`, `nh-dialog`.

### Tests & Docs
- Thêm [`tests/atoms/test_bugfix_0_4_2.py`](tests/atoms/test_bugfix_0_4_2.py) (`5/5` PASS) và [`ui/src/__tests__/ui-bugfixes-042.test.ts`](ui/src/__tests__/ui-bugfixes-042.test.ts) (tổng UI **`37/37` files · `137/137` Vitest PASS** + `tsc && vite build` PASS nhúng `UI_VERSION = "0.4.2"`).
- Nâng SemVer `0.4.1 → 0.4.2` ở `app/__init__.py`, `pyproject.toml`, `ui/package.json`.
- **Docs đã tạo / cập nhật:** [`docs/BUG-AUDIT-0.4.2.md`](docs/BUG-AUDIT-0.4.2.md), [`SPEC.md`](SPEC.md), [`CHANGELOG.md`](CHANGELOG.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`app/AGENTS.md`](app/AGENTS.md), [`ui/AGENTS.md`](ui/AGENTS.md).
- **Docs giữ nguyên (không bị ảnh hưởng):** `docs/design/*`, `docs/guides/*`, `docs/backend/{ATOM-DEV-GUIDE,LOGGING-SPEC,TURN-LIMIT-SPEC,BUILD-AND-5-ROUND-AUDIT-REPORT}.md`, `docs/BUG-AUDIT-0.3.8.md`, `docs/BUG-BACKLOG-0.3.8.md`, `skills/routing-studio-agent/SKILL.md` (không đổi CLI schema, design tokens hay giao thức đặc tả).

## [0.4.1] - 2026-11-25

> Agent: **Antigravity** · Session Ref: `antigravity/20261125-1430`

### Changed / Added — Hoàn Thiện Log, Phân Loại Lỗi & Wire Trace cho Giới Hạn Lượt Prompt (`Turn Limit`)

- **L2 Domain (`turn_limit_policy`, `error_script_classifier`, `routing_candidate_picker`):**
  - `turn_limit_policy` bổ sung `classify_turn_limit_gate_reason(reason)` tách chuẩn lý do chặn Cổng AND thành `"provider"` / `"leg"` / `"credential"` / `""`.
  - `error_script_classifier.classify_upstream_failure` tách `error_class = "turn_limit"` (thay vì gộp chung `"429"`) giữ nguyên `failure_kind = "turn_limit_reached"`, giúp `request_logs.final_error_class`, `request_attempts.error_class` và `query_turn_logs.error_classes` lọc/hiển thị tách bạch với rate-limit `429`.
  - `routing_candidate_picker.select_candidate_legs` phát đầy đủ cả `diagnostic_events` lẫn JSONL `LOGGER` cho chặn chủ động (`NH_TURN_LIMIT_BLOCKED` mức `WARNING`), bỏ qua 1 phần key đã hết lượt (`NH_TURN_LIMIT_CRED_SKIPPED` mức `INFO` kèm `skipped_cred_ids`), và chuỗi cạn lượt toàn bộ (`NH_GATE_BLOCKED_ALL` kèm `all_turn_limit: true` và `reason = "Mọi leg trong chuỗi đều hết lượt prompt"`).
- **L3 Protocol Bridge (`log_event_codec`, `upstream_attempt_io`, `upstream_stream_outcome`, `wire_trace_recorder`):**
  - `log_event_codec.classify_bridge_code` đăng ký tiền tố `NH_TURN_LIMIT_*` (`NH_TURN_LIMIT_CRED_SKIPPED` → `INFO`; còn lại → `WARNING`, category `routing_gate`).
  - `upstream_attempt_io`: `check_cand_turn_gate` ghi `NH_TURN_LIMIT_BLOCKED` (`phase="failover"`) + `LOGGER.warning` khi leg anh em bị chặn giữa vòng failover; `classify_and_record_turn_failure` bổ sung `LOGGER.warning` để xuất ra file xoay vòng `nh-router.jsonl` & `nh-router-error.jsonl` và gắn `field=tl_scope`.
  - `upstream_stream_outcome.handle_attempt_failure` lưu `error_code = "turn_limit_reached"` xuống `request_attempts`.
  - `wire_trace_recorder.classify_error_stage` tách 2 chặng lỗi riêng: `"upstream_turn_limit"` (`"Hết lượt prompt (upstream)"`) và `"routing_turn_limit"` (`"Hết lượt prompt (Gate)"`).
- **Frontend UI (`ui/src/lib/format-vi.ts`, `ui/src/__tests__/turn-limit.test.ts`):**
  - `formatErrorStageBadge` tách riêng `"Hết lượt prompt"` cho cả `gate_blocked_all` hết lượt và `final_error_class === "turn_limit"`; `formatTurnErrorStageBadge` (tab Theo Lượt prompt) thêm nhánh riêng cho `error_classes` chứa `"turn_limit"`.
  - Nâng đồng bộ SemVer `0.4.0 → 0.4.1` trong `app/__init__.py`, `pyproject.toml`, `ui/package.json` và rebuild `ui/dist/`.
  - **Docs đã cập nhật:** [`TURN-LIMIT-SPEC.md`](docs/backend/TURN-LIMIT-SPEC.md), [`LOGGING-SPEC.md`](docs/backend/LOGGING-SPEC.md), [`CLI-GUIDE.md`](docs/guides/CLI-GUIDE.md), [`skills/routing-studio-agent/SKILL.md`](skills/routing-studio-agent/SKILL.md), [`SPEC.md`](SPEC.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`app/AGENTS.md`](app/AGENTS.md), [`ui/AGENTS.md`](ui/AGENTS.md) và các `ATOM.md` liên quan.
  - **Docs giữ nguyên (không bị ảnh hưởng):** `docs/design/*` (design tokens WCAG & component showcase specs không đổi), [`docs/guides/USER-GUIDE.md`](docs/guides/USER-GUIDE.md) & [`docs/guides/OPERATIONS.md`](docs/guides/OPERATIONS.md) (hướng dẫn vận hành cài đặt/Tailscale/systemd không đổi), [`docs/BACKEND-REBUILD-PLAN.md`](docs/BACKEND-REBUILD-PLAN.md), [`docs/ATOMIC-ARCHITECTURE-RULES.md`](docs/ATOMIC-ARCHITECTURE-RULES.md), [`docs/BUG-AUDIT-0.3.8.md`](docs/BUG-AUDIT-0.3.8.md) và [`docs/BUG-BACKLOG-0.3.8.md`](docs/BUG-BACKLOG-0.3.8.md) (tài liệu kiến trúc & kiểm toán lịch sử đã đóng).

## [0.4.0] - 2026-11-25

> Agent: **Antigravity** · Session Ref: `antigravity/20261125-1355`

### Added — Giới hạn Lượt Theo Prompt 3 Cấp (`Provider`, `Leg`, `Credential`) & Reactive Failover

- **L1 Persistence (`schema_statements`, `turn_usage_tracker` Atom #101, `snapshot_*`, `repo_catalog_*`, `repo_routing_snapshot`):**
  - Thêm 7 cột vào DDL & migration idempotent (`providers`: `max_requests_per_turn`, `allow_requests_per_turn`, `turn_limit_error_patterns_json`; `legs`: `max_requests_per_turn`, `allow_requests_per_turn`; `leg_credentials`: `max_requests_per_turn`, `allow_requests_per_turn`).
  - Triển khai `L1_persistence/turn_usage_tracker` (`249L`, `5/5` PASS): chuẩn hóa cặp `(max, allow)` với ngưỡng đệm mặc định `allow = max(1, M - 2)` và ràng buộc `1 <= allow <= max`; bộ đếm RAM LRU `TurnUsageStore(max_entries=4096, ttl_sec=7200s)` + lazy hydrate từ `request_logs` qua `idx_logs_turn` khi khởi động lại daemon; bỏ qua đếm khi `turn_source == "fallback"` hoặc thiếu `session_id`/`turn_id`.
  - Bổ sung `update_leg_credential` trong `repo_catalog_creds` (`241L`, `5/5` PASS) và truyền tiếp trường turn limit xuyên `snapshot_records`, `snapshot_ram_cache` (`14/14` PASS), `repo_catalog_providers` (`5/5` PASS), `repo_catalog_legs` (`6/6` PASS), `repo_routing_snapshot`.
- **L2 Domain (`turn_limit_policy` Atom #102, `capability_and_gate`, `routing_*`, `draft_*`, `error_script_*`):**
  - Triển khai `L2_domain/turn_limit_policy` (`124L`, `6/6` PASS): đánh giá Cổng AND 3 cấp (`evaluate_turn_limit_gate`), lọc key theo lượt (`is_credential_turn_usable`), nhận diện lỗi upstream `DEFAULT_TURN_LIMIT_MARKERS` + regex/pattern tùy chỉnh trên Provider (`is_turn_limit_error`), và suy cấp reactive `resolve_reactive_exhaust_scope` (`provider -> leg -> credential`).
  - Tích hợp `turn_usage` / `turn_request_count` vào `capability_and_gate` (`10/10` PASS), `routing_overlay_view`, `routing_candidate_picker`, `routing_selector` (`14/14` PASS), `draft_ops_legs` (`5/5` PASS), `draft_validator`, `draft_diff_engine`, `error_script_classifier` (`3/3` PASS), và `error_script_engine` (chuyển thẳng `next_key`/`next_leg` khi `turn_limit_reached`, **không** phạt cooldown toàn cục key).
- **L3 Protocol Bridge (`upstream_exec_types`, `upstream_attempt_io`, `upstream_stream_outcome`, `upstream_http_executor`, `stream_and_response_bridge`):**
  - Truyền `session_id`, `turn_id`, `turn_source` trong `ExecutionOptions`; gọi `get_turn_usage` & truyền `turn_usage` vào `select_candidate_legs`; chỉ tăng bộ đếm trên phản hồi `2xx` qua `note_turn_success`.
  - Bắt lỗi reactive turn limit qua `classify_and_record_turn_failure` (kèm diagnostic event `NH_TURN_LIMIT_REACTIVE`), kiểm tra lại Cổng AND khi `had_err` để bỏ qua leg anh em cùng Provider vừa cạn lượt (`test_L3_upstream_http_executor.py` `20/20`, `test_L3_stream_and_response_bridge.py` `22/22`).
- **L4 HTTP & CLI + E2E (`http_catalog_keys`, `http_agent_auth`, `cli_catalog*`, `cli_routing_draft*`, `tests/integration/test_turn_limit_e2e.py`):**
  - Thêm `PATCH /api/keys/{cred_id}` (`test_L4b_http_catalog_keys.py` `5/5`), hỗ trợ `turn_request_count` ở `/api/routing/drafts/{id}/simulate`.
  - Thêm cờ CLI `--max-requests-per-turn`, `--allow-requests-per-turn`, `--turn-limit-patterns-json`, lệnh `nhctl key update` (`test_L4a_cli_catalog_legs_keys.py` `4/4`), và `nhctl draft simulate --turn-requests` (`test_L4a_cli_routing_draft.py` `6/6`).
  - Bổ sung `tests/integration/test_turn_limit_e2e.py` (`4/4` test phủ đủ 5 kịch bản E2E: shared provider across sibling legs, per-key rotation, reactive no-cooldown failover, SQLite hydration sau restart, HTTP/CLI/Simulator parity).
- **Frontend `ui/src/` & Docs (`TURN-LIMIT-SPEC.md`):**
  - Bổ sung trường cấu hình 3 cấp + auto-buffer `max(1, M - 2)` + textarea `turn_limit_error_patterns` + modal sửa key (`PATCH /api/keys/{id}`) + badge `≤allow/max lượt` trong `screen-providers.ts` & `screen-providers-dialogs.ts`.
  - Hiển thị giới hạn lượt trong Studio Inspector, thêm ô `Số lượt đã gọi trong prompt` (`turn_request_count`) trong `screen-studio-dialogs.ts`, nhãn tiếng Việt `"Hết lượt prompt"` trong `format-vi.ts`, và thêm `ui/src/__tests__/turn-limit.test.ts` (`36` files / `133/133` Vitest PASS, rebuild `ui/dist/` với `UI_VERSION = "0.4.0"`).
  - Thêm tài liệu đặc tả [`docs/backend/TURN-LIMIT-SPEC.md`](docs/backend/TURN-LIMIT-SPEC.md) và cập nhật đồng bộ `102/102` Micro-Atoms `APPROVED`.

## [0.3.9] - 2026-11-25

> Agent: **Antigravity (Teamwork)** · Session Ref: `7237494f-20261125`

### Fixed — Xử lý trọn vẹn 25 Bug Backlog (`REM-01..REM-25`) & 2 Điểm Minor (`EX-01`, `EX-04`)

- **Nhóm A — `L0–L2` (`REM-01..REM-07`):**
  - **REM-01 (`app/atoms/L1_persistence/repo_logs_write/atom.py:107-120,211-226`, `240L`):** Thêm `_att_int`, `_att_flt`, `_att_str` ép giá trị `None` ở attempt về mặc định cột mà không ném `TypeError` làm rollback cả batch trong `AsyncSqliteLogWriter`; test `test_rem01_attempt_none_values_coerce_safely` (`5/5` PASS).
  - **REM-02 (`app/atoms/L1_persistence/repo_catalog_providers/atom.py:74-77,162,175-180`, `247L`):** Thu gọn `_PROV_FLT` và ép đủ 7 cột `_PROV_EMPTY_STR` (`None -> ""`, `.strip()`, từ chối `bool`/non-`str`) ở cả `create_provider` và `_coerce_prov_scalar` để hết lỗi HTTP `409 NOT NULL`; test `test_rem02_empty_str_fields_none_coercion_and_type_validation` (`4/4` PASS).
  - **REM-03 (`app/atoms/L1_persistence/repo_catalog_legs/atom.py:132-140,160-161,228-229`, `249L`):** Thêm `_chk_gate_caps` kiểm tra chặt khóa gate, `Mapping`, `supported` là `bool` (`isinstance(..., bool)`), và `mode` thuộc `{"allow", "block"}` cho `capabilities` và `catalog_capabilities` trên `create_leg` / `update_leg`; test `test_rem03_leg_validates_capabilities_and_catalog_capabilities` (`5/5` PASS).
  - **REM-04 (`app/atoms/L1_persistence/repo_logs_tags_wallet/atom.py:77-99,146-148`, `237L`):** Thêm tham số keyword-only `order_by: str = ""` vào `_del_batch` và truyền `order_by="version ASC"` khi xóa `routing_versions` để khớp tập phiên bản đã gộp trong `fold_rows`; test `test_rem04_purge_routing_versions_deletes_oldest_ordered_with_fold` (`5/5` PASS).
  - **REM-05 (`app/atoms/L2_domain/error_script_rules/atom.py:9,112-115,127-137`, `223L`):** Import `math`, chặn `OverflowError`, `!math.isfinite(f)`, `f <= 0`, `bool` và chuỗi không hợp lệ cho `cooldown_key.seconds` (kể cả `10**400`, `NaN`, `±Inf`, `-0.0`); test `test_rem05_norm_step_rejects_non_finite_and_invalid_cooldown_seconds` (`3/3` PASS).
  - **REM-06 (`app/atoms/L2_domain/assistant_ask_nl/atom.py:32,47-53`, `93L`):** Đổi mặc định `actor_id: str | None = None` và kế thừa `ctx.actor_id` khi `ctx.principal` là `external_agent` hoặc `internal_assistant` (mặc định còn lại `"assistant:cmdk"`); test `test_rem06_ask_natural_language_inherits_actor_id_for_external_and_internal` (`7/7` PASS).
  - **REM-07 (`app/atoms/L2_domain/draft_validator/atom.py:130-140`, `234L`):** Đồng bộ chuẩn hóa `error_script` (`prev_p`, `eff_p`, `reset_b`, `base_es`) với `routing_overlay_view.overlay_draft_state` để chấp nhận `error_script: None`; test `test_rem07_validate_state_error_script_none_matches_overlay_draft_state` (`4/4` PASS).
- **Nhóm B — `L3_protocol_bridge` & `app/main.py` (`REM-08..REM-13`):**
  - **REM-08 (`upstream_exec_types` `247L`, `stream_log_flusher` `247L`, `stream_sse_consumer` `236L`, `stream_live_sse` `240L`, `stream_and_response_bridge` `250L`, `upstream_stream_outcome` `244L`, `upstream_http_executor` `247L`):** Giữ `error_class`, `terminal_error` (che bí mật qua `redact_nested_secrets` kể cả trong `_pre_byte_term_error`), `error_wire_shape` và `stream_wire_trace` xuyên suốt stream lỗi về `record_wire_trace_event`, bảo toàn `stream_started=False` cho `RC09` failover.
  - **REM-09 (`upstream_stream_outcome`, `upstream_http_executor`, `stream_sse_consumer`):** Cộng thời gian tiêu thụ stream (`time.perf_counter()`) vào `request_attempts.latency_ms` trên cả `504`/lỗi stream và `stream_ok=True` (`merge_live_attempt_traces` khi `ms > atts[-1].latency_ms`).
  - **REM-10 (`stream_live_sse`, `stream_sse_consumer`):** Mid-stream timeout (`err_cls == "timeout"`) ghi HTTP `504` thay vì `502` và gộp `tr.warnings` vào `AttemptTrace` cuối qua `merge_live_attempt_traces` (tránh lẫn warning attempt trước khi `open_stream.has_prior_error`).
  - **REM-11 (`app/main.py` `315L`, `log_event_pipeline` `203L`):** Khởi tạo biến null-safe và bọc toàn bộ chuỗi startup + `yield` trong `try...finally` trong `lifespan`; lưu/đặt/khôi phục level logger `"app"` an toàn bằng `_HANDLER_LOCK` trong `attach_runtime_file_handlers`/`detach_runtime_file_handlers` và đóng `h_main` nếu tạo `h_err` lỗi.
  - **REM-12 (`stream_log_flusher` `247L`):** Trong `ShieldedLogFlusher`, chỉ return sớm khi `self.log_pk is not None`; nếu `await fut` trả `None` thì rơi xuống `flush_proxy_log_sync` (giữ `SqliteTxError` trên non-200 khi `not self._best_effort`) và luôn gọi `on_request_logged`.
  - **REM-13 (`upstream_attempt_io` `177L`, `upstream_http_executor`, `bridge_diagnostics` `247L`, `stream_and_response_bridge`, `stream_live_sse`):** Thêm `sync_attempt_log_context(attempt_no)` giữ đúng `ctx.attempt_no` sau `RC11` `400` retry và thêm `emit_attempt_bridge_warnings` (`dedupe_key=(code, field, eff_ano)`) phát warning theo từng attempt không gộp nhầm.
- **Nhóm C — `L4a_cli`, `L4b_http` & System Tray (`REM-14..REM-20`):**
  - **REM-14 (`app/atoms/L4a_cli/cli_catalog_legs_keys/atom.py`, `215L`):** `nhctl leg update` tự điều chỉnh `allow_context_up_to`/`allow_output_up_to` khi sửa `max_*` và đồng bộ `catalog_capabilities` khớp parity `PATCH /api/legs/{id}` (`3/3` PASS).
  - **REM-15 (`app/atoms/L4a_cli/cli_catalog_providers/atom.py`, `247L`):** Phân tách `_URL_SYNTAX_CODES = frozenset({"blocked_scheme", "missing_host"})` để lỗi cú pháp `--base-url` trả `EXIT_VALIDATION (2)` trong khi các lỗi SSRF (`blocked_ip`, `blocked_host`, `loopback_disabled`, `userinfo_forbidden`, `invalid_url`) vẫn trả `EXIT_NETWORK (6)` (`4/4` PASS).
  - **REM-16 (`app/atoms/L4a_cli/cli_tray_app/atom.py`, `248L`):** `_cmd_tray` ném `CliCommandError(EXIT_CONFLICT, "TRAY_START_FAILED", ...)` khi `run_tray(...) != 0` (`5/5` PASS).
  - **REM-17 (`app/atoms/L4a_cli/cli_tray_platform/atom.py`, `241L`):** Thay closure `_tray_excepthook` bằng `_NhTrayExcepthook` có thuộc tính `_nh_prev_hook` (không chồng trùng hook, không dùng `setattr`) và chỉ ghi `system_events` khi `Path(self.db_path).is_file()` (`8/8` PASS).
  - **REM-18 (`app/atoms/L0_foundation/principal_auth/__init__.py`, `app/atoms/L4b_http/http_agent_auth/atom.py`, `117L`):** Export `_hdr` từ `principal_auth`, từ chối header auth trùng xung đột (`403`), và ghi audit `NH_HTTP_CTRL_REJECTED` qua `record_http_rejection(..., source="http_agent_auth")` trên mọi nhánh `401`/`403` (`4/4` PASS).
  - **REM-19 (`app/atoms/L4a_cli/cli_logs_ask/atom.py`, `245L`):** `_parse_since_ts` từ chối timestamp âm (`< 0`, cả số lẫn ISO trước 1970) và `!math.isfinite`, chuẩn hóa `-0.0 -> 0.0` (`6/6` PASS).
  - **REM-20 (`app/atoms/L4a_cli/cli_system_commands/atom.py`, `225L`):** `_cmd_serve` kiểm tra `host.strip()` khác rỗng, loại `bool` port và ép `1 <= port <= 65535` (`EXIT_VALIDATION = 2`) trước khi sửa `os.environ` hoặc import `uvicorn` (`4/4` PASS).
- **Nhóm D — Frontend `ui/src/` (`REM-21..REM-25`, `UI-04..UI-08`) & Phụ lục Minor (`EX-01`, `EX-04`):**
  - **REM-21 (`UI-04` — `nh-segmented.ts`, `nh-error-script-dialog.ts`, `segmented/spec.md`):** Bổ sung `allow-unmatched` trên `<nh-segmented>` để `_selectedIndex = -1` khi giá trị là `"custom"`, cho phép bấm quay lại preset `"Chuẩn"` (`"standard"`) và reset đúng khi hủy dialog (`nh-segmented.test.ts` `7/7`, `nh-error-script-dialog.test.ts` `4/4`).
  - **REM-22 (`UI-05` — `screen-logs.ts`):** Thêm sequence guard `_loadSeq`, `_nextTurnChildSeq`/`_turnChildSeq`, kiểm tra `viewMode`, bỏ double-fetch trong `@nh-filter-reset`, và làm mới `turnChildren` đang mở khi nhận SSE `request_logged` (`ui-bugfixes.test.ts` `10/10`).
  - **REM-23 (`UI-06` — `screen-providers-dialogs.ts`):** Bổ sung `"openai_responses"` và `"gemini_v1beta"` vào `BASE_PROTOCOL_OPTIONS` cùng fallback option động cho protocol cũ/lạ (`screens.test.ts` `11/11`).
  - **REM-24 (`UI-07` — `draft-store.ts`, `screen-studio.ts`, `nh-command-palette.ts`, `screen-clients.ts`):** Thêm `clearEmptyActiveDraft()`, làm mất hiệu lực nháp rỗng lệch `base_version` trong `ensureActiveDraft`, subscribe `nh-sse-event` trong Studio và dọn nháp rỗng sau commit `⌘K`/SSE (`nh-command-palette.test.ts` `3/3`, `regressions.test.ts` `8/8`).
  - **REM-25 (`UI-08` — `nh-select.ts`, `screen-clients.ts`):** Đồng bộ `<select>.value` trong `NhSelect.updated()` và hoàn tác DOM dropdown trên `<nh-assign-cell>` / `<nh-select>` về `_effectiveSlotTpl(...)` khi `_stageAssign` lỗi (`ui-bugfixes.test.ts` `10/10`).
  - **EX-01 (`ui/src/components/logs/attempt-list/nh-attempt-list.ts:94`):** Đánh giá `a.outcome === "error"` trước nhánh fallback 2xx để attempt `status_code=200` `stream_error` luôn hiển thị badge `"error"` (`nh-attempt-list.test.ts` `2/2`, `ui-bugfixes.test.ts` `UI-02`).
  - **EX-04 (`SPEC.md`):** Sửa typo đường dẫn `atom:144-210,452-460` → `screen-providers.ts:144-215,452-461` ở `BUG-20` và đồng bộ lại số dòng tham chiếu `BUG-03`, `BUG-06`, `BUG-07`, `BUG-08`, `BUG-10`, `BUG-11`, `BUG-12`, `BUG-18` (`screen-logs.ts:779-781,785-786`), `BUG-19`.
- **Mục để ngỏ (`DEFERRED / OUT-OF-SCOPE`):** `EX-02` (`upstream_stream_outcome/atom.py:220`) và `EX-03` (`sse_event_hub/atom.py:99`) không thuộc phạm vi `REM-01..REM-25` và được giữ nguyên trạng thái deferred.

### Tests — Kiểm chứng đồng bộ `0.3.9` (`2026-11-25`)
- **Tier 5 E2E (`tests/e2e/test_tier5_adversarial.py`):** Cập nhật `test_tier5_gate_nan_time_window_and_falsy_supported_zero_blocked` để khẳng định cả 2 bất biến: `POST /api/legs` từ chối `supported: 0` với HTTP `400` (`REM-03`) và bản ghi DB legacy `supported: 0` nạp qua `/api/internal/reload-snapshot` vẫn bị `evaluate_leg_gate` chặn với `503 gate_blocked_all` (`24/24` PASS in `71.29s`).
- **Full Backend Pytest:** `python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/ -k "not test_b10_ui_untouched"` → **`765 passed, 1 deselected in 540.02s`** (`765/765` ngoài `test_b10_ui_untouched`, `765/766` toàn bộ); `tests/atoms/test_arch_guard.py` (`9/10` PASS — `B1–B9` sạch, `100/100` Micro-Atoms `APPROVED`; chỉ `test_b10_ui_untouched` fail đúng thiết kế do `ui/` có chỉnh sửa `0.3.9` chưa commit); `tests/test_design_spec.py` **`14/14` PASS**.
- **CLI & Frontend:** `nhctl --json map` (`100/100 APPROVED`), `nhctl --json doctor` (`version: "0.3.9"`, `tables_count: 20`, `exports_count: 41`, `ui_dist.exists: true`); `cd ui && npx vitest run && npx tsc --noEmit && npm run build` → **`35/35` files, `129/129` tests PASS** (`11.96s`), `tsc` exit `0`, `vite build` (`3.29s`, `ui/dist/` nhúng `"0.3.9"`).

### Docs — Đồng bộ `0.3.8 → 0.3.9`
- Nâng SSOT phiên bản **`0.3.8` → `0.3.9`** tại [`app/__init__.py`](app/__init__.py), [`pyproject.toml`](pyproject.toml), [`ui/package.json`](ui/package.json), rebuild `ui/dist/` (`UI_VERSION = "0.3.9"`), và đồng bộ [`SPEC.md`](SPEC.md), [`CHANGELOG.md`](CHANGELOG.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`app/AGENTS.md`](app/AGENTS.md) (đồng bộ đủ `47` dòng LOC/`M/N` ở bảng §2 + mục §6), [`ui/AGENTS.md`](ui/AGENTS.md), [`docs/BUG-BACKLOG-0.3.8.md`](docs/BUG-BACKLOG-0.3.8.md), các `ATOM.md` đã sửa và [`ui/src/components/common/segmented/spec.md`](ui/src/components/common/segmented/spec.md).
- **Docs giữ nguyên (không bị ảnh hưởng):** [`docs/BUG-AUDIT-0.3.8.md`](docs/BUG-AUDIT-0.3.8.md) (tài liệu kiểm toán lịch sử `0.3.8`), [`docs/ATOMIC-ARCHITECTURE-RULES.md`](docs/ATOMIC-ARCHITECTURE-RULES.md), [`docs/BACKEND-REBUILD-PLAN.md`](docs/BACKEND-REBUILD-PLAN.md), `docs/backend/*`, `docs/guides/*`, `docs/design/*`, và [`skills/routing-studio-agent/SKILL.md`](skills/routing-studio-agent/SKILL.md) (hợp đồng CLI 22 tools, biến môi trường, DDL 19 bảng và WCAG design tokens không thay đổi).

## [0.3.8] - 2026-11-25

> Agent: **Antigravity (Teamwork Orchestrator)** · Session Ref: `0dce30e3-70f7-4e09-a95b-1cb04e94d050`

### Fixed & Security — Đợt kiểm toán & vá tận gốc 20 bug toàn dự án (`BUG-01..BUG-20`, `2026-11-25`)

- **BUG-01 (`High`, Security — `app/atoms/L0_foundation/crypto_aead/atom.py:26,40`):** `_RE_HEADER_SECRET` và `_RE_QUERY_SECRET` không tiêu thụ ký tự thoát (`\"`, `\'`, `\\`), làm rò phần đuôi secret sau dấu nháy thoát. Sửa bằng `(?:(?!\4)(?:\\.|[^\r\n]))+` và negative lookahead `(?!\\[\"'])` trên `_RE_QUERY_SECRET`; test `test_redact_secrets_escaped_quotes_in_header_values` (`tests/atoms/test_L0_crypto_aead.py`, `16/16` PASS).
- **BUG-02 (`High` — `app/atoms/L1_persistence/repo_logs_query/atom.py:229,232`):** `export_logs` thu nhỏ `page_size` ở trang cuối (`min(200, lim - len(items))`), khiến `OFFSET (pg - 1) * page_size` bị lùi và trùng/sót dòng trên cả `requests` lẫn `turns`. Giữ cố định `page_size=200` trên mọi trang và cắt lát `[: lim - len(items)]`; test `test_export_logs_pagination_across_page_boundary_no_duplicates_or_drops` (`tests/atoms/test_L1_repo_logs_query.py`, `6/6` PASS).
- **BUG-03 (`High` — `app/atoms/L1_persistence/sqlite_log_writer/atom.py:167-238`):** `flush_and_close` bỏ rơi sentinel `None` khi `_queue.full()` và để lửng `done_fut` nếu `_worker_task` bị hủy ngoài ý muốn. Chờ queue có giới hạn `deadline`, bắt `CancelledError` khi `_worker_task.cancelled()`, và gọi `_resolve_pending_futs` trong `finally:` lẫn `flush_and_close`; test `test_flush_and_close_full_queue_and_cancelled_worker_resolves_futures` (`tests/atoms/test_L1_sqlite_log_writer.py`, `3/3` PASS).
- **BUG-04 (`High` — `app/atoms/L1_persistence/repo_routing_snapshot/atom.py:198-204`):** `_apply_leg_overrides` thay thế nông `capabilities[ck]`, làm mất trường `"supported"` hoặc `"mode"` khi chỉ override một phần. Đổi sang merge sâu `{**cur_caps[ck], **cv}` khớp `overlay_draft_state`; test `test_apply_leg_overrides_deep_merges_capabilities_preserving_supported` (`tests/atoms/test_L1_repo_routing_snapshot.py`, `4/4` PASS).
- **BUG-05 (`High` — `app/atoms/L2_domain/draft_ops_legs/atom.py:182-212`):** `set_error_script(preset="custom")` không truyền `base_script` từ override nháp hoặc leg hiện có, làm hỏng cập nhật từng phần dict/list; đồng thời kiểm tra cú pháp/preset trước `transaction(conn)` bằng `normalize_error_script(..., fill_missing=False)` để giữ đúng `400`/exit `2` khi `rules_json` lỗi trên leg chưa tồn tại trước khi nạp `(lg, ov)` và truyền `base_script = ov_es or lg.get("error_script")`. Test `test_set_error_script_custom_merges_existing_leg_and_draft_script` (`tests/atoms/test_L2_draft_ops_legs.py`, `4/4` PASS).
- **BUG-06 (`Critical` — `app/atoms/L3_protocol_bridge/stream_live_sse/atom.py:86`, `stream_sse_consumer/atom.py:161`):** Không truyền `verify_outbound=True` vào `create_stream_translator()`, vô hiệu hóa ngầm `StreamWireObserver` chặng 3/4 Wire Trace và SSE Self-Heal trên luồng streaming. Truyền `verify_outbound=True` ở cả hai atom; tests `test_bug06_live_sse_enables_verify_outbound_wire_trace_and_self_heal`, `test_bug06_consume_upstream_stream_enables_wire_trace`.
- **BUG-07 (`High` — `app/atoms/L3_protocol_bridge/stream_sse_consumer/atom.py:68-75`):** `_PrimedStreamIter.aclose()` không khôi phục `bind_log_context`, khiến `499 client_disconnected` mất wire-trace diagnostics sau khi `bridge_proxy_request` thoát khối `with`. Bọc `aclose()` trong `with bind_log_context(self._ctx, collector=self._collector, active_secrets=self._secrets):`; tests `test_bug07_primed_stream_iter_aclose_restores_log_context`, `test_bug07_live_sse_midstream_disconnect_499_retains_wire_trace_diagnostics`.
- **BUG-08 (`High`, Security — `app/atoms/L3_protocol_bridge/upstream_attempt_io/atom.py:33-51`, `upstream_http_executor/atom.py:136`):** `active_secrets` chưa được gắn vào `LogCorrelationContext` trong vòng thử attempt, làm lọt secret không mang prefix chuẩn ra JSONL/capture. Bổ sung `bind_attempt_log_context(...)` giải mã credential vào `secrets` và bind `active_secrets=secrets`; tests `test_bug08_bind_attempt_log_context_populates_active_secrets`, `test_bug08_executor_binds_active_secrets_for_jsonl_and_capture_redaction`.
- **BUG-09 (`High` — `app/atoms/L3_protocol_bridge/outbound_probe_and_pin/atom.py:155-165`):** Kết nối HTTPS đã pin DNS dùng chung pool theo `(scheme, ip, port)` bỏ qua `sni_hostname`, gây `421 Misdirected Request` trên CDN/Anycast. Trong `build_pinned_request_args`, xóa header `connection` (case-insensitive) và đặt `Connection: close` khi DNS pinning đổi host sang IP có `sni_hostname`; test `test_bug09_pinned_https_sets_connection_close_to_prevent_sni_pool_coalescing`.
- **BUG-10 (`High` — `app/atoms/L3_protocol_bridge/stream_live_sse/atom.py:81-190`, `stream_sse_consumer/atom.py:78-92`):** `if err_hit: break` cắt ngang dấu kết thúc `\n\n` và bỏ qua `tr.finalize()`; `pending` khi đứt EOF gộp thẳng vào `event: error` thành JSON hỏng. Chờ `err_done` sau dòng trống kết thúc frame, luôn chạy `tr.finalize()`, và xuất `sse_frame_separator(tail_4)` trước `format_sse_error_event`; test `test_bug10_split_err_terminator_and_eof_truncation_pending_separator`.
- **BUG-11 (`High` — `app/atoms/L3_protocol_bridge/stream_and_response_bridge/atom.py:135-142`):** Nhánh `except SelectorNotFoundError` gọi `_log_bridge_error` với giá trị mặc định `rt="TEXT_TOOL"` và `sid`/`tid` rỗng. Truyền đầy đủ `sid`, `tid`, `prof.request_type`, `pfx`, `uprompt`, `trc_id`, `sess_src`, `turn_src`, `src_p`, `payload`, `is_st=bool(c_stream)`; test `test_bug11_selector_not_found_logs_resolved_request_type_and_session`.
- **BUG-12 (`High` — `app/atoms/L4b_http/http_logs_diagnostics/atom.py:38-59`):** `_since` trả về chuỗi ISO thô nên `_iso_bound` không chuẩn hóa UTC, làm sót sự kiện `.mmmZ` và offset `+07:00`. Đổi sang trả epoch UTC `float` và từ chối giá trị không hữu hạn hoặc `< 0` với HTTP `400`; test `test_list_diagnostic_and_system_events_iso_since_utc_offset_and_millis`.
- **BUG-13 (`High` — `app/atoms/L4a_cli/cli_logs_diagnostics/atom.py:38-57`):** `_opt_since` trong `nhctl logs diagnostics|system` trả chuỗi thô không parse epoch/ISO hay kiểm tra hợp lệ. Đổi sang parse epoch/ISO-8601 UTC `float` và ném `CliCommandError(EXIT_VALIDATION, ...)` khi không hợp lệ; test `test_cli_logs_diagnostics_and_system_since_parsing_and_validation`.
- **BUG-14 (`High` — `app/atoms/L4a_cli/cli_tray_platform/atom.py:76-120`):** `CreateMutexW`/`CloseHandle` 64-bit thiếu `c_void_p` `argtypes`/`restype` (cụt handle `>= 0x80000000`), và nhánh POSIX dùng `O_EXCL` để kẹt `.lock` sau crash. Thêm `_win_k32()` cấu hình `c_void_p` và chuyển POSIX sang `fcntl.flock(..., LOCK_EX | LOCK_NB)`; tests `test_single_instance_guard_win32_64bit_handle_not_truncated`, `test_single_instance_guard_posix_flock_recovers_stale_lockfile`.
- **BUG-15 (`Medium` — `app/atoms/L4a_cli/cli_tray_daemon/atom.py:132-136,184-190`):** `host="::1"` sinh URL `http://::1:8000` (`httpx.InvalidURL`) và `[::1]` làm lỗi `--host` của uvicorn. Strip `[]` khi truyền `--host` và bọc `[h]` khi `":" in h` trong `ui_url`; test `test_managed_process_ipv6_ui_url_and_uvicorn_host`.
- **BUG-16 (`Medium` — `app/atoms/L4b_http/http_catalog_probe/atom.py:72-81`):** `probe_provider` khi thất bại bỏ qua `last_ping_ms` trong DB (giữ latency cũ) và thiếu `latency_ms` ở JSON trả về. Cập nhật `"last_ping_ms": res["latency_ms"]` và trả kèm `"latency_ms": res["latency_ms"]`; test `test_probe_provider_endpoint_failure_updates_latency_and_clears_stale_ping`.
- **BUG-17 (`High` — `ui/src/screens/screen-studio-drag.ts:6-10,32-44`):** Dùng selector `.nh-leg-card__drag` không khớp `.nh-leg-card__handle`, lệch chỉ số khi kéo tiến và gọi `insertBefore`/`moveBefore` trực tiếp gây hỏng DOM Lit. Khớp `.nh-leg-card__handle`, tính slot chèn theo ranh giới và bỏ thao tác DOM thủ công để Lit render lại qua `onReorder`; test `UI-01` (`ui/src/__tests__/ui-bugfixes.test.ts`).
- **BUG-18 (`High` — `ui/src/screens/screen-logs.ts:716-718`):** Mapper attempt xem `status_code=0` (timeout/SSRF) và `status_code=200` có `stream_error` là `"ok"` màu xanh, che mất badge chặng lỗi. Kiểm tra thêm `Boolean(a.error_class) || Boolean(a.error_message)` khi xác định `outcome`; test `UI-02` (`ui/src/__tests__/ui-bugfixes.test.ts`).
- **BUG-19 (`High` — `ui/src/main.ts:289-301`, `ui/src/screens/screen-logs.ts:179-305,649-653`):** Điều hướng từ Dashboard sang Logs đánh rơi `logView`, `openRequestId` và `openTurnKey`. Gắn prop + `@nh-logs-nav-consumed`, xử lý `willUpdate`/`updated`, mở `#logs-detail-dlg` và bung `<nh-turn-row>`; test `UI-03` (`ui/src/__tests__/ui-bugfixes.test.ts`).
- **BUG-20 (`Medium`, Security — `ui/src/screens/screen-providers.ts:144-210,452-460`, `ui/src/components/providers/masked-secret/nh-masked-secret.ts:70-77`):** Plaintext API key còn đọng trong `this.revealed`/`.sr-only` sau 30s auto-mask hoặc `_copyKey()`, bỏ qua kiểm toán `POST /api/keys/{id}/reveal` lần sau. Lắng nghe `@nh-secret-hide`, xóa `revealed` trong `disconnectedCallback()`, phát `nh-secret-hide` khi bấm `Ẩn` và giữ `_copyKey()` không lưu state; test `UI-09` (`ui/src/__tests__/ui-bugfixes.test.ts`).

### Fixed — 15 bug từ đợt audit trước (commit `7147857`, chi tiết: [`docs/BUG-AUDIT-0.3.8.md`](docs/BUG-AUDIT-0.3.8.md))

- **B01/B02** `L0_foundation/crypto_aead`: `redact_secrets` không còn rò đuôi secret chứa `\"`; che thêm `password=…`, `key=value` đứng đầu chuỗi/form body, và `scheme://user:pass@host`.
- **B03** `L1_persistence/sqlite_log_writer`: flush bắt mọi `Exception` — một item hỏng không còn làm worker chết vĩnh viễn / treo `done_fut`.
- **B04** `L0_foundation/ssrf_ip_policy`: chặn IPv6 site-local `fec0::/10`.
- **B05/B07** `L3_protocol_bridge/log_event_codec`: redaction theo tên khóa (`*token*` trừ bộ đếm `*_tokens`, `cookie`, `authorization`, `credential`, `bearer`) cho mọi kiểu giá trị; `cap_json_bytes` luôn ≤ `max_bytes`.
- **B06** `L3/upstream_exec_types`: `stream_slot_wait_sec=0` không còn 503 khi còn slot trống.
- **B08** `L3/sse_event_hub`: payload không serialize được (`datetime`) không còn giết luồng SSE (`default=str`).
- **B09** `L3/outbound_wire_headers`: bỏ header provider có tên không phải RFC token.
- **B10** `L2/error_script_classifier`: HTTP 429 `insufficient_quota|insufficient_balance|payment_required` → `key_exhausted` (hoặc `provider_quota_exhausted` với subscription).
- **B11** `L2/error_script_rules`: `cooldown_key(0s)` bị từ chối như dạng mapping.
- **B12** `L2/draft_diff_engine`: override capability thiếu `mode` không còn báo thay đổi giả; báo thêm thay đổi `supported`.
- **B13** `L2/error_script_classifier` + `routing_selector`: `reset_day` không phải số mặc định `1` thay vì `ValueError`.
- **B14/B15** `tests/atoms/test_arch_guard.py` (`data/nh_router.db` chỉ fail khi git-tracked) & `tests/atoms/test_L2_capability_and_gate.py` (`"VISION Block"` khớp `ATOM.md`), kèm `tests/atoms/test_bugfix_0_3_8.py` (15 test hồi quy).

### Changed & Verified (`0.3.8`)
- Nâng phiên bản đồng bộ `0.3.7` → **`0.3.8`** tại [`app/__init__.py`](app/__init__.py), [`pyproject.toml`](pyproject.toml), [`ui/package.json`](ui/package.json), rebuild `ui/dist/` (`UI_VERSION = "0.3.8"`), đồng bộ [`SPEC.md`](SPEC.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`app/AGENTS.md`](app/AGENTS.md), [`ui/AGENTS.md`](ui/AGENTS.md) và `ATOM.md` các atom liên quan.
- **Tồn đọng kiểm toán `45` bug (`2026-11-25`):** Sau khi vá `BUG-01..BUG-20`, `25` bug còn lại (`REM-01..REM-25`) cùng `4` điểm phụ nhỏ (`EX-01..EX-04`) đã được lưu đầy đủ cho các phiên sau tại [`docs/BUG-BACKLOG-0.3.8.md`](docs/BUG-BACKLOG-0.3.8.md).
- **Docs giữ nguyên (không bị ảnh hưởng):** `docs/guides/*`, `docs/design/*`, `skills/routing-studio-agent/SKILL.md`, `docs/BACKEND-REBUILD-PLAN.md`, `docs/backend/*` không thay đổi CLI 22 tools, schema DB, hay design tokens WCAG nên không cần sửa.
- **Ghi chú Guard `Rule B10` (`test_b10_ui_untouched`):** `test_arch_guard.py::test_b10_ui_untouched` kiểm tra `git diff`/`git status` trên `ui/` luôn rỗng (phục vụ rule khóa `ui/` khi dev thuần Backend); khi phiên `0.3.8` sửa `ui/src/` & `ui/package.json` chưa commit, `test_b10_ui_untouched` fail đúng thiết kế cho tới khi commit.

## [0.3.7] - 2026-11-24

> Agent: **Antigravity** · Session Ref: `520ba042`

### Added & Changed — Zero-Content 4-Stage Wire Trace, Self-Heal & Nâng Cấp Toàn Diện Logs UI / Turns (`2026-11-24`)

- **Added — Kiểm tra Wire 4 chặng & Self-Heal tại `<protocol-bridge>` (`src/protocol_bridge/wire_trace.py`, `turn_state.py`, `__init__.py` → `41` exports):**
  - Bổ sung `WireTraceViolationError`, `summarize_protocol_wire()` và `StreamWireObserver` tổng hợp schema JSON + timeline SSE run-length collapsed cho 4 giao thức (`openai`, `anthropic`, `openai_responses`, `gemini_v1beta`) mà tuyệt đối không giữ nội dung prompt/text/tool arguments/secret (Zero-Content).
  - Tự sửa runtime (`allow_heal = not self._tap_passthrough`, bảo toàn byte-by-byte Tap Mode `S20` và cấm phát terminal giả sau `terminal_error` / `RC09`), đồng thời hỗ trợ `strict_wire=True` cho CI/test.
- **Added — Atom #100 `L3_protocol_bridge/wire_trace_recorder` (`100/100 APPROVED`) & đường ống chẩn đoán Backend (`app/atoms/L3_protocol_bridge/`, `L1_persistence/`):**
  - Tạo mới [`wire_trace_recorder/atom.py`](app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py) (`220` LOC): `classify_error_stage()`, `build_wire_trace_payload()`, `record_wire_trace_event()` ghi luôn-bật `NH_WIRE_TRACE` (`INFO`, retention `7` ngày) hoặc `NH_WIRE_ANOMALY` (`WARNING`, giữ `60` ngày, tính vào `drift_count`) thông qua `log_event_codec`, `stream_log_flusher` và `repo_logs_diagnostics.purge_diagnostic_and_system_logs()`.
  - Đấu nối vào [`upstream_exec_types`](app/atoms/L3_protocol_bridge/upstream_exec_types/atom.py), [`stream_sse_consumer`](app/atoms/L3_protocol_bridge/stream_sse_consumer/atom.py), [`stream_live_sse`](app/atoms/L3_protocol_bridge/stream_live_sse/atom.py), và [`stream_and_response_bridge`](app/atoms/L3_protocol_bridge/stream_and_response_bridge/atom.py) (không đánh nhầm `NH_WIRE_ANOMALY` trên phản hồi lỗi HTTP `>= 400`).
  - Làm giàu `query_turn_logs()` trong [`repo_logs_query/atom.py`](app/atoms/L1_persistence/repo_logs_query/atom.py) trả thêm `request_types`, `src_proto`, `protocol`, `warning_count`, `drift_count`, `error_classes`, `gate_blocked_count`, `client_4xx_count`, `unassigned_count`, `client_disabled_count`, `disconnected_count`.
- **Added & Changed — Logs UI (`Theo Request`, `Theo Lượt prompt`) & Modal Chi Tiết Wire Trace ([`screen-logs.ts`](ui/src/screens/screen-logs.ts), [`nh-turn-row.ts`](ui/src/components/logs/turn-row/nh-turn-row.ts), [`nh-attempt-list.ts`](ui/src/components/logs/attempt-list/nh-attempt-list.ts), [`format-vi.ts`](ui/src/lib/format-vi.ts), [`app.css`](ui/src/styles/app.css)):**
  - Cột `Loại` dùng badge chuẩn Dashboard (`TEXT + TOOL`, `VISION`, `SINH ẢNH`, `SINH VIDEO`); cột `Tokens / Cache` hiển thị `In | Out | Cache | %`; cột `Đường đi / Nguồn lỗi` gắn badge phân loại nguồn lỗi (`AND-Gate chặn`, `Client 4xx`, `Client ngắt (499)`, `Upstream Timeout`, `Đứt luồng SSE`, `Upstream 429/5xx`, `SSRF chặn`, `Đã cứu`) và cảnh báo `⚠ Wire (N)`.
  - Tab **Theo Lượt prompt** & danh sách request con hiển thị đầy đủ tag `LOẠI`, tag giao thức (`OAI→GEM`), nguồn lỗi, `⚠ Wire`, `In | Out | Cache | %` và chi phí VND.
  - Modal chi tiết `#logs-detail-dlg` gọi song song `/api/logs/requests/{id}/diagnostics` để hiển thị panel **Kiểm tra Wire 4 chặng (Zero-Content)** (`1. Client Req` → `2. Upstream Req` → `3. Upstream Res` → `4. Client Res`), timeline SSE, danh sách bất thường/tự vá và các sự kiện chẩn đoán khác; giữ nguyên không thêm cài đặt timeout trên UI (dùng chung `300s` + `NH_ROUTER_UPSTREAM_READ_TIMEOUT`).
- **Tests & Docs (`0.3.7`):**
  - Tạo [`tests/atoms/test_L3_wire_trace_recorder.py`](tests/atoms/test_L3_wire_trace_recorder.py) (`4/4` PASS), cập nhật `test_L4a_cli_runtime.py` (`41` exports), `test_L1_repo_logs_query.py` (`5/5`), `test_L1_repo_logs_diagnostics.py` (`3/3`), `test_L3_stream_and_response_bridge.py` (`17/17`), `ui/src/__tests__/nh-turn-row.test.ts` (`2/2`) và `ui/src/__tests__/screens.test.ts` (`10/10`); Vitest đạt `110/110` (`34` files) + `npm run build` PASS.
  - Đồng bộ phiên bản `0.3.7` tại [`app/__init__.py`](app/__init__.py), [`pyproject.toml`](pyproject.toml), [`ui/package.json`](ui/package.json), [`SPEC.md`](SPEC.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`app/AGENTS.md`](app/AGENTS.md), [`ui/AGENTS.md`](ui/AGENTS.md), [`docs/backend/LOGGING-SPEC.md`](docs/backend/LOGGING-SPEC.md) và các `ATOM.md` liên quan.
  - **Docs giữ nguyên (không bị ảnh hưởng):** [`docs/guides/USER-GUIDE.md`](docs/guides/USER-GUIDE.md), [`docs/guides/CLI-GUIDE.md`](docs/guides/CLI-GUIDE.md), [`docs/guides/OPERATIONS.md`](docs/guides/OPERATIONS.md) (đã đồng bộ ở `0.3.6`), [`docs/design/*`](docs/design/UI-SPEC.md), [`skills/routing-studio-agent/SKILL.md`](skills/routing-studio-agent/SKILL.md), [`docs/BACKEND-REBUILD-PLAN.md`](docs/BACKEND-REBUILD-PLAN.md), [`docs/backend/ATOM-DEV-GUIDE.md`](docs/backend/ATOM-DEV-GUIDE.md), [`docs/backend/LOGGING-IMPLEMENTATION-PLAN.md`](docs/backend/LOGGING-IMPLEMENTATION-PLAN.md), [`docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md`](docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md) không cần chỉnh sửa ở `0.3.7` vì CLI 22 tools, biến môi trường, design tokens WCAG và quy trình build không đổi.

## [0.3.6] - 2026-11-24

> Agent: **Antigravity** · Session Ref: `520ba042`

### Changed & Fixed — Nâng Trần `read_timeout_s` Lên `300s` & Ghi Đúng `latency_ms` Khi Timeout (`2026-11-24`)

- **Changed — Trần chờ phản hồi upstream & cấu hình môi trường ([`bridge_client_pool/atom.py`](app/atoms/L3_protocol_bridge/bridge_client_pool/atom.py), [`app/config.py`](app/config.py), [`app/main.py`](app/main.py)):**
  - Nâng mặc định `BridgePoolConfig.read_timeout_s` từ `120.0`s lên **`300.0`s** để tránh cắt sớm kết nối khi upstream hoặc proxy trung gian (như `antitools` khi fallback nội bộ `Daily` + `Sandbox` với prompt lớn `> 105k` tokens) mất quá 120 giây mới trả byte đầu tiên.
  - Bổ sung `Settings.upstream_read_timeout_sec` đọc biến môi trường **`NH_ROUTER_UPSTREAM_READ_TIMEOUT`** (mặc định `300.0`, kiểm tra `> 0` và hữu hạn trong `__post_init__`), và truyền vào `init_bridge_pool(BridgePoolConfig(read_timeout_s=live_settings.upstream_read_timeout_sec))` trong `app/main.py` lifespan.
- **Fixed — `request_attempts.latency_ms = 0.0` khi timeout hoặc lỗi mạng ([`upstream_http_probe/atom.py`](app/atoms/L3_protocol_bridge/upstream_http_probe/atom.py)):**
  - Trong `send_upstream_attempt()`, khởi tạo `t0: float | None = None` (reset đầu mỗi vòng `r_idx`) và tính `ms = (time.perf_counter() - t0) * 1000.0` trong nhánh `except (SsrfBlockedError, httpx.HTTPError, TimeoutError, OSError)` nếu lỗi xảy ra sau khi bắt đầu gửi HTTP (khi bị chặn SSRF trước khi gửi vẫn giữ `0.0`).
  - Trong `probe_target_http()`, đo thời gian thực tế `t_probe = time.perf_counter()` để trả về `latency_ms` đúng thay vì `0.0` khi probe timeout/lỗi.
- **Tests & Docs (`0.3.6`):**
  - Bổ sung `test_default_read_timeout_300s_and_env_override` tại [`tests/atoms/test_L3_bridge_client_pool.py`](tests/atoms/test_L3_bridge_client_pool.py) và `test_send_upstream_attempt_and_probe_record_elapsed_latency_on_timeout` + assertion `ms_ssrf == 0.0` tại [`tests/atoms/test_L3_upstream_http_probe.py`](tests/atoms/test_L3_upstream_http_probe.py).
  - Đồng bộ phiên bản `0.3.6` tại [`app/__init__.py`](app/__init__.py), [`pyproject.toml`](pyproject.toml), [`ui/package.json`](ui/package.json), [`SPEC.md`](SPEC.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`app/AGENTS.md`](app/AGENTS.md), [`docs/guides/OPERATIONS.md`](docs/guides/OPERATIONS.md), [`ATOM.md`](app/atoms/L3_protocol_bridge/bridge_client_pool/ATOM.md), [`ATOM.md`](app/atoms/L3_protocol_bridge/upstream_http_probe/ATOM.md) và rebuild `ui/dist/`.

## [0.3.5] - 2026-11-24

> Agent: **Antigravity** · Session Ref: `520ba042`

### Fixed — Gom Nhóm Tự Động Theo Lượt Prompt (`payload:user_turn`) Cho Các Coding Agent (`2026-11-24`)

- **Fixed phân mảnh từng request thành lượt riêng (`app/atoms/L3_protocol_bridge/inbound_session_freeze/atom.py`, `236` LOC `<= 250`):**
  - Trước đây, các coding agent như `zcode`, Cursor, Cline, Codex, Claude Code hay Gemini CLI không gửi custom header `x-turn-id` / `x-claude-turn-id` hay `payload.metadata.turn_id` khiến `resolve_turn_id()` rơi ngay xuống `turn_source="fallback"` (`turn_id="single_<request_id>"`) — làm mỗi HTTP request trong cùng một vòng lặp tool call hiển thị thành một lượt rời trên tab **Theo Lượt prompt** của trang Logs & Dashboard.
  - Bổ sung bước suy diễn `payload:user_turn` (mức ưu tiên #3 sau header & `metadata.turn_id`) cho cả 4 giao thức (`messages[]` của OpenAI Chat & Anthropic, `input` str/list của OpenAI Responses, `contents[]` của Gemini `v1beta`): chuẩn hóa nội dung user message cuối (strip `cache_control`, gom block text thuần, bỏ qua message trả kết quả tool `tool_result`/`functionResponse`), đếm số user turn `N` và băm SHA-256 rút gọn 8 hex thành `turn_<N>_<sha256_8>` (không lưu prompt thô, bảo toàn Zero-Content `G01` và phân biệt khi user gửi lặp lại cùng prompt ở lượt sau).
- **Tests & Docs (`0.3.5`):**
  - Bổ sung test `test_resolve_turn_id_groups_tool_loops_across_all_4_protocols` tại [`tests/atoms/test_L3_inbound_session_freeze.py`](tests/atoms/test_L3_inbound_session_freeze.py) (`3/3` PASS) và mở rộng assertion cross-protocol tại [`tests/atoms/test_L3_inbound_adapter.py`](tests/atoms/test_L3_inbound_adapter.py) (`17/17` PASS).
  - Đồng bộ phiên bản `0.3.5` tại [`app/__init__.py`](app/__init__.py), [`pyproject.toml`](pyproject.toml), [`ui/package.json`](ui/package.json), [`SPEC.md`](SPEC.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`app/AGENTS.md`](app/AGENTS.md), [`docs/backend/LOGGING-SPEC.md`](docs/backend/LOGGING-SPEC.md), [`app/atoms/L3_protocol_bridge/inbound_session_freeze/ATOM.md`](app/atoms/L3_protocol_bridge/inbound_session_freeze/ATOM.md) và rebuild `ui/dist/`. Các tài liệu UI (`ui/AGENTS.md`, `docs/design/*`) và hướng dẫn người dùng khác không thay đổi hành vi UI nên giữ nguyên.

## [0.3.4] - 2026-11-24

> Agent: **Antigravity** · Session Ref: `520ba042`

### Fixed & Changed — Sửa Modal Close, Nút Copy/Input Key, Thu Gọn Inspector, Nhãn Tiếng Việt & Tag Giao Thức `protocol-bridge` (`2026-11-24`)

- **Fixed Modal gom hàng ngang lúc đóng (`ui/src/components/common/dialog/nh-dialog.styles.ts`):**
  - Chuyển `flex-direction: column; gap: 1rem;` lên `dialog.nh-dialog` (không phụ thuộc `[open]`) để giữ bố cục dọc suốt hiệu ứng đóng `allow-discrete` ~120ms, thêm `padding: 0.125rem` cho `.nh-dialog__body`.
- **Fixed nút Sao chép nhảy dòng & ô nhập API Key bị che focus (`ui/src/components/providers/masked-secret/`, `ui/src/screens/screen-providers-dialogs.ts`):**
  - Khóa `flex-wrap: nowrap` và `white-space: nowrap` cho token chưa mở; phản hồi ngay trên nút (`Sao chép` → `Đã chép` trong `min-width: 5.5rem`) và ẩn `role="status"` bằng `.sr-only` để không đẩy hàng trên trang Clients.
  - Sửa `.copyable=${false}` trong modal `#key-dlg`, giãn input full chiều ngang modal với `outline-offset: 0`, và dùng nhãn `.nh-form-field`.
- **Changed Studio Inspector gọn nhẹ, ưu tiên tên Leg user đặt & đổi nhãn Diff/Commit (`ui/src/screens/screen-studio.ts`, `screen-studio-dialogs.ts`, `nh-error-script-dialog.ts`, `screen-providers.ts`, `screen-clients.ts`, `ui/src/styles/app.css`):**
  - Hiển thị tên Leg do người dùng đặt làm tiêu đề chính (`ANT-1` là badge phụ) ở Inspector & Providers; rút gọn 5 cổng năng lực thành dạng hàng ngang gọn; bỏ 2 ô nhập Context/Output lặp lại trong Inspector và thay bằng dòng tóm tắt kèm link `Sửa ở Providers →`; đưa nút `Xóa` Template lên thanh công cụ của từng lane.
  - Đổi toàn bộ nhãn `Diff` / `Commit` / `nháp` sang tiếng Việt tự nhiên (`Xem thay đổi`, `Áp dụng`, `Hủy thay đổi`, `Chưa áp dụng`, `Lưu kịch bản`).
- **Added rút gọn giữa tên Client & hiển thị chiều dịch giao thức `protocol-bridge` (`ui/src/lib/format-vi.ts`, `screen-logs.ts`, `nh-attempt-list.ts`, `screen-dashboard.ts`, `app/atoms/L1_persistence/schema_statements/atom.py`, `repo_logs_write/atom.py`, `repo_logs_metrics/atom.py`, `L3_protocol_bridge/`):**
  - Bổ sung cột migration `request_logs.src_proto` (21 column migrations), ghi đầy đủ từ `stream_and_response_bridge` và `stream_live_sse`, trả kèm trong `live_activity.requests` (`repo_logs_metrics`).
  - Hiển thị tag giao thức (`OAI→GEM`, `ANT`, `RESP→ANT`…) tại bảng Logs, chi tiết Attempt, và cột mới thứ 12 trên bảng `Hoạt động trực tiếp` của Dashboard; rút gọn giữa tên Client dài qua `truncateMiddle` (giữ tooltip đầy đủ).
- **Version Sync (`0.3.4`):** Đồng bộ `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `CHANGELOG.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md` và rebuild `ui/dist/`.

## [0.3.3] - 2026-11-24

> Agent: **Antigravity** · Session Ref: `520ba042`

### Changed & Fixed — Cân Đối Bố Cục & Căn Cột Bảng `Hoạt động trực tiếp` (`2026-11-24`)

- **Cân đối 2 cột & căn cột thẳng hàng trên Dashboard (`ui/src/styles/app.css`, `ui/src/screens/screen-dashboard.ts`):**
  - Cập nhật `.nh-grid-live-split` sang tỷ lệ `minmax(0, 1.8fr) minmax(18.5rem, 1fr)` (chuyển 1 cột tại `@media (max-width: 1080px)`), loại bỏ khoảng trống thừa giữa phần định danh request và cụm số liệu.
  - Áp dụng CSS Grid cố định 11 cột (`.nh-live-req-grid`) dùng chung cho dòng tiêu đề mới `.nh-live-req-head` (`Giờ`, `Loại`, `Client`, `Đường đi`, `Mã`, `Trễ`, `Vào`, `Cache`, `Ra`, `Cache %`, `Chi phí`) và từng hàng `.nh-live-row`, bọc cuộn ngang `.nh-live-req-scroll` và dùng `tabular-nums` căn phải cho cột số, căn giữa cho badge mã HTTP (giữ nguyên `isGateBlocked` màu vàng).
  - Cải tiến cột `LƯỢT PROMPT MỚI NHẤT`: thêm helper `_formatTurnLabel` rút gọn `single_req-<uuid>` thành `Lượt đơn #<6 ký tự cuối>` (giữ nguyên `turn_id` đầy đủ trong `title`), khóa dòng tiêu đề 1 dòng có `…` (`.nh-turn-live-top`) để badge trạng thái `LIVE` / `Xong` / `Lỗi` luôn ghim mép phải, và tách `.nh-turn-live-meta` để tổng chi phí luôn thẳng mép phải.
- **Cập nhật Unit Test Dashboard (`ui/src/__tests__/screens.test.ts`):**
  - Bổ sung turn mẫu `single_req-4852a071b0a2462e976696446aa81d61` và kiểm tra `.nh-live-req-head` / `.nh-live-row` đủ 11 cột cùng nhãn rút gọn `Lượt đơn #a81d61`.
- **Version Sync (`0.3.3`):** Đồng bộ `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `CHANGELOG.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md` và rebuild `ui/dist/`.

## [0.3.2] - 2026-11-24

> Agent: **Antigravity** · Session Ref: `520ba042`

### Fixed & Added — Tailscale Serve HTTPS (`--no-proxy-headers`), Dashboard v5, Providers UX & Clients Copy URL (`2026-11-24`)

- **Fixed Tailscale Serve Control-Plane 403 (`TAILNET-01`):**
  - `app/atoms/L4a_cli/cli_tray_daemon/atom.py` (`build_uvicorn_cmd`) & `app/atoms/L4a_cli/cli_system_commands/atom.py` (`_cmd_serve`): tắt middleware `proxy_headers` của Uvicorn (`--no-proxy-headers` / `proxy_headers=False`) để `request.client.host` giữ đúng địa chỉ kết nối TCP thật (`127.0.0.1` từ `tailscaled` cục bộ), không bị `X-Forwarded-For` từ Tailnet peer IP làm `build_ui_admin_context` báo `403 UI admin requires loopback client`.
  - `app/atoms/L0_foundation/principal_auth/atom.py`: `verify_same_origin_csrf` chấp nhận `X-Forwarded-Host` khớp `Origin`/`Referer` chỉ khi `is_loopback_client(client_host)` là `True` và host khớp `NH_ROUTER_LOCAL_ORIGIN_REGEX`.
  - `app/atoms/L4a_cli/cli_tray_daemon/atom.py`, `cli_tray_app/atom.py`, `cli_tray_platform/atom.py`: thêm trường `tailnet_host` vào `TrayConfig` (tự sinh `NH_ROUTER_LOCAL_ORIGIN_REGEX` cho Tray daemon và bảo toàn khi lưu hộp thoại Cấu hình).
- **Added Providers Leg/Key UX (`docs/PROVIDERS-LEG-KEY-UX-CHANGE.md`):**
  - `app/atoms/L1_persistence/repo_catalog_legs/atom.py`: mở `supported: True` mặc định cho cả 5 cổng (`TEXT`, `TOOL`, `VISION`, `IMAGE`, `VIDEO`).
  - `app/atoms/L1_persistence/repo_catalog_creds/atom.py` & `L4b_http/http_catalog_keys/atom.py` & `http_catalog_legs/atom.py`: thêm `clone_leg_credential`, `clone_leg_credentials_from_leg`, hỗ trợ `copy_from_cred_id` và `copy_keys_from_leg_id` / `copy_from_cred_ids` khi tạo Leg mà không lộ plaintext.
  - `ui/src/screens/screen-providers.ts` & `screen-providers-dialogs.ts`: khai báo 5 cổng ngay trong form Leg, nút `Nhân bản` Leg kèm Key, dropdown chép nhanh Key cùng Provider, và nối `@nh-secret-copy-request`.
- **Changed Dashboard v5 (`ui/src/screens/screen-dashboard.ts`, `ui/src/styles/app.css`, `app/atoms/L1_persistence/repo_logs_metrics/atom.py`):**
  - Nâng cấp bố cục theo `dashboard-v5-light-current.svg` & `PAGE-DASHBOARD.md`: thẻ KPI Cache Hit teal / Lỗi đỏ kèm 2 dòng phụ, panel `Hoạt động trực tiếp` toàn bề rộng 2 cột (`REQUEST MỚI NHẤT` + `LƯỢT PROMPT MỚI NHẤT` + nút `Tạm dừng / Dõi tiếp`), hàng `ChartTile` + `CẦN CHÚ Ý`, và hàng 4 ô đáy (`Theo client`, `Theo dây`, `Theo provider · số dư ví`, `Top leg`).
- **Added Clients Proxy URL Copy Bar (`ui/src/screens/screen-clients.ts`):**
  - Hiển thị sẵn URL theo `window.location.origin` (`/v1` cho OpenAI/Cursor/Cline/Codex và Base URL cho Claude Code/Gemini) kèm nút sao chép 1 chạm.
- **Version Sync (`0.3.2`):** Đồng bộ `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `CHANGELOG.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md` và rebuild `ui/dist/`.

## [0.3.1] - 2026-11-24

> Agent: **Antigravity** · Session Ref: `1997f774`

### Added & Changed — Quy Tắc Bắt Buộc Nâng Phiên Bản & Hiển Thị Rõ Version Trên System Tray / Web UI (`2026-11-24`)

- **Rules & Docs Sync (`AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, `tests/test_design_spec.py`):**
  - Thêm mục **§0 (`MANDATORY VERSION BUMP RULE`)** vào `AGENTS.md` (trỏ từ `app/AGENTS.md` và `ui/AGENTS.md`): mọi chỉnh sửa mã nguồn (`app/**`, `ui/src/**`, `scripts/**`, manifest) **bắt buộc** nâng `SemVer` đồng bộ qua `app/__init__.py` (`app.__version__`), `pyproject.toml`, `ui/package.json` (+ `npm run build` `ui/dist/`), docs (`SPEC.md`, `CHANGELOG.md`, `README.md`, `*AGENTS.md`).
  - Bổ sung test guard `test_version_single_source_of_truth_synced` trong `tests/test_design_spec.py` (`14` tests) kiểm tra đồng bộ tự động giữa code, manifest và tài liệu.
- **Single Source of Truth (`app/__init__.py`, `app/config.py`, `pyproject.toml`, `ui/package.json`):**
  - Nâng đồng bộ lên **`0.3.1`**; chuyển `Settings.version` & `Settings.frontend_version` trong `app/config.py` sang đọc trực tiếp từ `app.__version__` (qua `import app` tuân thủ `B4`).
- **System Tray (`L4a_cli/cli_tray_daemon`, `cli_tray_app`, `cli_tray_platform`):**
  - Thêm `STATUS_TEXT`, `format_tray_status_title`, `format_tray_version_line` trong `L4a_cli/cli_tray_daemon/atom.py` (`241L`, `4/4` PASS).
  - Cập nhật `TrayAppController` (`L4a_cli/cli_tray_app/atom.py`, `246L`, `4/4` PASS): thêm dòng `Phiên bản: vX.Y.Z · rN` vào menu khay (cảnh báo `Server v... ≠ Tray v...` nếu lệch), gắn version lên tiêu đề notification `_notify`, thông báo `on_doctor()`, và sửa `poll_once()` để gọi `update_menu()` khi đổi version/`routing_version` ngay cả khi `state` giữ nguyên `"running"`.
  - Cập nhật `open_settings_dialog` (`L4a_cli/cli_tray_platform/atom.py`, `241L`, `4/4` PASS): hiển thị `Cấu hình NH Router v0.3.1` trên tiêu đề cửa sổ và `Phiên bản v0.3.1` ở thanh đáy hộp thoại.
- **Web UI (`ui/vite.config.ts`, `ui/src/main.ts`, `ui/src/styles/app.css`, `ui/src/__tests__/`):**
  - Nhúng `__NH_UI_VERSION__` từ `ui/package.json` khi build Vite; thay thế fallback cứng `"v0.2.0"` bằng `UI_VERSION`; cập nhật `document.title` và badge `.nh-version-badge` trên topbar (hiển thị `UI v0.3.1` khi offline, `v0.3.1 · rN` khi khớp `/health`, hoặc badge `warning` **`BE v... ≠ UI v...`** khi cache trình duyệt / `ui/dist/` lệch Backend); tự làm mới `/health` mỗi lần SSE chuyển sang `connected` để phát hiện Backend mới ngay sau khi restart; cho phép `.nh-topbar` wrap sạch ở màn hình hẹp.
- **Tests & Verify (`2026-11-24`):**
  - Backend targeted pytest (`test_L4a_cli_tray_daemon.py`, `test_L4a_cli_tray_app.py`, `test_L4a_cli_tray_platform.py`, `test_L4b_http_health_sse.py`, `tests/test_design_spec.py`): **`36/36` PASSED (`12.86s`, `0` skipped)**.
  - Arch Guard (`test_arch_guard.py -k "not test_b10_ui_untouched"`): **`8/9` PASSED** (`B1–B4, B6–B9` PASS; `test_b5` chỉ fail tại kiểm tra file DB runtime `data/nh_router.db` đang phục vụ daemon).
  - Frontend (`tsc --noEmit` + `vitest run src/__tests__/app.test.ts src/__tests__/screens.test.ts src/__tests__/regressions.test.ts` + `npm run build` → `ui/dist/`): **`19/19` Vitest PASSED (`13.25s`, `3/3` files)**, `vite build` (`149` modules, `4.06s`) exit `0` nhúng `"0.3.1"`, `nhctl --json doctor` trả `config.version == "0.3.1"`.

### Fixed & Enhanced — Form Leg Max Output/Context, Nhãn Toggle Năng Lực & Kiểm Tra Lệch Cổng Xuyên Trang (`2026-11-24`)

- **Fixed Backend (`L2_domain/draft_validator`, `L2_domain/draft_ops_legs`, `L4b_http/http_catalog_legs`):**
  - `app/atoms/L2_domain/draft_validator/atom.py` (`229L`): sửa false-positive ở Rule 4 (`cat_sup is False and mode == "allow"`), tránh chặn nhầm mọi commit (kể cả gán template ở trang Clients) khi leg đã bị tách lệch `catalog_capabilities.<cap>.supported = False` nhưng `capabilities.<cap>.mode == "block"`.
  - `app/atoms/L2_domain/draft_ops_legs/atom.py` (`216L`): `set_attribute` giữ `supported = cat_sup and cur_sup` để không làm lệch `supported` so với `catalog_capabilities`.
  - `app/atoms/L4b_http/http_catalog_legs/atom.py` (`110L`): `PATCH /api/legs/{leg_id}` nâng `allow_context_up_to` / `allow_output_up_to` theo `max_*` khi trước đó không khóa hẹp (`cur_al == cur_mx`), và tự đồng bộ `catalog_capabilities.<cap>.supported = True` khi `capabilities` được bật `supported=True`.
- **Enhanced & Fixed UI (`ui/src/screens/`, `ui/src/lib/draft-store.ts`, `ui/src/styles/app.css`, `ui/dist/`):**
  - `screen-providers-dialogs.ts`, `screen-providers.ts`: bổ sung đủ 4 ô số (`Max context tối đa`, `Cổng cho phép context tới`, `Max output tối đa`, `Cổng cho phép output tới`) kèm tự đồng bộ hợp lý khi tăng/giảm `max_*` và kiểm tra biên inline; thêm công tắc `enabled` trên Leg và `status` (`active`/`paused`) trên Provider; gửi đủ `catalog_capabilities` khi lưu Leg; hiển thị rõ nhãn tên + mô tả tiếng Việt cạnh 5 công tắc năng lực (`TEXT`, `TOOL`, `VISION`, `IMAGE`, `VIDEO`).
  - `screen-studio.ts`, `screen-studio-dialogs.ts`: bổ sung đầy đủ cả 5 công tắc năng lực (thêm `VIDEO`) kèm nhãn chữ rõ ràng, khóa cổng không hỗ trợ theo `catalog_capabilities`, thêm 2 ô chỉnh nhanh `allow_context_up_to` / `allow_output_up_to` trong Inspector, cảnh báo Provider tạm dừng / thiếu Key trên thẻ Leg (`key-count` fallback `0`) & cảnh báo lệch khi Leg mở `VISION`/`IMAGE`/`VIDEO` nhưng Client chưa nối; mở rộng dialog Mô phỏng thêm `has_tool`, `estimated_context_tokens`, `requested_max_output` và chi tiết từng bước `steps`.
  - `screen-clients.ts`, `draft-store.ts`: kiểm tra chéo Client ↔ Template ↔ Leg (`analyzeClientSlotGate`) phát hiện cả 2 chiều lệch — **mở ở Client nhưng chặn 100% ở Leg** (tắt / tạm dừng / thiếu key / block capability / block `TOOL`) và **mở ở Leg nhưng chưa nối ở Client** (`422 unassigned_type`) kèm nút 1-click `"Nối → <template>"`; `commitActiveDraft` đọc kết quả `/validate` + đẩy toast cảnh báo `warnings`.
  - `screen-dashboard.ts`, `screen-logs.ts`: gán badge `warning` cho `gate_blocked_all`/`unassigned_type`/`client_disabled` và thẻ cảnh báo `gate_blocked` trên Dashboard; `parseHops` tô trạng thái `gate-blocked` cho hop `(gate)` trên Logs.
- **Tests & Build (`2026-11-24`):**
  - Backend targeted pytest (`test_L1_repo_catalog_legs.py`, `test_L1_repo_catalog_clients.py`, `test_L2_draft_validator.py`, `test_L2_draft_ops_legs.py`, `test_L2_draft_verify_commit.py`, `test_L4b_http_catalog_legs.py`): **`33/33` PASSED (`17.63s`)**.
  - Arch Guard (`test_arch_guard.py -k "not test_b10_ui_untouched"`): **`8/9` PASSED** (`B1–B4, B6–B9` PASS; `test_b5` fail duy nhất do file DB runtime `data/nh_router.db` đang phục vụ daemon).
  - Frontend (`tsc --noEmit` + `vitest run src/__tests__/screens.test.ts src/__tests__/regressions.test.ts src/__tests__/nh-segmented.test.ts` + `npm run build` → `ui/dist/`): **`20/20` Vitest PASSED (`14.98s`)**, `tsc` & `vite build` (`149` modules, `10.84s`) exit `0`.

---

## [0.3.0] - 2026-11-24

> Agent: **Antigravity** · Session Ref: `4cb84e54`

### Added & Changed — Hệ Thống Ghi Log Khoa Học `v0.4.0` & Tích Hợp `protocol-bridge` (`2026-11-24`)

- **Added (`8` Micro-Atoms mới → tổng `99/99` APPROVED, `L0:6, L1:21, L2:21, L3:20, L4a:15, L4b:16`):**
  - `app/atoms/L0_foundation/log_correlation/`: correlation `contextvars` (`bind_log_context`, `TraceEventCollector`, `utc_iso_ms`, `NH_*` codes, cấp độ debug/file config).
  - `app/atoms/L1_persistence/schema_logging_ddl/`: DDL bổ sung 3 bảng logging (`diagnostic_events`, `system_events`, `schema_migrations`) + indexes (`tổng 19 bảng + 23 indexes + 41 DDL statements + 20 column migrations`).
  - `app/atoms/L1_persistence/sqlite_log_writer/`: `AsyncSqliteLogWriter` (`asyncio.Queue` + `asyncio.to_thread`), group-commit qua `done_fut: asyncio.Future[int | None]` cho read-your-writes tức thì ngay sau proxy, callback SSE `request_logged` **strictly post-commit**, backpressure 85%, `write_system_event_sync`, `run_wal_checkpoint_autocommit` ngoài `transaction()`.
  - `app/atoms/L1_persistence/repo_logs_diagnostics/`: truy vấn trace (`get_request_trace_tree`), diagnostic events, system events, `error_class`/`warning_code`/`trace_id`/`since_ts` filters, selective retention (`purge_diagnostic_and_system_logs`) & `purge_oldest_logs_for_size_cap`.
  - `app/atoms/L3_protocol_bridge/log_event_codec/` & `app/atoms/L3_protocol_bridge/log_event_pipeline/`: codec `protocol-bridge` `LogRecord`/`DiagnosticWarning`, Adaptive Zero-Content redaction, `BridgeManagedLogHandler` (`configure_bridge_observability` / `teardown_bridge_observability`), JSONL rotating file handlers (`nh-router.log`, `nh-router-tray.log`) và `poll_sidecar_diagnostics`.
  - `app/atoms/L4a_cli/cli_logs_diagnostics/` & `app/atoms/L4b_http/http_logs_diagnostics/`: CLI `nhctl logs trace|diagnostics|system` + HTTP `GET /api/logs/requests/{request_id}/trace`, `GET /api/logs/diagnostics`, `GET /api/logs/system`.
- **Changed & Security (`Adaptive Zero-Content G01` + `499` + Control-Plane Audit):**
  - `app/config.py`: thêm `log_queue_maxsize`, `log_file_max_bytes`, `log_file_backups`, `diag_debug_retention_days`, `max_db_mb`, `log_level`, `log_dir`.
  - `app/main.py` & `app/cli/tray.py`: gắn rotating JSONL handlers, `AsyncSqliteLogWriter` lifecycle + background retention/sidecar loop (`await asyncio.sleep(0.05)` trước loop + bỏ qua `wal_checkpoint` thừa khi DB rỗng), ghi `NH_SYS_STARTUP`, `NH_SYS_CAPABILITY_AUDIT`, `NH_SYS_SHUTDOWN`.
  - `L0/crypto_aead`: mở rộng redact query `key`/`api_key`/`token`, short Bearer (`>= 6` chars) & dict secret keys; `L1/schema_ddl` (`0001_logging_v040` scrub `request_logs.user_prompt = ''` trên DB cũ).
  - `L2/*`, `L3/*`, `L4a/*`, `L4b/*`: phân bổ lý do gate/route/error script vào `TraceEventCollector`; `L3/inbound_session_freeze` thực thi Zero-Content `user_prompt == ""`; `L3/stream_live_sse` & `stream_sse_consumer` bắt hủy stream ghi `499`/`client_disconnected` qua `ShieldedLogFlusher` + `done_fut`; `L4b/http_proxy` gắn `x-trace-id` & ghi từ chối pre-routing; 7 mutation routers + `http_agent_auth` + `http_control_support` ghi audit `NH_CTRL_MUTATION` & `NH_HTTP_CTRL_REJECTED` (key reveal không chứa secret).
- **Tests:**
  - Full pytest sau chỉnh sửa `app/` cuối (`tests/atoms/`, `tests/integration/` gồm `test_logging_concurrency_e2e.py` & `test_logging_migration_and_retention.py`, `tests/test_design_spec.py`, `tests/e2e/`): **`677/679` PASSED (`812.35s`, `0` skipped)**.
  - Cập nhật `tests/e2e/test_tier2_boundaries_and_rc.py` (Option A `q=sess-flt-1` & `q=alpha-needle-term` trả `0` khớp `G01`) và nâng poll `5.0s` ở `tests/atoms/test_L4a_cli_tray_daemon.py` (không sửa `app/`), rồi chạy lại `pytest -v tests/atoms/test_L4a_cli_tray_daemon.py tests/e2e/test_tier2_boundaries_and_rc.py tests/atoms/test_arch_guard.py tests/test_design_spec.py`: **`81/81` PASSED (`185.32s`)**.
  - `nhctl --json map`: `99/99 APPROVED` · `nhctl --json schema`: `22` tools · `nhctl --json doctor`: PASS · `git status --short ui/` rỗng.
- **Docs Sync & Ghi chú tài liệu giữ nguyên:**
  - Cập nhật đồng bộ `AGENTS.md`, `app/AGENTS.md`, `SPEC.md`, `README.md`, `CHANGELOG.md`, `docs/guides/{CLI-GUIDE.md,OPERATIONS.md,USER-GUIDE.md}`, `docs/backend/{LOGGING-SPEC.md,LOGGING-IMPLEMENTATION-PLAN.md}`, và `ATOM.md` các atom thêm/sửa.
  - Giữ nguyên không đổi: `docs/BACKEND-PLAN.md`, `docs/BACKEND-SPEC.md`, `docs/ATOMIC-ARCHITECTURE-RULES.md` (tài liệu legacy `0.2.0` phục vụ `tests/test_design_spec.py`), `docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md` (báo cáo lịch sử M0–M7), `docs/backend/ATOM-DEV-GUIDE.md` (cẩm nang nền `B1–B10`), `ui/**` (`Rule B10`), và `skills/routing-studio-agent/SKILL.md` (`Rule B7`).

### Fixed — `Settings.data_dir` cho System Tray Launcher (`2026-11-24`)
- **Fixed (`app/config.py`, `tests/atoms/test_L4a_cli_tray_app.py`, `L4a_cli/cli_tray_app/ATOM.md`):**
  - Bổ sung trường `data_dir: Path = field(default_factory=_default_data_dir)` vào `Settings` (`app/config.py`), khắc phục `AttributeError: 'Settings' object has no attribute 'data_dir'` khi khởi chạy thực tế `python -m app.cli.tray` / `nhctl tray` (`cli_tray_app` & `cli_tray_platform`), kèm test hồi quy `test_run_tray_resolves_settings_data_dir` (`3/3` PASS).

### Added & Verified — System Tray & Thiết Kế Logo NH Router (`2026-11-24`)
- **Added & Verified — System Tray & Thiết Kế Logo NH Router (`2026-11-24`):**
  - **Code & Logo (`assets/logo/`, `L4a_cli/cli_tray_{icon,daemon,platform,app}`, `L4a_cli/cli_runtime`, `app/cli/tray.py`, `scripts/nh-router-tray.pyw`, `pyproject.toml`):**
    - Thiết kế bộ logo thương hiệu NH Router gồm vector `assets/logo/nh-router-logo.svg` (`512×512`), PNG `nh-router-logo.png`, biểu tượng Windows đa phân giải `nh-router-icon.ico` (`16`–`256px`), và bộ 5 biểu tượng khay hệ thống có chấm trạng thái (`running`, `running_external`, `starting`, `stopped`, `error`) qua Pillow `4×` supersampling + LANCZOS (`L4a_cli/cli_tray_icon`, `195L`, `3/3` PASS).
    - Triển khai quản lý daemon `ManagedRouterProcess` (`L4a_cli/cli_tray_daemon`, `215L`, `3/3` PASS): chạy nền `uvicorn app.main:app` không cửa sổ console (`CREATE_NO_WINDOW`), tạo và giữ khóa Fernet bền vững tại `data/.secret_key`, lưu cấu hình `data/tray_config.json`, xoay vòng `data/logs/nh-router.log`, phát hiện server ngoài (`running_external`), probe `/health` và `/api/internal/reload-snapshot`.
    - Triển khai tích hợp OS & hộp thoại cấu hình (`L4a_cli/cli_tray_platform`, `188L`, `3/3` PASS): bật/tắt tự khởi động Windows `HKCU\...\Run` (`NHRouterTray`), khóa chống trùng `SingleInstanceGuard`, clipboard, mở thư mục/log bằng trình mặc định OS, và hộp thoại `tkinter` cấu hình Host / Port / Bridge Log Level / Loopback / Auto-start.
    - Triển khai menu System Tray đầy đủ tùy chọn (`L4a_cli/cli_tray_app`, `249L`, `2/2` PASS) và đấu nối vào `L4a_cli/cli_runtime` (`138L`, `nhctl tray` kèm `--export-logo-dir`), entrypoint GUI `nh-router-tray` (`[project.gui-scripts]`, optional extra `[project.optional-dependencies].tray`) và launcher `scripts/nh-router-tray.pyw`.
  - **Tests & Kiểm chứng (`2026-11-24`):**
    - Targeted pytest (`test_L4a_cli_tray_{icon,daemon,platform,app}.py` + `test_L4a_cli_runtime.py` + `test_arch_guard.py` + `test_design_spec.py`): **`48/48` PASS** (`0` skipped, gồm `11/11` System Tray atom tests & `test_b10_ui_untouched PASSED`); `python -m app.cli --json map`: **`91/91` APPROVED**; smoke test thực tế khởi chạy `uvicorn app.main:app` qua `ManagedRouterProcess` (`port=19105`) xác nhận sinh `.secret_key`, ghi `logs/nh-router.log`, `/health` `200`, `reload_snapshot()` thành công và `stop()` thoát sạch.
  - **Docs đã đồng bộ:** `README.md`, `SPEC.md`, `CHANGELOG.md`, `AGENTS.md`, `app/AGENTS.md` (`91/91` atoms `APPROVED`), `docs/guides/USER-GUIDE.md`, `docs/guides/CLI-GUIDE.md`, `docs/guides/OPERATIONS.md`, và `ATOM.md` các atom `cli_runtime` + `cli_tray_{icon,daemon,platform,app}`.
  - **Docs đã rà soát giữ nguyên:** `docs/BACKEND-PLAN.md`, `docs/BACKEND-SPEC.md`, `docs/ATOMIC-ARCHITECTURE-RULES.md`, `docs/BACKEND-REBUILD-PLAN.md`, `docs/backend/*`, `docs/design/*`, `ui/AGENTS.md`, `ui/src/components/**/spec.md`, `skills/routing-studio-agent/SKILL.md`, và các `ATOM.md` không liên quan giữ nguyên vì kiến trúc lõi 87 atoms, hợp đồng UI `ui/dist/` và 22 tool `SKILL.md` không thay đổi.

### Fixed & Verified — Vá Lỗi UI/Logs Từ Kiểm Thử Thực Tế Trình Duyệt & Tái Xác Minh E2E (`2026-11-23`)
- **Fixed (`ui/src/components/common/collapsible/`, `ui/src/screens/screen-providers.ts` — `P0`):**
  - Bổ sung render `.actions` bên trong `.nh-collapsible__details-body` (`nh-collapsible__details-actions`) khi dùng `variant="details"`, kèm `flex-wrap: wrap` trên `.nh-collapsible__lane-header` / `.nh-collapsible__actions` (`nh-collapsible.ts`, `nh-collapsible.styles.ts`).
  - Đổi thẻ `<nh-collapsible>` cho từng leg trong `screen-providers.ts` sang `variant="lane"` để nút `+ Key` và `Sửa Leg` hiển thị trực tiếp trên thanh tiêu đề leg.
- **Fixed (`ui/src/screens/screen-providers.ts`, `ui/src/screens/screen-logs.ts`, `ui/src/showcase/stages-common.ts`, `ui/src/lib/format-vi.ts`, `L1_persistence/repo_logs_query` — `P1`):**
  - Chuẩn hóa thuộc tính `.chips` từ `{ id, label }` sang `{ value, label }` đúng hợp đồng `NhQuickFilter` tại `screen-providers.ts`, `screen-logs.ts` và `stages-common.ts`, khắc phục chip lọc không gửi `outcome=` và lỗi nút `Xóa lọc` luôn hiện.
  - Sửa tính tổng token và độ trễ ở chế độ xem theo lượt (`screen-logs.ts`): dùng `t.total_tokens ?? (t.input_tokens + t.output_tokens)` (tránh cộng trùng `cached_tokens`) và truyền `latency-ms=${Math.round(t.latency_ms ?? 0)}`.
  - Sửa công thức `calcCachePct` trong `ui/src/lib/format-vi.ts` tính theo `input_tokens` bao hàm (`Math.min(cached, inp) * 100 / inp`, ví dụ `3200 / 4000 = 80%`) và gắn sẵn `cache_pct = _cache_pct(...)` cho từng request con trong `get_turn_requests` (`app/atoms/L1_persistence/repo_logs_query/atom.py`, `237L`; `ATOM.md`, `app/AGENTS.md`).
- **Fixed (`ui/src/main.ts`, `ui/src/components/app/command-palette/`, `ui/src/components/common/button/`, `ui/src/components/common/select/`, `ui/src/lib/draft-store.ts`, `ui/index.html` — `P2`):**
  - Tách nút `Hộp lệnh` desktop (nhãn theo OS qua `commandShortcutHint()`: `Ctrl+K` trên Windows/Linux, `⌘K` trên macOS) và mobile (`icon-only`), sửa `shortLabel` tab Logs di động thành `"Nhật ký"`, đợi `await this.updateComplete` trong `startViewTransition`, thêm `white-space: nowrap` cho `.nh-button`, và thêm favicon SVG inline trong `ui/index.html`.
  - Loại bỏ mũi tên `<select>` kép trên Chromium bằng rule tách riêng `select.nh-select__control::picker-icon { display: none !important; }` và `::-ms-expand { display: none; }` trong `nh-select.styles.ts`.
  - Vá xử lý lỗi `404 Draft not found` trong `ui/src/lib/draft-store.ts` (`isStaleDraftError` kiểm tra `ApiError.status === 404` / thông điệp backend, tự xóa bản nháp cũ trong `sessionStorage` và tự thử lại một lần nếu bản nháp cũ còn rỗng `changes_count === 0`).
- **Tests, Build & Live Recheck (`2026-11-23`):**
  - Thêm `ui/src/__tests__/regressions.test.ts` (`6` tests) và kiểm chứng child `cache_pct == 50.0` trong `tests/atoms/test_L1_repo_logs_query.py` (`3/3` PASS).
  - Frontend Vitest: **`102/102` PASS** (`34/34` file tests, `16.30s` khi tái xác minh); `npm run build` (`tsc && vite build` → `ui/dist/`): **PASS (`3.21s`)**.
  - Kiểm chứng trình duyệt thực + `mock_upstream.py` + `uvicorn` sau build: xác nhận đơn mũi tên `<select>`, chip lọc `Nhật ký` gửi `outcome=200|recovered|final_error|gate_blocked_only`, lượt `turn-1` hiển thị `4,9k tok · Cache 71% · 226 ms` với request con cached `Cache 80%`, mobile `390×844` Dark mode hiển thị `Nhật ký` với `0px` tràn ngang và `0` lỗi `/favicon.ico` 404 sau khi tải lại bản build mới.
  - Đã đồng bộ `README.md` (badge `102/102`), `SPEC.md` (thêm mục `UI-E2E` trong Bug Fix Matrix), `AGENTS.md`, `ui/AGENTS.md` (`34` file / `102/102` Vitest PASS, `npm run build 3.21s`) và `app/AGENTS.md`.
  - **Docs đã rà soát giữ nguyên:** `docs/BACKEND-PLAN.md`, `docs/BACKEND-SPEC.md`, `docs/ATOMIC-ARCHITECTURE-RULES.md`, `docs/BACKEND-REBUILD-PLAN.md`, `docs/guides/USER-GUIDE.md`, `docs/guides/CLI-GUIDE.md`, `docs/design/*`, `ui/src/components/**/spec.md`, `skills/routing-studio-agent/SKILL.md`, và các `ATOM.md` không đổi phạm vi không cần chỉnh sửa vì giao diện CLI/API hợp đồng chính và đặc tả atom dùng chung không thay đổi.

### Added, Fixed & Verified — Đấu Nối `client_sim`, Vá `AttemptTrace.error_code` & Đánh Giá Chuyên Sâu (`2026-11-23`)
- **Fixed (`L3_protocol_bridge/upstream_exec_types`, `L3_protocol_bridge/upstream_stream_outcome`):**
  - Bổ sung trường `error_code: str = ""` vào `AttemptTrace` (`upstream_exec_types/atom.py`, `239L`) và điền `error_code=str(getattr(net_exc, "code", "") or "")` trong `handle_attempt_failure` (`upstream_stream_outcome/atom.py`, `222L`) để bảo toàn mã lỗi có cấu trúc từ `InvalidProtocolPayloadError` (như `missing_choices`) xuyên suốt quá trình failover/retry.
  - Bổ sung unit test `test_attempt_trace_preserves_invalid_payload_error_code_on_failover` trong `tests/atoms/test_L3_upstream_http_executor.py` (`16/16` PASS).
- **Added (`tests/integration/test_client_sim_external.py`, `tests/integration/test_mock_lab_external.py`):**
  - Triển khai `NhRouterClientSimAdapter` và `create_nh_router_sim_adapter` đấu nối `<protocol-bridge>` `client_sim` (qua `--router-adapter` / `router=`) trực tiếp qua pipeline `L2/L3` của `nh-router` (`outbound_translator` → `inbound_adapter` → `execute_upstream_attempts` / `stream_and_response_bridge` → `StrictMockUpstream`), kèm `3` integration tests cho: (1) full `23/23` scenarios RAM (`252/252` checks, `151` hops, gồm `L6-03` 20-turn omni-protocol inbound×outbound marathon), (2) SQLite WAL logging (gồm `20` dòng `l6_03_omni_marathon`) + `buffer_stream=False` `iter_live_sse_stream` across `16/16` protocol pairs (`L1-02` & `L6-03`), và (3) CLI `python -m client_sim --router-adapter`.
  - Nâng cấp `tests/integration/test_mock_lab_external.py` chạy `41/41` External Live HTTP qua `uvicorn` (lọc `15` profile models, ưu tiên thứ tự leg chaos `["mock-resp-nonstream", "mock-claude-adaptive", "mock-gemini-v4"]`), kiểm chứng SQLite WAL cho `t3_08_omni_chain` (`12/12` `status_code=200`, đủ 4 giao thức) và `chaos_1` (`outcome_category="recovered"`, `4` attempts `(429, "next_leg") → (502, "retry") → (502, "next_leg") → (200, "")`).
- **Verified (`2026-11-23`, lưu toàn bộ artifact tại `<protocol-bridge>\reports\nh-router-eval\`):**
  - `client_sim` via `NhRouterClientSimAdapter`: **`23/23` PASS (`252/252` checks, `151` hops)** — RAM (`3070.235 ms`, `49.18 hops/s`, `p50=1.9543 ms`, `p95=4.2987 ms`, peak `4743.67 KiB`), SQLite WAL 16 threads (`7050.542 ms`, `21.42 hops/s`, `146` `request_logs`, `147` `request_attempts`, `l6_03_omni_marathon` `20/20` `200`, `0` leaked secret canaries) & live `buffer_stream=False` `iter_live_sse_stream` (`L1-02` + `L6-03`).
  - `mock_lab` Live HTTP (`uvicorn` + `NH_BRIDGE_LOG_LEVEL=DEBUG`): **`41/41` External PASS (`234/234` assertions, `8651.7 ms`, `20/20` `S01–S20`, `12/12` `RC01–RC12`, `16/16` matrix, `59/59` Responses SSE)** — SQLite ghi `118` `request_logs`, `120` `request_attempts`, `229` dòng `uvicorn` log (`65` JSON `protocol_bridge`, `41` `protocol_bridge_drift`, `0` secret leakage), `t3_08_omni_chain` `12/12` `200` & `chaos_1` `recovered` (`4` attempts `(429, 502, 502, 200)`).
  - Targeted Router Verification sau chỉnh sửa: `test_design_spec.py` + `tests/atoms/test_L3_*.py` + `tests/integration/test_{L3_conformance_harness,client_sim_external,mock_lab_external}.py` (**`140/140` PASS** trong `50.91s`), `tests/atoms/test_arch_guard.py` (**`10/10` PASS** `B1–B10` gồm `test_b10_ui_untouched` sau commit `2459b79`), `tests/atoms/test_L1_repo_logs_query.py` (**`3/3` PASS**), `tests/atoms/test_L4a_cli_runtime.py` + `tests/integration/test_app_main.py` (**`20/20` PASS**), và `ui/` Vitest (**`102/102` PASS** / `npm run build` **`3.21s`**); `tests/e2e/` (`144`) giữ từ baseline trước đợt mở rộng.

### Added, Changed, Fixed & Verified — Đồng Bộ `protocol-bridge 1.0.0` (`@ 66f168f`) & Structured Drift Diagnostics (`2026-11-23`)
- **Added (`L3_protocol_bridge/bridge_diagnostics`, `Settings.bridge_log_level`, `nhctl doctor`):**
  - Tạo mới atom lá `app/atoms/L3_protocol_bridge/bridge_diagnostics/` (`ATOM.md`, `__init__.py`, `atom.py` `243L`, `tests/atoms/test_L3_bridge_diagnostics.py` `3/3` PASS) — nâng tổng số lên **`87/87` Atom Folders `APPROVED`**.
  - Thêm `Settings.bridge_log_level` đọc `NH_BRIDGE_LOG_LEVEL` (mặc định `"WARNING"`, validate `_VALID_LOG_LEVELS` trong `app/config.py`).
  - Mở rộng `nhctl doctor` (`app/atoms/L4a_cli/cli_system_commands/atom.py`, `204L`, `3/3`) kiểm tra đủ `8` exports (`validate_capability_layers`, `resolve_capabilities`, `InMemoryLRUSidecar`, `translate_request`, `create_stream_translator`, `LOGGER_NAME`, `summarize_wire_shape`, `redact_error_summary`) kèm `exports_count == 38`.
  - Đấu nối đủ `5` điểm Structured Drift Diagnostics & Opt-In Logging (ẩn danh 100% prompt, text, arguments, thinking, signatures và `known_secrets`):
    1. Opt-in `BridgeManagedLogHandler` + `BridgeJsonFormatter` gắn idempotent lên `logging.getLogger(LOGGER_NAME)` (`"protocol_bridge"`, `propagate=False`, giữ nguyên `NullHandler` của SDK) từ `app/main.py` lifespan; `_REQUEST_COERCION_CODES` (khi `wire_shape is None`) log ở mức `DEBUG`, còn drift/sidecar/recovery log ở mức `WARNING` kèm `extra={"pb_drift": ...}` (`code`/`field`/`spec_ref`/`wire_shape`).
    2. Tuần tự hóa đầy đủ `DiagnosticWarning.to_dict()` qua `serialize_warning` / `serialize_warnings` & `BridgedResponse.serialized_warnings()` (không cắt bỏ `wire_shape`, `field`, `spec_ref`).
    3. Non-streaming response & HTTP error diagnostics: truyền `warnings=resp_warnings` vào `translate_response`; khi gặp HTTP 200 thiếu container (`InvalidProtocolPayloadError`), non-JSON/HTML hoặc JSON array, tóm tắt & ẩn danh `wire_shape` qua `summarize_unexpected_payload` / `summarize_upstream_error` (`redact_error_summary` + `redact_secrets`), cho phép failover và trả `502` nếu mọi leg thất bại.
    4. SSE Streaming (Tap Mode & `RC08` buffered stream): thu thập `tr.warnings` sau `tr.finalize()` trên mọi nhánh kết thúc (kể cả lỗi hoặc EOF sớm) và kiểm tra non-SSE `Content-Type`.
    5. Recovery & Sidecar: truyền `warnings=rec_warnings` vào `build_recovery_request` (`RC11` `recovery_unmatched_400`) và thu thập `sidecar.drain_warnings()` cả ở cuối request/stream lẫn định kỳ trong `app/main.py` `_retention_loop` (`poll_sidecar_diagnostics`).
  - Bổ sung unit/integration tests cho toàn bộ hợp đồng trên trong `test_L3_bridge_diagnostics.py` (`3/3`), `test_L3_outbound_translator.py` (`22/22`), `test_L3_upstream_attempt_io.py` (`4/4`), `test_L3_upstream_http_executor.py` (`15/15`), `test_L3_stream_sse_consumer.py` (`3/3`), `test_L3_stream_live_sse.py` (`5/5`), `test_L3_stream_and_response_bridge.py` (`16/16`), `test_L4a_cli_runtime.py` (`14/14`), và `tests/integration/test_app_main.py` (`6/6`).
- **Changed:**
  - `app/main.py` tích hợp `configure_bridge_observability`, `poll_sidecar_diagnostics` trong `_retention_loop`, và `teardown_bridge_observability`.
  - Cập nhật `8` atoms `L3_protocol_bridge` (`upstream_exec_types` `238L`, `upstream_attempt_io` `130L`, `upstream_stream_outcome` `221L`, `upstream_http_executor` `226L`, `stream_log_flusher` `225L`, `stream_sse_consumer` `179L`, `stream_live_sse` `228L`, `stream_and_response_bridge` `237L`), `L4a_cli/cli_system_commands` (`204L`), và đồng bộ `ATOM.md` (`Rule B9`).
  - Chuyển `stdout`/`stderr` của tiến trình server nền (`mock_lab serve`, `uvicorn`) trong `tests/integration/test_mock_lab_external.py` và `tests/e2e/conftest.py` (`live_daemon`) sang file log trong `tmp_path` thay vì `subprocess.PIPE`.
- **Fixed:**
  - `L3/upstream_http_executor`: theo dõi `any_leg_dispatched` + `last_resp_err_body` để `CapabilityViolationError`/`UnsupportedFeatureError` từ leg bị skip không che mất lỗi `502`/upstream từ leg đã gọi thật.
  - `L3/upstream_attempt_io`, `L3/upstream_stream_outcome`, `L3/upstream_http_executor`, `L3/bridge_diagnostics`: giữ nguyên chuỗi `str`/`bytes` gốc truyền vào `redact_error_summary(status, raw_body, dst_proto=...)` và `build_recovery_request(...)` (kể cả non-JSON/HTML hoặc Gemini JSON array HTTP `400`, decode UTF-8 trong `build_non_sse_stream_warning` để giữ đúng `body_kind="text"`).
  - `L3/stream_sse_consumer` & `L3/stream_live_sse`: kiểm tra `has_explicit_non_sse_content_type` trước `create_stream_translator(...)`, trả `502` + `sse_non_sse_content_type` kèm `wire_shape` đã redact.
  - `L3/stream_and_response_bridge`: loại bỏ đếm trùng `buffered_stream.warnings` và truyền tiếp `exc.error_wire_shape` qua `_prime_live`.
  - Vá deadlock bộ đệm `subprocess.PIPE` 4 KB trên Windows khi `mock_lab` kịch bản drift (`T3-04`/`T4-01`/`T4-09`) phát ~12.5 KB log `WARNING` ra `stderr` của `uvicorn`.
- **Verified (`2026-11-23`):**
  - Kiểm tra `B-R6-1`/`B-R6-2`: xác nhận `outbound_translator` & `inbound_adapter` đã truyền native `stream=route_stream_flag` (`True` cho `:streamGenerateContent`, `None` cho non-stream bảo toàn `zero_copy=True`) và `include_stream_usage`, không có workaround thủ công; thêm test regression `test_outbound_translator` xác nhận.
  - `python.exe -m app.cli --json map` (`87/87 APPROVED`) + `doctor --json` (`version="1.0.0"`, `exports_ok=true`, `exports_count=38`).
  - Guard & Design Spec: `23/23` PASS in `6.88s` (`ui/` 100% untouched).
  - Toàn bộ Router suite: **`628/628` PASSED in `366.33s` (`0:06:06`, `0` skipped)**: `tests/atoms/` (`462/462`), `tests/integration/` (`9/9`, gồm `mock_lab --external-only` `39/39` scenarios / `212/212` assertions PASS & `RouterConformanceHarness` `7/7 + RC11`), `tests/test_design_spec.py` (`13/13`), `tests/e2e/` (`144/144`).

### Added — Tái Thiết Greenfield Backend (`M0–M6`, `86/86` Micro-Atoms `APPROVED`, `ui/` Giữ Nguyên 100%)
- **M0 — Pha 0 Clean Slate, `protocol-bridge 1.0.0` & Architecture Guard (`2026-11-22`):**
  - Xóa chọn lọc `110` file `.py` mock cũ trong `app/`, `8` file `tests/test_backend_*.py`/`test_atomic_architecture.py` và `data/nh_router.db`; bảo toàn `app/AGENTS.md`, `ui/`, `tests/test_design_spec.py`, `skills/`, `docs/`.
  - Cài đặt editable `<protocol-bridge>` (`1.0.0`, `38` exports) và `.` (`0.3.0`, `pyproject.toml`, `nhctl = "app.cli.__main__:main"`), `app/config.py`, `app/cli/__main__.py`, và `tests/atoms/test_arch_guard.py` (`B1–B10`, `23/23` PASS, `50/50` probes).
- **M1 (`L0_foundation` + `L1_persistence`, `2026-11-22`):**
  - `L0_foundation`: `crypto_aead` (Fernet/AES-GCM, hashing, masking, redaction), `ssrf_net_guard` (IPv4/IPv6/IDNA, DNS pinning, redirect guard), `principal_auth` (4-principal `InvocationContext`, Same-Origin CSRF, single-use `SseTicketStore`).
  - `L1_persistence`: `sqlite_tx` (`WAL`, `foreign_keys=ON`, `busy_timeout=5000`, `BEGIN IMMEDIATE` `Tx: owner`), `schema_ddl` (16 bảng SQLite + 4 điều chỉnh greenfield), `snapshot_ram_cache` (`RoutingSnapshot` bất biến + `snapshot_publish_lock`), `repo_catalog_clients`, `repo_routing_drafts`, `repo_logs_metrics` (`99/99` PASS).
- **M2 (`L2_domain`, `2026-11-22`):** `request_classifier`, `capability_and_gate` (AND Gate + `time_windows` overnight wrap), `error_script_engine` (6 lớp lỗi, `MAX_ATTEMPTS_PER_LEG=6`, `MAX_TOTAL_ATTEMPTS=24`), `routing_selector` (`simulate` `" -> "`), `billing_and_cost` (`RC12` inclusive `CanonicalUsage`), `draft_ops_engine`, `draft_verify_commit` (8 luật + 3 cảnh báo, `undo_version`), `assistant_ask_nl` (`⌘K` VI/EN NL parser, khóa cứng draft-only) (`157/157` PASS).
- **M3 (`L4a_cli` Agent-First, `2026-11-22`):** `cli_runtime`, `cli_catalog`, `cli_clients`, `cli_routing_draft`, `cli_logs_ask` + `app/cli/__main__.py` — đủ `22/22` parity `SKILL.md`, JSON envelope, Semantic Exit Codes (`0,2,3,4,5,6,7`), `nhctl draft apply -f`, và Dual-Mode `X-Daemon-Token` reload (`184/184` PASS).
- **M4 (`L3_protocol_bridge`, `2026-11-22`):** `bridge_client_pool` (`InMemoryLRUSidecar` `RC10`), `inbound_adapter` (`RC01`/`RC03`/`RC06`), `outbound_translator` (`RC02`/`RC04`/`RC07`), `upstream_http_executor` (DNS pinning, `follow_redirects=False`, `RC11` retry `400`), `stream_and_response_bridge` (`RC08` synthesis, `RC09` Tap Mode SSE, `asyncio.shield` log flusher + SSE `request_logged`) (`236/236` PASS, `RouterConformanceHarness` `7/7 + RC11` PASS).
- **M5 (`L4b_http` + `app/main.py`, `2026-11-22`):** `http_health_sse`, `http_catalog`, `http_clients`, `http_routing`, `http_logs_dashboard`, `http_proxy` + `app/main.py` (`lifespan`, mount API/proxy trước `StaticFiles(ui/dist, html=True)` tại `/`), khớp 100% 9 điểm FE đã build (`273/273` PASS).
- **E2E Track & M6 (`2026-11-22..23`):**
  - Bộ kiểm thử Opaque-Box E2E `tests/e2e/` (`Tiers 1–4` `120` tests + `Tier 5` `24` tests = `144` tests), `tests/integration/test_mock_lab_external.py` (`mock_lab` `39/39` External PASS), `RouterConformanceHarness` (`7/7 + RC11` PASS), live `uvicorn` 8-route + `ui/dist/` check.
  - M6.2 Tier 5 Adversarial Hardening: sửa `16` lỗi thực tế + gap parity (`cli_catalog._probe_target` `urlsplit`/`urlunsplit`, `crypto_aead` OAuth prose), bổ sung `24` tests Tier 5 (`454/454` Backend/E2E PASS, `96/96` UI Vitest + `npm run build` PASS, `ui/` untouched).

### Changed & Fixed — Vòng Kiểm Toán Chất Lượng M7 Round 1 (`2026-11-23`)
- **Tái cấu trúc `33 → 86` Micro-Atoms sạch (cấm `;`-packing) & Siết Guard (`tests/atoms/test_arch_guard.py`):**
  - Giải quyết Binary Veto của Forensic Auditor tại Iter 1 (`535` `;` tokens packing ở `23/33` `atom.py`) bằng cách tách sạch `28` atom phình/nén thành `84` single-responsibility atoms + format `5` atom còn lại → **`86/86` Atom Folders `APPROVED`** (`L0`: 5, `L1`: 18, `L2`: 21, `L3`: 17, `L4a`: 10, `L4b`: 15; max `249L`/`119L`), giữ nguyên toàn bộ public exports và `app/main.py`.
  - Bổ sung `_check_anti_packing` (cấm `;` packing, IIFE lambda, inline compound suite, dòng `> 140` cột) và DFS phát hiện cycle nội tầng trong `test_arch_guard.py`.
- **12 Cải Tiến & 10 Vá Lỗi (`M7 Round 1` — `579/579` PASS):**
  - Hợp nhất logic probe lên `L3/outbound_probe_and_pin` & `upstream_http_probe` cho cả CLI và HTTP; cô lập lỗi `balance_api_path` khỏi `/models` probe (`ok=True`); truyền `base_layers=(prov["protocol_capabilities"],)` khi validate leg; giữ `RC11`/`RC12` warnings trong `send_upstream_attempt` & `stream_live_sse`; kiểm tra `audit_snapshot_capabilities(snapshot)` khi startup; thêm `SseHub.close()` tắt tức thì SSE subscriber; ghi `user_prompt` cho media request; `_best_effort=True` cho `ShieldedLogFlusher`; chặn non-string `payload["model"]` & agent args; ghi/dọn `data/daemon.json` (`_cmd_serve`/lifespan); thêm `is_off_peak`/`peak_multiplier`, 4D `turn_totals`, `math.isfinite` ở `app/config.py`.
  - Vá 10 lỗi: (1) `post_reveal_key` ép `confirmed is True`; (2) `probe_provider`/`post_test_key` bắt `ProtocolBridgeError` & non-mapping `protocol_capabilities`; (3) probe hỗ trợ OAuth `cred_type`; (4) CLI `_caps_cb` dùng `L3` validator & `update_provider` xóa `origin_protocol` cũ khi đổi `protocol`; (5) `parse_catalog_bool`/`opt_bool` không coi `"false"` là `True`; (6) `resolve_leg_capabilities` lỗi `CapabilityViolationError` failover đúng `RC04`; (7) `stream_live_sse` cập nhật `AttemptTrace` thành `502` khi đứt giữa stream; (8) bắt `ProtocolBridgeError` trong `consume_upstream_stream` & `iter_live_sse_stream`; (9) `build_media_wire` ghi `leg.model_id` không mutate payload gốc; (10) `commit_draft`/`undo_version` hỗ trợ `publish_ram=False` để `run_rw` swap RAM snapshot duy nhất sau `COMMIT`.

### Security, Reliability & Streaming Fixes — Vòng Kiểm Toán Chất Lượng M7 Round 2 (`2026-11-23`)
- **12 Cải Tiến & 10 Vá Lỗi + Vá Surgical SSE TCP-Coalescing (`M7 Round 2` — `618/618` PASS, `108/108` probes):**
  - **Bảo mật & Headers:** `no_store_json` (`Cache-Control: no-store`) cho `/api/clients*` & `/api/sse/ticket`; lọc `host`/hop-by-hop/auth/`set-cookie*`/`location`/`access-control-*` ở `outbound_wire_headers` & `http_proxy_auth`; `opt_http_url`/`validate_entity_id` chặn `javascript:`/`data:` & `//evil.com`; ẩn chi tiết exception `500` ở `to_http_error`/`proxy_post` + header `X-Content-Type-Options: nosniff`; `SseTicketStore.issue` kiểm tra `ctx.csrf_verified` & `verify_same_origin_csrf` đòi `Host` không rỗng; hợp nhất sync pinned probe vào `L3/outbound_probe_and_pin.probe_target_sync` (`5 MiB` cap, timeout `(0, 300]`); `nhctl doctor` cảnh báo default daemon token + `Settings.__post_init__` validate bounds; CSV formula neutralization (`_csv_cell`); `isinstance(..., str)` + `<= 8192` ở `assistant_ask_nl.ask`; `<= 128` printable ASCII cho `InvocationContext.actor_id`.
  - **Vá 10 lỗi:** (1) `crypto_aead` `_is_cred_like()` giữ nguyên văn bản như `"Basic authentication failed"`; (2) `outbound_wire_headers` kiểm tra ASCII CTL/non-ASCII ở `anthropic-*`/`X-Mock-*` trả `400` thay vì `502`/`500`; (3) `validate_agent_id` chặn CRLF/duplicate/blank/non-ASCII/`>128` trên `X-Agent-Id`; (4) `set_attribute("time_windows")` & `repo_catalog_legs` validate `time_windows`/`error_script` ngay lập tức; (5) `backfill_v1_leg_states` bảo toàn thuộc tính leg khi `undo_version(1)` sau purge; (6) `sqlite_tx` bọc `sqlite3.OperationalError` thành `SqliteTxError` → `503` JSON ở `/api/*` & `/v1/*`; (7) `_hdr()` từ chối header trùng lặp xung đột, khóa `Host: testserver` chỉ cho `client_host == "testclient"`, chặn `Sec-Fetch-Site: none` trên `POST /api/agent/tool`, nâng `post_test_key` lên `CATALOG_MUTATE`; (8) `redact_secrets` cho `last_error`, `terminal_error`, `err_body`/`wire_shape` và redact trước khi cắt `[:300]` ở probe; (9) scrub `--secret` argv ở `map_exception_to_exit` và bắt buộc `is_loopback_client` khi dùng default daemon token; (10) chuẩn hóa `rotate_client_token` (`>= 16` chars), `opt_bool`/`opt_int` ở `routing_overlay_view`/`repo_routing_snapshot`, `req_int`/`opt_int` chặn `bool` version.
  - **Surgical Fix `L3/stream_live_sse` (`test_fa6_rc09`):** thay đổi `aiter_bytes()` sang tách từng dòng LF (`_split_lf`) & buffer `pending` theo từng SSE event trong `iter_live_sse_stream`, dứt điểm race khi TCP gom 5 chunk upstream vào 1 lần đọc.
  - Bổ sung `38` regression tests (`579 → 618` Backend/E2E tests PASS `100%`, `0` skipped).

### Docs & Deferred Scope (`2026-11-23`)
- Đồng bộ `CHANGELOG.md`, `README.md`, `SPEC.md`, `AGENTS.md`, `app/AGENTS.md`, `docs/BACKEND-REBUILD-PLAN.md`, `docs/backend/ATOM-DEV-GUIDE.md`, `skills/routing-studio-agent/SKILL.md`, `docs/guides/*` và xuất báo cáo chi tiết + bài học thực chiến tại `docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md`.
- **Ghi chú phạm vi để ngỏ (Deferred / Optional):** Theo chỉ thị người dùng ngày `2026-11-23`, **M7 Rounds 3–5** (Round 3: Streaming/SSE/CDN SNI pool coalescing/SQLite WAL concurrency/lifecycle; Round 4: Edge cases/CLI-HTTP `post_test_key` RBAC parity/CSV `\r\r\n`/billing/NL parser; Round 5: Adversarial E2E stress) được đánh dấu **TẠM HOÃN / TÙY CHỌN (DEFERRED / OPTIONAL)** và có thể chạy tiếp bất kỳ lúc nào theo hướng dẫn trong `docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md` §IV.

### Docs & Planning (2026-11-22 — Nền tảng thiết kế `0.3.0-greenfield`)
- **Kế hoạch tái thiết Backend (`docs/BACKEND-REBUILD-PLAN.md`):** chốt kiến trúc greenfield Folder-per-Atom, quy trình 5 bước (`SPECIFIED → TEST_RED → IMPLEMENTED → TEST_GREEN → APPROVED`), guard `B1–B10`, `22/22` parity `SKILL.md` qua `nhctl`, khóa cứng 9 điểm tương thích FE đã build (`ui/dist/` giữ nguyên 100%, SSE `"routing_committed"`, `probe.models: list[str]`, `path_summary` `" -> "`, `draft_revision` optional với `ui_admin` `⌘K`, tách `protocol_capabilities_json`), và tiêu chí nghiệm thu `RouterConformanceHarness` (`7/7`) + `mock_lab` (`39/39` External + `44/44` Internal).
- **Tài liệu AI Agent Bộ A (`app/AGENTS.md`, `docs/backend/ATOM-DEV-GUIDE.md`, `AGENTS.md`, `SPEC.md`, `skills/routing-studio-agent/SKILL.md`):**
  - Tạo mới `app/AGENTS.md` (điểm vào `"dev be tiếp"`, lệnh quét 1-hop & bẫy `RC01–RC12`/FE) và `docs/backend/ATOM-DEV-GUIDE.md` (template `ATOM.md`, header `[ATOM]` 4 dòng, DDL 16 bảng greenfield, cẩm nang `protocol-bridge 1.0.0`, hợp đồng REST/SSE).
  - Cập nhật `AGENTS.md` (tiến hóa `A1–A8 → B1–B10`), `SPEC.md`, và nâng cấp `skills/routing-studio-agent/SKILL.md` từ nháp `0.1` lên `v1.0.0` (đủ cú pháp `nhctl ... --json`, exit codes, Dual-Mode và quản trị catalog/client/logs).
  - Gắn banner `[LEGACY / SUPERSEDED — 2026-11-22]` lên đầu `docs/BACKEND-PLAN.md`, `docs/ATOMIC-ARCHITECTURE-RULES.md`, và `docs/BACKEND-SPEC.md` (giữ nguyên toàn văn để tham chiếu lịch sử và bảo toàn `tests/test_design_spec.py`).
- **Tài liệu Người dùng Bộ B (`README.md`, `docs/guides/USER-GUIDE.md`, `docs/guides/CLI-GUIDE.md`, `docs/guides/OPERATIONS.md`):** viết mới bộ tài liệu Human tách biệt (Quickstart, cấu hình Claude Code/Cursor/Cline/Codex/Gemini CLI, hiểu Routing Studio 5 màn hình + `⌘K`, sổ tay `nhctl` 6 tình huống, vận hành biến môi trường, AEAD, SSRF, WAL backup, đối soát chi phí `RC12` và xử lý sự cố).

## [0.2.0] - 2026-11-22

### Added — Hoàn thiện Web UI 30/30 Components, Showcase & 5 Màn hình chính (2026-11-22)
- **Phase 0 API & DB Fixes (`app/core/catalog_atoms/catalog_client_crud.py`, `app/db/db_atoms/{repo_logs_query_and_turns.py,repo_dashboard_metrics.py}`, `app/api/api_dashboard_and_logs.py`):** hoàn thiện API chi tiết Dashboard (`by_provider`, `top_legs`, `chart_series`, `token_summary`, `recent_versions`), API Turn Children phân trang đợt 10, danh sách tags và cập nhật trả về `clients` kèm `assignments`.
- **Thư viện dùng chung & 22 Components còn lại (`ui/src/lib/`, `ui/src/components/`):** bổ sung `format-vi.ts`, `icons.ts`, `theme.ts`, `toast-bus.ts`, `draft-store.ts`, `index.html` (chống FOUC Dark mode), và hoàn tất 5 batch UI (`popover` §J, `collapsible` §K, `loading` §L, `process-bar` §N, `note-box` §AA, `select` §AC, `quick-filter` §AE, `leg-card` §O, `error-script-dialog` §P nâng cấp `<nh-dialog>`, `external-link` §Q, `masked-secret` §R kèm reveal có audit, `danger-zone` §S, `quota-bar` §T `<progress>`, `oauth-row` §U, `path-cell` §V, `turn-row` §W batch-10, `attempt-list` §X, `tag-chip` §Y, `pagination` §AD, `assign-cell` §Z, `chart` §AF SVG 2 tầng, `command-palette` §AB nâng cấp `<nh-dialog>` + `<search>` + AI ⌘K) — **30/30 `APPROVED`**.
- **Showcase 30/30 & 5 Màn hình chính (`ui/src/showcase/`, `ui/src/screens/`, `ui/src/main.ts`, `ui/src/styles/app.css`):** module hóa Showcase (`showcase-data.ts`, `stages-*.ts`, `REGISTRY` 30/30 `APPROVED`), hoàn thiện `<nh-app>` shell + 5 màn hình Dashboard, Routing Studio (kéo thả leg + Inspector + 6-layer script + Mô phỏng + Diff + Commit/Undo), Providers & Keys, Clients & Gán dây, Nhật ký Logs; đồng bộ 37 CSS token (0 token thiếu).

### Fixed — Static Audit, API Contract & Live Chromium QA (2026-11-22)
- **`app/core/assistant_atoms/run_assistant_draft_flow.py`:** sửa lỗi hiển thị `"Phiên bản vNone"` bằng `state_info.get("current_version") or state_info.get("version") or 1`.
- **`app/core/draft_atoms/{op_leg_attributes_and_script.py,op_simulate_draft.py}`:** bổ sung `attribute="enabled"` cho `set_attribute` trên Draft và hỗ trợ alias `client_name` trong `simulate_route`.
- **`ui/src/screens/{screen-studio.ts,screen-studio-dialogs.ts}` & `ui/src/components/app/command-palette/`:** sửa lỗi hợp đồng API `simulate` (gửi `client`/`template_id` + đọc `final_status`/`steps`), `create_template` đọc `res.template?.id`, `nh-segmented` khóa `?disabled` cho capability `supported=false` & giữ nguyên `supported`, và `command-palette` đọc đúng `validation.valid` + `diff.summary_lines`.
- **`ui/src/screens/{screen-providers.ts,screen-providers-dialogs.ts}`:** khớp enum SQLite CHECK (`protocol`: `openai|anthropic|gemini|other`; `auth_mode`: `api_key|oauth|both`) và bổ sung toast báo lỗi `.catch(...)`.
- **`ui/src/components/common/note-box/nh-note-box.ts`, `dashboard/chart/nh-chart.ts`, `studio/error-script-dialog/nh-error-script-dialog.ts`:** sửa `nh-note-box` render cả `message` và `content`, `nh-chart` dùng Lit `svg` template tag cho `<line>`/`<rect>`/`<text>`, và thêm `attribute: "leg-id"` trên `NhErrorScriptDialog`.
- **`ui/src/components/common/table/nh-table.styles.ts`, `providers/masked-secret/nh-masked-secret.styles.ts`, `ui/src/screens/screen-logs.ts`, `ui/src/styles/app.css`:** đặt `position: relative` cho `.nh-table__scroll` và `.nh-masked-secret` (vá tràn ngang 463px trên Clients mobile 390px do `.sr-only` thoát khỏi scroll container) và sửa subtitle Logs ở chế độ Theo lượt prompt dùng `avg_cache_pct`/`avg_cost_per_turn_vnd`.

### Added (2026-11-21 Baseline)
- **Wave 0 — Packaging & Guard (`pyproject.toml`, `app/__init__.py`, `app/config.py`, `tests/test_atomic_architecture.py`):** đóng gói entrypoint `nhctl = "app.cli.__main__:main"`, cấu hình tập trung `Settings`, và test AST tự động kiểm tra 8 quy tắc `A1`–`A8` (trần dòng, header `[ATOM]`, tên file 1-hop, cấm `.commit()`/`.rollback()` ngoài `Tx: owner`, DAG một chiều, parity `SKILL.md`).
- **Wave 1 — SQLite DB, Security & Snapshot (`app/db/`):** `StorageManager` (WAL, `RLock`, `BEGIN IMMEDIATE`), DDL 13+3 bảng (`schema_ddl.py`), mã hóa AEAD + fingerprint + masking (`crypto_aead.py`), SSRF outbound guard (`ssrf_outbound_guard.py`), `RoutingSnapshot` bất biến trong RAM (`snapshot_store.py`), 8 repo atom `Tx: participant`, và `maintenance_retention_60d.py` (`Tx: owner`, purge theo lô 1000 dòng).
- **Wave 2 — Core Control Plane, Routing Engine Logic & CLI `nhctl` (`app/core/`, `app/cli/`):**
  - Phân quyền 4 Principal (`invocation_context.py`) + Same-Origin/CSRF + single-use SSE ticket (`csrf_and_ticket_guard.py`).
  - Phân loại request 4 loại (`classify_atoms/`), Cổng AND (`gate_atoms/`), máy trạng thái Error Script 6 lớp + lọc bí mật (`error_atoms/`).
  - Quản lý nháp/commit/undo (`draft_atoms/`), CRUD catalog (`catalog_atoms/`), facade `control_plane.py` (22 tools `SKILL.md`), và CLI `nhctl` (`app/cli/cli_atoms/`) với `--json` + Semantic Exit Codes (`0,2,3,4,5,6,7`).
- **Wave 3 — Billing, Probe, Protocol Normalization & Upstream (`app/core/billing_atoms/`, `app/adapters/`):**
  - Tính chi phí `token_usd` / `flat_vnd` / `subscription` (`calculate_attempt_cost.py`), fingerprint phiên & Turn tracker, đối soát breakdown.
  - Probe ví thật & `/v1/models` (`probe_topup_wallet.py`, `probe_remote_models_and_health.py`) có SSRF guard `resolve_dns=True`.
  - Facade `normalizer.py` (≤ 70 dòng) + 8 `norm_atoms/` (OpenAI ↔ Anthropic, `/v1/responses`, SSE stream translators) và `upstream.py` + 10 `upstream_atoms/` (B95 capacity guard + `finally` flush log, B94 heartbeat, 6-class failover).
- **Wave 4 — Assistant `⌘K`, Thin REST API Adapters, SSE & Docs (`app/core/assistant_atoms/`, `app/api/`, `app/main.py`, `docs/BACKEND-SPEC.md`):**
  - Bộ phân tích lệnh tiếng Việt (`parse_vietnamese_command.py`, `run_assistant_draft_flow.py`) khóa cứng `internal_assistant` chỉ thao tác nháp.
  - 6 thin FastAPI adapters (`≤ 120` dòng/file) phục vụ Proxy `/v1/*`, Routing Studio, Providers/Legs/Keys, Clients, Dashboard/Logs, Health/SSE (`/api/internal/reload-snapshot`) và `app/main.py` phục vụ `ui/dist/`.
  - Tài liệu vận hành cho agent: `docs/BACKEND-SPEC.md`.
- **Wave 5 — Web UI (`ui/`):** Vite + TypeScript + Lit (Light DOM) + `ui/src/styles/tokens.css`, 5 màn hình (`Dashboard`, `Routing Studio`, `Providers & Keys`, `Clients & Token`, `Logs`), hộp lệnh `⌘K` (chặn `isComposing`) và dialog kịch bản lỗi 6 lớp.
- **Wave 5b — Quy trình phát triển component UI (`docs/design/COMPONENT-DEV-GUIDE.md` `1.2-nh-router`):** chốt mô hình folder-mỗi-component trong `ui/src/components/<nhóm>/<tên>/` (29 folder ánh xạ §A–AE; mục M/I không có folder), light DOM bắt buộc (cấm Shadow DOM), kỷ luật CSS light-DOM (selector dưới class gốc, đăng ký qua `adoptedStyleSheets`), pipeline nghiệm thu `DESIGNED→SPECIFIED→IMPLEMENTED→TESTED→APPROVED` và phân vai nguồn sự thật `COMPONENTS.md` (hình thức) ↔ `spec.md` cục bộ (chức năng). Dời 2 component có sẵn vào folder mới (`app/command-palette/`, `studio/error-script-dialog/`) kèm `spec.md` + snapshot `design-light/dark.svg` từ mockup; sửa import tại `main.ts`, `screen-studio.ts`, `app.test.ts`. Mục cấu trúc mới "§0" trong `docs/design/COMPONENTS.md`, dòng tài liệu mới trong `AGENTS.md` §1, `README.md`, `SPEC.md` §3. Quyết định người dùng: KHÔNG xây guard vitest quét cấu trúc component.
- **`ui/AGENTS.md` — chỉ dẫn bắt đầu phiên làm việc UI:** điểm vào cho AI Agent khi chạm `ui/` — vai trò UI là bề mặt phụ, thứ tự đọc tài liệu (guide → COMPONENTS §X → spec.md → UI-SPEC → tokens), lệnh verify copy-paste được với số đo thật (`vitest` 2/2 PASS ~8s · `build` ~1.1s · `pytest` 28/28 PASS ~36s, đo 2026-11-21), bảng cái SAI đã biết (độ sâu import `../../../api/client`, dialog div chưa phải `<dialog>`, hardcode `#dc2626`, cảnh báo Lit change-in-update, pattern chưa verify trên trình duyệt thật), điều kiện dừng-hỏi-lại và mục chưa làm (27/29 folder, showcase, tách styles). Thêm dòng trỏ tới trong `AGENTS.md` gốc, `COMPONENT-DEV-GUIDE.md` §1, `README.md`, `SPEC.md`.
- **Quy tắc cứng phát triển UI theo từng Atom (`ui/AGENTS.md` §3, `docs/design/COMPONENT-DEV-GUIDE.md` §5, `AGENTS.md` §1):** thiết lập quy tắc bắt buộc Agent phát triển UI tuần tự theo từng atom đơn lẻ (cấm làm một lượt nhiều atom khi không được phép rõ ràng); chuẩn hóa chu trình 6 bước khép kín (`Document atom (MWG)` → `Test đỏ` → `Code` → `Test xanh + Browser QA (MWG)` → `Document atom (tự APPROVED)` → `Document toàn dự án + Báo cáo`); làm rõ trạng thái mã nguồn `ui/` hiện tại chỉ là scaffolding/wireframe tạm để kết nối API/backend và sẽ được thay thế dần khi dev UI chính thức.
- **UI Atom §A — `<nh-button>` (`ui/src/components/common/button/`):** triển khai hoàn chỉnh component nút bấm đầu tiên theo chu trình 6 bước & `modern-web-guidance` (`nh-button.ts`, `nh-button.styles.ts` dùng token CSS + đăng ký `adoptedStyleSheets`, `index.ts`, `spec.md`, `design.svg`/`design-dark.svg`). Hỗ trợ Light DOM, 5 biến thể (`primary`, `secondary`, `ghost`, `danger`, `secondary-danger`), 2 kích thước (`md`, `sm`), `disabled` (`--border` bg, `--muted` text, `cursor: default`), `loading` (`aria-disabled="true"` + `aria-busy="true"` giữ nguyên focus, chặn Enter/Space/click), hover/active `color-mix(in oklab, ...)` tương phản chuẩn cả Light/Dark, `:focus-visible` có fallback `forced-colors`, `iconOnly` + `aria-label`, và Invoker Commands (`commandfor`/`command`). Trạng thái: **`APPROVED`** (`ui/src/__tests__/nh-button.test.ts`: 8/8 PASS + Visual QA trên `showcase.html`).
- **Tối ưu tốc độ kiểm thử toàn hệ thống (`ui/vite.config.ts`, `ui/AGENTS.md` §2, `tests/test_backend_benchmark_300k.py`, `tests/test_backend_cli_nhctl.py`):**
  - Frontend: cấu hình `pool: "threads"` (`singleThread: true`) + `isolate: false` dùng chung 1 môi trường `jsdom` cho toàn bộ suite (giảm `npx vitest run` từ **12.3–17.5s** xuống **~4.8s**); chuẩn hóa cụm verify nhanh cho UI (`vitest` + `build` + `pytest tests/test_design_spec.py` tổng ~7.8s).
  - Backend (giảm thời gian `pre-commit` hook xuống **< 15s**):
    - Tối ưu `app/db/db_atoms/repo_dashboard_metrics.py`: giới hạn `recent_turns` qua CTE `recent_keys` (top 200 lượt gần nhất theo `idx_logs_ts`) thay vì `GROUP BY` toàn bộ 300.000 dòng.
    - Chuyển `test_backend_benchmark_300k.py` sang chèn 300.000 dòng trực tiếp bằng SQLite `WITH RECURSIVE` kèm rebuild index sau khi insert (giảm từ 17.7–45.3s xuống **8.29s**, tránh cấp phát 300k tuple Python gây crash access violation trên Python 3.14); chuyển `test_backend_cli_nhctl.py` sang gọi `run_cli` in-process và giữ 1 smoke test subprocess thật (giảm từ 11.60s xuống **1.99s**). Toàn bộ 28 tests `pytest` trong pre-commit hook giảm từ **58–85.8s** xuống **14.64s**.
  - Quy tắc viết test tối ưu & chia giai đoạn full test (`AGENTS.md` §4, `ui/AGENTS.md` §3): cấm test lan man/lặp thừa, chia full suite thành 4 giai đoạn fail-fast **< 20s/giai đoạn** (Specs/Guard/Core → Control Plane/Proxy/API/CLI → Frontend Vitest/Build → Benchmark 300k), tổng hợp phủ 100% suite.
- **Cơ chế tự động tiếp nối `"dev ui tiếp"` (`ui/AGENTS.md` §6, `AGENTS.md` §1):** bổ sung thứ tự chuẩn 29 atoms (`§A → §AE`) và lệnh quét 1-hop `spec.md` giúp Agent tự tìm đúng atom tiếp theo cần làm mà không cần người dùng nhớ hoặc chỉ định tên component.
- **UI Atom §B — `<nh-badge>` (`ui/src/components/common/badge/`):** triển khai hoàn chỉnh component badge & trạng thái theo chu trình 6 bước & `modern-web-guidance` (`nh-badge.ts`, `nh-badge.styles.ts` dùng token CSS + đăng ký `adoptedStyleSheets`, `index.ts`, `spec.md`, `design.svg`). Hỗ trợ Light DOM, 6 họ ngữ nghĩa (`success`, `error`, `warning`, `cache`, `info`, `neutral`), 4 loại dây (`chain-text`, `chain-vision`, `chain-image`, `chain-video`), 3 kích thước (`md` 22px, `sm` 20px, `xs` 18px `"bắt buộc"`), chấm/icon `aria-hidden="true"` luôn kèm chữ, `@media (forced-colors: active)` viền `CanvasText`, và đếm ngược cooldown (`cooldown-seconds` với `tabular-nums`, tự chuyển `Active` + phát `nh-cooldown-end`, dọn timer trong `disconnectedCallback()`). Tích hợp vào `ui/src/showcase/main.ts`. Trạng thái: **`APPROVED`** (`ui/src/__tests__/nh-badge.test.ts`: 6/6 PASS + Visual QA trên `showcase.html`).
- **UI Atom §C — `<nh-form-field>` (`ui/src/components/common/form-field/`):** triển khai hoàn chỉnh component trường biểu mẫu theo chu trình 6 bước & `modern-web-guidance` (`nh-form-field.ts`, `nh-form-field.styles.ts` dùng token CSS + đăng ký `adoptedStyleSheets`, `index.ts`, `spec.md`, `design.svg`). Hỗ trợ 4 biến thể `input`, `textarea`, `switch` (`<input type="checkbox" switch>` kèm fallback `role="switch"` CSS `40×22px` khi trình duyệt chưa hỗ trợ), `checkbox`; khởi tạo `aria-invalid="false"`, đồng bộ `aria-invalid="true"` + `aria-describedby` động khi `:user-invalid` hoặc lỗi server, thông báo qua 1 live region `aria-live="polite"` dùng chung toàn trang (trì hoãn 500ms), tự tắt autocorrect cho URL/monospace, `margin-block-end: 0.125rem` ở nhãn, mobile `font-size: max(1rem, 1em)` chống zoom iOS và `min-block-size: 2.75rem` trên `pointer: coarse`. Tích hợp vào `ui/src/showcase/main.ts`. Trạng thái: **`APPROVED`** (`ui/src/__tests__/nh-form-field.test.ts`: 6/6 PASS + Visual QA trên `showcase.html`).
- **UI Atom §D — `<nh-segmented>` (`ui/src/components/common/segmented/`):** triển khai hoàn chỉnh component điều khiển phân đoạn theo chu trình 6 bước & `modern-web-guidance` (`nh-segmented.ts`, `nh-segmented.styles.ts` dùng token CSS + đăng ký `adoptedStyleSheets`, `index.ts`, `spec.md`, `design.svg`). Hỗ trợ Light DOM, 2 biến thể `default` (nền `--surface`, khoảng thời gian `1H`/`24H`/`7D`/`30D`, `md` 30px / `sm` 26px) và `allow-block` (nền `--surface-muted`, tự sinh `Allow` nền đặc `--success-fill` + `✓` và `Block` nền đặc `--error-fill` + `✕` kèm nhãn phụ `hint` bên phải), `role="radiogroup"`/`role="radio"`, `aria-checked`, roving `tabindex`, điều hướng phím `ArrowLeft`/`ArrowRight`/`ArrowUp`/`ArrowDown`/`Home`/`End` (bỏ qua mục `disabled`), `min-block-size: 2.75rem` trên `pointer: coarse`, `.nh-segmented__group` dùng `flex-wrap: nowrap` để cụm nút không bị co gãy 2 tầng khi đặt trong `<table>` (giữ `flex-wrap: wrap` ở `.nh-segmented` cho nhãn `hint` trên 390px), và `:focus-visible` + `forced-colors`. Tích hợp vào `ui/src/showcase/main.ts`. Trạng thái: **`APPROVED`** (`ui/src/__tests__/nh-segmented.test.ts`: 5/5 PASS + Visual QA trên `showcase.html`).
- **UI Atom §E — `<nh-table>` (`ui/src/components/common/table/`):** triển khai hoàn chỉnh component bảng dữ liệu theo chu trình 6 bước & `modern-web-guidance` (`nh-table.ts`, `nh-table.styles.ts` dùng token CSS + đăng ký `adoptedStyleSheets`, `index.ts`, `spec.md`, `design.svg`). Hỗ trợ Light DOM, semantic `<table>` / `<caption>` / `<thead>` / `<th scope="col|row">` (đặt tường minh `text-align: start` trên `.nh-table__td` để `<th scope="row">` không thừa hưởng `text-align: center` của User-Agent), Container Query `@container nh-table (max-width: 480px)` tự xếp 2 dòng dọc cho `<nh-segmented variant="allow-block">` khi bảng hẹp/mobile (giữ 1 hàng ngang trên desktop), hai mật độ `default` (40px) và `compact` (34px, nâng `3rem`/48px trên `pointer: coarse`), căn phải cột số với `tabular-nums`, cột tên `emphasis` (`0.75rem/600`), hàng `clickable` phát `nh-row-click` kèm nút bàn phím `.nh-table__row-btn` ở cột đầu, sắp xếp cột `sortable` (`aria-sort`, phát `nh-sort-change`), trạng thái rỗng `empty-text`, và wrapper `.nh-table__scroll` (`role="region"`, thanh cuộn mảnh mục M) chống tràn ngang trên mobile 390px. Tích hợp vào `ui/src/showcase/main.ts`. Trạng thái: **`APPROVED`** (`ui/src/__tests__/nh-table.test.ts`: 4/4 PASS + Visual QA trên `showcase.html`).
- **Chuẩn hóa mockup component & quy tắc ưu tiên (`docs/design/components/`, `COMPONENT-DEV-GUIDE.md`, `COMPONENTS.md`, `ui/AGENTS.md`):** tách 31 thư mục mockup component riêng tại `docs/design/components/<tên>/design.svg` (cập nhật nguồn `design.svg` cho `button/`, `badge/`, `form-field/`, `segmented/`); bổ sung quy tắc tối thượng **`modern-web-guidance` + `UI-SPEC.md` > Mockup** (mọi sai lệch có chủ đích vì WCAG AA / touch target ghi rõ vào `spec.md`).
- **Change-Aware Testing (`AGENTS.md` §4, `~/.agent-rules/git-hooks/pre-commit`):** bỏ chạy cứng `pytest`/`npm test` trong global `pre-commit` hook (hook chỉ giữ kiểm tra đồng bộ docs + `CHANGELOG.md`); agent tự chọn giai đoạn test theo vùng thay đổi (chỉ sửa `ui/`/`docs/` → chạy Vitest + Build + `tests/test_design_spec.py` ~8s, không chạy thừa test DB/300k).
- **Đồng bộ đặc tả Chart `§AF` (`docs/design/COMPONENTS.md`, `docs/design/CHANGELOG.md`, `COMPONENT-DEV-GUIDE.md`, `ui/AGENTS.md`, `AGENTS.md`):** hợp nhất mục `§AF. Biểu đồ (Chart) — nh-chart` vào `COMPONENTS.md`, bổ sung nhóm `dashboard/chart/` (§AF) vào bảng ánh xạ `COMPONENT-DEV-GUIDE.md` §2.1/§2.3 (30 folder `§A–§AF`) và thứ tự triển khai `"dev ui tiếp"` trong `ui/AGENTS.md` §6.
- **Tài liệu & Mockup Dashboard v5 (`docs/design/`):** thêm đặc tả [PAGE-DASHBOARD.md](docs/design/PAGE-DASHBOARD.md), nhật ký thiết kế [docs/design/CHANGELOG.md](docs/design/CHANGELOG.md), mockup `dashboard-v5-{light,dark,mobile}-current.svg` (chuyển v4 sang `superseded`), `docs/design/components/chart/`, và cập nhật `mockups/INDEX.md`, `components/README.md`, `showcase*.svg`.
- **Cập nhật bẫy đã biết (`ui/AGENTS.md` §4):** bổ sung 4 note lỗi phát hiện trong phiên (`flex-wrap: wrap` trong `<table>`, `<th scope="row">` thiếu `text-align: start`, `handleRowClick` bỏ sót `<label>`/custom element, thiếu `@media (prefers-reduced-motion: reduce)`).
- **Rà soát `modern-web-guidance` toàn bộ 5 component `APPROVED` (`button`, `badge`, `form-field`, `segmented`, `table`):** xác nhận Container Query `@container nh-table (max-width: 480px)` đạt chuẩn `size-aware-styling.md`; bổ sung `@media (prefers-reduced-motion: reduce)` còn thiếu cho `nh-button.styles.ts`, `nh-form-field.styles.ts`, `nh-segmented.styles.ts`.
- **Quy tắc kiểm thử tích hợp trên `<nh-table>` trước khi `APPROVED` (`ui/AGENTS.md` §3, `docs/design/COMPONENT-DEV-GUIDE.md` §5):** bổ sung quy tắc bắt buộc ở Bước 3–5 của chu trình 6 bước: mọi component mới (ngoài kiểm thử tiêu chuẩn ở tab riêng) phải được tích hợp vào bảng `TỔ HỢP TƯƠNG TÁC` tại tab `§E · Table` của `showcase.html` (hoặc kích hoạt từ hàng bảng nếu là overlay/container độc lập) và kiểm thử trực quan trên trình duyệt (tương tác, không vỡ hàng, không bắn nhầm `nh-row-click`, không xung đột focus/keyboard) đạt yêu cầu mới được chuyển trạng thái `APPROVED`.
- **Trang Showcase nghiệm thu trực quan (`ui/showcase.html`, `ui/src/showcase/`):** dựng môi trường preview độc lập (Light/Dark theme toggle, Desktop/Mobile 390px viewport switcher, không dùng CSS toàn cục của `app.css`), cấu hình multi-entry trong `ui/vite.config.ts` và hiển thị toàn bộ biến thể/trạng thái của `<nh-button>`, `<nh-badge>`, `<nh-form-field>`, `<nh-segmented>`, `<nh-table>` (bao gồm bảng tổ hợp tương tác đầy đủ các component đã `APPROVED`; đồng thời mở rộng guard `handleRowClick` trong `nh-table.ts` bỏ qua `label, nh-form-field, nh-segmented, nh-button` để thao tác control lồng trong ô không bắn nhầm `nh-row-click`).

- **UI Atom §F — `<nh-toast>` (`ui/src/components/common/toast/`):** triển khai hoàn chỉnh component chồng thông báo theo chu trình 6 bước & `modern-web-guidance` (`nh-toast.ts`, `nh-toast.styles.ts`, `nh-toast.timer.ts`, `nh-toast.types.ts`, `index.ts`, `spec.md`, `design.svg`). Hỗ trợ Light DOM, container `popover="manual"` (`role="region" aria-label="Thông báo"`) ở góc phải dưới (Top Layer), không giới hạn trần toast mặc định (`maxVisible = 0`, giới hạn chiều cao `max-block-size: min(22rem, 45dvh)` tự cuộn dọc không kéo dài trang) với nút `"Tắt hết"` sticky khi có ≥ 2 toast, 4 họ ngữ nghĩa (`success`, `info`, `warning`, `error`), tự tắt sau `8000ms` (tạm dừng khi focus/hover, riêng `error` **không bao giờ tự tắt**), nút đóng ✕ (28px desktop / 44px `pointer: coarse`) kèm trả focus thông minh, `ariaNotify()` + fallback `aria-live="polite"`, hoãn toast vào hàng đợi khi đang có modal `<dialog>` mở, và animation entry/exit Top Layer (`@starting-style` + `transition-behavior: allow-discrete` tách riêng + `prefers-reduced-motion: reduce`). Tích hợp vào `ui/src/showcase/main.ts` (tab `§F · Toast` và kích hoạt từ bảng `TỔ HỢP TƯƠNG TÁC` ở tab `§E · Table`). Trạng thái: **`APPROVED`** (`ui/src/__tests__/nh-toast.test.ts`: 5/5 PASS + Browser QA trên `showcase.html`).
- **UI Atom §G — `<nh-empty-state>` (`ui/src/components/common/empty-state/`):** triển khai hoàn chỉnh component trạng thái rỗng theo chu trình 6 bước & `modern-web-guidance` (guide `icons`) (`nh-empty-state.ts`, `nh-empty-state.styles.ts` dùng token CSS + đăng ký `adoptedStyleSheets`, `index.ts`, `spec.md`, `design.svg`). Hỗ trợ Light DOM, cấu trúc `<div class="nh-empty-state" role="status">` (live region `polite` tự đọc khi khối xuất hiện sau khi lọc/nạp dữ liệu), props `heading` (0.8125rem/600) / `description` (0.6875rem `--muted`, `max-inline-size: 30rem` + `overflow-wrap: anywhere`) / `icon` (Lucide 32px `--faint`, `aria-hidden="true"`, tương phản ≥ 3:1 cả Light/Dark) / `actionLabel` (tái dùng `<nh-button variant="primary" size="sm">` §A), phát `nh-empty-state-action` (`bubbles: true`) khi bấm nút hành động; không animation riêng. Tích hợp vào `ui/src/showcase/main.ts` (tab `§G · Empty State` với 2 cặp biến thể đối lập có/không icon + có/không nút hành động cùng hàng, và ô `<nh-empty-state>` trong `<nh-table>` tại tab `§E · Table` — xác nhận click nút không bắn nhầm `nh-row-click`). Trạng thái: **`APPROVED`** (`ui/src/__tests__/nh-empty-state.test.ts`: 5/5 PASS + Browser QA trên `showcase.html`: Light/Dark + Desktop/Mobile 390px + cặp đối lập cùng hàng chênh `top` 0px).
- **UI Atom §H — `<nh-dialog>` (`ui/src/components/common/dialog/`):** triển khai hoàn chỉnh shell dialog theo chu trình 6 bước & `modern-web-guidance` (guides `dialog`, `light-dismiss-a-dialog`, `prevent-page-scroll-under-modal-dialog`) (`nh-dialog.ts`, `nh-dialog.styles.ts` dùng token CSS + đăng ký `adoptedStyleSheets`, `index.ts`, `spec.md`, `design.svg`). Light DOM trên **thẻ `<dialog>` gốc** — không `role="dialog"`/`aria-modal`/focus trap/Esc tay; shell gồm tiêu đề (`aria-labelledby` tự sinh id, 1rem/700) + `body`/`footer` TemplateResult do caller lắp bằng component `APPROVED` + `size` `form` 560px / `wide` 720px (cộng `calc(100vw - 2rem)` mobile), bo `--radius-card`, padding 20px, backdrop `rgba(15,23,42,.5)`; API `show()` (`showModal()` + fallback jsdom, guard chống double-open), `close(returnValue)` (reset `returnValue=''` sau close theo §H), `requestClose()` (native hoặc bắn `cancel` cancelable); props `dialogId` (hỗ trợ Invoker Commands `command="show-modal" commandfor` không polyfill) và `closedby` `closerequest`/`any`/`none` (progressive enhancement: `any` có fallback `pointerdown`+`pointerup` ngoài rect khi thiếu `closedBy`; `none` bắt `cancel` → `preventDefault` + phát `nh-dialog-cancel`, giữ mở cho form chưa lưu). Events `nh-dialog-open`/`nh-dialog-close` (`detail.returnValue`)/`nh-dialog-cancel` (bubbles). Khóa cuộn nền dùng sẵn rule `dialog:modal` + `dialog::backdrop` trong `tokens.css`; animation dùng `animation.css` (`@starting-style` + `allow-discrete` + reduced-motion). Tích hợp vào `ui/src/showcase/main.ts` (tab `§H · Dialog`: 4 kịch bản xác nhận phá hủy / wide `closedby="any"` / form chưa lưu `closedby="none"` / invoker commands, và nút mở dialog trong ô `<nh-table>` tại tab `§E · Table`). Trạng thái: **`APPROVED`** (`ui/src/__tests__/nh-dialog.test.ts`: 7/7 PASS + Browser QA Chromium: `:modal` đúng cả 2 đường mở, Esc/click ngoài/giữ-dialog theo `closedby`, focus vào dialog & trả về invoker, Mobile 390px thật `setViewportSize` không tràn, console 0 lỗi).
- **Hệ thống chuyển động (`docs/design/animation.css`, `ui/src/styles/animation.css`, `docs/design/UI-SPEC.md` §7, `docs/DESIGN.md` §8, `ui/AGENTS.md`, `docs/design/COMPONENT-DEV-GUIDE.md`):** tách toàn bộ chuyển động thành file CSS riêng nạp sau `tokens.css` (tích hợp `@import "./animation.css"` trong `ui/src/styles/app.css` và `import "../styles/animation.css"` trong `ui/src/showcase/main.ts`). Định nghĩa 6 token thời lượng/easing (`--dur-fast: 120ms`, `--dur-base: 200ms`, `--dur-slow: 320ms`, `--ease-out`, `--ease-in`, `--ease-standard`), keyframes dùng chung chỉ animate `transform` + `opacity`, quy tắc `@starting-style` cho `dialog[open], [popover]:popover-open` kèm `transition-behavior: allow-discrete;` tách riêng khỏi shorthand `transition`, gating `prefers-reduced-motion: no-preference` cho `.nh-live-row` / `.nh-live-dot` / `.nh-toast`, và khối `@media (prefers-reduced-motion: reduce)` (tắt trượt/scale/skeleton/view-transition, giữ chậm `.nh-progress-indeterminate, progress:indeterminate` `8s` thay vì `animation: none`). Rà soát & chuẩn hóa 6 component đã `APPROVED` (`button`, `badge`, `form-field`, `segmented`, `table`, `toast`): thay thế toàn bộ thời lượng/easing hardcode (`120ms ease`, `150ms ease`, `0.2s ease-out`, `0.1s`) sang token `var(--dur-*)` / `var(--ease-*)` và bổ sung `:focus-visible` trong `@media (forced-colors: active)` cho `nh-table.styles.ts` và `nh-toast.styles.ts`. Cập nhật [ui/AGENTS.md](ui/AGENTS.md) (§0, §1, §3, §4) và [COMPONENT-DEV-GUIDE.md](docs/design/COMPONENT-DEV-GUIDE.md) (§3) để agent phát triển UI tiếp theo luôn đọc và tuân thủ `animation.css`. Bổ sung `tests/test_design_spec.py` kiểm chứng đồng bộ `docs/design/animation.css` ↔ `ui/src/styles/animation.css` và đối chiếu token `--dur-*` / `--ease-*`; khôi phục `docs/design/tokens.css` và `docs/DESIGN.md` đồng bộ với bản chuẩn WCAG AA / `modern-web-guidance`.
- **Audit Modern Web Guidance (`docs/MODERN-WEB-AUDIT-2026-11-21.md`):** rà soát 13 chủ đề Modern Web Guidance trên toàn bộ tài liệu thiết kế, mockup và mã nguồn `ui/src/`, lập ma trận bằng chứng và danh sách ưu tiên triển khai tiếp theo (`meta color-scheme` + inline script chống FOUC ở `index.html`, View Transitions, `field-sizing: content`).

### Fixed
- **UI `nh-dialog` (§H) — giãn khung full màn hình khi tắt (báo cáo người dùng, 2026-11-21):** bản đầu đặt `max-inline-size`/`max-block-size` (560/720px) trong selector `dialog.nh-dialog[open]`; khi `close()`, attribute `[open]` bị gỡ ngay trong khi transition exit (`transition-behavior: allow-discrete` trên `display`) còn chạy → cap kích thước mất trước khi ẩn, khung dialog giãn về `inline-size: calc(100vw - 2rem)` (đo thật: 549px → 1211px lúc tắt) rồi mới ẩn. Sửa `ui/src/components/common/dialog/nh-dialog.styles.ts`: chuyển cap kích thước lên selector không gate `[open]` (giữ `display: flex`/layout ở `dialog[open]`); verify lại trên Chromium — form 549→549px, wide 706→706px tại thời điểm tắt, exit animation mượt. Ghi bẫy mới vào `ui/AGENTS.md` §4 (cấm gate thuộc tính kích thước theo `[open]` trên `<dialog>`).

### Tests (cập nhật 2026-11-22)
- `python -m pytest` (giai đoạn 1 + 2 + 4): **28/28 passed** (kiến trúc Micro-Atom, DB & security, routing engine, control plane, CLI `nhctl`, proxy/streaming, REST API/CSRF/SSE, benchmark 300.000 dòng log, và design specs).
- `cd ui && npx vitest run && npm run build`: **33 files / 96/96 Vitest passed** (đủ 30 components `§A–§AF`, `app.test.ts`, `showcase.test.ts`, `screens.test.ts`) + `tsc && vite build` xuất `ui/dist/` (`index.html` + `showcase.html`).
- Playwright Chromium headless QA: `showcase.html` (`30/30` tabs, `0px` grid diffs, `0px` mobile overflow) + live 5 màn hình kết nối FastAPI (`0` console error, `0` HTTP error, `0px` mobile overflow).

### Docs (2026-11-22)
- Cập nhật đồng bộ `README.md`, `SPEC.md`, `AGENTS.md`, `ui/AGENTS.md`, `docs/BACKEND-SPEC.md`, `docs/design/COMPONENT-DEV-GUIDE.md`, `docs/design/CHANGELOG.md` và 22 file `ui/src/components/**/spec.md` lên trạng thái `APPROVED`; các tài liệu đặc tả nền tảng (`docs/DESIGN.md`, `docs/BACKEND-PLAN.md`, `docs/ATOMIC-ARCHITECTURE-RULES.md`, `docs/design/UI-SPEC.md`, `docs/design/COMPONENTS.md`, `skills/routing-studio-agent/SKILL.md`) giữ nguyên vì triển khai bám sát hợp đồng hiện hành.

## [0.1.3] - 2026-11-20

### Added
- **`docs/ATOMIC-RULES-AUDIT-2026-11-20.md`**: audit độc lập bộ quy chuẩn `docs/ATOMIC-ARCHITECTURE-RULES.md` (`0.1.0-rules`, 484 dòng) theo đề nghị §5 của chính tài liệu — ghi nhận **10 bug** (`AB-01`..`AB-10`) và **10 cải tiến** (`AI-01`..`AI-10`), kèm attribution agent và đối chiếu chéo 6 tài liệu nguồn sự thật:
  - `AB-01` (P1, kiểm chứng thực nghiệm ngày `2026-11-20`): lệnh `Select-String -Path "app\**\*.py"` trong `ATOMIC-ARCHITECTURE-RULES.md:130-133`/`:473-476` và `AGENTS.md` §3 trả về **0 file** trên Windows PowerShell 5.1 — thay bằng `Get-ChildItem app -Recurse -Filter *.py | Select-String -Pattern ...`.
  - `AB-02` (P1): số đếm "56 Micro-Atoms + 8 Facades" tại `:152`/`:401` sai so với chính cây §3.1 (thực tế **76 atoms / 9 facades**).
  - `AB-03` (P1): Decomposition Map §3.2 thiếu 4/15 file legacy (`schema_migration.py` 620d, `provider_admin_endpoints.py` 537d, `failover_policy.py` 434d, `main.py` 410d).
  - `AB-04`/`AB-05` (P1): parity lệch `SKILL.md §2` (tool ma `rename_template`/`reorder_templates`/`stage_client_changes`); hợp đồng `set-attribute` lệch 3 nơi và thiếu cờ `base_entity_revision` nên exit code 5 không thể đạt chủ động từ CLI.
  - `AB-06`/`AB-07` (P1): mã guard mẫu Mục 6 không phủ A5/A7 như tuyên bố A8; A3 kẹt transaction với `maintenance_retention_60d.py` (guard chỉ cấm `.commit()` cho tiền tố `repo_*`).
  - `AB-08`..`AB-10` (P2): lỗ hổng `daemon_control_token`/forward mutation qua loopback trong Dual-Mode; 2 file `norm_*_resp` cùng ghi hướng `<->` trùng scope; exit code `2` chồng lấn `4` + thiếu mã lỗi hệ thống.

## [0.1.2] - 2026-11-20

### Added
- **`docs/ATOMIC-ARCHITECTURE-RULES.md`** (`0.1.1-rules`) và **`AGENTS.md`**: xây dựng và hoàn thiện bộ quy chuẩn cấu trúc Micro-Atom & CLI Agent-First cho `nh-router` (đã vá toàn bộ `AB-01`..`AB-10` & `AI-01`..`AI-10` từ `docs/ATOMIC-RULES-AUDIT-2026-11-20.md`):
  - 8 quy tắc cứng (`A1`–`A8`): trần **Micro-Atom ≤ 250 dòng** (`50–180` dòng mục tiêu), **Facade ≤ 100 dòng**, **HTTP API Adapter ≤ 120 dòng**, Typed Pure Functions + Unit-of-Work (`Tx: owner | participant | none` trong header `[ATOM]`), cấm tên file chung chung (`utils.py`, `helpers.py`, `common.py`, `service.py`, `manager.py`...), cây thư mục phẳng 2 cấp + DAG một chiều, lệnh grep đã kiểm chứng PS 5.1 (`Get-ChildItem app -Recurse -Filter *.py | Select-String ...` + `nhctl map --json`), và mẫu test guard AST `tests/test_atomic_architecture.py` (phủ A1–A7, `pytest.skip` rõ lý do).
  - Số đo thật ngày `2026-11-20` tại `<smart-ai-router>\app\` (`stream_executor.py` 629d, `wallet_probe.py` 625d, `schema_migration.py` 620d, `openai_responses.py` 617d...) kèm **Decomposition Map** đầy đủ (76 Micro-Atoms + 9 Thin Facades + 6 HTTP API Adapters) và **Ma trận hướng dịch 1 chiều** cho `norm_atoms`.
  - Đặc tả **CLI Agent-First (`nhctl` / `python -m app.cli`)** là bề mặt điều khiển số 1: `--json` envelope (`schema_version: "1.0"`, `next_suggested_commands`), một nguồn schema `tool_schema_and_aliases.py` (`--mode`, `--expected-revision`), Semantic Exit Codes (`0/2/3/4/5/6/7`), Dual-Mode **Single Writer Path (SQLite)** + tín hiệu read-only `reload-snapshot` (`process_start_time`, `db_path_realpath`), 1-shot batch `nhctl draft apply`, và `nhctl schema --json`.
  - Bổ sung 6 điểm nóng cho AI Agent Reviewer và bảng đối chiếu đóng `AB-01..10`, `AI-01..10`.

### Changed
- **`docs/BACKEND-PLAN.md`** (`0.2.0-plan-rev3`): đồng bộ lộ trình 4 pha và tham chiếu đầu tài liệu theo kiến trúc Micro-Atom ≤ 250 dòng & CLI `nhctl`.
- **`skills/routing-studio-agent/SKILL.md`**: bổ sung hướng dẫn ưu tiên gọi trực tiếp qua CLI `nhctl ... --json` tại §2, đồng bộ 22 tools (`rename_template`, `reorder_templates`, `stage_client_changes`, `undo_version`) và `expected_revision?`.
- **`docs/ATOMIC-RULES-AUDIT-2026-11-20.md`**, **`SPEC.md`** (bump `0.1.2`, thêm `BA-03`), **`README.md`**: cập nhật trạng thái đã vá `AB-01..10`/`AI-01..10`, danh mục tài liệu (`AGENTS.md`, `docs/ATOMIC-ARCHITECTURE-RULES.md`) và nâng badge lên `13/13 Passing`.

### Tests
- Mở rộng `tests/test_design_spec.py` từ 11 lên **13 test** (bổ sung `test_atomic_architecture_rules_and_cli_agent_first_spec` và `test_atomic_rules_address_all_ab_and_ai_audit_items` kiểm chứng đầy đủ `A1`–`A8`, `AB-01..10`, `AI-01..10` và parity `SKILL.md`) — **13/13 PASS**.

## [0.1.1] - 2026-11-20

### Added
- **`docs/BACKEND-PLAN.md`** (`0.2.0-plan-rev2`): tạo mới và hoàn thiện bản kế hoạch & đặc tả kỹ thuật Backend sau vòng review của Agent Z (`BR-01`..`BR-10`, `BI-01`..`BI-10`):
  - Bảng đối chiếu kế thừa từ `<smart-ai-router>` (v2.7.77), mục Anti-Regression ("Đã nói SAI → Quyết định ĐÚNG"), ma trận phân quyền Control Plane 4 Principal (`InvocationContext`, khóa cứng `internal_assistant` draft-only, Same-Origin/CSRF guard), chính sách SSRF (`validate_outbound_url`), mã hóa AEAD cho provider/OAuth/client secrets (`NH_ROUTER_SECRET_KEY`), và phương án dung hòa `BR-02` (cho phép `ui_admin` xem/sao chép client token tại trang Clients theo `UI-SPEC §15`, nhưng bỏ cột `client_token` khỏi `request_logs`, SSE, export và agent tools).
  - Giao thức xuất bản `Transaction-to-Snapshot` (`BI-02`), DDL đầy đủ 13+3 bảng SQLite hợp nhất (bỏ `provider_id` dư thừa ở `leg_credentials`, thêm `entity_revision`/`draft_revision`/`key_generation`, hạch toán `cost_vnd` + `billing_certainty` ở cấp `request_attempts`, `turn_id` fallback `single_<request_id>`).
  - Đặc tả Data Plane & Control Plane (`max_output_tokens`, `time_windows` qua nửa đêm + cấm overlap, tách `provider_quota_exhausted` khỏi `mark_key_dead`, ngữ nghĩa `retry`/`next_key`, patch-by-field khi `commit`, `undo_version`, typed alias cho 18+ tools `SKILL.md`, retention 60 ngày theo lô, SSE heartbeat 10s, benchmark 300k dòng) và bảng đối chiếu đóng 20 hạng mục `BR-01..10`, `BI-01..10`.

### Changed
- **`docs/design/tokens.css`** (vá C1–C4):
  - Chuyển `:root` sang `color-scheme: light dark`, `interpolate-size: allow-keywords`, `accent-color: var(--accent)`, hỗ trợ ghi đè qua `<meta name="color-scheme">` và `[data-theme]` kết hợp `light-dark()` + fallback `@media (prefers-color-scheme: dark)`.
  - Vá toàn bộ 13 cặp màu trượt chuẩn WCAG AA (Light `--muted: #475569`, `--faint: #526077`, `--success: #047857`, `--scrollbar-thumb: #64748b`, `--scrollbar-thumb-hover: #475569`; Dark `--faint: #8496ae`, `--accent: #60a5fa`, `--scrollbar-thumb: #64748b`, `--scrollbar-thumb-hover: #94a3b8`) và bổ sung các token thiếu (`--surface-topbar`, `--text-secondary`, `--border-strong`, `--accent-fill`, `--accent-text`, `--success-fill`, `--error-fill`, `--shadow`, `--font-mono`, `--target-size`), kèm `@media (prefers-contrast: more)` và `@media (forced-colors: active)`.
  - Bỏ `* { scrollbar-width: thin; scrollbar-color: ... }`, đặt trên `:root, .scroller` và bọc `::-webkit-scrollbar` trong `@supports not (scrollbar-color: auto)` kèm `scrollbar-width: auto`.
  - Thêm khóa cuộn modal thuần CSS bằng `dialog:modal { overscroll-behavior: contain; }` và `dialog::backdrop { overflow: hidden; overscroll-behavior: contain; }`.
- **`docs/design/COMPONENTS.md`** (vá C1–C3, M1–M4, M6):
  - Cập nhật §A–§E, §P, §AC, §AD dùng `min-block-size` và `rem` thay `height` cố định, chuyển viền control sang `--border-strong` và nền đặc chữ trắng sang `--accent-fill`/`--success-fill`/`--error-fill`.
  - Cập nhật §C (Form): tắt autocorrect cho mã/URL/key, đồng bộ `:user-invalid` ↔ `aria-invalid` + `aria-describedby` + live region, dùng `<input type="checkbox" switch>` có fallback.
  - Cập nhật §D (Tab pill): dùng `focusgroup="tablist nomemory"` + gạch chân pseudo-element cho Forced Colors Mode + `hidden="until-found"`.
  - Cập nhật §F (Toast): dùng `popover="manual"` trong `role="region"`, `ariaNotify()`, tạm dừng timer 8s khi có focus và hoãn toast nền khi modal mở.
  - Cập nhật §H (Dialog): dùng `showModal()`/`command="show-modal"`, `closedby`, `returnValue`, bỏ `body { overflow: hidden }`.
  - Cập nhật §J (Popover): tách 3 chế độ (`auto` + `commandfor` + `focusgroup` + `<hr>`, `hint` + `interestfor`, dropdown), bọc CSS Anchor Positioning trong `@supports (position-area: block-end)`, tách `transition-behavior: allow-discrete` khỏi shorthand `transition`.
  - Cập nhật §K (Collapsible): dùng `<details>`/`::details-content` hoặc `<button aria-expanded>` + `hidden="until-found"` + `beforematch`.
  - Cập nhật §L & §T: dùng `<progress>` gốc cho tiến trình/spinner/quota bar, tách riêng selector `-webkit-` và `-moz-`, giảm tốc animation khi `reduced-motion`.
  - Cập nhật §M, §R (copy bằng Invoker Commands + `opacity: 0` status), §Z (cột `TEXT_TOOL` bỏ hẳn option `"— chưa nối"`), §AE (bọc `<search>`).
- **`docs/design/UI-SPEC.md`** (vá C3–C4, M1, M3–M5):
  - Thêm `<meta name="text-scale" content="scale">`, bỏ `font-size` cố định ở `:root`/`html`, chuyển thang chữ sang `rem` + `line-height` không đơn vị + `min-block-size` (§1, §6); đồng bộ bảng token §2–§3.
  - Bổ sung `<meta name="color-scheme">` + inline script chống FOUC, quy chuẩn View Transitions + focus routing, `field-sizing: content` kèm giới hạn `min/max-inline-size`, `text-wrap: balance` chỉ đặt trên heading (§7).
  - Nâng touch target `@media (pointer: coarse)` lên ≥ 44×44px, thêm `safe-area-inset-bottom` & `scroll-padding-bottom` cho bottom nav, bọc bảng Logs/lane cuộn ngang trong `tabindex="0" role="region"` (§9, §10, §14).
  - Cập nhật luật `moveBefore()` chỉ gọi khi `pointerup` với `touch-action: none` chỉ đặt trên tay kéo `⋮⋮` (§10), đồng bộ cột `TEXT_TOOL` (§15), thêm guard `!event.isComposing` cho ⌘K (§16).
- **`docs/DESIGN.md`** (§5, §8 — vá M6): bổ sung quy chuẩn Lit Web Components (ưu tiên Light DOM hoặc giữ ID ARIA/Invoker cùng cây DOM, `connectedMoveCallback()`, `font: inherit` trong Shadow DOM, cấm `:host-context()`).
- **`docs/BACKEND-AUDIT-2026-11-20.md`**: chuyển phán quyết mục #3 (`harness_atoms`, 7 client harness adapters) từ **GIỮ** sang **BỎ** theo chốt 2026-11-20 (client định danh thuần bằng token ở trang Clients; chuẩn hóa giao thức chỉ ở `norm_atoms`), đồng bộ mục 4; cập nhật mục `5.5` ghi nhận toàn bộ `BR-01`..`BR-10` và `BI-01`..`BI-10` đã được vá vào `docs/BACKEND-PLAN.md` (`0.2.0-plan-rev2`).
- **`docs/UI-AUDIT-2026-11-20.md`**, **`SPEC.md`** (bổ sung dòng `BA-02`, dẫn chiếu `docs/BACKEND-PLAN.md` `0.2.0-plan-rev2`), **`README.md`**: cập nhật trạng thái 10 hạng mục từ PENDING → DONE và đồng bộ badge `11/11 Passing`.

### Tests
- Mở rộng `tests/test_design_spec.py` từ 4 lên **11 test** (bổ sung kiểm tra WCAG 2.1, `::-webkit-scrollbar`, `<dialog>`, đồng bộ token, quy chuẩn M1–M6, tính đầy đủ của `docs/BACKEND-PLAN.md`, và kiểm chứng đóng đủ 20 mã `BR-01..10`/`BI-01..10` cùng ràng buộc DDL/trust-boundary trong `docs/BACKEND-PLAN.md`) — **11/11 PASS**.

## [0.1.0] - 2026-11-20

### Added
- Khởi tạo git repository và `.gitignore` chuẩn hóa cho môi trường Python/Node/Vite.
- Tạo báo cáo audit UI `docs/UI-AUDIT-2026-11-20.md` đối chiếu `docs/design/tokens.css`, `docs/design/COMPONENTS.md`, `docs/design/UI-SPEC.md` và `docs/DESIGN.md` với bộ quy chuẩn `modern-web-guidance` (phiên bản `2026_11_10-47b4c80e`), kèm phép đo tương phản WCAG 2.1 cho toàn bộ bảng màu và danh mục 10 hạng mục cần cập nhật (`C1`–`C4`, `M1`–`M6`).
- Tạo `SPEC.md` (v0.1.0) tổng hợp kiến trúc hệ thống, stack kỹ thuật đã chốt, danh mục tài liệu và Audit & Bug Fix Matrix.
- Tạo `CHANGELOG.md` làm nhật ký thay đổi chuẩn của dự án.
- Tạo bộ test kiểm chứng baseline `tests/test_design_spec.py` (4 test kiểm tra bộ tài liệu cốt lõi, mục lục mockup và các token nền tảng trong `docs/design/tokens.css`).
- Kế thừa nguyên trạng bộ tài liệu thiết kế ban đầu: `docs/DESIGN.md`, `docs/BACKEND-AUDIT-2026-11-20.md`, `docs/design/UI-SPEC.md`, `docs/design/COMPONENTS.md`, `docs/design/tokens.css`, 74 file trong `docs/design/mockups/` (59 bản `*-current.svg`), và `skills/routing-studio-agent/SKILL.md`.

### Changed
- Cập nhật `README.md` bổ sung badge trạng thái test (`4/4 Passing`) và mục lục đầy đủ tới các tài liệu đặc tả, báo cáo audit và lệnh chạy test.
