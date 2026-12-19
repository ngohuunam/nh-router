# INV-20261216-008 — Khảo sát bổ sung vòng đời UI SSE; không phải nguyên nhân đã xác nhận của indicator Tray

> **Đính chính phạm vi ngày 2026-12-16:** Người dùng xác nhận triệu chứng là chấm **System Tray** đổi xanh sang cam. Hồ sơ này xuất phát từ cách hiểu nhầm sang Web UI SSE; các probe FE dưới đây là phát hiện bổ sung, không phải kết luận nguyên nhân cho chấm Tray. Kết quả đúng đối tượng ở [INV-20261216-009](INV-20261216-009-tray-health-flapping.md). Các thời gian health/ticket cũ là **tổng tạo client + HTTP**, chưa tách pha; không được quy toàn bộ cho backend chậm. Đợt đo Tray sau đó xác nhận riêng chi phí tạo HTTP client/TLS lớn.

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261216-008` |
| **Ngày điều tra** | `2026-12-16T12:07:57Z` (`19:07:57 +07:00`), tiếp tục kiểm chứng trong phiên |
| **Phạm vi** | Kênh quản trị nh-router `/health` → `/api/sse/ticket` → `/api/events`; không phải stream model hoặc WebSocket DSH |
| **Request / Session / Leg / Provider** | Không áp dụng: UI SSE không có model request/session/leg; không gửi request tới nhà cung cấp |
| **Runtime** | HTTP `200`, server `0.8.36`, routing `168`, catalog revision `12006`; PID quan sát `18316` |
| **Phán quyết** | `ROUTER_OR_BRIDGE_BUG` ở vòng đời kết nối FE; tác nhân của từng lần ngắt lịch sử **chưa phân định** |
| **Hành động** | Điều tra và lưu tài liệu; chưa sửa production source, cấu hình, DB hay restart tiến trình |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Có lỗi tái lập được trong cơ chế phục hồi FE: bước đọc health, xin ticket và chờ SSE ban đầu đều không có thời hạn ở tầng ứng dụng. Nếu một bước chỉ pending và chưa phát lỗi, vòng retry không chạy. Sau khi nhận `connected`, một stream im lặng nhưng chưa phát `error` cũng giữ trạng thái LIVE vô hạn. Probe dùng chính source FE, mock network và đồng hồ giả đã xác nhận các trạng thái này ở mốc 120 giây; đối chứng phát `error` thì reconnect thành công sau 1 giây.

Các lần khởi động lại server là nguồn gián đoạn có bằng chứng: DB ghi **5 startup trong ngày 16/12**, lần gần nhất `17:15:00.717 +07:00` chạy `0.8.36`. Không có shutdown tương ứng trong kết quả lưu giữ. Không thể từ đó khẳng định process crash: các version tăng liên tiếp phù hợp với triển khai thủ công, nhưng log không ghi ai khởi động/dừng. Không có timestamp của badge FE để ghép từng lần người dùng thấy mất kết nối với startup.

Server không mất kết nối liên tục trong cửa sổ đo: 8/8 health trả `200`; SSE mở liên tục 40 giây, nhận `connected`, keepalive và 9 `request_logged`. Tổng thời gian tạo client + HTTP cho health dao động **9,6–5.119,9 ms**, ticket mất **4.908,3 ms**. Phép đo này chưa tách thời gian khởi tạo HTTP client nên không chứng minh backend xử lý chậm; xem đối chứng tách pha tại hồ sơ Tray.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Chạy từ `D:\Code\nh-router`. Mọi truy vấn DB trong phiên dùng `?mode=ro`, `uri=True`; chỉ chọn metadata và lỗi đã redaction. Không đọc/giải mã secret, không đổi catalog.

```python
import sqlite3

with sqlite3.connect('file:D:/Code/nh-router/data/nh_router.db?mode=ro', uri=True) as conn:
    print(conn.execute('''
        SELECT ts_utc, event_code, message_redacted
        FROM system_events
        WHERE event_code IN ('NH_SYS_STARTUP', 'NH_SYS_SHUTDOWN')
        ORDER BY id DESC LIMIT 20
    ''').fetchall())
    print(conn.execute('''
        SELECT event_code, message_redacted,
               json_extract(context_json, '$.path'), COUNT(*), MIN(ts_utc), MAX(ts_utc)
        FROM diagnostic_events
        WHERE event_code IN ('NH_HTTP_CTRL_REJECTED', 'NH_HTTP_SSE_REJECTED')
          AND json_extract(context_json, '$.path') IN ('/api/sse/ticket', '/api/events')
        GROUP BY event_code, message_redacted, json_extract(context_json, '$.path')
    ''').fetchall())
```

Đối chiếu source tại [client.ts](../../../ui/src/api/client.ts#L97) và [main.ts](../../../ui/src/main.ts#L168). Các script probe tạm của phiên ở `%LOCALAPPDATA%\Temp\nh-fe-investigation-20261216.py`, `nh-fe-state-probe-20261216.cjs` và `nh-fe-browser-probe-20261216.py`; đây là artifact tạm, không phải phụ thuộc của dự án. Cách tái hiện độc lập:

1. Transpile nguyên `ui/src/api/client.ts` bằng TypeScript có sẵn; chạy trong Node VM với `fetch`, `EventSource`, `Date.now`, `setTimeout` giả. Không thay production source.
2. Cho `fetch('/api/sse/ticket')` trả Promise không settle; tiến đồng hồ 120.000 ms: chỉ 1 fetch, 0 EventSource, không callback trạng thái hoặc timer retry.
3. Cho ticket trả 200 rồi EventSource không phát `connected/error`; tiến 120.000 ms: 1 fetch, 1 EventSource, không callback trạng thái hoặc timer retry.
4. Cho EventSource phát `connected`, rồi không có event/error trong 120.000 ms: trạng thái cuối vẫn `connected`, không timer kiểm tra sống.
5. Đối chứng: phát `connected`, phát `error`, tiến 1.000 ms, phát `connected` ở instance mới: 2 ticket, 2 EventSource, `connected → reconnecting → connected`.

Kiểm chứng hợp đồng backend hiện tại:

```powershell
python.exe -m pytest -q tests/atoms/test_L4b_http_health_sse.py tests/atoms/test_L3_sse_event_hub.py
python.exe -m pytest -q tests/test_design_spec.py
```

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1. Chuỗi 8 health độc lập cùng kênh UI

| UTC (`2026-12-16`) | Giờ `+07:00` | HTTP | Tổng client + HTTP (ms) | `active_streams` |
|---|---|---:|---:|---:|
| `12:08:00.480` | `19:08:00.480` | 200 | 5119,9 | 3 |
| `12:08:09.602` | `19:08:09.602` | 200 | 22,8 | 3 |
| `12:08:13.635` | `19:08:13.635` | 200 | 12,0 | 3 |
| `12:08:17.649` | `19:08:17.649` | 200 | 53,1 | 5 |
| `12:08:21.717` | `19:08:21.717` | 200 | 2667,7 | 10 |
| `12:08:28.387` | `19:08:28.387` | 200 | 9,6 | 10 |
| `12:08:32.418` | `19:08:32.418` | 200 | 445,7 | 9 |
| `12:08:36.876` | `19:08:36.876` | 200 | 565,8 | 7 |

Mốc bảng là lúc bắt đầu request. `active_streams` là stream proxy/model do backend đếm, **không phải số subscriber SSE của FE**. Chưa chứng minh quan hệ nhân quả giữa cột này với độ trễ; ngay mức 10 cũng có health 9,6 ms.

Probe SSE chạy đồng thời: ticket HTTP200 sau 4.908,3 ms; `connected` ở giây 4,911; `: keep-alive` ở 14,927; 9 `request_logged` ở các mốc 19,511; 24,580; 31,029; 31,346; 34,005; 37,019; 37,477; 37,479; 37,660. Tổng khoảng 41.875 byte dòng SSE. Probe tự đóng sau 40 giây stream bằng giới hạn của script, **không phải server tự ngắt**. Kết nối dùng `HTTP/1.1`.

IR-02 được áp dụng theo chuỗi kết nối UI và 8 health cùng runtime; các phép đo `cached_tokens`, `prefix_hash`, `provider_request_id` theo session/leg không áp dụng cho endpoint quản trị này.

### 3.2. Startup thực tế

| UTC (`2026-12-16`) | Giờ `+07:00` | Version |
|---|---|---|
| `00:43:51.415` | `07:43:51.415` | 0.8.31 |
| `02:20:03.496` | `09:20:03.496` | 0.8.32 |
| `06:10:34.178` | `13:10:34.178` | 0.8.34 |
| `06:56:27.501` | `13:56:27.501` | 0.8.35 |
| `10:15:00.717` | `17:15:00.717` | 0.8.36 |

PID `18316` được Windows ghi tạo lúc `17:14:52 +07:00`, khớp startup cuối. Không có mẫu ghi nhận restart trong cửa sổ probe 19:08.

### 3.3. Lỗi xác thực và stack trace

- Toàn bộ DB còn lưu 2 `NH_HTTP_SSE_REJECTED` với `Missing, expired, or used SSE ticket`, đều ngày 07/12: `13:40:45.796Z` và `13:49:11.212Z` (`20:40:45.796`, `20:49:11.212 +07:00`). Không có bằng chứng ticket bị từ chối lặp hôm điều tra.
- `/api/sse/ticket` có 605 từ chối CSRF lịch sử, kết thúc `2026-12-07T14:57:07.819Z` (`21:57:07.819 +07:00`); 78 từ chối loopback kết thúc `2026-11-24T12:21:21.374Z` (`19:21:21.374 +07:00`). Không lấy các lỗi cũ này để giải thích hiện tượng hôm nay.
- Hai log text còn lưu có 142 dòng `Exception in ASGI application`; 138 terminal `DownstreamDisconnected` và 2 `ConnectionResetError` đếm riêng. Stack đã đọc đi qua `http_proxy`, `http_singleflight`, `http_proxy_wait`, không phải `http_health_sse` hay `sse_event_hub`. Không suy hai lỗi reset là của socket FE: log không chứa liên kết socket/path đủ rõ.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

| Vị trí | Cơ chế và tác động |
|---|---|
| [main.ts:168](../../../ui/src/main.ts#L168) | `_init()` chờ `/health` ở dòng 175 rồi mới gọi `_connectSse()` ở dòng 180; request pending ngăn khởi động SSE |
| [client.ts:36](../../../ui/src/api/client.ts#L36) | `apiGet()` chỉ nhận signal nếu caller truyền; `_init()` không truyền signal |
| [client.ts:56](../../../ui/src/api/client.ts#L56) | `sendJson()` không có signal/timeout; ticket pending không vào `catch` để retry |
| [client.ts:109](../../../ui/src/api/client.ts#L109) | Timer 15 giây chuyển `lost` chỉ được tạo trong `scheduleReconnect()`; không phải deadline độc lập cho mọi trạng thái connect |
| [client.ts:130](../../../ui/src/api/client.ts#L130) | Sau ticket, tạo EventSource nhưng không có deadline chờ event đầu tiên hoặc kiểm tra sống; chỉ `onerror` bắt đầu retry |
| [client.ts:136](../../../ui/src/api/client.ts#L136) | Mỗi event hợp lệ reset attempts/disconnectedSince và đánh `connected`; sau đó im lặng không có timer kiểm tra |
| [sse_event_hub:98](../../../app/atoms/L3_protocol_bridge/sse_event_hub/atom.py#L98) | Hub phát `connected` ngay và comment keepalive mỗi 10 giây khi không có business event; comment không tới listener EventSource JS |
| [principal_auth:188](../../../app/atoms/L0_foundation/principal_auth/atom.py#L188) | Ticket TTL30s dùng một lần tại bước mở stream; đã consume thì ticket không đóng stream ở giây30 |
| [http_health_sse:63](../../../app/atoms/L4b_http/http_health_sse/atom.py#L63) | Xác thực ticket trước stream, header `no-cache` và `X-Accel-Buffering: no`; không có vòng cắt stream định kỳ |
| [main.py:346](../../../app/main.py#L346) | Shutdown có gọi `sse_hub.close()`; dừng process cũng làm socket hiện hữu mất. Khởi động mới không nối lại socket cũ |

Backoff hiệu lực khi có lỗi là 1, 2, 4 rồi **8 giây**; biểu thức có `Math.min(10000, ...)` nhưng exponent cap3 nên không đạt 10 giây. Source không thấy cơ chế chia sẻ EventSource giữa các tab. HTTP/1.1 có thể thiếu slot nếu mở nhiều tab, nhưng phải dùng kết quả browser probe trước khi gán đó là nguyên nhân thực tế.

IR-03: SSE ở đây là event quản trị, không qua `StreamEmitter`, tap/replay, `PreCommitSseShield` hoặc `StreamWireObserver` của stream model. Không thay đổi hoặc cần chạy ma trận `tap_mode` cho lỗi vòng đời FE này.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| Có nhiều ASGI traceback nên server FE crash liên tục | Các stack đã truy là proxy-client cancellation; process vẫn phục vụ health và UI SSE |
| Ticket TTL30s làm SSE ngắt mỗi30s | TTL chỉ kiểm khi consume lúc mở; probe giữ stream hơn30s vẫn nhận log |
| FE có timer15s nên mọi trạng thái treo đều tự chuyển mất kết nối | Timer này chỉ chạy sau khi nhận lỗi; pending trước lỗi không kích hoạt |
| Không có business event nghĩa là đường truyền đã chết | Server có thể chỉ phát comment keepalive; EventSource JS không nhận comment |
| 5startup chứng minh server crash5lần | Có 5lần khởi động, chưa có nguyên nhân dừng và không ghép được timestamp badge FE |
| Tổng health2,7–5,1s chứng minh backend chậm tương ứng | Phép đo gồm cả khởi tạo client; phải tách pha trước khi quy nguồn độ trễ |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Phán quyết bổ sung về FE:** `ROUTER_OR_BRIDGE_BUG` cho thiếu deadline/kiểm tra sống và báo trạng thái ở FE. Probe logic tái hiện được thiếu phục hồi nhưng không giải thích indicator System Tray mà người dùng đã xác nhận. Runtime có nhiều startup; số đo tổng client + HTTP chưa phân định backend latency. Kết luận Tray được ghi riêng trong hồ sơ009.

**Khuyến nghị làm ngay:** sửa [client.ts](../../../ui/src/api/client.ts) và [main.ts](../../../ui/src/main.ts) để kết nối SSE độc lập với lần đọc health; giới hạn thời gian xin ticket/chờ kết nối ban đầu; hủy request pending và instance cũ khi đóng/retry. Bổ sung test cho pending health, pending ticket, EventSource không event/error và recovery sau gián đoạn. Nếu bổ sung kiểm tra sống sau khi đã mở, cần event heartbeat JS đọc được hoặc phép kiểm tra độc lập: không lấy tuổi của `request_logged` làm bằng chứng mất kết nối. Ghi thời điểm chuyển trạng thái, giai đoạn lỗi và số lần retry để ghép với startup. Cache-Safe: không đổi prompt, key, leg hay Error Script; tap/replay model không bị ảnh hưởng.

**Tùy chọn tối ưu:** nếu browser probe xác nhận nhiều tab chiếm slot, chia sẻ một kết nối giữa các tab hoặc dùng HTTP/2 ở tầng phục vụ phù hợp; không tăng TTL ticket để che tình trạng request bị xếp hàng. Đo thời gian event loop/thread pool/I/O quanh các mẫu health chậm trước khi chọn tối ưu backend. Tất cả nằm ngoài payload model, Cache-Safe và không phân biệt tap/replay.

**Giữ nguyên theo thiết kế:** ticket một lần, CSRF/loopback guard, keepalive transport, giới hạn tài nguyên và cache identity của model. Không thêm retry/chuyển tuyến upstream để xử lý một lỗi giao diện; Error Script tiếp tục là nguồn quyết định routing. Phân biệt gián đoạn khi triển khai/restart với crash để tránh restart thêm khi chưa cần.

Phiên chỉ chạy probe metadata/read-only và ghi Markdown; chưa triển khai các khuyến nghị, không bump version hay rebuild Web. Hướng dẫn Modern Web Guidance đã được tìm với hai truy vấn SSE; catalog không có guide phù hợp nên không lấy guide khác làm căn cứ.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Mở bugfix FE nếu pending health/ticket/open vượt deadline vẫn không retry, hoặc badge LIVE không được kiểm tra sau gián đoạn im lặng.
- Khi tái diễn, ghép timestamp FE với PID/startup, health độc lập và trạng thái pending của ticket/events. Nếu health ngoài browser vẫn nhanh trong lúc tab bị treo, kiểm tra slot HTTP trước khi restart backend.
- Nếu chỉ comment keepalive xuất hiện khi nhàn rỗi, không coi đó là lỗi và không reconnect hàng loạt.
- Không kéo dài điều tra bằng request model trả phí hoặc thay đổi live; cần bằng chứng riêng trước khi chuyển sang tối ưu sâu backend.

## 8. Chưa làm / Chưa verify

- Không có network trace, URL/origin, số tab và timestamp từ đúng tab người dùng từng thấy mất kết nối; chưa ghép được từng lần lịch sử.
- Tổng health5,1s gồm chi phí tạo client chưa tách ở phép đo này; CPU tích lũy hoặc `active_streams` không đủ để quy kết event loop bị block. Phép đo Tray sau đó xác nhận chi phí client/TLS lớn, không hồi suy được phần backend trong từng mẫu cũ.
- Chưa tái hiện sleep/resume Windows, tab bị discard/freeze, proxy/Tailscale hoặc đường LAN của người dùng.
- Không gọi model để test; không sửa source, ticket guard, restart server, rollout hay build bundle.
- Probe đồng hồ giả chứng minh logic khi Promise/EventSource pending, không đo TCP timeout thực của browser hoặc chứng minh sự kiện pending đã xảy ra ở tab người dùng.
- Probe Chromium headless đã đi tới bước health sau khi chờ 6 SSE mở, nhưng kết thúc lỗi `Page.evaluate: TimeoutError: signal timed out` ở fetch health (giới hạn10s). Script không xuất kết quả trung gian; browser được đóng trong `finally`. Vì thiếu đối chứng health cùng thời điểm ngoài pool và biên nhận đầy đủ, chưa dùng phép thử này để kết luận cạn slot hoặc giải thích tab người dùng; không mở lại/tác động browser đang dùng.

## 9. Kiểm chứng ngoại tuyến

- Backend SSE/ticket/hub hiện hữu: **12 passed in 11,97s**.
- Node VM đọc và transpile source thật: bốn trường hợp ở §2 cho kết quả đúng mô tả; không mở network hoặc sửa source.
- Reviewer độc lập kiểm thêm pending health qua thân `_init()` trích bằng TypeScript AST: `healthCalls=1`, `connectCalls=0`. Pending ticket ở lần retry sau error tới `lost` ở giây15 rồi không còn timer hoặc lượt thử nào sau120s. Tổng reviewer chạy6ca trạng thái và8assertion consumer, in-memory, không sửa file.
- Guard tài liệu/chỉ mục/version: **15 passed in 2,42s**. `git diff --check` cho bốn tài liệu của phiên không báo lỗi.
- Chromium6SSE: **không đạt phép đo hoàn chỉnh**, lỗi timeout nêu ở §8; không diễn giải thành bằng chứng chắc chắn cạn slot.
