# Kế hoạch: kiểm tra và sửa hiệu năng server nh-router

**Ngày soạn:** 2026-12-16 · **Trạng thái:** READY FOR IMPLEMENTATION — kế hoạch 5 pha tuần tự; chưa đăng ký, khởi chạy hoặc sửa sản phẩm từ kế hoạch này.

## Mục tiêu và điều kiện hoàn tất

Kiểm tra code server, đo các điểm nghẽn và triển khai tối ưu để giảm lag khi nhiều request/stream hoạt động. Giữ `/health`, API Logs/Dashboard và SSE quản trị đáp ứng trong lúc proxy có tải; giảm chi phí polling Tray và làm rõ trạng thái cam kéo dài.

Hoàn tất khi có baseline có thể chạy lại, bản sửa chi phí Tray đã xác nhận, bản sửa điểm nghẽn backend được chứng minh hoặc bằng chứng định lượng loại trừ các ứng viên đã kiểm tra, regression cho concurrency/cancellation và bảng trước/sau cùng workload. Không coi tăng timeout hoặc đổi màu indicator là tối ưu server. Không tuyên bố đã giải quyết mọi đợt cam lịch sử khi chưa bắt được sự kiện tương ứng.

## Bối cảnh đã xác minh

- Workspace: `D:\Code\nh-router`, xác nhận bằng cwd và Git root. Source/backend/Web/native đang đồng bộ `0.8.38` khi soạn; mỗi pha phải kiểm lại version/HEAD/diff thực tế.
- Đã có [kế hoạch bộ đếm session](../PLAN.md) độc lập. Không sửa kế hoạch đó hoặc thay ngữ nghĩa session, gate và routing trong nhiệm vụ hiệu năng này. Repo có nhiều thay đổi của phiên khác; giữ nguyên, phối hợp phạm vi trước khi chạm file đang thay đổi.
- Đọc [AGENTS.md](../AGENTS.md), [app/AGENTS.md](../app/AGENTS.md), [SPEC.md](../SPEC.md), [ATOM-DEV-GUIDE](backend/ATOM-DEV-GUIDE.md), [LOGGING-SPEC](backend/LOGGING-SPEC.md), [SESSION-CONTINUITY](backend/SESSION-CONTINUITY.md) và [STREAM-RECOVERY](backend/STREAM-RECOVERY.md) theo phạm vi sửa.
- [INV-20261216-009](investigations/cases/INV-20261216-009-tray-health-flapping.md) là bằng chứng đúng đối tượng: Tray kiểm health với timeout HTTP0,4s, chờ2,5s giữa các lần poll; child sống nhưng một probe thất bại lập tức thành `starting`/cam. Chưa có capture đủ cho đợt cam kéo dài.
- Đợt đo đã tách pha: tạo client mới702,7–1502,7ms; HTTP3,6–126,9ms. Profile đúng Python Tray xác nhận nạp CA khoảng1,5s dù URL HTTP. Khởi tạo client nằm trước network timeout, không tự chứng minh read timeout400ms.
- [bridge_client_pool](../app/atoms/L3_protocol_bridge/bridge_client_pool/atom.py) đã dùng AsyncClient theo event loop và SSL context chung, warm-up qua thread; không áp dụng máy móc kết luận tạo client của Tray cho pool upstream.
- [sqlite_log_writer](../app/atoms/L1_persistence/sqlite_log_writer/atom.py) đã có queue hữu hạn, batch, executor ghi DB và publisher sau commit; giữ read-your-writes và giới hạn hàng đợi. Không giả định toàn bộ SQLite đang chạy trên event loop.
- Python yêu cầu `>=3.11`; test dùng pytest/pytest-asyncio. Web build có thật là `npm run build` trong `ui/`, gồm TypeScript và Vite. Node hỗ trợ theo [package.json](../ui/package.json). Không cần chạy product test chỉ để đọc kế hoạch.

## Phạm vi và ràng buộc

1. Trong phạm vi: đo/audit và sửa code backend/Tray, test đúng điểm nghẽn, benchmark cô lập, tài liệu/version/build bắt buộc. Mỗi pha hoàn thành hữu hạn; không mở một đợt refactor toàn repo.
2. Bảo toàn Error Script, retry/failover, payload/header, prompt cache, issuer/ciphertext, gate/limit, ngân sách và commit boundary. Không thêm chuyển tuyến ẩn hoặc phạt key để chữa lag. Không đổi ngữ nghĩa scope session đang được kế hoạch khác xử lý.
3. Giữ TLS verification, `trust_env=False` ở các call hiện có, CSRF/loopback, quyền sở hữu server ngoài, backpressure và cancellation. Không dùng `verify=False`, bỏ log, completion giả hoặc cache health vô hạn để làm đẹp số đo.
4. Live chỉ quan sát/probe nhẹ, có timeout và số mẫu hữu hạn. DB live chỉ mở URI `?mode=ro` với `uri=True`; benchmark ghi dùng DB tạm và upstream giả. Không gọi model trả phí, không ghi catalog/DB live, không restart/reload daemon live, không tự commit/push hoặc cài dependency mới.
5. Không tự tăng Uvicorn workers/thread pool/connection limits: trạng thái ticket, tracker, snapshot, semaphore và event hub có thể ở RAM process. Chỉ đổi khi có thiết kế và bằng chứng phù hợp; mặc định giữ số worker/giới hạn.
6. Tuân B1–B10/DAG/Tx và RED/GREEN cho bug hành vi. Atom gần trần dòng phải tách đúng cấu trúc khi cần, không nén code để lách guard. Hoàn thành từng lát cắt trước khi mở rộng.
7. Mỗi pha sửa source bump patch từ version thực lúc thực thi, đồng bộ backend/Web/native/docs và rebuild Web theo repo. Không ấn định trước số version. Metadata/build UI bắt buộc được phép; thay logic giao diện Web không thuộc mục tiêu.
8. File kế hoạch này giữ nguyên khi chạy, nằm ngoài phạm vi ghi của mọi pha. Phạm vi ghi không dùng toàn bộ `docs/` hoặc root. Các file dự kiến mới: `docs/backend/SERVER-PERFORMANCE-HANDOFF.md`, `docs/backend/SERVER-PERFORMANCE-REPORT.md`, `scripts/benchmark_server_performance.py`, `tests/integration/test_server_responsiveness.py`. Handoff liệt kê chính xác atom/test phát sinh trước khi sửa; artifact đo ở thư mục tạm, bản tổng hợp đã khử bí mật trong report.
9. Mọi pha được ghi vào handoff riêng: mã pha, HEAD/version, file thay đổi, workload/lệnh/kết quả, phát hiện, giới hạn và đầu vào pha sau. Các đề xuất read/write/check ở đây không tự cấp quyền Host. Mặc định chuẩn bị đăng ký `handoff`; agent từng pha vẫn tự kiểm chứng theo repo.

## Giả định và điều kiện cần xác minh

- Chưa xác nhận nguyên nhân backend của đợt Tray cam lâu. Cần phân biệt health HTTP chậm liên tiếp, lỗi transport, vòng poll chết vì exception và process restart; không lấy màu làm bằng chứng duy nhất.
- Có thể tái hiện bằng ứng dụng/DB cô lập, `httpx.MockTransport`/ASGI và endpoint loopback tạm có cleanup. Không thay server đang phục vụ người dùng. In-process ASGI không đủ đo chi phí socket/thread scheduling; dùng socket thật ở benchmark khi cần.
- P01 chọn tối đa hai điểm nghẽn backend có độ ưu tiên cao cho P03/P04 và chốt workload/tiêu chí trước khi sửa. Nếu không chứng minh được ứng viên, ghi phép đo loại trừ và dùng pha tiếp theo để kiểm ứng viên tiếp theo; không bịa bug hoặc sửa tùy tiện để hoàn thành bảng.
- Thiếu profiler/GUI/toolchain thì dùng công cụ có sẵn trong phạm vi phù hợp, ghi phần không đo được; không tự cài. Cấu trúc sẵn sàng để thực thi nhưng quyền/checks và chế độ do bước đăng ký Host quyết định.

## Lộ trình thực hiện

Pha sau phụ thuộc pha ngay trước. Phiên mới đọc toàn bộ ràng buộc, mục chi tiết theo mã và handoff trước đó. Tất cả hàng bắt đầu chưa làm; tiến độ chạy thuộc Host/handoff, không sửa nguồn plan.

| Xong | Mã | Phạm vi phiên | Điều kiện hoàn thành |
|---|---|---|---|
| [ ] | P01 | Audit luồng server và tạo benchmark baseline cô lập cùng danh sách tối đa hai điểm nghẽn ưu tiên trong SERVER-PERFORMANCE-REPORT/HANDOFF | Có lệnh chạy lại, dữ liệu nhàn rỗi và concurrency1/5/10/20 phù hợp tài nguyên, tách client setup khỏi HTTP, ghi CPU/RAM/event-loop/queue khi đo được; mỗi ứng viên có file:dòng, trigger, bằng chứng và tiêu chí trước/sau. Chưa sửa production code. |
| [ ] | P02 | Sửa chi phí client polling và khả năng quan sát trạng thái Tray; thêm regression vòng đời và lỗi kéo dài | Poll lặp không nạp CA mỗi lần; startup, một miss, lỗi kéo dài, child exit, đổi endpoint, stop/restart/quit đều được test; vẫn cảnh báo sự cố thật trong thời hạn hữu hạn, log metadata đủ phân biệt nguyên nhân và benchmark setup trước/sau được lưu. |
| [ ] | P03 | Sửa điểm nghẽn backend ưu tiên cao nhất từ P01 để giữ health/API đáp ứng khi proxy đang tải | Có tái hiện đồng thời trước sửa và regression sau sửa, cùng benchmark cho thấy cải thiện vượt nhiễu theo tiêu chí P01, không đổi response/routing/cancel. Nếu ứng viên bị loại trừ, có số đo và kiểm ứng viên kế tiếp; không tính sửa Tray là cải thiện backend. |
| [ ] | P04 | Xử lý điểm nghẽn stream/SQLite/log hoặc tài nguyên đứng thứ hai từ baseline, kiểm tail latency và cleanup | Bản sửa có bằng chứng trước/sau, không mất log/read-your-writes/SSE sau commit hoặc tăng RAM vô hạn; disconnect/cancel trả task/slot/connection. Nếu không có điểm nghẽn thứ hai đã chứng minh, hoàn thành kiểm chứng giới hạn tài nguyên và ghi kết quả loại trừ thay cho sửa suy đoán. |
| [ ] | P05 | Nghiệm thu benchmark tích hợp, hồi quy phù hợp, đồng bộ tài liệu/version/artifact và bàn giao rollout | Bảng trước/sau cùng môi trường/workload/số mẫu cho Tray và backend; tests/guard/build bắt buộc đạt hoặc có blocker cụ thể; phân biệt nguồn đã sửa với live chưa rollout, ghi giới hạn cam kéo dài và hướng dẫn triển khai/hoàn tác; không tự restart live. |

## Chi tiết từng pha

### P01 — Baseline và lựa chọn điểm nghẽn

- **Đầu vào:** nguồn/tài liệu đã liên kết; [main.py](../app/main.py), [health](../app/atoms/L4b_http/http_health_sse/atom.py), [Tray daemon](../app/atoms/L4a_cli/cli_tray_daemon/atom.py), [Tray app](../app/atoms/L4a_cli/cli_tray_app/atom.py), bridge pool, log writer. Dùng [fixture HTTP proxy](../tests/integration/test_continuity_http.py) và tests liên quan làm điểm xuất phát; xác nhận API fixture ở HEAD hiện hành.
- **Phạm vi ghi:** bốn artifact mới đã nêu khi cần, metadata tool/test cache tạm và báo cáo. Không sửa production; đọc có chọn lọc atom từ call graph. Không tạo schema/config dự đoán.
- **Công việc:** ghi Python thực của Tray/server, dependency, CPU/OS, HEAD/version và dirty scopes. Truy luồng ingress→gate/translation→send→stream→log/commit/SSE. Tìm blocking I/O/CPU trên event loop, thread-pool starvation, lock/transaction dài, scan/JSON/deepcopy lặp, client mới và task rò rỉ. Chỉ đánh dấu nguyên nhân sau profile/tái hiện.
- **Workload:** warm-up riêng; trước hết idle và concurrency1/5/10/20, giảm mức khi máy không đủ và ghi lý do. Tối thiểu gồm stream dài có nhiều delta/tool args, đọc health/Logs đồng thời, client cancel. Mỗi cấu hình có giới hạn request/thời gian/RAM và cleanup trong finally; không gửi upstream thật. Ghi ít nhất100mẫu health ở cấu hình dùng đánh giá tail; với mẫu nhỏ chỉ báo median/range và cảnh báo thiếu độ tin cậy của percentile. Lưu raw sample zero-content tạm và cách tái tạo, không chỉ ảnh chụp bảng.
- **Đo:** client init riêng; HTTP connect/TTFB/tổng; event-loop lag; thời gian chờ thread/lock/DB/queue theo khả năng công cụ; CPU theo khoảng, RSS, task/thread/connection, errors/timeouts và log drops. Bắt exception class/giai đoạn thay vì nuốt thành None. Không suy `active_streams` là số subscriber FE hoặc tải CPU.
- **Nghiệm thu:** chạy lại benchmark hữu hạn ít nhất hai lượt để ước lượng nhiễu; chọn tối đa hai bottleneck có tác động đo được, ghi criterion trước/sau cụ thể trước implementation. Benchmark này được tạo và thực thi ở P01, chưa tồn tại khi soạn plan. Handoff chỉ rõ file/atom/test cần sửa P03/P04; nếu thiếu bằng chứng, chỉ rõ phép thử tiếp theo thay vì chốt giả thuyết thành sự thật.

### P02 — Tối ưu Tray và chẩn đoán cam lâu

- **Đầu vào:** P01/handoff và INV009; ATOM.md của cli_tray_daemon, cli_tray_app, cli_tray_icon, cli_tray_platform khi thực sự chạm. Tập trung control plane, không sửa UI SSE.
- **Phạm vi sửa:** các atom Tray thực sự cần, `tests/atoms/test_L4a_cli_tray_*.py`, benchmark/handoff/report và tập metadata/version/build ở phần cuối. Atom mới chỉ khi cần giữ B1, ghi chính xác vào handoff.
- **Công việc:** tái sử dụng client hoặc SSL context với lifecycle rõ; giữ timeout từng operation và trust_env=False, không đóng client khi còn request sử dụng. Xử lý thay endpoint/stop/restart/quit, tránh race giữa menu và poll thread. Phân biệt startup với health tạm lỗi sau running; dùng monotonic clock, ngưỡng hữu hạn được nêu trong ATOM và test. Ghi chuyển trạng thái/loại lỗi/elapsed đã redaction, giới hạn log; xử lý exception để vòng poll không chết im lặng. Chỉ đổi phần cần thiết, không thêm framework hoặc dependency.
- **Kiểm chứng từ root:** `python -m pytest -q tests/atoms/test_L4a_cli_tray_daemon.py tests/atoms/test_L4a_cli_tray_app.py tests/atoms/test_L4a_cli_tray_icon.py tests/atoms/test_L4a_cli_tray_platform.py tests/atoms/test_L4b_http_health_sse.py`; thêm ca behavior dùng fake clock, mock transport và fake child, không sleep dài. Chạy benchmark P01 bằng đúng Python Tray; chứng minh không còn CA init lặp mỗi poll. Test bắt buộc lỗi kéo dài vẫn thành cảnh báo, child chết báo ngay, health tốt phục hồi; không giả định giữ xanh là thành công.
- **Bàn giao:** policy trạng thái/timeout cụ thể, lifecycle client, RED/GREEN, số đo và giới hạn GUI/live cho P03. Hoàn tất guard/version/build của phần sửa trong pha này.

### P03 — Điểm nghẽn server làm tăng thời gian đáp ứng

- **Đầu vào:** top bottleneck backend và baseline P01, handoff P02; đọc ATOM/caller/test tương ứng trước sửa. Ưu tiên /health/API bị xếp hàng do proxy, không chỉ làm endpoint trả200 giả.
- **Phạm vi sửa:** đúng atom được P01 chỉ ra trong `app/atoms/`, `app/main.py` nếu lifecycle yêu cầu, test regression mới đã dự kiến và caller liên quan; report/handoff/version. Không đụng classifier hoặc bộ đếm session trừ khi tối ưu thuần bảo toàn kết quả và đã phối hợp phiên sở hữu.
- **Công việc:** tạo regression thể hiện requestA đang bận làm health/requestB chậm hoặc bị kẹt. Sửa blocking I/O, chia công việc CPU/serialization, phạm vi lock hoặc scheduling theo chứng cứ. Không chuyển sync→async nếu giữ blocking trên event loop, không offload CPU/GIL máy móc, không tăng worker/queue vô hạn. Bảo toàn ownership Tx, contextvars và cancellation khi chuyển qua thread.
- **Kiểm chứng:** từ root chạy `python -m pytest -q tests/integration/test_server_responsiveness.py tests/atoms/test_L4b_http_health_sse.py tests/integration/test_continuity_http.py`; thêm test atom và caller thật được P01 xác định. Dùng event/barrier xác định thay cho wall-clock assertion dễ flake trong unit test; benchmark socket/latency riêng đo cải thiện trên cùng workload. Tối thiểu lỗi/response/log semantics không xấu đi, đạt tiêu chí P01 qua các lượt lặp; nếu đổi không có lợi hoặc sai semantics thì bỏ phần sửa đó và ghi kết quả.
- **Bàn giao:** vị trí/cơ chế đã sửa, kích thước cải thiện và nhiễu, nguồn latency còn lại, test và input cho P04. Nếu chưa chứng minh bottleneck, hoàn tất phép đo đã chỉ định và báo giới hạn; không tuyên bố giảm lag backend từ tối ưu Tray.

### P04 — Stream/log và giới hạn tài nguyên

- **Đầu vào:** bottleneck thứ hai hoặc nghi vấn tài nguyên còn lại P01/P03; ưu tiên theo bằng chứng, không audit lặp toàn repo. Đọc hợp đồng streaming/log và atom đúng phạm vi.
- **Phạm vi sửa:** atom đo được như stream_progress/live/buffered, log pipeline/writer/read model, SQLite hoặc bridge pool; tests liên quan và artifact chung/version. Danh sách này là ứng viên, không yêu cầu sửa tất cả. Bảo toàn công việc đang chạy ở các scope trùng.
- **Công việc:** kiểm chi phí tăng theo số delta/kích thước payload, O(n²) nối/sao chép/parse, query N+1/full scan, thời gian giữ DB/lock, queue publication và task/connection cleanup. Chọn một lát cắt đã chứng minh để sửa; phân biệt byte budget256MiB với RSS, không tự hạ cap. Khi chưa có bottleneck thứ hai, dùng pha này chứng minh bounded memory/queue và cleanup qua workload, không tạo refactor suy đoán.
- **Kiểm chứng:** chạy tests của atom sửa; bộ sẵn có gồm `tests/atoms/test_L1_sqlite_log_writer.py`, `tests/atoms/test_L1_repo_logs_query.py`, `tests/atoms/test_L3_bridge_client_pool.py`, `tests/atoms/test_L3_log_event_pipeline.py`, `tests/integration/test_unified_recovery_telemetry.py`. Chỉ chọn phần liên quan. Nếu chạm stream: thêm JSON/live/buffered và tap/replay theo phạm vi, terminal/commit/cancel/error; kiểm log đúng một lần, read-your-writes, SSE sau commit, slot/task/response đã đóng. Benchmark lặp workload tăng dần và ghi peak RSS/tail latency; giữ caps và drop policy hiện hữu, không bỏ log để tăng tốc.
- **Bàn giao:** code/test/số đo trước-sau hoặc kết quả loại trừ có chứng cứ, phạm vi regression cho P05. Không kéo dài sang nhóm tối ưu không nằm trong top phát hiện.

### P05 — Nghiệm thu và bàn giao

- **Đầu vào:** mọi handoff và artifact từ P01–P04, diff cuối và chỉ dẫn/version mới nhất. Chỉ sửa lỗi tích hợp phát hiện thuộc phạm vi đã chọn; nếu lớn thì ghi blocker và không đánh hoàn tất giả.
- **Phạm vi ghi:** benchmark/test đã tạo/sửa, report/handoff, [INDEX](investigations/INDEX.md), hồ sơ INV mới có số chưa dùng, SPEC/CHANGELOG/README/AGENTS tương ứng, metadata/version/build bắt buộc. Không sửa file plan nguồn hoặc kế hoạch session khác.
- **Công việc:** cùng máy/Python/workload/concurrency/số mẫu, warm-up và timeout, so baseline với bản cuối ít nhất ba lượt ở cấu hình quan trọng; công bố p50/p95/p99 khi đủ mẫu, errors/timeouts, throughput, CPU/RSS và log drops. Ghi riêng cải thiện Tray, backend và phần chưa đo; không so hai workload khác nhau để tuyên bố tăng tốc. Kiểm PID/startup khi live probe nhẹ, không restart. Kiểm diff, tài liệu/links và cleanup artifact/process test.
- **Nghiệm thu:** code đã chọn có bằng chứng cải thiện vượt nhiễu hoặc phép loại trừ rõ; không regression chức năng, không queue/RAM vô hạn, không tăng timeout che lỗi. Nêu cam lâu đã bắt được hay chưa; GUI/live chưa kiểm phải ghi đúng. Hướng dẫn rollout/rollback ghi trong report, không tự chạy.

## Kiểm chứng, phiên bản và bàn giao dùng chung

Tất cả lệnh dưới chạy từ root, trừ khi ghi cwd khác. Mỗi pha implementation chạy đúng test/guard của phần mình rồi bàn giao; không để mọi verify đến P05.

- Tests atom/caller theo thay đổi và `python -m pytest -q tests/test_design_spec.py tests/atoms/test_arch_guard.py`. B10 có thể vướng metadata/UI bắt buộc hoặc thay đổi có sẵn: ghi kết quả và nguyên nhân thật, không sửa guard hoặc gọi APPROVED khi còn thiếu. Nếu tách lần chạy B1–B9 thì ghi B10 riêng.
- Khi phạm vi proxy/stream rộng, P05 chạy cụm hồi quy thích hợp; nếu cần full backend/integration/E2E: `python -m pytest -q tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/ -k "not test_b10_ui_untouched"`, ghi B10 riêng và không dùng kết quả full suite của version cũ thay cho lần chạy này. Không có file benchmark300k trong cây đã khảo sát; không đoán lệnh đó.
- Tập metadata/version đồng bộ mỗi pha sửa code: `app/__init__.py`, `pyproject.toml`, `ui/package.json`, lockfile liên quan, `desktop/flying-logs/Cargo.toml`/Cargo.lock theo repo, SPEC/CHANGELOG/README/AGENTS ở root/app/ui. Lấy version hiện tại rồi bump, không ghi đè thay đổi đồng thời. Cwd `ui/`: `npm run build` xuất `ui/dist/`; `npx vitest run` nếu logic UI bị tác động theo chỉ dẫn repo. Không thay code Web để tối ưu server.
- Scope build/cache: `ui/dist/`, test `__pycache__/`/`.pytest_cache/`, benchmark trong thư mục tạm. Giữ output trước/sau có thể đối chiếu; chỉ đưa metadata đã redaction vào report, không secret/payload.
- Nếu chưa thể kiểm một mục: ghi thao tác tái hiện, điều kiện thiếu và ảnh hưởng đến kết luận. Product tests và benchmark là công việc của pha thực thi, không phải bằng chứng đã chạy trong lúc lập kế hoạch.
- Mặc định dự kiến đăng ký chế độ handoff. Parser đạt chỉ chứng minh định dạng; không đồng nghĩa đã có registration, quyền Host, verifier độc lập hoặc bắt đầu chạy.
