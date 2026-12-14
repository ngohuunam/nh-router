# INV-20261214-007 — XING-8 trả 503 billing, router bỏ qua bốn phương án vì `issuer_mismatch`

| Trường | Giá trị |
|---|---|
| Mã hồ sơ | `INV-20261214-007` |
| Ngày xảy ra và điều tra | 2026-12-14, kết thúc 13:32:41.066Z (20:32:41.066 UTC+7), đối chiếu đến RL 45731 |
| Request chính | `req-9a70284d058d46eaba03a462a74db0bc` (RL 45719, attempts 57154–57156, diagnostics 133771–133777) |
| Chuỗi liên quan | RL 45678–45699, 45708–45718, 45720–45722, 45724, 45727, 45730 |
| Session / Turn | `session-a55e42ef-c5a9-41cc-a7c4-20d7b0b0360f` / `turn_21_82f13476` |
| Client / template / leg | `cli-dsh` / `tpl-dsh` r102 / `XING-8` (`prov-xingchi-api`, `gpt-6.3-astra`, Responses) |
| Lỗi | HTTP 503 `billing_service_error` ×3, `NH_REQUEST_DEADLINE_PRESSURE` ×4, `NH_REQUEST_RECOVERY_EXHAUSTED` 502 |
| Runtime | `NH_SYS_STARTUP` 0.8.4 ngày 13/12 lúc 23:07:09 UTC+7, khớp `pythonw` PID 15344 trên cổng 8000 khởi động 23:06:58. Không có version riêng trong RL. Workspace 0.8.12 |
| Phán quyết | `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` kèm giới hạn đổi issuer của bản đang chạy. Cùng cơ chế [INV-20261214-004](INV-20261214-004-dsh-replay.md) |

## 1. Tóm tắt kết luận

XING-8 báo dịch vụ billing tạm thời không khả dụng. Sau hai retry cùng credential, router xét key khác và ba leg sau. Kiểm tra issuer chặn cả bốn trước HTTP để giữ lịch sử Responses mã hóa trong phạm vi issuer đã chọn cho request. RL 45722 thành công khi bắt đầu request mới với XING-8 bị tắt trong template.

## 2. Lệnh tái hiện và truy vấn kiểm chứng

PowerShell từ repo, đọc metadata. Dùng `json_valid` vì attempt thành công có thể lưu chuỗi rỗng ở `error_wire_shape_json`.

```powershell
Set-Location D:\Code\nh-router
@'
import sqlite3, json
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
for q in [
    '''select request_log_id,attempt_no,leg_id,status_code,script_action,round(latency_ms),
    case when json_valid(error_wire_shape_json) then json_extract(error_wire_shape_json,'$.error_type') end
    from request_attempts where request_log_id between 45719 and 45722 order by id''',
    '''select id,ts_utc,leg_id,event_code,context_json from diagnostic_events
    where request_log_id=45719 order by id''',
    '''select id,config_version,leg_id,status_code,cached_tokens,input_tokens,substr(prefix_hash,1,10),
    round(latency_ms),substr(provider_request_id,1,10) from request_logs where id between 45678 and 45731
    and session_id=(select session_id from request_logs where id=45719) order by id''']:
    for row in c.execute(q): print(row)
for v,s in c.execute('select version,snapshot_json from routing_versions where version between 101 and 104'):
    print(v, [(i['leg_id'],i.get('enabled',True)) for t in json.loads(s)['templates'] if t['id']=='tpl-dsh' for i in t['items']])
'@ | C:\Python314\python.exe -
```

## 3. Số liệu thực đo và chuỗi lân cận

Giờ UTC+7 ngày 14/12. r102 lúc 20:31:41 bật lại XING-8 sau r101 lúc 20:18:18. RL 45719 bắt đầu khoảng 20:32:05. Script `5xx` r102 là `retry(2) → next_key → next_leg`.

| Bước | Leg | Kết quả |
|---|---|---|
| 57154–57156 | XING-8 | Cùng key, HTTP 503 trong 12.369 / 3.048 / 19.752 ms. ID provider bắt đầu `036079e0`, `9b456903`, `842269da`. Action `retry`, `retry`, `next_key` |
| 133772 lúc 20:32:40.957 | XING-8 | `issuer_mismatch` sau `next_key` |
| 133773 lúc 20:32:40.992 | KEYRUO-1 | `issuer_mismatch` |
| 133774 lúc 20:32:41.026 | td-2 | `issuer_mismatch` |
| 133775 lúc 20:32:41.060 | FAN-5 | `issuer_mismatch` |
| 133776 | Hết tuyến hợp lệ | 3 lần gửi, 0 lần đổi tuyến thực gửi, còn 564.037 ms, 2 heartbeat, chưa commit nội dung hoặc tool, không có disconnect. RL ghi 502 sau 35.926 ms |

- 10 RL cùng session và XING-8 trước đó (45678–45699) có 8 HTTP 200, 1 HTTP 401 và 1 HTTP 504. Tổng cache 558.106/1.964.168 token, latency 2.537–599.992 ms, cùng prefix `1dbd0f3b15…`. Tám stream thành công có 30–2.241 frame. Hai RL cùng leg sau đó đến mốc 45731 là 45720 và 45721, cùng r102, cùng turn, cùng prefix, lỗi giống hệt sau 8.008 và 20.053 ms. Ba RL lỗi ghi 0/0 token, tỷ lệ cache không xác định.
- Cùng session, 9/9 RL ngay trước trên KEYRUO-1 ở r101 thành công. r103 lúc 20:32:59 chỉ tắt item XING-8 của `tpl-dsh`. RL 45721 đã bắt đầu lúc 20:32:52 với r102. RL 45722 bắt đầu 20:33:18 với r103, có `NH_GATE_BLOCKED_LEG` trên XING-8 rồi 1 dispatch KEYRUO-1, HTTP 200 sau 76.969 ms, 32.512/108.486 token cache, 1.869 frame, `tap_mode=false`. RL 45724, 45727, 45730 cũng 200. RL 45719–45722 có 4 ID provider cuối khác nhau dù cùng prefix và cùng số item đầu vào.
- Toàn DB đến RL 45731 có 43 attempt chứa `billing_service_error` trên 19 request. Có 209 sự kiện chứa `issuer_mismatch` trên 67 request, gồm cả nguyên nhân upstream khác.

## 4. Truy vết mã nguồn liên repo

Đối chiếu nhánh cũ ở `150daa4`, `app/atoms/L3_protocol_bridge/issuer_fence/atom.py` dòng 15–30 kiểm tra `input[].encrypted_content` và giữ issuer đầu tiên trong request. `upstream_http_executor/atom.py` dòng 135–141 phát sự kiện và rời vòng lặp key trước `bounded_send` khi khác issuer. Vì vậy `path_summary` chỉ có ba lần gọi XING-8. Log không xác định nhà cung cấp thực sự đã tạo ciphertext ban đầu.

`NH_WIRE_TRACE` ghi `stream_started=false`. Không có frame upstream cho `PreCommitSseShield`, `protocol-bridge/src/protocol_bridge/turn_state.py` dòng 430–459 (tap hoặc phát lại qua emitter) hay `wire_trace.py` dòng 384–387 kiểm tra `sequence_number`. Hai heartbeat do router phát. Không suy HTTP thực nhận ở SDK từ status cuối của RL.

## 5. Nhận định SAI → Sự thật ĐÚNG

`next_key` ở cuối path dễ khiến người đọc tưởng script dừng luôn. Bốn event theo `leg_id` chứng minh router đã xét hết dây. Tên `DEADLINE_PRESSURE` cũng dễ gây nhầm với timeout. Phải đọc `skipped_candidate_reason` và `deadline_remaining_ms`.

## 6. Phán quyết, hướng xử lý và hành động

- **Khuyến nghị làm ngay** giữ trạng thái r103/r104 của dây DSH khi XING-8 đang lỗi billing. Kiểm chứng bản 0.8.12 trong môi trường thử trước khi triển khai. `app/config.py` mặc định đưa `cli-dsh` vào `NH_RESPONSES_REPLAY_CLIENTS`. `replay_route/atom.py` dòng 166–205 chỉ cho đổi issuer nếu `responses_replay/atom.py` dựng được lịch sử hợp lệ, không chuyển ciphertext gốc và vượt qua gate.
- **Tùy chọn tối ưu** hiển thị `leg_id` và `skipped_candidate_reason` cạnh đường đi trong Logs, tách khỏi các lần HTTP thực gửi.
- **Giữ nguyên** retry cùng key để bảo toàn cache, kiểm tra issuer và giới hạn trước commit cho cả hai tap mode. Đổi issuer có thể giảm cache. Tăng timeout hoặc đổi riêng script không gỡ được điều kiện issuer.

## 7. Điều kiện dừng và dấu hiệu hỏng

Dừng nếu cần gửi upstream thật hoặc đọc nội dung mã hóa. Mở lại nếu bản mới có replay hợp lệ, đủ ngân sách và qua gate nhưng không gửi tiếp, hoặc chuyển ciphertext sang issuer khác. Đối chiếu `NH_ISSUER_REPLAY`, `replay_blocked_reason` và dispatch.

## 8. Chưa làm / Chưa verify

Chưa kiểm chứng payload gốc đủ điều kiện replay 0.8.12. Metadata 27 reasoning và 72 cặp tool không chứng minh được điều đó. Không phát lại request, đổi cấu hình, ghi SQLite, restart hay sửa code. Không có capture downstream.
