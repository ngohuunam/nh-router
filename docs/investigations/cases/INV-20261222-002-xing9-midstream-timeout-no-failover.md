# INV-20261222-002 — XING-9 504 giữa stream không failover vì live đã commit

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ / ngày điều tra** | `INV-20261222-002` / `2026-12-22`, UTC và `Asia/Saigon` |
| **Request chính** | `req-690ec23286764d9eab2eed11c77c52b9`, `request_logs.id=132316`, `request_attempts.id=206707`, trace `trc-690ec23286764d9eab2eed11c77c52b9` |
| **Thời điểm** | `2026-12-22T07:27:00Z` đến `07:32:43Z` (`+07:00`: `14:27:00` đến `14:32:43`) |
| **Session / turn** | `5b99c56d-00cc-454a-bc5d-8cb55039d83f` / `turn_2_4303f449` |
| **Client / template / leg / provider** | `cli-zcode` / `tpl-zcode` / `XING-9` (`prov-xingchi-api`, `claude-opus-5-5`) |
| **Mã lỗi / cảnh báo** | `504` · `timeout` · `NH_STREAM_PRECOMMIT_COMMITTED` · `NH_REQUEST_RECOVERY_EXHAUSTED` · `NH_WIRE_TRACE` |
| **Phiên bản Router lúc xảy ra** | `v0.9.15` (health live; request `config_version=271`) |
| **Phán quyết** | `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` (`post_commit_failure`, `EXPECTED_ROUTING_BEHAVIOR` với live mode; cấu hình chưa phù hợp mục tiêu không-dừng) |

## 1. Tóm tắt kết luận (Đọc 30 giây)

XING-9 nhận request và phát được phần đầu SSE, nhưng upstream dừng gửi dữ liệu giữa stream. Router nhận `8` event `response.output_text.delta`, sau đó không nhận thêm dữ liệu trong `300050 ms` và httpx ném `ReadTimeout`. Khi đó nội dung đã được commit xuống client từ `+41882 ms`, nên continuity ghi `semantic_committed=true`, `completed=false`, `recovery_outcome=post_commit_failure`.

Error Script của XING-9 thực sự có `timeout = retry(1) -> next_key -> next_leg`, nhưng action này chỉ được ghi là `script_action=retry`; không có attempt thứ hai (`attempt_no=1` duy nhất, `retry_count=0`, `route_change_count=0`). Đây là ranh giới an toàn: không thể nối một response mới vào Responses stream đã gửi delta cho client.

Request chưa hết deadline: `deadline_remaining_ms=256721` khi kết thúc. Template vẫn có `KEYRUO-2`, `A6API-1`, `OPENMINHDS-2`, `TKROUTER-1`, `td-1`, `FAN-6`. Nguyên nhân không failover là **provider đang tắt buffered recovery** (`extra.buffered_stream_recovery=false`), nên request chạy live mode và đã commit trước khi timeout.

## 2. Lệnh tái hiện & truy vấn kiểm chứng (Copy-Paste)

Các lệnh dưới đây chỉ đọc log/SQLite, không gửi inference và không giải mã secret:

```powershell
Set-Location D:\Code\nh-router
python.exe -m app.cli --json logs trace req-690ec23286764d9eab2eed11c77c52b9
python.exe -m app.cli --json logs diagnostics --request-id req-690ec23286764d9eab2eed11c77c52b9
```

```powershell
python.exe - <<'PY'
import sqlite3
con = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
con.row_factory = sqlite3.Row
for r in con.execute("""
SELECT id, request_id, status_code, final_error_class, final_error_message,
       latency_ms, path_summary, config_version
FROM request_logs WHERE request_id=?
""", ('req-690ec23286764d9eab2eed11c77c52b9',)):
    print(dict(r))
for r in con.execute("""
SELECT event_code, ts_utc, context_json
FROM diagnostic_events WHERE request_id=? ORDER BY id
""", ('req-690ec23286764d9eab2eed11c77c52b9',)):
    print(dict(r))
PY
```

Cấu hình runtime được kiểm tra read-only: `cli-zcode.continuity_override_json={"enabled":true,"heartbeat_s":15}`, `prov-xingchi-api.extra_json.buffered_stream_recovery=false`, và Error Script của `XING-9` có timeout `retry -> next_key -> next_leg`.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1 Target và attempt

| Mốc | Giá trị |
|---|---:|
| Deadline bắt đầu | `deadline_remaining_ms=599971` |
| Provider reserve | `60000 ms`; attempt budget `539908 ms` |
| Commit xuống client | `downstream_commit_ms=41882` |
| Byte/header upstream đầu | `first_upstream_byte_ms=40860`, `first_upstream_headers_ms=40855` |
| Semantic đầu tiên | `first_semantic_content_ms=41882` |
| Im lặng trước timeout | `downstream_idle_ms=300050` |
| Kết thúc request | `request_elapsed_ms=343279`, còn `256721 ms` |
| Stream | `11` frame/event upstream được trace; `8` delta text; chưa có terminal/usage |
| Kết quả | HTTP `504`, `ReadTimeout`, `latency_ms=343216.8` |
| Attempt | `1` trên `XING-9`, `script_action=retry`, `recovered=false` |

`NH_STREAM_PRECOMMIT_COMMITTED` ghi `commit_reason=non_holdable`, `tap_mode=true`, giữ `3` frame/`724` byte rồi giải phóng `4` frame/`914` byte. `NH_REQUEST_RECOVERY_EXHAUSTED` ghi `recovery_mode=live`, `recovery_outcome=post_commit_failure`, `semantic_committed=true`, `tool_committed=false`, `completed=false`.

### 3.2 Chuỗi lân cận cùng session / prefix / leg

Các request cùng session trước target trên XING-9 vẫn thành công: RL132289 `200` (`62.0s`), RL132282 `200` (`153.1s`, cache `75.9%`), RL132265 `200` (`61.7s`, cache N/A/0), RL132249 `200` (`83.9s`, cache N/A/0), và nhiều request trước đó có cache khoảng `74–76%`. Target không có usage vì stream lỗi; cached `0` không phải bằng chứng cache miss.

Sau target, cùng session tiếp tục có RL132328 trên XING-9 trả `200` trong `79.6s`. Các request sau đó có thể failover thành công khi XING-9 trả `429`, ví dụ đường đi tới `td-1`/`OPENMINHDS-2`; điều này chứng minh candidate phía sau vẫn được xét khi lỗi xảy ra trước commit hoặc là lỗi có thể đi qua executor.

## 4. Truy vết mã nguồn & Phân tích cơ chế

- `app/atoms/L3_protocol_bridge/stream_live_sse/atom.py`: sau khi `progress.committed`, nhánh timeout chỉ phát terminal error chuẩn hóa; `finally` gọi `finalize_post_byte_stream_outcome()` để ghi script action/bookkeeping, không quay lại executor để replay.
- `app/atoms/L3_protocol_bridge/stream_post_byte_outcome/atom.py`: lỗi sau commit vẫn chạy classifier/Error Script và trả `retry`, nhưng đó là kết quả chính sách/telemetry; không tự tạo dispatch mới vì client đã nhận semantic content.
- `app/atoms/L3_protocol_bridge/stream_recovery_budget/atom.py`: buffered recovery chỉ bật khi policy khớp hoặc `provider.extra.buffered_stream_recovery is True`. Runtime của XING-9 là `false`, nên không có `StreamRecoveryBudget`.
- `app/config.py`: upstream read timeout mặc định là `300.0s`; con số `300050 ms` trong diagnostic khớp timeout socket giữa stream.
- `docs/backend/STREAM-RECOVERY.md`: buffered giữ toàn bộ text/reasoning/tool output tới completion hợp lệ; attempt lỗi bị bỏ, sau đó mới retry cùng cặp `(leg_id, cred_id)` và mới fallback nếu budget/gate cho phép.

`tap_mode=true` không làm retry sau commit an toàn hơn: tap giữ byte thành công nguyên dạng, nhưng terminal lỗi vẫn được chuẩn hóa; cả tap và replay đều không được ghép response mới sau khi đã phát nội dung.

## 5. Nhận định SAI ban đầu -> Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| `504` thì Error Script có `next_leg`, nên phải đổi leg ngay. | Script chỉ được đánh giá hậu commit; không được nối response mới vào stream đã phát delta. |
| Còn hơn `256s` deadline thì router đã dừng sai. | Còn deadline không khôi phục được tính toàn vẹn của response đã commit; live post-commit failure là terminal. |
| `script_action=retry` nghĩa là đã retry. | Chỉ có một attempt; `retry_count=0`, `dispatch_count=1`, `route_change_count=0`. |
| Request bị dừng vì hết candidate. | Candidate phía sau còn trong `tpl-zcode`; chúng không được gửi vì lỗi xảy ra sau commit. |
| `cached_tokens=0` là nguyên nhân. | Request lỗi không có usage; cache target là N/A. Neighbor cùng prefix có cả `0%` và khoảng `75%`. |
| Bật retry sau commit sẽ giải quyết “không dừng”. | Replay sau commit có thể lặp text/tool/issuer và phá prompt cache hoặc Responses history. |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Khuyến nghị làm ngay:** bật **buffered stream recovery** cho `prov-xingchi-api`/XING-9 bằng cấu hình được quản lý, ưu tiên rollout ở scope `cli-zcode` + `XING-9` trước; không sửa `stream_live_sse` để retry sau commit. Cần bảo đảm policy có `max_retries >= 1` nếu muốn thử cùng key trước, và budget đủ để còn fallback sau retry. Cấu hình provider hiện tại là `buffered_stream_recovery=false`; việc bật live cần qua release/config snapshot và drain/reload theo quy trình vận hành, không tự sửa DB live trong phiên này.

**Tùy chọn tối ưu:** dùng policy exact `client_ids + leg_ids` hoặc `provider_ids + leg_ids`, `max_bytes=268435456`, `max_duration_s` phù hợp workload (không lấy 240s mặc định làm cam kết chữa mọi timeout), `max_retries=1` cho same-key retry. Theo dõi latency trước byte đầu, số attempt, memory, usage N/A và cache theo cùng `prefix_hash`; nếu retry cùng key không đủ thời gian thì cân nhắc budget lớn hơn hoặc cap từng provider.

**Giữ nguyên theo thiết kế:** không thêm failover sau `NH_STREAM_PRECOMMIT_COMMITTED`, không giả `response.completed`, không nối stream mới vào stream cũ, không xoay/phạt key chỉ vì một timeout, và không ignore `NH_WIRE_TRACE`/stream warning. Cách này bảo toàn Cache-Safe Priority #1. Với `tap_mode=true` và `tap_mode=false`, buffered đều giữ nội dung ở router trước khi client nhận; chỉ attempt thành công mới được phát.

**Hành động phiên này:** chỉ đọc log/DB, không sửa source, catalog, DB live, policy live, Harness hoặc process phục vụ; không restart/reload và không gửi request upstream trả phí. Hồ sơ này là bằng chứng điều tra, chưa phải rollout.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Mở bug nếu sau khi policy buffered đã được nạp, timeout xảy ra **trước downstream commit** nhưng router vẫn không chạy `retry`/`next_leg` dù còn budget và candidate hợp lệ.
- Mở bug nếu buffered mode phát bất kỳ semantic/tool content nào trước khi completion hợp lệ, hoặc attempt lỗi làm commit sidecar/turn/billing-success.
- Mở bug nếu `recovery_mode=buffered`, `deadline_remaining_ms > 0`, `dispatch_count` còn dưới cap nhưng kết quả vẫn `post_commit_failure` do shield đã xả sớm.
- Không tiếp tục gọi provider thật hoặc sửa DB live để lấp dữ liệu thiếu; dừng điều tra nếu SQLite không mở được bằng `?mode=ro` hoặc phát hiện secret chưa redaction.

## 8. Chưa làm / Chưa verify

- Chưa bật buffered recovery trên runtime và chưa restart/reload process phục vụ.
- Chưa chạy lại request thật sau thay đổi nên chưa chứng minh XING-9 sẽ retry/failover thành công.
- Chưa có raw downstream receipt từ ZCode để đo chính xác bytes đã tới client ngoài các mốc continuity/translator.
- Chưa biết nguyên nhân nội bộ upstream khiến XING-9 im lặng `300s`; cần provider-side log theo `provider_request_id=13b4a3a22770847942a3c9ee54361a3e` nếu cần phân định queue/model/relay.
- Chưa sửa source; chưa chạy full suite. Guard tài liệu `tests/test_design_spec.py` được chạy riêng sau khi lưu hồ sơ.
