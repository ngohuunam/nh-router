# INV-20261214-003 — XING-8 có hai key nhưng không key nào khả dụng lúc chọn tuyến

| Trường | Giá trị |
|---|---|
| Ngày xảy ra và điều tra | 14/12/2026, các giờ dưới đây theo UTC+7 |
| Request | `req-776da6362f3748a7995027cdc8f4f5eb` · RL 45209 · ATT 56547–56548 · diagnostic 131436–131440 |
| Session / Turn | `session-f41f5035-8caf-476b-8a60-15d3a4cce66b` / `turn_18_dddb24d5` |
| Tuyến | `cli-dsh` / `tpl-dsh` / `XING-8` (`prov-xingchi-api`, `gpt-6.3-astra`) → `KEYRUO-1` |
| Sự kiện | `DEBUG` / `routing_gate` / `NH_GATE_BLOCKED_LEG` · HTTP cuối 200 |
| Phiên bản | Snapshot 100, đối chiếu source 0.8.11, chưa xác minh binary live |
| Phán quyết | `EXPECTED_ROUTING_BEHAVIOR` |

## 1. Tóm tắt kết luận

Gate chạy lúc **15:14:38.901**. Dữ liệu cho thấy key A đã bị tắt, key B còn **97,865 giây** cooldown do rớt stream, vượt ngưỡng chờ 15 giây. Router bỏ qua XING-8 trong 0 ms. Lần gửi duy nhất đi KEYRUO-1 và hoàn tất lúc 15:17:41.655. Dùng cùng quy ước A/B với [INV-20261214-002](INV-20261214-002-xing8-429-next-key.md).

## 2. Lệnh kiểm chứng chỉ đọc

Các timestamp `ts_utc` trong kết quả là UTC. `leg_credentials.status` phản ánh thời điểm truy vấn và có thể đã đổi sau sự cố.

```powershell
Set-Location D:\Code\nh-router
@'
import sqlite3
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
for row in c.execute('''select request_log_id,ts_utc,event_code,leg_id,
 json_extract(context_json,'$.cooldown_seconds'),datetime(json_extract(context_json,'$.cooldown_until'),'unixepoch','+7 hours'),
 json_extract(context_json,'$.dispatch_count'),json_extract(context_json,'$.tap_mode')
 from diagnostic_events where request_log_id in (45189,45195,45197,45207,45209) order by ts_utc'''):
    print(row)
for row in c.execute('''select s.id,s.ts_utc,l.leg_id,l.status,l.key_fingerprint=(select key_fingerprint from request_attempts where id=56436) as is_a,
 json_extract(s.details_json,'$.summary') from system_events s join leg_credentials l on l.id=json_extract(s.details_json,'$.target_id')
 where s.id in (1193,1194,1195) order by s.id'''):
    print(row)
for row in c.execute('''select r.id,r.session_id=(select session_id from request_logs where id=45209),a.leg_id,
 strftime('%H:%M:%f',a.timestamp,'unixepoch','+7 hours'),a.attempt_kind,a.status_code,
 a.key_fingerprint=(select key_fingerprint from request_attempts where id=56525) as is_b,
 instr(a.error_message,'openai_low_cache_paused')>0,r.cached_tokens,r.input_tokens,
 substr(r.prefix_hash,1,8),round(r.latency_ms),substr(a.provider_request_id,1,10)
 from request_logs r join request_attempts a on r.id=a.request_log_id where r.id between 45177 and 45319
 and (r.session_id=(select session_id from request_logs where id=45209) or (r.id>=45189 and a.leg_id='XING-8')) order by a.id'''):
    print(row)
'@ | C:\Python314\python.exe -
```

## 3. Số liệu thực đo và chuỗi lân cận

| Giờ | Bằng chứng |
|---|---|
| 15:09:29.381 | RL 45189, `NH_STREAM_BURST_COOLDOWN` 45 giây trên B |
| 15:13:04.703 | RL 45195 cùng phiên, B đứt giữa stream sau commit. Cooldown 90 giây tới 15:14:34.643 |
| 15:13:16.782 | RL 45197 ở phiên khác, cùng cặp XING-8/B lại đứt stream. Cooldown tăng lên 180 giây tới **15:16:16.766** |
| 15:13:06–15:14:19 | Trong RL 45196–45206, A nhận 20 HTTP 429 `openai_low_cache_paused` trên 10 request, 20 provider request ID khác nhau. Lượt cuối là RL 45206 |
| 15:14:24.337 | `system_events` 1193 ghi `update_key` từ UI cho A trên XING-8, gồm trường `status`. Đọc lúc 15:20:35 thấy A `disabled`, cooldown lưu DB của A đã hết lúc 15:14:27.658. Event 1194 lúc 15:14:27.404 thuộc XING-9 |
| 15:14:38.676 và 15:14:38.901 | RL 45207 và 45209 đều gặp gate. ATT 56547 của RL 45209 có `status_code=0`, không có provider request ID |
| 15:16:00.623–15:17:41.655 | RL 45209 commit SSE trên KEYRUO-1 rồi hoàn tất HTTP 200, tổng 182.752 ms, cache 0/166.580 token, Wire `ok=true` |
| 15:20:09.934 | RL 45216 phiên khác bắt đầu dùng B và nhận 200, cache 255.616/261.280 token, tổng 21.849 ms, prefix `bc257739` |
| 15:30:58.258 | Event 1195 cập nhật lại A. Đọc lúc 15:39 thấy `cooldown`. Không dùng giá trị này thay cho quan sát trước đó |

Mười RL trước cùng phiên có attempt XING-8 là 45177, 45179, 45194, 45195, 45196, 45198, 45200, 45202, 45205 và 45207. RL 45179 cùng prefix `b6e82a38` với 45209 có 163.072/163.191 token cached/input trên B, tổng 28.721 ms. Năm RL dùng A trong nhóm đều gặp 429, usage 0/0 không đo được cache. Đến RL 45319 chưa có lượt XING-8 tiếp theo cùng phiên. Đối chứng khác phiên gồm RL 45216, 45228, 45232, 45234, 45235 đều có HTTP 200 trên B, riêng 45228 gặp 502 trước khi thành công.

## 4. Truy vết mã nguồn và cơ chế

- `app/atoms/L2_domain/capability_and_gate/atom.py:67–87,113–120` chỉ xét `active` hoặc `cooldown`, lấy mốc muộn hơn giữa DB và RAM theo cặp leg/credential. Một key còn tối đa 15 giây là đủ qua gate. Cạn lượt prompt có thông báo riêng.
- RL 45195 và 45197 ghi Wire `upstream_mid_stream`, `response.failed`, `non_monotonic_sequence_number` sau commit. Cooldown trên B ảnh hưởng các phiên dùng chung cặp này. Chưa đủ dữ liệu kết luận lỗi sequence gây đứt stream.
- Gate chạy trước khi gửi nên XING-8 không đi qua `PreCommitSseShield`, `StreamEmitter`, `tap_passthrough` hay quan sát sequence. Trên KEYRUO-1, RL 45207 chạy `tap_mode=True`, RL 45209 chạy `False`, cả hai đều hoàn tất `response.completed` và không có Wire anomaly.

## 5. Nhận định SAI → Sự thật ĐÚNG

Dùng giờ kết thúc trên ảnh sẽ thấy cooldown đã hết. Cần so hạn với giờ gate. RL 45208 hoàn tất qua B lúc 15:15:02 nhưng đã gửi từ 15:12:41.305, trước hai lần tăng cooldown. Không có bằng chứng B được gỡ cooldown thủ công. HTTP 429 trước đó thuộc A, thời hạn 180 giây thuộc B.

## 6. Phán quyết và khuyến nghị

- **Làm ngay** — Giữ nguyên gate. Nếu sự cố lặp lại, kiểm tra riêng giới hạn `openai_low_cache_paused` của A ở provider và các lần `response.failed` trên B.
- **Tùy chọn** — Bổ sung số key bị tắt, số key cooldown và thời gian còn lại vào `NH_GATE_BLOCKED_LEG` tại thời điểm chọn tuyến, không ghi secret.
- **Giữ nguyên** — Không xoay key sớm, không giảm cooldown, không thay đổi cache, issuer hay hai chế độ stream. Không sửa code/config trong phiên điều tra.

## 7. Điều kiện dừng và mở lại

Dừng khi gate khớp trạng thái A và hạn của B. Mở lại nếu có snapshot cùng thời điểm cho thấy key đủ điều kiện, cooldown còn tối đa 15 giây nhưng gate vẫn báo không có key, hoặc có bằng chứng XING-8 nhận request này.

## 8. Chưa làm / Chưa verify

Audit 1193 liệt kê trường cập nhật, không lưu giá trị trước/sau. Trạng thái A tại gate suy từ audit, lần đọc sau đó và kết quả gate. Không có ảnh chụp RAM tại gate. Chưa xác định nguyên nhân nội bộ phía provider. Không đọc secret, sửa DB, gọi upstream hoặc restart.

## 9. Kiểm chứng offline

```powershell
Set-Location D:\Code\nh-router
C:\Python314\python.exe -m pytest -q tests/test_design_spec.py
```
