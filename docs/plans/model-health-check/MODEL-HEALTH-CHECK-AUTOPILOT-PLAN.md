# Autopilot — Kiểm tra model theo leg và kiểm tra dây

Ngày lập: 2026-12-22. Trạng thái: **DRAFT cho toàn lượt chạy — P01 phải khóa điều kiện kiến trúc/ownership trước triển khai**; cấu trúc 13 pha đã chuẩn bị để parse. Chưa đăng ký/chạy. Chuẩn bị cho chế độ handoff; quyền và checks thực tế do Host cấu hình khi đăng ký.

## Mục tiêu và điều kiện hoàn tất

Triển khai hai tính năng độc lập theo [đặc tả nguồn](IMPLEMENTATION-PLAN.md):
- Leg Inspector → Chẩn đoán: kiểm tra các model API provider trả về bằng credential của leg; không tự đổi model cấu hình.
- Vùng dây: kiểm tra model hiệu lực của từng occurrence sau mở rộng dây con; không liệt kê tất cả model, không dừng khi leg đầu pass/fail.
- Hoàn tất khi CLI, API, UI, cancellation, quyền, không tác dụng phụ và ma trận hồi quy đạt; version/build đồng bộ, có bằng chứng offline và ghi rõ chưa live verify.

Mọi phiên phải đọc file này, chi tiết pha tương ứng, đặc tả nguồn và bàn giao pha trước. Không chỉ thực hiện câu tóm tắt trong bảng. Trong chi tiết dưới đây, “nguồn/source” luôn là docs/plans/model-health-check/IMPLEMENTATION-PLAN.md; execution/ luôn là docs/plans/model-health-check/execution/; CONTRACT.md và HANDOFF.md nằm trong thư mục execution/ đó, chưa tồn tại và sẽ tạo ở P01. UI-SPEC là docs/design/UI-SPEC.md; CLI-GUIDE là docs/guides/CLI-GUIDE.md. direction-approved.md, polish-log.md và prototype đều nằm trong docs/plans/model-health-check/. Các đường dẫn còn lại tương đối từ workspace trừ khi lệnh ghi cwd khác.

## Bối cảnh đã xác minh

- Workspace: D:/Code/nh-router, không phải checkout DSH. Kế hoạch Autopilot này nằm cùng thư mục với đặc tả nguồn, tại docs/plans/model-health-check/MODEL-HEALTH-CHECK-AUTOPILOT-PLAN.md.
- Manifest Python yêu cầu >=3.11; UI version 0.9.17, Node ^22.12.0 hoặc ^24.0.0 hoặc >=26.0.0. UI có scripts test = vitest run, build = tsc && vite build.
- Endpoint hiện có nằm ở app/atoms/L4b_http/http_catalog_model_check/atom.py; probe ở app/atoms/L3_protocol_bridge/upstream_model_probe/atom.py. Endpoint cũ dùng catalog, không mặc nhiên test model draft.
- Chain expander tại app/atoms/L2_domain/chain_expander/atom.py; overlay tại app/atoms/L2_domain/routing_overlay_view/atom.py; CLI runtime tại app/atoms/L4a_cli/cli_runtime/atom.py và cli_runtime_core/atom.py.
- Studio tại ui/src/screens/screen-studio.ts; model picker hiện dùng provider probe có thể ghi trạng thái. Không tái sử dụng endpoint đó nguyên xi cho listing diagnostic.
- Có thay đổi chưa commit trong source, version, UI và docs; bảo toàn toàn bộ. Snapshot git status đầu mỗi pha, đọc diff trước sửa, không reset/clean/stash/commit công việc ngoài phạm vi.
- Hướng đã chọn trong [direction-approved.md](direction-approved.md). Đây là chuyển kế hoạch cùng hướng Inspector sang Autopilot, không tạo thiết kế mới; không cần ba hướng mới. Prototype chỉ tham khảo vị trí; polish thị giác chưa hoàn tất.
- Parser @local/dsh-autopilot 0.2.19 được tìm qua runtime; bảng này không tự thiết lập quyền read/write/checks hay tự đăng ký dự án.

## Ràng buộc chung của mọi pha

Đọc AGENTS.md, app/AGENTS.md hoặc ui/AGENTS.md tương ứng, SPEC.md và ATOM.md liên quan. Dùng Graphify trước tìm cấu trúc code, đọc current file khi dirty/index thiếu. Tuân B1–B10, DAG, Tx, 3 file/atom, RED → GREEN → APPROVED; không nhét thêm God-module. Tên atom mới dưới đây là dự kiến, P01 xác nhận rồi ghi mapping trong hợp đồng triển khai.

Không gọi upstream thật, không ghi DB live, không restart/reload dịch vụ đang phục vụ, không cài dependency hoặc sửa DSH/profile. Test dùng MockTransport, clock giả, SQLite tạm và dữ liệu giả. Không sửa crypto hoặc cơ chế mã hóa; chỉ dùng API credential hiện có, không lộ secret. Không test bằng tài khoản trả phí. Live smoke không thuộc tiêu chí bắt buộc của lần chạy này.

Không tự retry/next_key/next_leg, chạy Error Script, commit draft, bật leg, đổi health/cooldown, wallet/last_ping hoặc usage routing. Chỉ chẩn đoán sinh văn bản tối thiểu, không chứng minh mọi capability hay routing end-to-end.

Mỗi pha source phải đồng bộ patch version hiện tại ngay trước bàn giao theo AGENTS.md: app/__init__.py, pyproject.toml, ui/package.json và lockfile nếu cần, SPEC.md, CHANGELOG.md, README.md, AGENTS.md, app/AGENTS.md, ui/AGENTS.md; chạy build tại ui/ và guard version. Không hardcode phiên bản kế tiếp từ mốc 0.9.17. Phạm vi metadata/version này áp dụng cho P02–P13 khi chạm source. P01 chỉ docs không bump.

Phạm vi ghi chung: docs/plans/model-health-check/execution/ (tạo mới, hợp đồng, bàn giao và bằng chứng ngắn), artifacts/model-health-check/ (tạo mới, fixture/browser reports), .pytest_cache/ và __pycache__ phát sinh, ui/dist/ và cache build/test khi pha build. Không ghi file MODEL-HEALTH-CHECK-AUTOPILOT-PLAN.md này hoặc đặc tả nguồn đã đóng băng khi chạy Host. Không sửa prototype/hướng đã duyệt để hợp thức hóa UI sai. Phát hiện xung đột cần ghi quyết định ở execution/CONTRACT.md; thay đổi nghiệp vụ lớn phải dừng xin quyết định, không tự mở rộng.

## Giả định và điều kiện cần xác minh ở P01

V1 job RAM theo một process, không DB mới; P01 phải xác minh deployment/ownership trước khi viết coordinator. Không suy ra UI user ID là principal bảo mật. Nếu không thể chứng minh isolation hoặc multi-worker làm RAM không đúng, ghi điều kiện chặn cụ thể; không tự chọn kiến trúc distributed ngoài phạm vi.

Các mặc định nguồn: 200 mục/job; tuần tự 1, global 2 probe, 1/provider; 1 active batch/user, 4/process; 20 completed jobs, TTL 30 phút; preview 60s; item 30s cho phép 1–120s; deadline tổng 10 phút; output cap đề xuất 64 tokens khi protocol hỗ trợ. P01 khóa điểm bắt đầu deadline (listing thuộc preview), vòng đời token và quota; không để deadline job bắt đầu trước job mà không có mô hình rõ ràng. Protocol không có budget hữu hạn đã kiểm chứng phải unsupported, không bỏ cap để gọi được.

Lệnh CLI/API và atom mới trong đặc tả là đề xuất, không giả là đã tồn tại. CLI trước HTTP được test bằng adapter mock/in-process; tích hợp online thật bằng server fixture sau P08.

## Lộ trình tuần tự

| Xong | Mã | Phạm vi phiên | Điều kiện hoàn thành |
|---|---|---|---|
| [ ] | P01 | Khóa hợp đồng thực thi trong execution/CONTRACT.md: ownership, snapshot, deadline, protocol budgets và mapping atom/tests theo đặc tả nguồn | Có quyết định dựa trên code cho mọi điểm tiên quyết, ma trận yêu cầu → pha, phạm vi bảo toàn dirty files; không sửa sản phẩm hay gọi upstream |
| [ ] | P02 | Tạo planner thuần dựng snapshot live/draft, credential eligibility và occurrence của dây | Fixture draft A→B gửi target B; chain/subchain giữ thứ tự và hook, cycle/missing bị chặn, không listing/generation hay mutation; unit và guard đạt |
| [ ] | P03 | Tạo RAM preview/job store có ownership, revision, TTL, quota và idempotency | Test clock/race xác minh một preview một job, stale/expired/cross-user bị từ chối, không evict active, không lưu secret; unit và guard đạt |
| [ ] | P04 | Tạo listing model read-only theo credential của leg, nối vào preview | MockTransport chứng minh đúng key/protocol, dedupe chính xác, completeness trung thực, quá 200 không cắt im lặng, preview không generation/ghi trạng thái |
| [ ] | P05 | Củng cố single-model probe: budget, deadline, terminal errors, hook/prompt parity và redaction | Bốn protocol/Codex có fixture; text delta rồi terminal lỗi không pass, unsupported cap không gửi, lỗi/reply không lộ secret, legacy regression đạt |
| [ ] | P06 | Tạo coordinator chạy job tuần tự với limiter chung, cancellation và recheck credential | Fake executor chứng minh không gửi trùng/retry/đổi key, fail vẫn chạy mục tiếp, cancel/deadline không gửi mục kế; quota và cleanup tests đạt |
| [ ] | P07 | Thêm CLI preview/run/status/cancel, JSON/exit codes và online/offline adapter | In-process CLI chứng minh preview 0 generation, confirm mới chạy, Ctrl+C hủy thật, dual-mode không gọi HTTP helper nội bộ; tests đạt |
| [ ] | P08 | Thêm HTTP adapters và composition lifecycle, tích hợp CLI online với server fixture | Auth/origin/ownership, 202/409/410/429, polling/cancel/restart và legacy response shape đạt; CLI online dùng cùng job store |
| [ ] | P09 | Tạo UI API/state module chung cho preview/start/poll/cancel và phục hồi active jobs | Vitest response đảo thứ tự, đổi user/scope, stale, mất mạng/restart không tự chạy lại, polling terminal dừng và cancellation API đúng |
| [ ] | P10 | Tích hợp kiểm tra mọi model và model hiện tại vào Inspector Chẩn đoán | Test chọn key/listing/confirm/progress/lọc/retry lỗi rõ phạm vi; model hiện tại đúng nguồn draft/live, không tự đổi model/toast hay generation trước confirm |
| [ ] | P11 | Tích hợp kiểm tra dây và báo cáo inline tại lane | Fixture A→B→C gồm B lỗi vẫn test C, đúng occurrence/model/hook, không listing, chọn hàng mở đúng leg và giữ báo cáo; Vitest đạt |
| [ ] | P12 | Kiểm chứng và polish hai luồng trên Chromium fixture production build, responsive/accessibility | Desktop 1440, mobile 390/320, sáng/tối, zoom 200%, keyboard/focus và cancel/stale đạt; ảnh trước/sau hai vòng, không overflow/pageerror, không upstream thật |
| [ ] | P13 | Nghiệm thu tích hợp offline, hoàn thiện hướng dẫn và bàn giao release | Ma trận nguồn §7–8 có bằng chứng, backend/UI suites và build/version đạt, side-effect assertions sạch; ghi rõ chưa live/screen-reader verify, không triển khai dịch vụ |

## Chi tiết pha

### P01 — Hợp đồng trước triển khai
- Đọc: đặc tả nguồn toàn bộ; AGENTS.md; app/AGENTS.md; ui/AGENTS.md; SPEC.md; UI-SPEC §10; direction-approved.md; polish-log.md. Đọc current probe, HTTP model check, overlay, chain expander, principal/user và startup topology qua Graphify.
- Ghi: chỉ docs/plans/model-health-check/execution/CONTRACT.md và HANDOFF.md (mới).
- Làm: xác nhận ownership server từ credential/principal tin cậy, UI workspace selection không tự cấp quyền. Xác nhận một process/worker, bounded RAM cleanup/lifecycle. Khóa deadline preview/listing/job, retry failed subset với preview mới và single-model scope; chọn mapping semantic exit code thật từ runtime CLI; xác minh auth-optional/OAuth và protocol budget. Vẽ DAG import hợp lệ; mỗi atom có ngân sách dòng và test dự kiến. Lập ma trận bao phủ mọi mục §7–8 nguồn, phân P02–P13.
- Kiểm: đọc/đối chiếu code và liên kết, không chạy test sản phẩm ở pha chỉ tài liệu. Không thay requirement bằng giả định.
- Bàn giao: hợp đồng đủ để P02–P08 không tự đoán; liệt kê đường dẫn xác minh, constraints và blockers có bằng chứng. Chỉ hoàn tất nếu không còn quyết định bắt buộc chưa giải quyết.

### P02 — Planner snapshot và dây
- Đọc: CONTRACT.md, nguồn §3.2/4.1/5.2/7.1; chain_expander, routing_overlay_view và ATOM.md/tests liên quan.
- Ghi dự kiến: app/atoms/L2_domain/model_check_plan/, tests/atoms/test_L2_model_check_plan.py; chỉ mở rộng expander/overlay nếu cần occurrence path, kèm regression.
- Làm: tạo schema immutable không secret; resolve model/config theo source/revision; chọn key active đủ điều kiện, auth-optional đúng cấu hình; giữ occurrence/hook, include_disabled rõ nghĩa. Cấu trúc lỗi chặn trước mạng. Planner không import HTTP hoặc gọi mạng.
- Kiểm: RED→GREEN unit mới; tests/atoms/test_L2_chain_expander.py, tests/atoms/test_L2_draft_validator.py, tests/integration/test_studio_model_change.py khi chạm resolver; guards chung.
- Bàn giao: fixture/model/result contract, trường stale và target snapshot cho store/listing.

### P03 — Preview/job store
- Đọc: P02 handoff, nguồn §4.3/5.1/5.2; patterns RAM store hiện có.
- Ghi dự kiến: app/atoms/L1_persistence/model_check_job_store/ và tests/atoms/test_L1_model_check_job_store.py; tách atom nếu trần B1.
- Làm: atomic start/idempotency/owner checks, expiry/capacity, revision monotonic, immutable result copies; preview giữ server-validated target nhưng không secret. Trạng thái terminal/count invariant, stale và revoked credential revision, restart mất job trung thực. Không DB schema.
- Kiểm: fake clock, concurrent starts và cancel transitions; owner khác không đọc/list/cancel; active không bị evict; quota/TTL đúng; guards.
- Bàn giao: store API lifecycle và test fixture cho coordinator.

### P04 — Model listing không side effect
- Đọc: P02–P03, nguồn §3.1/4.1; outbound_probe_and_pin và upstream_http_probe hiện hữu.
- Ghi dự kiến: app/atoms/L3_protocol_bridge/upstream_model_catalog/ và tests/atoms/test_L3_upstream_model_catalog.py.
- Làm: listing đúng key của leg, SSRF pinning/no unsafe redirect, timeout/body bound; pagination chỉ khi adapter chứng minh hỗ trợ, không bịa endpoint; completeness false/unknown đúng thực tế. Dedupe exact ID, giới hạn 200, không local fallback. Adapter để P06 inject limiter chung; không tự tạo limiter cạnh tranh.
- Kiểm: MockTransport 401/403/429/timeout/malformed/empty/pagination; state trước/sau last_ping/wallet/key bất biến; chain preview tuyệt đối không gọi listing.
- Bàn giao: safe listing result/errors, preview count và limiter integration points.

### P05 — Probe hữu hạn và kết luận đúng
- Đọc: nguồn §4.2/7.2; current upstream_model_probe và tests/atoms/test_L3_upstream_model_probe.py, prompt replacements và wire headers.
- Ghi: upstream_model_probe atom và test hiện có; atom nhỏ mới nếu cần, theo CONTRACT.md.
- Làm: cap đúng protocol/model với fixture wire, timeout bao trùm read, SSE terminal error precedence, HTTP 200 error envelope; prompt replacements và hook UA/header đúng thứ tự. Redact reply/lỗi trước truncate; không log nội dung. Không đổi policy routing production hay legacy response shape; phần scope batch có guard rõ ràng.
- Kiểm: JSON/SSE/empty/malformed/oversize/SSRF/DNS/redirect/network; unsupported budget 0 sends; cancel không bị nuốt. Legacy tests/atoms/test_L4b_http_catalog_model_check.py và guards.
- Bàn giao: supported/unsupported budgets cụ thể, output contract, giới hạn OAuth; không dùng live làm chứng cứ.

### P06 — Coordinator
- Đọc: P02–P05 handoffs, nguồn §4.3/5.2/7.3.
- Ghi dự kiến: app/atoms/L3_protocol_bridge/model_check_executor/ và model_check_coordinator/ cùng tests tương ứng; store APIs nếu cần.
- Làm: shared process/provider limiter bao listing và single-model mới; sequential per job; task lifecycle/cancel scopes; recheck key trước send nhưng không xoay; cancel đóng stream, deadline skip phần chưa gửi. Freeze target, một send/item, lỗi item không dừng toàn dây. Snapshot metrics/billing/routing không bị ghi bởi diagnostic.
- Kiểm: deterministic concurrency/quota, double start, revoke key midrun, cancel DNS/read/queue, total deadline, cleanup và count invariant; full coordinator tests/guards.
- Bàn giao: service facade độc lập FastAPI để CLI/HTTP dùng; wiring startup/shutdown chưa tự chạy server live.

### P07 — CLI Agent-First
- Đọc: P06 API, nguồn §5.3, cli_runtime/cli_runtime_core/cli_catalog và CLI-GUIDE.
- Ghi dự kiến: app/atoms/L4a_cli/cli_model_checks/, registration tại CLI atom hiện hữu, tests/atoms/test_L4a_cli_model_checks.py.
- Làm: xác nhận tên parser không đè command; preview mặc định, confirm tường minh, source/revision/cred/include_disabled, status/cancel/wait; exit codes đúng dự án. Online dùng transport adapter mock tới HTTP contract P08, offline cùng executor tồn tại trong process; không hứa cross-process offline jobs.
- Kiểm: in-process CLI fake server/executor, help/JSON không secret, Ctrl+C cleanup; preview không generation; confirm/run/cancel errors đúng code; không subprocess tràn lan.
- Bàn giao: HTTP contract mà P08 phải thực thi; không coi integration online thật đã xong.

### P08 — HTTP và lifecycle
- Đọc: P07, nguồn §5.1; app/main.py, http control auth/origin, model check cũ, startup/lifespan hiện tại.
- Ghi dự kiến: app/atoms/L4b_http/http_model_checks/ (chia adapters ≤120 dòng khi cần), app/main.py wiring, tests/atoms/test_L4b_http_model_checks.py, tests/integration/test_model_checks.py.
- Làm: preview/start/list/get/cancel, status mapping, owner enforcement, source validation; lifecycle task group store/limiter dùng chung; không background task mồ côi. Nối CLI online in-process server. Legacy check endpoint tương thích và không lách limiter.
- Kiểm: HTTP/CLI integration MockTransport, không token/public/user ID spoof; start expired/stale/other owner, reconnect/idempotency, restart not-found; legacy tests và guards.
- Bàn giao: API verified bằng fixture, không live deploy.

### P09 — UI state/API
- Đọc: ui/AGENTS.md, source §3.3/5, API P08, ui/src/lib/ và Studio state hiện có; nạp modern-web-guidance trước viết JS/UI.
- Ghi dự kiến: module chuyên biệt trong ui/src/lib/ cho model-check API/state và ui/src/__tests__/model-check-state.test.ts; không tăng God-screen.
- Làm: typed safe results, source/revision, preview/start nonce, polling 1s/backoff/visibility, terminal stop, active recovery, user isolation, cancel server. Lọc view không đổi targets; responses cũ không đè revision mới.
- Kiểm: npm test -- --run src/__tests__/model-check-state.test.ts tại ui/ (đường dẫn mới sau tạo); fake timers, đảo response, stale/user switch/dispose/restart; full build/version.
- Bàn giao: state contract dùng chung cho P10/P11, fixture API.

### P10 — Inspector
- Đọc: P09, source §3.1/3.3, direction-approved.md, prototype, UI-SPEC §10; modern-web-guidance.
- Ghi: ui/src/screens/screen-studio.ts wiring, module render riêng mới trong ui/src/screens/, CSS liên quan, ui/src/__tests__/studio-model-check.test.ts và test mới theo scope.
- Làm: credential/listing preview/count/cost warning/confirm, inline progress/results/details, stop/retry failed với preview mới; model hiện tại dùng snapshot nguồn đúng. Giữ panel 312px và drawer; không tự chọn model hoặc toast trùng. Không thêm tùy chọn “Dùng model này” ngoài luồng chọn model sẵn có nếu không cần.
- Kiểm: npm test -- --run src/__tests__/studio-model-check.test.ts src/__tests__/studio-mobile-inspector.test.ts tại ui/ và tests mới; generation trước confirm=0, filter không giảm phạm vi, không state nhầm leg; build.
- Bàn giao: component/state hooks cho báo cáo dây, screenshots fixture nếu có.

### P11 — Kiểm tra dây
- Đọc: P10, source §3.2/7.1, lane/selection hiện tại.
- Ghi: Studio wiring và module render báo cáo dây riêng; ui/src/__tests__/studio-chain-check.test.ts (mới), regression selection/compact khi cần.
- Làm: action lane độc lập, source badge, preview occurrences/model/key/disabled, inline ordered results; selected row mở đúng leg nhưng giữ report; không gộp model batch. Cấu trúc lỗi/cycle và empty rõ ràng.
- Kiểm: npm test -- --run src/__tests__/studio-chain-check.test.ts src/__tests__/studio-selection.test.ts src/__tests__/studio-compact.test.ts tại ui/; Mock API A→B→C/B fail, nested duplicate leg/hooks, stale draft, include-disabled; build.
- Bàn giao: hoàn chỉnh hai luồng để P12 kiểm browser.

### P12 — Browser và polish
- Đọc: P10/P11, polish-log.md, UI-SPEC và hướng Inspector; nạp huashu-design/modern-web-guidance và skill browser thích hợp trước thao tác.
- Ghi: artifacts/model-health-check/ browser scripts/images/report; execution/P12.md; source UI liên quan nếu sửa phát hiện, kèm tests/version. Không đổi thiết kế đã duyệt.
- Làm: fixture server/local bundle production trên cổng riêng được quản lý chỉ dùng test, không đổi server đang phục vụ; ngăn request external và ghi evidence network. Hai vòng chụp→xem→sửa rõ ba vấn đề hoặc nhận xét thực tế; viewport/theme/zoom/long names/200 rows, focus/Tab/Escape/reduced-motion/progress, cancel/stale/error/restart.
- Kiểm: assertions DOM/layout, network count, pageerror; không overflow 1440/390/320; screenshot thật trước/sau, không dùng ảnh prototype thay chứng cứ. Nếu công cụ xem ảnh không có thì ghi chưa verify, không tự đánh polish đạt.
- Bàn giao: báo cáo browser gắn fixture/build/version, giới hạn screen reader/touch thật; dọn process test đã tạo.

### P13 — Nghiệm thu và tài liệu
- Đọc: mọi handoff và nguồn §7–8; ma trận CONTRACT.md.
- Ghi: docs/design/UI-SPEC.md, docs/guides/CLI-GUIDE.md, docs/guides/OPERATIONS.md, metadata/version chung, execution/ACCEPTANCE.md và HANDOFF.md; sửa source/test đúng feature nếu regression phát hiện.
- Làm: đối chiếu từng yêu cầu với test/report, integrated CLI/API/UI fixture; no-mutation assertions, owner isolation, draft/live wire, legacy compatibility. Ghi rollout/restart thủ công cho người dùng nhưng không tự restart; giữ chưa live verify rõ ràng.
- Kiểm tại gốc: python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/ -k "not test_b10_ui_untouched"; chỉ dùng test harness offline, xác minh không gọi real endpoints trước chạy. Tại ui/: npm test và npm run build. Guard version và build artifact khớp; git diff --check phân biệt lỗi có sẵn với lỗi mới.
- Bàn giao: tổng kết yêu cầu, thay đổi, version, commands/results thật, evidence paths, giới hạn và hướng dẫn vận hành. Không tuyên bố production đã chạy.

## Kiểm chứng và bàn giao chung

Sau mỗi pha source: chạy test atom có mục tiêu + tests/atoms/test_arch_guard.py và tests/test_design_spec.py tại gốc. Khi pha thật sự sửa UI hoặc bump/rebuild UI theo rule version, đối chiếu B10 với AGENTS.md, không sửa guard để qua test; dùng loại trừ test_b10_ui_untouched như quy trình dự án. Tại ui/ chạy npm run build sau đổi source/version. Test file mới phải được tạo trước khi gọi; tên dự kiến ở trên cần map lại theo CONTRACT.md nếu đổi. Exit 5, skip hay lời xác nhận không thay bằng chứng.

Mỗi pha ghi execution/Pxx.md và cập nhật execution/HANDOFF.md: mã, baseline/diff được giữ, file thực sửa, version, commands/cwd/results, RED/GREEN khi có, artifacts, thiếu sót, đầu vào pha tiếp. Không chép transcript/secret/log dài. Mọi đường dẫn thư mục ghi ở đây là phạm vi dự kiến, không tự cấp quyền Host.

Worker tự sửa lỗi và kiểm tra lại trong cùng pha. Khi session đổi, checkpoint đủ để tiếp tục đúng pha; không đánh xong để chuyển phiên, không tự thêm trần số lần sửa/session hoặc timeout Host. Sau bàn giao ngừng ghi để Host chọn bước kế. Tôn trọng pause/stop; không yêu cầu routine Resume. Tiến độ Host và handoff riêng, không sửa checkbox MODEL-HEALTH-CHECK-AUTOPILOT-PLAN.md đã đóng băng.

## Hợp đồng phiên mới và khôi phục Autopilot

Đối chiếu cập nhật skill autopilot-plan ngày 2026-12-22; giữ nguyên P01–P13 và toàn bộ tiêu chí tính năng.

- Mỗi pha bắt đầu bằng một session mới do Host điều phối. Sau khi đã được người dùng yêu cầu chạy, các thao tác thường lệ và việc chuyển pha không cần xin xác nhận lại; worker bàn giao rồi để Host tiếp tục, không tự mở lượt chạy trùng.
- Khi gián đoạn do mất mạng/mất điện cần can thiệp, người dùng chỉ bấm **Tiếp tục** một lần; Host tự đối soát và khôi phục. Không thêm bước yêu cầu người dùng bấm Đối soát, đọc mã lỗi hoặc quyết định kỹ thuật phục hồi.
- `TURN_ABORTED` không tự chạy lại. Chỉ sau Resume tường minh và kiểm tra hợp lệ, Host mở session mới cho pha còn dở, giữ các pha đã hoàn tất và không phát lại prompt cũ. Worker đọc checkpoint, kiểm tra hiệu ứng đã xảy ra trước khi tiếp tục, không thực hiện lại thao tác một cách mù quáng.
- Checkpoint trong execution/HANDOFF.md phải nêu pha đang dở, công việc đã có bằng chứng hoàn tất, file đã đổi, kiểm thử đã chạy, thao tác/process còn dang dở và bước kế tiếp. Không đánh dấu pha xong chỉ để né lỗi runtime hoặc đổi session.
- Giữ nguyên nguồn kế hoạch và snapshot ngân sách của run đã lưu; không sửa plan/hash để chữa `CONFIG_CHANGED`, không tự nâng hạn mức để ép tiếp tục. Nếu phát hiện file này đã gắn với run còn hoạt động, mọi đề xuất sửa tiếp phải đặt ở bản riêng, không ghi đè nguồn đã đóng băng.
- Skill mới mô tả mặc định run mới: timeout Host tắt, `resumeOnRestart: true`, `maxSessionsPerPhase: 5`. Đây là mặc định cấu hình đăng ký, không phải thiết lập phát sinh từ Markdown này; không áp ngược lên run cũ, không chia lại 13 pha hoặc tự tăng trần. Giữ mọi giới hạn tường minh và lệnh pause/stop.
- Timeout probe 30s và deadline diagnostic job 10 phút trong đặc tả là giới hạn **tính năng nh-router**, không phải timeout session/run Autopilot; cập nhật skill không thay các giá trị đó.

Phiên tạo kế hoạch chỉ kiểm cấu trúc/đường dẫn/parser, không chạy lại test sản phẩm. Kết quả tests ở đặc tả nguồn là lịch sử, không phải nghiệm thu tính năng mới. Đăng ký và chạy là yêu cầu riêng.
