# INV-20261213-002 — Chờ SSE quá lâu và lỗi vòng lặp khi harness thử lại

| Trường | Giá trị |
|---|---|
| Mã hồ sơ | `INV-20261213-002` |
| Ngày xảy ra / điều tra | 2026-12-13, 12:59:54.751–13:05:32.421 (+07:00) |
| Request chính | `req-0a68502b14a14b06a127d6787cf20c7e` · RL 39990 · ATT 49246–49250 · diagnostics 110450–110466 |
| Chuỗi liên quan | RL 39984, 39986 cùng lượt. Đối chứng độc lập RL 40022–40024. Mốc thống kê RL 40084 |
| Session / Turn | `session-3c143adc-9dd5-4df4-b981-d94315bd1541` / `turn_5_4be0a1a2` |
| Client / Template / Leg / Provider | `cli-dsh` / `tpl-dsh` r71 / XING-8 → XING-1 → XING-2 / `prov-xingchi-api`, `gpt-6.3-astra`, Responses VISION |
| Mã lỗi / cảnh báo | HTTP 400 ×4, WARNING recovery `recovery_unmatched_400` ×4, `499 client_disconnected`. Hai request chồng lấn nhận `400 request_loop_detected` |
| Phiên bản | `/health` lúc điều tra 0.7.16, revision routing ghi tại request là 71. Chưa xác nhận binary đúng thời điểm lỗi |
| Phán quyết | `UPSTREAM_PROXY_RELAY_DRIFT` + `CLIENT_INBOUND_ISSUE` (quan sát disconnect) + thiếu ngân sách liên leg và phân loại lỗi tuyến tại router |

## 1. Tóm tắt kết luận

Router dành 265 giây cho bốn HTTP 400 trên cùng provider. XING-2 có nội dung sau khoảng 337,6 giây. Hai lần gọi cùng lượt đã dừng trước đó vì router coi mã báo vòng lặp relay là lỗi client. Trong phiên đối chứng có bằng chứng trực tiếp harness hết thời gian chờ, tự thử lại và kết thúc lượt vì HTTP 400. Với RL 39990 đây là giả thuyết mạnh, chưa có biên nhận phía client.

## 2. Lệnh tái hiện và truy vấn kiểm chứng

Từ thư mục repo, chỉ đọc metadata và dùng DB tạm cho test.

```powershell
$rid = 'req-0a68502b14a14b06a127d6787cf20c7e'
C:\Python314\python.exe -m app.cli --json logs trace $rid
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id $rid
@'
import sqlite3
from app.config import get_settings
q = sqlite3.connect(f'file:{get_settings().db_path}?mode=ro', uri=True).execute
for r in q('''select id, timestamp-latency_ms/1000 as t0, turn_id, leg_id, status_code, latency_ms,
 cached_tokens, input_tokens, prefix_hash, provider_request_id from request_logs where id<=40084 and
 (session_id=(select session_id from request_logs where id=39990) or id in (40022,40023,40024)
 or id in (select id from request_logs where leg_id='XING-2' and id<39990 order by id desc limit 10)
 or (leg_id='XING-2' and id>39990)) order by t0'''): print(r)
for r in q('''select r.id,a.status_code,a.latency_ms,json_extract(e.context_json,'$.budget.requested_max_output')
 from request_logs r join request_attempts a on r.id=a.request_log_id join diagnostic_events e
 on e.request_log_id=r.id and e.field='inbound' where r.config_version=71 and r.template_id='tpl-dsh'
 and r.id<=40084 and r.request_type='VISION' and a.leg_id='td-2' order by a.latency_ms'''): print(r)
'@ | C:\Python314\python.exe -
C:\Python314\python.exe -m pytest -q tests/atoms/test_L4b_http_proxy_wait.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_L2_error_script_classifier.py tests/atoms/test_L3_stream_recovery_budget.py tests/atoms/test_L3_stream_live_sse.py tests/atoms/test_L3_stream_precommit_shield.py tests/integration/test_stream_recovery_contract.py
```

## 3. Số liệu thực đo và diễn biến chuỗi lân cận

`request_logs.timestamp` nằm ở cuối request. Sắp theo thời điểm bắt đầu ước tính hoặc `ts_utc` để thấy các lần gọi chồng nhau. Chênh vài ms giữa các đồng hồ.

| Giờ địa phương | Luồng | Kết quả | `provider_request_id` |
|---|---|---|---|
| 13:01:28.873 | XING-8, 94,077 s | `upstream_error` → retry | `1e07b901579c9f16bedb02f213e6aa84` |
| 13:02:34.783 | XING-8, 65,867 s | cùng key → next_leg | `b03cbcfbe589e84cc366cae1b12395b9` |
| 13:03:28.028 | XING-1, 53,199 s | `upstream_error` → retry | `86c8e37e1bc0d1775ff923c456ac93ba` |
| 13:04:20.171 | XING-1, 52,028 s | cùng key → next_leg | `16819368435497ec5821a473c4bfffd3` |
| 13:04:20.314 | XING-2 | bắt đầu upstream, còn ~34,4 s nếu giới hạn 300 s | `21c56a88454ad6b70793501c6c9299c9, 9cf3f14f-d115-4e89-9079-63544640a35b` |
| 13:04:55.479 | RL 39984 bắt đầu, XING-8 | `400 request_loop_detected` → stop sau 1,990 s | `a0a995ff169b19440d9dbd826ac71ccf` |
| 13:04:57.576 | RL 39986 bắt đầu, XING-8 | cùng lỗi → stop sau 2,017 s | `f62e53c1c2210b0e851d3b6b3675b5ad` |
| 13:05:32.387 → .421 | RL 39990, XING-2 | mở shield rồi ghi 499 sau 34 ms, tổng 337,663 s | như trên |

- Hai request chồng lấn bắt đầu ở +300,711 s và +302,791 s theo `timestamp - latency_ms/1000`. Cùng session, turn, prefix `8972c7a1a9661184bfb4f06807d5fa00`, 1 ảnh và 50.692 token ước tính. Không có bằng chứng byte-identical. RL 39990 giữ 1 ảnh qua 11 phép đo. Không có usage nên cache N/A.
- Cùng session chỉ 1 RL kết thúc ở XING-2. Theo thứ tự ghi DB có 3 trước và 9 sau. RL 39963 là nhánh khác prefix, cache 0/5.138. Sau lỗi, cùng prefix trên XING-8 có RL 40041, 40052, 40058, 40066, 40070, 40077, 40082 đều 200 ở turn khác, lần lượt 91,37%, 85,72%, 77,36%, 99,91%, 73,91%, 88,87%, 83,88%. Đây là lượt mới. Đối chiếu riêng XING-2 khác session có 10 trước (8 completed, 2 failed) và 1 sau (40024, disconnect), drift 0.
- Toàn mẫu đến RL 40084 có 7 attempt `request_loop_detected` đều `4xx/stop`, gồm 4 `cli-dsh` và 3 `cli-translate`. Trong 77 request `cli-dsh` ≥300 s có 56 mã 499, 15 mã 200, 6 mã 502. Tổng thời lượng khác thời gian im lặng.

### Bằng chứng client ở ca đối chứng

DSH đang chạy `0.3.0-rc.1`, session `session-5e068a00-f88f-4edb-9886-aa1bd70e37dd`, TEXT_TOOL, cùng template và r71. RL 40024 có bốn HTTP 400 tương tự rồi một stream bị cắt trước completion và retry trên XING-2. Event 20 lúc 13:12:27.220 ghi `pi-ai stream idle timeout after 300000ms`. Event 21–22 ghi một retry ở tầng harness. Event 23 trả `INVALID_REQUEST` HTTP 400, request `req-573b70603bb643fabbe69f9866734d20` khớp RL 40022. Event 25 kết thúc lượt lỗi lúc 13:12:32.076. RL 40023 cũng báo loop. RL 40024 mới mở shield lúc 13:12:34.154 và ghi 499 lúc 13:12:34.170. Chưa xác định tầng phát sinh từng request HTTP hay thời điểm TCP đóng. Không suy ra số lần retry của SDK từ số dòng DB.

## 4. Truy vết mã nguồn liên repo và cơ chế

- [Bridge](../../../app/atoms/L3_protocol_bridge/stream_and_response_bridge/atom.py#L146) đợi `gen.__anext__()` trước khi [HTTP proxy](../../../app/atoms/L4b_http/http_proxy/atom.py#L94) trả `ClosingStreamingResponse`. [Watcher](../../../app/atoms/L4b_http/http_proxy_wait/atom.py#L18) chỉ chạy khi `monitor` bật theo cấu hình recovery. Tại lúc kiểm tra không có provider bật buffered và môi trường CLI có 0 policy. Chưa xác minh biến môi trường process phục vụ lúc lỗi.
- [Classifier](../../../app/atoms/L2_domain/error_script_classifier/atom.py#L138) nhận `Upstream request failed` là `upstream_relay_error/5xx` nhưng `request_loop_detected` rơi vào `is_client_4xx=True`. [Xử lý attempt](../../../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L195) áp thêm [policy buffered](../../../app/atoms/L3_protocol_bridge/stream_recovery_budget/atom.py#L75) theo HTTP gốc. Cả hai HTTP 400 đều `force_stop=True` khi buffered.
- `D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py:430-445` phân tích rồi chuyển nguyên dòng khi tap, tái phát khi replay. `D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py:384-388` kiểm tra thứ tự sequence. Target replay `tap_mode=false`, `non_holdable` do text, giữ 3 frame/1.869 B, xả 4/2.553 B. Translator ghi 46 event, 37 text delta, không terminal, không usage hay cảnh báo sequence. `client_res` không xác nhận socket đã nhận. HTTP 400 xảy ra trước cả hai nhánh SSE.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| 499 chứng minh người dùng bấm dừng | Router chỉ biết downstream đã ngắt khi xử lý stream. Ca đối chứng đã hết idle timeout trước đó. |
| Ba leg là ba đường dự phòng độc lập | Cả ba cùng `prov-xingchi-api`. Hai leg đầu đã chiếm gần hết thời gian chờ. |
| Bật buffered sẽ cứu được lượt này | Mặc định 120 s, 8 MiB, 1 dispatch thêm. Với lỗi này policy dừng từ HTTP 400 đầu tiên kể cả khi tăng số lần thử. |

## 6. Phán quyết, đề xuất và hành động đã thực hiện

**Khuyến nghị làm ngay**

1. Thêm deadline trước nội dung đầu tiên dùng chung trong `http_proxy`, `stream_and_response_bridge` và `upstream_http_executor`. Đo bằng đồng hồ monotonic từ ingress, tính cả hàng đợi, DNS, connect, retry, backoff và chờ shield. Áp dụng cho live, buffered và JSON. Tách idle sau khi có nội dung và hard deadline. Dùng profile theo khả năng client hoặc cấu hình mặc định, không gắn `cli-dsh`.
2. Dành thời gian cho provider độc lập đã được phép trong chain. Giữ retry cùng cặp lần đầu với lỗi transient. Trước mỗi lần gọi, nếu chi phí dự kiến của leg cùng provider lấn phần dự phòng, xét leg độc lập qua tất cả gate. Giới hạn cả lần gọi đang chờ theo phần còn lại, chỉ trước khi phát nội dung. Chỉ áp dụng khi policy cho phép, không phạt key. Log lý do bỏ qua và thời gian còn lại. Với upstream có tác dụng phụ cần bảo đảm idempotency trước khi thử lại.
3. Trong `error_script_classifier` và `stream_recovery_budget`, nhận đúng mã `error.code=request_loop_detected` từ HTTP 400 của relay đã xác thực, sau guard auth/quota/policy. Bỏ tuyến bị loop trong request đó, không quay lại cùng relay. Dùng fallback hợp lệ, nếu cạn tuyến trước headers trả 502 có mã nguyên nhân. Giữ lỗi input thật là 400. Kiểm tra riêng ngoại lệ `upstream_error` có cấu trúc cho buffered, tránh mở rộng sang mọi 400. Giữ cảnh báo và dữ liệu chẩn đoán gốc.
4. Bật giám sát `http.disconnect` trong lúc đợi headers cho mọi mode sau khi đọc xong body. Hủy attempt, đóng stream, nhả semaphore, ghi một kết quả và ngăn dispatch sau disconnect. Watcher chỉ có một chủ thể đọc ASGI tại một thời điểm. Việc này giảm công việc thừa khi client đã rời đi.

**Ước lượng để chạy thử**

`tpl-dsh` r71 mở rộng thành XING-8 → XING-1 → XING-2 → td-2 → FAN-5. Trong VISION cùng template/r71, 15/15 attempt td-2 trả 200. Có 12 mẫu cùng `requested_max_output=215000`, thời gian 7,832–73,173 s. Với profile idle 300 s thử chừa 15 s cho giao tiếp và 75 s cho provider độc lập, mốc chuyển muộn nhất là 210 s. Nếu bắt đầu ở 265,563 s thì 7/12 thời lượng mẫu vừa ngân sách đến 285 s. Bắt đầu ở 210 s thì 12/12 vừa. Đây là phép cộng thời gian lịch sử, không dự báo tỷ lệ thành công hay bảo đảm các gate pass. td-2 dùng `deepseek-v4.1-flash`, cần kiểm tra quyền đổi model, VISION, tool, output, turn limit và tương thích `encrypted_content`. Không cắt context để ép qua gate.

**Tùy chọn tối ưu**

- Với SDK xác nhận có tính SSE comment là hoạt động, cho phép mở HTTP sớm và gửi heartbeat trong thời gian chờ. Sau headers phải trả lỗi bằng terminal đúng giao thức. SDK chỉ tính event có nghĩa vẫn cần deadline. Không tạo text, tool hay completion giả.
- Chống gọi trùng bằng idempotency key do client cấp gắn với principal, protocol và hash toàn bộ payload, TTL ngắn và giới hạn bộ nhớ. Không gộp theo session/turn/prefix. Chỉ nối lại khi client hỗ trợ và có vị trí nhận xác định. Hủy rõ ràng luôn dừng. Đo thời gian chờ headers, nội dung đầu, hủy, lý do chọn fallback, tỷ lệ hoàn tất và tool trùng.

**Giữ nguyên theo thiết kế**

Giữ payload và cache identity khi retry, không xoay key sớm hay che cảnh báo. Sau khi phát text, reasoning hoặc tool ra live, cả tap và replay đều không nối kết quả model mới vào stream dở. Muốn phục hồi kín ở giai đoạn này cần giữ toàn bộ attempt trước khi phát hoặc client hỗ trợ resume. Router không điều khiển vòng chạy harness đã kết thúc.

**Kiểm chứng**

169 test offline PASS trong 20,76 s. Hai probe classifier và 8 probe `OfflineExchange` dùng `MockTransport`, DB tạm, hai body lỗi của RL 39990/39984, có và không có alias `web_search`, live/buffered với `max_retries=2`. Live gặp hai `upstream_error` gọi sticky hai lần byte-identical rồi fallback 200. Live gặp loop và buffered gặp cả hai lỗi đều dừng sau một HTTP 400. [Test hợp đồng](../../../tests/integration/test_stream_recovery_contract.py#L126) kiểm tra mode translator thật khi vào SSE. Chỉ cập nhật tài liệu điều tra, chỉ mục và ma trận.

## 7. Điều kiện dừng và dấu hiệu hỏng

Trước rollout, mô phỏng clock với các độ trễ trên, client đếm chunk và client bỏ qua heartbeat. Kiểm tra trả nội dung thật trước deadline khi có tuyến hợp lệ, dừng đúng hạn khi hết tuyến, 400 input vẫn dừng, cancel không dispatch tiếp, không lặp tool hay ghi sidecar từ attempt hỏng. Dừng thử nếu có gửi trùng, đổi model ngoài policy, giảm cache bất thường hoặc 499 tăng.

## 8. Chưa làm / Chưa verify

**Trạng thái implementation (2026-12-13, `0.8.0`):** bốn khuyến nghị §6 đã được triển khai trong source, có test offline. Xem [SESSION-CONTINUITY](../../backend/SESSION-CONTINUITY.md), [CONTINUITY-INCIDENT](../../backend/CONTINUITY-INCIDENT.md).

| Khuyến nghị §6 | Atom | Kiểm chứng offline |
|---|---|---|
| 1. Deadline trước nội dung đầu, monotonic, không reset | `L2_domain/continuity_policy`, `L2_domain/session_continuity` | `tests/integration/test_continuity_deadline.py` 3, `test_L2_session_continuity.py` 4, `test_L2_continuity_policy.py` 12 |
| 2. Reserve cho provider độc lập, skip theo failure domain | `L3_protocol_bridge/continuity_route` | `test_L3_continuity_route.py` 4, `test_continuity_incident.py` A04/A05 |
| 3. Nhận `error.code=request_loop_detected`, bỏ tuyến loop | `L2_domain/error_script_evidence` | `test_L2_error_script_evidence.py` 22, `test_continuity_relay.py` 18 |
| 4. Monitor `http.disconnect` mọi mode sau khi đọc body | `L4b_http/http_proxy_wait`, `http_proxy_response` | `test_continuity_http.py` 4, `test_L4b_http_proxy_response.py` 3 |
| Tùy chọn heartbeat | `L4b_http/http_proxy_heartbeat` | `test_L4b_http_proxy_heartbeat.py` 6 |
| Tùy chọn idempotency/single-flight | `L4b_http/http_flight_policy`, `http_singleflight` | `test_L4b_http_flight_policy.py` 38, `test_L4b_http_singleflight.py` 10, `test_continuity_flight.py` 5 |

Bài học từ fixture: với profile 300/285/15/75, cùng timeline gốc cho ra hai kết quả khác nhau — policy tắt tái hiện đúng 5 dispatch tới 337 s; policy bật skip XING-1/XING-2 ở mốc 210 s, chuyển td-2 lúc 160 s và hoàn tất ở 233 s.

Vẫn chưa verify (giữ nguyên từ phiên điều tra):

- Phiên gốc nằm ngoài workspace tra cứu sự kiện DSH. Chưa biết chính xác ai đóng kết nối gốc, nguyên nhân bên trong relay, vì sao hai HTTP phát sinh hay liệu td-2 sẽ hoàn tất đúng request đó.
- Chưa có client receipt trực tiếp cho RL 39990; kết luận "harness idle timeout 300 s" vẫn dựa trên ca đối chứng RL 40024.
- Chưa rollout, chưa reload process đang phục vụ, chưa đổi cấu hình live, chưa kiểm thử với client thật (DSH/ZCode/XING).
- Chưa đo được hành vi client A (reset timer theo raw chunk) và client B (chỉ reset theo model event); heartbeat vì vậy vẫn phải opt-in.
- Reserve dùng latency quan sát trong cùng request, chưa dùng latency history theo provider/model/request type.
- Chưa xác nhận tỉ lệ thành công thực tế của td-2/FAN-5 cho VISION cùng `requested_max_output=215000`; 15/15 và 7,832–73,173 s là dữ liệu lịch sử, không phải cam kết.
