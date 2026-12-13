# INV-20261213-001 — XING-8 trả HTTP 400 hai lần, XING-1 hoàn tất VISION

| Trường | Giá trị |
|---|---|
| Ngày xảy ra và điều tra | 13/12/2026, 12:16:19–12:16:40 (UTC+7) |
| Request | `req-760fc62d3d1b41e197d3272ec55fae2b` · RL 38877 · ATT 47611–47613 · diagnostics 108969–108979 |
| Session / Turn | `session-694204be-8fe1-453a-a3f1-a0d397bab26e` / `turn_15_e73bce8a` |
| Client / Template | `cli-dsh` / `tpl-dsh` · `openai_responses → openai_responses` · config 71 |
| Provider / Model | `prov-xingchi-api` / `gpt-6.3-astra` trên cả 3 lần thử |
| Router | `NH_SYS_STARTUP` gần nhất trước sự cố, ID 547 lúc 2026-12-11 18:03:47.888Z ghi 0.7.15. Worktree 0.7.16, chưa xác nhận revision trong RAM |
| Phán quyết | `UPSTREAM_PROXY_RELAY_DRIFT` (lỗi HTTP từ relay) + `EXPECTED_ROUTING_BEHAVIOR` · giữ cảnh báo |

## 1. Tóm tắt kết luận

Router ghi **200 recovered sau 20,816 giây**. XING-8 trả hai HTTP 400 JSON trước SSE với cùng nội dung `{"error":{"message":"Upstream request failed","type":"upstream_error"}}`. Sau một lần thử lại cùng key, router chuyển sang XING-1 và nhận `response.completed` cùng usage. Chưa có nguyên nhân chi tiết từ hệ thống phía sau relay.

Trong cùng phiên, XING-8 đã trả đúng lỗi này cho 29 request TEXT_TOOL trước VISION đầu tiên. Hai ảnh của request hiện tại đều xuất hiện sau bước dịch. Ưu tiên đối soát trạng thái phiên, lịch sử và tuyến xử lý phía provider. Dữ liệu chưa chứng minh lỗi do ảnh.

## 2. Lệnh tái hiện và truy vấn kiểm chứng

Chạy tại gốc repo bằng PowerShell. Truy vấn dùng ID của DB lúc điều tra và giới hạn `RL <= 39064`.

```powershell
$rid = 'req-760fc62d3d1b41e197d3272ec55fae2b'
C:\Python314\python.exe -m app.cli --json logs trace $rid
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id $rid
@'
import sqlite3
from app.config import get_settings
db = sqlite3.connect(f'file:{get_settings().db_path}?mode=ro', uri=True)
base = ''' FROM request_logs r JOIN request_attempts a ON a.request_log_id=r.id
 WHERE r.id<=39064 AND a.leg_id='XING-8' '''
for row in db.execute('''SELECT r.request_type, count(*), count(distinct r.id), count(distinct r.session_id), min(r.id), max(r.id)'''
    + base + ''' AND a.status_code=400 AND a.error_message=(SELECT error_message FROM request_attempts WHERE id=47611) GROUP BY 1'''):
    print(row)
for row in db.execute('''SELECT r.id,r.leg_id,r.status_code,r.cached_tokens,r.input_tokens,round(r.latency_ms),r.prefix_hash,
 a.attempt_no,a.model_id,a.key_masked,a.status_code,a.provider_request_id,a.gate_reason''' + base + ''' AND r.id BETWEEN 38730 AND 38989
 AND r.session_id=(SELECT session_id FROM request_logs WHERE id=38877) ORDER BY r.id,a.attempt_no'''):
    print(row)
'@ | C:\Python314\python.exe -
```

## 3. Số liệu thực đo và diễn biến chuỗi lân cận

| Giờ UTC+7 | ATT / leg | Thời gian | Kết quả | `provider_request_id` |
|---|---|---:|---|---|
| 12:16:22.362 | 47611 / XING-8 | 2,869 s | 400, `retry` | `134f90e5e30a1c84a4de9ab87842455b` |
| 12:16:26.640 | 47612 / XING-8 | 4,216 s | 400, `next_leg` | `d5c86bac7535b1243133a79a6765d2b1` |
| 12:16:40.186 | 47613 / XING-1 | 13,199 s | 200, tool call, 90.286 input, 23 output | `5fe089c5a3d906c17c8dd690e1f4f972, c7a76903-f744-426e-84a5-ffbef7cc8ec3` |

Các mốc trên là thời điểm ghi cảnh báo và wire trace. Hai lần XING-8 dùng cùng fingerprint và cộng lại mất 7,085 s. Tổng thời gian request còn gồm xử lý tại router. Hai cảnh báo `recovery_unmatched_400` có ID 108972 và 108975. `drift_count=0`.

**Ảnh.** Cả 7 bản ghi `NH_VISION_REQUEST_METADATA` (inbound và trước/sau dịch mỗi attempt) khớp mẫu ảnh, `scan_truncated=false`. Hai ảnh `data_url`, `detail=auto` đều ở `tool_result`, PNG 1200×820 khoảng 90.332 B và JPEG 461×1600 khoảng 103.955 B. Tổng 194.287 B ước tính. Context ước tính 114.337, output yêu cầu tối đa 215.000, catalog 512.000. Các số này chưa xác thực hạn mức vendor hoặc khả năng giải mã ảnh.

**So 10 request trước và 10 sau theo ID lưu log cùng session.** Cả 20 có bản ghi XING-8, gồm cả gate. 10 trước có gọi XING-1. Sau target chỉ 3 request còn gọi XING-8 và không còn lượt gọi mạng XING-1 trong phiên đến cutoff. Gate không có provider ID. Các bản ghi cùng prefix `f81c365b…` có `prior_session_turns=1` trong mẫu. Cache là số liệu của leg cuối.

| RL | Kết quả và timeline | Cache | Tổng thời gian |
|---|---|---|---|
| 38730, 38731, 38732, 38733, 38735, 38763, 38813, 38827 | XING-8 hai 400, XING-1 404, td-2 hoàn tất. Hai phía translator đều kết thúc `done → completed` | 47,82–99,85%, riêng 38827 đạt 99,70% | 23,707–56,258 s |
| 38833, 38848 | XING-1 dừng vì nhóm tài khoản không hỗ trợ `gpt-6.1-sol`. `response.failed → error`. Riêng 38848 có hai 502 concurrency trên XING-8 | Không có usage | 25,304 / 78,613 s |
| 38877 | XING-1 dùng `gpt-6.3-astra`, 200 | 0 / 90.286 | 20,816 s |
| 38882 | Prefix `f96a6aa3…`, XING-8 báo giới hạn 105 lượt, td-2 hoàn tất. Request bắt đầu trước target và kết thúc sau | 0% | 46,675 s |
| 38887 | Cùng turn 15, XING-8 trả 400 rồi 502 truncated, td-2 hoàn tất | 44,11% | 70,603 s |
| 38895 | TEXT_TOOL, prefix `af83f912…`, 499 client ngắt, drift 2 | Không có usage | 126,727 s |
| 38900, 38920, 38932, 38942, 38954, 38964, 38989 | XING-8 và XING-1 bị gate, td-2 hoàn tất ở cả hai phía translator | 91,82–99,77%, riêng 38900 đạt 99,64% | 9,509–73,402 s |

**Tần suất.** Toàn DB đến cutoff có 150 cảnh báo `recovery_unmatched_400` trên XING-8 thuộc 76 request. Lọc đúng HTTP 400 và body như ATT 47611 còn 149 attempt với 149 ID upstream khác nhau, thuộc 75 request cùng phiên. Trong đó 58 attempt thuộc 29 TEXT_TOOL (bắt đầu 11:31:37), 91 thuộc 46 VISION. VISION đầu tiên RL 38411 lúc 11:45:01. Cùng body còn gặp ở XING-9 và XING-2 trong phiên này.

Trong 48 request VISION của phiên có gọi XING-8, không lần nào leg này trả 200. td-2 trả 200 trên cả 52 request VISION có gọi td-2. Trong khoảng 11:31:37–12:16:42, cùng XING-8, fingerprint và model xử lý thành công 48 VISION của hai phiên khác. Các mẫu đó không ghi ảnh ở tool result, 47 mẫu cũng yêu cầu output 215.000. Các nhóm khác lịch sử và phiên nên chưa tách riêng tác động của ảnh tool. Không dùng cache giữa các leg để quy nguyên nhân cho ảnh.

## 4. Truy vết mã nguồn và hai chế độ stream

- [stream_health_guard](../../../app/atoms/L2_domain/stream_health_guard/atom.py#L20-L43) nhận cả hai chuỗi `upstream request failed` và `upstream_error`. [error_script_classifier](../../../app/atoms/L2_domain/error_script_classifier/atom.py#L138-L156) giữ HTTP 400, phân lớp `5xx` với `upstream_relay_error` trước nhánh 4xx chung. Đây là quy tắc chọn hành động. Nguyên nhân nội bộ relay vẫn cần log provider.
- [turn_state](D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py#L308-L324) ghi cảnh báo khi không có quy tắc sửa payload RC11 phù hợp. Không có `NH_RC11_RECOVERY_APPLIED`. Hai lần đầu nhận JSON trước khi xử lý SSE, nên tap/replay, shield và sequence không can thiệp vào hai HTTP 400.
- Lần ba, shield ID 108978 ghi `tap_mode=false`, `non_holdable` lúc 12:16:40.120. Giữ 1 chunk 504 B, xả 2 chunk 834 B khi `response.output_item.added`. Sau 11 delta đối số, `response.metadata` nằm giữa `response.output_item.done` và `response.completed`. [Parser](D:/Code/protocol-bridge/src/protocol_bridge/stream_responses.py#L209-L216) bỏ telemetry khi tái phát (18 → 17 frame). [Tap](D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py#L430-L445) quan sát rồi chuyển dòng gốc khi bật. [Wire observer](D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py#L384-L388) không báo sequence lùi. Hai timeline có usage và terminal, không anomaly. [Wire trace](../../../app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py#L89-L90) ghi `failover_recovered`.

## 5. Nhận định SAI → Sự thật ĐÚNG

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| Hai cảnh báo nghĩa là request thất bại | Cả hai thuộc XING-8. XING-1 hoàn tất ở lần ba |
| Nhãn VISION đủ kết luận ảnh hỏng | Cùng lỗi có trước ảnh hơn 13 phút. Telemetry chỉ xác nhận metadata ảnh qua bước dịch |
| Target hết 105 lượt hoặc dùng model không hỗ trợ | Các thông báo đó thuộc request khác. Hai HTTP 400 của target chỉ ghi lỗi upstream chung |

## 6. Phán quyết, giải pháp và hành động

- **Khuyến nghị làm ngay.** Đối soát hai ID XING-8 ở §3 với Xingchi để lấy lỗi gốc của tuyến xử lý `gpt-6.3-astra`, trạng thái phiên, giới hạn thực và lý do hai lần đều trả 400. Đối chiếu với ID thành công XING-1. Việc này giữ nguyên cache và cả hai mode.
- **Tùy chọn tối ưu.** Nếu còn tái diễn, dùng `nhctl draft simulate` với `tpl-dsh` để đánh giá thứ tự fallback cho cả TEXT_TOOL và VISION. Kiểm tra tương thích model trước khi chọn td-2. Chuyển leg có thể giảm cache và đổi issuer.
- **Giữ nguyên theo thiết kế.** Giữ retry một lần cùng key rồi chuyển leg, cảnh báo RC11 và shield cho cả tap/replay. Chưa có căn cứ để xoay key sớm, cắt ảnh hoặc bật buffered recovery cho lỗi JSON trước SSE.

## 7. Điều kiện dừng và dấu hiệu cần mở lại

Dừng tại bằng chứng log và kiểm chứng offline. Mở lại nếu ảnh giảm sau dịch, HTTP 400 có mã lỗi cụ thể bị phân loại sai, retry đổi key sớm hoặc có bằng chứng client thiếu terminal khi router ghi hoàn tất.

## 8. Chưa làm / Chưa verify

Chưa có trace nội bộ provider, so sánh từng byte ảnh, kết quả nhận diện hay biên nhận SDK. Chưa xác định nguyên nhân cache 0%. Không gửi lại payload, không gọi upstream trả phí, không sửa source, DB, routing hoặc process live.

## 9. Kiểm chứng và nguồn bằng chứng

Đã đối chiếu CLI, SQLite `mode=ro`, JSONL runtime và source. Graphify khớp HEAD `68c0b0c`, worktree có thay đổi sẵn. Probe offline với cả hai body cho `status_code=400`, `error_class=5xx`, `is_client_4xx=False`. Probe frame tổng hợp `response.metadata` với alias rỗng xác nhận `_tap_passthrough=True` giữ dòng, có alias xác nhận `_tap_passthrough=False` không phát frame này. Không suy alias map thực tế từ probe.
