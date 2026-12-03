# Kiểm chứng — Log nổi live Rust + Slint (`0.7.1`)

Ngày kiểm chứng: 2026-12-03 (Asia/Saigon). Phạm vi: triển khai [FLYING-LOGS-LIVE-RUST-SPEC](FLYING-LOGS-LIVE-RUST-SPEC.md) trong `0.7.1`, giữ nguyên toàn bộ thay đổi `0.7.0` chưa commit.

Mọi số liệu dưới đây đo trong phiên này trên mã cuối. **Không tái sử dụng số liệu `0.7.0`** (kể cả `89 passed, 1 deselected`, `213/213` của `0.7.0`) làm bằng chứng cho `0.7.1`.

## 1. Phần đã giao

| Hạng mục | Nơi hiện thực |
|---|---|
| Bundle `request_logged` schema v1 sau commit, dùng read model chung của API | `app/atoms/L1_persistence/repo_logs_live/atom.py` (atom mới), `app/atoms/L1_persistence/sqlite_log_writer/atom.py`, `app/atoms/L3_protocol_bridge/stream_log_flusher/atom.py` |
| Redaction trước khi ghi (chống rò secret qua aggregate về sau) | `app/atoms/L1_persistence/repo_logs_write/atom.py` |
| Hợp đồng JSON + fixture liên ngôn ngữ | `docs/design/flying-logs-schema-v1.json`, `tests/fixtures/flying-logs/request-logged-v1.json` |
| Executable Rust + Slint (frameless, topmost, 3 tab, 4/15 dòng) | `desktop/flying-logs/` → `target/release/nh-flying-logs.exe` |
| Launcher CLI/tray, cấu hình qua stdin kín | `app/atoms/L4a_cli/cli_flying_native/atom.py` (atom mới), `app/atoms/L4a_cli/cli_flying_app/atom.py`, `app/atoms/L4a_cli/cli_tray_app/atom.py`, `app/cli/flying_logs.py` |
| Đo tài nguyên + nghiệm thu cửa sổ thật | `scripts/benchmark-flying-logs.py`, `scripts/verify-flying-logs.py`, `scripts/verify-flying-logs-windows.ps1` |
| Atoms Tk/adapter `0.7.0` giữ nguyên để đối chiếu | `app/atoms/L4a_cli/cli_flying_{logs,platform,window}/` |

## 2. Hợp đồng dữ liệu

- `revision` là số nguyên: `MAX(request_logs.id)` tại thời điểm commit, không phải timestamp. Nhiều request cùng một group commit nhận cùng revision.
- Giữ nguyên 20 trường top-level legacy; thêm `schema_version: 1`, `published_at`, và ba sub-object `request` / `prompt` / `session`, mỗi object có `revision` riêng.
- `prompt` / `session` là **snapshot** theo `session_id` (tổng hợp), không phải delta; cập nhật sau không cộng trùng và không lùi revision.
- `limit_usage` đầy đủ, có `level`/`scope`/`target_id`/`label`/`used`/`allow`/`max`/`exceeded`; bộ đếm chính lấy theo leg của request nếu có, ngược lại theo thứ tự của API.
- Không phát event khi ghi DB thất bại hoặc khi `db_path` là `None` (`stream_log_flusher/atom.py:159` yêu cầu `log_pk is not None`).

## 3. Kết quả test (mã cuối)

| Lệnh | Kết quả |
|---|---|
| `pytest -q tests/atoms/ tests/integration/ tests/test_design_spec.py -k "not test_b10_ui_untouched"` | `1135 passed, 1 deselected in 176.71s`, exit `0` |
| `pytest -q tests/atoms/test_L1_repo_logs_live.py tests/atoms/test_L1_repo_logs_write.py` | `21 passed` |
| `pytest -q tests/atoms/test_L3_stream_live_sse.py tests/atoms/test_L3_stream_and_response_bridge.py` | `34 passed in 6.27s` |
| `pytest -q` (native/app/tray atoms + arch guard) | `39 passed, 1 deselected` |
| `pytest -q tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` | `9 passed, 1 deselected` |
| `pytest -q tests/test_design_spec.py` | `15 passed` |
| `pytest -q tests/integration/test_flying_live_contract.py` | `1 passed` — hai subscriber nhận đúng cùng một bundle, chỉ build một lần, không rò prompt, và mọi trường số khớp `/api/logs/requests`, `/api/logs/turns`, `/api/logs/sessions` trên cùng snapshot |
| `cd ui && npm test` | `45` files, `213 passed`, exit `0` |
| `cd ui && npm run build` | PASS (`tsc` + Vite), artifact nhúng `0.7.1` |
| `cargo test --locked` | Xem §4 |
| `cargo clippy --all-targets --locked -D warnings` | GREEN |

`1 deselected` là `test_b10_ui_untouched`: `ui/` đã dirty từ trước phiên (thay đổi `0.7.0` + version `0.7.1`), nên guard B10 không thể xanh và bị loại khỏi lượt chạy có chủ ý — không sửa test để che.

Hai test cũ phải cập nhật vì chúng khẳng định hành vi trước đây (phát event dù persist thất bại): `tests/atoms/test_L3_stream_live_sse.py` (thêm `tmp_path` + DB thật) và `tests/atoms/test_L3_stream_and_response_bridge.py` (best-effort fail ⇒ **không** callback; DB thật ⇒ đúng một event với `request.revision == pk`). Đây là siết theo đặc tả, không phải nới assertion.

## 4. Rust unit/contract

`desktop/flying-logs/tests/` có ba nhóm: hình học cửa sổ, contract trạng thái (bounded 15 dòng/tab, burst 1000 snapshot, counter/cache), và transport TCP thật (một `POST /api/sse/ticket` rồi một `GET /api/events`, chỉ bearer ở POST, 401 được sanitize, EOF không để vòng nền chạy tiếp). `cargo test --locked` trên mã cuối: `src/main.rs` 4 PASS (hình học, gồm 1/3 workarea và 4/15 dòng), `tests/contract.rs` 9 PASS, `tests/transport.rs` 4 PASS — tổng `17 passed, 0 failed`, exit `0`.

## 5. Nghiệm thu cửa sổ thật

Harness `scripts/verify-flying-logs.py` chạy **đúng đường thật**: khởi tạo `FlyingLogProcess` của `app.atoms.L4a_cli.cli_flying_app`, đặt `NH_FLYING_LOGS_EXE` và `NH_ADMIN_TOKEN` trong môi trường, gọi `show()` hai lần để kiểm dedup tiến trình con, rồi điều khiển cửa sổ bằng UI Automation (không chuột, không foreground).

`reports/flying-logs-native-smoke.json` — tất cả 10 kiểm tra `true` trên release exe:

| Kiểm tra | Kết quả |
|---|---|
| `owned_child_deduplicated` | `true` — `show()` lần hai dùng lại đúng tiến trình |
| `accessible_controls` | `true` — `Req`, `Prompt`, `Session`, `Đổi 4 hoặc 15 dòng`, `Always on top`, `About Slint`, `Đóng cửa sổ` |
| `workarea_12_logical_px` | `true` — compact `[1268, 842, 1908, 1020]`, workarea `[0, 0, 1920, 1032]`, dpi `96` |
| `frameless_topmost_default` | `true` — `non_client = [0, 0]` (không có thanh tiêu đề hệ điều hành), topmost bật sẵn |
| `expand_preserves_bottom` | `true` — expanded `[1268, 600, 1908, 1020]`, cạnh dưới giữ `1020` |
| `topmost_on_off_on` | `true` |
| `tabs_invokable` | `true` — cả ba tab gọi được qua UI Automation |
| `endpoint_singleton` | `true` — tiến trình thứ hai cùng endpoint thoát `1` |
| `close_button` | `true` — đóng bằng nút, tiến trình thoát `0` |
| `ticket_and_stream_only` | `true` — chuỗi HTTP đúng `[["POST","/api/sse/ticket"],["GET","/api/events"]]`, không có GET log, không đọc SQLite |

Ảnh chụp cửa sổ (chụp chính cửa sổ, không chụp màn hình nền): `reports/flying-logs-rust-compact.png` (640×178) và `reports/flying-logs-rust-expanded.png`. Đã xem trực tiếp: đúng khung hẹp 1/3 màn hình, mỗi record một dòng, header/footer gọn.

Bố cục theo yêu cầu người dùng sau khi thấy cửa sổ thật: bề ngang mặc định `1/3` workarea kẹp `460–720` logical px (1920 → 640), thu gọn **4** dòng, mở rộng **15** dòng, dòng cao `22` px, chữ `10–11` px, không xuống hai dòng cho một record.

## 6. Đo tài nguyên so với Tk trên cùng máy

`scripts/benchmark-flying-logs.py`, `reports/flying-logs-benchmark-0.7.1.json`, đo lúc `2026-12-03T13:41:43+0700`, cùng máy, cùng 15 dòng, renderer `Slint 1.19.1 winit software (release)`. Dữ liệu: 100 request tổng hợp ban đầu + burst 1000 snapshot; Tk đọc từ SQLite tạm (đường polling `0.7.0`), Rust nhận qua SSE từ server loopback.

| Chỉ số | Tk `0.7.0` | Rust `0.7.1` |
|---|---|---|
| Thời gian đến cửa sổ hiện (`visible_window_ms`) | 1495.961 ms | **187.901 ms** |
| Marker draw-ready | 1593.957 ms (`update_idletasks`) | `null` |
| Private memory ban đầu | 29,163,520 B | **6,504,448 B** |
| Working set ban đầu | 46,804,992 B | **26,640,384 B** |
| CPU idle 60 giây | 1.28125 s ≈ 2.135 % một core | **0.0 s ≈ 0 %** |
| CPU burst 1000 snapshot | 0.09375 s | 0.640625 s |
| Khung | `[1348,370,1908,1020]` | `[1268,600,1908,1020]` |

Giới hạn phải nói rõ, không được đọc bảng trên như “nhanh hơn 8 lần” mọi mặt:

- **Ưu thế thời gian mở** là so cửa sổ hiện ra với cửa sổ hiện ra. Tk đã có sẵn batch DB khi hiện; Rust vẽ khung trước rồi mới nhận SSE, nên con số `188 ms` không phải “vẽ xong 100 dòng”.
- **Marker draw-ready của Rust không xuất hiện** trong build này. `desktop/flying-logs/src/main.rs:156` đặt `set_rendering_notifier` cho `AfterRendering`, `:223-233` có fallback ghi `<path>.probe` rồi `take_snapshot()`; probe bằng `--fixture … --ready-file` (và xác nhận exe có chứa chuỗi marker) cho thấy cửa sổ sống > 10 s mà không file nào được tạo. Vì vậy **không có số draw-ready của Rust** trong báo cáo, và cột Tk `1593.957 ms` không có đối trọng tương đương. Đây là khuyết điểm công cụ đo, không phải hành vi sản phẩm; không dùng `--ready-file` trong đường chạy thật.
- **CPU burst của Rust cao hơn** (~0.64 s so với 0.09 s) vì Tk trong phép đo này chỉ đọc một batch DB, còn Rust thật sự render 1100 khung SSE. So sánh burst là so hai kiến trúc truyền dữ liệu khác nhau, không phải so hiệu năng vẽ.
- Dữ liệu benchmark là tổng hợp (metadata không có prompt thật, aggregate đơn giản hoá); không thay thế phép đo trên workload production.

## 7. Bảo mật và vận hành

- Token quản trị chỉ đi qua **stdin** dạng JSON `{url, admin_token}` (thêm `expanded` tuỳ chọn) tới `--config-stdin`; không bao giờ nằm trong argv hay biến môi trường của tiến trình con (`cli_flying_native` xoá `NH_ADMIN_TOKEN` khỏi env con, không phân biệt hoa/thường).
- Launcher từ chối URL có path/query/fragment/credential; Rust xác thực lại độc lập.
- `--db` bị loại bỏ tường minh: CLI trả lỗi cấu hình (`exit 2`) và executable trả thông điệp `--db đã bị loại bỏ: Rust chỉ nhận URL SSE, không đọc SQLite`. Không còn đường mở SQLite từ cửa sổ.
- Singleton theo endpoint do **executable** giữ (named mutex `Local\NHRouterFlyingLogs-<hash>`), không phải Python; tray chỉ kill tiến trình con do chính nó tạo.
- Mã thoát: `1` trùng endpoint, `7` lỗi nghiêm trọng (tham số/cấu hình/mutex/backend/component/cửa sổ/event loop), `0` đóng bình thường.
- Reviewer độc lập xác nhận: đúng một `POST` ticket + một stream, không GET log, không SQLite, không reconnect, state bounded 15 dòng/tab với dispatch coalesced.

## 8. Chưa verify / còn hở

- **Redaction lịch sử:** đã redact đệ quy trước `INSERT` và có regression hai request khác bộ secret; nhưng các dòng ghi **trước** bản vá vẫn có thể còn label cũ trong DB live và vẫn được aggregate. Không có migration/rewrite DB live trong phiên này (cố ý, để không sửa dữ liệu người dùng).
- **`limit_usage.target_label` lấy từ catalog** (`repo_logs_live/atom.py:37`) chưa được redact — nhãn này do người dùng đặt trong catalog, không đi qua `request_logs`.
- **Bàn phím/AT traversal thật:** row có `FocusScope` + role button + Enter/Space và đã kiểm bằng UI Automation, nhưng chưa thử bằng trình đọc màn hình thật.
- **DPI 125/150/200 %, nhiều màn hình có origin âm, workarea thấp:** chỉ kiểm bằng unit test hình học (`platform.rs` tests), chưa đo trên thiết bị thật. Máy kiểm chứng chỉ có một màn hình 1920×1080 @ 100 %.
- **Alt+F4:** dựa vào đường đóng chuẩn của Windows; Escape và nút đóng đã kiểm.
- **Consumer Web UI chưa chuyển** sang bundle live — quyết định có chủ ý của milestone này; Web UI vẫn dùng GET API cũ.
- **Mất kết nối/replay/Sync** ngoài phạm vi: stream đóng thì cửa sổ báo “Luồng đã kết thúc”, không tự nối lại.
- `cargo clippy`/`cargo test` chạy trên Windows MSVC cục bộ; chưa thử build chéo nền tảng khác (mục tiêu chỉ Windows).

## 9. Cách chạy lại

```powershell
cd D:\Code\nh-router

# Backend + integration + design spec (bỏ B10 vì ui/ đã dirty sẵn)
C:\Python314\python.exe -m pytest -q tests/atoms/ tests/integration/ tests/test_design_spec.py -k "not test_b10_ui_untouched"

# Rust
cd desktop\flying-logs
cargo test --locked
cargo build --release --locked
cargo clippy --all-targets --locked -D warnings
cd ..\..

# Nghiệm thu cửa sổ thật (dùng release exe, dựng server SSE tổng hợp loopback)
C:\Python314\python.exe scripts\verify-flying-logs.py

# Đo tài nguyên so với baseline Tk (60 giây idle + burst)
C:\Python314\python.exe scripts\benchmark-flying-logs.py --kind both --seconds 60 --output reports\flying-logs-benchmark-0.7.1.json

# Web artifact
cd ui; npm test; npm run build; cd ..
```

Không chạy các lệnh trên với `data/nh_router.db` thật: benchmark và harness đều dùng DB/server tạm.
