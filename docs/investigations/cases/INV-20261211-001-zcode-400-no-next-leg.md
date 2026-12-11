# INV-20261211-001 — ZCode nhận 400 từ td-1 vì error script `4xx=stop`; td-1 sau đó được chặn Vision và fallback FAN-6

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261211-001` |
| **Ngày xảy ra / điều tra** | `2026-12-11 00:51:36Z–00:51:55Z` / `2026-12-11` |
| **Request chính** | `req-d709f600fc3045a4826f9b266a18eb90` (`request_logs.id = 32625`, `request_attempts.id = 39312..39314`, `diagnostic_events.id = 89938..89943`) |
| **Chuỗi liên quan** | Session `46458454-3d12-46c3-8718-ca74812c696f`; `turn_3_27ab7512`; config version `56` |
| **Session / Turn** | `46458454-3d12-46c3-8718-ca74812c696f` / `turn_3_27ab7512` |
| **Client / Template / Leg / Provider** | `cli-zcode` / `tpl-zcode` / `td-1` (`prov-api-trungdungth-top`, `deepseek-v4.1-flash`); fallback kế tiếp là `FAN-6` |
| **Mã lỗi / Cảnh báo** | HTTP `400` · `client_4xx` · `recovery_unmatched_400` · `NH_TURN_LIMIT_BLOCKED` |
| **Phiên bản Router lúc xảy ra** | Không xác minh được từ record; workspace hiện hành `v0.7.13`; runtime request ghi `config_version = 56` |
| **Phán quyết** | Request gốc: `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` + `EXPECTED_ROUTING_BEHAVIOR` (`KEEP_CURRENT_GENERIC_4XX_STOP`). Cập nhật sau: `td-1` hiện `VISION=block`, `td-2` cùng provider có lịch sử nhận `image_url` và trả 200; fallback hiện tại qua `FAN-6` hoạt động |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Request **không dừng vì router quên chuyển leg**. Router đã đi theo chuỗi nhưng:

1. `XING-9` và `XING-8` cùng provider `prov-xingchi-api` bị proactive session turn-limit gate chặn, nên không gửi upstream call.
2. `CLI-1` bị bỏ qua vì provider `prov-cline` đang `paused`.
3. `td-1` là leg đầu tiên thực sự gọi upstream. Upstream trả HTTP `400`, stream chưa bắt đầu, body có dạng `new_api_error` / `bad_response_status_code` và mô tả tổng quát về tham số, context hoặc attachment.
4. Error script của `td-1` là preset `standard`: lớp `4xx` có hành động `stop`. Vì vậy router trả nguyên lỗi `400` về Harness và **không tới `FAN-6`**.

Đây là hành vi đúng với policy hiện tại, nhưng policy `4xx=stop` quá thô nếu mục tiêu vận hành là coi một số `400` do provider/model không tương thích là lỗi để failover. Không nên đổi toàn bộ `4xx` thành `next_leg`, vì sẽ làm request client sai schema bị gửi lặp sang các provider khác.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Các lệnh dưới đây chỉ đọc DB/log và không giải mã credential:

```powershell
Set-Location D:/Code/nh-router
C:/Python314/python.exe -m app.cli --json logs trace req-d709f600fc3045a4826f9b266a18eb90
C:/Python314/python.exe -m app.cli --json logs diagnostics --request-id req-d709f600fc3045a4826f9b266a18eb90

C:/Python314/python.exe -c "import sqlite3,json; c=sqlite3.connect('file:data/nh_router.db?mode=ro',uri=True); c.row_factory=sqlite3.Row; q='''SELECT r.id,r.request_id,r.turn_id,r.status_code,r.outcome_category,a.attempt_no,a.leg_id,a.provider_id,a.attempt_kind,a.gate_reason,a.status_code,a.error_class,a.error_code,a.script_action FROM request_logs r JOIN request_attempts a ON a.request_log_id=r.id WHERE r.session_id=? ORDER BY r.id,a.attempt_no'''; print(json.dumps([dict(x) for x in c.execute(q,('46458454-3d12-46c3-8718-ca74812c696f',))],ensure_ascii=False,indent=2))"

C:/Python314/python.exe -c "import sqlite3,json; c=sqlite3.connect('file:data/nh_router.db?mode=ro',uri=True); c.row_factory=sqlite3.Row; q='''SELECT l.id,l.provider_id,l.enabled,p.status,p.protocol FROM legs l JOIN providers p ON p.id=l.provider_id WHERE l.id IN ('XING-9','XING-8','CLI-1','td-1','FAN-6')'''; print(json.dumps([dict(x) for x in c.execute(q)],ensure_ascii=False,indent=2))"
```

Điều kiện dừng: không replay live request tới provider vì có thể tốn quota/chi phí và không cần để chứng minh nhánh error script.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### Request chính

| Attempt | Leg | Kết quả | Hành động |
|---:|---|---|---|
| 1 | `XING-9` | `gate_blocked`; `Provider hết lượt phiên (upstream chặn)` | Không gọi upstream |
| 2 | `XING-8` | `gate_blocked`; cùng provider đã hết lượt phiên | Không gọi upstream |
| 3 | `td-1` | Upstream `400`, `4xx`, `stream_started=false` | `stop` |
| — | `FAN-6` | Không có attempt | Không được tới vì attempt 3 dừng dây |

Chẩn đoán quan trọng:

- `NH_TURN_LIMIT_BLOCKED` xuất hiện cho cả `XING-9` và `XING-8` với `scope=provider`, không phải lỗi mạng và không phải hai lần gọi upstream thất bại.
- `NH_GATE_BLOCKED_LEG` cho `CLI-1` ghi rõ `Leg/Provider đang tạm dừng`; DB xác nhận `prov-cline.status = paused`, dù `CLI-1.enabled = 1`.
- `td-1` trả `400` sau khoảng `18,918 ms`, `error_class=4xx`, `script_action=stop`; `input_tokens/cached_tokens = 0` vì upstream không trả usage. Không suy ra cache `0%` từ giá trị này.
- Kiểm tra sau theo yêu cầu Vision: catalog hiện tại của `td-1` ghi `VISION: {supported: true, mode: block}`; `td-2` cùng provider ghi `VISION: {supported: true, mode: allow}`. Đây là capability của từng leg, không phải kết luận provider TD hoàn toàn không hỗ trợ Vision.
- Lịch sử `VISION` của TD: `td-1` có 3 upstream attempts trả `400` và 1 attempt `502` rồi retry; `td-2` có 26 request upstream trả `200` ở config versions `50/52`. Trong đó 6 request có `NH_WIRE_TRACE` ghi rõ `content_part_types` chứa `image_url`; ví dụ `req-7c695b1bb254476a806abb2812e38950` nhận image/text/tools rồi hoàn tất `200`. Đây là bằng chứng endpoint/model hỗ trợ request có ảnh qua `td-2`, dù chưa đo chất lượng nhận diện ảnh.
- Sau khi `td-1` bị catalog gate `VISION Block`, request `req-f4e502f76ed3415d97d9aa3ff8650c5b` (config `56`) ghi path `XING-9 (gate) → XING-8 (gate) → td-1 (gate) → FAN-6`, `td-1` gate reason `VISION Block`, `FAN-6` trả `200`. Fallback hiện tại hoạt động đúng.
- `recovery_unmatched_400` chỉ nói rằng RC11 của `protocol-bridge` không có rule phục hồi cho body 400 này; nó không phải tín hiệu `next_leg`.
- `NH_WIRE_TRACE` có `error_stage.code=client_inbound`, nhưng `client_req` và `upstream_req` đều `schema_ok=true`; nhãn này mô tả nhóm 4xx hiện tại, không đủ để kết luận client gửi JSON malformed.
- Payload đã dịch có `11` tools, `409` input items (`80 message`, `124 function_call`, `124 function_call_output`, `81 reasoning`) và `274` upstream messages. Bridge có cảnh báo capability rằng chat target không nhận `reasoning_effort` cùng tool calling và đã bỏ field đó. Body 400 của upstream chỉ mô tả tổng quát, nên chưa chốt được lỗi cụ thể là context, attachment, tool shape hay giới hạn model.
- Request chính được phân loại `VISION`, nhưng `NH_WIRE_TRACE.stages.upstream_req.content_part_types` chỉ liệt kê `text` và `tool_calls`, không có `image_url`; do đó trace này không chứng minh TD đã nhận ảnh rồi từ chối vision.
- Đối chứng live lịch sử: `req-7c695b1bb254476a806abb2812e38950` (`config_version=52`, `cli-dsh`, `VISION`) kết thúc `200` trên cùng `prov-api-trungdungth-top` / model `deepseek-v4.1-flash` qua `td-2`. Attempt thành công có `dst_proto=openai`; wire trace upstream ghi `content_part_types=[image_url, text, tool_calls]`. Đây là bằng chứng endpoint/model đã chấp nhận request có ảnh, không phải chỉ cờ capability. Trace trả tool calls nên chưa đo chất lượng nhận diện nội dung ảnh.
- Trong read-only aggregate, `td-2` có `26` request VISION với attempt `200` ở config version `50/52`; `td-1` có `3` request VISION kết thúc `400` và thêm `1` attempt `502` trước retry. Đây không phải canary cùng payload: bối cảnh/tool count/route khác nhau.
- Routing snapshot đã lưu version `56` (commit `2026-12-10 15:40Z`) ghi `td-1` và `td-2` `VISION=allow`; request chính chỉ ghi `config_version=56`, không ghi `catalog_revision`. Ở lần đọc sau request, catalog revision `454` (updated `2026-12-11 01:10Z`) hiện `td-1 VISION=block`, `td-2 VISION=allow`, và provider protocol hiện là `openai_responses`; request lỗi lúc `00:51Z` wire ghi `dst_proto=openai`. Không có lịch sử catalog đủ chi tiết để xác định chính xác khi các giá trị hiện tại đổi, nên không suy diễn config sau sự cố thành config hiệu lực tại thời điểm request.

### Chuỗi liền kề

- `req-98cae10898104fc8b07a83b37d31f164`: `XING-9` đã gọi và nhận `400 turn_limit_reached` → `next_leg`; `XING-8` bị gate → `td-1` nhận `400` và `stop`.
- `req-6532bd5ae7304c4faf02a86eea7448f9`: `XING-9` nhận `400 turn_limit_reached` → `next_leg`; `XING-8` bị gate; `td-1` nhận `502` → `retry`, sau đó nhận `400` → `stop`.
- Request chính lặp đúng mẫu thứ hai ở phần gate, nhưng chỉ có một lần gọi `td-1`; không có bằng chứng router đã cố gọi `FAN-6` rồi thất bại.
- Các request `XING-9` thành công trước đó có cùng prefix ở một số lượt, nhưng request lỗi `td-1` không có usage nên cache target là `N/A`, không được dùng làm bằng chứng nguyên nhân.
- Có 10 request trước trong session để đối chiếu tổng thể; chỉ 2 request liền trước cùng `td-1` có attempt leg này trong DB session hiện có, nên không đủ 5–10 mẫu cùng leg. Cả hai cũng kết thúc `400` ở `td-1`; đây là bằng chứng lặp policy/response, chưa đủ kết luận nguyên nhân upstream cụ thể.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

1. `app/atoms/L2_domain/routing_candidate_picker/atom.py:144-206` đánh giá AND-gate cho từng node. Gate turn-limit của provider được ghi diagnostic; leg bị chặn vẫn được giữ trong `RouteSelection` để executor có thể ghi attempt gate-blocked. `XING-9` và `XING-8` dùng chung `prov-xingchi-api`, nên cùng bị chặn theo provider/session.
2. `app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py:69-88` bỏ qua leg paused và ghi gate-blocked cho leg bị chặn bởi điều kiện khác. Vì `CLI-1` thuộc provider paused, nó không được gọi.
3. `app/atoms/L2_domain/error_script_classifier/atom.py:146-157` chỉ đặc biệt biến `404/405` thành `force_next_leg`. Các status `400..499` khác trở thành `FailureClassification(error_class='4xx', is_client_4xx=True)`.
4. `app/atoms/L2_domain/error_script_rules/atom.py:27-34` định nghĩa preset `standard`: `"4xx": [{"action": "stop"}]`; `td-1` đang dùng đúng preset này.
5. `app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py:215-223` chỉ chuyển sang vòng leg tiếp theo khi `dec.directive == 'next_leg'`; với `stop`, executor dựng `UpstreamExecutionOutcome` `client_4xx` và trả body lỗi ra client.
6. Chuỗi runtime hiện tại trong `template_items` là `XING-9 → XING-8 → CLI-1 → td-1 → FAN-6`. `FAN-6` và provider của nó đang active, nhưng vị trí đó chỉ được xét nếu `td-1` trả directive `next_leg`.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

- **Nhận định SAI:** `td-1` trả 400 nhưng router không chuyển leg, nên router bị hỏng hoặc trả thẳng lỗi Harness.
- **Sự thật ĐÚNG:** Router đã chuyển qua các node trước đó; hai node XING bị proactive gate, CLI-1 bị paused, và `td-1` là node được gọi. Router dừng tại `td-1` vì error script chuẩn quy định mọi `4xx` là `stop`.
- **Nhận định SAI:** `recovery_unmatched_400` nghĩa là router phải failover.
- **Sự thật ĐÚNG:** Đây là warning của lớp protocol recovery: body 400 không khớp rule phục hồi RC11. Quyết định chuyển leg vẫn thuộc shared classifier + error script.
- **Nhận định SAI:** `status_code=400` luôn là lỗi client nên giữ stop, hoặc ngược lại luôn là lỗi provider nên luôn failover.
- **Sự thật ĐÚNG:** 400 là nhóm mơ hồ. 400 do request client malformed nên stop; 400 do model/provider không hỗ trợ payload có thể cần next-leg. Cần classifier hẹp theo body/provider capability, không đổi toàn bộ lớp 4xx.
- **Nhận định SAI bổ sung:** Provider TD hoàn toàn không hỗ trợ Vision.
- **Sự thật ĐÚNG bổ sung:** Leg `td-1` đang block Vision, nhưng `td-2` cùng provider đã nhận request có `image_url` và trả 200. Cần phân biệt capability theo leg/config, không gắn nhãn cấm cho toàn provider.

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

### Khuyến nghị làm ngay

- Giữ nguyên `4xx=stop` cho lúc này để không biến lỗi request thật thành nhiều upstream calls và không phá Prompt Cache/identity qua các provider không tương thích.
- Giữ `td-1` ở `VISION=block` cho đến khi có contract/canary riêng chứng minh leg này nhận ảnh ổn định. Không suy ra từ đó rằng phải block toàn provider TD: `td-2` đã có bằng chứng `image_url` → 200.
- Kiểm tra/đối soát riêng contract của `td-1` cho payload `openai` đã dịch từ `openai_responses`: context thực, số tool, tool-call history và model `deepseek-v4.1-flash`. Không replay live trong phiên này.
- Fallback hiện tại qua `FAN-6` đã được log xác nhận: `td-1` bị gate `VISION Block`, `FAN-6` trả 200. Không cần đổi error script để xử lý riêng ca Vision này.

### Tùy chọn tối ưu (phương án nên duyệt nếu mục tiêu là tự động failover)

- Thêm một classifier hẹp tại `app/atoms/L2_domain/error_script_classifier/atom.py` hoặc lớp domain tương đương: chỉ nhận diện các marker đã xác minh là lỗi tương thích provider/model (ví dụ mã/field vendor cụ thể và không chỉ dựa vào status `400`), trả `is_client_4xx=False` + `force_next_leg=True`.
- Thêm regression vào `tests/atoms/` cho cả hai nhánh: marker provider-compatibility → `next_leg`; 400 malformed/client schema → `stop`. Cập nhật `docs/backend/STREAM-RECOVERY.md`/hồ sơ này nếu thay đổi contract.
- Giữ cùng `request identity`, không đổi key/leg trước khi có tín hiệu classifier; tap mode `False/True` đều phải kiểm tra vì ca này chưa phát byte (`stream_started=false`) và có thể failover an toàn hơn ca post-commit.

### Giữ nguyên theo thiết kế

- `XING-9` và `XING-8` cùng bị provider/session gate là đúng: không nên gọi thêm một leg cùng provider đã exhausted.
- `CLI-1` bị bỏ qua khi provider `paused` là đúng; bật lại provider cần là quyết định vận hành riêng, không nên tự động làm trong điều tra.
- Generic 400 dừng tại leg hiện tại là đúng với `standard` preset và bảo vệ chống retry/failover một request client sai.

**Hành động đã thực hiện:** chỉ đọc trace, diagnostics, JSONL và SQLite `mode=ro`; tạo hồ sơ này và cập nhật `docs/investigations/INDEX.md`. Không sửa source, không sửa DB live, không restart/rollout, không gọi provider live.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

Mở lại thành bug fix nếu có một trong các dấu hiệu sau:

1. `td-1` đã có `script_action=next_leg` nhưng runtime vẫn không tạo attempt `FAN-6`.
2. Một lỗi 404/405 hoặc một classifier provider-compatibility đã được xác định là `force_next_leg` nhưng executor vẫn trả thẳng 4xx.
3. `FAN-6` đang active, capability tương thích và có credential usable, nhưng selection/executor loại bỏ nó mà không có gate/diagnostic giải thích.
4. Cùng một body/provider error đã được chứng minh là upstream incompatibility nhưng classifier vẫn gắn `is_client_4xx=True` và preset không cho failover.
5. `CLI-1` được vận hành bật lại nhưng request vẫn bị bỏ qua mà không có gate reason mới.

## 8. Chưa làm / Chưa verify

- Chưa xác định chính xác upstream từ chối vì context, attachment, tool schema, model capability hay một giới hạn vendor khác; body 400 quá tổng quát.
- Chưa gửi lại request tối giản hoặc replay live tới `td-1`/`FAN-6` vì có thể tốn quota/chi phí và thay đổi state upstream; kết luận Vision dựa trên log lịch sử và gate/fallback live đã phát sinh tự nhiên.
- Chưa kiểm chứng trên Harness receipt xem body 400 được client hiển thị nguyên dạng hay được Harness bọc lại; log router chỉ chứng minh router trả `client_4xx`.
- Chưa triển khai classifier provider-compatibility và chưa thay đổi error script live.
- Chưa xác định vì sao ba request VISION cũ tới `td-1` trả 400; trace của request gốc không có `image_url` ở `upstream_req`, nên chưa chứng minh đó là lỗi thiếu Vision.
- Chưa kiểm tra credential usability chi tiết của `FAN-6` ngoài việc các request fallback đã trả 200; không giải mã secret theo quy tắc điều tra.

## 9. Kiểm chứng và bằng chứng tái lập (2026-12-11)

Từ repo root `D:/Code/nh-router`, tra lại metadata bằng CLI chỉ đọc:

```powershell
C:/Python314/python.exe -m app.cli --json logs trace req-d709f600fc3045a4826f9b266a18eb90 --full
```

Đối chiếu `data.diagnostics` và attempts với §3–§5: provider/session gate ở XING-9/XING-8, provider paused ở CLI-1, upstream 400 và `4xx=stop` ở td-1. Lệnh trên là công thức tái lập; phiên chốt commit không chạy lại truy vấn DB live hoặc gửi canary. Receipt/log lịch sử ở các mục trên chỉ chứng minh quyết định routing đã quan sát, chưa chứng minh nguyên nhân upstream 400; giữ nguyên điều kiện mở lại §7 và giới hạn §8.
