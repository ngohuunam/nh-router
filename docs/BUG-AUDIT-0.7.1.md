# BUG-AUDIT-0.7.1 — Bàn giao sửa lỗi Flying Logs live Rust/Slint

**Ngày audit/lập báo cáo:** 2026-12-03 (Asia/Saigon).  
**Repository:** `D:\Code\nh-router` — branch `main`.  
**HEAD tại thời điểm audit:** `1b49259748469908b7c2dd6ea6907681bbd3a299`.  
**Đối tượng review:** toàn bộ thay đổi chưa commit so với HEAD trên, gồm file mới/untracked; không phải chỉ diff của commit HEAD. Worktree chứa thay đổi `0.7.0` và `0.7.1` trên baseline `0.6.2`.  
**Trạng thái:** FIXED_VERIFIED — **FL-AUD-01..05** đã sửa trong working tree `0.7.2`, có regression RED/GREEN; chưa commit. Giới hạn GUI và artifact đang chạy được ghi riêng ở §8–§9.  
**Mục đích:** phiên mới có thể xác nhận lại lỗi, thêm regression, sửa và cập nhật bằng chứng theo từng ID.

> PASS của test hiện hữu không chứng minh 5 lỗi này đã được sửa. Các probe bổ sung trong audit đã tái hiện lỗi nhưng chưa được lưu thành regression tests trong repo. Vị trí dòng là vị trí tại thời điểm audit, có thể dịch sau các chỉnh sửa; tìm theo cả tên hàm và logic được mô tả.

## 1. Điểm bắt đầu cho phiên sửa

1. Đọc [quy tắc repo](../AGENTS.md), [quy tắc backend](../app/AGENTS.md), [đặc tả live Rust](design/FLYING-LOGS-LIVE-RUST-SPEC.md), [schema v1](design/flying-logs-schema-v1.json) và báo cáo này.
2. Kiểm tra HEAD, `git status --short` và diff hiện tại. Giữ nguyên thay đổi của người dùng; không reset/checkout hoặc ghi đè worktree dirty. Nếu HEAD/code đã thay đổi, xác nhận lại từng lỗi trên code hiện tại trước khi sửa.
3. Ưu tiên FL-AUD-01 (identity/limit) và FL-AUD-02 (đường hoàn tất request), sau đó FL-AUD-03, FL-AUD-04, FL-AUD-05. Tất cả đang được phân loại P2; thứ tự này thể hiện tác động và quan hệ kiểm thử, không nâng mức ưu tiên đã kết luận.
4. Viết regression cho từng ID và xác nhận RED trước khi sửa. Đánh dấu FIXED_VERIFIED chỉ khi có GREEN và bằng chứng cụ thể; lưu lệnh, kết quả, ngày xác nhận và phần chưa verify tại §8.
5. Phiên sửa source phải bump version theo quy tắc repo. Nếu version vẫn là `0.7.1`, patch tiếp theo mặc định là `0.7.2`; xác nhận lại version trước khi chọn. Đồng bộ các nguồn version/docs và rebuild UI artifact theo quy tắc repo; không tự ý đổi logic UI ngoài phạm vi sửa.

Lệnh nhận diện baseline:

```powershell
Set-Location D:\Code\nh-router
git rev-parse HEAD
git status --short
git diff --stat
git diff --cached --stat
```

## 2. Bảng theo dõi

| ID | Mức | Hạng mục | Bằng chứng audit | Trạng thái |
|---|---|---|---|---|
| FL-AUD-01 | P2 | Redaction làm hỏng identity và hydration bộ đếm limit | Resolver inbound + SQLite tạm + fresh usage store; root tái hiện độc lập | FIXED_VERIFIED (§8.2) |
| FL-AUD-02 | P2 | Snapshot tuần tự giữ chậm batch sau SQL commit | Benchmark SQLite tạm + đối chiếu caller/waiter production | FIXED_VERIFIED (§8.2) |
| FL-AUD-03 | P2 | ID chứa dấu phẩy trả snapshot group sai/null | Resolver inbound + SQLite tạm; root xác nhận trường hợp null độc lập | FIXED_VERIFIED (§8.2) |
| FL-AUD-04 | P2 | Tray giữ subscriber ở endpoint cũ sau đổi Host/Port | Controller và process wrapper thật, fake child/router, mock persistence/spawn | FIXED_VERIFIED (§8.2) |
| FL-AUD-05 | P2 | Width dùng physical thay vì logical pixels ở DPI cao | Harness Rust thuần chạy cùng thân hàm geometry/constants | FIXED_VERIFIED (§8.2) |

**Ranh giới bằng chứng:** không sửa source, không commit, không đọc/ghi DB live, không giải mã secret, không gọi provider thật, không mở GUI thật trong audit. Probe dùng ID giả, DB/thư mục tạm, fake process hoặc hàm thuần. Build/test artifacts có thể được tạo bởi pytest/cargo; không coi đó là bản vá.

## 3. FL-AUD-01 — Redaction làm hỏng khóa session/turn và hydration limit

**Vị trí chính:** [repo_logs_write/atom.py:206–207](../app/atoms/L1_persistence/repo_logs_write/atom.py#L206), hàm `record_request_log()`.  
**Liên quan:** [upsert session với ID gốc:238–248](../app/atoms/L1_persistence/repo_logs_write/atom.py#L238); [inbound session header:133–134](../app/atoms/L3_protocol_bridge/inbound_session_freeze/atom.py#L133); [inbound turn header:233–234](../app/atoms/L3_protocol_bridge/inbound_session_freeze/atom.py#L233); [turn hydration:172–176](../app/atoms/L1_persistence/turn_usage_tracker/atom.py#L172); [session hydration:180–184](../app/atoms/L1_persistence/turn_session_tracker/atom.py#L180).

- **Trigger:** client gửi ID hợp lệ nhưng khớp regex secret tổng quát, ví dụ `x-session-id: sk-session-11111111`. Resolver thực tế chấp nhận ID sau `.strip()`.
- **Nguyên nhân:** vòng lặp mới áp dụng `redact_secrets()` lên mọi giá trị chuỗi trong request row, bao gồm khóa định danh. `request_logs.session_id` bị đổi, nhưng `upsert_session()` vẫn dùng `sid` gốc và usage store vẫn truy vấn bằng ID gốc.
- **Tác động:** hai session khác nhau có thể bị gộp log vào `[REDACTED]`; fresh store sau restart/eviction không hydrate được lượt đã dùng, làm sai giới hạn turn/session. Không chỉ là lỗi hiển thị.
- **Repro đã chạy:** gọi resolver inbound thật, ghi request `200` có provider/leg và nguồn session/turn tường minh vào SQLite tạm; tạo `TurnUsageStore()` mới. Không dùng DB live.

```text
input_sid=sk-session-11111111
accepted_sid=sk-session-11111111 source=header:x-session-id
stored session_id=[REDACTED], turn_id=normal-turn
hydrated_turn_L=0 hydrated_session_L=0

input_sid=sk-session-22222222
accepted_sid=sk-session-22222222 source=header:x-session-id
stored session_id=[REDACTED], turn_id=normal-turn
hydrated_turn_L=0 hydrated_session_L=0

control normal-session:
stored session_id=normal-session, turn_id=normal-turn
hydrated_turn_L=1 hydrated_session_L=1
```

Root xác nhận độc lập: hai session trên cùng bị ghi thành `[REDACTED]` trong `request_logs`; bảng `sessions` vẫn có hai ID gốc; `leg_used("LEG-1")` của fresh store là `0`.

**Hướng sửa:** tách xử lý metadata hiển thị khỏi identity/correlation. Giữ nhất quán khóa giữa mọi bảng, API, SSE và usage store. Nếu cần chuẩn hóa/bảo vệ identity nhạy cảm thì phải có ánh xạ ổn định, không collision và áp dụng xuyên suốt; không chỉ bỏ redaction bừa bãi rồi làm rò secret ở aggregate. Không thay đổi `(leg_id, cred_id)` hay cache identity.

**Regression cần bổ sung:** hai session/turn có ID khớp regex nhưng khác nhau vẫn phân biệt được; request/session linkage đúng; fresh turn/session usage stores hydrate đúng số lượt; metadata thực sự chứa secret vẫn được redact; ID bình thường không đổi. Test cả session ID và turn ID.

## 4. FL-AUD-02 — Snapshot tuần tự chặn hoàn tất batch đã commit

**Vị trí chính:** [sqlite_log_writer/atom.py:158–170](../app/atoms/L1_persistence/sqlite_log_writer/atom.py#L158), `AsyncSqliteLogWriter._flush_batch()`.  
**Liên quan:** [flusher đợi done_fut:137–147](../app/atoms/L3_protocol_bridge/stream_log_flusher/atom.py#L137); [production luôn truyền callback:96–100](../app/atoms/L4b_http/http_proxy/atom.py#L96); [builder aggregate](../app/atoms/L1_persistence/repo_logs_live/atom.py#L44).

- **Trigger:** batch có nhiều request/callback và session có lịch sử lớn. Không cần SSE subscriber hoặc limit rules để xảy ra.
- **Nguyên nhân:** SQL batch đã commit, nhưng writer `await asyncio.to_thread(build_live_logged_event, ...)` tuần tự cho từng callback. Sau cả vòng callback mới resolve toàn bộ `done_fut`; worker cũng chưa nhận batch kế tiếp. Các read model/limit enrichment và `_group_meta().fetchall()` bị tính lại cho từng request.
- **Tác động:** đường hoàn tất request và hàng đợi logging bị giữ bởi chi phí snapshot, dù persistence đã thành công. Có thể tăng backlog và thời gian drain/shutdown.
- **Đo trong audit:** SQLite tạm, không limit rules, callback no-op; đây là số đo máy audit, không phải SLA hoặc benchmark production.

| Trường hợp | Thời gian đo |
|---|---:|
| Một bundle, session 100 request | 0.0160 s |
| Một bundle, session 5.000 request | 0.2019 s |
| Một bundle, session 20.000 request | 0.4698 s |
| Batch 64 callback + done_fut trong probe lịch sử lớn | 44.9119 s |

**Hướng sửa:** tách xác nhận persistence khỏi đường publication snapshot, đồng thời bảo toàn thứ tự và hợp đồng sau commit. Tránh tính lại cùng snapshot/group cho từng phần tử batch; thiết kế xử lý có giới hạn bộ nhớ và hành vi shutdown/error rõ ràng. Chỉ tăng số thread không giải quyết việc scan/tính lại cùng aggregate. Không chuyển SQL commit thành background không được xác nhận.

**Regression cần bổ sung:** dùng barrier/fake builder chậm để assert persistence acknowledgment không bị cả chuỗi snapshot giữ lại theo thiết kế sửa; event chỉ phát sau commit, mỗi request đúng một event, revision/aggregate nhất quán, failure không phát event và không treo future. Bổ sung benchmark session lớn/batch 64 so sánh trước–sau; tránh assertion thời gian cứng dễ flaky trong unit test. Kiểm cả batch tiếp theo và close/drain.

## 5. FL-AUD-03 — ID chứa dấu phẩy trả snapshot của group khác

**Vị trí chính:** [repo_logs_live/atom.py:83–88](../app/atoms/L1_persistence/repo_logs_live/atom.py#L83), `build_live_logged_event()`.  
**Liên quan:** [CSV filter session/turn:193–203](../app/atoms/L1_persistence/logs_filter_spec/atom.py#L193); [inbound session resolver](../app/atoms/L3_protocol_bridge/inbound_session_freeze/atom.py#L133); [inbound turn resolver](../app/atoms/L3_protocol_bridge/inbound_session_freeze/atom.py#L233).

- **Trigger:** `x-session-id: sess,a` và/hoặc `x-turn-id: turn,a`; resolver thực tế chấp nhận nguyên ID.
- **Nguyên nhân:** builder truyền identity đơn vào `query_session_logs()`/`query_turn_logs()` qua tham số bộ lọc API có semantics CSV, rồi lấy `items[0]`. `split_csv()` coi dấu phẩy là ranh giới nhiều ID.
- **Tác động:** request snapshot vẫn đúng nhưng prompt/session snapshot thuộc group khác; nếu không có group khớp các token đã split thì hai snapshot thành `null` dù group chính xác có tồn tại.
- **Repro:** tạo group `(sess, turn)` có 777 input tokens và request mới `(sess,a, turn,a)` có 1 token trong SQLite tạm. Qua resolver inbound thật, output là:

```json
{
  "accepted_sid": "sess,a",
  "accepted_tid": "turn,a",
  "request_sid": "sess,a",
  "session_sid": "sess",
  "prompt_sid": "sess",
  "prompt_tid": "turn",
  "session_input": 777,
  "prompt_input": 777,
  "request_input": 1
}
```

Root cũng tái hiện trường hợp không có group token: `request.session_id == "sess,a"`, `prompt == null`, `session == null`.

**Hướng sửa:** bổ sung đường exact identity/equality cho lookup nội bộ hoặc API read model phù hợp; không đổi semantics CSV của public API và không chỉ lọc lại `items[0]` sau query đã loại bỏ group cần lấy. Dùng lại công thức aggregate chung để giữ parity API/SSE.

**Regression cần bổ sung:** ID chứa dấu phẩy khi có/không có group mang tên token thành phần; session thường + turn có dấu phẩy; session có dấu phẩy + turn thường. Assert identity, token/cost/limit aggregate đúng chính group, không phát nhầm group khác.

## 6. FL-AUD-04 — Tray giữ cửa sổ log của endpoint cũ

**Vị trí chính:** [cli_flying_app/atom.py:41–45](../app/atoms/L4a_cli/cli_flying_app/atom.py#L41), `FlyingLogProcess.show()`.  
**Liên quan:** [tray áp dụng endpoint/restart:137–143](../app/atoms/L4a_cli/cli_tray_app/atom.py#L137).

- **Trigger:** mở Log nổi, đổi Host/Port trong tray settings, rồi mở Log nổi lần nữa khi child cũ còn sống. Stream EOF không tự đóng native window theo thiết kế hiện tại.
- **Nguyên nhân:** `show()` trả về khi `_proc.poll() is None` trước khi resolve URL hiện hành; singleton phía wrapper chỉ xét child sống, không xét endpoint.
- **Tác động:** router chuyển endpoint nhưng tray không tạo subscriber mới, cửa sổ cũ vẫn bám endpoint đã ngừng.
- **Repro đã chạy:** `TrayAppController` và `FlyingLogProcess` thật với fake router/child, mock save/spawn; không ghi settings hoặc khởi chạy GUI.

```text
router_endpoint_after_settings: http://127.0.0.1:9124
router_restart_calls: 1
save_calls_mocked: 1
native_launch_endpoints: ['http://127.0.0.1:9123']
same_old_child_retained: True
```

**Hướng sửa:** ghi nhớ endpoint của owned child; chỉ deduplicate khi endpoint trùng. Khi endpoint đổi, đóng/reset child cũ theo ownership hiện có rồi mở theo endpoint mới. Giữ cấu hình kín qua stdin và cleanup child khi tray thoát.

**Regression cần bổ sung:** đổi endpoint khi child còn sống qua controller thật + process wrapper; assert launch mới dùng URL mới và child cũ được dọn. Endpoint không đổi vẫn deduplicate; child đã chết được mở lại; failure không để wrapper giữ trạng thái giả. Test hiện hữu bỏ sót vì app test cho child chết trước khi đổi URL, còn tray test fake toàn bộ `FlyingLogProcess`.

## 7. FL-AUD-05 — Width sai đơn vị ở DPI cao

**Vị trí chính:** [platform.rs:195–200](../desktop/flying-logs/src/platform.rs#L195), hàm `geometry()`.  
**Liên quan:** [apply dùng PhysicalSize:95](../desktop/flying-logs/src/platform.rs#L95); [Slint min-width:16](../desktop/flying-logs/ui/main.slint#L16); [đặc tả geometry logical](design/FLYING-LOGS-LIVE-RUST-SPEC.md).

- **Trigger:** workarea 3840 physical px, scale factor 2.0 (200%).
- **Nguyên nhân:** width ban đầu dùng `(work_width / 3).clamp(460, 720)` trên physical coordinates; height/inset có scale nhưng width clamp không chuyển từ logical sang physical. Nhánh width khi resize cũng cần rà lại cùng quy ước đơn vị.
- **Bằng chứng:** harness Rust độc lập sao chép đúng thân hàm/constants từ source, compile bằng `rustc --edition 2024`, executable đặt trong `%TEMP%`:

```text
geometry((0,0,3840,2080),(0,0,1,1),2.0,false,true)
    == (3096,1700,720,356)
actual width:   720 physical / 2 = 360 logical
expected width: clamp((3840/2)/3,460,720) = 640 logical = 1280 physical
Slint minimum: 380 logical = 760 physical
```

- **Tác động:** requested geometry quá hẹp và thấp hơn minimum Slint; OS/Slint có thể clamp lại khiến vị trí/inset không còn khớp. Lỗi đơn vị đã xác nhận thuần; hành vi clamp thực tế trên màn hình DPI cao chưa quan sát.

**Hướng sửa:** thống nhất tính kích thước theo logical pixels, clamp theo spec rồi đổi sang physical để áp geometry. Giữ đúng workarea, inset, anchor và kích thước khi expand/collapse/move giữa monitor.

**Regression cần bổ sung:** scale 1.0/1.5/2.0 với workarea vật lý tương ứng; assert logical width đúng công thức, physical width/height/inset đúng scale, anchor nằm trong workarea. Kiểm geometry khi mở và resize; smoke thực tế DPI cao/multimonitor nếu có thiết bị. Giữ riêng giới hạn nào chưa kiểm được.

## 8. Bằng chứng kiểm thử và mẫu cập nhật sau sửa

### 8.1. Đã chạy trong phiên audit

Lệnh root tại repo:

```powershell
C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_repo_logs_live.py tests/atoms/test_L1_repo_logs_write.py tests/atoms/test_L1_sqlite_log_writer.py tests/atoms/test_L3_stream_log_flusher.py tests/atoms/test_L3_stream_live_sse.py tests/atoms/test_L3_stream_and_response_bridge.py tests/integration/test_flying_live_contract.py tests/atoms/test_arch_guard.py tests/test_design_spec.py -k 'not test_b10_ui_untouched'
```

Kết quả: **87 passed, 1 deselected in 60.12s**, exit `0`. B10 bị deselect vì `ui/` đã dirty từ trước, không phải vì audit sửa UI.

Lệnh backend leaf (có phần chồng với root; không cộng dồn thành tổng test duy nhất):

```powershell
C:\Python314\python.exe -m pytest -q -p no:cacheprovider tests/atoms/test_L1_repo_logs_live.py tests/atoms/test_L1_repo_logs_write.py tests/atoms/test_L1_sqlite_log_writer.py tests/atoms/test_L3_stream_log_flusher.py tests/integration/test_flying_live_contract.py
```

Kết quả: **29 passed in 17.11s**, exit `0`.

Các kiểm chứng khác:

| Kiểm chứng | Kết quả |
|---|---|
| Launcher/app/tray/runtime targeted pytest do leaf chạy | 44 passed in 13.64s, exit 0 |
| `cargo test --locked --offline --all-targets` tại `desktop/flying-logs` | 17 passed, 0 failed, exit 0: 4 geometry + 9 contract + 4 transport |
| `git diff --check` | PASS, exit 0 |
| Probe identity/hydration, CSV group, performance, endpoint switch, DPI geometry | Tái hiện lỗi mô tả ở §3–§7; exit 0 nghĩa là probe chạy thành công, không có nghĩa product hết lỗi |
| Kiểm version hiện có | Backend 0.7.1; UI bundle hiện có chứa 0.7.1; audit không rebuild |

Không dùng số full-suite `1135 passed` từ [báo cáo triển khai trước audit](design/FLYING-LOGS-LIVE-RUST-VERIFICATION.md) như kết quả chạy của phiên audit này.

### 8.2. Phiên vá `0.7.2` — 2026-12-03

**Baseline xác nhận lại:** HEAD vẫn là `1b49259748469908b7c2dd6ea6907681bbd3a299`, branch `main`, source dirty `0.7.1` trước khi vá. Đã xem status/diff và giữ các thay đổi dirty có sẵn; không reset, checkout hoặc commit. Regression được thêm rồi chạy RED trên implementation hiện hành trước mỗi bản sửa. Các kết quả §8.1 là lịch sử audit, không phải bằng chứng GREEN của phiên này.

#### FL-AUD-01 — identity, linkage và hydration

- RED: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_repo_logs_write.py tests/atoms/test_L1_repo_logs_live.py -k 'identity or comma or batch_builder'` → **9 failed, 22 deselected**, exit `1`, `7.24s` (gồm FL-AUD-03 và batch API). Hai case `test_identity_redaction_preserves_distinct_linkage_and_fresh_hydration` thấy session/turn hợp lệ bị lưu thành `[REDACTED]`.
- RED bổ sung: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_repo_logs_live.py -k regex_like` → **1 failed, 23 deselected**, exit `1`, `11.74s`; request ID khác nhau bị redact về cùng khóa, gây `sqlite3.IntegrityError: UNIQUE constraint failed: request_logs.request_id`.
- Review độc lập tìm thêm catalog ID hợp lệ `sk-leg-11111111` bị đổi thành `[REDACTED]`. Regression `-k valid_catalog_identity` trước bản sửa bổ sung → **1 failed, 24 deselected**, exit `1`, `12.16s`; fresh `usage.leg_used(original_leg)` bằng `0` thay vì `1`. Phân biệt identity routing/correlation với metadata hiển thị; kiểm cả hai scope turn/session và limit telemetry.
- Sau review: persistence giữ nguyên request/trace/session/turn/client/provider/leg/template IDs và fingerprint dùng để hydrate credential counters; SSE giữ ID/target ID và mảng provider/leg, không đưa fingerprint vào whitelist. Label/model/error vẫn được redact. GREEN cuối `write + live + filter + arch` sau điều chỉnh allowlist và assertion template/attempt: **46 passed, 1 deselected**, exit `0`, `35.54s`; cụm rộng gồm limit/usage/integration trước điều chỉnh template cuối: **64 passed, 1 deselected**, exit `0`, `67.58s`.
- GREEN đầu tiên cho correlation IDs: lệnh cụm identity tại §8.3 → **61 passed**, exit `0`, `18.40s`; đó là trước bản mở rộng catalog-ID do review, kết quả cuối ghi riêng bên dưới.
- Source: [persistence](../app/atoms/L1_persistence/repo_logs_write/atom.py), [live projection](../app/atoms/L1_persistence/repo_logs_live/atom.py). Tests: [write regression](../tests/atoms/test_L1_repo_logs_write.py), [snapshot regression](../tests/atoms/test_L1_repo_logs_live.py). Giữ zero-content và redaction cho metadata thực sự, không đổi routing/cache identity. Không tự sửa log lịch sử đã bị mất identity.

#### FL-AUD-02 — commit acknowledgement và publication

- RED: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_sqlite_log_writer.py -k commit_ack` → **1 failed, 3 deselected**, exit `1`, `5.63s`; assertion `SQL committed but acknowledgement waits for snapshot`.
- [Writer](../app/atoms/L1_persistence/sqlite_log_writer/atom.py) resolve future ngay sau SQL commit, trước builder/callback. Một publisher FIFO riêng gọi batch builder; queue giới hạn `maxsize` batch, mỗi batch tối đa `batch_size` callback. Khi đầy, backpressure xảy ra sau acknowledgement; không sinh task cho từng request. Batch builder dùng một read transaction/revision và dùng lại aggregate cùng group; metadata group dùng SQL `MAX`/`DISTINCT`.
- GREEN: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_sqlite_log_writer.py tests/atoms/test_arch_guard.py tests/integration/test_flying_live_contract.py tests/atoms/test_L3_stream_log_flusher.py tests/atoms/test_bugfix_0_3_8.py -k 'not test_b10_ui_untouched'` → **38 passed, 1 deselected**, exit `0`, `22.27s`. [9 writer tests](../tests/atoms/test_L1_sqlite_log_writer.py) kiểm barrier, batch kế tiếp, SQL/snapshot/callback failure, queue saturation, thứ tự và close/drain/deadline. Một lần guard trung gian fail do dòng 141 cột đã được sửa; root kiểm guard lần cuối sau tích hợp.
- Failure publication là best effort, không replay; không thay kết quả persistence đã commit. Close bình thường drain hết; deadline hủy publisher và bỏ publication đang đợi. Hủy await `to_thread` không giết thread SQLite đang chạy, nhưng kết quả đến muộn không gọi callback sau cancellation.

Benchmark tái chạy bằng [script trong repo](../scripts/benchmark-flying-log-publication.py):

```powershell
C:\Python314\python.exe scripts/benchmark-flying-log-publication.py --history 20000 --batch 64 --label before
C:\Python314\python.exe scripts/benchmark-flying-log-publication.py --history 20000 --batch 64 --label after
```

Cả hai exit `0`; Python `3.14.3`, Windows `11`, SQLite tạm, `20.000` lịch sử cùng session/turn, batch `64`, không limit rules/subscriber. Script assert đủ và đúng thứ tự request ID, revision đơn điệu.

| Phép đo cùng fixture | Trước sửa | Sau sửa |
|---|---:|---:|
| Nhận đủ 64 persistence acknowledgements | 27.0311231 s | 0.0392795 s |
| Phát event và đóng writer | 27.0312330 s | 0.4345960 s |
| Events / flushed / dropped | 64 / 64 / 0 | 64 / 64 / 0 |

Số đo gồm cả tách acknowledgement và tối ưu aggregate dùng chung; không phải SLA production hoặc so trực tiếp với probe `44.9119s` khác setup trong audit.

#### FL-AUD-03 — exact lookup, giữ public CSV

- Trong lệnh RED chung ở FL-AUD-01, sáu case `test_comma_identity_snapshot_uses_exact_group` fail: thiếu decoy thì `assert None is not None`; có decoy thì `'sess' != 'sess,a'` hoặc `'turn' != 'turn,a'`.
- [Filter builder](../app/atoms/L1_persistence/logs_filter_spec/atom.py) thêm tham số nội bộ `exact_session_id` / `exact_turn_id` bằng equality có bind parameter. Live builder dùng đúng đường này. Các query hiện có chuyển tiếp qua `**filters`; public CSV giữ nguyên.
- Regression phủ session/turn có hoặc không dấu phẩy, có/không group mang tên token thành phần; assert đúng identity và aggregate. Cụm GREEN identity ban đầu **61 passed** gồm query/session/filter/usage và integration; kết quả cuối sau review tại §8.3.

#### FL-AUD-04 — endpoint của owned child

- RED: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L4a_cli_flying_app.py tests/atoms/test_L4a_cli_tray_app.py -k 'live_endpoint_switch or real_tray_flying_wrapper'` → **3 failed, 18 deselected**, exit `1`; wrapper trả `False` sai, không gọi launcher mới (`DID NOT RAISE` trong case launcher lỗi), và controller thật chỉ thấy URL cũ.
- [Process wrapper](../app/atoms/L4a_cli/cli_flying_app/atom.py) resolve/normalize URL hiện hành trước dedup, lưu endpoint của child đang sở hữu; endpoint đổi thì reset ownership, terminate/wait có hạn rồi kill/wait nếu cần trước relaunch. Endpoint trùng vẫn dedup; dead child/failure có đường mở lại. Cấu hình vẫn qua stdin.
- GREEN: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L4a_cli_flying_app.py tests/atoms/test_L4a_cli_tray_app.py` → **21 passed**, exit `0`, `5.86s` (**13 app + 8 tray**). Test dùng controller và wrapper thật, fake child/router và mock save/spawn; chưa khởi chạy GUI thật.

#### FL-AUD-05 — logical geometry

- RED: tại `desktop/flying-logs`, `cargo test --locked --offline logical_dimensions_scale_for_initial_resize_and_moved_anchor` → **1 failed, 4 filtered out** ở main test target, exit `1`; scale `1.5` cho width thực `600` thay vì `690`.
- [Geometry](../desktop/flying-logs/src/platform.rs) đổi work width sang logical trước clamp `460..720`, minimum resize `380` logical, rồi scale/round về physical. Giữ height, inset, workarea clamp và anchor.
- Test mới lặp scale `1.0/1.5/2.0`, work width logical `1200/1920/3840` → initial width logical `460/640/720`; kiểm compact/expanded height `178/420`, inset `12`, negative origin, anchor trái/dưới đã di chuyển, resize minimum và cửa sổ vượt workarea.
- GREEN: `cargo test --locked --offline` → **18 passed**, exit `0` (**5 geometry + 9 contract + 4 transport**). `rustfmt --check src/platform.rs` PASS. DPI geometry được xác nhận bằng source/hàm thuần; OS/Slint clamp và chuyển monitor thật chưa verify.

### 8.3. Kiểm chứng tích hợp và đồng bộ phiên bản

Cụm identity ban đầu (trước bổ sung catalog-ID do review):

```powershell
C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_repo_logs_write.py tests/atoms/test_L1_repo_logs_live.py tests/atoms/test_L1_repo_logs_query.py tests/atoms/test_L1_repo_logs_sessions.py tests/atoms/test_L1_logs_filter_spec.py tests/atoms/test_L1_turn_usage_tracker.py tests/atoms/test_L1_turn_session_tracker.py tests/integration/test_flying_live_contract.py -k 'not test_b10_ui_untouched'
```

- `tests/test_design_spec.py`: **15 passed**, exit `0`, `0.89s`.
- `npx vitest run` tại `ui`: **45 files / 213 tests passed**, exit `0`, `61.47s`.
- `npm run build` tại `ui`: PASS, exit `0`, `17.64s` (`tsc` + Vite `6.4.6`, `215` modules).
- Đã assert `app.__version__`, `Settings.version`, `Settings.frontend_version`, Python/UI manifests đều `0.7.2`; JS trong `ui/dist/assets/` chứa `0.7.2`. Native Cargo manifest/lock cũng tăng `0.7.2`. Đồng bộ SPEC/README/CHANGELOG và ba AGENTS, giữ lịch sử release cũ. Không thay logic `ui/src/`.
- `git diff --check` PASS; không có staged changes hoặc commit. Guard B10 được deselect minh bạch do `ui/` dirty từ trước và version/artifact rebuild theo §0 của AGENTS.
- **Kiểm chứng cuối sau review (source đã freeze): 160 passed, 1 deselected in 72.71s**, exit `0`, bằng lệnh dưới. Gồm **9/9 architecture guards** và **15/15 design tests**; B10 là mục duy nhất deselect. Reviewer độc lập đọc lại source cuối không còn finding actionable cho 5 mục này.

```powershell
C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_repo_logs_write.py tests/atoms/test_L1_repo_logs_live.py tests/atoms/test_L1_repo_logs_query.py tests/atoms/test_L1_repo_logs_sessions.py tests/atoms/test_L1_logs_filter_spec.py tests/atoms/test_L1_repo_logs_limit_usage.py tests/atoms/test_L1_turn_usage_tracker.py tests/atoms/test_L1_turn_session_tracker.py tests/atoms/test_L1_sqlite_log_writer.py tests/atoms/test_L3_stream_log_flusher.py tests/atoms/test_L3_stream_live_sse.py tests/atoms/test_L3_stream_and_response_bridge.py tests/atoms/test_L4a_cli_flying_app.py tests/atoms/test_L4a_cli_tray_app.py tests/integration/test_flying_live_contract.py tests/atoms/test_arch_guard.py tests/test_design_spec.py -k 'not test_b10_ui_untouched'
```

**Native release:** build mặc định exit `1` vì Windows không cho thay executable hiện có (`Access is denied. (os error 5)`). Không kill hoặc thay tiến trình của người dùng. Để verify compilation/link release, copy `src/`, `ui/`, `build.rs`, Cargo manifest/lock hiện hành vào thư mục ignored `desktop/flying-logs/target/audit-source-v072`; manifest bản sao chỉ thêm `autobins = false` và target binary tên `nh-flying-logs-v072` trỏ `src/main.rs`, giữ package/dependency/version/lock/profile. Chạy:

```powershell
cargo build --release --locked --offline --manifest-path D:\Code\nh-router\desktop\flying-logs\target\audit-source-v072\Cargo.toml --target-dir D:\Code\nh-router\desktop\flying-logs\target --bin nh-flying-logs-v072
```

**PASS, exit `0`, `3m 09s`**, optimized release. Artifact: [nh-flying-logs-v072.exe](../desktop/flying-logs/target/release/nh-flying-logs-v072.exe). Source staging được so byte-for-byte với source chính sau build. Chỉ đổi tên binary trên manifest bản sao; manifest source chính không đổi thêm. Artifact này chưa được mở GUI hay cài thay file mặc định; có thể chọn tường minh qua `NH_FLYING_LOGS_EXE` khi người dùng muốn chạy bản mới. Không suy ra cửa sổ đang chạy đã nhận bản vá.

## 9. Nhận định đã loại, điều kiện dừng và giới hạn

### Nhận định SAI → Sự thật ĐÚNG

- **Sai:** IPv6 endpoint discovery chưa bracket. **Đúng:** discovery đã dùng `_format_url_host()` và test `::1 → http://[::1]:9124` PASS; không lập finding.
- **Sai:** thiếu packaging native mặc nhiên là lỗi release. **Đúng:** build thủ công/`NH_FLYING_LOGS_EXE` đã được tài liệu hóa; không lập finding chỉ từ điều đó.
- **Sai:** stream EOF không reconnect là regression. **Đúng:** no reconnect/replay là chủ ý trong milestone này; không sửa ngoài scope.
- **Sai:** selected-details không cập nhật theo snapshot mới chắc chắn vi phạm hợp đồng. **Đúng:** chưa có contract rõ cho live popup; chỉ là concern tùy chọn, không thuộc 5 finding.
- **Sai:** target label chắc chắn chưa redact theo ghi chú cũ. **Đúng:** builder cuối có recursive redaction; không dùng ghi chú cũ làm bằng chứng lỗi này.

### Điều kiện dừng/đánh giá lại khi sửa

- HEAD/diff đã đổi làm trigger không còn tồn tại: xác nhận lại trước, ghi NOT_REPRODUCED hoặc SUPERSEDED kèm bằng chứng, không vá mù theo số dòng cũ.
- Hướng sửa làm đổi public schema/API CSV semantics, phá after-commit guarantee, đưa secret vào argv/env/log, hoặc thay cache/routing identity: đánh giá lại thiết kế trước khi tiếp tục.
- Test/build fail: ghi rõ lỗi và nguyên nhân; không bỏ assertion, skip test hoặc đổi expected để che regression. B10 dirty phải báo minh bạch.
- Phải ghi hoặc giải mã dữ liệu live mới kiểm được: ưu tiên fixture/DB tạm, không tự ý động vào DB live.

### Chưa làm / chưa verify

- Cả 5 lỗi đã có source fix và regression tái chạy trong repo, chưa commit. Không migrate hoặc cố khôi phục identity trong log lịch sử đã bị redact mất.
- Full atoms/integration/design đã chạy một lần trong khi các nhánh đang hoàn thiện: **1153 passed, 1 failed, 1 deselected**, exit `1`, `586.56s`. Lỗi duy nhất là writer ATOM thiếu dòng `Passed: M/N`; đã bổ sung `Passed: 9/9` và re-verify guard trong cụm GREEN cuối. Run này được collect trước regression catalog-ID cuối, không được mô tả là full suite GREEN trên revision cuối. E2E không chạy lại; frontend đã chạy đầy đủ.
- Chưa quan sát GUI native thật, OS/Slint DPI clamp hay chuyển monitor. Chưa kiểm trực quan badge version trên browser/tray thật; đã xác nhận manifest/settings/bundle version và design guard.
- Chưa benchmark production traffic hoặc DB live; số hiệu năng là probe cô lập trên máy audit. Không đọc/ghi DB live, giải mã secret hay gọi provider.
- Bản build release mặc định bị chặn khi thay executable hiện có: `error: failed to remove file D:\Code\nh-router\desktop\flying-logs\target\release\nh-flying-logs.exe` / `Access is denied. (os error 5)`, exit `1`. Không dừng GUI của người dùng; thử build một binary tên riêng để kiểm chứng source, kết quả ghi tại §8.3. File đang chạy không tự nhận bản vá.

## 10. Bàn giao và hoàn tất H-01..H-04

### 10.1. Snapshot bàn giao — 2026-12-03 15:45 (Asia/Saigon)

> Phần bàn giao và prompt bên dưới là lịch sử. Kết quả tiếp nối trên source cuối `0.7.3` ở §10.2 trở đi; không dùng số full/targeted lịch sử thay cho kết quả cuối.

### Trạng thái đã chốt

- FL-AUD-01..05 đã `FIXED_VERIFIED` ở mức source + regression; **không bắt đầu lại như 5 lỗi OPEN**. Đọc §8.2–§8.3 để dùng lại bằng chứng, chỉ mở lại khi code hiện hành tái hiện lỗi hoặc có regression mới.
- HEAD kiểm lại khi bàn giao: `1b49259748469908b7c2dd6ea6907681bbd3a299`, branch `main`; nhiều thay đổi tracked/untracked, gồm cả công việc trước phiên sửa. Chưa commit. Giữ toàn bộ dirty worktree, không reset/checkout/clean/stash để làm sạch baseline.
- Backend, UI manifest/bundle và Cargo package/lock đã đồng bộ `0.7.2`. Phiên bàn giao này chỉ sửa tài liệu, không bump thêm. Nếu session sau sửa source, áp dụng lại quy tắc version/rebuild của AGENTS theo version thực tế lúc đó.
- Bằng chứng cuối source: **160 passed, 1 deselected** (B10), gồm architecture/design; UI **213/213 PASS**, build PASS; Rust **18/18 PASS**. Không cộng các lượt targeted chồng nhau thành tổng test duy nhất.
- Artifact tên riêng còn tồn tại lúc bàn giao: `desktop/flying-logs/target/release/nh-flying-logs-v072.exe`, **12.465.152 bytes**, SHA256 lúc verify build `a775c20ab591f2254678dba8a2afd9c2dd4b13cb4085d2a6affeaa394d933637`. Artifact/staging trong `target/` là ignored, có thể mất sau clean/rebuild; không phải source được quản lý bằng Git.

### Thứ tự công việc còn lại

| Mục | Việc cần làm | Điều kiện hoàn tất / giới hạn |
|---|---|---|
| H-01 Native artifact | Kiểm tra tiến trình/file đang khóa executable mặc định; chọn cách chạy bản mới qua `NH_FLYING_LOGS_EXE` hoặc rebuild/thay file sau khi cửa sổ cũ được đóng phù hợp | Xác nhận launcher dùng đúng artifact mới; không kill GUI, restart router hoặc đổi cấu hình lưu của người dùng chỉ để vượt khóa. Nếu cần gián đoạn, nêu chính xác tác động trước khi thực hiện |
| H-02 Full regression | Chạy atoms + integration + design + E2E trên source cuối hiện hành, ghi count/exit/time và xử lý failure thật | Full run trước có `1153 passed, 1 failed, 1 deselected`; lỗi header ATOM đã sửa, nhưng chưa có full GREEN sau revision catalog-ID cuối. B10 dirty/version rebuild phải được báo minh bạch |
| H-03 GUI smoke | Kiểm native Req/Prompt/Session, expand/collapse, always-on-top, launcher đổi endpoint; geometry DPI cao/chuyển monitor và version browser/tray | Phân biệt test thuần/fake với OS/GUI thật. Nếu thiếu màn hình DPI/multimonitor, ghi rõ môi trường và phần chưa verify; không suy diễn từ test Rust |
| H-04 Log lịch sử | Đánh giá khả năng phục hồi identity đã bị `[REDACTED]` từ nguồn còn giữ identity, nếu có | **Chỉ đánh giá read-only trước**. Giá trị gốc bị mất không thể suy ra đáng tin cậy từ `[REDACTED]`. Chưa có migration được duyệt; không ghi DB live hoặc gộp identity bằng phỏng đoán. Có thể đóng bằng kết luận không khôi phục được kèm lý do |

Lệnh full regression đề xuất, chạy từ repo root; kiểm tra hướng dẫn hiện hành trước khi dùng:

```powershell
C:\Python314\python.exe -m pytest -q tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/ -k 'not test_b10_ui_untouched'
```

Không mở rộng scope sang reconnect/replay, packaging tự động hoặc Web UI consumer SSE; đây không phải lỗi chưa sửa của 5 finding. Không benchmark production/đọc secret để thay cho fixture. Cập nhật từng H-01..H-04 bằng kết quả thực tế và nêu rõ phần cần người dùng hỗ trợ.

### Prompt để mở session mới

```text
Tiếp tục hoàn tất Flying Logs 0.7.2 tại D:\Code\nh-router.
Đọc AGENTS.md, app/AGENTS.md, ui/AGENTS.md và docs/BUG-AUDIT-0.7.1.md, đặc biệt §8–§10.

FL-AUD-01..05 đã sửa và có RED/GREEN; không làm lại như lỗi OPEN.
Xác nhận HEAD/status/diff/version hiện hành, giữ nguyên toàn bộ thay đổi dirty/untracked có sẵn, chưa commit.

Làm tiếp H-01..H-04 trong §10:
1. Xác nhận/chạy artifact native mới; executable mặc định từng bị khóa os error 5. Có binary tên riêng target/release/nh-flying-logs-v072.exe, build release PASS. Không tự kill cửa sổ hay restart router/đổi settings lưu để thay file; chỉ gián đoạn khi có quyền phù hợp.
2. Chạy full atoms + integration + design + E2E trên source cuối, xử lý failure và ghi bằng chứng mới. B10 deselect do dirty/version rebuild phải giải thích rõ; không dùng kết quả full cũ làm GREEN revision cuối.
3. Smoke GUI thật cho native/launcher/version; kiểm DPI cao và chuyển monitor nếu môi trường hỗ trợ. Ghi riêng những gì chỉ có test thuần/fake và những gì chưa thể verify.
4. Đánh giá read-only log lịch sử bị redact mất identity; không đoán giá trị gốc, không migrate/ghi DB live. Nếu không phục hồi đáng tin cậy, ghi kết luận và lý do.

Giữ cache/routing identity, public CSV semantics, SSE schema v1, after-commit và metadata redaction.
Nếu sửa source: thêm regression RED/GREEN phù hợp, bump version đồng bộ và rebuild theo AGENTS.md. Nếu chỉ kiểm chứng/docs thì không bump vô cớ.
Cập nhật trạng thái H-01..H-04, lệnh/count/exit/time và giới hạn trong report. Không commit.
```


### 10.2. Tiếp nối acceptance — snapshot và regression version

- Bắt đầu 2026-12-03 16:04 (Asia/Saigon), HEAD `1b49259748469908b7c2dd6ea6907681bbd3a299`, branch `main`. Baseline **28 tracked modified, 61 untracked files**, không có staged changes; diff ban đầu **575 insertions / 105 deletions**. Bảo toàn toàn bộ dirty/untracked; không commit, reset, clean, stash hoặc checkout.
- FL-AUD-01..05 giữ `FIXED_VERIFIED`; không triển khai lại. Named artifact 0.7.2 xác nhận **12,465,152 bytes**, SHA256 `A775C20AB591F2254678DBA8A2AFD9C2DD4B13CB4085D2A6AFFEAA394D933637`; 10 source/staging files hash khớp, manifests tương đương sau bỏ riêng tên bin staging.
- **Finding mới H-03/version:** Cargo/backend/UI là 0.7.2 nhưng Slint title/footer hardcode **0.7.1**. UIA của artifact 0.7.2 xác nhận title thật `NH Router — Flying Logs v0.7.1`; smoke chức năng thành công không đồng nghĩa version hiển thị đúng.
- Sửa native: property `app-version`, `ui.set_app_version(env!("CARGO_PKG_VERSION").into());`, title/footer bind property. Mở rộng `test_version_single_source_of_truth_synced` kiểm Cargo version + binding, không đổi routing/cache/CSV/SSE v1/after-commit/redaction. Theo AGENTS, bump đồng bộ **0.7.3**, rebuild UI/native; không bump vô cớ cho việc docs.
- Regression RED: `C:\Python314\python.exe -m pytest -q tests/test_design_spec.py -k version_single_source` → **1 failed, 14 deselected**, pytest **3.19s**, exit **1**, wall **7.544s**, 16:07:27–16:07:35. Assertion: `Native title/footer must use Cargo package version, not a stale literal`.
- GREEN cùng lệnh trên source sửa → **1 passed, 14 deselected**, exit **0**, wall **9.897s**, 16:10:59–16:11:09. Các deselect ở lượt targeted là selector version, không phải skip.
- Một full run khởi chạy trước phát hiện version đã hủy để chốt source; **không** dùng lượt hủy hoặc full cũ làm GREEN. Log giữ tại `reports/flying-logs-v072-completion/` (tên folder theo nhiệm vụ đầu phiên; kết quả `full-final*` dành cho 0.7.3).
- Phát hiện preexisting `ui/package-lock.json` gán dependency `rrweb-cssom` version 0.7.2 trong khi resolved tarball/installed là 0.7.1. **Giữ nguyên dirty baseline này**, không npm install hoặc sửa dependency ngoài scope; chỉ root application versions lên 0.7.3.

### 10.3. H-04 — CLOSED_ASSESSED_READ_ONLY

**Kết luận:** Không quan sát identity bị `[REDACTED]` trong hai DB cục bộ đã kiểm, vì vậy chưa có row cần khôi phục theo bằng chứng này. Đây là kết luận phạm vi snapshot, không phải chứng minh lịch sử đầy đủ hoặc chưa từng mất identity ở nguồn khác. Không đoán giá trị gốc, migrate hay ghi DB live.

| Nguồn / phép kiểm | Kết quả aggregate |
|---|---|
| `data/nh_router.db` snapshot 1 | **8,966 requests / 354 sessions / 17,381 diagnostics**; zero markers trong request/trace/session/turn/client/provider/leg/template/key_fingerprint/prefix_hash; zero session-or-turn affected rows; sessions.session_id/last_turn_id cũng zero |
| `data/nh_router.db.bak-20261125` | **200 requests / 13 sessions / 429 diagnostics**; zero identity markers; **200/200** request_id trùng chính xác live, **0** khác biệt trên các identity/correlation fields đối chiếu |
| `data/logs/nh-router.jsonl` và `nh-router-error.jsonl`, mỗi file | **10,271** JSON objects, **0** parse failures; **34** dòng có marker ở đâu đó nhưng **0** marker trong top-level identity. request/trace có trên **8,777** dòng; attempt UID **7,542**; leg **9,036**; provider **7,542**; **0** top-level session/turn. Không cộng hai file thành unique events |
| `data/logs/nh-router.log` | **3,715** dòng, **17** dòng có marker; không in nội dung hoặc coi là original identity evidence |
| Tray và tmp uvicorn log | Rỗng; hai WAL **0 bytes** lúc inventory |
| Diagnostic recovery candidates theo exact `request_log_id` FK | session_id / turn_id / trace_id đều **[0 affected, 0 unique intact, 0 missing, 0 ambiguous]** |

- Mở DB bằng `sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)`, `PRAGMA query_only=ON` trả **1**, `BEGIN` cho snapshot đọc, SELECT/PRAGMA metadata rồi rollback/close; không import application/migration. Marker aggregate `SUM(instr(COALESCE(field_name, ''), '[REDACTED]') > 0)`. Candidate query group theo FK chính xác và count distinct intact values; không join bằng timestamp/model.
- Live request range snapshot đầu: **2026-11-24 10:29:25 UTC → 2026-12-03 09:07:08 UTC**; snapshot overlap sau đến **09:07:42 UTC** vì live writer vẫn hoạt động. Backup kết thúc **2026-11-25 15:17:44 UTC**, không thể cung cấp identity cho request mới hơn.
- `C:\Python314\python.exe -B -c <inline aggregate SQLite assessment>`: exit **0**, **0.556306s** (live 0.533078s, backup 0.023149s). `... -c <inline backup overlap + JSONL structural counts>`: exit **0**, **0.817221s**. Inventory metadata exit **0**, **0.140299s**. Bằng chứng aggregate chép tại `reports/flying-logs-v072-completion/history-assessment.json`; không chứa original identities/secrets.
- Cơ chế: `crypto_aead/atom.py:228–246` thay span bằng hằng `[REDACTED]`, không lưu reversible map. Chỉ nguồn còn intact với correlation **exact, unique, consistent** (diagnostic FK hoặc backup trước hỏng) mới có thể hỗ trợ phục hồi có điều kiện. Latest sessions state hay timestamp tương tự không đủ. JSONL projection chuẩn không có session/turn, rotation 10 MiB × 5 và selective retention diagnostics không đảm bảo coverage.
- Chưa verify: deleted pages/WAL forensics, missing inserts, external/machine-wide backups, dữ liệu đã xóa hoặc bản sao ngoài workspace. Không giải mã, không in field nhạy cảm, không recovery/migration.


### 10.4. H-01 — VERIFIED_ARTIFACT_AND_LAUNCHER / H-03 — VERIFIED_WITH_ENVIRONMENT_LIMITS

- Native final artifact: `desktop/flying-logs/target/release/nh-flying-logs.exe`, **0.7.3**, **12,466,176 bytes**, SHA256 `14ec3e584d00b51c51e487d832ca2010c1a90ee9c3f1e071565ee51583ea4a86`. Lần build này **không tái hiện os error 5**; không kill GUI của người dùng hoặc thay settings để vượt khóa. Giữ nguyên named 0.7.2 artifact/staging phục vụ đối chiếu lịch sử.
- `cargo fmt --check`, `cargo test --locked --offline`, `cargo clippy --all-targets --locked --offline -- -D warnings`, `cargo build --release --locked --offline`, cwd `desktop/flying-logs`: tất cả exit **0**. **18 tests PASS** (5 geometry + 9 contract + 4 transport, không cộng empty lib/doc harness thành tests). 16:10:59–16:13:17 tests+fmt wall **137.642s**; clippy đến 16:14:07 **50.429s**; release đến 16:17:35 **207.353s**. Compiler reported tests build 2m07s, clippy49.08s. Các file `rust-*.txt`, `rust-result.json` lưu lệnh/kết quả.
- Smoke cũ để xác nhận named artifact: `C:\Python314\python.exe scripts/verify-flying-logs.py --exe desktop/flying-logs/target/release/nh-flying-logs-v072.exe --reports reports/flying-logs-v072-completion/native-v072`: **10/10 checks**, exit **0**, wall **18.846s**, 16:07:17–16:07:36; UIA cho thấy version cũ 0.7.1, không dùng làm version GREEN cuối.
- Smoke source/artifact cuối: `C:\Python314\python.exe -B scripts/verify-flying-logs.py --exe desktop/flying-logs/target/release/nh-flying-logs.exe --reports reports/flying-logs-v072-completion/native-final`: **10/10 checks**, exit **0**, wall **16.579s**, 16:17:53–16:18:10. Cửa sổ Windows thật qua Python launcher/controller thật, synthetic authenticated SSE loopback: dedup child, controls, Req/Prompt/Session, 4→15 rows, lower edge, topmost on/off/on, endpoint mutex duplicate exit1, close button exit0; chỉ POST ticket + GET events.
- `C:\Python314\python.exe -B reports/flying-logs-v072-completion/extended-native-smoke.py`: **4/4 additional checks**, exit **0**, wall **7.173s** (script scope **5.269s**), đến 16:18:17. Win32 + UIA xác nhận title **NH Router — Flying Logs v0.7.3** và footer **NH Router v0.7.3 · schema v1**. Hai fixture endpoints: owned PID **8320→14984**, old child exited, new child kết nối endpoint B, repeated B dedup, close UI exit0. Đây là real native processes, không fake Popen; synthetic token truyền stdin, không secret argv. Chỉ cleanup children do harness sở hữu.
- Môi trường Windows có **1 monitor 1920×1080**, workarea **[0,0,1920,1032]**, **96 DPI (100%)**. Compact rect **[1268,842,1908,1020]** =640×178; expanded **[1268,600,1908,1020]** =640×420; 12 logical px right/bottom inset, nonclient **[0,0]**. **Không có physical high-DPI/multimonitor để verify chuyển màn hình**; không đổi display settings giả lập. Rust tests 1.0/1.5/2.0, negative origin/moved anchors là pure tests, không thay cho thiết bị thật.
- Browser Playwright Chromium headless trên **existing http://127.0.0.1:8000/**, fresh context, không sửa storage/settings: title **NH Router BE v0.7.1 ≠ UI v0.7.3**, badge **BE v0.7.1 ≠ UI v0.7.3**; exit **0**, **31.856s**. `/health` GET200 báo backend process **0.7.1**, đúng với tiến trình cũ chưa restart. UI rebuilt bundle `main-siP8NLfB.js` chứa application literal duy nhất **0.7.3**, SHA256 `2cae4cd3bcd93d8ec0a32e039b7f710bf0f33e5bd8677bbf0703fd8097308965`.
- Đã đọc ảnh compact/expanded và footer thật; hình chứng cứ `native-final-version.png`, `native-final/flying-logs-rust-compact.png`, `native-final/flying-logs-rust-expanded.png`, `browser-version-badge.png`. UIA JSON và kết quả Win32 tại `native-final-version-uia.json`, `native-extended-result.json`.
- **Chưa verify:** menu pystray của tiến trình đang chạy/nhấn tray menu thật, native subscription vào production router mới, physical mixed DPI/chuyển monitor. Actual controller/launcher endpoint replacement đã verify riêng bằng real owned children. Không restart backend/tray để hiển thị version mới, không production traffic benchmark. Orca desktop runtime không chạy (`runtime_unavailable`, status `not_running`); dùng harness Win32/UIA có sẵn thay vì mở app/chiếm focus.

### 10.5. H-02 — kiểm chứng source cuối 0.7.3

- UI production build: `cd ui; npm run build` → exit **0**, **215 modules**, Vite **21.96s**, wrapper **44.361s**, 16:13:20–16:14:04. Artifact version được xác nhận trong bundle và browser tại §10.4.
- UI full: `cd ui; npx vitest run` lượt đầu **212 passed / 1 failed**, **45 files**, duration **123.60s**, exit **1**, wall **140.677s**. `turn-limit.test.ts` vượt timeout **5000ms** khi Rust compile/full Python chạy song song. Giữ nguyên test/source/timeout; không khẳng định nguyên nhân chỉ dựa vào timing.
- Chạy lại **toàn bộ** UI sau khi native build xong, cùng lệnh/source → **213 passed / 45 files**, duration **32.95s**, exit **0**, wall **43.278s**, 16:18:05–16:18:49. Log `ui-tests-final.txt`, receipt `ui-tests-final-result.json`. Không dùng số liệu UI cũ làm GREEN.
- Full source cuối lượt 1: `C:\Python314\python.exe -m pytest -q tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/ -k 'not test_b10_ui_untouched' --junitxml=reports/flying-logs-v072-completion/full-final.xml` → **1,405 passed, 2 failed, 1 deselected**, pytest **1117.61s**, exit **1**, wall **1123.251s**, 16:10:59–16:29:42. Không ghi lượt này là GREEN.
- Failure 1: `test_concurrent_creates_remain_valid_json` tại `ui_users_store/atom.py:121`, `os.replace` trả **PermissionError: [WinError 5] Access is denied** khi thay JSON trong **pytest tmp_path**, không phải DB/file live. Failure 2: `test_sse_hub_broadcast_validation_and_delivery` kỳ vọng event tại chunk thứ hai nhưng nhận **b': keep-alive\\n\\n'**; test chờ **0.01s** với heartbeat **0.05s**, cho phép scheduler/load làm heartbeat đến trước. Chưa chứng minh nguyên nhân Windows file lock; không thay nguồn/test/timeout chỉ vì một lần lỗi.
- Targeted recheck hai atom có failure ở full run: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_ui_users_store.py tests/atoms/test_L3_sse_event_hub.py --junitxml=reports/flying-logs-v072-completion/atoms-recheck.xml` → **8 passed**, pytest **2.04s**, wall **5.243s**, exit **0**, 16:22:34–16:22:39. Kết quả này chỉ là recheck, không thay full regression.
- **Full final GREEN, cùng source, không chạy đồng thời Rust/UI build:** `C:\Python314\python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/ -k 'not test_b10_ui_untouched' --junitxml=reports/flying-logs-v072-completion/full-serial.xml --durations=10` → **1,407 passed, 1 deselected, 0 failed, 0 skipped**, exit **0**, pytest **912.67s**, wrapper **923.267s**, **16:30:07–16:45:30 Asia/Saigon**. Coverage: **1,112 atoms + 28 integration + 15 design + 252 E2E**. Hai test từng fail đều PASS trong chính lượt full này; không sửa source/test/timeout giữa hai lượt. Điều này xác nhận lượt hiện tại GREEN, không chứng minh lỗi môi trường không bao giờ tái diễn.
- **Giải thích B10:** duy nhất `test_b10_ui_untouched` bị deselect. Guard này so sánh toàn bộ `ui/` với Git HEAD nên không thể GREEN khi phải bảo toàn dirty UI đã có và phải bump package/rebuild version theo AGENTS. Không xóa/sửa guard, không skip hoặc deselect test chức năng nào khác. `ui/src` không đổi trong phiên; hash baseline và UI full/build mới kiểm chứng riêng. B1–B9 đều chạy trong full GREEN; targeted design+architecture trước đó **24 passed, 1 deselected**, **13.84s**, exit **0**.
- Evidence: `full-serial.txt`, `full-serial.xml`, `full-serial-result.json` trong `reports/flying-logs-v072-completion/`. Các file `full-final*` giữ nguyên thất bại lượt đầu, không bị ghi đè bằng kết quả GREEN. **H-02 = VERIFIED_FINAL_SOURCE**.

### 10.6. Bảo toàn workspace và giới hạn triển khai

- Đối chiếu SHA256 tại 16:34:31 với **1,127 file baseline** và **1,119 file source freeze**: **0 file mất** ở cả hai tập; chỉ **17 file** thay đổi có chủ đích so với baseline (native version/binding, regression guard, version manifests và docs). Sau source freeze chỉ **5 file Markdown** đổi: report, root/app/ui AGENTS và SPEC. Bằng chứng machine-readable: `reports/flying-logs-v072-completion/preservation-final.json`.
- Closeout 16:46:38: HEAD vẫn `1b49259748469908b7c2dd6ea6907681bbd3a299`, branch `main`, **29 tracked modified / 121 untracked files**, **staged = []**; tracked diff **603 insertions / 105 deletions** (gồm cả thay đổi có sẵn, không phải riêng phiên này). `git diff --check` exit **0**; không commit/reset/clean/stash. Các bản vá FL-AUD-01..05 và toàn bộ dirty/untracked khác giữ nguyên. UI `dist` được rebuild theo version bắt buộc; không sửa `ui/src` hoặc dependency preexisting ngoài scope.
- Không kill cửa sổ có sẵn, không restart router/tray, không đổi persisted settings hoặc ghi DB live. GUI harness chỉ quản lý children do chính nó tạo và fixture endpoints cô lập. Artifact mới đã sẵn sàng nhưng process backend live vẫn 0.7.1; không đồng nhất artifact trên đĩa với runtime đã triển khai.
- Sau cập nhật kết quả report: `C:\Python314\python.exe -m pytest -q tests/test_design_spec.py` → **15 passed**, pytest **1.18s**, wrapper **3.179s**, exit **0**, 16:46:13–16:46:16; receipt `design-closeout-result.json`. Chỉ bổ sung số liệu closeout Markdown sau lần kiểm này, không thay source.

### 10.7. Trạng thái H-01..H-04 tại closeout

| Mục | Trạng thái cuối | Bằng chứng / giới hạn |
|---|---|---|
| H-01 | **VERIFIED_ARTIFACT_AND_LAUNCHER** | Native release 0.7.3 rebuild PASS, hash cố định, launcher thật mở/đổi endpoint/đóng owned child; không cần xử lý khóa bằng gián đoạn GUI |
| H-02 | **VERIFIED_FINAL_SOURCE** | Full mới **1,407 passed / 1 B10 deselected**, UI **213/213**, Rust **18/18**, builds và design closeout PASS; giữ cả logs failure ban đầu |
| H-03 | **VERIFIED_WITH_ENVIRONMENT_LIMITS** | UIA + Win32 + ảnh native version 0.7.3; một monitor 96 DPI; chưa verify physical high DPI/mixed-monitor/live tray menu/production subscription vào backend mới; backend live vẫn 0.7.1 |
| H-04 | **CLOSED_ASSESSED_READ_ONLY** | Không thấy identity markers trong snapshot đã khảo sát; không có reversible map; chỉ có thể phục hồi có điều kiện từ nguồn intact có exact unique correlation; không migration/ghi live |

Không còn sửa source hoặc test nền đang chạy. Những giới hạn H-03/H-04 ở trên được giữ rõ, không quy đổi pure/fake tests hoặc dữ liệu khảo sát thành nghiệm thu production đầy đủ.

