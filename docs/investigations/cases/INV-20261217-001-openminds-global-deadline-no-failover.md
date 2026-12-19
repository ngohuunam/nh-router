# INV-20261217-001 — OPENMINHDS-1 dùng hết deadline chung, timeout rồi dừng trước leg kế

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ / ngày điều tra** | `INV-20261217-001` / `2026-12-17`, múi giờ `Asia/Saigon` |
| **Request chính** | `req-24036942ad934d6199d473aeb5db630a`, `request_logs.id=78939`, trace `trc-24036942ad934d6199d473aeb5db630a` |
| **Thời điểm** | Bắt đầu khoảng `08:27:34.3+07:00`; kết thúc `08:37:34.399+07:00`; tổng `600077.673 ms` |
| **Session / turn** | `12df572c-9df3-4e85-8949-1b537b9afd9a` / `turn_28_27b28912` |
| **Client / tuyến** | `cli-dsh` / `tpl-dsh`; `openai → openai_responses`, stream buffered; attempt 14 `OPENMINHDS-1` / `prov-openminds` / `gpt-6.1-sol` |
| **Runtime / cấu hình** | Startup gần nhất `2026-12-17T00:10:48.045Z`: `0.8.38`; request dùng routing snapshot `206`, commit lúc `08:10:18.529+07:00` |
| **Kết quả** | `504`, `timeout`, attempt action `stop`; `NH_REQUEST_DEADLINE_EXHAUSTED`, `recovery_outcome=router_deadline` |
| **Đối chiếu** | 10 trước + 9 sau cùng session có attempt trên leg; thêm 10 trước + 10 sau theo leg trên các session; cutoff `request_logs.id=79165` |
| **Phán quyết** | `EXPECTED_ROUTING_BEHAVIOR` tại chốt hết deadline; hạn chế phân bổ thời gian chỉ giữ reserve cho provider đầu; `ROUTER_OR_BRIDGE_BUG` ở nhãn Wire quy router deadline thành upstream chờ byte đầu |

## 1. Tóm tắt kết luận

`504` cuối do **router hết ngân sách chung 600 giây**, không có bằng chứng OpenMinds trả HTTP 504. Trước OpenMinds, request đã dùng khoảng `48.5–48.9 s`. `OPENMINHDS-1` được cấp `551461 ms`, gần toàn bộ thời gian còn lại; attempt kết thúc khi request đã chạy `600075 ms`, `deadline_remaining_ms=0`. Chưa có nội dung được commit cho client; còn lượt gửi (`12/24`), nhưng không còn thời gian để gửi tiếp.

Snapshot 206 thực sự lưu `timeout = retry(1) → next_key → next_leg`. Action `stop` của attempt 14 **không do bảng timeout chọn**. Nhánh `BudgetLimit('router_deadline')` ở executor ghi trực tiếp `stop` rồi trả lỗi, trước khi đi qua classifier và `step_error_script`. Chốt hết ngân sách không thể được khắc phục bằng thêm retry/next_leg vào bảng.

Lý do không chuyển sớm: reserve 60 giây chỉ bảo vệ **provider đầu tiên**, `prov-pirouter`. Sau khi sang XING, KEYRUO rồi OpenMinds, `provider_reserve_ms=0`; không có provider/leg cap riêng. Vì vậy một provider ở giữa dây có thể dùng hết toàn bộ ngân sách còn lại dù phía sau vẫn có leg trong cấu hình. Đây là giới hạn cơ chế hiện hành; dừng ở 600 giây khớp hợp đồng không gia hạn deadline. Muốn nhiều cơ hội dự phòng cần phân bổ thời gian trước mốc đó và thể hiện rõ chính sách xử lý lỗi trong Error Script.

## 2. Lệnh tái hiện & truy vấn kiểm chứng

Chỉ đọc log, không gọi inference:

```powershell
python.exe -m app.cli --json logs show req-24036942ad934d6199d473aeb5db630a
python.exe -m app.cli --json logs trace req-24036942ad934d6199d473aeb5db630a --compact
python.exe -m app.cli --json logs diagnostics --request-id req-24036942ad934d6199d473aeb5db630a --min-severity INFO --limit 200
python.exe -m app.cli --json client continuity get cli-dsh
```

SQLite mở bằng `sqlite3.connect('file:' + str(get_settings().db_path).replace('\\', '/') + '?mode=ro', uri=True)`; DB `D:\Code\nh-router\data\nh_router.db`. Không giải mã credential. Join attempt qua `request_attempts.request_log_id=78939`, không qua `request_id` (bảng attempt không có cột đó). Một truy vấn ban đầu dùng nhầm cột này đã báo `sqlite3.OperationalError: no such column: request_id`; đã sửa truy vấn join, không sửa DB.

Các truy vấn quyết định:

```sql
SELECT * FROM request_logs WHERE id=78939;
SELECT * FROM request_attempts WHERE request_log_id=78939 ORDER BY attempt_no;
SELECT ts_utc,event_code,context_json FROM diagnostic_events
 WHERE request_id='req-24036942ad934d6199d473aeb5db630a' ORDER BY id;
SELECT snapshot_json FROM routing_versions WHERE version=206;
```

Đối chiếu centered target dùng hai truy vấn `id < 78939 ORDER BY id DESC LIMIT 10` và `id > 78939 ORDER BY id ASC LIMIT 10`, cùng điều kiện session, thêm `EXISTS` attempt `leg_id='OPENMINHDS-1'` cho giao session/leg. Dùng tỷ lệ `cached_tokens / input_tokens`, không cộng cached vào mẫu số.

## 3. Số liệu thực đo & chuỗi lân cận

### 3.1 Timeline và số lần gửi

| Attempt | Leg | Kết quả / hành động | Thời gian |
|---|---|---|---:|
| 1, 3 | PIROUTER-1, PIROUTER-2 | 429; mỗi lần ghi retry, sau đó cổng chặn key | `3.822 s`, `3.588 s` |
| 2, 4 | PIROUTER-1, PIROUTER-2 | `gate_blocked`; không gửi | `0 s` |
| 5–10 | XING-8 | Sáu 503: retry, retry, next_key, retry, retry, next_leg; cuối chạm `max_attempts_per_leg` | `3.247–8.077 s` mỗi lần |
| 11–13 | KEYRUO-1 | Ba 503: retry, retry, next_leg | `2.574–2.710 s` mỗi lần |
| 14 | OPENMINHDS-1 | Router deadline → 504/timeout/stop | Log `551.461 s` |

`#14` là thứ tự trace gồm cả hai gate, không phải 14 lần gửi. Diagnostics xác nhận `dispatch_count=12`, `same_pair_retry_count=6`, `route_change_count=5`. Latency của trace BudgetLimit được ghi bằng `attempt_budget * 1000`, nên `551.461 s` là quỹ attempt đã cấp; không dùng nó như phép đo socket độc lập.

| Mốc | Thời gian tương đối / số đo |
|---|---|
| Bắt đầu deadline | `request_elapsed_ms=18`, còn `599982 ms` |
| PIROUTER-1 / PIROUTER-2 | Reserve `60000 ms`; quỹ attempt lần lượt `539884` và `535465 ms` |
| Chuyển sang XING-8 | `9402 ms`; reserve `0`, còn `590598 ms` |
| Chuyển sang KEYRUO-1 | `39914 ms`; reserve `0`, còn `560086 ms` |
| Chuyển sang OpenMinds | `48879 ms`; reserve `0`, còn `551121 ms`; quỹ lúc bắt đầu attempt `551461 ms` |
| Semantic upstream đầu tiên được giữ | `first_observed_semantic_ms=57925`, sau khi đã vào OpenMinds |
| Kết thúc | `600075 ms`, còn `0 ms`, `cancellation_source=router_deadline` |
| Trạng thái downstream | `semantic_committed=false`, `tool_committed=false`, `completed=false`, `downstream_commit_ms=null`, không phát hiện disconnect |
| Heartbeat | 38 lần, headers đầu `15023 ms`; không gia hạn first/hard deadline |

`first_upstream_byte_ms=4346` và `first_upstream_headers_ms=4063` là số đo toàn request, có từ các attempt trước; không gán chúng riêng cho OpenMinds. Bằng chứng có semantic ở `57925 ms` đủ bác kết luận cả request vẫn chưa có byte upstream. Raw timeline SSE của attempt 14 không được giữ khi bị hủy nên không biết event cuối và khoảng im lặng cuối của OpenMinds.

### 3.2 Cùng session và cùng leg

Prefix A = `a1d3267937991d80398bf28535da4e2e`; prefix B = `2675ae84d6e52731b0ecd10ca560ac51`. Bảng dùng usage và provider request ID của attempt OpenMinds; dấu `—` là không có usage/ID. Các request lỗi được leg khác xử lý tiếp có usage OpenMinds N/A.

| RL | Giờ kết thúc +07 | HTTP cuối / HTTP OpenMinds | Input / cached trên OpenMinds | Hit | Prefix | Tổng / OpenMinds (s) | Provider request ID OpenMinds |
|---:|---|---|---:|---:|---|---:|---|
| 78347 | 08:05:12 | 200 / 200 | 66467 / 55290 | 83.18% | A | 32.812 / 14.485 | `5b65032c-2374-4765-a77e-647c6021ff06` |
| 78363 | 08:05:51 | 200 / 200 | 99302 / 54525 | 54.91% | A | 35.299 / 15.570 | `b2e1bf09-db97-407f-af8d-f697bb6ccff8` |
| 78375 | 08:06:32 | 200 / 200 | 103168 / 99299 | 96.25% | A | 41.214 / 20.444 | `953854ce-5ab2-4bcd-9fdf-5735b1b90143` |
| 78393 | 08:07:31 | 200 / 200 | 114231 / 103165 | 90.31% | A | 51.119 / 18.662 | `3e609ad7-cb94-4911-a2e7-a27920fe3664` |
| 78407 | 08:08:46 | 200 / 200 | 133830 / 105756 | 79.02% | A | 73.278 / 34.939 | `f69ee03c-7868-47be-9f8c-1ff8956904d7` |
| 78437 | 08:10:25 | 200 / 200 | 149330 / 99299 | 66.50% | A | 89.915 / 30.385 | `e694ae86-e81d-46ec-9810-95871a006298` |
| 78552 | 08:15:23 | 200 / 200 | 188701 / 99299 | 52.62% | A | 43.088 / 13.490 | `a28fc870-d6a2-4d86-b42a-d62eee343e44` |
| 78576 | 08:16:40 | 200 / 200 | 200692 / 162039 | 80.74% | A | 52.686 / 22.936 | `d3253fe5-d9ac-4b21-8ad5-dcb7aaf0b681` |
| 78654 | 08:20:22 | 200 / 200 | 213772 / 172057 | 80.49% | A | 46.595 / 13.380 | `6b7709eb-137b-4f41-a613-465a8aa63b8b` |
| 78776 | 08:27:01 | 200 / 200 | 220356 / 177934 | 80.75% | A | 130.425 / 11.339 | `f87ad552-3802-48d0-99ec-53d6d7188b02` |
| **78939** | **08:37:34** | **504 / router 504** | **—** | **N/A** | **A** | **600.078 / 551.461 (quỹ)** | **—** |
| 78968 | 08:40:17 | 200 / 200 | 223681 / 179016 | 80.03% | A | 142.304 / 87.068 | `31b9e65c-0d79-457f-a41d-74f8bb756ac6` |
| 78988 | 08:41:33 | 200 / 200 | 64046 / 37248 | 58.16% | B | 48.857 / 21.816 | `84cd2481-5be0-44fc-b6d4-f56006199839` |
| 79000 | 08:42:28 | 200 / 200 | 72891 / 59016 | 80.96% | B | 47.345 / 18.933 | `25a6170b-19b8-4dc7-ab14-c4c75e680c41` |
| 79013 | 08:43:16 | 200 / 200 | 73980 / 58704 | 79.35% | B | 45.357 / 18.328 | `8896990e-1b19-4c42-8c8b-10611a7188f4` |
| 79032 | 08:45:29 | 400 / 503,502 ×6 | — | N/A | B | 130.443 / 1.643–2.428 mỗi lần | `1a1cc0fd-4ea2-4a5f-aaa6-b5f290333e08`, `99367385-e878-4d97-acd5-0443dd2e3031`; bốn lần còn lại rỗng |
| 79121 | 08:56:33 | 200 CFLAI / 503 ×6 | — | N/A | B | 52.997 / 1.572–4.671 mỗi lần | Đầu `ac58648c-2aa2-45c5-a768-a055c1bbf001`, cuối `9799da6e-193c-4099-974d-2fd295a5cf00` |
| 79141 | 08:58:27 | 200 CFLAI / 503 ×6 | — | N/A | B | 82.487 / 1.812–4.176 mỗi lần | Đầu `57a282e3-7b93-4261-8f65-5602eddd1b9a`, cuối `6496e3c6-de16-4879-a498-a40cf96747ef` |
| 79155 | 09:00:01 | 200 CFLAI / 503 ×6 | — | N/A | B | 89.675 / 1.845–3.990 mỗi lần | Đầu `c00b2f16-0318-4c92-9fcd-da26b186deec`, cuối `409ab767-c083-4c9b-b9f1-f52863f1a734` |
| 79163 | 09:01:14 | 200 CFLAI / 503 ×6 | — | N/A | B | 69.459 / 2.023–3.000 mỗi lần | Đầu `290962b5-a792-4942-82aa-d53291ebe90f`, cuối `1629be08-e067-4221-9720-c5a04e4034b5` |

Ở cutoff chỉ có 9 request sau trong giao session/leg, đã lấy tất cả. Mười request theo leg ngay trước target (RL78917–78937) và mười sau (RL78945–78963) đều hoàn tất 200, attempt `12.428–75.351 s`, hit `0–99.68%`; chúng thuộc nhiều session/prefix nên không dùng biến thiên cache giữa chúng để quy nguyên nhân target. Mười request ngay trước cùng session (gồm cả PIROUTER) cũng hoàn tất 200. Request ngay sau target cùng prefix A hoàn tất OpenMinds, không chứng minh credential bị hỏng. Target không có usage: cache là N/A, không phải miss 100%.

## 4. Truy vết mã nguồn & cơ chế

### 4.1 Cấu hình lịch sử và giới hạn hiệu lực

`routing_versions[206].snapshot_json.leg_states['OPENMINHDS-1']` lưu preset custom, nhóm `timeout=[retry(times=1), next_key, next_leg]`; không có leg override khác. Custom rule `cr-mxog9bfj-1` chỉ khớp status 502 + `Upstream request failed`, không phải nguyên nhân chốt 504 này.

Client có override `enabled=true`, `client_idle_timeout_s=900`, `heartbeat_s=15`, `stream.mode=buffered`. Projection CLI hiện hành: first/header/idle/hard cùng `600 s`, reserve `60 s`, max dispatch `24`, provider/leg cap không đặt. Đây là projection cục bộ, không tự chứng minh mọi biến môi trường runtime lịch sử; log bắt đầu/kết thúc và reserve của request xác nhận các số hiệu lực quyết định 600/60. Provider/leg cap vô hạn còn được củng cố bằng `attempt_budget_ms=551461` và source.

Trong [continuity_policy](../../../app/atoms/L2_domain/continuity_policy/atom.py#L36), `cap(provider, leg)` là min cap provider và leg, thiếu thì `math.inf`. [resolve_policy](../../../app/atoms/L2_domain/continuity_policy/atom.py#L129) kẹp client trong `responses_replay_clients` vào hard cap 600 và mặc định reserve 60, kể cả request vào là Chat; không cần giả định request này đã dùng Responses replay.

### 4.2 Reserve chỉ dành cho domain đầu

[RequestBudget.skip](../../../app/atoms/L2_domain/session_continuity/atom.py#L90) gán `self.domain = provider` một lần. [RequestBudget.begin](../../../app/atoms/L2_domain/session_continuity/atom.py#L100) có dòng quyết định:

```python
self.attempt_end = self.attempt_start + self.policy.cap(provider, leg)
self.reserve = self.policy.independent_provider_reserve_s if backup and provider == self.domain else 0
if self.reserve:
    self.attempt_end = min(self.attempt_end, self.primary_end(provider, leg, True))
```

Domain đầu là PIROUTER, không cập nhật khi XING/KEYRUO/OpenMinds được gửi. Dù `has_backup` trả true cho phía sau OpenMinds, điều kiện `provider == self.domain` vẫn sai. Không có cap riêng nên `attempt_remaining()` lấy gần toàn bộ `remaining()`; 60 giây không phải quỹ mới cho mỗi lần đổi provider.

Snapshot 206 có thứ tự relay `PIROUTER-1 → PIROUTER-2 → XING-8 → KEYRUO-1 → OPENMINHDS-1 → DUDU-1 → JARVIS-1 → CFLAI-1`, rồi các dây/leg khác. Có cấu hình leg phía sau không bảo đảm mọi leg đều qua gate/issuer tại thời điểm gửi; target chưa duyệt chúng sau deadline nên không kết luận leg nào chắc chắn cứu được.

### 4.3 Chốt thời gian đứng trước bảng lỗi

[RouteGuard.attempt](../../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L159) dùng `asyncio.timeout(b.attempt_remaining())`, khi timer hết thì nâng `BudgetLimit()`. [executor](../../../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L217) xử lý riêng:

```python
except BudgetLimit as exc:
    # Nếu đã gửi nhưng chưa có trace, ghi 504/timeout.
    _trace(..., 'next_leg' if guard.budget.remaining() else 'stop', ...)
```

Đoạn trên trích phần hành động, không phải bản sao nguyên hàm. [RouteGuard.limited](../../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L182) đánh dấu deadline khi `remaining() <= 0` và trả lỗi 504; chỉ khi còn thời gian mới trả `None` cho executor đi leg kế. Nhánh này không gọi [handle_attempt_failure](../../../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L167) và không chạy `step_error_script`. Timeout cục bộ trước deadline cũng đang ghi `next_leg` trực tiếp; không thể tuyên bố đặt cap riêng sẽ tự thực thi chuỗi `retry → next_key` của bảng timeout.

### 4.4 Buffered, hai mode và nhãn Wire

[stream_buffered_recovery](../../../app/atoms/L3_protocol_bridge/stream_buffered_recovery/atom.py#L39) gọi `observe_semantic` khi giữ các frame đã dịch. [observe_semantic](../../../app/atoms/L3_protocol_bridge/stream_progress/atom.py#L132) chỉ ghi thời điểm quan sát; không gọi `budget.semantic()` để giả có nội dung downstream. Deadline trước commit vẫn chạy đến 600 giây dù model đã phát nội dung trong buffer. Heartbeat cũng không gia hạn deadline.

Khi attempt đang consume bị hủy, trace tạm của stream chưa được append; nhánh timeout dựng trace thay thế không có response headers/stream wire summary. Wire cuối có `upstream_req.skipped=true`, `upstream_res.stream_started=false`, rồi [classify_error_stage](../../../app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py#L77) chọn `upstream_timeout_pre_byte`, nhãn `Upstream Timeout (chờ byte đầu)`. Đó là thiếu/sai telemetry khi quy router deadline thành lỗi upstream; `NH_REQUEST_DEADLINE_EXHAUSTED` và semantic quan sát lúc 57.925 giây là bằng chứng mạnh hơn. Không dùng `wire.ok=true` để kết luận stream đã hoàn tất.

## 5. Nhận định SAI → Sự thật ĐÚNG

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| OpenMinds trả HTTP 504 sau 9,2 phút | Router chạm deadline chung; không có response HTTP 504 từ vendor được ghi nhận |
| Bảng timeout đang cấu hình stop | Snapshot 206 là retry(1), next_key, next_leg; BudgetLimit ghi stop trước bảng |
| Chỉ hết 12/24 lượt thì còn được đổi leg | Còn lượt gửi nhưng thời gian bằng 0, nên không được gửi tiếp |
| Reserve 60 giây luôn để dành cho leg tiếp theo | Source chỉ trừ reserve khi provider hiện tại bằng domain đầu; OpenMinds reserve=0 |
| Có heartbeat/nội dung trong buffer thì deadline được reset | Heartbeat chỉ giữ kết nối; buffered chưa commit không giải phóng first-content deadline |
| Wire ghi chờ byte đầu chứng minh upstream không gửi gì | Đã quan sát semantic ở 57.925 giây; trace stream bị mất khi cancellation |
| Target cache 0/0 chứng minh hỏng cache/key | Thiếu usage nên N/A; request kế cùng session/prefix/leg trả 200 và hit80.03% |

## 6. Phán quyết, khuyến nghị & hành động

**Làm ngay trong vận hành:** nhận diện ca này bằng `recovery_outcome=router_deadline` và ngân sách còn lại, phân biệt với timeout socket/vendor. Không cần thêm retry vào bảng đã có sẵn. Việc dừng khi remaining=0 là `EXPECTED_ROUTING_BEHAVIOR`. Chưa có bằng chứng nội bộ vendor để giải thích tại sao riêng attempt đó không hoàn tất trong 551 giây; cần timestamp/request ID phía vendor nếu muốn chốt nguyên nhân upstream. Target không có provider request ID nên chưa gửi yêu cầu kiểm tra vendor.

**Tùy chọn tối ưu thiết kế:** phân bổ thời gian hữu hạn cho mỗi giai đoạn khi phía sau còn tuyến hợp lệ, rồi đưa lỗi timeout cục bộ qua Error Script đã lưu, bảo toàn same-pair retry trước đổi key/leg và trần chung. Provider/leg cap hiện có giúp cắt sớm ở cả tap/replay nhưng executor hiện chuyển leg trực tiếp trên BudgetLimit; đó chỉ là công cụ giới hạn thời gian, chưa đáp ứng đầy đủ chính sách trong bảng. Chọn cap phải đối chiếu phân bố completion của workload thật; không áp một con số từ 19 neighbor để tránh cắt câu trả lời hợp lệ. Giảm cap không sửa prefix trực tiếp nhưng tăng failover có thể làm giảm cache/đổi issuer, phải giữ gate và kiểm replay.

**Giữ nguyên theo thiết kế:** không gia hạn 600 giây bằng heartbeat hoặc mỗi lần đổi leg; không công bố dữ liệu attempt buffered thất bại; không xoay/phạt key sau một lỗi này; không bỏ warning hoặc xóa history để cứu request. Các invariant này áp dụng cả tap và replay. Cần sửa riêng nhãn Wire/giữ metadata cancellation nếu triển khai bản vá, không che sự kiện deadline.

Phiên này chỉ điều tra và bổ sung Markdown. Không sửa source, Error Script, catalog/DB live, cấu hình client, Harness hay process phục vụ; không restart và không gửi inference. Working tree có nhiều thay đổi có sẵn thuộc công việc khác; không coi chúng là thay đổi của điều tra này.

## 7. Điều kiện dừng / khi nào mở lại

- Mở lỗi định tuyến nếu `deadline_remaining_ms > 0`, chưa commit, còn lượt gửi và tuyến hợp lệ, nhưng dừng không có quyết định stop/cap được giải thích.
- Mở lại phân bổ thời gian nếu provider giữa dây tiếp tục dùng toàn bộ first-content budget trong khi mục tiêu vận hành yêu cầu còn cơ hội cho leg sau.
- Mở lỗi telemetry nếu router deadline vẫn hiển thị upstream chờ byte đầu dù có semantic buffered; ca này đã đủ bằng chứng cho sai nhãn, chưa sửa.
- Không tiếp tục truy cập DB nếu không mở được read-only/có lỗi corruption; không tự gọi provider thật hoặc giải mã credential để lấp log thiếu.

## 8. Chưa làm / Chưa verify

- Không có raw SSE đầy đủ, terminal/completion, thời điểm chunk cuối, nguyên nhân queue/chậm nội bộ OpenMinds hoặc provider request ID của attempt 14. Không thể phân định model còn sinh hay socket im lặng lúc bị cắt.
- Không chứng minh mọi leg sau OpenMinds đều qua gate/issuer hoặc có thể cứu request tại thời điểm đó; chỉ xác nhận chúng có trong snapshot.
- CLI continuity là projection hiện hành; không đọc môi trường bí mật của process. Số deadline/reserve lịch sử được xác nhận bằng diagnostics thay vì suy từ CLI một mình.
- Không có receipt client để xác nhận bytes/status HTTP ngoài heartbeat; 504 là kết quả request nội bộ, không khẳng định HTTP response line downstream là 504 sau khi headers heartbeat đã gửi.
- Chưa triển khai sửa reserve nhiều provider, đưa BudgetLimit cục bộ về Error Script hoặc sửa Wire. Không đổi mặc định global timeout.

## 9. Kiểm chứng ngoại tuyến

- `python.exe -m pytest -q tests/atoms/test_L2_session_continuity.py tests/atoms/test_L3_continuity_route.py tests/integration/test_continuity_deadline.py` → **37 passed in 6.09s**.
- Probe fake clock dùng `first=hard=600`, reserve60, provider P đầu rồi Q ở giây49, `backup=True`: domain vẫn P, Q reserve0, `attempt_remaining=551`. Khớp cơ chế target; không cần chờ600giây.
- Bốn probe `httpx.MockTransport`, SQLite tạm, stream SSE synthetic: tap=False/True × không cap/cap Q=0.3s; deadline chung2s, reserve0.3s, P trả503→next_leg, Q phát semantic rồi không completion, R trảsuccess. Quan sát thực tế `_tap_passthrough` đúng cả hai mode. Không cap: 504, actions `[next_leg, stop]`, 2dispatch, outcome `router_deadline`, remaining0, semantic chưa commit, không output/sidecar. Có cap: 200, actions `[next_leg, next_leg, '']`, 3dispatch, recovered, output chỉ của R. Socket Q đóng đúng một lần, active stream slot về0; không rò frame `HELD`.
- Cả bốn assertion chức năng PASS. Lệnh probe ban đầu exit1 ở cleanup: `PermissionError: [WinError 32] The process cannot access the file because it is being used by another process` trên SQLite tạm vì connection context chưa đóng connection. Sau khi process Python thoát, đã xác minh đúng thư mục tạm `C:\Users\ngohu\AppData\Local\Temp\nh-inv-deadline-x0brdk30` rồi xóa thành công. Không che lỗi exit1 thành một test runner PASS.
- `python.exe -m pytest -q tests/test_design_spec.py` → **15 passed in 1.52s**. `git diff --check` exit 0, không báo lỗi whitespace; chỉ có cảnh báo chuyển đổi LF→CRLF trên nhiều file dirty khác. Kiểm tra link trong case không thiếu đích; case không có trailing whitespace. `INDEX.md` có hai dòng whitespace ở 71–72 thuộc nội dung có sẵn, không nằm trong phần sửa; `git diff --check` không báo chúng.
