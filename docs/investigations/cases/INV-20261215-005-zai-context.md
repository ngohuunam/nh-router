# INV-20261215-005 — Nguồn ngưỡng `Context 179117 > 131072` của ZAI-2

| Trường | Giá trị |
|---|---|
| Ngày xảy ra | 15/12/2026 07:28:26–27 UTC (14:28:26–27 +07:00), theo thời điểm ghi request |
| RL 47638 | `req-dabbd6a2bffd4de399093c97cb565f31` · ATT 59750 · diagnostic 148102 |
| RL 47639 | `req-a3c5d43d1ae64ae1bc03705cb5bfc663` · ATT 59753 · diagnostic 148129 |
| Phiên và lượt | `session-0429a754-3948-4c3a-9bf7-5035d7fdbafc` · `turn_20_58381b79` |
| Đầu vào | `cli-dsh` / `tpl-dsh` · r128 · `openai_responses` · `TEXT_TOOL` |
| Phạm vi | Bước 2 · `prov-zai-free` / `ZAI-2` / `glm-4.6v-flash` · `DEBUG NH_GATE_BLOCKED_LEG` |
| Phiên bản | Sự kiện khởi động 1284 ghi `0.8.16`. Mã nguồn tra cứu `0.8.18` |
| Phán quyết cho bước 2 | `CLIENT_INBOUND_ISSUE` — kích thước đầu vào ước tính vượt ngưỡng nhận của tuyến |

## 1. Tóm tắt kết luận

Router đọc `legs.allow_context_up_to = 131072` của ZAI-2, bằng `max_context` đã khai báo. Đầu vào ước tính vượt **48.045 token**. Cả hai lần kiểm tra đều dừng tại router, ghi `0 ms`, trạng thái bước `0`, `unbilled` và không có ID từ nhà cung cấp. HTTP 400 của toàn request phát sinh ở bước kiểm tra khả năng dùng lại lịch sử Responses.

## 2. Lệnh tái hiện và truy vấn kiểm chứng

Chạy từ thư mục gốc. Giới hạn bản ghi ở các mốc đã đo. Truy vấn không xuất nội dung hội thoại hay thông tin xác thực.

```powershell
@'
import sqlite3
from app.config import get_settings
c = sqlite3.connect(f'file:{get_settings().db_path}?mode=ro', uri=True)
def show(sql):
    for row in c.execute(sql):
        print(row)
show("""SELECT id,model_id,max_context,allow_context_up_to,max_output,allow_output_up_to
        FROM legs WHERE id IN ('ZAI-2','NOV-2')""")
show("""SELECT id,ts_utc,component,json_extract(details_json,'$.actor'),
        json_extract(details_json,'$.action'),json_extract(details_json,'$.summary')
        FROM system_events WHERE id IN (1319,1320)""")
show("""SELECT count(distinct json_extract(details_json,'$.target_id')),min(ts_utc),max(ts_utc)
        FROM system_events WHERE component='http.leg' AND ts_utc BETWEEN '2026-12-15T04:00' AND '2026-12-15T04:10'
        AND json_extract(details_json,'$.summary')=(SELECT json_extract(details_json,'$.summary') FROM system_events WHERE id=1320)""")
show("""SELECT json_extract(snapshot_json,'$.leg_states.ZAI-2.allow_context_up_to'),min(version),max(version),count(*)
        FROM routing_versions WHERE version BETWEEN 72 AND 128 GROUP BY 1""")
show("""SELECT request_log_id,id,attempt_no,leg_id,attempt_kind,gate_reason,latency_ms,status_code,
        billing_certainty,length(provider_request_id) FROM request_attempts
        WHERE request_log_id IN (47638,47639) OR (leg_id='ZAI-2' AND request_log_id<=47697) ORDER BY id""")
show("""SELECT request_log_id,event_code,json_extract(context_json,'$.replay_blocked_reason'),
        max(json_extract(context_json,'$.dispatch_count')),count(*),min(id),max(id)
        FROM diagnostic_events WHERE request_log_id IN (47638,47639,47649,47650) GROUP BY 1,2,3""")
show("""SELECT id,json_extract(wire_shape_json,'$.stages.client_req.item_types'),
        json_extract(wire_shape_json,'$.stages.client_req.tool_count'),json_extract(wire_shape_json,'$.stages.upstream_req.skipped'),
        json_extract(wire_shape_json,'$.stages.upstream_res.stream_started') FROM diagnostic_events WHERE id IN (148125,148152)""")
show("""SELECT id,leg_id,status_code,cached_tokens,input_tokens,substr(prefix_hash,1,10),round(latency_ms),
        dense_rank() OVER (ORDER BY nullif(provider_request_id,'')),length(provider_request_id)
        FROM request_logs WHERE session_id=(SELECT session_id FROM request_logs WHERE id=47638)
        AND id BETWEEN 47595 AND 47650 ORDER BY id""")
c.close()
'@ | C:\Python314\python.exe -B -X utf8 -
```

## 3. Số liệu thực đo và chuỗi lân cận

| Phiên bản hoặc sự kiện | UTC ngày 15/12 | +07:00 | Bằng chứng |
|---|---|---|---|
| r117 | 03:55:21 | 10:55:21 | 46 bản từ r72 đến r117 đều ghi `128000` |
| `NH_CTRL_MUTATION` 1320 | 04:06:07.685 | 11:06:07.685 | `http.leg` · `ui_admin:ui:local` · `update_leg` trên ZAI-2 cùng bốn trường `max_context`, `allow_context_up_to`, `max_output`, `allow_output_up_to` |
| r118 | 04:40:04 | 11:40:04 | Bản đầu tiên lưu ngưỡng `131072` |
| r128 | 06:06:46 | 13:06:46 | 11 bản từ r118 đến r128 đều ghi `131072` |

Từ 04:05:26 đến 04:06:18 UTC (11:05:26–11:06:18 +07:00), 36 leg cùng được cập nhật bốn trường này qua API quản trị. Sự kiện 1319 của NOV-2 liền trước ZAI-2. Nhật ký ghi tên trường. Giá trị trước và sau lấy từ bản cấu hình đã lưu.

Trong 10 request trước cặp mẫu cùng phiên, có một prefix `d39bd23625…`, 6 ID nhà cung cấp khác nhau trên 6 ID có mặt, độ trễ 68–120.808 ms. Ba lượt có usage trên XING-8 đạt `510181 / 556134 = 91,74%` cache. RL 47607 ghi 188.491 token đầu vào trên XING-8. Mẫu đó cho biết quy mô phiên, không đo được số token GLM của hai request sau.

Cả hai request có 131 mục đầu vào gồm 28 tin nhắn, 15 mục `reasoning`, 44 lần gọi công cụ và 44 kết quả, kèm 113 định nghĩa công cụ. Độ trễ toàn request lần lượt 1.642 và 761 ms. Hai lượt sau cùng phiên, RL 47649–47650, cùng prefix, mất 808 và 714 ms, đều bị chặn ở 179.517 token trên ZAI-2. Tỷ lệ cache của các bước chưa gửi là N/A.

Đến RL 47650, ZAI-2 có 20 bước trên toàn DB, 17 chặn context và 3 chặn đầu ra. Trong đó 12 bước thuộc cùng phiên. Cửa sổ 10 bước trước và 10 bước sau cặp mẫu trên ZAI-2 trải đến RL 47697. Tất cả đều `gate_blocked`, 0 ms, thiếu `provider_request_id` và không có usage.

### Đo từ usage thực ghi trong log

`request_logs` lưu token do upstream trả về nhưng không lưu ước tính. Phép so sánh ghép `gate_reason` của bước bị chặn với `input_tokens` của chính request đó khi request cuối cùng thành công, được 156 cặp phân biệt trên toàn DB. Tỷ lệ ước tính/thực có p50 = 1,040; p10 = 0,981; p90 = 1,260; thấp nhất 0,965; cao nhất 1,493. Theo leg: AGN-1 0,999 (78 cặp), FAN-3 0,978, BEA-1 1,037, FAN-4 1,232 (21 cặp), FAN-5 1,232, td-2 1,240 (15 cặp), FAN-1 1,462. Sai số đi theo tokenizer của model đích chứ không phải do phép chia 4.

Trong chính phiên mẫu, token đầu vào thực lớn nhất là 267.531 ở RL 47579 trên td-2, sau đó 228.570 (RL 47505), 198.361 (RL 47502), 190.313 (RL 47498), 189.860 (RL 47495) và 188.491 (RL 47607) trên XING-8. Ba request bị chặn cùng phiên ước tính 179.978, 179.117 và 179.517, tức thấp hơn số thực cùng phiên 4,6–5,0% (khoảng 8.500–9.400 token). Con số 179.117 không phóng đại: payload thật đã vượt 131.072.

Đầu ra thực trên toàn DB, chỉ tính request có usage: TEXT_TOOL 42.714 request với p50 = 230, p90 = 1.037, p99 = 3.766, trung bình 464,6, cao nhất 36.630 trên td-2. VISION 3.943 request với p50 = 274, p90 = 1.219, p99 = 3.907, cao nhất 19.879. Trong phiên mẫu, đầu ra thực là 9; 82; 242; 341; 486; 608; 617; 682; 690; 795; 900; 1.281; 1.334; 1.507 và 5.928 token.

Cổng `Max output` đọc `max_output` mà client yêu cầu, không đọc đầu ra thực. 242 request dính cổng này: 188 cuối cùng thành công (183 `success` và 5 `recovered`), 33 `gate_blocked_all` không leg nào nhận, 14 `final_error`, 7 `client_4xx`. Trong 206 request từng bị chặn rồi cuối cùng 2xx, đầu ra thực có p50 = 480,5; p90 = 3.568; cao nhất 17.549 và **0** request đạt ngưỡng đã chặn. ZAI-2 bị loại vì `Max output 512000 > 32768` ở RL 47074, 47101 và 47121, nhưng ba request đó chỉ trả 473, 816 và 242 token.

## 4. Cơ chế kiểm tra và kết quả cuối

[Bộ ước tính](../../../app/atoms/L2_domain/request_classifier/atom.py#L143-L195) cộng độ dài các chuỗi đầu vào, lịch sử và JSON rút gọn của định nghĩa công cụ, chia 4 rồi làm tròn lên. Media được tính riêng và `encrypted_content` bị bỏ qua. [Bộ phân loại](../../../app/atoms/L2_domain/request_classifier/atom.py#L215-L227) tách yêu cầu đầu ra khỏi ước tính này.

[Cổng](../../../app/atoms/L2_domain/capability_and_gate/atom.py#L131-L141) chỉ chặn khi ước tính lớn hơn `allow_context_up_to`. Giá trị dự phòng khi thiếu ngưỡng là `128000`. [Form sửa leg](../../../ui/src/screens/screen-providers-dialogs.ts#L419) gọi trường này là **Cổng cho phép context tới**. [API cập nhật](../../../app/atoms/L4b_http/http_catalog_legs/atom.py#L71-L106) lưu và ghi nhận các trường được gửi. Z.ai [công bố 128K cho GLM-4.6V-Flash](https://docs.z.ai/guides/vlm/glm-4.6v) và [cấu hình model công khai](https://huggingface.co/zai-org/GLM-4.6V-Flash/raw/main/config.json) ghi `text_config.max_position_embeddings = 131072`.

Mỗi request ghi 3 bước bị chặn do context trên GRQ-1 (8.000), ZAI-2 và NOV-2 (131.072). Sau đó, trong 20 sự kiện `NH_REQUEST_DEADLINE_PRESSURE` của từng request, **16** ghi `issuer_mismatch` và **4** ghi `invalid_history` (XING-8, KEYRUO-1, td-2, FAN-5). Số đếm lấy trực tiếp từ diagnostics 148104–148123 và 148131–148150. Xem [điều tra phát lại](INV-20261215-004-dsh-summary-only-replay.md) về lịch sử Responses.

[Khi hết tuyến](../../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L191-L203), `replay.blocked` cùng `dispatch_count=0` dẫn đến HTTP 400 `replay_blocked`. Wire 148125 và 148152 ghi `upstream_req.skipped=true`, `stream_started=false`. Không có frame cho `StreamEmitter`, `tap_passthrough`, `PreCommitSseShield` hay `StreamWireObserver` xử lý ở cả hai chế độ `tap_mode`.

## 5. Nhận định SAI → Sự thật ĐÚNG

Gán 179.117 cho usage thực hoặc coi 131.072 là giới hạn chung của router đều dẫn đến chẩn đoán sai. Số đầu là ước tính trước khi gửi. Số sau là cấu hình từng leg. Cổng đầu ra riêng của ZAI-2 là 32.768 và được xét sau cổng context.

Coi ước tính chia 4 là nguồn phóng đại là sai thứ ba. Đối chiếu 156 cặp trên usage thực cho trung vị lệch **+4%**, riêng phiên mẫu lệch **−5%**; sai số lớn nhất thuộc FAN-1 (+46%). Vấn đề của cổng `Max output` nằm ở chỗ khác: ngưỡng so với `max_output` client yêu cầu (512.000, 218.000, 215.000, 128.000) trong khi đầu ra thực trung vị chỉ 230 token.

## 6. Phán quyết và hành động

- **Làm ngay** — Giữ ngưỡng ZAI-2 và xử lý lỗi phát lại riêng theo [INV-20261215-004](INV-20261215-004-dsh-summary-only-replay.md). Việc tra log giữ nguyên cache và cả hai chế độ `tap_mode`.
- **Tùy chọn tối ưu** — Nếu cần dùng model 128K, giảm lịch sử phía client trước khi gửi và chừa chỗ cho đầu ra. Việc này có thể thay đổi prefix và giảm cache ở cả hai chế độ.
- **Giữ nguyên theo thiết kế** — Router không cắt lịch sử, đổi key hay nâng trần để ép gửi. Cổng chung chạy trước cả hai nhánh stream, giữ nguyên payload và quan hệ giữa lịch sử với nguồn phát hành.

## 7. Điều kiện dừng

Đã khớp log, dữ liệu leg, lịch sử cấu hình và điều kiện trong mã. Mở lại nếu có bước bị chặn khi ước tính bằng hoặc thấp hơn ngưỡng hiệu lực, hoặc khi số đo từ tokenizer tương ứng cho thấy sai lệch làm đổi quyết định.

## 8. Chưa làm / Chưa verify

Đã đo usage thực của upstream trên 42.714 request TEXT_TOOL và 3.943 request VISION. Chưa đo payload của hai request mẫu bằng tokenizer GLM vì chúng không được gửi, và chưa thử giới hạn dịch vụ thực. Tài khoản quản trị cục bộ không xác định cá nhân hoặc công cụ đã gửi lệnh cập nhật. Không gửi lại hội thoại, đổi catalog, sửa mã nguồn hay khởi động lại dịch vụ.

## 9. Kiểm chứng ngoại tuyến

`logs show`, `logs trace --compact` và `logs diagnostics` xác nhận mỗi request có 3 bước, 27 chẩn đoán và 0 cảnh báo từ mức WARNING. Với `classify_request` trên chuỗi tổng hợp dài `4 × n` ký tự và `evaluate_leg_gate` dùng ngưỡng đọc từ DB, `131072` qua, `131073` và `179117` bị chặn. Chỉ tăng `max_context` trong dữ liệu thử lên `200000` và giữ `allow_context_up_to=131072` vẫn cho đúng `Context 179117 > 131072`.
