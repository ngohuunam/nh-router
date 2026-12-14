# P12 — Nghiệm thu Bảo vệ phiên 0.8.11

Ngày 14/12/2026, cây làm việc `main` tại `3ffdad4` cộng các thay đổi chưa commit của [kế hoạch hợp nhất](UNIFIED-RECOVERY-PLAN.md). **Chưa duyệt phát hành.** B10 còn báo thay đổi UI. Chưa thử trên client hoặc upstream thật, chuyển cấu hình thật, nạp lại daemon hay triển khai canary.

## Phạm vi và bằng chứng

Windows, Python 3.14.3, pytest 9.0.2, `protocol-bridge` 1.0.0, httpx 0.28.1, Node.js 24.13.1 và npm 11.21.0. Ma trận dùng SQLite tạm, `MockTransport`, ASGI và dữ liệu giả lập. Các nhóm chạy lại có ca trùng với suite đầy đủ. Không cộng các số dưới đây thành tổng số test độc lập.

| Nhóm | Kết quả | Điều đã kiểm tra |
|---|---:|---|
| Backend, tích hợp, thiết kế và E2E | 2.401 đạt, 1 loại riêng | 1.518,66 giây, exit 0. Ca duy nhất tách ra là B10, kết quả ở dưới. |
| Hồi quy phục hồi | 374/374 | 262 ca tích hợp và 112 ca atom theo lệnh bên dưới |
| B1–B9 và thiết kế | 24/24 | Chạy riêng 9 ca kiến trúc và 15 ca thiết kế, gồm `test_version_single_source_of_truth_synced`. Tách B10 ra chạy riêng. |
| B10 | 1 lỗi | `test_b10_ui_untouched` tại [dòng 765](../../tests/atoms/test_arch_guard.py#L765) báo 16 tệp đã sửa từ trước P12, trong cả hai lần chạy. |
| Web | 251/251 | Vitest 5.1.1, 48 tệp. Có cảnh báo Lit chạy ở chế độ phát triển trong test. TypeScript và Vite 7.3.8 build thành công, 222 module. |
| Phiên bản | 0.8.11 | Khớp backend, cấu hình, Web, Cargo, hai lockfile và tài liệu phiên bản. Kiểm tra tĩnh phiên bản native, chưa build native hay mở Tray. |

`index.html` trỏ đến `main-S_1irPqb.js` có nhúng `0.8.11`, SHA-256 `0413d30142f7b5eaa7e262286d4398125ef4d319c760ce594e3ef0f6593a2481`. Mã băm `git diff --binary -- ui/ | git hash-object --stdin` giữ nguyên `0d8d224122844ab7ccb9fe5a1a1802accb18f52d`. B10 kiểm tra toàn bộ cây `ui/` so với Git. Cần chạy lại trên cây sạch chứa đúng phiên bản đã tích hợp. Chỉ checkout `3ffdad4` sẽ thiếu các thay đổi đang nghiệm thu.

## Ma trận

[ProtocolExchange](../../tests/integration/test_continuity_protocol.py#L33) kiểm tra đường cùng giao thức. Mỗi ô dưới đây có bốn kịch bản gồm thành công ngay, phát hiện vòng lặp rồi chuyển tuyến, cả hai tuyến đều lặp và lỗi relay được thử lại cùng cặp. Mỗi kịch bản kiểm tra cả phản hồi, số lần gửi, bản ghi kết quả và usage.

| Giao thức | JSON | Trực tiếp | Giữ đến khi hoàn tất |
|---|---:|---:|---:|
| OpenAI Chat | 4/4 | 4/4 | 4/4 |
| OpenAI Responses | 4/4 | 4/4 | 4/4 |
| Anthropic Messages | 4/4 | 4/4 | 4/4 |
| Gemini v1beta | 4/4 | 4/4 | 4/4 |

Đã chạy bảng hai lần. Lần đầu dùng fixture gốc với policy tường minh, nằm trong 57 ca của `test_continuity_protocol.py`. Lần hai chạy riêng **48/48** bằng cách thay cấu hình fixture trong RAM. Đặt `stream_recovery_policies=None`, hai biến `NH_STREAM_RECOVERY_POLICIES=[]` và `NH_SESSION_CONTINUITY={}`, rồi gắn `continuity_override` vào client và snapshot. Dùng `client_idle_timeout_s=300`, `independent_provider_reserve_s=75`, `max_dispatches=3`, `stream.mode=direct` cho live và `buffered` chỉ cho `provider_ids=["relay"]` ở hai cột còn lại. JSON vẫn trả JSON. Chỉ live thành công có `stream_iter`, kể cả sau khi đổi sang provider ngoài danh sách. Pytest cảnh báo `anyio` đã được import trước khi viết lại assertion ở lần chạy trong RAM.

### Kiểm tra HTTP bổ sung

Đạt **96/96** tổ hợp ASGI trong RAM. Mỗi ô của bảng trên chạy thêm 8 tổ hợp của ba lựa chọn nhị phân. Dùng [Channel](../../tests/integration/test_continuity_http.py#L17), [ứng dụng thử](../../tests/atoms/test_L4b_http_proxy.py#L44) và [payload từng giao thức](../../tests/e2e/test_tier1_proxy_4x4_and_security.py#L19) với upstream Chat giả lập. Cách dựng lại phép thử này như sau.

1. Đặt hồ sơ trên cho `clients["cli-cc"]`, thay danh sách provider đệm bằng `["prov-oa"]`. Bật `heartbeat_s=0.02` hoặc tắt bằng `0`. Chỉ chờ comment trước phản hồi upstream khi đã bật và client yêu cầu SSE. JSON luôn có `heartbeat_count=0`.
2. Giữ tuyến đầu tại cổng giả lập 9300. Với nhánh có dự phòng, thêm một provider khác tại 9400 với leg `fallback` vào vị trí 1 của `tpl-main`, rồi làm mới snapshot thử. Chỉ nhánh này ghi `NH_PROVIDER_BUDGET_RESERVED`.
3. Cho lượt đầu trả `400 request_loop_detected` hoặc gửi `http.disconnect` trong khi chờ upstream. Khi có dự phòng và gặp vòng lặp, trả thành công bằng `_oa_ok_handler` ở lượt hai. Kiểm tra một lần chuyển tuyến, giữ chế độ và một completion cho SSE. Thiếu dự phòng thì dừng sau một lượt với 502. Nếu heartbeat đã mở HTTP 200, chỉ có một lỗi SSE kèm `request_loop_detected`.
4. Khi ngắt kết nối, kiểm tra một lượt gửi, một kết quả 499, `downstream_disconnect`, không phát nội dung và không còn slot stream. Mỗi phản hồi có tối đa một `http.response.start`. Đối chiếu số comment thực với số đếm trong log.

Hai phép thử trong RAM không thay tệp test. Lệnh pytest chuẩn dưới đây chạy các fixture gốc. Các trường hợp sau kiểm tra riêng những điều kiện chỉ có ở một số đường xử lý.

| Điều kiện | Bằng chứng trong nhóm hồi quy |
|---|---|
| Tap và replay | [Mô phỏng sự cố](../../tests/integration/test_continuity_incident.py#L242) quan sát trực tiếp chế độ translator. Hai lỗi relay cùng cặp, bỏ qua leg bị gate chặn, gửi sang dự phòng ở giây 160 và hoàn tất ở giây 225 trước hạn 285. Nếu không có dự phòng hợp lệ thì không giữ lại 75 giây. |
| Trước và sau commit | [Lỗi sau nội dung](../../tests/integration/test_continuity_protocol.py#L156) trả một terminal đúng giao thức ở cả bốn đầu vào. [Ngắt khi có tool](../../tests/integration/test_continuity_incident.py#L285) không thử lại live sau commit. Buffered loại text, tool và sidecar của lần lỗi, chỉ tính lượt thành công. |
| Heartbeat và hủy | [Kiểm thử HTTP](../../tests/integration/test_unified_recovery_http.py) xác minh lỗi sau heartbeat, hủy trong lúc đọc hoặc chờ retry. [Telemetry](../../tests/integration/test_unified_recovery_telemetry.py) phân biệt hạn, byte, lượt, script và lỗi sau commit. |
| Trần và đường không hỗ trợ | [Bridge](../../tests/integration/test_unified_recovery_bridge.py) hoàn tất ở giây 145, dừng ở 285. Đúng 8 MiB được phép, vượt một byte thì dừng. Upstream thiếu SSE và Codex OAuth đồng bộ đều bị từ chối trước khi gửi với HTTP 400. |
| Chuyển đổi | [CLI](../../tests/integration/test_unified_recovery_cli.py) và [REST](../../tests/integration/test_unified_recovery_rest.py) kiểm tra preview, xung đột, chuyển hai lần, khôi phục và đối chiếu snapshot. |

## Lệnh kiểm tra từ thư mục gốc

```powershell
$py = 'C:\Python314\python.exe'
$matrix = Get-ChildItem tests/integration -File -Filter 'test_*.py' |
    Where-Object { $_.BaseName -match '^test_(continuity_|unified_recovery_|stream_recovery_contract|client_continuity_reload)' } |
    ForEach-Object { $_.FullName }
& $py -m pytest -v --tb=short @matrix tests/atoms/test_L4b_http_proxy_heartbeat.py tests/atoms/test_L3_continuity_route.py tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L3_upstream_http_probe.py tests/atoms/test_L3_stream_recovery_budget.py tests/atoms/test_L3_issuer_fence.py
& $py -m pytest -q tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/ -k 'not test_b10_ui_untouched' --tb=short
& $py -m pytest -q tests/atoms/test_arch_guard.py tests/test_design_spec.py -k 'not test_b10_ui_untouched' --tb=short
& $py -m pytest -q tests/atoms/test_arch_guard.py::test_b10_ui_untouched --tb=short
Push-Location ui
try {
    npm test -- --testTimeout=20000
    npm run build
} finally { Pop-Location }
```

## Canary và hoàn tác khi được phép

1. **Chuẩn bị.** Sau khi các kiểm tra đạt và được phép rollout, chọn một client đã bật riêng, có cờ đệm cũ và tuyến dự phòng khác provider đủ điều kiện. Ghi lại phiên bản, hồ sơ, `revision`, `catalog_revision` và `effective_streams` của từng tiến trình qua GET. Đối chiếu `nhctl client continuity get <client_id> --json`. Giữ nguyên cờ Provider và cấu hình mặc định. Ghi mốc so sánh của cùng client, model và loại tải trước khi chuyển.
2. **Xem trước.** Dùng [quy trình CLI](SESSION-CONTINUITY.md#chuyển-đổi-stream-qua-cli-p09) hoặc [REST](SESSION-CONTINUITY.md#rest-quản-trị). Chỉ chuyển khi `decision=convert`, phạm vi provider đúng và đã đối chiếu hạn, lượt, byte, phí, xử lý `USER_INACTIVE` và trần quản trị. Giữ heartbeat tắt trong lần thử đầu. Chỉ thử riêng khi đã xác nhận client chấp nhận SSE comment.
3. **Chuyển một client.** Dùng cả hai revision của preview. HTTP 409 hoặc CLI exit 4 thì đọc và xem trước lại. Khi `persisted=true`, lưu ngay object `rollback` và revision mới ở nơi riêng, kể cả khi đồng bộ thất bại. Kiểm tra `daemon_synced` hoặc `runtime_synced`, GET từng tiến trình và một request mới trước khi mở rộng.
4. **Theo dõi.** So sánh cùng cửa sổ tải trước và sau qua [sự kiện cuối](SESSION-CONTINUITY.md#12-telemetry-p2) và xác nhận kết quả phía client. Theo dõi tỷ lệ 499/502/504, p95 `first_semantic_content_ms`, `dispatch_count`, retry cùng cặp, số lần chuyển tuyến, chi phí, `post_commit_failure` và tỷ lệ tổng cached/input trên các lượt có usage. HTTP 200 sau heartbeat chưa đủ kết luận thành công. Tạm dừng mở rộng nếu thiếu dữ liệu, chỉ số xấu đi hoặc snapshot không đồng nhất.
5. **Hoàn tác ngay** khi phát lặp tool, sai issuer, vượt trần hoặc bỏ qua gate. Dùng đúng client, object `rollback` gốc và revision của lần ghi để `validate --restore-json` rồi `set --restore-json` theo hướng dẫn CLI. Nếu có xung đột, dừng để đối chiếu thay đổi mới hơn. Kiểm tra revision mới, hồ sơ và nguồn từng tuyến ở mỗi tiến trình, sau đó kiểm tra một request mới. Khôi phục chỉ thay override client theo danh mục hiện tại. Xóa override để kế thừa có thể bật lại cấu hình môi trường. Request đang chạy vẫn dùng snapshot ban đầu.
